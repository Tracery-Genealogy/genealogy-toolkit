---
type: person
name: "[Full Name]"
aliases: ["[recorded name/surname variants, if any: alternate spellings, maiden or as-recorded surnames, anglicizations, patronymic forms. Flow list of quoted strings; omit the field entirely when there are none.]"]
surname: "[Heritable surname only, or (Patronymic) / (Unknown)]"
branch: "[configured branch]"   # from the [structure] taxonomy in the site config; sets the person's folder
life_status: living | deceased | unknown   # living (or a birth year after the site config's cutoff) redacts the person on the site; see Living people in AGENT-INSTRUCTIONS.md
born: YYYY-MM-DD
died: YYYY-MM-DD
sex: M | F | unknown
region: "[at-a-glance birthplace tag (primary residence if birthplace unknown), as the place lies on today's map: 2-letter code for US states and Canadian provinces (TX, NC, QC, ON), country spelled out elsewhere (Sweden, Germany), a continent when only that is known (Europe). An old name may stand only where it lies inside one of those (Lower Canada, Bohemia, Posen); one split between today's countries (Prussia, Pomerania, Galicia) needs the country the town is in now, and so does a US place whose state has changed (Maine before 1820 is ME). Notable migrants: origin → destination (\"Sweden → TX\"). Follows the account the page relies on, at its research_confidence. Blank if unknown.]"
description: "[one-line summary whose length scales with significance: a sentence with several facts for a major figure (\"English lawyer and regicide who signed Charles I's death warrant\"), a few words for a minor one (\"Immigrated to NYC\"), \"—\" when nothing notable is known, which is better than a diluted description of routine facts. Describe the person, not their place in the tree: \"Wife of Walter Example\" repeats the page; what they did, where and when (\"Farmer's wife at Skarnes in Odalen\") says something.]"
attributes:   # optional YAML list of badge slugs from the site config's [[tags]] catalog (war service, public office, clergy, gentry), added only when the fact is already sourced; the detail stays in the description or Biography. Omit when none.
mother: "[[Mother_Name]]"
father: "[[Father_Name]]"
edge_mother: unassessed | open | stalled | brick_wall | disputed | probable | confirmed   # the mother EDGE across its whole life. Unknown phase (no identified mother yet): open (leads exist) | stalled (stuck) | brick_wall (documented hard stop). Attached phase (a mother is linked): disputed (contested) | probable (derivative/provisional) | confirmed (original or two independent). unassessed = not yet evaluated (default). Attached values REQUIRE a real mother: link to an identified person; unknown values require none (validate_relationships.py). The research frontier is wherever a parent edge is in its unknown phase.
edge_father: unassessed | open | stalled | brick_wall | disputed | probable | confirmed   # the father EDGE; same menu and rules as edge_mother.
research_confidence: confirmed | probable | uncertain   # confidence in this person's OWN data (identity, vitals, sources); which value applies is the table in guidance/conventions.md. Rendered as the 3-bar meter on the site.
avatar: "[[Avery_Example_portrait]]"   # optional wikilink to an image-bearing source note naming this person: the best image you have looked at that shows them, else their own grave, house or document. Omit to fall back to the best image they are first in `people:` of (portrait → photo → photo_item → artwork → photo_place → map → gravestone), then by note `date:`; an image led by someone else is never picked on its own.
# avatar_checked: YYYY-MM-DD   # optional, only with no avatar: the portraits, photos and stones naming this person were looked at on this date and none shows them (a relative's stone is evidence about them, not a picture of them). Silences validate_citations.py's no-avatar advisory; set avatar: instead if a new image does show them.
---

<!-- PLACEHOLDER SPOUSES

A placeholder spouse exists to hold children on their mother when the mother is otherwise unidentified. Apply these rules:

- Vitals include Full Name, spelled out exactly as the page's `name:` designation, Spouse, and only rows supported by an actual record or reasoned finding. Where the designation itself carries a doubtful element (a given name taken from trees, a surname unproven), the designation still leads. Never replace it with the hedge, as in `probably Elizabeth; surname unknown` — that is not her designation. Where the row has a source, the doubt may follow the designation in the same cell; where it has none, keep the cell to the designation alone and let `### Identification` carry the doubt, because `validate_vitals.py` reads a long unsourced value as commentary. Three cleanup passes have flipped this one row between wrong answers. Delete rows whose Value and Source are both `—`. Every retained Source cell contains either `—` or a source-note wikilink, never a blank.
- `region:` may be inferred from the husband's household, but only at the coarsest level his own record supports. State the inference in `### Identification`; never invent a town.
- Leave `mother:` and `father:` empty. Set both parent edges to `unassessed` only where nobody has assessed them; an assessment already recorded on the page is a finding, so keep it. A placeholder whose own name is undocumented is usually `stalled`, because the block is upstream of the records: there is nothing to search her parents under until a record names her, and the edge lifts the moment one does. Never flatten a stated `open`, `stalled`, or `brick_wall` to `unassessed` on a cleanup pass.
- `research_confidence: uncertain` is the placeholder default, because her existence is established but her identity is not. It is a default, not a ceiling: where her own vitals are directly sourced (a headstone giving her death date and age, say) a page may argue a higher value, and a reasoned assessment already on the page is never overwritten by a cleanup pass.
- Open the Biography by stating plainly that the page is a placeholder and why it exists, then give what the husband's records establish about the household. Write plain prose, not a whole-italic body.

Never remove sourced or reasoned evidence merely to reduce a placeholder to this shape. -->

# [Full Name]   <!-- verbatim copy of the `name:` field — no titles, epithets, or annotations -->

## Vital Information

<!-- The person's identity and skeleton: who this is and how they attach to the tree. Everything else is biography.

A cell holds the answer, not the argument for it. State the fact, cite it in the Source column, stop. Reasoning, rejected readings, conflicts and empty searches go in `## Evidence`; detail and context go in the Biography.

The table below is the full row set in its required order (`validate_vitals.py` enforces both). Rows not marked `[on merit]` are a checklist: fill each whenever known, and an unfilled cell is an em dash alone. `[on merit]` rows are the opposite — blank is normal, never go looking. When in doubt it goes in the biography.

Father/Mother cells hold the link and its qualifiers, or the standing lead, or an em dash; the site prints the edge status as a badge, so never restate it ("Contested.", "Unknown"). Source column: bare wikilinks to source notes, never aliased — aliased renders as a prose link, not the superscript. -->

| Field | Value | Source |
|---|---|---|
| Full Name | [name, with every recorded variant the person is evidenced to have borne] | [[Source_Note_Stem]] |
| Born | [date], [place] | [[Source_Note_Stem]] |
| Baptized | [on merit] [date], [place] | [[Source_Note_Stem]] |
| Immigrated | [on merit] [date], [port or ship] | [[Source_Note_Stem]] |
| Naturalized | [on merit] [date], [court] | [[Source_Note_Stem]] |
| Died | [date], [place] | [[Source_Note_Stem]] |
| Burial | [cemetery, city, state] | [[Source_Note_Stem]] |
| Father | [[Father_Name]] | [[Source_Note_Stem]] |
| Mother | [[Mother_Name]] | [[Source_Note_Stem]] |
| Spouse | [[Spouse_Name]] (m. [date], [place]); number as Spouse (1), Spouse (2), … in marriage order when there is more than one | [[Source_Note_Stem]] |
| Partner | [on merit] [[Partner_Name]] — a union the sources document without a marriage | [[Source_Note_Stem]] |
| Occupation | [on merit] [standing trade or office] | [[Source_Note_Stem]] |
| Residence | [on merit] [place] | [[Source_Note_Stem]] |
| Faith | [on merit] [denomination or congregation] | [[Source_Note_Stem]] |
| Military | [on merit] [unit, rank] | [[Source_Note_Stem]] |

## Biography

<!-- Narrative biography drawn from sources. Cite inline per Citing in guidance/conventions.md: a bare [[Avery_Example_death_cert_1911]] is a numbered citation, an aliased link a prose mention. For a long life, break it into discretionary `###` subsections (e.g. ### Early life, ### Emigration, ### Later years). Leave this comment in place when you write the prose below it — it is guidance for the next editor, not content to replace. And until a biography is written, keep the italic placeholder line below. -->

_Biography not yet written._

## Children

<!-- Children are stored ONCE, on the MOTHER: the numbered list lives only on her file, and every child carries a `mother:` frontmatter link — when only the father is known, a placeholder mother holds the list (name "Unknown Wife of <Father Full Name>", surname "(Unknown)", sex F, filed in People/<branch>/(Unknown)/). The website pulls the mother's list onto the father's page, so a reader still sees everything in one place.

THE LIST: one numbered entry per child, in birth order, in exactly the shape below (the ` — ` after the name is format, not prose). Optional notes after the fate, then bare-wikilink source tags — citations here exactly as in the Biography, hugging what they follow (`ancestor.[[A]][[B]]`). Wikilink children who have their own person file, and give them NO dates: the site shows the child's own `born:`/`died:`, so a copy here would only go stale. Collateral children stay plain bold text with their dates in the YAML date grammar, em dash when unknown. Fates: stillborn, died in infancy, died in childhood, died young, adulthood, lived full life, unknown. Mark the lineage's line "Direct ancestor." List every known child; a known count with unrecovered names gets a final line saying how many remain and where the gap is logged.

NO LIST: when no children are known or the question is unresearched, a single italic line stands in (_No children recorded._ or _Children not yet researched._). The site publishes that line, so write it for a reader — a detached child link, a sibship moved to another file, or a sourced count without names gets said there in a sentence. Omit the section only when the file says nothing at all.

ON A FATHER: never a numbered list — one italic pointer line per mother, in marriage order, and nothing else: _Children recorded under [[Mother_Name]]._ The website parses that exact statement to decide whose list to pull onto his page (opens with "Children", says "recorded", mother linked before the closing period). Prose may follow on the same line; its wikilinks are deliberately ignored.

BLENDED FAMILIES (a wife who needs her own file, children by more than one father, `By …` placement clauses) are rare: read guidance/blended-families.md BEFORE writing one. validate_children_storage.py enforces all of this. -->

1. **[[Child_1]]** — *[fate]*. [notes] Direct ancestor.[source]
2. **[Child_2]** — b. [date], d. [date]. *[fate]*. [notes][source]

## Evidence

<!-- The evidence layer, not the life (that is the Biography's job). A state, not a log: rewrite on each pass — no session narration, no "Pass 2026-07-10" entries, no detailing answered questions, no restating what the Biography already says. Use bullet points throughout, except for the Conflicting Evidence table — older files carry prose paragraphs here; migrate them to bullets whenever you rewrite the section. Four subsections, in this order; omit any that are empty. -->

### Identification

<!-- Why this person is who the file says: the argument connecting the records, the rationale behind research_confidence, and candidates explicitly REJECTED with reasons (an unlogged rejection gets re-adopted). An argument, not a diary — rewrite it when the evidence changes. -->

- [Identification evidence or rejected candidate, with reasoning.]

### Conflicting Evidence

<!-- Only when sources actually disagree (sources that agree are not a conflict: say it in Identification): both versions, which is favored, why. Never silently choose. When a conflict resolves, first carry its durable conclusion and citation into Identification, Vital Information, or the Biography as appropriate; then delete the row. Omit the subsection (and table) when there is no unresolved conflict. -->

| Fact | Source 1 | Source 2 | Settled as |
|---|---|---|---|
| [fact] | [value] ([source]) | [value] ([source]) | [which is favored and why] |

### Negative Findings

<!-- Searched and found nothing: one dated line per record set ("2026-07-19: no obituary in the county paper, 1918–1925"). Never delete one, since deleting it means someone redoes the search; when a record set is searched again, fold the new search into its line (span, spellings tried, latest date). -->

- [YYYY-MM-DD: negative finding.]

### Open Questions

<!-- The gaps: every entry must fit "the evidence doesn't yet establish ___; ___ would settle it." An entry that reads as a task or plan belongs in 02_Backlog/ or 04_Records_To_Order/, not here. Delete when answered. -->

- [What the evidence doesn't yet establish, and the record that would settle it.]
