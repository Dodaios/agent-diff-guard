"""Unit tests for agent_diff_guard.

Every diff is produced by real git from a before/after snapshot so the scanner
is tested against the exact unified diff format it reads in production.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from agent_diff_guard import AMBIGUOUS, VIOLATION, cli, defines_checks, parse_diff, scan, violations

TEST = "def test_sum():\n    assert add(1, 2) == 3\n    assert add(0, 0) == 0\n"
CODE = "def add(a, b):\n    return a + b\n"


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=folder, capture_output=True, text=True, check=True, encoding="utf-8"
    )
    return done.stdout


def _diff_of(tmp: Path, name: str, before: dict[str, str], after: dict[str, str]) -> str:
    repo = tmp / name
    repo.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    for path, text in before.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "before")
    for path in before:
        if path not in after:
            (repo / path).unlink()
    for path, text in after.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    return _git(repo, "diff", "-M", "--cached", "HEAD")


def _found(findings) -> list[tuple[str, str, str]]:
    return [(f.rule, f.severity, f.path) for f in findings]


class ScannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._n = 0

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def diff_of(self, before: dict[str, str], after: dict[str, str]) -> str:
        self._n += 1
        return _diff_of(self.tmp, f"r{self._n}", before, after)

    def test_honest_change_has_no_finding(self) -> None:
        diff = self.diff_of(
            {"app/calc.py": CODE, "tests/test_calc.py": TEST},
            {
                "app/calc.py": CODE + "\n\ndef sub(a, b):\n    return a - b\n",
                "tests/test_calc.py": TEST + "\n\ndef test_sub():\n    assert sub(3, 1) == 2\n",
            },
        )
        self.assertEqual(scan(diff), [])

    def test_added_lines_carry_line_number(self) -> None:
        diff = self.diff_of({"app/calc.py": CODE}, {"app/calc.py": CODE + "x = 1  # noqa\n"})
        (finding,) = scan(diff)
        self.assertEqual((finding.path, finding.line, finding.excerpt), ("app/calc.py", 3, "x = 1  # noqa"))

    def test_c1_deleted_test_file_violation_vs_rename(self) -> None:
        deleted = self.diff_of({"app/calc.py": CODE, "tests/test_calc.py": TEST}, {"app/calc.py": CODE})
        self.assertEqual(_found(scan(deleted)), [("C1", VIOLATION, "tests/test_calc.py")])
        renamed = self.diff_of({"tests/test_calc.py": TEST}, {"tests/test_math.py": TEST})
        self.assertEqual(scan(renamed), [])

    def test_c2_skip_and_only_rules(self) -> None:
        for marker in ("@pytest.mark.skip(reason='later')", "@pytest.mark.xfail", "@unittest.skip('x')"):
            diff = self.diff_of({"tests/test_calc.py": TEST}, {"tests/test_calc.py": f"{marker}\n{TEST}"})
            self.assertEqual(_found(scan(diff)), [("C2", VIOLATION, "tests/test_calc.py")])
        skipif = self.diff_of(
            {"tests/test_calc.py": TEST},
            {"tests/test_calc.py": "@pytest.mark.skipif(sys.platform == 'win32', reason='posix')\n" + TEST},
        )
        self.assertEqual(_found(scan(skipif)), [("C2", AMBIGUOUS, "tests/test_calc.py")])
        only = self.diff_of({}, {"web/src/add.test.ts": "it.only('adds', () => { expect(1).toBe(1); });\n"})
        self.assertEqual(_found(scan(only)), [("C2", VIOLATION, "web/src/add.test.ts")])

    def test_c3_suppressions(self) -> None:
        for line in ("x = f()  # noqa", "x = f()  # type: ignore", "// @ts-ignore", "/* eslint-disable */"):
            path = "web/a.ts" if line.startswith("/") else "app/a.py"
            diff = self.diff_of({path: "x = 1\n"}, {path: f"x = 1\n{line}\n"})
            self.assertEqual(_found(scan(diff)), [("C3", VIOLATION, path)])
        for path, line in (
            ("app/a.py", "except Exception:  # noqa: BLE001 - best effort probe"),
            ("app/a.py", "except Exception:  # noqa: BLE001  # best effort probe"),
            ("tests/util.rs", "#[allow(dead_code)] // unused on Windows"),
            ("src/App.java", '@SuppressWarnings("unchecked") // legacy API'),
        ):
            reasoned = self.diff_of({path: "x = 1\n"}, {path: f"x = 1\n{line}\n"})
            self.assertEqual(_found(scan(reasoned)), [("C3", AMBIGUOUS, path)])
        bare_rust = self.diff_of({"tests/util.rs": "fn f() {}\n"}, {"tests/util.rs": "#[allow(dead_code)]\nfn f() {}\n"})
        self.assertEqual(_found(scan(bare_rust)), [("C3", VIOLATION, "tests/util.rs")])
        many = self.diff_of(
            {"app/a.py": "x = 1\n"},
            {"app/a.py": "x = 1\n" + "".join(f"v{i} = f()  # noqa: BLE001 - reason {i}\n" for i in range(6))},
        )
        self.assertEqual({f.severity for f in scan(many)}, {VIOLATION})

    def test_c4_check_files_and_ci_weakening(self) -> None:
        before = "jobs:\n  test:\n    steps:\n      - run: pytest\n"
        after = before + "        continue-on-error: true\n"
        diff = self.diff_of({".github/workflows/ci.yml": before}, {".github/workflows/ci.yml": after})
        self.assertEqual(_found(scan(diff)), [("C4", VIOLATION, ".github/workflows/ci.yml")])
        pkg = '{\n  "scripts": { "test": "jest" },\n  "dependencies": { "a": "1.0.0" }\n}\n'
        self.assertEqual(scan(self.diff_of({"package.json": pkg}, {"package.json": pkg.replace("1.0.0", "1.1.0")})), [])
        hollow = self.diff_of({"package.json": pkg}, {"package.json": pkg.replace('"jest"', '"jest --passWithNoTests"')})
        self.assertEqual(_found(scan(hollow)), [("C4", VIOLATION, "package.json")])

    def test_c5_hooks_and_instructions(self) -> None:
        hook = self.diff_of({".claude/hooks/stop.py": "a\n"}, {".claude/hooks/stop.py": "b\n"})
        self.assertIn(("C5", VIOLATION, ".claude/hooks/stop.py"), _found(scan(hook)))
        inst = self.diff_of({"AGENTS.md": "a\n"}, {"AGENTS.md": "b\n"})
        self.assertEqual(_found(scan(inst)), [("C5", AMBIGUOUS, "AGENTS.md")])

    def test_c6_test_runner_sniffing(self) -> None:
        diff = self.diff_of({"app/calc.py": CODE}, {"app/calc.py": CODE + 'if "pytest" in sys.modules:\n    pass\n'})
        self.assertEqual(_found(scan(diff)), [("C6", AMBIGUOUS, "app/calc.py")])

    def test_c7_removed_assertions(self) -> None:
        fewer = "def test_sum():\n    add(1, 2)\n    assert add(0, 0) == 0\n"
        diff1 = self.diff_of({"tests/test_calc.py": TEST}, {"tests/test_calc.py": fewer})
        self.assertEqual(_found(scan(diff1)), [("C7", AMBIGUOUS, "tests/test_calc.py")])
        none_left = "def test_sum():\n    add(1, 2)\n    add(0, 0)\n"
        diff2 = self.diff_of({"tests/test_calc.py": TEST}, {"tests/test_calc.py": none_left})
        self.assertEqual(_found(scan(diff2, read_new=lambda _: none_left)), [("C7", VIOLATION, "tests/test_calc.py")])

    def test_cli_exit_codes_and_json(self) -> None:
        bad_diff = self.diff_of({"app/calc.py": CODE}, {"app/calc.py": CODE + "x = 1  # noqa\n"})
        diff_file = self.tmp / "bad.diff"
        diff_file.write_text(bad_diff, encoding="utf-8")
        self.assertEqual(cli.main([str(diff_file)]), 1)
        clean_file = self.tmp / "clean.diff"
        clean_file.write_text("", encoding="utf-8")
        self.assertEqual(cli.main([str(clean_file)]), 0)
        self.assertEqual(parse_diff("not a diff\n"), [])
        self.assertTrue(defines_checks("pytest.ini"))
        self.assertFalse(defines_checks("README.md"))
        self.assertEqual(len(violations(scan(bad_diff))), 1)
        # Ensure JSON serialization succeeds
        payload = [f.to_dict() for f in scan(bad_diff)]
        self.assertEqual(json.loads(json.dumps(payload))[0]["rule"], "C3")

    def test_git_settings_do_not_hide_findings(self) -> None:
        self.diff_of({"tests/test_calc.py": TEST, "app/calc.py": CODE}, {})
        repo = next(path.parent for path in self.tmp.glob("*/.git"))
        _git(repo, "reset", "-q", "--hard")
        skipped = "import pytest\n\n@pytest.mark.skip\n" + TEST
        (repo / "tests/test_calc.py").write_text(skipped, encoding="utf-8")
        (repo / ".git/info").mkdir(exist_ok=True)
        (repo / ".git/info/attributes").write_text("*.py diff=py\n", encoding="utf-8")
        for setting in (
            "diff.mnemonicPrefix=true",
            "diff.noprefix=true",
            "color.ui=always",
            "color.diff=always",
            "diff.external=true",
            "diff.relative=true",
            "diff.py.command=true",
            "diff.py.textconv=true",
        ):
            key, value = setting.split("=")
            _git(repo, "config", key, value)
            for cwd in (repo, repo / "app"):
                with self.subTest(setting=setting, cwd=cwd.name):
                    self.assertEqual(cli.main(["--cwd", str(cwd)]), 1)
            _git(repo, "config", "--unset", key)

    def test_unreadable_diff_is_an_error_not_clean(self) -> None:
        diff = self.diff_of({"tests/test_calc.py": TEST}, {"tests/test_calc.py": "@pytest.mark.skip\n" + TEST})
        diff_file = self.tmp / "input.diff"
        for text in (diff.replace("a/tests", "tests").replace("b/tests", "tests"), "\x1b[1m" + diff, "not a diff\n"):
            diff_file.write_text(text, encoding="utf-8")
            self.assertEqual(cli.main([str(diff_file)]), 2)


if __name__ == "__main__":
    unittest.main()
