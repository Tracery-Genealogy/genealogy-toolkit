# Genealogy Workspace

AI-assisted genealogy research. The workspace is one folder: the family's vault, which is also its private repo. Everything in it that is not research has a dot name (so Obsidian leaves it alone).

- The **vault** (private) is the folder you are in: the family data, where most edits happen. Everything particular to the family that isn't data (focal people, branches, places, tags, the living cutoff) is in its site config, `.private/local-config/site_config.toml`.
- **`.toolkit/`** (data-free) is the tooling: note templates, guards, guidance and the tree site, often shared by several vaults. Paths below that start with `vault-templates/`, `scripts/` or `guidance/` are inside it.
- **`.agent/`** is scratch space for briefs, logs and working files. Nothing in it is research, and git ignores it.

## Workspace Guidelines

- Don't edit the toolkit, AGENT-INSTRUCTIONS.md, AGENTS.md, or CLAUDE.md during research work without the user's permission.
- Keep findings in the vault, never in an assistant's own memory store: a separate store just duplicates and drifts.

## Where Each Rule Lives

Every rule has one home. This file holds only what any session needs before it opens anything else. For the rest, read the home before doing the work:

| Before you… | Read |
|---|---|
| add or change a source, a citation, a parent link, a confidence value or a person's Evidence | `guidance/conventions.md` |
| write or edit a person file: its fields, Vital Information, Children, Evidence | `vault-templates/person.md` |
| write a source note | `vault-templates/source.md` |
| write a context or hypothesis note | `vault-templates/context.md` or `vault-templates/hypothesis.md` |
| write a citation, in any section of any note | Citing in `guidance/conventions.md`: how a citation sits is rendering mechanics, not taste |
| write a blended family's Children: a second wife, children by more than one father | `guidance/blended-families.md` |
| use a research site | its note in `03_Research_Accounts/`, if the vault keeps one |
| fix a failing guard | `guidance/guards.md`, then the guard script's own header |

Before working on any person, run `scripts/person_sources.py <slug>`: it lists their sources, then every other page that states facts about them. There is no person-side list to read instead.

## The Vault's Data

Frontmatter and body structure follow the `.toolkit/vault-templates/*.md` files exactly; they are the authoritative spec, field by field. Wikilinks (`[[File_Name]]`) connect files; file names use underscores, not spaces (`Avery_Example.md`).

- **Person notes** — `People/<branch>/<Surname>/`, one file per person; parents linked via `father:`/`mother:` frontmatter. The person files ARE the tree.
- **Source notes** — `Source_Notes/<Category>/<Branch>/`, a markdown sidecar per document (citation, `people:` list, what it establishes), with the image embedded when one is kept.
- **Source files** — `Source_Files/<Category>/`, the image or PDF binaries the source notes embed; served by the site at `/src/`.
- **Context notes** — `Context/<Category>/`, background shared by several people (a place, community, migration, event, surname origin, custom, or a reference explainer), written once and linked to each person via the note's `people:` field.
- **Hypothesis notes** — `Hypotheses/`, one per contested or unresolved claim (a brick wall, a rejected attribution), with evidence for/against and the record that would decide it.
- **Dates**, wherever they are written (`born`, `died`, a source's `date`, a `## Children` entry): `YYYY-MM-DD` when exact, `YYYY-MM`/`YYYY` when partly known, quoted GEDCOM qualifiers when inexact: `"abt 1850"`, `"bef 1850"`, `"aft 1850"`, `"bet 1850 and 1860"`, `"1850s"`. Never write months as words there. Reader-facing text (the Vital Information table, the Biography, Evidence) writes a date out: 12 April 1850.

## Working Folders

Working notes, not research; small and disposable, culled as you go. In the starter vault: `01_User_Notes/` (the owner's own notes), `02_Backlog/` (jobs that span people), `03_Research_Accounts/` (one note per research site: access and tradecraft, from `vault-templates/account.md`) and `04_Records_To_Order/` (offline or paid records worth requesting). Per-person findings never go in them: they live on the person's file.

**Links into these folders run one way: never from a published note.** No wikilink to a working folder or its notes, and no naming one in prose or as a path — the site resolves only people, sources and topics, so `[[2026-07-15_Example_descendant_reply_leads]]` or a raw `02_Backlog/_Shared.md` path publishes verbatim on a reader's page, workflow sentence and all. Write the finding itself into the person's Evidence instead of pointing at the plan that produced it; Obsidian backlinks give the reverse hop for free.

## Hard Rules

- **Living people** can be documented in the vault and are redacted on the site (own page → name + "(private)"), so their name elsewhere is not a leak — but keep their withheld detail out of published prose, exact dates especially, and leave kept source scans unredacted.
- **Children are stored once, on the mother**: the numbered `## Children` list lives only on the mother's file; a father carries a one-line pointer per mother; every child needs a `mother:` link (a placeholder mother when unknown).
- **Every source is a note**, and linkage runs one way: a source note's `people:` names who it is about, and person files never list their sources.

## After Editing the Vault

The workspace's hook (`workspace/settings.json`, linked in as `.claude/settings.json`) runs the read-only guard sweep at the end of any turn that changed the vault. Where it doesn't run, run the sweep yourself after editing: `bash .toolkit/scripts/run-guards.sh`.

- **Fix what fails.** If others are editing the vault too, `run-guards.sh --changed --files <the files you changed>` lists only problems in yours; its closing count of problems elsewhere is theirs: name it in your report and leave those files alone.
- **The footer lists advisories new since the baseline.** A new one on a file you wrote is yours: fix it or name it in your report. Never run `--write-baseline` to make one go away; refreshing the baseline is the owner's call.

What each guard checks: `guidance/guards.md`.
