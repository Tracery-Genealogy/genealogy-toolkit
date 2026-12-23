# The Site

Flask app that renders a family-history Obsidian vault as a browsable website. No database — the vault's markdown files are the data, loaded once into memory at startup. Every family-specific value (vault location, focal/excluded people, taxonomy, titles, tags, privacy cutoff) lives in a TOML site config outside the code: discovery order in `config.py` (`$GENEALOGY_SITE_CONFIG` → the vault repo's `local-config/` walked up to from where you run it → `site/instance/` → the same walk from `site/`), full schema in [`site_config.example.toml`](site_config.example.toml).

This file is the map, not the spec — every module and script carries a header comment explaining its own contract.

## Running locally

```bash
python3.12 -m venv ~/.venvs/genealogy-site               # once per machine, outside the repo
~/.venvs/genealogy-site/bin/pip install -r requirements.txt
~/.venvs/genealogy-site/bin/python run.py                # http://localhost:5050, debug mode
```

The startup line reports how many people loaded and warns if the vault path or focal slugs don't resolve. Vault edits show up via the topbar **Refresh data** button (`POST /reload`) — no restart needed.

Binds to **localhost only**. `HOST=0.0.0.0` (and `PORT`) reaches other devices (debug mode stays off then) — trusted networks only, since the site has no sign-in; anything more public belongs on the static export, never the dev server. For a local process that keeps running, run `python3 .toolkit/skills/view-tree/scripts/view_tree.py` from the vault; it prints the address, log path and stop command.

## Publishing (static export)

The app never runs as a server in production. `freeze.py` renders every public page to plain HTML/images in the vault's `.build/site/` (a variant tree's in `.build/<variant>/`; `$GENEALOGY_FREEZE_DIR` sends it elsewhere). Run it from the vault:

```bash
~/.venvs/genealogy-site/bin/python .toolkit/site/freeze.py
```

Serve the folder at the root of a domain or subdomain: links are root-relative (`/person/<slug>`), so a subfolder address such as a GitHub Pages project site breaks them. The host must serve `person/<slug>.html` at `/person/<slug>`, as Netlify, Cloudflare Pages, GitHub Pages and most web servers do. Preview on the local site, which serves the same pages.

- **Nothing private is deployable.** The freeze drives all URLs off the *public* data maps: excluded people get no page, living people get redacted stubs, private source images are never copied.
- **Public but unlisted**: `robots.txt` asks search engines to stay out, and on hosts that read a `_headers` file (Netlify, Cloudflare Pages) an `X-Robots-Tag: noindex` header does too.
- **Keep routes extensionless.** A post-freeze step renames pages to `*.html`, which static hosts serve at the clean URL; a trailing-slash route would force a 308 redirect that breaks the panel `fetch()`.

Rebuild + redeploy whenever the vault changes (the live site does not read the vault). Before deploying, grep the build for excluded people's names (expect nothing) and confirm a living person's page is a redacted stub.

## Code map

| File | Purpose |
|------|---------|
| `app.py` | Flask routes — thin: each pulls an index from `vault.py` and renders a template |
| `vault.py` | Everything data: loading, privacy, traversal, index builders, tree/badge rendering |
| `config.py` | Site-config loader; exposes `VAULT_DIR`, taxonomy, titles, the `[[tags]]` catalog |
| `freeze.py` | Static-export crawler (see Publishing) |
| `run.py` | Dev-server entry point |
| `static/style.css` | All styles — warm serif, beige palette, dark mode |
| `history.toml` | Curated world-history events, tagged by place: the Timeline's history column and each person's "In their lifetime" list. Generic, the same for every family; `vault.load_history` checks every place and lane |

**Templates** — one page template per view, all on `base`; notable: `research.html` serves `/sources`, `/context`, and `/questions` as panes, `help` is the plain `/help` page, and `site.webmanifest` is rendered from config. Underscore-prefixed partials are the shared pieces — chiefly `_person_row` (the standardized row every Explore listing renders through), `_person_panel` (the docked side panel), and the filter/settings controls.

**Client scripts** (`static/*.js`) — shared: `settings.js` (gear-menu display settings; fires `settings:change`), `multi-filter.js` + `tree-filter.js` (filter controls → page predicate), `focal-filter.js` (the `?focal=` lens — climbs `/lineage.json` to one person + ancestors), `search.js` (full-text over `/search-index.json`), `panel.js` (person links open in the side panel), `ec.js` (expand/collapse), `seen.js` + `mark-read.js` (visited tracking), `tree-fold.js` (persists tree open state). Page scripts (`names.js` … `research.js`) re-filter and recount their page on any filter change.

## Routes

| Route | Renders |
|-------|---------|
| `/` | Collapsible pedigree forest |
| `/explore` | Hub for the six Explore pages below |
| `/names` | Given names (M/F) + surnames, per-branch usage bars |
| `/calendar` | Days — birthdays/anniversaries by month |
| `/timeline` | Chronological life events |
| `/generations` | Ancestors documented vs theoretical slots per generation |
| `/attributes` | People grouped by attribute tag |
| `/regions` | People grouped by place, plus an Immigrants pane |
| `/library` | Hub for `/sources` `/context` `/questions` (one shared template) |
| `/help` | Getting around, what the markers mean, the AI-assistant downloads |
| `/person/<slug>` | Full person page |
| `/panel/<slug>` | Same as a side-panel fragment (fetched by `panel.js`) |
| `/source/<path>` · `/note/<path>` | A source note's / topic note's own page |
| `/lineage.json` · `/search-index.json` | Client-side data: focal lens · full-text search |
| `/family-tree.md` · `/family-history.md` | The public tree as text for AI assistants (`export.py`): one table row per person · plus vital information and biography. Linked from `/download` |
| `/family-tree.ged` | The public tree as GEDCOM 5.5.1 for other genealogy programs (`gedcom.py`): people, families, dates, tidy places, a note with each story, and every public source cited. No images. Living people are a name and family links. Linked from `/download` |
| `/download` | Take a copy: the GEDCOM and the two text files, dated as built. Linked from `/help` |
| `/src/<path>` | Vault `Source_Files/` binaries (path-escape guarded) |
| `/favicon/<file>` · `/branding/<file>` | The icons (the family's monogram, drawn) · vault-supplied branding images |
| `/theme/<file>` | The theme's logo, when it has one |
| `/reload` (POST) | Dev-only cache clear |

Nav links for Hypotheses, Attributes, and Regions hide themselves when the vault has no content for them.

## Vault data paths

Rooted at `config.VAULT_DIR` (from `[vault].path` — the vault can live in a separate repo):

```
People:       <VAULT>/People/{Branch}/{Surname}/*.md   (any
              depth loads, incl. flat GEDCOM imports — surname falls back to frontmatter)
Source notes: <VAULT>/Source_Notes/**/*.md
Topic notes:  <VAULT>/Context/<Category>/*.md  and  <VAULT>/Hypotheses/*.md
Source files: <VAULT>/Source_Files/             (served at /src/)
Home intro:   <VAULT>/About/Intro.md            ([site].intro; other vault folders are never served)
```

## Extensions

An extension adds to the site without forking it: a folder named in the site config's `[site].extensions` (relative to the config; several may be listed). Everything in it is optional:

- **`extension.toml`**: a `[site]` table of defaults under the config's own, such as `theme` (relative to the extension folder), `researched_by`, `credit`, or `person_fields` (frontmatter fields carried to the pages as `fields`, for the slots below; empty for a private person).
- **`static/`**: files served at `/ext/<folder name>/<file>`, and frozen with the site.
- **`templates/`**: partials for named slots, each `<slot>.html`, rendered with the page's own context:

| Slot | Where |
|---|---|
| `head` | end of every page's `<head>`: stylesheets and scripts |
| `footer` | the footer line, before the credits |
| `home` | the home page, above the welcome |
| `welcome_lede` | the end of the welcome's first paragraph |
| `person_end` | the end of a person's page |
| `panel_end` | the end of a person's side panel |
| `topic_end` | the end of a context or hypothesis note |
| `download` | the top of the download page |
| `help_end` | the end of the help page |
| `tree_row_end` | the right end of every tree row (`n` is the row's person, `n.fields` their carried fields) |
| `person_status` | the status markers in a person's header and side panel (`person`) |
| `tree_legend` | the tree's marker key: a `tree-legend-label` and a `tree-legend-row` |

The toolkit ships one extension, on unless `[site].research_ring = false`: `research-ring/`, which marks each person's `research_status` (`../guidance/research.md`) on tree rows, in the marker key and in the person header, from the `tree_row_end`, `tree_legend` and `person_status` slots.

Two hooks for an extension's scripts: `window.siteSettings.markResearcher()` turns the research markers on by default for this visitor, and setting `window.siteWelcomeManaged = true` before the page loads leaves the welcome box to the extension (`static/welcome.js` shows it otherwise).

## Architecture notes

- **Load once, cache in memory**: every person is parsed at startup into `_pdata` (keyed by file stem = slug); index builders cache; `/reload` clears it all.
- **Privacy has two levels**: `life_status: living` or `born` after the cutoff (default 1940) *redacts* — name + "(private)", no detail or images. `[people].excluded` *removes* — no page, a deliberate tree gap. Choosing between them: `site_config.example.toml`.
- **Every filter is client-side** — branch, sex, generations, attributes, regions, search, the focal lens, display settings — pure DOM + localStorage over server-embedded data, so the static export filters identically. Keep it that way: a new filter must not need a server round-trip.
- **Explore-page standard**: every person listing renders through the `person_row` macro fed by `vault._row_person()` (one normalized, privacy-gated dict); toolbars share one canonical control order with a live "N shown" summary beneath.
- **Trees**: built recursively (depth 15, cycle detection) into nested `<details>` opened two levels deep. The Tree page keeps its own richer row markup (`index.html` + `vault.render_tree_html()`).
- **One note per source; linkage lives on the note** (live spec: `../vault-templates/source.md` and the Sources section of `../guidance/conventions.md`). Every source is a markdown note under `Source_Notes/` with a closed frontmatter schema; its `people:` list (a real YAML list of wikilinks, first = primary subject) is the single source of truth for person↔source linkage — person files carry no `sources:` and no `## Document Sources` table. A note's **grade is derived, never stored** (`_source_grade`): A = `file:` binary present, B = a `## Transcription`/`## Description` body section, C = frontmatter-only stub. Other fields read off the note: `place:`, `url:`/`accessed:` (one link out), `ids:` (hard external identifiers, rendered with link-outs where a stable URL pattern exists — `_ID_URLS`), `originality:`, `copyright:`.
- **Citations are numbered superscripts** (`Citations` + `_wikify`): in a person/context/hypothesis body a **bare** wikilink to a source note (`[[stem]]`) renders as `<sup><a href="#src-N">N</a></sup>`, numbered by first appearance across the whole page body (the Vital Information Source column included, since it is part of the body); an **aliased** wikilink (`[[stem|text]]`) stays a normal prose link. One `Citations` registry is shared across a page's `_render` calls so numbering is page-global and repeats reuse their number. Because the numbers go by first appearance, a person page's three body renders must run in READING order — `load_person` does the part above the Children section, then `build_person_children_html`, then `render_body_post`, and only then `build_person_sources`, which snapshots the registry into the reference rows. The routes in `app.py` own that sequence; reorder those calls and the superscripts stop matching the Sources list. The `## Children` section is included in the numbering.
- **The unified Sources presentation** (`build_person_sources`, `_page_references`, `split_before_biography`): a **media strip** (attached source notes carrying a binary — images in ladder order, other binaries as doc cards — in a horizontal scroll between Vitals and Biography on person pages, atop the Sources list on topic pages; a card click jumps to the source's row in the list), then the Sources list: numbered reference rows (each `id="src-N"`, the target of the body superscripts, with thumbnail, `citation:` string, and a grade/type/date/place metadata line, the whole row linking to its `/source/` page), then the same rows unnumbered (`id="att-<stem>"`) for sources attached via `people:` but never cited inline. A numbered row is driven by the CITATION, not by attachment, so a page can carry a row for a note whose `people:` does not name that person — a father's page pulls the mother's `## Children` list in, and her citations number against his page. The row is honest (it backs a claim shown there) and the attachment-driven media strip simply has no card for it; `validate_citations.py`, which checks `people:` against a file's own prose, has nothing to say about it either. The authored `Field | Value | Source` Vitals table is rewritten by `_vitalize` into a label-above-value grid with each row's citations attached directly to the value. A source page is a hub — even a Grade C stub shows citation, type, date/place, external link, `ids:`, copyright, and every person in `people:`; a `file:` binary renders as the hero, supplementary `![[...]]` body embeds as in-place figures (freezer ships both). `file_private: true` keeps the note public but blanks every binary URL (subscription-licensed scans, e.g. ArkivDigital). Guards: `../scripts/validate_sources.py`, `validate_source_coverage.py`, `validate_citations.py`.
- **Topic notes** — the umbrella term for context + hypothesis notes, which the site handles as one system — parallel source notes (own index, privacy rule, loaders); a note attaches to people via `people:` frontmatter and surfaces under Related topics, and cites source notes inline with the same superscript heuristic (its Sources section is the cited binaries' media strip + the same Sources list). Context notes also carry optional `region:` (person-style place pills), `start:`/`end:` (rendered as the period, and the /context date axis), and images by way of source notes: an explicit `cover:` wikilink shows as a note-page banner + card thumbnail, and standalone `![[...]]` body embeds render as captioned figures — both resolve through the *owning source note* (`_image_note_for`), so images ship via `/src/`, stay privacy-gated, and link to their citation.
- **One design, the theme's colors**: the look (square edges, hairline rules, Georgia titles over the system sans, the title-page home with its totals, book-measure biographies, matted portraits) is the toolkit's own. A theme supplies only colors and a logo: its `theme.toml` palettes become the page tokens (`app.theme_css`, inlined after `style.css`: paper, ink, muted, rules and the ornament rule; links and controls are ink, because on these pages color carries meaning), and its `logo.svg`/`logo.png` heads the topbar (served at `/theme/`; a vault's `branding/logo.png` wins; with neither, the site name is the wordmark). The folder is `[site].theme` (which an extension may supply), else the toolkit's default `theme/` (`config.THEME_DIR`). The meaning colors (statuses, confidence, places, branches, tags) are the toolkit's own map tints.
- **Icons can come from the theme**: a theme with a `favicon.svg` (plus, optionally, `favicon-dark.svg`, `favicon.ico`, and `apple-touch-icon.png`) gives every tree that uses it its icons. `/favicon/<name>` serves the theme's file (`app.theme_icons`). Without a theme favicon, the site draws its own, below.
- **The icon is the family's monogram**: the tab, bookmark and home-screen icons are the family's initials (Smith-Jones, SJ) in the theme's paper on a square of the site's color (`[site].theme_color`, else the theme's accent), drawn from the config when asked for (`icons.py`), so every tree has its own with no setup.
- **Icons are per-vault overridable**: one clone can serve several vaults, so a vault that wants its own puts them in `branding/` beside its `site_config.toml` (`config.BRANDING_DIR`): `branding/favicon/<name>` beats the drawn icon of that name, `branding/logo.png` heads the topbar (`logo_url`), and `branding/crest.svg` (or `.png`, `.webp`, `.jpg`) is the family's crest or emblem, set beside its name on the home page; without one, the name's initials stand in as a monogram (`app.home_title`). The override is file by file and optional. Branding mtimes feed `asset_v` and the favicon `<link>`s carry `?v=`, because browsers cache a favicon far harder than a stylesheet.
- **Colors are generated, not hand-picked**: region pills get OKLCH hues by geography, spread over the places each tree uses (see `# Region badge colors` in `vault.py`; the places themselves are `site/places.tsv`); attribute badges reuse the knobs *inverted* so they scan as a different species; branch hues come from config or spread evenly round the wheel.
- **Two status signals**: profile confidence is a 3-bar meter from `research_confidence`; each `edge_mother`/`edge_father` value is a colored elbow on the tree connector, in the person header, and under the corresponding Vitals label. The renderers are `tier_marker` and `edge_pair_marker`/`edge_badge_html`; enums are guarded by `../scripts/validate_person_enums.py`. An extension can add a marker of its own from a field `[site].person_fields` carries (the `tree_row_end`, `person_status` and `tree_legend` slots).
- **Avatars**: the person's optional `avatar:` wikilink to an image-bearing source note wins; otherwise the ladder-first image among the person's attached sources (`portrait → photo → photo_item → artwork → photo_place → map → gravestone`, ties broken by note `date:`); suppressed for private people.

Data conventions (frontmatter grammar, note templates, research method) live in `../vault-templates/` and `../guidance/` — this file only covers how the site renders them.
