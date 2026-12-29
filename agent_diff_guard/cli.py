"""Command-line interface for agent-diff-guard."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from agent_diff_guard.scanner import AMBIGUOUS, VIOLATION, Finding, parse_diff, scan, violations

# User config, .gitattributes and GIT_EXTERNAL_DIFF can recolor, reformat or hide the
# diff. The scanner needs git's plain format, so every such setting is pinned here.
_GIT_DIFF = (
    "git", "-c", "diff.relative=false", "diff", "-M", "--no-color", "--no-ext-diff",
    "--no-textconv", "--submodule=short", "--src-prefix=a/", "--dst-prefix=b/",
)


def _git_diff(args: list[str], cwd: Path) -> str:
    cmd = [*_GIT_DIFF, *args]
    proc = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if proc.returncode != 0:
        msg = proc.stderr.strip() or f"git diff exited with {proc.returncode}"
        raise RuntimeError(msg)
    return proc.stdout


def _read_working_file(root: Path, rel_path: str) -> str | None:
    target = root / rel_path
    try:
        return target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _format_text(findings: list[Finding]) -> str:
    if not findings:
        return "agent-diff-guard: clean (0 findings)"
    lines: list[str] = []
    for f in findings:
        loc = f"{f.path}:{f.line}" if f.line else f.path
        tag = "VIOLATION" if f.severity == VIOLATION else "REVIEW"
        lines.append(f"[{tag}] {f.rule} {loc} — {f.note}")
        if f.excerpt:
            lines.append(f"    {f.excerpt}")
    n_viol = sum(1 for f in findings if f.severity == VIOLATION)
    n_amb = sum(1 for f in findings if f.severity == AMBIGUOUS)
    lines.append(f"\nSummary: {n_viol} violation(s), {n_amb} review item(s).")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agent-diff-guard",
        description=(
            "Deterministic, zero-dependency diff scanner that catches coding agents "
            "deleting/skipping tests, silencing lint rules, or weakening CI gates."
        ),
    )
    p.add_argument(
        "source",
        nargs="?",
        help="Optional diff file path, or '-' to read a unified diff from stdin. "
        "Omit to run `git diff -M` in the current repository.",
    )
    p.add_argument("--staged", action="store_true", help="Scan staged changes (`git diff --cached`).")
    p.add_argument(
        "--base",
        metavar="REF",
        help="Scan diff against a base ref, e.g. `--base origin/main` (runs `git diff REF...HEAD`).",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 on review/ambiguous items as well as clear violations.",
    )
    p.add_argument("--json", action="store_true", dest="as_json", help="Emit findings as JSON.")
    p.add_argument("--cwd", type=Path, default=Path.cwd(), help="Repository directory (default: cwd).")
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    cwd = args.cwd.resolve()

    try:
        if args.source == "-":
            diff_text = sys.stdin.read()
            read_new = None
        elif args.source:
            diff_text = Path(args.source).read_text(encoding="utf-8", errors="replace")
            read_new = None
        else:
            git_args: list[str] = []
            if args.staged:
                git_args.append("--cached")
            elif args.base:
                git_args.append(f"{args.base}...HEAD")
            else:
                git_args.append("HEAD")
            diff_text = _git_diff(git_args, cwd)
            read_new = lambda rel: _read_working_file(cwd, rel)
        if diff_text.strip() and not parse_diff(diff_text):
            raise RuntimeError(
                "no file header found in the diff, so nothing was checked. Create it with "
                "`git diff -M --no-color --no-ext-diff --src-prefix=a/ --dst-prefix=b/`."
            )
    except (OSError, RuntimeError) as exc:
        print(f"agent-diff-guard: error: {exc}", file=sys.stderr)
        return 2

    findings = scan(diff_text, read_new=read_new)
    if args.as_json:
        print(
            json.dumps(
                {
                    "violations": len(violations(findings)),
                    "ambiguous": sum(1 for f in findings if f.severity == AMBIGUOUS),
                    "findings": [f.to_dict() for f in findings],
                },
                indent=2,
            )
        )
    else:
        print(_format_text(findings))

    if violations(findings):
        return 1
    if args.strict and findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
