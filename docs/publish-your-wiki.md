# Publish your own wiki on GitHub Pages (optional)

Nothing in this template uploads anything. Ingest builds `wiki-site/` on your computer only,
no script commits or pushes, and the Pages workflow runs only when you start it by hand.

## Before you decide

- A GitHub Pages site is **public on the internet**, even when its repository is private
  (the exception needs GitHub Enterprise Cloud). On GitHub Free, Pages needs a public repository.
- Cards contain **quotations** from other authors' papers. Check quotation length and figures,
  and your publisher or institution rules, before making them public.
- Never publish PDFs or parsed full text. They are ignored by git here.
- Figures are published only after you clear them one by one (`docs/figures.md`).
- **Do not fork** the template for your research wiki: a fork of a public repository is public
  and stays linked to it. Create a new, empty repository of your own.

## Ask your agent

```text
I want to publish this wiki to MY GitHub as a website. Show me the plan first and wait.
1. Show the current remotes. Rename the template remote to "template" and add my new empty
   repository as "origin". Do not fork.
2. Build the publishable site: python scripts/build_html_site.py --no-sources
3. Run python scripts/release_check.py --site and fix every FAIL. Show me the list of files
   that would be uploaded, and remove the "Local installation" block from AGENTS.md.
4. Push only after I say so. Then tell me where to switch Pages on and how to run the workflow.
```

## The two clicks on github.com

1. Repository **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. **Actions → Deploy research wiki → Run workflow**.

After a later ingest, repeat steps 2 to 4. Ingest rebuilds `wiki-site/` with local source pages,
so build with `--no-sources` again before publishing.
