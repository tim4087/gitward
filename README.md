# gitward

**The warden of your local projects: audit them, init them, publish them.**

![python](https://img.shields.io/badge/python-3.9%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![deps](https://img.shields.io/badge/dependencies-zero-9cf)
![files](https://img.shields.io/badge/size-one%20file-orange)

[Русская версия](README.ru.md)

Everyone ends up with a `~/Projects` folder like this: forty folders, a third
of them without git, half never pushed anywhere, three with uncommitted
changes nobody remembers. gitward walks that folder and gives every project
a **score 0-100** — is it a repo, is it clean, is it backed up, does it have
a README, a LICENSE, tests, CI — then offers to fix the boring parts:

```
~/Projects $ gitward
project                   stack     score  activity   issues
---------------------------------------------------------------
todo-cli                  python       15  2026-08-11  no-git, no-license, no-tests, no-ci
paint-tool                rust         45  2026-09-02  no-remote, no-license, no-tests, no-ci
blog                      web          65  2026-11-20  no-tests, no-ci
api                       go           80  2026-11-28  no-ci

audited 4 projects — 1 healthy · 1 warning · 2 critical
top issues: no-tests×3 · no-license×2 · no-ci×3 · no-git×1
fix next: todo-cli (gitward init/publish ~/Projects/todo-cli)
```

From there, one command each:

```sh
gitward init ~/Projects/todo-cli          # git init + .gitignore + first commit
gitward publish ~/Projects/todo-cli --public   # GitHub repo + push
```

## Why

- **Backups you actually do.** A project that was never `git init`-ed or
  never pushed is one `rm -rf` away from gone. gitward makes the boring
  parts a one-liner.
- **Portfolio hygiene.** The score is the difference between "a pile of
  folders" and a portfolio you can show: README, LICENSE, tests, CI.
- **One file, zero dependencies.** Pure python3 + git. Read the whole
  tool in one sitting; `curl` it onto any machine.
- **Safe by default.** `publish` creates **private** repos unless you pass
  `--public`. Tokens are resolved quietly and never printed. Nothing
  touches the network unless you run `publish`.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/tim4087/gitward/main/install.sh | bash
```

(or clone the repo and run `bash install.sh`; the whole tool is the single
file `gitward` — you can just copy it somewhere in your `$PATH`)

Requires: python3 ≥ 3.9, git. `gh` CLI and a GitHub token are optional —
needed only for `publish`.

## The score

| check   | points | what it means                              |
|---------|-------:|--------------------------------------------|
| git     |     25 | the folder is its own git repository       |
| clean   |     10 | no uncommitted changes, no untracked files |
| remote  |     15 | `origin` is set — the code is backed up    |
| pushed  |     10 | upstream configured, nothing local-only    |
| readme  |     10 | a `README*` exists                         |
| license |     10 | a `LICENSE`/`COPYING` exists               |
| tests   |     10 | a `tests/` dir, `test_*.py`, `*.spec.ts`, a `test` script… |
| ci      |     10 | `.github/workflows/*.yml`, `.gitlab-ci.yml`, `Jenkinsfile`… |

80+ is healthy, 50–79 is a warning, below 50 is critical. The stack column
is a best-effort guess (marker files like `Cargo.toml`/`package.json`, then
a dominant-language census).

## Commands

### `gitward audit [paths]` *(default)*

```sh
gitward                          # audit the current folder
gitward audit ~/Projects         # every visible subfolder is a candidate
gitward audit ~/Projects --json  # machine-readable report
gitward audit . --sort activity  # score (default) | name | activity
gitward audit . --loc            # also count lines of code (slower)
gitward audit . --fail-below 50  # exit 1 if anything is below 50 (CI gate)
```

If the path itself is a git repo, it is audited alone; otherwise its
subfolders are. Hidden and tooling folders (`.venv`, `__pycache__`,
`node_modules`…) are skipped.

### `gitward init PATH`

For a plain folder: `git init -b main`, a **stack-aware `.gitignore`**
(11 templates: python, node, rust, go, flutter, c/c++, web, shell…), and the
first commit. An existing `.gitignore` is never overwritten. `--dry-run`
shows the plan.

### `gitward publish PATH`

Creates a GitHub repo and pushes:

```sh
gitward publish ~/Projects/todo-cli               # private repo
gitward publish ~/Projects/todo-cli --public      # public repo
gitward publish ~/Projects/todo-cli --dry-run     # show the plan only
gitward publish ~/Projects/todo-cli --remote git@gitlab.com:me/todo-cli.git
```

- **description** — the first meaningful line of your README (or `-d`)
- **topics** — derived from the stack (or `--topics a b c`)
- refuses a dirty working tree unless `--allow-dirty`
- repo name is sanitized to GitHub's rules (`"GumDash (1-я копия)"` → `GumDash-1`)

Token resolution (first hit wins, never printed):

1. `--token`
2. `GITHUB_TOKEN` / `GH_TOKEN` environment
3. `gh auth token` (if the `gh` CLI is installed)
4. git credential helper entry for `github.com`

`--remote URL` skips the GitHub API entirely and just pushes to any git
remote — self-hosted git, GitLab, or a bare repo on a NAS.

### `gitward doctor`

Checks git, your git identity, `gh`, and whether a token can be resolved —
so `publish` won't surprise you.

## Exit codes

| code | meaning                                        |
|-----:|------------------------------------------------|
|     0 | all good                                        |
|     1 | `audit --fail-below N` triggered, or doctor found problems |
|     2 | usage error / refused to do something risky    |

Handy as a CI gate for your own repos:
`gitward audit . --fail-below 80` fails the build when hygiene slips.

## Tests

98 hermetic tests: no network, no real GitHub, no global git config —
every git operation runs against temporary repositories.

```sh
bash tests/run_tests.sh
```

## License

MIT — see [LICENSE](LICENSE).
