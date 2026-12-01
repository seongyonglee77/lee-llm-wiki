from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from llm_wiki_common import add_root_arg, load_registry
from synthesis_map import CATEGORIES
from zone_terms import update_zone_lists

# Zones added after the first release: older databases get the folder and its introduction on the next rebuild.
NEW_ZONE_INTROS = {
    "theories": """# Theories

Theory pages are for the big, named theories and theoretical frameworks that papers in this DB build on,
such as teacher agency, self-directed learning or activity theory. Narrower ideas belong in `concepts/`.
A page is created at ingest when a paper first uses the theory; the list below and the papers on each
page are kept up to date automatically. `templates/template-wiki-theory.md` shows how to develop a page.
""",
    "methods": """# Methods

Method pages are for the research designs and analysis approaches that papers in this DB actually used.
A page is created at ingest when a paper first uses the method; the list below and the papers on each
page are kept up to date automatically. `templates/template-wiki-method.md` shows how to develop a page.
""",
}


def build_indexes(root: Path) -> None:
    rows = load_registry(root)
    (root / "indexes").mkdir(exist_ok=True)
    (root / "indexes" / "records.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Paper Index", ""]
    for row in rows:
        stem = row.get("stem", "")
        title = row.get("title") or stem
        key = row.get("citation_key", "")
        status = row.get("metadata_status", "open")
        lines.append(f"- [[../wiki/{stem}|{title}]] - `@{key}` - `{status}`")
    (root / "indexes" / "papers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    _ensure_wiki_navigation_indexes(root)
    update_zone_lists(root)


def _ensure_wiki_navigation_indexes(root: Path) -> None:
    """Keep curated introductions, but append any newly created local pages."""
    for category in CATEGORIES:
        folder = root / "wiki" / category
        index = folder / "index.md"
        if category in NEW_ZONE_INTROS and (root / "wiki").is_dir() and not index.exists():
            folder.mkdir(exist_ok=True)
            index.write_text(NEW_ZONE_INTROS[category], encoding="utf-8")
        if not folder.exists() or not index.exists():
            continue
        text = index.read_text(encoding="utf-8")
        additions = []
        for page in sorted(folder.glob("*.md")):
            if page.name == "index.md":
                continue
            stem = page.stem
            if not re.search(rf"\[\[{re.escape(stem)}(?:\||\]\])", text):
                additions.append(f"- [[{stem}|{page.stem.replace('-', ' ')}]]")
        if additions:
            index.write_text(text.rstrip() + "\n\n## Pages\n\n" + "\n".join(additions) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    add_root_arg(parser)
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    build_indexes(root)
    print("indexes built")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
