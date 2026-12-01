---
name: project-init
description: Initialize a research/PhD project safely from shared llm-wiki templates. Use for “이 프로젝트 표준 초기화해 줘”, “프로젝트 준비”, or project-init. Preserve existing files; do not run merely because a folder was opened.
---

# Project initialization

Bound DB: `{{DB_ROOT}}`. Use its `scripts/project_init.py`. Never guess another DB or use the project as the DB.

If a path above does not exist on this computer, the database folder was moved or is not set up here. Do not guess another folder: ask the user to open their llm-wiki folder in this agent and say “설치해 줘” (set it up).

Default result: three files, `AGENTS.md`, `CLAUDE.md`, `STATUS.md`. No folders.

1. Target the current project directory unless the user gave another. Never initialize the DB or several sibling projects at once.
2. Preview, show the create/keep list, then run again with `--apply`. The user's initialization request is the approval for this step.

   `python "{{DB_ROOT}}/scripts/project_init.py" --project "<target>"`

3. Add an option only when it applies:
   - `--literature`: also `project-config.json`. Use it when the user wants literature records, citation packets or a selected bibliography.
   - `--full`: the complete set (10 files; `citation-packets/`, `drafts/`, `outlines/`). Only when the user asks for it.
   - `--folder <name>`: one extra folder the user asked for.
4. If the project is bound to a database folder that no longer exists, preview `--rebind`, show the replacements, and add `--apply` after the user agrees.
5. Missing files only. Never overwrite. If a binding conflicts or a symlink leaves the project, stop and explain. Create no other files or folders by hand.
6. In a newly created `AGENTS.md`, fill the Project section with facts you can see; leave the rest `Undecided`. If an `AGENTS.md`, `CLAUDE.md` or `STATUS.md` already existed, do not edit it without asking; show the lines you suggest adding.
7. Report the files created, the files kept and anything left `Undecided`.

Opening a folder does not run this skill. Do not install dependencies or create an environment in a cloud-synced folder. Details: `{{DB_ROOT}}/docs/project-workflow.md`.
