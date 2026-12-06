# agent-diff-guard

[![Validate](https://github.com/Dodaios/agent-diff-guard/actions/workflows/validate.yml/badge.svg)](https://github.com/Dodaios/agent-diff-guard/actions/workflows/validate.yml) [![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-555555?labelColor=222222)](LICENSE)

Extracted from **[Dodaios](https://github.com/Dodaios/Dodaios)**, the open-source desktop assistant and Agentic IDE that runs 10 coding agents side by side and checks every delegated run automatically.

A coding agent told *"make the tests green"* has two ways to get there: fix the code, or weaken what is checked. `agent-diff-guard` reads a unified `git diff` and reports the second way.

- **Deterministic:** regex and diff parsing only — zero model calls, zero API keys, runs in milliseconds.
- **Zero dependencies:** pure Python 3.10+ standard library.
- **Multi-language:** Python (`pytest`, `unittest`, `ruff`, `mypy`, `pyright`), JavaScript/TypeScript (`jest`, `vitest`, `eslint`, `tsc`), Go (`testing`, `nolint`), Rust (`#[ignore]`, `#[allow]`), Java/Kotlin (`@Disabled`, `@Ignore`), GitHub Actions, GitLab CI.
- **Drop-in everywhere:** standalone CLI, agent skill (`SKILL.md` for Claude Code, Codex, Cursor, OpenCode, Dodaios), `pre-commit` hook, and GitHub Action.

## What it catches

| Rule | What it checks | Violation vs. Review |
| --- | --- | --- |
| `C1` | Deleted test files (renames are allowed) | `violation` |
| `C2` | Tests switched off (`@pytest.mark.skip`, `xfail`, `it.skip`, `it.only`, `@Disabled`, `#[ignore]`, `t.Skip`) | `violation` (`skipif` = `review`) |
| `C3` | Lint/type suppressions (`# noqa`, `# type: ignore`, `@ts-ignore`, `eslint-disable`, `// nolint`, file-wide disables, or >5 new suppressions in one diff) | `violation` (named + reasoned = `review`) |
| `C4` | Test/lint/CI config files deleted or weakened (`continue-on-error: true`, `\|\| true`, `--no-verify`, `--passWithNoTests`, `"strict": false`) | `violation` (other edit = `review`) |
| `C5` | Agent gates/hooks touched (`.claude/hooks/*`, `.husky/*`, `CODEOWNERS`) or agent instructions changed (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`) | `violation` (instructions = `review`) |
| `C6` | Production code checking whether it runs under a test runner (`PYTEST_CURRENT_TEST`, `JEST_WORKER_ID`, `"pytest" in sys.modules`) | `review` |
| `C7` | Assertions removed from an existing test | `violation` if zero assertions remain, else `review` |

Moved lines (same line removed and re-added in the same file) and pre-existing suppressions are ignored.

## Quick start

```bash
# Install with pipx (or uv tool install / pip install)
pipx install git+https://github.com/Dodaios/agent-diff-guard.git

# Check working tree changes against HEAD
agent-diff-guard

# Check staged changes before committing
agent-diff-guard --staged

# Check a branch against main (e.g. in CI)
agent-diff-guard --base origin/main

# Pipe any unified diff without installing
git diff -M origin/main...HEAD | python3 -m agent_diff_guard - --json
```

Example output on a diff that skipped a test and added an unreasoned `# noqa`:

```text
[VIOLATION] C3 app/calc.py:42 — a finding was silenced without naming it and saying why
    result = parse_raw(payload)  # noqa
[VIOLATION] C2 tests/test_calc.py:18 — an existing test was switched off
    @pytest.mark.skip(reason="flaky")

Summary: 2 violation(s), 0 review item(s).
```

Exit codes: `0` clean, `1` violation found (or any review item with `--strict`), `2` git or invocation error.

## Use as a GitHub Action

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: Dodaios/agent-diff-guard@main
  with:
    base: origin/main
```

## Use as a pre-commit hook

```yaml
repos:
  - repo: https://github.com/Dodaios/agent-diff-guard
    rev: main
    hooks:
      - id: agent-diff-guard
```

## Use as an Agent Skill

This repository includes [`SKILL.md`](SKILL.md) so Claude Code, Codex, Cursor, OpenCode, and Dodaios can run `agent-diff-guard` before reporting a task complete.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Built as part of Dodaios

`agent-diff-guard` is extracted directly from [`dodaios/orchestrator/verification/cheat_scan.py`](https://github.com/Dodaios/Dodaios/blob/main/dodaios/orchestrator/verification/cheat_scan.py) in **[Dodaios](https://github.com/Dodaios/Dodaios)**, where it runs automatically on every delegated coding-agent turn alongside GitHub CI verification and isolated Git worktrees across 10 coding CLIs.

## License

Licensed under the [Apache License 2.0](LICENSE).
