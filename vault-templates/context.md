---
type: context
category: "[surname | place | community | migration | event | customs | reference | other]"
people:                                    # the canonical link: each listed person gets this note in their "Related topics". FIRST = primary subject. Also gates privacy: a living PRIMARY (first) person, or hidden: true, withholds the note from the site.
  - "[[Person_One]]"
  - "[[Person_Two]]"
region: "[optional geographic tag, person-style: a place ('Sweden', 'NC', 'QC') or a chain ('Switzerland → PA'); rendered as the same colored pills]"
start: "[optional — when the note's subject begins, vault date grammar: 1638, 'abt 1712', '1840s'; omit rather than invent]"
end: "[optional — when it ends, same grammar]"
cover: "[[Source_Note_Stem]]"   # optional cover image — a wikilink to an IMAGE-BEARING SOURCE NOTE (never a raw file path). Shown as a banner on the note page and a thumbnail on /context cards. Omit to auto-pick the first image in the Document Sources table below.
---

<!-- A Context note (descriptive background). Lives under Context/<Category>/, served at
     /note/, browsable at /context, and linked from each profile in `people:` via its
     "Related topics" section. Never list a topic note in a person's Vital Information
     Source column or biography — that's for evidence/documents; the people: field is
     the link. Secondary works this note draws on (a county history, a published
     genealogy) get their own source notes (document_type: book/other) and are cited
     inline like any other source, rather than a frontmatter `source:` blob.

     Name the file for the subject itself (Pale_of_Settlement.md, Huguenots.md) — the
     stem, underscores to spaces, is the display title. No _Context suffix (the folder and
     type already say that), and no dates in the name (start/end render as the period).

     Pick the category by what the note is fundamentally ABOUT — not the closest-sounding word:
       surname    — a family name: origin, meaning, spelling drift, and this family's line of it.
       place      — a specific place the family lived: a shtetl, valley, town, settlement, landmark.
       community  — a people or congregation the ancestors belonged to (Huguenots, Quakers,
                    a town's parish): who they were, beliefs, fate.
       migration  — a movement: why a group left, the route, where they landed.
       event      — a datable happening the family lived through: a war, founding, famine, pogrom.
       customs    — a practice people chose that explains patterns in the records
                    (naming habits, endogamy, land inheritance).
       reference  — a cross-cutting explainer of a system the records assume: military ranks,
                    land tenure, currency, calendars, record-keeping.
       other      — genuinely none of the above (e.g. a pattern across the tree itself). If several
                    "other" notes start to look alike, that's the cue to mint a real category.
     A new category also needs: scripts/validate_topics.py CATEGORIES, site/vault.py
     _CONTEXT_CATEGORY_ORDER/_LABELS, site/static/research.js, the chip label maps in
     site/templates/topic.html and _topic_card.html, and a .topic-card--<cat> accent in style.css. -->


# [Title of the context]

> [One short paragraph: what shared context this note covers (a place, community, era, event, or naming/cultural custom), and which people it stands behind. State that it is gathered here once so it can be referenced from each profile rather than repeated.]

[Write the body in whatever sections fit the subject. There is no required structure. Tell the history plainly and tie it back to the named people where it helps. End with the sources below.]

![[Source_Note_Stem|Optional caption]]

<!-- Body images: a standalone `![[...]]` embed line renders on the site as a captioned
     figure. Point it at a source note (`![[Note_Stem]]` or `![[Note_Stem|Caption]]`) or at
     the binary the Obsidian way (`![[File.jpg]]`) — either resolves through the source
     note that OWNS the image, so it ships, stays privacy-gated, and links to its citation.
     Every image needs an owning source note, including pure illustrations (a period map,
     an engraving): give those a source note with document_type map/artwork/photo_place and
     the provenance in `citation:` — people: may be empty for illustration notes that only
     a topic note references. An embed with no owning source note is dropped from the page. -->


## Sources

- [Secondary works, reference sites, and any primary records the account rests on. These are context notes, not transcriptions, so cite the scholarship rather than a single document. A secondary work worth citing gets its own source note (document_type: book/other) and is cited inline like any other source — bare wikilinks render as superscripts, aliased ones as prose links.]

## Document Sources

<!-- Optional. Link additional source notes worth surfacing here even if not cited
     inline above; an image-bearing source note renders as a thumbnail. Use an
     aliased wikilink ([[Source_Note_Stem\|Description]] — escape the pipe as \|
     inside the table) so these read as a curated appendix, not citations. Omit
     the whole section if there are no notes worth listing this way. -->

| Document | Type | Notes |
|---|---|---|
| [[Source_Note_Stem\|Description]] | [type] | [optional note] |
