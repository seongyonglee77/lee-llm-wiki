"""Theory and method zones: every summarized paper says which theories and methods it uses.

The agent names them in the summary evidence JSON. This module checks each quotation against the
parsed source, reuses an existing page when the name or an alias matches, creates the page (with the
agent's definition) when it is new, and records the links in registry/synthesis-links.json. The
renderers then list the papers on each page and the pages on each zone index. No LLM is called here.

    python scripts/zone_terms.py list [theories|methods]    # names to reuse, with paper counts
    python scripts/zone_terms.py check                      # papers that still have no theory/method entry
    python scripts/zone_terms.py apply --file tags.json     # tag papers that were summarized earlier
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from llm_wiki_common import add_root_arg, iter_cards, read_yaml_md

ZONES = ("theories", "methods")
SINGULAR = {"theories": "theory", "methods": "method"}
LIST_START = "<!-- GENERATED:ZONE-LIST:START -->"
LIST_END = "<!-- GENERATED:ZONE-LIST:END -->"
DEFINITION_HEADING = {
    "en": {"theories": "## What it explains", "methods": "## What question it answers"},
    "ko": {"theories": "## 무엇을 설명하는가", "methods": "## 어떤 질문에 답하는가"},
}


def _singular(word: str) -> str:
    if len(word) <= 3:
        return word
    if word.endswith("yses"):
        return word[:-2] + "is"  # analyses -> analysis
    if word.endswith("ies"):
        return word[:-3] + "y"  # theories -> theory
    if word.endswith(("shes", "ches", "sses", "xes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "is", "us")):
        return word[:-1]
    return word


def term_key(name: str) -> str:
    """Compare names without case, punctuation or a plural ending."""
    words = re.sub(r"[^\w]+", " ", str(name).casefold()).split()
    if words:
        words[-1] = _singular(words[-1])
    return " ".join(words)


def term_slug(name: str) -> str:
    return re.sub(r"[^\w]+|_", "-", str(name).casefold()).strip("-")


def _one_line(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return re.sub(r"\s+", " ", value).strip()


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _language(root: Path) -> str:
    try:
        config = json.loads((root / "wiki-config.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return "en"
    return "ko" if str(config.get("wiki_language", "en")).lower() == "ko" else "en"


def load_terms(root: Path, zone: str) -> list[dict[str, Any]]:
    """Existing pages of a zone: slug, title and the names on an optional 'Aliases:' line."""
    terms = []
    for page in sorted((root / "wiki" / zone).glob("*.md")):
        if page.name == "index.md":
            continue
        text = page.read_text(encoding="utf-8")
        title = re.search(r"^# (.+)$", text, re.MULTILINE)
        aliases = re.search(r"^Aliases:\s*(.+)$", text, re.MULTILINE)
        terms.append({"slug": page.stem, "label": title.group(1).strip() if title else page.stem,
                      "aliases": [a.strip() for a in aliases.group(1).split(";") if a.strip()] if aliases else []})
    return terms


def find_term(terms: list[dict[str, Any]], name: str, aliases: list[str] | None = None) -> dict[str, Any] | None:
    wanted = [term_key(name)] + [term_key(a) for a in aliases or []]
    for key in wanted:  # the given name first, then its aliases
        for term in terms:
            if key and key in {term_key(term["label"]), term_key(term["slug"]), *map(term_key, term["aliases"])}:
                return term
    return None


def validate_terms(root: Path, evidence: dict[str, Any], source_body: str) -> dict[str, Any]:
    """Check the theory and method entries of one paper. Writes nothing."""
    result: dict[str, Any] = {}
    for zone in ZONES:
        one = SINGULAR[zone]
        reason_key = f"{zone}_none_reason"
        items, reason = evidence.get(zone), str(evidence.get(reason_key) or "").strip()
        if not items and not reason:
            raise ValueError(
                f"{zone} is required: list each {one} the paper uses as {{name, how_used, quote}}, "
                f"or give {reason_key} when it uses none")
        if items and reason:
            raise ValueError(f"Give either {zone} or {reason_key}, not both")
        if items and not isinstance(items, list):
            raise ValueError(f"{zone} must be a list")
        terms, seen, checked = load_terms(root, zone), set(), []
        for number, item in enumerate(items or [], 1):
            where = f"{zone}[{number}]"
            if not isinstance(item, dict):
                raise ValueError(f"{where} must be an object with name, how_used and quote")
            name = _one_line(item.get("name"), f"{where}.name")
            how_used = _one_line(item.get("how_used"), f"{where}.how_used")
            quote = _one_line(item.get("quote"), f"{where}.quote")
            if _normalise(quote) not in _normalise(source_body):
                raise ValueError(f"Quote for {one} '{name}' was not found in the parsed source")
            aliases = [str(a).strip() for a in item.get("aliases") or [] if str(a).strip()]
            existing = find_term(terms, name, aliases)
            identity = existing["slug"] if existing else term_key(name)
            if identity in seen:
                raise ValueError(f"{where} repeats the {one} '{name}'")
            seen.add(identity)
            definition = str(item.get("definition") or "").strip()
            if not existing:
                if not term_slug(name):
                    raise ValueError(f"{where}.name has no letters to name a page with")
                if len(definition) < 40:
                    known = ", ".join(t["label"] for t in terms) or "none yet"
                    raise ValueError(
                        f"'{name}' is a new {one}: add a definition of one to three sentences, "
                        f"or reuse an existing name ({known})")
            checked.append({"name": name, "how_used": how_used, "quote": quote, "aliases": aliases, "definition": definition})
        result[zone], result[reason_key] = checked, reason
    return result


def create_page(root: Path, zone: str, name: str, definition: str, aliases: list[str]) -> Path:
    page = root / "wiki" / zone / f"{term_slug(name)}.md"
    if page.exists():
        return page
    page.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {name}", ""]
    if aliases:
        lines += [f"Aliases: {'; '.join(aliases)}", ""]
    lines += [DEFINITION_HEADING[_language(root)][zone], "", definition.strip(), ""]
    page.write_text("\n".join(lines), encoding="utf-8")
    return page


def read_links(root: Path) -> dict[str, Any]:
    path = root / "registry" / "synthesis-links.json"
    if not path.is_file():
        return {"version": 1, "papers": {}}
    data = json.loads(path.read_text(encoding="utf-8-sig"))  # a broken registry must stop the run, not be replaced
    if not isinstance(data, dict) or not isinstance(data.setdefault("papers", {}), dict):
        raise ValueError(f"{path} is not a synthesis registry")
    return data


def write_links(root: Path, data: dict[str, Any]) -> None:
    path = root / "registry" / "synthesis-links.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply_terms(root: Path, stem: str, checked: dict[str, Any], merge: bool = False) -> list[str]:
    """Create missing pages and record the paper's links. merge keeps links already recorded for it."""
    data = read_links(root)
    record = data["papers"].setdefault(stem, {})
    created: list[str] = []
    for zone in ZONES:
        reason_key = f"{zone}_none_reason"
        rows = list(record.get(zone) or []) if merge else []
        for item in checked[zone]:
            terms = load_terms(root, zone)
            term = find_term(terms, item["name"], item["aliases"])
            if term is None:
                page = create_page(root, zone, item["name"], item["definition"], item["aliases"])
                created.append(f"{zone}/{page.stem}")
                term = {"slug": page.stem, "label": item["name"]}
            path = f"{zone}/{term['slug']}"
            row = {"path": path, "label": term["label"], "relation": item["how_used"], "quote": item["quote"]}
            same = [i for i, old in enumerate(rows) if (old.get("path") if isinstance(old, dict) else old) == path]
            if not same:
                rows.append(row)
            elif merge and isinstance(rows[same[0]], dict) and rows[same[0]].get("relation"):
                rows[same[0]].setdefault("quote", item["quote"])  # keep the wording already curated
            else:
                rows[same[0]] = row
        record[zone] = rows
        if rows:
            record.pop(reason_key, None)
        else:
            record[reason_key] = checked[reason_key]
    write_links(root, data)
    return created


def papers_per_page(root: Path, zone: str) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for stem, record in read_links(root)["papers"].items():
        for item in (record or {}).get(zone) or []:
            path = item.get("path") if isinstance(item, dict) else item
            found.setdefault(str(path).rsplit("/", 1)[-1], set()).add(stem)
    return found


def update_zone_lists(root: Path) -> int:
    """Keep a generated list of every theory and method, most used first, on each zone index."""
    changed = 0
    for zone in ZONES:
        index = root / "wiki" / zone / "index.md"
        if not index.is_file():
            continue
        terms = load_terms(root, zone)
        text = index.read_text(encoding="utf-8")
        if not terms and LIST_START not in text:
            continue
        counts = papers_per_page(root, zone)
        ordered = sorted(terms, key=lambda t: (-len(counts.get(t["slug"], ())), t["label"].casefold()))
        rows = [f"- [[{t['slug']}|{t['label']}]] — {len(counts.get(t['slug'], ()))} paper(s)" for t in ordered]
        block = "\n".join([LIST_START, "", f"## All {zone} ({len(ordered)})", "", *rows, "", LIST_END])
        if LIST_START in text and LIST_END in text:
            before, rest = text.split(LIST_START, 1)
            after = rest.split(LIST_END, 1)[1]
        else:
            before, after = text, ""
        # the plain link list an earlier rebuild appended would repeat the same names
        pattern = r"(?ms)^## Pages\s*\n(?:\s*- \[\[[^\]]+\]\]\s*\n?)+"
        before, after = re.sub(pattern, "", before), re.sub(pattern, "", after)
        new = before.rstrip() + "\n\n" + block + ("\n\n" + after.strip() if after.strip() else "") + "\n"
        if new != text:
            index.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def missing_entries(root: Path, summarized_only: bool = True) -> list[tuple[str, list[str]]]:
    """Papers that name neither a theory/method nor a reason for having none."""
    papers = read_links(root)["papers"]
    result = []
    for card in iter_cards(root):
        data, _ = read_yaml_md(card)
        if summarized_only and (data.get("summary") or {}).get("status", data.get("status")) != "summarized":
            continue
        record = papers.get(card.stem) or {}
        lacking = [z for z in ZONES if not record.get(z) and not record.get(f"{z}_none_reason")]
        if lacking:
            result.append((card.stem, lacking))
    return result


def duplicate_terms(root: Path) -> list[tuple[str, str, str]]:
    """Two pages of one zone that answer to the same name or alias."""
    found = []
    for zone in ZONES:
        owner: dict[str, str] = {}
        for term in load_terms(root, zone):
            for key in {term_key(term["label"]), *map(term_key, term["aliases"])}:
                if owner.setdefault(key, term["slug"]) != term["slug"]:
                    found.append((zone, owner[key], term["slug"]))
    return sorted(set(found))


def apply_file(root: Path, rows: list[dict[str, Any]], definitions: dict[str, Any], write: bool) -> dict[str, Any]:
    """Tag papers summarized earlier. Every paper is checked before anything is written."""
    problems, prepared, introduced = [], [], {zone: [] for zone in ZONES}
    for row in rows:
        stem = str(row.get("stem") or "")
        source = root / "sources" / f"{stem}.md"
        if not stem or not source.is_file():
            problems.append(f"{stem or '(no stem)'}: no parsed source")
            continue
        entry = json.loads(json.dumps(row))
        for zone in ZONES:
            for item in entry.get(zone) or []:
                extra = definitions.get(zone, {}).get(item.get("name"), {})
                item.setdefault("definition", extra.get("definition", ""))
                item.setdefault("aliases", extra.get("aliases", []))
        try:
            prepared.append((stem, validate_terms(root, entry, read_yaml_md(source)[1])))
        except ValueError as exc:
            problems.append(f"{stem}: {exc}")
    for stem, checked in prepared:
        for zone in ZONES:
            for item in checked[zone]:
                if not find_term(load_terms(root, zone), item["name"], item["aliases"]):
                    introduced[zone].append(item["name"])
    summary = {"papers_checked": len(prepared), "problems": problems,
               "new_names": {zone: sorted(set(names)) for zone, names in introduced.items()}, "written": False}
    if write and not problems:
        created: list[str] = []
        for stem, checked in prepared:
            created += apply_terms(root, stem, checked, merge=True)
        summary.update(written=True, pages_created=len(created))
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Theory and method zones.")
    add_root_arg(parser)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="Existing theory and method names to reuse.")
    listing.add_argument("zone", nargs="?", choices=ZONES)
    sub.add_parser("check", help="Papers without a theory or method entry.")
    applying = sub.add_parser("apply", help="Tag earlier papers from a JSON file. Preview unless --apply.")
    applying.add_argument("--file", required=True)
    applying.add_argument("--definitions", help="JSON {zone: {name: {definition, aliases}}} for new pages.")
    applying.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.command == "list":
        for zone in [args.zone] if args.zone else ZONES:
            counts, terms = papers_per_page(root, zone), load_terms(root, zone)
            print(f"{zone} ({len(terms)})")
            for term in terms:
                also = f"  (also: {'; '.join(term['aliases'])})" if term["aliases"] else ""
                print(f"  {term['label']}{also}  [{len(counts.get(term['slug'], ()))} paper(s)]")
        return 0
    if args.command == "check":
        lacking = missing_entries(root, summarized_only=False)
        for stem, zones in lacking:
            print(f"{stem}: no {', '.join(zones)}")
        for zone, first, second in duplicate_terms(root):
            print(f"same name twice in {zone}: {first} / {second}")
        print(f"{len(lacking)} paper(s) without an entry")
        return 1 if lacking else 0

    rows = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
    definitions = json.loads(Path(args.definitions).read_text(encoding="utf-8-sig")) if args.definitions else {}
    summary = apply_file(root, rows, definitions, args.apply)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary["written"]:
        print("Next: python scripts/rebuild_all.py && python scripts/qc_report.py")
    elif not summary["problems"]:
        print("Preview only. Add --apply to write.")
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
