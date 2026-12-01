from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from build_card import create_or_update_card
from build_html_site import build as build_html_site
from build_indexes import build_indexes
from build_registry import build_registry
from build_wiki import build_wiki
from duplicates import existing_records, judge, known_files, quick_text, summarized_duplicate
from export_refs_bib import export_refs
from filename_normalizer import canonicalize_paths, extract_header_metadata
from llm_wiki_common import add_root_arg, file_sha256, read_yaml_md, utc_now, write_yaml_md
from parse_pdf import parse_pdf
from qc_report import qc_report
from verify_metadata import save_report, verification_result

FOLDERS = ("inbox", "papers", "sources", "cards", "logs", "qc", "indexes", "registry", "wiki")


def ensure_folders(root: Path) -> None:
    """A fresh download has no papers/ or logs/ because git does not keep empty folders."""
    for name in FOLDERS:
        (root / name).mkdir(parents=True, exist_ok=True)


def after_parse(pdf: Path, digest: str, source_body: str, records: list[dict]) -> dict:
    """Second look with the parsed text, which also covers scanned PDFs."""
    verdict = judge(pdf, digest, {"page1": source_body[:3000]}, records, {})
    if verdict["verdict"] in ("duplicate", "possible_duplicate"):
        return verdict
    match = summarized_duplicate(pdf, source_body, records)
    if not match:
        return {"verdict": "new", "reason": "no_match"}
    certain = match["match"] == "exact_title_in_parsed_text"
    return {"verdict": "duplicate" if certain else "possible_duplicate",
            "reason": "same_title" if certain else "existing_doi_later_in_text",
            "existing_record_id": match["record_id"], "existing_title": match["title"],
            "existing_summary_status": match["summary_status"]}


def held_back(pdf: Path, verdict: dict) -> dict:
    """The ingest result for a file that must not become a new record."""
    if verdict["verdict"] == "possible_duplicate":
        status = "possible_duplicate_hold"
        step = f'Compare with the existing record. Only if it is a different work, run ingest_batch.py --allow "{pdf.name}".'
    else:
        if verdict["reason"] == "identical_file":
            status = "duplicate"
        elif verdict.get("existing_summary_status") == "summarized":
            status = "duplicate_summarized"
        else:
            status = "duplicate_existing_incomplete"
        step = "Not ingested. Continue the existing record; do not create a second card. The file stays in inbox until you remove it."
    extra = {k: v for k, v in verdict.items() if k not in ("verdict", "reason")}
    return {"file": str(pdf), "status": status, "reason": verdict["reason"], **extra, "next_step": step}


def ingest_one(root: Path, pdf: Path, files: dict[str, str], records: list[dict], allow: bool = False) -> dict:
    staging = None
    placed = None  # a parsed source written while the PDF is still in inbox
    try:
        h = file_sha256(pdf)
        # Check before parsing: a duplicate must never be ingested, and parsing is slow.
        early = judge(pdf, h, quick_text(pdf), records, files)
        if early["verdict"] in ("duplicate", "possible_duplicate") and (not allow or early["reason"] == "identical_file"):
            return held_back(pdf, early)
        staging = tempfile.TemporaryDirectory(prefix=".ingest-stage-", dir=root)
        manifest = parse_pdf(pdf, root, out_dir=Path(staging.name), write_manifest=False)
        provisional_stem = manifest["stem"]
        source_path = root / manifest["source_path"]
        source_meta, source_body = read_yaml_md(source_path)
        late = after_parse(pdf, h, source_body, records)
        if late["verdict"] != "new" and not allow:
            staging.cleanup()
            staging = None
            return held_back(pdf, late)
        # Parse first, then normalize from the extracted first-page metadata. This
        # avoids a second full-document LLM read and gives all downstream layers
        # one canonical YYYY_Author_ShortTitle stem.
        stem, staged_source = canonicalize_paths(root, provisional_stem, source_path, source_body)
        target_pdf = root / "papers" / f"{stem}.pdf"
        if target_pdf.exists() and file_sha256(target_pdf) != h:
            return {"file": str(pdf), "status": "failure", "reason": f"target PDF already exists: {target_pdf.name}"}
        source_path = root / "sources" / f"{stem}.md"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        if source_path.exists():
            raise FileExistsError(f"parsed source already exists: {source_path.name}")
        staged_source.replace(source_path)
        placed = source_path
        staging.cleanup()
        staging = None
        source_meta.update({"stem": stem, "record_id": f"paper:{stem}", "pdf_path": str(target_pdf.relative_to(root)), "source_path": str(source_path.relative_to(root))})
        write_yaml_md(source_path, source_meta, source_body)
        shutil.move(str(pdf), str(target_pdf))
        placed = None
        manifest.update({"provisional_stem": provisional_stem, "stem": stem, "record_id": f"paper:{stem}", "pdf_path": str(target_pdf.relative_to(root)), "source_path": str(source_path.relative_to(root))})
        (root / "logs" / f"parse-{stem}.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        card = create_or_update_card(root, source_path)
        # Admission is not a complete ingest. Every new PDF gets a real Crossref
        # request; the active agent then checks the publisher in a browser.
        metadata_check = verification_result(extract_header_metadata(source_body), root=root)
        metadata_check["source_hash"] = h
        audit_path = save_report(root, f"paper:{stem}", metadata_check)
        card_data, card_body = read_yaml_md(card)
        card_data["metadata_verification"] = {"status": metadata_check["status"], "report": audit_path}
        write_yaml_md(card, card_data, card_body)
        wiki = build_wiki(root, card)
        rows = build_registry(root)
        record_id = next((row["record_id"] for row in rows if row.get("stem") == stem), f"paper:{stem}")
        build_indexes(root)
        export_refs(root, {record_id})
        qc_report(root)
        build_html_site(root, root / "wiki-site")
        return {"file": str(target_pdf), "status": "needs_review", "parse_status": "success", "record_id": record_id, "stem": stem, "card": str(card.relative_to(root)), "wiki": str(wiki.relative_to(root)), "metadata_report": audit_path, "crossref_status": metadata_check["crossref"]["status"], "next_step": "Inspect the actual publisher page in a browser (optional aside-browser); include publisher_verification in summary evidence before fill_summary_cards.py."}
    except Exception as exc:
        if staging is not None:
            staging.cleanup()
        if placed is not None and pdf.exists():
            placed.unlink(missing_ok=True)  # leave nothing half-ingested behind
        return {"file": str(pdf), "status": "failure", "reason": str(exc)}


def ingest_batch(root: Path, allow: frozenset[str] = frozenset()) -> list[dict]:
    ensure_folders(root)
    pdfs = sorted(p for p in (root / "inbox").glob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    files = known_files(root)
    records = existing_records(root)
    results = []
    for pdf in pdfs:
        result = ingest_one(root, pdf, files, records, pdf.name in allow)
        results.append(result)
        if result["status"] == "needs_review":
            # The next file in this batch must be compared with this one too.
            records = existing_records(root)
            files = known_files(root)
    if not pdfs:
        build_registry(root)
        build_indexes(root)
        export_refs(root)
        qc_report(root)
        build_html_site(root, root / "wiki-site")
    log = {"generated_at": utc_now(), "results": results}
    (root / "logs" / f"ingest-{utc_now().replace(':', '').replace('+', 'Z')}.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    add_root_arg(parser)
    parser.add_argument("--allow", action="append", default=[], metavar="FILE",
                        help="Ingest this inbox file although it looks like a duplicate. Only after the user decides.")
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    if not (root / "wiki-config.json").is_file():
        parser.error(f"not an llm-wiki folder (no wiki-config.json): {root}")
    results = ingest_batch(root, frozenset(args.allow))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 1 if any(r["status"] == "failure" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
