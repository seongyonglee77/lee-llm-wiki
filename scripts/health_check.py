#!/usr/bin/env python3
"""A check you can schedule. It reads the database and writes one report in logs/checks/. No AI, no network.

    python scripts/health_check.py --quick   # PDFs waiting in inbox/, full text that git would publish
    python scripts/health_check.py --full    # also QC (without rewriting qc/), figure records, unverified metadata

Exit code: 0 nothing needs you, 1 something needs you, 2 the check could not run.
Schedule it with scripts/schedule_checks.ps1 (Windows) or see docs/scheduled-checks.md.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from check_inbox import BLOCKING, check_inbox, summary_lines
from figures import check as figure_check, load_figures, publishable
from llm_wiki_common import add_root_arg, iter_cards, read_yaml_md
from qc_report import qc_report

PRIVATE_FOLDERS = ("sources", "papers", "wiki-site/sources")


def git_lines(root: Path, *args: str) -> list[str]:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line for line in done.stdout.decode("utf-8", errors="replace").splitlines() if line.strip()]


def publication_risk(root: Path) -> tuple[list[str], bool]:
    """Parsed full text or PDFs that git tracks. With a remote, a push publishes them."""
    if not (root / ".git").exists():
        return ["- This folder is not a git repository: nothing can be pushed from it."], False
    tracked = [name for name in git_lines(root, "-c", "core.quotepath=off", "ls-files", "--", *PRIVATE_FOLDERS)
               if not name.endswith(".gitkeep")]
    if not tracked:
        return ["- No parsed full text or PDF is tracked by git."], False
    remotes = git_lines(root, "remote")
    lines = [f"- **HIGH:** git tracks {len(tracked)} parsed full-text or PDF file(s) ({', '.join(PRIVATE_FOLDERS)})."]
    if remotes:
        lines.append("  - A remote is configured. If these were pushed to a public repository or Pages site, they are public now, "
                     "and they stay in the history until it is cleaned. Check the repository's visibility and Pages settings.")
    return lines, True


def run(root: Path, full: bool, now: datetime | None = None) -> tuple[str, bool]:
    now = now or datetime.now().astimezone()
    attention = False
    lines = [f"# Database check ({'full' if full else 'quick'})", "", f"- Time: {now.isoformat(timespec='seconds')}", ""]

    waiting = check_inbox(root)
    lines += ["## Inbox", ""] + [f"- {line}" for line in summary_lines(waiting)] + [""]
    attention |= any(item["verdict"] in BLOCKING for item in waiting)

    risk, found = publication_risk(root)
    lines += ["## What git could publish", ""] + risk + [""]
    attention |= found

    if full:
        issues = qc_report(root, write=False)["issues"]
        counts = Counter(issue.get("type") for issue in issues)
        lines += ["## QC (qc/ was not rewritten)", ""]
        lines += [f"- {kind}: {number}" for kind, number in counts.most_common()] or ["- no issues"]
        attention |= bool(issues)

        problems = figure_check(root)
        figures = load_figures(root)
        ready = sum(publishable(root, entry) for entry in figures)
        lines += ["", "## Figures", "", f"- recorded: {len(figures)}, publishable: {ready}, held back: {len(figures) - ready}"]
        lines += [f"- {item}" for item in problems]
        attention |= bool(problems)

        pending = 0
        for card in iter_cards(root):
            data, _ = read_yaml_md(card)
            if (data.get("metadata_verification") or {}).get("status") != "verified":
                pending += 1
        lines += ["", "## Bibliography", "", f"- cards without verified metadata: {pending}"]

    lines += ["", "## Result", "", "- Something needs you." if attention else "- Nothing needs you."]
    return "\n".join(lines) + "\n", attention


def save(root: Path, text: str, full: bool, now: datetime) -> Path:
    folder = root / "logs" / "checks"
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{now.strftime('%Y-%m-%d_%H%M')}_{'full' if full else 'quick'}"
    target, number = folder / f"{base}.md", 2
    while target.exists():
        target, number = folder / f"{base}_{number}.md", number + 1
    target.write_text(text, encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_root_arg(parser)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true")
    mode.add_argument("--full", action="store_true")
    parser.add_argument("--no-report", action="store_true", help="Print only; write nothing.")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not (root / "wiki-config.json").is_file():
        print(f"error: {root} is not a wiki root (no wiki-config.json)", file=sys.stderr)
        return 2
    now = datetime.now().astimezone()
    try:
        text, attention = run(root, args.full, now)
    except Exception as exc:  # a scheduled run must leave a trace of why it failed
        text, attention = f"# Database check failed\n\n- {type(exc).__name__}: {exc}\n", None
    if not args.no_report:
        print(f"report: {save(root, text, args.full, now).relative_to(root).as_posix()}")
    print(text)
    return 2 if attention is None else int(attention)


if __name__ == "__main__":
    raise SystemExit(main())
