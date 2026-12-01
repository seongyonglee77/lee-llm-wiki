#!/usr/bin/env python3
"""Is this folder safe to publish? Run before every push of the public template.

    python scripts/release_check.py                      # audit the tracked files
    python scripts/release_check.py --run-tests          # also run the tests
    python scripts/release_check.py --forbid-file FILE   # also reject your own private words
    python scripts/release_check.py --site               # publishing YOUR OWN wiki (cards allowed)

The forbid file stays on your computer (one word or phrase per line, # for comments).
Put your e-mail address, real folder names and anything else that must never appear.
This script only reads. It never commits or pushes.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figures import load_figures, publishable  # noqa: E402

CONTENT_DIRS = ("inbox", "papers", "sources", "cards", "figures", "wiki-site/sources", "wiki-site/cards", "wiki-site/figures", "logs")
# Your own wiki may publish cards, wiki pages and cleared figures, never PDFs, parsed full text or collected originals.
SITE_CONTENT_DIRS = ("inbox", "papers", "sources", "figures", "wiki-site/sources", "logs")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".tif", ".tiff", ".bmp")
PLACEHOLDERS = (".gitkeep", "index.html", "index.md", "README.md")
FORBIDDEN_SUFFIXES = (".pdf", ".docx", ".pptx", ".xlsx", ".zip", ".bak", ".sqlite", ".db")
SECRET_RE = re.compile(
    r"sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AIza[0-9A-Za-z_-]{30,}"
    r"|[MNO][A-Za-z0-9_-]{23,27}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}|xox[abp]-[A-Za-z0-9-]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY"
)
# A home folder with a real-looking account name. Placeholders such as <name> do not match.
HOME_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/home/|/Users/)(?!<|\.\.\.|…|you\b|name\b|user\b|username\b|me\b)[A-Za-z0-9._ -]{2,}[\\/]")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "users.noreply.github.com", "anthropic.com")
INSTALL_MARK = "rch:local-install:begin -->"


def tracked_files(root: Path) -> list[str]:
    """Files git would publish. Without git, every file outside .git and caches."""
    try:
        done = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                              capture_output=True, check=True)
        names = [n for n in done.stdout.decode("utf-8").split("\0") if n]
        if names:
            return sorted(n for n in names if (root / n).is_file())
    except (OSError, subprocess.CalledProcessError):
        pass
    skip = {".git", "__pycache__", ".pytest_cache"}
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and not skip & set(p.parts))


def audit(root: Path, forbidden: list[str] | None = None, site: bool = False) -> list[str]:
    problems: list[str] = []
    files = tracked_files(root)
    cleared = cleared_figure_digests(root) if site else set()
    for name in files:
        lowered = name.casefold()
        parts = name.split("/")
        if site and name.startswith("wiki-site/") and name.endswith(".html"):
            page = (root / name).read_text(encoding="utf-8", errors="replace")
            if re.search(r'href="[^"]*sources/[^"]+\.html"', page):
                problems.append(f"links to unpublished full text (rebuild with --no-sources): {name}")
        if any(name.startswith(folder + "/") for folder in (SITE_CONTENT_DIRS if site else CONTENT_DIRS)) and parts[-1] not in PLACEHOLDERS:
            problems.append(f"content file in a data folder: {name}")
        if site and lowered.endswith(IMAGE_SUFFIXES) and name.startswith(("wiki/", "cards/", "wiki-site/")):
            if not (name.startswith("wiki-site/figures/") and hashlib.sha256((root / name).read_bytes()).hexdigest() in cleared):
                problems.append(f"image without cleared publication rights: {name}")
        if lowered.endswith(FORBIDDEN_SUFFIXES):
            problems.append(f"file type that must not be published: {name}")
        if parts[-1].startswith(".env") and parts[-1] != ".env.example":
            problems.append(f"environment file: {name}")
        try:
            text = (root / name).read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            where = f"{name}:{number}"
            if SECRET_RE.search(line):
                problems.append(f"looks like a secret: {where}")
            if HOME_PATH_RE.search(line) and not name.startswith("tests/"):
                problems.append(f"home folder path: {where}")
            for email in EMAIL_RE.findall(line):
                if not email.casefold().endswith(ALLOWED_EMAIL_DOMAINS) and not name.startswith("tests/"):
                    problems.append(f"e-mail address: {where}")
            for word in forbidden or []:
                if word.casefold() in line.casefold():
                    problems.append(f"private word from the forbid file: {where}")
    agents = root / "AGENTS.md"
    if agents.is_file() and INSTALL_MARK in agents.read_text(encoding="utf-8", errors="replace"):
        problems.append("AGENTS.md still has a Local installation block with this computer's paths")
    if site:
        return list(dict.fromkeys(problems))
    works = root / "registry" / "works.jsonl"
    if works.is_file() and works.read_text(encoding="utf-8").strip():
        problems.append("registry/works.jsonl is not empty")
    if (root / "registry" / "figures.json").is_file() and load_figures(root):
        problems.append("registry/figures.json is not empty")
    bib = root / "refs.bib"
    if bib.is_file() and re.search(r"^@\w+\{", bib.read_text(encoding="utf-8"), re.M):
        problems.append("refs.bib contains entries")
    problems += version_problems(root)
    return list(dict.fromkeys(problems))


def cleared_figure_digests(root: Path) -> set[str]:
    return {str(entry.get("sha256")) for entry in load_figures(root) if publishable(root, entry)}


def version_problems(root: Path) -> list[str]:
    readme, changelog = root / "README.md", root / "docs" / "changelog.md"
    if not (readme.is_file() and changelog.is_file()):
        return []
    shown = re.search(r"Release: \*\*v([0-9.]+)\*\*", readme.read_text(encoding="utf-8"))
    latest = re.search(r"^## .*?\bv([0-9]+\.[0-9.]+)", changelog.read_text(encoding="utf-8"), re.M)
    if shown and latest and shown.group(1) != latest.group(1):
        return [f"version differs: README says v{shown.group(1)}, newest changelog entry says v{latest.group(1)}"]
    return []


def read_forbidden(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", help="Folder to audit; default is the folder containing this script.")
    parser.add_argument("--forbid-file", help="Private words that must not appear.")
    parser.add_argument("--run-tests", action="store_true")
    parser.add_argument("--site", action="store_true", help="Audit your own wiki before publishing it.")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    forbidden = read_forbidden(Path(args.forbid_file).expanduser()) if args.forbid_file else []
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    problems = audit(root, forbidden, site=args.site)
    print(f"audited {len(tracked_files(root))} files; private words checked: {len(forbidden)}")
    if args.site:
        cards = [n for n in tracked_files(root) if n.startswith("cards/") and n.endswith(".md")]
        print(f"  review yourself: {len(cards)} card(s) with quotations will be public; check quotation length")
        shown = [n for n in tracked_files(root) if n.startswith("wiki-site/figures/")]
        if shown:
            print(f"  review yourself: {len(shown)} figure(s) will be public; each was marked cleared in registry/figures.json")
    for item in problems:
        print("  FAIL", item)
    if args.run_tests:
        done = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root)
        if done.returncode:
            problems.append("tests failed")
    print("OK to publish after you review the diff" if not problems else f"DO NOT PUBLISH: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
