# Technical change log

## 2026-12-01: v0.6.1 search skill renamed to db-search

- Skill `db-research` is now `db-search`; `scripts/db_research.py` and `tests/test_db_research.py` are now
  `scripts/db_search.py` and `tests/test_db_search.py`; templates, installer, docs and agent instructions follow.
- Installer: `RENAMED` lists both former names, and only folders the installer made are retired to `~/.rch/retired/`.
  `~/.rch/search.json` is unchanged. No compatibility copy of the old script is kept: run setup again.

## 2026-12-01: v0.6.0 theories and methods at every ingest

- `fill_summary_cards.py` requires `theories` and `methods` (or a reason for none) in the evidence JSON, verifies each
  quote against the parsed source before any rename or write, and applies them through `scripts/zone_terms.py`: existing
  pages are reused by title, slug or `Aliases:` line (case, punctuation and plurals ignored); a new name needs a definition.
- Zone indexes carry a generated list sorted by paper count; `rebuild_all.py` and `build_indexes.py` keep it current.
- `zone_terms.py apply` tags earlier papers all-or-nothing, previews unless `--apply`, and keeps relations already curated.
- QC: `theory_method_missing`, `missing_synthesis_page`, `duplicate_zone_term`.
- `sync_related_metadata.py` leaves locked cards unchanged.

## 2026-12-01: v0.5.1 QC ignores logs/

- QC no longer reads Markdown under `logs/`: backup copies there were reported as broken links.
- `pytest.ini` limits test collection to `tests/`, so copies under `logs/` are not collected.

## 2026-12-01: v0.5.0 theory and method zones, figure rights, scheduled checks, publishing your own wiki

- New synthesis categories `theories` and `methods` with introductions and page
  templates. They are optional links; a rebuild creates the folders in older
  databases. QC flags empty pages in every synthesis zone.
- New `scripts/figures.py` and `registry/figures.json`. Collected images stay in
  git-ignored `figures/`; each starts `unchecked`. `cleared` requires a licence,
  evidence, a checker's name and the unchanged file. The site build copies only
  cleared figures, with source and licence, and removes withdrawn ones.
  `release_check.py` refuses images without a cleared record. `![[figure:ID]]`
  places a figure; QC reports unknown ids and inconsistent records.
- New `scripts/health_check.py`, a read-only check that writes only to
  `logs/checks/`, reports tracked full text with a configured remote as HIGH, and
  never rewrites `qc/` (`qc_report(root, write=False)`).
  `scripts/schedule_checks.ps1` previews, registers and removes Windows tasks;
  `docs/scheduled-checks.md` gives cron lines for macOS and Linux.
- Publishing your own wiki: `build_html_site.py --no-sources`,
  `release_check.py --site` and `docs/publish-your-wiki.md`.

## 2026-12-01: v0.4.1 duplicate safety, moved folders, release check

- `ingest_batch.py` creates `papers/`, `logs/` and other missing folders, and
  removes a parsed source if the PDF cannot be moved. A fresh download could not
  complete its first ingest before this.
- New `scripts/duplicates.py` and `scripts/check_inbox.py`. Evidence: identical
  file, DOI, title, very similar title, and agreement between waiting files.
  Ingest checks before parsing, after parsing and again after every admitted file;
  doubtful files are held until `--allow`.
- The installer checks the saved database path before writing anything, switches
  without `--force` when the old folder no longer exists, and `doctor` explains a
  missing database. Skill texts say what to do when their path is gone.
- `project_init.py --rebind` replaces only the old database path in a project and
  keeps the previous files under `~/.rch/retired/`.
- `AGENTS.md` asks the agent to offer setup when the folder is not set up yet.
- New `scripts/release_check.py` for maintainers, with an optional private word list.

## 2026-12-01: v0.4.0 one search tool, clean template

- Rename the configuration file to `wiki-config.json` and drop the settings and
  capture folders of the former external search adapter. `db-research` is the
  only search tool.
- Duplicate detection covers every existing card, including cards that are not
  summarized yet, and compares extracted titles exactly. A new card starts with
  a provisional filename status.
- Bind the `llm-wiki-ops` skill template to its database path and restore the
  summary-field guidance.
- Add tests for duplicate detection and synthesis links.

## 2026-12-01: v0.3.1 search skill renamed to db-research

- The search skill and script are now `db-research` and `scripts/db_research.py`
  (v0.3.0 shipped them as `rch-search`). Search settings stay in
  `~/.rch/search.json`.
- Running the installer again moves a `rch-search` folder it created to
  `~/.rch/retired/`, so the skill is not listed twice.

## 2026-12-01: v0.3.0 search, setup and quotation-based summaries

This update ports reusable implementation and documentation only; no papers,
extractions, cards, project records, secrets or machine-specific paths.

- Add `scripts/rch_search.py` and the `rch-search` skill: server-free lexical
  search over the DB, a research workspace, registered projects and scholarly
  APIs, with synonym expansion and privacy skip rules.
- Rewrite the installer: choose among four skills for Claude Code, Codex and
  GJC, detect the DB path, record it per operating system in `AGENTS.md`, and
  support setup by asking the agent. Add the missing `project-init` and
  `project-literature` skill sources.
- Make `project-init` create three files by default (`--literature`, `--full`).
- Require direct quotations for the core Deep Summary items, record source
  coverage, and keep the reader's Critical Notes separate from author claims.
- Git-ignore parsed full text and make the Pages workflow manual.

## 2026-10-24: Ingest and verification

This update ports reusable implementation and documentation only. It includes no
personal papers, source extractions, summary cards, project records, API secrets,
QC snapshots, local browser profiles, or machine-specific runtime paths.

- Stage extraction before admission and check file-hash/DOI/title duplicates.
- Finalize names from source-grounded summary metadata and regenerate the final
  wiki, synthesis relationships, registry, index, bibliography, QC and static site.
- Require complete named authors, a four-digit citation year, and 2-3 descriptive
  title terms before filename finalization. Persist a canonical filename marker
  and chosen terms; resolve collisions using alternate title terms.
- Make QC flag provisional names before summary work, cross-layer filename and
  source/card metadata mismatches, and missing metadata-verification records.
- Preserve finalized title, authors, year, and DOI in source frontmatter when
  rekeying, including when the provisional stem already equals the final stem.
- Enforce developed deep-summary evidence and exact source quotations inline.
- Query Crossref on admission and against finalized bibliographic fields.
- Require a real publisher-page evidence handoff before final summary writes.
  Ordinary browsers are supported; Aside Browser and its skill are optional.
- Record verification separately from human approval. Failures and differences
  remain needs-review; routine audits skip locked records.
- Preserve online/print dates and article numbers separately; export `eid`.
- Load public endpoint overrides from process environment or ignored local `.env`;
  publish only `.env.example`. OpenAlex queries and periodic scheduling remain planned.
- Preserve the public-summary-only QC profile and empty default data layers.

See [metadata verification](metadata-verification.md) for installation choices,
configuration, evidence schema, state handling and implementation limits.

Validation: 94 unit/integration tests passed on WSL/Linux, including default locked
audit exclusion and public PDF-layer handling. The focused Windows suite passed
44 tests. No real ingest or research-record rebuild was run for this release.

Filename/QC gate follow-up: 50 focused Windows tests pass, covering filename
selection, complete-author and year gates, rekeying, source/card metadata sync,
verification handoff, and public-profile QC. The full Windows suite ran 99 tests;
92 passed, one was skipped, and six unrelated cross-platform tests failed because
this host lacks Windows symlink privileges or those tests expect POSIX path
semantics. No research records or PDFs were added.
