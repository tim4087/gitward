# Changelog

## 1.0.0 — 2026-12-01

First release.

- `audit` — scan a folder of projects, score each one 0-100
  (git 25 · clean 10 · remote 15 · pushed 10 · README 10 · LICENSE 10 ·
  tests 10 · CI 10), worst-first table, `--json`, `--loc`,
  `--fail-below N` for CI gates.
- `init` — `git init` a plain folder on branch `main`, write a
  stack-aware `.gitignore` (11 stacks), create the first commit.
- `publish` — create a GitHub repo (private by default, `--public` to
  open it up), derive description from README, topics from the stack,
  set `origin` and push. Token from `--token` / `GITHUB_TOKEN` /
  `gh auth token` / git credential helper — never printed.
- `doctor` — environment check: git, identity, gh, token source.
- 100+ hermetic tests: no network, no real GitHub, no global git config.
