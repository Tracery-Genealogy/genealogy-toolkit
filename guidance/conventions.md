# Vault Conventions

What a finished note holds, field by field and section by section. The templates in `vault-templates/` give the shape; this file gives the rules. Unusual families (placeholders, wives known only through their husbands, second wives, blended families) are in `guidance/unusual-families.md`. Where a guard checks a rule, its message says how to fix a failure, so the format details aren't repeated here.

## The person page

A person page is for a reader: what is known about this person, and how we know it. A finished page meets every rule below, and every claim on it rests on a source it cites.

A page lives at `People/<branch>/<surname>/<Name>.md`: the folder is its `surname:` and the file its `name:`, with underscores for spaces (`Avery_Example.md`); a woman takes her maiden surname when it is known. A file name already taken adds the birth year (`Avery_Example_1850.md`). The file name is the person's slug, used by links and the site config.

### Fields

- **`name:`** is the person's designation, and the page heading copies it exactly. `aliases:` lists every other form the records use (spellings, maiden or patronymic forms, anglicizations); omit it when there are none. `surname:` is the heritable surname, or `(Patronymic)` or `(Unknown)`.
- **`branch:`** is one of the site config's branches, and sets the folder.
- **`life_status:`** `living` (or a birth year after the site config's cutoff) redacts the person on the site. See Hard rules in AGENT-INSTRUCTIONS.md.
- **`born:` and `died:`** use the date grammar in AGENT-INSTRUCTIONS.md and agree with the Vital Information table.
- **`region:`** is where the person was born, or lived if that isn't known, as the place lies on today's map: a two-letter code for a US state or Canadian province (TX, QC), the country elsewhere (Sweden), a continent when only that is known (Europe). An old name may stand only inside one of those (Bohemia, Lower Canada); where the country or state has changed, use today's (a Prussian town takes the country it lies in now; Maine before 1820 is ME). A notable migrant gets origin → destination ("Sweden → TX"). It follows the account the page relies on, and is blank when unknown.
- **`description:`** says what the person did, where and when, at a length that fits what is known: a sentence for a major figure, a few words for a minor one ("Farmer's wife at Skarnes in Odalen"), "—" when nothing is. Describe the person, not their place in the tree: "Wife of John Example" repeats the page.
- **`attributes:`** are badges from the site config's tags, added only for a fact the page already sources. None missing, none unearned.
- **`father:` and `mother:`** link the parents, and each edge says how good the link is:
  - `confirmed`: an uncontradicted original record states it (a baptism naming the parents, a census giving the relationship).
  - `probable`: nothing contradicts it, but no original states it: an original only implies it (a child in a household whose relationships aren't given), or independent derivatives agree.
  - `disputed`: the link is contested; the case is in Evidence or a Hypotheses note, and research keeps working it until the link is confirmed, made probable, replaced or taken off, or the record that would decide it is named.
  - Anything weaker is not a link. The field stays empty and the edge says why: `open` (leads exist), `stalled` (no way forward now) or `brick_wall` (a documented hard stop). `unassessed` means nobody has looked.
  - Online trees are leads, never the basis of a link. An encyclopedia or wiki article is not a tree: weigh it as a derivative, and follow it to its sources.
- **`research_confidence:`** is confidence in the person's own data: identity, vitals and sources. Identification argues for it.

  | Situation | Value |
  |---|---|
  | An uncontradicted original that states who the person was and their vitals, or two independent sources that agree (at least one original) | `confirmed` |
  | Credible but incomplete, indirect or mildly conflicting: an original that only implies them (an age in a census), or a single derivative however detailed | `probable` |
  | A single weak source, an inference, or contradicted | `uncertain` |

- **`research_status:`** is the last research stage the page has completed (`guidance/research.md`, The pipeline): `unworked`, `extended`, `enriched`, `exhausted`, `audited` or `distilled`, or `problem` when a stage parked a decision for the user in Open Questions. A new page starts `unworked`. **`distilled_on:`** is the date distill last passed the page; a page that changed since, or cites a note that did, is distilled again.
- **`avatar:`** names an image source note that shows the person: a portrait or photo you have looked at, else their own grave, house or document, never an image led by someone else. When none shows them, leave it out and set `avatar_checked:` to the date you looked.

### Vital Information

The person's identity and how they attach to the tree; everything else is Biography. A cell holds the answer, not the argument: state the fact, cite it in the Source column with a bare link, and put the reasoning in Evidence. Rows not marked "on merit" are always present, "— | —" when unknown. An on-merit row appears only for a standing fact a record supports. More than one marriage numbers the rows Spouse (1), Spouse (2) in marriage order; Partner is a union the records show without a marriage. The site shows each parent edge as a badge, so a Father or Mother cell never restates it ("probable", "contested").

### Biography

The life, told once and in order, drawn from the sources and cited at each claim. A long life may take `###` subsections. Until it's written, the italic placeholder stays.

### Children

The numbered list lives only on the mother. A father carries one line per mother, in marriage order: _Children recorded under [[Mother_Name]]._ Every child needs a `mother:`, a placeholder when she is unknown.

- One item per child, in birth order. A child with a page is linked, with no dates (the site shows theirs). A child without one is plain bold text with their dates, in the date grammar.
- The fate is one of: stillborn, died in infancy, died in childhood, died young, adulthood, lived full life, unknown.
- The line of descent is marked "Direct ancestor."
- A known number of children whose names aren't recovered gets a last line saying how many, and where the gap is logged.
- With no list, one italic line says why: _No children recorded._ or _Children not yet researched._

### Evidence

How we know, for a reader as much as a researcher. Evidence is a state, not a log: rewrite it to the current conclusion. Each entry goes on the person it is about, once; facts about a marriage go on the wife. Leave out a subsection that has nothing in it.

- **Identification:** the argument that this is the person the page says, why `research_confidence` is what it is, and each candidate rejected, with the reason. An unlogged rejection gets adopted again.
- **Conflicting Evidence:** only where records disagree. An original beats a derivative: that is settled, so say it in Identification and leave the table. Two originals that disagree stay in the table, with the favored reading and why. Never choose silently.
- **Negative Findings:** a search that found nothing, so nobody runs it again. One line per record set (one collection or title, as searched for this person), opening with the date searched: what was read, the span and the spellings tried. An old line with no date takes the date it entered the vault, as `2025-06-30 or earlier:`. A partly read set says which part, and a fact about the set's coverage ("the registers begin in 1689") goes in its line. A search that couldn't run (a site that refused access, a lost sign-in) is not a negative: where the record would settle something, name it, and where it is, in that Open Question. Keep the line until a later finding answers it, then let the finding replace it.
- **Open Questions:** "the evidence doesn't yet establish ___; ___ would settle it." Name the likeliest kind of record when no single one is known. If no record could settle it, it isn't an open question; say so in Identification. A task goes in `02_Backlog/`. Delete a question once answered.

A contested claim or a wall that needs a full case gets a `Hypotheses/` note (see Topic notes).

## Source notes

Every source is a note under `Source_Notes/`. Its `people:` is the only link between a person and a source: person pages never list their sources.

- **Filing.** A note lives at `Source_Notes/<Category>/<Branch>/<Name>.md` and its kept file at the same path under `Source_Files/`, with the same name. Categories: Photos, Census, Vital_Records, Immigration, Military, Legal, Newspaper, and Archive for the rest (repository finds, books, articles, accounts). The branch is the main subject's. Name a note `<Subject>_<type>_<year>` (`Avery_Example_death_cert_1911`); the name, with spaces for underscores, is its title, and must be unique across the vault.
- **`people:`** names everyone the record is about, the main subject first: the site treats an image as being of whoever leads. Each person named cites the note somewhere on their page, or comes off the list. An illustration (a period map, a street scene) names nobody: it takes `people: []` and a `## Relevance` section instead, and a Context note reaches it.
- **`citation:`** says where the record came from, always. A quote inside a quoted value must be escaped or single-quoted, or the whole frontmatter breaks.
- **`originality:`** follows what was examined. An image of the record is `original`; an index, transcription, abstract, printed edition or compiled genealogy is `derivative`; a narrative work, an encyclopedia or wiki article included, is `authored`.
- **What someone tells you is a source.** A fact the user or a relative supplies is cited to a note of their account (`document_type: account`, `Avery_Example_account_2026` for an account of Avery Example), its citation saying who told it and when. It is `original` for what they saw themselves and `derivative` for what they were told; a story handed down is a lead to test, like a tree.
- **One note per record.** Once you've examined the original, move the index's `ids:` onto the original's note, point its citations there, and delete the index note. A derivative that adds its own content stays, cited only for that. `scripts/report_derivative_citations.py` lists candidates.
- **`ids:` is the dedup key.** Put every identifier there, not only in the citation, and search for it before creating a note. Two notes that look alike but are separate records name each other in `distinct_from:`.
- **The body:** a transcription, or a description of an image, and Notes on what the record establishes. Per-Person Findings only when the record says something different about each person, one line each in `people:` order.
- **A kept file** is small (JPEG, long edge at most 2400px). A multi-page document is one PDF of the relevant pages. A detail shot of the same item is embedded in the body; a separate item is a separate note. `file_private:` keeps a licensed scan off the site; `hidden:` keeps the whole note off it. `contributor:` credits the relative who sent it.

A note's richness is its grade, derived and never stored: A has a kept file, B a transcription or description, C is a stub. A routine index hit can stay a stub.

## Citing

A bare link (`[[Avery_Example_death_1911]]`) is a citation and renders as a numbered superscript. It asserts that the record names this person. An aliased link (`[[Example_photo_1920|the 1920 family photo]]`) is a mention and renders as prose, so it belongs inside a sentence. These hold in every section of every note:

- A citation hugs its claim, after the punctuation, with no space before it: `…in 1850.[[A]][[B]]`.
- Never in parentheses or brackets, a table cell included.
- Never where a noun belongs ("see [[X]]" prints "see ¹"); alias it instead.
- Never an aliased link where a citation sits, after a period or another citation, where it runs into the text.
- Cite the best evidence: the original where it has been examined, not its index.

## Topic notes

Context and Hypotheses notes are published beside the people they concern. Each person in a topic note's `people:` gets it under Related topics, so a page never links one as a source or lists it in Vital Information. A living main subject, or `hidden: true`, keeps the note off the site.

- **Context notes** hold background several pages share, written once: a surname, a place, a community, a migration, an event, a custom, or a reference explainer for a system the records assume (land tenure, currency, ranks). Pick the category for what the note is about; `other` only when none fits. Name the file for the subject (`Huguenots.md`), with no dates and no suffix. A work the note draws on gets its own source note and is cited inline. Every image needs a source note of its own, an illustration included, and is embedded on its own line. The optional Document Sources table lists further notes as aliased links.
- **Hypotheses notes** hold a contested claim or a wall: a claim one record could decide, the case for and against with citations, and that record. `points_for` and `points_against` are short headlines, with no links. Settled in favor: fold the conclusion and its citations into the pages and delete the note. Rejected: keep it only while a public tree still carries the wrong link; otherwise record the rejection in Identification and delete it.

## Research site notes

`03_Research_Accounts/` holds one note per research site, for anyone using it: current access, coverage, the shortest reliable way to search it, how to get images out, and any limit that could cost money or produce a false negative. Current state only; rewrite rather than append. Nothing about one family, never a password, and no searches or session history.

## Records to order

`04_Records_To_Order/` holds one note per offline or paid record worth requesting, once the free avenues are spent and the record would decide a real dead end: what it is, why it matters, and where to get it. Ordering it is the user's call. Delete the note once the record is in hand and worked into the vault.

## When facts change

A fact about a person also appears on other pages: the mother's Children list, a spouse's row, the children's parent rows, context notes. `scripts/person_sources.py <slug>` lists them. Update every page the change touches. When an original now carries a claim, drop the derivative's citation there.
