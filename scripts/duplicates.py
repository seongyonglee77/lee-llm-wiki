"""Duplicate detection shared by the inbox check and the ingest pipeline.

A PDF must not become a second record. Evidence, from strongest to weakest:
identical file, same DOI, same title, then a very similar title (which only holds
the file until a person decides).
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path

from filename_normalizer import extract_header_metadata
from llm_wiki_common import file_sha256, load_registry, read_yaml_md

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s<>\]\[\"']+", re.I)
MIN_TITLE = 18          # normalized characters needed before two titles can be "the same"
MIN_FUZZY_TITLE = 25    # and before "very similar" means anything
FUZZY_RATIO = 0.90
TOP_LINES = 25          # a paper's own title is near the top of its first page


def normalized_text(value: str) -> str:
    return re.sub(r"[^a-z0-9가-힣]+", "", str(value).casefold())


def normalized_doi(value: str) -> str:
    match = DOI_RE.search(str(value).casefold())
    return match.group(0).rstrip(".,;:)'") if match else ""


def dois_in(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(0).rstrip(".,;:)'") for m in DOI_RE.finditer(str(text).casefold())))


# ---------------------------------------------------------------- the library

def existing_records(root: Path) -> list[dict]:
    """Return every identifiable card, including records awaiting summary.

    An unsummarized card is still a real bibliographic record. A card that is not
    summarized yet has no DOI in its YAML, so it is read from the parsed source.
    """
    records = []
    for card_path in sorted((root / "cards").glob("*.md")):
        data, _ = read_yaml_md(card_path)
        status = (data.get("summary") or {}).get("status", data.get("status", "unsummarized"))
        title = str(data.get("title", "")).strip()
        doi = normalized_doi(str(data.get("doi", "")))
        header_title = ""
        source = root / "sources" / f"{card_path.stem}.md"
        if (status != "summarized" or not doi) and source.is_file():
            header = extract_header_metadata(read_yaml_md(source)[1])
            doi = doi or normalized_doi(str(header.get("doi", "")))
            if header.get("title") != "Untitled Paper":
                header_title = str(header.get("title", ""))
        if not title and not doi:
            continue
        records.append({
            "record_id": data.get("record_id", f"paper:{card_path.stem}"),
            "stem": card_path.stem,
            "title": title,
            "normalized_title": normalized_text(title),
            "normalized_header_title": normalized_text(header_title),
            "doi": doi,
            "summary_status": status,
        })
    return records


def titles_of(record: dict) -> list[str]:
    return [t for t in (record.get("normalized_title", ""), record.get("normalized_header_title", "")) if t]


def known_files(root: Path) -> dict[str, str]:
    """sha256 -> record id or file name, for every PDF this DB has already admitted."""
    known: dict[str, str] = {}
    for row in load_registry(root):
        digest = (row.get("provenance") or {}).get("source_hash")
        if digest:
            known[digest] = str(row.get("record_id", ""))
    for manifest in sorted((root / "logs").glob("parse-*.json")):
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("source_hash") and data.get("record_id"):
            known.setdefault(str(data["source_hash"]), str(data["record_id"]))
    for pdf in sorted((root / "papers").glob("*.pdf")):
        try:
            known.setdefault(file_sha256(pdf), f"paper:{pdf.stem}")
        except OSError:
            continue  # for example a cloud file that is not downloaded
    return known


def summarized_duplicate(pdf: Path, source_body: str, records: list[dict]) -> dict | None:
    """After parsing: high-confidence identity matches against every existing record."""
    header = source_body[:12000]
    candidate_title = normalized_text(str(extract_header_metadata(source_body).get("title", "")))
    candidate_dois = set(dois_in(header))
    for record in records:
        if record["doi"] and record["doi"] in candidate_dois:
            return {**record, "match": "doi_in_parsed_header"}
        if any(len(title) >= MIN_TITLE and title == candidate_title for title in titles_of(record)):
            return {**record, "match": "exact_title_in_parsed_text"}
    return None


# ---------------------------------------------------------------- before parsing

def quick_text(pdf: Path) -> dict:
    """Text of the first two pages and the embedded title, cheaply. No OCR."""
    result = {"page1": "", "page2": "", "meta_title": "", "reader": ""}
    try:
        from pypdf import PdfReader

        logging.getLogger("pypdf").setLevel(logging.ERROR)  # repair notices would bury the report
        reader = PdfReader(str(pdf))
        pages = [reader.pages[i].extract_text() or "" for i in range(min(2, len(reader.pages)))]
        meta = reader.metadata
        result.update(page1=pages[0] if pages else "", page2=pages[1] if len(pages) > 1 else "",
                      meta_title=str((meta.title if meta else "") or ""), reader="pypdf")
    except Exception:  # missing library or a damaged file: try the next reader
        pass
    if not result["page1"].strip() and shutil.which("pdftotext"):
        try:
            done = subprocess.run(["pdftotext", "-f", "1", "-l", "1", "-enc", "UTF-8", str(pdf), "-"],
                                  capture_output=True, timeout=60)
            if done.returncode == 0:
                result.update(page1=done.stdout.decode("utf-8", errors="replace"), reader="pdftotext")
        except (OSError, subprocess.SubprocessError):
            pass
    return result


def title_candidates(text: str, meta_title: str = "") -> list[str]:
    """Normalized strings that could be this paper's title: 1-4 consecutive top lines."""
    lines = [line.strip() for line in text.splitlines() if line.strip()][:TOP_LINES]
    found = []
    if meta_title:
        found.append(normalized_text(meta_title))
    for start in range(len(lines)):
        for size in range(1, 5):
            if start + size <= len(lines):
                found.append(normalized_text(" ".join(lines[start:start + size])))
    return [c for c in dict.fromkeys(found) if len(c) >= MIN_TITLE]


def title_match(candidates: list[str], records: list[dict]) -> tuple[dict | None, str, float]:
    """Return (record, "exact" | "similar" | "", ratio)."""
    for record in records:
        if any(len(t) >= MIN_TITLE and t in candidates for t in titles_of(record)):
            return record, "exact", 1.0
    best: tuple[dict | None, str, float] = (None, "", 0.0)
    for record in records:
        for title in titles_of(record):
            if len(title) < MIN_FUZZY_TITLE:
                continue
            for candidate in candidates:
                if not 0.7 <= len(candidate) / len(title) <= 1.4:
                    continue
                matcher = difflib.SequenceMatcher(None, title, candidate, autojunk=False)
                if matcher.real_quick_ratio() < FUZZY_RATIO or matcher.quick_ratio() < FUZZY_RATIO:
                    continue
                ratio = matcher.ratio()
                if ratio >= FUZZY_RATIO and ratio > best[2]:
                    best = (record, "similar", ratio)
    return best


def _verdict(verdict: str, reason: str, record: dict | None = None, **extra) -> dict:
    result = {"verdict": verdict, "reason": reason}
    if record:
        result.update(existing_record_id=record["record_id"], existing_title=record["title"],
                      existing_summary_status=record["summary_status"])
    result.update(extra)
    return result


def judge(pdf: Path, digest: str, text: dict, records: list[dict], files: dict[str, str]) -> dict:
    """Compare one waiting PDF with the library. Verdicts: duplicate, possible_duplicate, unreadable, new."""
    if digest in files:
        record = next((r for r in records if r["record_id"] == files[digest]), None)
        return _verdict("duplicate", "identical_file", record, matched=files[digest])
    page1 = text.get("page1", "")
    if not page1.strip() and not text.get("meta_title"):
        return _verdict("unreadable", "no_text_before_parsing")
    found = dois_in(page1)
    candidates = title_candidates(page1, text.get("meta_title", ""))
    for record in records:
        if record["doi"] and record["doi"] in found:
            # One DOI on the page is the paper's own. With several, one may only be a citation.
            titled = any(t in candidates for t in titles_of(record))
            if len(found) == 1 or titled:
                return _verdict("duplicate", "same_doi", record, matched=record["record_id"])
            return _verdict("possible_duplicate", "existing_doi_among_several_on_first_page", record,
                            matched=record["record_id"])
    record, kind, ratio = title_match(candidates, records)
    if record and kind == "exact":
        own = dois_in(page1)
        if record["doi"] and len(own) == 1 and own[0] != record["doi"]:
            # Same title, different DOI: often a preprint and its journal version.
            return _verdict("possible_duplicate", "same_title_different_doi", record,
                            matched=record["record_id"], doi_in_file=own[0], existing_doi=record["doi"])
        return _verdict("duplicate", "same_title", record, matched=record["record_id"])
    if record:
        return _verdict("possible_duplicate", "similar_title", record, matched=record["record_id"],
                        similarity=round(ratio, 3))
    return _verdict("new", "no_match")


def same_work(first: dict, second: dict) -> str:
    """Two waiting files: return the reason when they look like the same paper."""
    if first["digest"] == second["digest"]:
        return "identical_file"
    one, two = dois_in(first["text"].get("page1", "")), dois_in(second["text"].get("page1", ""))
    if len(one) == 1 and one == two:
        return "same_doi"
    a = normalized_text(first["text"].get("page1", "")[:1500])
    b = normalized_text(second["text"].get("page1", "")[:1500])
    if len(a) >= 200 and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.97:
        return "same_first_page"
    return ""
