---
name: llm-wiki-ops
description: "Operate this llm-wiki DB: ingest inbox PDFs, maintain source-grounded cards, audit metadata and rebuild wiki/index/bibliography/QC/site. Use only in the DB workspace, not to initialize PhD projects."
---

# llm-wiki Operations

Bound database root: `{{DB_ROOT}}`. Run this skill only when the active workspace resolves to that exact database root; otherwise do not ingest or write and route to the `db-research` search skill or project workflow instead.

If a path above does not exist on this computer, the database folder was moved or is not set up here. Do not guess another folder: ask the user to open their llm-wiki folder in this agent and say “설치해 줘” (set it up).

Use this local router for natural-language llm-wiki operations in this root.

## Language contract

- Keep `sources/`, `cards/`, paper summaries, and bibliographic metadata in English by default (`paper_language: en`), while preserving original paper titles, authors, quotations, and citation fields.
- Keep `wiki/`, overview/concept/question/project explanations, index labels, and synthesis navigation in English (`wiki_language: en`).
- Setup must ask for paper language and wiki language independently when missing, offering English, Korean, or a specified alternative. Do not infer either value from the model or conversation language.

## Intents

- Before any ingest, run `python scripts/check_inbox.py` and report the result. Never ingest a `duplicate` or `duplicate_in_inbox` file; name the existing record. For `possible_duplicate`, show both titles and DOIs and let the user decide; use `ingest_batch.py --allow "<file>"` only after that decision. Never delete the inbox copy without asking.
- `ingest`: discover inbox PDFs, parse, validate, admit a provisional stem, summarize, rekey all paper artifacts from final summary metadata to `YYYY_Author_ShortTitle`, then rebuild source/card/wiki, registry/indexes/refs.bib/QC and the final static `wiki-site/` presentation.
- `search`: use the `db-research` skill (or `scripts/db_research.py db`); inspect indexes, wiki, cards, then parsed sources when evidence requires it. Do not reread PDFs merely to verify summary pages.
- `summarize`: prepare a temporary token-efficient view with `scripts/prepare_summary_input.py <source>` (the canonical source is never modified), read that parsed Markdown once, and prepare paper-specific evidence. Do not reopen or send the PDF for summary/page verification. Use a source page marker when the Markdown provides one; otherwise leave `page` blank and use `verification: source_text` for an exact source-text match. Then run `scripts/fill_summary_cards.py <source> --evidence <json>` for that exact record.
- `audit`: write metadata/link/citation audit reports without silently changing cards or bibliography entries.
- `draft`: use project AGENTS, citation packets, project bibliography, and citation verification.
- `taxonomy`: write a proposal only; wait for explicit user approval before structural moves.

## Required Behavior

- Every new ingest must query Crossref and inspect the actual publisher citation/status page in an available browser. Follow `docs/metadata-verification.md`; `publisher_verification` must use `method: browser` or `method: aside`, with actual observations and evidence. Aside Browser and its skill are optional user installations. Load the installed `aside-browser` skill and run its guide only when using Aside. No script installs or launches an LLM/browser agent. A missing check blocks final summary writes; a blocked/unavailable check is explicitly needs-review and never verified. Keep verification independent of open/locked approval. Routine audits skip locked records. Preserve article numbers and online/print publication dates separately; do not assume online publication is provisional.

- Load root `AGENTS.md` and `wiki-config.json`.
- State active root, read scope, write scope, and whether records are `open` or `locked`.
- For single-paper maintenance, resolve exact `record_id` and preserve unrelated cards, records, QC evidence, and `refs.bib` entries.
- A summary can become `summarized` only when its evidence JSON declares `summary_depth.level: deep`, supplies a section overview and at least three substantive claims for Theory & Literature Review, Findings/Results, and Discussion, and includes `interpretation` plus `why_it_matters` for every claim. Each claim requires an exact direct quotation. Use a positive page number plus `source_page` when the parsed Markdown provides a reliable page marker; otherwise use a blank page plus `source_text` and require manual review. Never write an unverified paraphrase as a verified citation. The Deep Summary is quotation-based: evidence JSON must also give `detail_quotes` for gaps_and_research_questions, theoretical_framework, methodology, limitations and conclusion (a verified quotation each, or `no_quote_reason`), plus one-line `source_coverage` and 1-5 `critical_notes` that are the reader's assessment, never the authors' claims.
- Fill every applicable heading and subheading in `templates/template-paper-summary.md`; state why absent or inapplicable items do not apply in the field and `Citation Notes`. Summarize only what the parsed source supports: do not invent details or strengthen causal claims, certainty, contribution, or implications. Keep author statements distinct from interpretation, preserve mixed/null findings and caveats, and make each exact quotation support its claim in context. Relevance and possible literature-review use must be specific and conditional on what the paper actually studied.
- The summary evidence JSON must populate `gaps_and_research_questions`, `theoretical_framework`, `method_context`, `method_participants`, `method_data_sources`, `method_procedure`, `method_analysis_methods`, `key_claims`, and `conclusion`, in addition to `purpose`, `limitations`, `relevance`, `unique_contributions`, `future_work`, `literature_use`, and `citation_notes`. Use a concise source-grounded statement such as `Not reported in the source` with a reason when an item does not apply; never leave template headings blank. Each major evidence section may use `coverage_note` only to explain why the source supports fewer than three claims.
- Page-level verification is intentionally manual for summaries. The summary agent must not reread the PDF solely to locate or verify pages. If the parsed Markdown has no reliable page locator, retain the exact quotation, leave the page blank, mark it `source_text`, and set human review as required. The local builder verifies source-text matches without invoking an LLM.
- Before the summary read, remove embedded Base64/data-URI image payloads from a temporary input view; preserve the canonical parsed Markdown unchanged. This is an input-token optimization only and must not reduce the required deep-summary detail.
- Filename normalization has an admission stage and a finalization stage. Use a provisional stem after parser extraction to admit the record and pass the parsed source to the summary skill. After summary metadata is finalized, `scripts/fill_summary_cards.py` rekeys the PDF, source, shell card, wiki node, and parse manifest to `YYYY_Author_ShortTitle`, updates `stem`, `record_id`, provenance paths, and internal links, and returns the final card path. Include at most three author surnames and three short-title words, then suffix same-year/same-author collisions as `Lee-a`, `Lee-b`, and so on. Do not spend a second full-document LLM read for filename decisions.
- Card YAML keeps `record_id`, `stem`, bibliographic fields, one `tags` list, `summary`, `provenance`, `verification`, and the generated `related` relationship block (`wiki`, `overviews`, `concepts`, `projects`, `questions`, `supersedes`, `superseded_by`). The many-to-many registry at `registry/synthesis-links.json` is canonical. Each paper needs at least one relevant overview or concept; projects and questions are optional. The same relationships are rendered as readable bidirectional links in the card, paper wiki node, and synthesis page.
- Deep-summary evidence is rendered inline under each section and each claim. Do not create a separate `Directly Citable Evidence` table: it duplicates the same quotations and is a deprecated legacy shape. The deep summary must expand, not compress, the literature review/background, findings/results, and discussion/implications.
- Report failures instead of claiming completion.
- A single ingest/refresh operation must run the complete rebuild, including wiki category indexes and `wiki-site/` after final summary metadata is available. Preserve curated index prose, append new pages, and fail QC on broken wikilinks or synthesis pages that are empty/link-only.
- The optional presentation layer is `wiki-site/`, generated from canonical `wiki/` Markdown by `scripts/build_html_site.py`. It is static, dependency-free, GitHub Pages-compatible, and never replaces or edits the canonical Markdown records.
