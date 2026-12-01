# Figures: collecting them and recording publication rights

A figure in a paper belongs to its authors or publisher. This database lets you keep figures for your own
reading and publish only the ones **you** have checked.

## Where things are

| What | Where | Published? |
| --- | --- | --- |
| Collected image files | `figures/<paper>/` (ignored by git) | never |
| Rights record | `registry/figures.json` | yes, it holds no images (captions are short quotations: review them) |
| Cleared copies | `wiki-site/figures/`, made by the site build | yes, with source and licence under each |

## Ask your agent

```text
Collect the figures of <paper> into this database. Do not mark any figure as cleared.
List them with their pages so I can check each licence.
```

```text
I checked figure <ID>: the article is under CC BY 4.0, stated at <URL or page>. My initials are <XX>.
Record exactly that, put the figure on <wiki page>, rebuild the site and tell me whether it appears.
```

## Commands

```bash
python scripts/figures.py extract --stem <STEM>
python scripts/figures.py add --stem <STEM> --file <image> --label "Figure 2" --page 5
python scripts/figures.py rights <ID> --status cleared --license "CC BY 4.0" --evidence "<where you read it>" --by "<you>"
python scripts/figures.py list
python scripts/figures.py check
```

Statuses: `unchecked` (default), `cleared`, `private_only`, `not_permitted`. Only `cleared` with a licence,
evidence, name and date is published, and only while the image file is the one that was checked.
Put `![[figure:<ID>]]` on its own line in a wiki page or card to show it.

## What this does not do

- It does not read or judge licences. An open-access label on a paper may not cover every figure
  (figures reprinted from elsewhere often need their own permission).
- `extract` finds embedded raster images only. Vector drawings must be saved as images and added by hand.
- `release_check.py --site` refuses images in `wiki/`, `cards/` or `wiki-site/` without a cleared record.
  It cannot see images you publish some other way.
