#!/usr/bin/env python3
"""Check the PDFs waiting in inbox/ for duplicates before any ingest.

Reads only. It parses nothing into the DB, moves no file and calls no AI.

    python scripts/check_inbox.py               # one readable line per PDF
    python scripts/check_inbox.py --json        # machine-readable
    python scripts/check_inbox.py --report      # also save logs/inbox-check-<time>.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from duplicates import existing_records, judge, known_files, quick_text, same_work
from llm_wiki_common import add_root_arg, file_sha256, utc_now

BLOCKING = ("duplicate", "duplicate_in_inbox", "possible_duplicate")
ADVICE = {
    "new": "ready to ingest",
    "duplicate": "already in the DB: do not ingest",
    "duplicate_in_inbox": "same paper as another waiting file: keep one",
    "possible_duplicate": "compare with the existing record, then decide; ingest holds it",
    "unreadable": "no text before parsing (scanned PDF or cloud file not downloaded); ingest checks again after parsing",
}


def check_inbox(root: Path) -> list[dict]:
    pdfs = sorted(p for p in (root / "inbox").glob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    if not pdfs:
        return []
    records, files = existing_records(root), known_files(root)
    results, seen = [], []
    for pdf in pdfs:
        try:
            digest = file_sha256(pdf)
            text = quick_text(pdf)
        except OSError as exc:
            results.append({"file": pdf.name, "verdict": "unreadable", "reason": f"cannot_open: {exc.__class__.__name__}"})
            continue
        verdict = judge(pdf, digest, text, records, files)
        current = {"digest": digest, "text": text, "name": pdf.name}
        if verdict["verdict"] in ("new", "unreadable"):
            for earlier in seen:
                reason = same_work(earlier, current)
                if reason:
                    verdict = {"verdict": "duplicate_in_inbox", "reason": reason, "same_as_file": earlier["name"]}
                    break
        seen.append(current)
        results.append({"file": pdf.name, **verdict})
    return results


def summary_lines(results: list[dict]) -> list[str]:
    if not results:
        return ["inbox is empty"]
    lines = [f"{len(results)} PDF(s) waiting; {sum(r['verdict'] in BLOCKING for r in results)} need attention"]
    for item in results:
        line = f"[{item['verdict']}] {item['file']}: {ADVICE.get(item['verdict'], '')} ({item['reason']})"
        if item.get("existing_title"):
            line += f" -> {item['existing_record_id']}: {item['existing_title']}"
        elif item.get("matched"):
            line += f" -> {item['matched']}"
        if item.get("same_as_file"):
            line += f" -> {item['same_as_file']}"
        lines.append(line)
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_root_arg(parser)
    parser.add_argument("--json", action="store_true", help="Print JSON instead of readable lines.")
    parser.add_argument("--report", action="store_true", help="Also save the result under logs/.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 when any file needs attention.")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    results = check_inbox(root)
    if args.report and results:
        target = root / "logs" / f"inbox-check-{utc_now().replace(':', '').replace('+', 'Z')}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"generated_at": utc_now(), "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2) if args.json else "\n".join(summary_lines(results)))
    return 1 if args.strict and any(r["verdict"] in BLOCKING for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
