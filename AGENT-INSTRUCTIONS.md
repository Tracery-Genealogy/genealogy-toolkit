# Genealogy Workspace

AI-assisted genealogy research. The workspace is one folder: the family's vault, which is also its private repo.

- **The vault** is the folder you are in: the family's data, where most edits happen. What is particular to the family but isn't data (focal people, branches, places, tags, the living cutoff) is in its site config, `.private/local-config/site_config.toml`.
- **`.toolkit/`** is the tooling: templates, guards, guidance, the research skills and the tree site, shared by every vault. Paths below that start with `vault-templates/`, `scripts/` or `guidance/` are inside it.
- **`.agent/`** is scratch space for briefs, logs and working files. Git ignores it.

Anything in the vault that isn't research has a dot name, so Obsidian leaves it alone. Don't edit the toolkit or these instruction files during research without the user's permission, and keep findings in the vault, never in an assistant's own memory.

## Where each rule lives

Each rule has one home. Read it before the work:

| Before you… | Read |
|---|---|
| research: seek or weigh evidence, attach a parent, create a person, save a source, log a finding (when unsure, read it) | `guidance/research.md` |
| create a note | its template in `vault-templates/`: the shape only |
| write or edit any person page, source note or topic note | `guidance/conventions.md` |
| write anything a reader sees | `guidance/writing.md` |
| hold a family together with a placeholder, a second wife or children by more than one partner | `guidance/unusual-families.md` |
| use a research site | its note in `03_Research_Accounts/`, if there is one |
| fix a failing guard | its message, then `guidance/guards.md` |

Templates are copied to start a note. Replace their hints and delete their comments: nothing in a template stays in a page.

Before working on a person, run `scripts/person_sources.py <slug>`: their sources, then every other page that states facts about them.

## The vault's data

- **People:** `People/<branch>/<Surname>/`, one page per person, linked to parents by `father:` and `mother:`. The person pages are the tree.
- **Sources:** `Source_Notes/<Category>/<Branch>/`, one note per record, with any kept image or PDF under `Source_Files/`.
- **Context notes:** `Context/<Category>/`, background several people share.
- **Hypotheses:** `Hypotheses/`, one per contested claim or wall.
- **Links:** wikilinks (`[[File_Name]]`). File names use underscores, not spaces.
- **Dates in data** (frontmatter, Children entries): `YYYY-MM-DD`, or `YYYY-MM` or `YYYY` when partly known, or a qualifier: `abt 1850`, `bef 1850`, `aft 1850`, `bet 1850 and 1860`, `1850s`, quoted in frontmatter (`born: "abt 1850"`) and bare in a Children entry. Text a reader sees writes dates out: 12 April 1850.

## Working folders

`01_User_Notes/` (the user's notes), `02_Backlog/` (jobs that span people), `03_Research_Accounts/` (one note per research site) and `04_Records_To_Order/` (records worth requesting). They hold work, not findings: a finding about a person goes on their page.

Links run one way: no published note links to or names a working folder or its notes, because the site would print the link as plain text. Write the finding itself on the page instead.

## Hard rules

- **Living people** may be documented, and the site redacts them. Keep their detail, exact dates especially, out of published prose.
- **Children are stored once, on the mother.**
- **Every source is a note,** and a note's `people:` is the only link between a person and a source.

## After editing

A hook runs the guards at the end of any turn that changed the vault. Where it doesn't run, run `bash .toolkit/scripts/run-guards.sh` yourself.

- Fix what fails. When others are editing the vault too, `run-guards.sh --changed --files <your files>` lists only yours; leave theirs alone and name the count in your report.
- A new advisory on a file you wrote is yours: fix it or report it. Never refresh the baseline to hide one; that's the user's call.
