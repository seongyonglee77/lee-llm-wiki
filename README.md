# llm-wiki research database

Language: **English (EN)** · [한국어 README (KO)](README.ko.md)

Release: **v0.6.1**

A `llm-wiki` template: drop in paper PDFs and get **parsed text, quotation-grounded summary cards, a linked wiki, a bibliography and a static site**. You can then search that database **from any research project folder**. This repository contains no papers or summary records.

```text
 PDF → inbox/ ─ ingest ─▶ sources/ ─▶ cards/ ─▶ wiki/ ─▶ indexes/ · refs.bib · qc/ · wiki-site/
                                         ▲
 research project ── db-search ─────────┘   (read-only: DB · your research folder · web on request)
```

## Quick start: ask your agent

1. Download this repository into **the folder where your database will live** (`git clone`, or Code → Download ZIP).
2. Open that folder in Claude Code or Codex.
3. Say:

```text
Set up this folder for me. Ask me one question at a time for anything I need to decide.
```

**Your paths are detected, not typed.** Wherever you put the folder, setup makes `db-search`, `project-init` and the other chosen skills point at it. Until you set it up, nothing is installed; the agent will remind you when you open the folder. If you move the folder later, say the same sentence again in the new place.

The agent follows the setup procedure in [AGENTS.md](AGENTS.md): it confirms the database location, asks which agents (Claude Code, Codex, GJC) and skills to install, the paper and wiki languages, and optionally a research folder to include in search. It shows a preview and installs after you agree. The database path of each computer is recorded in the **Local installation** block of `AGENTS.md` and in `~/.rch/search.json`.

To do it yourself, run this in a terminal and answer the questions:

```bash
python scripts/install_research_tools.py
```

| Skill | What it does | |
|---|---|---|
| `db-search` | Search the DB, your research folder and, on request, the web. No server | recommended |
| `project-init` | Create three files in a research project and record the DB path | optional |
| `project-literature` | Candidates, selection, quotation checks, selected BibTeX | optional |
| `llm-wiki-ops` | Ingest and rebuild in the DB folder | optional (the DB folder already has it in `.agents/skills/`) |

Requirements: Python 3.10+. PDF ingest also needs PyYAML and Docling. Keep virtual environments and model caches **outside cloud-synced folders**. The installer does not replace skills it did not create, and does not switch away from another database that still exists, unless you pass `--force`. If Windows and WSL share the folder, install once in each; paths are recorded per system.

## Using it by talking

| Where | Say | What happens |
|---|---|---|
| DB folder | `Ingest the PDFs in inbox. List failures and items needing review separately.` | duplicate check → parse → metadata comparison → quotation-checked summary → wiki and indexes |
| DB folder | `Run QC and report problems only. Do not fix yet.` | quality check |
| any folder | `Search my DB for teacher agency and generative AI.` | `db-search` |
| any folder | `Find where I wrote about this concept in my research folder.` | Markdown search of your research folder |
| any folder | `Search the DB first, then the web for work since 2024.` | DB + scholarly APIs, plus paper-search and Aside if installed |
| project | `Initialize this project with the standard template.` | `AGENTS.md`, `CLAUDE.md`, `STATUS.md` |
| project | `Record three of these as candidates.` → `Select candidate 2.` | evidence ledger |
| project | `Check candidate 2 against the source and make a citation packet.` | quotation match |
| project | `Update references.bib from the selected works and check the draft citations.` | bibliography and citation check |

## Summary cards

Every card has the same structure: **YAML → Quick Card → Structured Summary → Deep Summary**.

- **The Deep Summary is built on direct quotations.** Literature review, findings and discussion attach a quotation to every claim (at least three each, or a recorded reason). Research gaps, theoretical framework, method, limitations and conclusion also need quotations; only when the source offers none may the card say why.
- A script checks that each quotation exists in the parsed source. Page numbers are never invented.
- The card records **what was read**, and **Critical Notes** (what the paper cannot support) stay separate from the authors' claims.
- A quotation existing in the source does not prove that it supports a claim. That judgement stays with you.

Bibliographic data are compared with Crossref and the actual publisher page ([verification](docs/metadata-verification.md)). Verification status (`needs_review`, `verified`) and human approval (`open`, `locked`) are separate; locked cards are never silently overwritten.

## Search: db-search

```bash
python scripts/db_search.py doctor
python scripts/db_search.py all "teacher agency generative AI" "teacher autonomy chatbot"
```

| Zone | What is read |
|---|---|
| DB | `wiki/`, `cards/` (`sources/` only to check evidence) |
| Research folder (workspace) | Markdown text; **file names** of `.docx`, `.pdf` and similar on request |
| Registered project | `AGENTS.md`, `STATUS.md`, `PROJECT.md`, `literature-evidence.json` |
| Web (on request only) | Crossref, ERIC, OpenAlex, optionally Semantic Scholar |

- No server or index file; Python standard library only. The same code runs on Windows, WSL/Linux and macOS.
- **Ranking is by words, not meaning.** The skill tells the agent to search several wordings and re-rank candidates by reading their one-sentence summaries.
- Korean questions gain English terms through [search-synonyms.json](search-synonyms.json). Add the terms of your field.
- Workspace search skips folders and files whose names suggest data, interviews, participants or students, transcript-like text, undownloaded cloud files and folders with `.rch-ignore`. **These filters are heuristics, not a privacy guarantee.** Keep sensitive material outside searched folders. Search results are sent to your AI service.
- Web queries are sent to external APIs. Without API keys some services may rate-limit; the result shows the failure.

## Research projects

Keep research projects **outside** the database. By default `project-init` creates three files.

| Option | Creates |
|---|---|
| (none) | `AGENTS.md` (study details, rules, DB path), `CLAUDE.md`, `STATUS.md` |
| `--literature` | `project-config.json` (before using the literature tools) |
| `--full` | the complete set plus `citation-packets/`, `drafts/`, `outlines/` |

`CLAUDE.md` imports `@AGENTS.md` and `@STATUS.md`, and Codex reads `AGENTS.md` directly, so both tools can work in the same folder. See [project workflow](docs/project-workflow.md).

## Theory and method pages, figures, scheduled checks

- **Theories and methods:** every ingest records which theories (big named frameworks such as teacher agency or activity theory) and which methods a paper uses. Pages in `wiki/theories/` and `wiki/methods/` are created automatically and show how each paper uses them, and the two index pages list them all by paper count. Each tag carries a quotation checked against the parsed text. For papers summarized earlier, say *"tag my earlier papers with theories and methods"*.
- **Figures:** collected figures stay on your computer. Only the ones **you** cleared (licence, evidence, your name) appear on the web, with source and licence. See [figures](docs/figures.md).
- **Scheduled checks:** `health_check.py` reads the database and reports into `logs/checks/`, including full text that a push would publish. Preview the Windows schedule with `scripts/schedule_checks.ps1`; see [scheduled checks](docs/scheduled-checks.md).
- **Your own website:** [publish your wiki](docs/publish-your-wiki.md).

## Direct commands

```bash
python scripts/check_inbox.py             # are the waiting PDFs already in the DB? (reads only)
python scripts/ingest_batch.py            # admit PDFs from inbox/ (duplicates are held)
python scripts/rebuild_all.py             # rebuild wiki, links and site
python scripts/qc_report.py               # quality report
python scripts/health_check.py --full     # read-only check, report in logs/checks/
python scripts/figures.py list            # collected figures and their publication rights
python scripts/build_html_site.py --output wiki-site
python scripts/release_check.py           # maintainers: audit before publishing this template
```

**Duplicates are never ingested.** Drop PDFs in `inbox/` and ask *"check the inbox for duplicates"*. The check compares each file with the library (identical file, DOI, title, very similar title) and with the other waiting files. `ingest` repeats it before and after parsing and keeps held files in `inbox/`. A possible duplicate is ingested only after you say it is a different work. A PDF without a title page, such as a single book chapter, may be recognised only when it is the identical file.

## Publishing and copyright

- PDFs in `papers/` and `inbox/`, and **parsed full text in `sources/` and `wiki-site/sources/`, are git-ignored.** They are other people's copyrighted work; do not publish them.
- Check quotations in cards before publishing. Figures are published only after you clear them one by one ([figures](docs/figures.md)).
- GitHub Pages deploys **only when you run it** (Actions → *Deploy research wiki* → Run workflow). Making a repository private does not make its Pages site private.
- The Local installation block in `AGENTS.md` contains your paths. Remove it before publishing.

## Documents

[Setup and tools](docs/research-tools-setup.md) · [Project workflow](docs/project-workflow.md) · [Metadata verification](docs/metadata-verification.md) · [Publish your wiki](docs/publish-your-wiki.md) · [Figures](docs/figures.md) · [Scheduled checks](docs/scheduled-checks.md) · [Changelog](docs/changelog.md)

## Releases

### v0.6.1

- The search skill is now `db-search` (script `scripts/db_search.py`). Run setup again: the installer moves the `db-research` and `rch-search` folders it created to `~/.rch/retired/` and leaves any other folder alone. Settings stay in `~/.rch/search.json`.
- If your own instructions or permission rules name `db_research.py`, change them to `db_search.py`.

### v0.6.0

- Every ingest now records each paper's theories and methods, with a checked quotation, and creates and lists the pages in `wiki/theories/` and `wiki/methods/`. Before, the two zones were optional and mostly stayed empty.
- `scripts/zone_terms.py`: list names to reuse, find papers without tags, and tag earlier papers (preview first). QC reports missing tags and two pages with the same name.
- Fixed: a full rebuild rewrote the relationship block of locked cards.

### v0.5.1

- Fixed: QC reported broken links from backup copies under `logs/`.

### v0.5.0

- New theory and method zones in the wiki.
- Collect figures and record publication rights; only figures you cleared are published.
- A read-only check you can schedule; it warns when git would publish parsed full text.
- Publish your own wiki without parsed full text (`--no-sources`, `release_check.py --site`).

### v0.4.1

- Fixed: the first ingest on a fresh download stopped half-way because `papers/` and `logs/` did not exist.
- Fixed: two copies of one paper in the same batch both became records. Duplicate checks now run before parsing, after parsing and between files; new `check_inbox.py` reports them without ingesting.
- Fixed: setup could rewrite skills and then stop with an error. Moving the folder no longer needs `--force`, and `project_init.py --rebind` reconnects existing projects.
- New `release_check.py` audits the folder before publishing.

### v0.4.0

- The config file is now `wiki-config.json`. `db-research` is the only search tool; other search adapter settings and capture folders were removed.
- Duplicate detection also covers records that are not summarized yet.
- The `llm-wiki-ops` skill is bound to its database path.

### v0.3.1

- The search skill is now `db-research` (`rch-search` in v0.3.0). Settings stay in `~/.rch/search.json`.
- Re-running the installer moves the old skill folder it created to `~/.rch/retired/`.

### v0.3.0

- New `db-research`: server-free search over the DB, a research folder and the web.
- Rewritten installer: choose among four skills for Claude Code, Codex and GJC; detects the DB path and records it in `AGENTS.md`; can be run by asking your agent.
- Added the missing `project-init` and `project-literature` skill sources.
- `project-init` now creates three files by default.
- Quotation-based Deep Summary, with source coverage and Critical Notes.
- Parsed full text is git-ignored and Pages deployment is manual.

### v0.2.3

- Final filenames use descriptive title terms chosen after metadata is finalized; QC flags provisional names, cross-layer mismatches and missing verification records.

See the [changelog](docs/changelog.md) for earlier releases.
