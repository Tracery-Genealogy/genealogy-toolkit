# Vault Guards

The guards are read-only scripts in `scripts/` that check the vault after edits. Each enforces a rule whose home is named below. A guard's message says what is wrong and how to fix it; its header holds the exact checks, the exemptions and the reasons for them.

## Running them

A hook runs the whole sweep at the end of any turn that changed the vault. By hand: `bash .toolkit/scripts/run-guards.sh`, with the venv from SETUP.md (`PY=~/.venvs/genealogy-site/bin/python`; an older Python fails). It takes seconds.

- **Errors fail the sweep.** It prints a line per guard, and every error under a failing one.
- **Advisories** (`~` lines) never fail. The footer counts those new since the vault's baseline and names them; run a guard directly to see all of its own. Refreshing the baseline (`--write-baseline`) is the user's call.
- **The file checks come first.** `validate_no_conflict_markers` and `validate_frontmatter` ask whether a file can be read at all; when either fails, fix it before trusting the rest.
- **Scoped runs.** When others are editing too, `--changed --files a.md b.md` (or `--manifest <file>`) shows only problems in your files, plus any cross-file problem that names one. A scoped run is for a working turn; the full sweep is the gate before a commit or a publish.
- **A vault's own guards** are listed in its site config's `[guards].extra` and run after these.

## Which guard checks what

| Guard | Checks | Rule's home |
|---|---|---|
| `validate_frontmatter.py` | frontmatter parses as the site parses it | conventions, Source notes (`citation:`) |
| `validate_no_conflict_markers.py` | no git conflict markers | none |
| `validate_dates.py` | the date grammar | AGENT-INSTRUCTIONS, The vault's data |
| `validate_stems.py` | file names unique across People, Source_Notes, Context and Hypotheses | conventions, Source notes (Filing) |
| `validate_branch_side.py` | a valid `branch:` | conventions, Fields |
| `compute_sex.py --check` | `sex:` agrees with parent links (`--write` fills new files) | conventions, Fields |
| `validate_person_enums.py` | allowed values for `life_status`, the edges, `research_confidence` | conventions, Fields |
| `validate_research_status.py` | `research_status` is one of the research stages | conventions, Fields |
| `validate_relationships.py` | parent links resolve, edges agree with links, spouses link each other | conventions, Fields |
| `validate_regions.py` | `region:` segments are known places or aliases | conventions, Fields |
| `validate_attributes.py` | `attributes:` come from the site config's tags | conventions, Fields |
| `validate_vitals.py` | Vital Information rows and their order; advisory: a cell holding an argument | conventions, Vital Information |
| `validate_children_storage.py` | Children only on the mother, pointers on fathers, every child with a mother, item shape | conventions, Children; unusual-families |
| `validate_evidence_headings.py` | the four Evidence subheadings, in order | conventions, Evidence |
| `validate_source_coverage.py` | advisory: no sources, or `confirmed` without an original | conventions, Fields |
| `validate_sources.py` | the source schema, `document_type`, `people:`, unique `ids:`, filing, embeds, `distinct_from:` | conventions, Source notes |
| `validate_citations.py` | a bare citation's note names the person; `avatar:` and `avatar_checked:` | conventions, Citing and Fields |
| `validate_citation_spacing.py`, `validate_citation_parens.py`, `validate_narrative_citations.py` | how a citation sits in prose | conventions, Citing |
| `validate_person_tables.py` | advisory: an unescaped `\|` in an aliased link inside a table | the guard |
| `validate_links.py` | advisory: a link to nothing | the guard |
| `validate_workflow_links.py` | no published note links to a working folder | AGENT-INSTRUCTIONS, Working folders |
| `validate_topics.py` | topic note schema; advisory: a resolved hypothesis to fold in | conventions, Topic notes |

`scripts/person_sources.py <slug>` isn't a guard: it lists a person's sources, then every other page that states facts about them.

## Writing or changing a guard

- The header holds the exact checks, the exemptions and why. The message names the problem and the fix. The row above stays one line, pointing to the rule's home; the rule itself is never restated.
- A guard that reads prose skips what isn't prose the way its siblings do: `_vault.prose_masked_spans(text)` with `_vault.in_masked_span(spans, pos)`, never a private copy.
- An exemption is a judgment someone already made. Widen a guard only on purpose.
