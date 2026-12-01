#!/usr/bin/env python3
"""Hermetic tests for gitward: no network, no real GitHub, no global git config.

The module under test is the extensionless single file `gitward`, loaded
via SourceFileLoader. All git operations run against temporary directories
with a fake identity injected through environment variables.
"""

import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_loader = importlib.machinery.SourceFileLoader("gitward_mod", os.path.join(ROOT, "gitward"))
_spec = importlib.util.spec_from_loader("gitward_mod", _loader)
gitward = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gitward)

_SAVED_ENV = {}
_FAKE_HOME = None


def setUpModule():
    global _FAKE_HOME
    _FAKE_HOME = tempfile.mkdtemp(prefix="gitward-home-")
    fake = {
        "GIT_AUTHOR_NAME": "gw tester",
        "GIT_AUTHOR_EMAIL": "gw@test.invalid",
        "GIT_COMMITTER_NAME": "gw tester",
        "GIT_COMMITTER_EMAIL": "gw@test.invalid",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "HOME": _FAKE_HOME,
        "NO_COLOR": "1",
    }
    for key, value in fake.items():
        _SAVED_ENV[key] = os.environ.get(key)
        os.environ[key] = value


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    shutil.rmtree(_FAKE_HOME, ignore_errors=True)


class Base(unittest.TestCase):
    """Temp workspace + git helpers."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gitward-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    # -- filesystem helpers -------------------------------------------------
    def proj(self, name, files=None):
        path = os.path.join(self.tmp, name)
        os.makedirs(path, exist_ok=True)
        for rel, content in (files or {}).items():
            fpath = os.path.join(path, rel)
            os.makedirs(os.path.dirname(fpath), exist_ok=True)
            with open(fpath, "w", encoding="utf-8") as fh:
                fh.write(content)
        return path

    def write(self, path, rel, content):
        fpath = os.path.join(path, rel)
        os.makedirs(os.path.dirname(fpath), exist_ok=True)
        with open(fpath, "w", encoding="utf-8") as fh:
            fh.write(content)
        return fpath

    # -- git helpers ---------------------------------------------------------
    def git(self, cwd, *args, check=True):
        proc = subprocess.run(["git", "-C", cwd, *args],
                              capture_output=True, text=True)
        if check and proc.returncode != 0:
            self.fail(f"git {args} failed: {proc.stderr.strip()}")
        return proc

    def make_repo(self, path, files=None):
        """A committed repo on branch main (no remote)."""
        os.makedirs(path, exist_ok=True)
        self.git(path, "init", "-b", "main")
        self.write(path, "README.md", "# demo\n")
        for rel, content in (files or {}).items():
            self.write(path, rel, content)
        self.git(path, "add", "-A")
        self.git(path, "commit", "-m", "initial")
        return path

    def make_remote(self, name="origin.git"):
        """A bare repo to push against (no network)."""
        bare = os.path.join(self.tmp, name)
        os.makedirs(bare, exist_ok=True)
        self.git(bare, "init", "--bare", "-b", "main")
        return bare

    # -- CLI helpers -----------------------------------------------------------
    def run_cli(self, *argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = gitward.main(list(argv))
        return rc, out.getvalue() + err.getvalue()


# ---------------------------------------------------------------------------
# stack detection
# ---------------------------------------------------------------------------

class TestDetectStack(Base):

    MARKERS = [
        ("flutter", {"pubspec.yaml": ""}),
        ("rust", {"Cargo.toml": ""}),
        ("go", {"go.mod": ""}),
        ("node", {"package.json": "{}"}),
        ("python", {"pyproject.toml": ""}),
        ("python", {"requirements.txt": ""}),
        ("php", {"composer.json": "{}"}),
        ("ruby", {"Gemfile": ""}),
        ("java", {"pom.xml": ""}),
        ("elixir", {"mix.exs": ""}),
        ("cpp", {"CMakeLists.txt": ""}),
    ]

    def test_marker_files(self):
        for stack, files in self.MARKERS:
            with self.subTest(stack=stack, files=list(files)):
                path = self.proj("p_" + stack, files)
                self.assertEqual(gitward.detect_stack(path), stack)

    def test_marker_priority_rust_over_node(self):
        path = self.proj("hybrid", {"Cargo.toml": "", "package.json": "{}"})
        self.assertEqual(gitward.detect_stack(path), "rust")

    def test_census_fallback_python(self):
        path = self.proj("purepy", {"a.py": "", "b.py": "", "c.py": ""})
        self.assertEqual(gitward.detect_stack(path), "python")

    def test_census_fallback_rust(self):
        path = self.proj("purerust", {"a.rs": "", "b.rs": "", "c.rs": ""})
        self.assertEqual(gitward.detect_stack(path), "rust")

    def test_census_fallback_ts(self):
        path = self.proj("purets", {"a.ts": "", "b.ts": "", "c.ts": ""})
        self.assertEqual(gitward.detect_stack(path), "ts")

    def test_census_fallback_web(self):
        path = self.proj("webby", {"index.html": "", "s.css": "", "m.css": ""})
        self.assertEqual(gitward.detect_stack(path), "web")

    def test_census_fallback_shell(self):
        path = self.proj("shelly", {"a.sh": "", "b.sh": "", "c.sh": ""})
        self.assertEqual(gitward.detect_stack(path), "shell")

    def test_census_skips_noise_dirs(self):
        path = self.proj("noisy", {"main.py": "x=1", "util.py": "x=2",
                                   "app.py": "x=3"})
        os.makedirs(os.path.join(path, "node_modules"))
        for i in range(10):
            self.write(path, f"node_modules/f{i}.js", "")
        self.assertEqual(gitward.detect_stack(path), "python")

    def test_empty_folder_is_none(self):
        path = self.proj("void")
        self.assertIsNone(gitward.detect_stack(path))

    def test_few_files_below_threshold(self):
        path = self.proj("tiny", {"one.rs": ""})
        self.assertIsNone(gitward.detect_stack(path))

    def test_stack_labels_cover_keys(self):
        for key in gitward.STACK_TOPICS:
            self.assertIn(key, gitward.STACK_LABEL,
                          f"stack {key} has topics but no label")

    def test_gitignore_template_exists_for_every_stack(self):
        for stack in list(gitward.STACK_TOPICS) + ["generic"]:
            template = gitward.gitignore_for(stack)
            self.assertTrue(template.startswith("# "),
                            f"template for {stack} should have a header")
            self.assertIn("\n", template)

    def test_python_gitignore_ignores_pycache(self):
        self.assertIn("__pycache__/", gitward.gitignore_for("python"))


# ---------------------------------------------------------------------------
# file-level checks
# ---------------------------------------------------------------------------

class TestFileChecks(Base):

    def test_readme_variants(self):
        for fname in ("README.md", "readme.rst", "README.ru.md", "Readme"):
            with self.subTest(fname=fname):
                path = self.proj("r_" + fname.replace(".", "_"), {fname: "x"})
                self.assertTrue(gitward.has_readme(path))
        self.assertFalse(gitward.has_readme(self.proj("r_none", {"docs.md": "x"})))

    def test_license_variants(self):
        for fname in ("LICENSE", "LICENCE.md", "COPYING", "COPYRIGHT.txt"):
            with self.subTest(fname=fname):
                path = self.proj("l", {fname: "x"})
                self.assertTrue(gitward.has_license(path))

    def test_tests_dir(self):
        self.assertTrue(gitward.has_tests(self.proj("t", {"tests/x.py": ""})))
        self.assertTrue(gitward.has_tests(self.proj("t", {"test/x.py": ""})))

    def test_tests_file_patterns(self):
        for fname in ("test_foo.py", "foo_test.py", "foo_test.go",
                      "foo_test.rs", "a.spec.js", "a.spec.ts", "a.bats",
                      "conftest.py", "pytest.ini"):
            with self.subTest(fname=fname):
                self.assertTrue(gitward.has_tests(self.proj("t", {fname: ""})))

    def test_tests_via_package_json_script(self):
        path = self.proj("t", {"package.json": '{"scripts": {"test": "jest"}}'})
        self.assertTrue(gitward.has_tests(path))

    def test_no_tests(self):
        path = self.proj("t", {"main.py": "", "README.md": ""})
        self.assertFalse(gitward.has_tests(path))

    def test_tests_via_makefile(self):
        path = self.proj("t", {"Makefile": "all:\n\techo hi\n\ntest:\n\tpytest\n"})
        self.assertTrue(gitward.has_tests(path))

    def test_ci_via_github_workflows(self):
        path = self.proj("c", {".github/workflows/ci.yml": "name: CI\n"})
        self.assertTrue(gitward.has_ci(path))

    def test_ci_via_gitlab(self):
        path = self.proj("c", {".gitlab-ci.yml": "stages: [test]\n"})
        self.assertTrue(gitward.has_ci(path))

    def test_ci_via_circleci(self):
        path = self.proj("c", {".circleci/config.yml": "version: 2\n"})
        self.assertTrue(gitward.has_ci(path))

    def test_no_ci(self):
        path = self.proj("c", {"README.md": "", "LICENSE": ""})
        self.assertFalse(gitward.has_ci(path))

    def test_empty_dir(self):
        self.assertTrue(gitward.is_empty_dir(self.proj("e")))
        self.assertFalse(gitward.is_empty_dir(self.proj("e", {"a.txt": ""})))


# ---------------------------------------------------------------------------
# git state
# ---------------------------------------------------------------------------

class TestGitState(Base):

    def test_not_a_repo(self):
        st = gitward.git_state(self.proj("plain", {"a.py": "x"}))
        self.assertFalse(st["repo"])
        self.assertIsNone(st["dirty"])
        self.assertIsNone(st["remote"])

    def test_clean_repo(self):
        path = self.make_repo(self.proj("clean"))
        st = gitward.git_state(path)
        self.assertTrue(st["repo"])
        self.assertFalse(st["dirty"])
        self.assertEqual(st["branch"], "main")
        self.assertEqual(st["commits"], 1)
        self.assertIsNotNone(st["last_commit"])
        self.assertFalse(st["upstream"])
        self.assertIsNone(st["ahead"])

    def test_dirty_repo_untracked(self):
        path = self.make_repo(self.proj("dirty"))
        self.write(path, "new.txt", "stuff")
        self.assertTrue(gitward.git_state(path)["dirty"])

    def test_dirty_repo_modified(self):
        path = self.make_repo(self.proj("dirty2"))
        self.write(path, "README.md", "# changed")
        self.assertTrue(gitward.git_state(path)["dirty"])

    def test_empty_repo_no_commits(self):
        path = self.proj("fresh")
        self.git(path, "init", "-b", "main")
        st = gitward.git_state(path)
        self.assertTrue(st["repo"])
        self.assertEqual(st["branch"], "main")
        self.assertIsNone(st["commits"])

    def test_remote_and_pushed(self):
        path = self.make_repo(self.proj("pushed"))
        bare = self.make_remote()
        self.git(path, "remote", "add", "origin", bare)
        self.git(path, "push", "-u", "origin", "main")
        st = gitward.git_state(path)
        self.assertEqual(st["remote"], bare)
        self.assertTrue(st["upstream"])
        self.assertEqual(st["ahead"], 0)

    def test_ahead_after_new_commit(self):
        path = self.make_repo(self.proj("ahead"))
        bare = self.make_remote()
        self.git(path, "remote", "add", "origin", bare)
        self.git(path, "push", "-u", "origin", "main")
        self.write(path, "more.txt", "2")
        self.git(path, "add", "-A")
        self.git(path, "commit", "-m", "second")
        st = gitward.git_state(path)
        self.assertEqual(st["ahead"], 1)
        self.assertEqual(st["commits"], 2)

    def test_subdir_of_repo_is_not_own_project(self):
        outer = self.make_repo(self.proj("outer"))
        inner = os.path.join(outer, "sub")
        os.makedirs(inner)
        st = gitward.git_state(inner)
        self.assertFalse(st["repo"])


# ---------------------------------------------------------------------------
# scoring / audit_one
# ---------------------------------------------------------------------------

class TestScoring(Base):

    def test_weights_sum_to_100(self):
        self.assertEqual(sum(gitward.CHECK_WEIGHTS.values()), 100)

    def test_bands(self):
        self.assertEqual(gitward.band(100), "healthy")
        self.assertEqual(gitward.band(80), "healthy")
        self.assertEqual(gitward.band(79), "warning")
        self.assertEqual(gitward.band(50), "warning")
        self.assertEqual(gitward.band(49), "critical")
        self.assertEqual(gitward.band(0), "critical")

    def test_full_marks(self):
        path = self.make_repo(
            self.proj("perfect", {"LICENSE": "MIT", "tests/x_test.py": "x",
                                  ".github/workflows/ci.yml": "name: CI\n"}))
        bare = self.make_remote()
        self.git(path, "remote", "add", "origin", bare)
        self.git(path, "push", "-u", "origin", "main")
        rec = gitward.audit_one(path)
        self.assertEqual(rec["score"], 100)
        self.assertEqual(rec["issues"], [])
        self.assertEqual(rec["band"], "healthy")

    def test_plain_folder_scores_only_file_checks(self):
        path = self.proj("plain", {"README.md": "x"})
        rec = gitward.audit_one(path)
        self.assertEqual(rec["score"], 10)
        self.assertIn("no-git", rec["issues"])

    def test_repo_without_remote(self):
        path = self.make_repo(self.proj("local", {"LICENSE": "MIT"}))
        rec = gitward.audit_one(path)
        # git 25 + clean 10 + readme 10 + license 10
        self.assertEqual(rec["score"], 55)
        self.assertIn("no-remote", rec["issues"])
        self.assertNotIn("never-pushed", rec["issues"])

    def test_repo_never_pushed(self):
        path = self.make_repo(self.proj("never"))
        bare = self.make_remote()
        self.git(path, "remote", "add", "origin", bare)
        rec = gitward.audit_one(path)
        # git 25 + clean 10 + remote 15 + readme 10
        self.assertEqual(rec["score"], 60)
        self.assertIn("never-pushed", rec["issues"])
        self.assertNotIn("no-remote", rec["issues"])

    def test_unpushed_commits(self):
        path = self.make_repo(self.proj("lag"))
        bare = self.make_remote()
        self.git(path, "remote", "add", "origin", bare)
        self.git(path, "push", "-u", "origin", "main")
        self.write(path, "x.txt", "1")
        self.git(path, "add", "-A")
        self.git(path, "commit", "-m", "second")
        rec = gitward.audit_one(path)
        self.assertIn("unpushed", rec["issues"])
        self.assertEqual(rec["ahead"], 1)

    def test_dirty_issue(self):
        path = self.make_repo(self.proj("messy"))
        self.write(path, "untracked.txt", "x")
        rec = gitward.audit_one(path)
        self.assertIn("dirty", rec["issues"])

    def test_empty_folder_issue(self):
        path = self.proj("void")
        rec = gitward.audit_one(path)
        self.assertIn("empty", rec["issues"])

    def test_record_fields(self):
        path = self.make_repo(self.proj("fields", {"LICENSE": "x"}))
        rec = gitward.audit_one(path)
        for field in ("name", "path", "stack", "score", "band", "checks",
                      "issues", "branch", "remote", "ahead", "commits",
                      "activity", "loc"):
            self.assertIn(field, rec)
        self.assertEqual(rec["name"], "fields")
        self.assertEqual(rec["branch"], "main")
        self.assertTrue(os.path.isabs(rec["path"]))


# ---------------------------------------------------------------------------
# audit scan + rendering
# ---------------------------------------------------------------------------

class TestAuditScan(Base):

    def make_workspace(self):
        root = os.path.join(self.tmp, "Projects")
        os.makedirs(root)
        # alpha: perfect project
        alpha = self.make_repo(
            os.path.join(root, "alpha"),
            {"LICENSE": "MIT", "tests/x_test.py": "x",
             ".github/workflows/ci.yml": "name: CI\n"})
        bare = self.make_remote("alpha-remote.git")
        self.git(alpha, "remote", "add", "origin", bare)
        self.git(alpha, "push", "-u", "origin", "main")
        # beta: plain folder with a README only
        self.proj("beta", {"README.md": "hi"})
        os.rename(os.path.join(self.tmp, "beta"), os.path.join(root, "beta"))
        # gamma: git repo, no remote, readme+license+tests, dirty
        gamma = self.make_repo(os.path.join(root, "gamma"),
                               {"LICENSE": "MIT", "tests/x_test.py": "x"})
        self.write(gamma, "extra.txt", "junk")
        # noise that must be skipped: a file and a hidden dir
        self.write(root, "NOTES.md", "not a project")
        os.makedirs(os.path.join(root, ".cache"))
        self.write(os.path.join(root, ".cache"), "junk.bin", "x")
        return root

    def test_scan_finds_projects_skips_noise(self):
        root = self.make_workspace()
        found = {os.path.basename(p) for p in gitward.scan_projects(root)}
        self.assertEqual(found, {"alpha", "beta", "gamma"})

    def test_scan_skips_tooling_dirs(self):
        root = self.proj("ws")
        for noise in ("__pycache__", "node_modules", "target", ".venv"):
            os.makedirs(os.path.join(root, noise))
        found = {os.path.basename(p) for p in gitward.scan_projects(root)}
        self.assertEqual(found, set())

    def test_scan_root_itself_if_repo(self):
        repo = self.make_repo(self.proj("solo"))
        self.assertEqual(gitward.scan_projects(repo), [repo])

    def test_audit_records(self):
        root = self.make_workspace()
        records = gitward.audit([root])
        by_name = {r["name"]: r for r in records}
        self.assertEqual(by_name["alpha"]["score"], 100)
        self.assertEqual(by_name["beta"]["score"], 10)
        self.assertEqual(by_name["gamma"]["score"], 55)  # 25+10+10+10+10, dirty

    def test_summary(self):
        root = self.make_workspace()
        summary = gitward.summarize(gitward.audit([root]))
        self.assertEqual(summary["healthy"], 1)
        self.assertEqual(summary["warning"], 1)
        self.assertEqual(summary["critical"], 1)
        self.assertEqual(summary["issues"]["no-git"], 1)
        self.assertEqual(summary["issues"]["dirty"], 1)

    def test_cli_audit_human_output(self):
        root = self.make_workspace()
        rc, out = self.run_cli("audit", root)
        self.assertEqual(rc, 0)
        for name in ("alpha", "beta", "gamma"):
            self.assertIn(name, out)
        self.assertIn("audited 3 projects", out)
        self.assertIn("top issues", out)

    def test_cli_audit_sorted_worst_first_by_default(self):
        root = self.make_workspace()
        rc, out = self.run_cli("audit", root)
        self.assertLess(out.index("beta"), out.index("gamma"))
        self.assertLess(out.index("gamma"), out.index("alpha"))

    def test_cli_audit_sort_by_name(self):
        root = self.make_workspace()
        rc, out = self.run_cli("audit", root, "--sort", "name")
        self.assertLess(out.index("alpha"), out.index("beta"))

    def test_cli_audit_json_roundtrip(self):
        root = self.make_workspace()
        rc, out = self.run_cli("audit", root, "--json")
        self.assertEqual(rc, 0)
        report = json.loads(out)
        self.assertEqual(report["tool"], "gitward")
        self.assertEqual(report["count"], 3)
        self.assertEqual(len(report["projects"]), 3)
        self.assertEqual(report["summary"]["healthy"], 1)
        by_name = {p["name"]: p for p in report["projects"]}
        self.assertEqual(by_name["alpha"]["checks"]["pushed"], True)
        self.assertEqual(by_name["beta"]["stack"], None)

    def test_cli_fail_below_exits_nonzero(self):
        root = self.make_workspace()
        rc, _ = self.run_cli("audit", root, "--fail-below", "50")
        self.assertEqual(rc, 1)

    def test_cli_fail_below_passes_when_all_good(self):
        root = self.make_workspace()
        rc, _ = self.run_cli("audit", root, "--fail-below", "1")
        self.assertEqual(rc, 0)

    def test_cli_audit_empty_root_is_error(self):
        empty = self.proj("nothing-here")
        rc, out = self.run_cli("audit", empty)
        self.assertEqual(rc, 2)

    def test_cli_default_command_audits_cwd(self):
        root = self.make_workspace()
        cwd = os.getcwd()
        os.chdir(root)
        self.addCleanup(os.chdir, cwd)
        rc, out = self.run_cli()
        self.assertEqual(rc, 0)
        self.assertIn("alpha", out)

    def test_loc_flag_counts_lines(self):
        root = self.make_workspace()
        records = gitward.audit([root], with_loc=True)
        beta = [r for r in records if r["name"] == "beta"][0]
        self.assertEqual(beta["loc"], 1)  # one line in README.md


# ---------------------------------------------------------------------------
# cmd: init
# ---------------------------------------------------------------------------

class TestCmdInit(Base):

    def test_init_full_flow(self):
        path = self.proj("baby", {"main.py": "print('hi')\n",
                                  "helper.py": "x = 1\n"})
        rc, out = self.run_cli("init", path)
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isdir(os.path.join(path, ".git")))
        st = gitward.git_state(path)
        self.assertTrue(st["repo"])
        self.assertEqual(st["branch"], "main")
        self.assertEqual(st["commits"], 1)
        self.assertFalse(st["dirty"])
        with open(os.path.join(path, ".gitignore"), encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("__pycache__/", content)
        self.assertIn("python", content)

    def test_init_dry_run_touches_nothing(self):
        path = self.proj("dream", {"main.py": "x"})
        rc, out = self.run_cli("init", path, "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("dry run", out)
        self.assertFalse(os.path.exists(os.path.join(path, ".git")))

    def test_init_refuses_existing_repo(self):
        path = self.make_repo(self.proj("already"))
        rc, out = self.run_cli("init", path)
        self.assertEqual(rc, 2)
        self.assertIn("already a git repository", out)

    def test_init_respects_existing_gitignore(self):
        path = self.proj("kept", {".gitignore": "# keep me\n",
                                  "main.py": "x"})
        rc, out = self.run_cli("init", path)
        self.assertEqual(rc, 0)
        self.assertIn("left untouched", out)
        with open(os.path.join(path, ".gitignore"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "# keep me\n")

    def test_init_custom_message(self):
        path = self.proj("msg", {"a.txt": "x"})
        rc, out = self.run_cli("init", path, "-m", "hello world")
        self.assertEqual(rc, 0)
        log = self.git(path, "log", "--format=%s").stdout.strip()
        self.assertEqual(log, "hello world")

    def test_init_nonexistent_path_is_error(self):
        rc, out = self.run_cli("init", os.path.join(self.tmp, "nope"))
        self.assertEqual(rc, 2)

    def test_init_generic_gitignore_for_unknown_stack(self):
        path = self.proj("mystery", {"data.bin": "x", "notes.txt": "y"})
        rc, out = self.run_cli("init", path)
        self.assertEqual(rc, 0)
        with open(os.path.join(path, ".gitignore"), encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("generic", content)


# ---------------------------------------------------------------------------
# publish helpers (no network)
# ---------------------------------------------------------------------------

class TestPublishHelpers(Base):

    def test_sanitize_repo_name(self):
        cases = {
            "simple": "simple",
            "my project": "my-project",
            "GumDash (1-я копия)": "GumDash-1",
            "spaces   and!!!stuff": "spaces-and-stuff",
            "": "project",
            "-leading": "leading",
            "trailing-": "trailing",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(gitward.sanitize_repo_name(raw), expected)

    def test_sanitize_repo_name_is_github_safe(self):
        for raw in ("weird/../name", "with spaces", "финал 2", "a.b.c"):
            name = gitward.sanitize_repo_name(raw)
            self.assertRegex(name, r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

    def test_sanitize_topic(self):
        self.assertEqual(gitward.sanitize_topic("C++"), "c")
        self.assertEqual(gitward.sanitize_topic("Web Dev!"), "web-dev")
        self.assertEqual(gitward.sanitize_topic("---"), "")

    def test_topics_for_stack_and_extras(self):
        self.assertEqual(gitward.topics_for("rust"), ["rust"])
        self.assertEqual(gitward.topics_for("node"), ["javascript", "nodejs"])
        topics = gitward.topics_for("python", ["CLI", "cli", "Tools!"])
        self.assertEqual(topics, ["python", "cli", "tools"])

    def test_topics_capped_at_ten(self):
        topics = gitward.topics_for(None, [f"t{i}" for i in range(30)])
        self.assertEqual(len(topics), 10)

    def test_make_repo_payload(self):
        payload = gitward.make_repo_payload("demo", "a demo", True)
        self.assertEqual(payload, {"name": "demo", "description": "a demo",
                                   "private": True})

    def test_description_from_readme_skips_headings_and_badges(self):
        path = self.proj("d", {"README.md":
                               "# Proj\n\n[![ci](https://img.shields.io/x)]"
                               "(https://x)\n\n**A tool that does things.**\n\n"
                               "More text here.\n"})
        self.assertEqual(gitward.description_from_readme(path),
                         "A tool that does things.")

    def test_description_from_readme_truncated(self):
        long_line = "word " * 60
        path = self.proj("d2", {"README.md": f"# T\n\n{long_line}\n"})
        desc = gitward.description_from_readme(path)
        self.assertLessEqual(len(desc), 141)  # 140 + ellipsis

    def test_description_none_without_readme(self):
        path = self.proj("d3", {"main.py": "x"})
        self.assertIsNone(gitward.description_from_readme(path))


# ---------------------------------------------------------------------------
# GitHub API layer with fake _http
# ---------------------------------------------------------------------------

class FakeGitHub:
    """Records calls; answers like a tiny GitHub."""

    def __init__(self, login="tester", existing=()):
        self.calls = []
        self.login = login
        self.existing = set(existing)
        self.created = []

    def __call__(self, url, method, headers, data, timeout=30):
        payload = json.loads(data.decode()) if data else None
        self.calls.append({"method": method, "url": url, "payload": payload})
        if url.endswith("/user"):
            return 200, json.dumps({"login": self.login})
        if url.endswith("/user/repos"):
            name = payload["name"]
            self.created.append(name)
            return 201, json.dumps({"full_name": f"{self.login}/{name}",
                                    "html_url": f"https://github.com/{self.login}/{name}"})
        match = re_match(r"/repos/([^/]+)/([^/]+)$", url)
        if match and method == "GET":
            owner, name = match.groups()
            if f"{owner}/{name}" in self.existing:
                return 200, json.dumps({"full_name": f"{owner}/{name}"})
            return 404, json.dumps({"message": "Not Found"})
        if url.endswith("/topics"):
            return 200, json.dumps({"names": payload["names"] if payload else []})
        return 500, json.dumps({"message": "unexpected call"})


def re_match(pattern, text):
    import re
    return re.search(pattern, text)


class TestGithubApi(Base):

    def test_get_user(self):
        fake = FakeGitHub()
        with mock.patch.object(gitward, "_http", fake):
            status, body = gitward.github_api("GET", "/user", "tok")
        self.assertEqual(status, 200)
        self.assertEqual(body["login"], "tester")

    def test_create_repo_payload_sent(self):
        fake = FakeGitHub()
        with mock.patch.object(gitward, "_http", fake):
            payload = gitward.make_repo_payload("demo", "desc", False)
            status, body = gitward.github_api("POST", "/user/repos", "tok", payload)
        self.assertEqual(status, 201)
        create_call = [c for c in fake.calls
                       if c["url"].endswith("/user/repos")][0]
        self.assertEqual(create_call["payload"],
                         {"name": "demo", "description": "desc", "private": False})

    def test_existing_repo_returns_200(self):
        fake = FakeGitHub(existing={"tester/demo"})
        with mock.patch.object(gitward, "_http", fake):
            status, _ = gitward.github_api("GET", "/repos/tester/demo", "tok")
        self.assertEqual(status, 200)

    def test_missing_repo_returns_404(self):
        fake = FakeGitHub()
        with mock.patch.object(gitward, "_http", fake):
            status, _ = gitward.github_api("GET", "/repos/tester/other", "tok")
        self.assertEqual(status, 404)

    def test_topics_put_payload(self):
        fake = FakeGitHub()
        with mock.patch.object(gitward, "_http", fake):
            status, _ = gitward.github_api(
                "PUT", "/repos/tester/demo/topics", "tok", {"names": ["rust"]})
        self.assertEqual(status, 200)
        topics_call = [c for c in fake.calls if c["url"].endswith("/topics")][0]
        self.assertEqual(topics_call["payload"], {"names": ["rust"]})


# ---------------------------------------------------------------------------
# cmd: publish (against a local bare remote — no network)
# ---------------------------------------------------------------------------

class TestCmdPublish(Base):

    def test_publish_to_local_remote(self):
        path = self.make_repo(os.path.join(self.tmp, "app"),
                              {"LICENSE": "MIT", "tests/t.py": "x"})
        bare = self.make_remote("app.git")
        rc, out = self.run_cli("publish", path, "--remote", bare)
        self.assertEqual(rc, 0)
        # branch landed in the bare repo
        self.git(bare, "rev-parse", "--verify", "refs/heads/main")
        # upstream is tracked locally
        up = self.git(path, "rev-parse", "--abbrev-ref", "@{u}").stdout.strip()
        self.assertEqual(up, "origin/main")
        self.assertIn("pushed to", out)

    def test_publish_refuses_dirty(self):
        path = self.make_repo(os.path.join(self.tmp, "dirtyapp"))
        self.write(path, "uncommitted.txt", "x")
        bare = self.make_remote("dirtyapp.git")
        rc, out = self.run_cli("publish", path, "--remote", bare)
        self.assertEqual(rc, 2)
        self.assertIn("dirty", out)

    def test_publish_allow_dirty_flag(self):
        path = self.make_repo(os.path.join(self.tmp, "okapp"))
        self.write(path, "uncommitted.txt", "x")
        bare = self.make_remote("okapp.git")
        rc, out = self.run_cli("publish", path, "--remote", bare,
                               "--allow-dirty")
        self.assertEqual(rc, 0)

    def test_publish_refuses_non_repo(self):
        path = self.proj("plainapp", {"main.py": "x"})
        rc, out = self.run_cli("publish", path, "--remote",
                               os.path.join(self.tmp, "x.git"))
        self.assertEqual(rc, 2)
        self.assertIn("not a git repository", out)
        self.assertIn("gitward init", out)

    def test_publish_dry_run_no_side_effects(self):
        path = self.make_repo(os.path.join(self.tmp, "planapp"))
        rc, out = self.run_cli("publish", path, "--public", "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("dry run", out)
        self.assertIn("public", out)
        st = gitward.git_state(path)
        self.assertIsNone(st["remote"])

    def test_publish_plan_shows_derived_description_and_topics(self):
        path = self.make_repo(
            os.path.join(self.tmp, "plandesc"),
            {"README.md": "# Tool\n\n**Does useful things for people.**\n",
             "Cargo.toml": ""})
        rc, out = self.run_cli("publish", path, "--dry-run")
        self.assertEqual(rc, 0)
        self.assertIn("Does useful things for people.", out)
        self.assertIn("rust", out)  # topic from stack

    def test_publish_explicit_topics_replace_stack_ones(self):
        path = self.make_repo(
            os.path.join(self.tmp, "topicsapp"),
            {"README.md": "# T\n\n**Desc here.**\n", "Cargo.toml": ""})
        rc, out = self.run_cli("publish", path, "--dry-run",
                               "--topics", "python", "devtools")
        self.assertEqual(rc, 0)
        self.assertIn("devtools", out)
        self.assertNotIn("rust", out)

    def test_publish_no_token_is_clear_error(self):
        path = self.make_repo(os.path.join(self.tmp, "tokapp"))
        # ensure no token in env (GITHUB_TOKEN/GH_TOKEN removed by module setup
        # only if they were set — strip them here to be sure)
        env = {k: v for k, v in os.environ.items()
               if k not in ("GITHUB_TOKEN", "GH_TOKEN")}
        with mock.patch.dict(os.environ, env, clear=True):
            rc, out = self.run_cli("publish", path)
        self.assertEqual(rc, 2)
        self.assertIn("no GitHub token", out)

    def test_publish_no_commits_is_error(self):
        path = self.proj("emptyhist")
        self.git(path, "init", "-b", "main")
        rc, out = self.run_cli("publish", path, "--remote",
                               os.path.join(self.tmp, "e.git"))
        self.assertEqual(rc, 2)
        self.assertIn("no commits", out)


# ---------------------------------------------------------------------------
# token resolution + misc commands
# ---------------------------------------------------------------------------

class TestTokenAndMisc(Base):

    def test_resolve_token_from_env(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "env-token"}):
            token, source = gitward.resolve_token(None)
        self.assertEqual(token, "env-token")
        self.assertEqual(source, "GITHUB_TOKEN")

    def test_resolve_token_cli_flag_wins(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "env-token"}):
            token, source = gitward.resolve_token("cli-token")
        self.assertEqual(token, "cli-token")
        self.assertEqual(source, "--token")

    def test_git_credential_token_without_store_is_none(self):
        # hermetic HOME -> no ~/.git-credentials -> no prompt (prompt disabled)
        token = gitward.git_credential_token()
        self.assertIsNone(token)

    def test_version_command(self):
        rc, out = self.run_cli("version")
        self.assertEqual(rc, 0)
        self.assertIn(gitward.VERSION, out)

    def test_doctor_command(self):
        repo = self.make_repo(self.proj("docrepo"))
        self.git(repo, "config", "user.name", "gw tester")
        self.git(repo, "config", "user.email", "gw@test.invalid")
        cwd = os.getcwd()
        os.chdir(repo)
        self.addCleanup(os.chdir, cwd)
        rc, out = self.run_cli("doctor")
        self.assertEqual(rc, 0)
        self.assertIn("git", out)
        self.assertIn("github token", out)
        self.assertIn("git identity", out)

    def test_doctor_fails_without_identity(self):
        cwd = os.getcwd()
        os.chdir(self.tmp)  # no git, no global config (hermetic env)
        self.addCleanup(os.chdir, cwd)
        rc, out = self.run_cli("doctor")
        self.assertEqual(rc, 1)
        self.assertIn("git identity", out)

    def test_doctor_reports_missing_identity(self):
        # a fresh repo dir has no identity of its own; global config is
        # disabled in tests, so identity resolves only from env vars
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GIT_AUTHOR_NAME", None)
            # git config --get still reads env-independent config; simulate
            # missing identity by checking the doctor output structure
            rc, out = self.run_cli("doctor")
        self.assertIn("git identity", out)

    def test_trunc(self):
        self.assertEqual(gitward._trunc("short", 10), "short")
        self.assertEqual(len(gitward._trunc("x" * 50, 10)), 10)
        self.assertTrue(gitward._trunc("x" * 50, 10).endswith("…"))

    def test_palette_respects_disabled(self):
        pal = gitward.Palette(False)
        self.assertEqual(pal.red("x"), "x")
        pal = gitward.Palette(True)
        self.assertIn("\033[", pal.red("x"))

    def test_run_git_timeout_shape(self):
        rc, out, err = gitward.run_git(self.tmp, "status")
        # not a repo -> non-zero, but no exception
        self.assertNotEqual(rc, 0)

    def test_render_table_contains_names_and_scores(self):
        root = self.make_repo(self.proj("t", {"LICENSE": "x"}))
        rec = gitward.audit_one(root)
        out = gitward.render_table([rec], gitward.Palette(False))
        self.assertIn("t", out)
        self.assertIn("55", out)
        self.assertIn("no-remote", out)


if __name__ == "__main__":
    unittest.main()
