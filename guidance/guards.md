# Vault Guards

The guards are read-only validator scripts (`scripts/`) that check the vault after edits. They enforce rules that live elsewhere: this file says how the sweep runs and which guard checks what, the table below names each rule's home, and each guard's own header holds its exact checks, exemptions and the reasons for them. The whole sweep runs in ~2 seconds.

## They run automatically

A Claude Code `Stop` hook (`scripts/stop-guards.sh`, registered in `.claude/settings.json`) runs the sweep at the end of any turn that changed the vault and reports failures. Run it by hand anytime, and wherever the hook doesn't run: `bash .toolkit/scripts/run-guards.sh`.

- The sweep prints one summary line per guard, and under a FAILING guard every error it reported (capped, with the rest announced). It never lists all the **advisories**, the `~` lines, which never fail anything; run that guard directly to see them.
- What it does list is the advisory **delta**: the footer compares the current advisories with the vault's baseline (`.private/local-config/guard-advisory-baseline.txt`), prints `N new since baseline, M resolved`, and names the new ones. New ones on files you wrote are yours: fix them or name them, never quietly re-baseline over them. Refreshing the baseline (`run-guards.sh --write-baseline`) is a deliberate human act.
- `validate_no_conflict_markers` and `validate_frontmatter` run first: both answer "is this file readable at all", and when either fails, everything after it is reporting on data the site can't publish.
- A vault can add guards of its own: the site config's `[guards].extra` lists scripts (relative to the config) that run after the toolkit's, with the same output contract.
- Everything here is read-only.

Use the venv from SETUP.md (the guards find the site config on their own):

```bash
PY=~/.venvs/genealogy-site/bin/python   # an older Python fails the guards
```

## Scoped runs

When several people or agents edit a vault at once, a plain sweep shows each of them the others' work in progress. `run-guards.sh --changed --files a.md b.md` (or `--manifest <file>`, one path per line, or a manifest named by `$GENEALOGY_CHANGED_FILES`) runs the same guards and lists only problems in those files, ending with a count of what it set aside.

- **No list means no scoping.** `--changed` with nothing to scope to says so and runs the full sweep.
- **Cross-file failures stay visible.** Any line naming one of your files, by path or by `[[Stem]]`, is shown wherever it is reported. `compute_sex --check`, `validate_no_conflict_markers` and `validate_frontmatter` are never scoped.
- **The full sweep is the gate.** A scoped run exits 0 when only other files are red, which is right for a working turn and wrong before a commit or a publish.

## Which guard checks what

Run one by hand as `"$PY" .toolkit/scripts/<guard>` to verify a fix. "Advisory" means `~` lines that never fail the sweep.

| You changed | Guard | What it checks | The rule lives in |
|---|---|---|---|
| any person file | `validate_branch_side.py` | a valid `branch` | `vault-templates/person.md` |
| dates on a person or source note | `validate_dates.py` | the date grammar | AGENT-INSTRUCTIONS.md, The Vault's Data |
| a person created, or a parent link | `compute_sex.py --check` | `sex` agrees with parent links (`--write` fills new files) | `vault-templates/person.md` |
| a parent link, a parent edge, or a spouse field | `validate_relationships.py` | parent links resolve byte-exactly (a near-miss names the intended file; an ancestor with no file yet is allowed); an attached edge needs a linked parent and an unknown-phase edge none. Advisory: a spouse link not returned, or a near-miss spelling | `vault-templates/person.md` |
| a person's sources or confidence | `validate_source_coverage.py` | advisory only: no attached sources; `confirmed` without an original or two sources; free-text Source cells | `research_confidence` in `guidance/conventions.md` |
| a source note | `validate_sources.py` | the closed schema, `document_type` vocabulary, `people:` resolves (or a topic note, or `hidden: true`, reaches the note), `ids:` keys and their vault-wide uniqueness, folder, mirror naming, embeds resolve, `distinct_from:` names a source note. Advisory: duplicate candidates (a pair one note marks `distinct_from:` is settled), a long body with no standard heading, a gravestone with a memorial id but no image | `vault-templates/source.md`; Sources in `guidance/conventions.md` |
| a new file in `People/`, `Source_Notes/`, `Context/` or `Hypotheses/` | `validate_stems.py` | stems are unique across all four; run it clean before any bulk creation | `vault-templates/source.md`, Naming |
| research notes on a published file | `validate_workflow_links.py` | no link to, and no naming of, a working folder or its notes | AGENT-INSTRUCTIONS.md, Working Folders |
| a bare citation, a source's `people:`, or `avatar:` | `validate_citations.py` | a bare citation's source names the citing person; `avatar:` names a jpg/png note that lists the person; `avatar_checked:` is a YYYY-MM-DD date and not beside an `avatar:`. Advisory: a person named on a source they never cite (Photos exempt); no avatar but named on a portrait, photo or stone (`avatar_checked:` settles it) | Citing in `guidance/conventions.md`; `avatar` in `vault-templates/person.md` |
| how a citation sits in prose | `validate_citation_parens.py`, `validate_citation_spacing.py`, `validate_narrative_citations.py` | no parens around a citation, no space before one. Advisory: one standing where a noun belongs | Citing in `guidance/conventions.md` |
| a `## Children` list, a father's pointer, or a parent link | `validate_children_storage.py` | the list only on the mother, pointers on fathers, every child with a mother. Fails (R9) on an item that would publish a redacted person. Warns: frontmatter and list disagree; an item out of shape or copying dates (R10) | Children in `vault-templates/person.md`; `guidance/blended-families.md` |
| a person enum (`life_status`, `research_confidence`, the edges) | `validate_person_enums.py` | allowed values only. Advisory: MAYBE-LIVING | `vault-templates/person.md` |
| a `region:` | `validate_regions.py` | each segment is a key in `site/places.tsv` or an alias of one, chains joined with ` → `; a town or old name inside one key goes in the site config's `[regions]` `aliases` | `vault-templates/person.md`; the guard's header |
| `attributes:` | `validate_attributes.py` | slugs from the site config's `[[tags]]` | `vault-templates/person.md` |
| a `## Vital Information` row, its order, or a value cell | `validate_vitals.py` | canonical rows in canonical order (its error prints the sequence). Advisory: a cell carrying an argument | Vital Information in `vault-templates/person.md` |
| an Evidence subheading | `validate_evidence_headings.py` | the four subheadings, in order | Evidence in `vault-templates/person.md` |
| an aliased link in a table cell | `validate_person_tables.py` | advisory: escape the pipe as `[[stem\|label]]` | the guard's header |
| a wikilink in any published note | `validate_links.py` | advisory only: a link that names no note or file, which publishes as plain text | the guard's header |
| a context or hypothesis note | `validate_topics.py` | `type`, `category`, `status`, `people:` resolves. Advisory: a resolved hypothesis to fold and delete | `vault-templates/context.md`, `vault-templates/hypothesis.md`; Evidence in `guidance/conventions.md` |
| any edit, especially after a pull, rebase or stash pop | `validate_no_conflict_markers.py` | no git conflict markers | — |
| any edit, especially a hand-written `citation:` or `name:` | `validate_frontmatter.py` | frontmatter parses as the site parses it; otherwise the site publishes a subset of the note while every other guard passes | quoting in `vault-templates/source.md` |

The sweep runs all of these at once: the whole set takes seconds, and running everything is safer than guessing which single guard an edit touched.

## Helpers, not guards

`"$PY" .toolkit/scripts/person_sources.py <slug>` doesn't validate anything: it prints every source note whose `people:` names the person (grade, document type, citation), the agent-facing equivalent of the site's derived person page, then every other page that states something about them (the mother's list, spouse and parent rows, topic notes), which is the ripple list after a batch. Run it as the opening move before working on any person.

## Writing or changing a guard

- Put the rule's exact checks, exemptions and their reasons in the guard's header, and keep its row above to one line that points to the rule's home. Don't restate the rule here.
- A guard that reads PROSE must skip what isn't prose the same way its siblings do: `_vault.prose_masked_spans(text)` with `_vault.in_masked_span(spans, pos)`, never a private copy. It masks frontmatter, fenced blocks, code spans, HTML comments, and any line starting with `|` (table cells reach the reader by another path, and comments carry examples that cite on purpose). Identical private copies are how one guard quietly stops masking code fences and starts failing on an example.
- An exclusion in a guard's header is a judgement a person already made; widen a guard only on purpose.
