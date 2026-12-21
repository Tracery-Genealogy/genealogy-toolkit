# Vault Conventions

The rules that span notes: how sources, citations, parents, confidence and evidence are written so the guards pass and the site renders them correctly. What each file looks like, field by field, is in `vault-templates/`; how to research is up to you and your own preferences.

## Sources

**Every source is a markdown note under `Source_Notes/`**, with no bare-citation tier and no note-less source. The note spec is `vault-templates/source.md`. A source note's `people:` field is the single source of truth for person-to-source linkage, and person files never list their sources.

- **Originality follows what was examined.** A photographic or digital facsimile of the original document is `original`; changing the medium does not change the record. A printed edition, transcription, abstract, translation, calendar or compiled genealogy is `derivative`, as is an index or database row consulted without its underlying image. When the cited underlying image establishes the fact, use `original` and say in the note body that the image was examined.
- **One note per record.** Once an original is examined, move its index's `ids:` onto the original's note, repoint the index's citations, and delete the index note (if the original already holds that id key, the index note stays as the way back, uncited). A derivative that adds content of its own, such as a printed genealogy's commentary, stays a note; take its citation off any claim the original now carries. `scripts/report_derivative_citations.py` lists candidates.
- **`ids:` is the dedup key.** Search an identifier across `Source_Notes/` before creating a note, and put identifiers in `ids:`, not only in the citation: an id buried in citation prose is invisible to dedup. The keys live in the site config.
- **Save binaries small.** Photographs as JPEG, long edge at most 2400px, aiming under about 1 MB; PNG only for line art. Trim PDFs to the relevant pages. The web page is the destination, not archival storage.

## Citing

- **Bare or aliased.** A bare wikilink (`[[Avery_Example_death_cert_1911]]`) is a citation and renders as a numbered superscript. An aliased wikilink (`[[Example_family_group_photo_c1920|the c.1920 Example family photo]]`) is a mention and renders as a normal prose link, so it belongs inside a sentence, never where a citation sits (straight after a period or another citation, where it runs into the text: "in 1850.Refugio certificate"). A bare citation asserts the record names this person, and `validate_citations.py` checks it against the note's `people:`. So when one item in an otherwise uniform list carries the other style, read it as deliberate (it usually marks the one record that does not identify the person) and never normalize it away.
- **A citation hugs its claim.** These are rendering mechanics and hold wherever a citation sits: Biography, Vital Information, `## Children`, Evidence, context and hypothesis notes.
  - No space in front: `…his identifying mark.[[X]]`, not `…his identifying mark [[X]].`, which publishes as "mark ²." with the number floating off its claim. Sentence punctuation goes in front of the citation.
  - Several sources for one claim run together with no separators: `.[[A]][[B]]` publishes as "panels.³,⁵" (the stylesheet supplies the comma).
  - Never wrap a citation in parens or brackets: `([[X]])` publishes as "(11)", and `[[[X]]]` mis-parses into a dead link.
  - A bare citation must not stand where a noun belongs: `see [[X]]` publishes as "see ¹". Drop the cue word or alias the link (`see [[X|the parish baptism register]]`).

  `validate_citation_spacing.py` and `validate_citation_parens.py` enforce the first two; `validate_narrative_citations.py` flags the third for you to judge.

## People and Parents

- **The `father:` and `mother:` links are the tree.** What each parent edge says about the link:
  - `confirmed`: an uncontradicted original record establishes it.
  - `probable`: independent derivatives agree and nothing contradicts them, but no original has been found.
  - Anything weaker is not a link: the parent field stays empty, and the candidate goes in the child's Evidence (or a `Hypotheses/` note), naming the record that would decide it.
- **`research_confidence`** is confidence in the person's own data (identity, vitals, sources):

| Situation | `research_confidence` |
|---|---|
| Two independent sources agree (at least one original), or one original record, uncontradicted | `confirmed` |
| Credible but incomplete, indirect, or mildly conflicting, including a single derivative source, however detailed | `probable` |
| Single weak source, inference, or contradicted | `uncertain` |

- **Structural people** get a file when the data model needs one: a mother to hold a children list (a placeholder mother when she is unknown), a spouse to keep unions straight. Shapes are in `vault-templates/person.md`.
- **Children are stored once, on the mother**: the numbered `## Children` list lives only on her file, and a father carries a one-line pointer per mother. Blended families: `guidance/blended-families.md`.

## Evidence

- **Evidence is a state, not a log.** Rewrite the person's `## Evidence` to the current conclusion rather than appending history. Its four subsections are specified in `vault-templates/person.md`.
- **Conflicts are never silently resolved.** An open conflict goes under `### Conflicting Evidence`: both versions, which you favor, and why. When it resolves, keep the conclusion and its citation in `### Identification`, Vital Information or the Biography before deleting the entry.
- **Rejections are recorded.** A rejected candidate or undone over-merge goes in `### Identification` with its reason, so it is not re-adopted later.
- **Evidence goes on the person it is about**: whoever fills the blank in "the evidence doesn't yet establish ___". Facts about a marriage itself (its date, place, bond) go on the wife's file, beside the children. One copy, never duplicated.
- **A `Hypotheses/` note** holds a contested claim or a wall: evidence for and against, and the record that would decide it. When settled in favor, fold the conclusion and its citations into the person's page and delete the note. When rejected, keep it as `status: rejected` only while a public tree elsewhere still carries the wrong link; otherwise record the rejection in `### Identification` and delete it.

## When Facts Change

Facts about a person appear on other pages too: the mother's children list, spouse rows, the children's parent rows, context notes. `scripts/person_sources.py <slug>` lists the person's sources, then every other page that states facts about them. Update each one the change touches, and when an original now carries a claim a derivative carried, drop the derivative's citation there.
