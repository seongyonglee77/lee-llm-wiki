#!/usr/bin/env python3
"""Collect figures from papers and record who cleared each one for publication.

    python scripts/figures.py add --stem STEM --file IMAGE --label "Figure 2" [--page 5] [--caption "..."]
    python scripts/figures.py extract --stem STEM [--pages 3,5]      # embedded raster images (needs pypdf)
    python scripts/figures.py rights FIGURE_ID --status cleared --license "CC BY 4.0" \
        --evidence "https://... (licence statement)" --by "initials"
    python scripts/figures.py list [--status unchecked]
    python scripts/figures.py check

Image files stay in figures/ (ignored by git). Every new figure is 'unchecked' and is never published.
Only a figure a person marked 'cleared', with a licence, the evidence for it and who checked it, is copied
into wiki-site/ by build_html_site.py. This script records decisions; it does not judge the law.
Show a figure on a wiki page or card with:  ![[figure:FIGURE_ID]]
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

from llm_wiki_common import add_root_arg, read_yaml_md

REGISTRY = "registry/figures.json"
FOLDER = "figures"
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".webp")  # no SVG: it can carry scripts
STATUSES = ("unchecked", "cleared", "private_only", "not_permitted")
REFERENCE_RE = re.compile(r"!\[\[figure:([A-Za-z0-9_.-]+)\]\]")
CAPTION_LIMIT = 300


class FigureError(ValueError):
    pass


def load_figures(root: Path) -> list[dict]:
    path = root / REGISTRY
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("figures") or [])


def save_figures(root: Path, figures: list[dict]) -> None:
    path = root / REGISTRY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "figures": figures}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find(figures: list[dict], figure_id: str) -> dict:
    for entry in figures:
        if entry.get("id") == figure_id:
            return entry
    raise FigureError(f"no figure with id {figure_id}")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def missing_for_clearance(entry: dict) -> list[str]:
    missing = [name for name in ("license", "evidence", "checked_by", "checked_at") if not str(entry.get(name) or "").strip()]
    if str(entry.get("license") or "").strip().casefold() in ("unknown", "unclear", "?"):
        missing.append("license")
    return sorted(set(missing))


def publishable(root: Path, entry: dict) -> bool:
    """True only for a cleared figure with a complete record whose file is still the one that was checked."""
    if entry.get("status") != "cleared" or missing_for_clearance(entry):
        return False
    path = root / str(entry.get("file") or "")
    return path.is_file() and path.suffix.lower() in IMAGE_TYPES and digest(path) == entry.get("sha256")


def citation(root: Path, stem: str) -> str:
    card = root / "cards" / f"{stem}.md"
    if not card.is_file():
        return stem
    data, _ = read_yaml_md(card)
    authors = data.get("authors") or []
    names = "; ".join(str(a) for a in authors) if isinstance(authors, list) else str(authors)
    parts = [f"{names or 'Unknown authors'} ({data.get('year') or 'n.d.'}).", f"{data.get('title') or stem}."]
    if data.get("doi"):
        parts.append(f"https://doi.org/{data['doi']}")
    return " ".join(parts)


def figure_index(root: Path) -> dict[str, dict]:
    return {str(entry.get("id")): entry for entry in load_figures(root)}


def attribution_html(entry: dict) -> str:
    """Label, caption, source and licence: what a published figure must show."""
    parts = [f"<b>{html.escape(str(entry.get('label') or ''))}</b>"]
    if entry.get("caption"):
        parts.append(html.escape(str(entry["caption"])))
    parts.append(f"Source: {html.escape(str(entry.get('source') or entry.get('stem')))}")
    licence = html.escape(str(entry.get("license") or ""))
    url = str(entry.get("license_url") or "")
    if url.startswith(("https://", "http://")):
        licence = f'<a href="{html.escape(url)}">{licence}</a>'
    parts.append(f"Licence: {licence}")
    return " · ".join(parts)


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-") or "figure"


def add_figure(root: Path, stem: str, image: Path, label: str, page: int | None = None,
               caption: str = "", method: str = "manual") -> dict:
    if not (root / "cards" / f"{stem}.md").is_file():
        raise FigureError(f"no card for {stem}; add figures only to papers that are in this database")
    suffix = image.suffix.lower()
    if suffix not in IMAGE_TYPES:
        raise FigureError(f"unsupported image type {suffix or '(none)'}; use {', '.join(IMAGE_TYPES)}")
    if not image.is_file():
        raise FigureError(f"image not found: {image}")
    figures = load_figures(root)
    value = digest(image)
    for entry in figures:
        if entry.get("sha256") == value and entry.get("stem") == stem:
            raise FigureError(f"this image is already recorded as {entry['id']}")
    base = f"{stem}--{_slug(label)}"
    figure_id, number = base, 2
    while any(entry.get("id") == figure_id for entry in figures):
        figure_id, number = f"{base}-{number}", number + 1
    target = root / FOLDER / stem / f"{figure_id}{suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(image, target)
    entry = {"id": figure_id, "stem": stem, "record_id": f"paper:{stem}", "label": label, "page": page,
             "file": target.relative_to(root).as_posix(), "sha256": value, "caption": caption.strip()[:CAPTION_LIMIT],
             "source": citation(root, stem), "status": "unchecked", "license": "", "license_url": "", "evidence": "",
             "checked_by": "", "checked_at": "", "note": "", "collected": date.today().isoformat(), "collected_by": method}
    save_figures(root, figures + [entry])
    return entry


def set_rights(root: Path, figure_id: str, status: str, license_name: str = "", license_url: str = "",
               evidence: str = "", by: str = "", note: str = "") -> dict:
    if status not in STATUSES:
        raise FigureError(f"status must be one of {', '.join(STATUSES)}")
    figures = load_figures(root)
    entry = find(figures, figure_id)
    updated = dict(entry, status=status)
    for key, value in (("license", license_name), ("license_url", license_url), ("evidence", evidence), ("note", note)):
        if value:
            updated[key] = value.strip()
    if by:
        updated.update(checked_by=by.strip(), checked_at=date.today().isoformat())
    elif status != entry.get("status"):
        updated.update(checked_by="", checked_at="")  # a new decision needs its own name
    if status == "cleared":
        missing = missing_for_clearance(updated)
        if missing:
            raise FigureError("cannot mark as cleared without: " + ", ".join(missing)
                              + " (a person checks the licence and gives the evidence and their name)")
        path = root / str(updated.get("file"))
        if not path.is_file() or digest(path) != updated.get("sha256"):
            raise FigureError("the image file is missing or changed since it was collected")
    entry.clear()
    entry.update(updated)
    save_figures(root, figures)
    return entry


def extract(root: Path, stem: str, pages: list[int] | None = None, min_side: int = 200, reader_factory=None) -> list[dict]:
    """Collect the raster images embedded in the paper's PDF. Vector drawings are not images and are not found."""
    pdf = root / "papers" / f"{stem}.pdf"
    if not pdf.is_file():
        raise FigureError(f"no PDF at papers/{stem}.pdf")
    if reader_factory is None:
        try:
            from pypdf import PdfReader as reader_factory  # noqa: N813
        except ImportError as exc:
            raise FigureError("pypdf is not installed; add the figure image by hand with 'add'") from exc
    reader = reader_factory(str(pdf))
    added: list[dict] = []
    scratch = root / FOLDER / ".extract"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        for number, page in enumerate(reader.pages, 1):
            if pages and number not in pages:
                continue
            for index, image in enumerate(page.images, 1):
                picture = getattr(image, "image", None)
                if picture is not None and min(picture.size) < min_side:
                    continue  # logos and icons
                suffix = Path(image.name).suffix.lower()
                if suffix not in IMAGE_TYPES:
                    continue
                temp = scratch / f"p{number}-{index}{suffix}"
                temp.write_bytes(image.data)
                try:
                    added.append(add_figure(root, stem, temp, f"p{number} image {index}", page=number, method="pypdf"))
                except FigureError as exc:
                    if "already recorded" not in str(exc):
                        raise
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return added


def check(root: Path) -> list[str]:
    problems: list[str] = []
    figures = load_figures(root)
    known = {entry.get("id") for entry in figures}
    if len(known) != len(figures):
        problems.append("two figures share an id")
    recorded = set()
    for entry in figures:
        path = root / str(entry.get("file") or "")
        recorded.add(path.resolve())
        if entry.get("status") not in STATUSES:
            problems.append(f"{entry.get('id')}: unknown status {entry.get('status')}")
        if not (root / "cards" / f"{entry.get('stem')}.md").is_file():
            problems.append(f"{entry.get('id')}: no card for its paper")
        if not path.is_file():
            problems.append(f"{entry.get('id')}: image file is missing (it is not synced by git)")
        elif digest(path) != entry.get("sha256"):
            problems.append(f"{entry.get('id')}: image file changed since it was recorded")
        if entry.get("status") == "cleared" and missing_for_clearance(entry):
            problems.append(f"{entry.get('id')}: cleared without {', '.join(missing_for_clearance(entry))}")
    folder = root / FOLDER
    if folder.is_dir():
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.suffix.lower() in IMAGE_TYPES and path.resolve() not in recorded:
                problems.append(f"image without a record: {path.relative_to(root).as_posix()}")
    for area in ("wiki", "cards"):
        for page in sorted((root / area).rglob("*.md")) if (root / area).is_dir() else []:
            for figure_id in REFERENCE_RE.findall(page.read_text(encoding="utf-8")):
                if figure_id not in known:
                    problems.append(f"{page.relative_to(root).as_posix()}: unknown figure {figure_id}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_root_arg(parser)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("add")
    one.add_argument("--stem", required=True)
    one.add_argument("--file", required=True)
    one.add_argument("--label", required=True)
    one.add_argument("--page", type=int)
    one.add_argument("--caption", default="")
    many = commands.add_parser("extract")
    many.add_argument("--stem", required=True)
    many.add_argument("--pages", help="Comma-separated page numbers.")
    many.add_argument("--min-side", type=int, default=200)
    rights = commands.add_parser("rights")
    rights.add_argument("figure_id")
    rights.add_argument("--status", required=True, choices=STATUSES)
    rights.add_argument("--license", default="", dest="license_name")
    rights.add_argument("--license-url", default="")
    rights.add_argument("--evidence", default="")
    rights.add_argument("--by", default="", help="Who checked: a person, never the assistant.")
    rights.add_argument("--note", default="")
    listing = commands.add_parser("list")
    listing.add_argument("--status", choices=STATUSES)
    commands.add_parser("check")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.command == "add":
            entry = add_figure(root, args.stem, Path(args.file).expanduser(), args.label, args.page, args.caption)
            print(f"recorded {entry['id']} (unchecked: it will not be published)")
        elif args.command == "extract":
            pages = [int(x) for x in args.pages.split(",")] if args.pages else None
            added = extract(root, args.stem, pages, args.min_side)
            for entry in added:
                print(f"recorded {entry['id']} page {entry['page']} (unchecked)")
            print(f"{len(added)} image(s). Vector figures are not extracted: add those by hand.")
        elif args.command == "rights":
            entry = set_rights(root, args.figure_id, args.status, args.license_name, args.license_url, args.evidence, args.by, args.note)
            print(f"{entry['id']}: {entry['status']}")
            if entry["status"] == "cleared" and re.search(r"\bND\b", entry["license"].upper().replace("-", " ")):
                print("  note: a NoDerivatives licence may not allow cropping or other changes; check before editing the image")
        elif args.command == "list":
            for entry in load_figures(root):
                if not args.status or entry.get("status") == args.status:
                    shown = "publishable" if publishable(root, entry) else entry.get("status")
                    print(f"{entry['id']}  [{shown}]  {entry.get('license') or '-'}")
        else:
            problems = check(root)
            for item in problems:
                print("  PROBLEM", item)
            print("figure records are consistent" if not problems else f"{len(problems)} problem(s)")
            return 1 if problems else 0
    except FigureError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
