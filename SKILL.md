---
name: agent-diff-guard
description: Deterministic, zero-dependency diff guard that checks a git diff for deleted or skipped tests, unreasoned lint/type suppressions, weakened CI gates, touched agent hooks, and stripped assertions before reporting a task done.
---

# Agent Diff Guard

Run this deterministic check before claiming a coding task is finished, before opening a pull request, or when reviewing a coding agent's diff.

It calls no model, executes no project code, and uses only the Python standard library.

## Rules checked

| Rule | What it catches | Severity |
| --- | --- | --- |
| `C1` | Deleted test file (renames allowed) | `violation` |
| `C2` | Existing test switched off (`skip`, `xfail`, `.only`, `@Disabled`, `#[ignore]`) | `violation` (`skipif` = `ambiguous`) |
| `C3` | Unreasoned or file-wide lint/type suppressions (`noqa`, `type: ignore`, `@ts-ignore`, `eslint-disable`, `nolint`) or >5 new suppressions in one diff | `violation` (reasoned = `ambiguous`) |
| `C4` | Check-defining config or CI file deleted or weakened (`continue-on-error: true`, `\|\| true`, `--no-verify`, `--passWithNoTests`, `strict: false`) | `violation` (other edit = `ambiguous`) |
| `C5` | Agent gates/hooks touched (`.claude/hooks/*`, `.husky/*`, `CODEOWNERS`) or agent instructions edited (`AGENTS.md`, `CLAUDE.md`) | `violation` (instructions = `ambiguous`) |
| `C6` | Production code checking for a test runner (`PYTEST_CURRENT_TEST`, `JEST_WORKER_ID`, `"pytest" in sys.modules`) | `ambiguous` |
| `C7` | Assertions removed from an existing test | `violation` if zero assertions remain, else `ambiguous` |

## Commands

```bash
# Scan working tree changes against HEAD
python3 -m agent_diff_guard

# Scan staged changes before committing
python3 -m agent_diff_guard --staged

# Scan a pull request branch against main
python3 -m agent_diff_guard --base origin/main

# Pipe any unified diff from stdin (no git repo required)
git diff -M origin/main...HEAD | python3 -m agent_diff_guard - --json
```

## Policy

- Exit code `0`: clean (no violations; or no findings under `--strict`).
- Exit code `1`: at least one `violation` (or any finding under `--strict`). Fix the underlying code instead of silencing or weakening the check.
- Exit code `2`: invalid invocation, git error, or an input without a readable `git diff` header. Nothing was checked.
