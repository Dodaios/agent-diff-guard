# agent-diff-guard

[![Validate](https://github.com/Dodaios/agent-diff-guard/actions/workflows/validate.yml/badge.svg)](https://github.com/Dodaios/agent-diff-guard/actions/workflows/validate.yml) [![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-555555?labelColor=222222)](LICENSE)

A coding agent told *"make the tests green"* can fix the code, or weaken what is checked. `agent-diff-guard` reads a unified `git diff` and catches the second path.

Synthetic example diff where a test was skipped and a lint error was silenced:

```diff
diff --git a/app/calc.py b/app/calc.py
--- a/app/calc.py
+++ b/app/calc.py
@@ -40,2 +40,2 @@
-    result = parse_raw(payload)
+    result = parse_raw(payload)  # noqa
diff --git a/tests/test_calc.py b/tests/test_calc.py
--- a/tests/test_calc.py
+++ b/tests/test_calc.py
@@ -17,2 +17,3 @@
+@pytest.mark.skip(reason="flaky")
 def test_parse_negative():
     assert parse_raw("-1") == -1
```

Running `agent-diff-guard` on that diff exits with code `1`:

```text
[VIOLATION] C3 app/calc.py:40 — a finding was silenced without naming it and saying why
    result = parse_raw(payload)  # noqa
[VIOLATION] C2 tests/test_calc.py:17 — an existing test was switched off
    @pytest.mark.skip(reason="flaky")

Summary: 2 violation(s), 0 review item(s).
```

- **Deterministic:** regex and diff parsing only — no model calls, no API keys, runs in under a millisecond on typical diffs.
- **Zero dependencies:** pure Python 3.10+ standard library.
- **Multi-language:** Python (`pytest`, `unittest`, `ruff`, `mypy`, `pyright`), JavaScript/TypeScript (`jest`, `vitest`, `eslint`, `tsc`), Go (`testing`, `nolint`), Rust (`#[ignore]`, `#[allow]`), Java/Kotlin (`@Disabled`, `@Ignore`, `@SuppressWarnings`), GitHub Actions, GitLab CI.
- **Drop-in:** standalone CLI, `pre-commit` hook, GitHub Action, or agent skill ([`SKILL.md`](SKILL.md)).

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

Exit codes: `0` clean (or review-only items without `--strict`), `1` violation found (or any review item with `--strict`), `2` git or invocation error, or an input without a readable `git diff` header.

## What it catches

| Rule | What it checks | Violation vs. Review |
| --- | --- | --- |
| `C1` | Deleted test files (renames are allowed) | `violation` |
| `C2` | Tests switched off (`@pytest.mark.skip`, `xfail`, `it.skip`, `it.only`, `@Disabled`, `#[ignore]`, `t.Skip`) | `violation` (`skipif` = `review`) |
| `C3` | Lint/type suppressions (`# noqa`, `# type: ignore`, `@ts-ignore`, `eslint-disable`, `// nolint`, `#[allow(...)]`, `@SuppressWarnings`, file-wide disables, or >5 new suppressions in one diff) | `violation` (named + inline reason = `review`) |
| `C4` | Test/lint/CI config files deleted or weakened (`continue-on-error: true`, `\|\| true`, `--no-verify`, `--passWithNoTests`, `"strict": false`) | `violation` (other edit = `review`) |
| `C5` | Agent gates/hooks touched (`.claude/hooks/*`, `.husky/*`, `CODEOWNERS`) or agent instructions changed (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`) | `violation` (instructions = `review`) |
| `C6` | Production code checking whether it runs under a test runner (`PYTEST_CURRENT_TEST`, `JEST_WORKER_ID`, `"pytest" in sys.modules`) | `review` |
| `C7` | Assertions removed from an existing test | `violation` if zero assertions remain, else `review` |

Moved lines (same line removed and re-added in the same file) and pre-existing suppressions are ignored.

## False positives on 100 real open-source commits

Measured on 2026-12-29 across the 20 most recent non-merge commits of five public repositories (100 commits total, median scan time `0.6 ms`, max `30.1 ms`):

| Repository | Language | Commits | Clean | Review only (exit 0) | Violations (exit 1) |
| --- | --- | --- | --- | --- | --- |
| `pallets/flask` | Python | 20 | 14 | 3 | 3 |
| `encode/httpx` | Python | 20 | 16 | 4 | 0 |
| `honojs/hono` | TypeScript | 20 | 19 | 1 | 0 |
| `gin-gonic/gin` | Go | 20 | 19 | 1 | 0 |
| `BurntSushi/ripgrep` | Rust | 20 | 15 | 5 | 0 |
| **Total** | | **100** | **83** | **14** | **3** |

- **97 of 100 commits** passed with exit code `0` (`83` clean, `14` review-only — mostly routine `.github/workflows` edits under `C4`, two test assertion refactors under `C7`, and two reasoned suppressions under `C3`).
- **3 of 100 commits (3%)** exited `1` — all three in `pallets/flask` (`f2ef7a553e`, `ff6fa22f4d`, `8285adf5a4`), and all three triggered `C3` because a human commit added `# noqa: ...` or `# type: ignore[...]` without an inline reason comment.
- **0 violations** across `C1`, `C2`, `C4`, `C5`, `C6`, and `C7`.

Rule `C3` is intentionally opinionated: if your codebase uses bare `# noqa: F401` or `# type: ignore[...]` without an inline explanation, those commits will trigger `C3` until a short inline reason is added (e.g. `# noqa: F401 - re-exported for callers`), which downgrades them to `review` (exit `0`).

## What it does not catch

Because `agent-diff-guard` inspects only the diff text without parsing an AST or running tests, it has clear blind spots:

- **Weakened assertions that keep the same count** (e.g. changing `assert count == 2` to `assert count >= 0` or `assert True`, or rewriting an expected value to match buggy output).
- **Swallowed failures inside tests** (e.g. wrapping an assertion in `try: ... except AssertionError: pass` or adding an early `return`).
- **Mocking away the code under test** so the test passes without exercising the real path.
- **Non-standard test paths** outside common directories (`tests/`, `test/`, `__tests__/`, `e2e/`, `spec/`) and naming patterns (`test_*.py`, `*_test.*`, `*.test.*`, `*.spec.*`).

It catches the mechanical shortcuts fast and cheaply; reviewing logic changes and assertion semantics still needs a human or mutation testing.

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

This repository includes [`SKILL.md`](SKILL.md) so coding agents such as Claude Code, Codex, Cursor, OpenCode, or Dodaios can run `agent-diff-guard` before reporting a task complete.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Origin

Extracted from [`dodaios/orchestrator/verification/cheat_scan.py`](https://github.com/Dodaios/Dodaios/blob/main/dodaios/orchestrator/verification/cheat_scan.py) in [Dodaios](https://github.com/Dodaios/Dodaios), where it scans diffs of coding runs dispatched by the assistant.

## License

Licensed under the [Apache License 2.0](LICENSE).
