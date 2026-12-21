# Blended Families in `## Children`

The everyday shape of a `## Children` section is in `vault-templates/person.md`: the numbered list lives once, on the mother; a father carries one italic pointer line per mother. This file covers the rare cases — a father with children by more than one woman, and a mother with children by more than one man. `validate_children_storage.py` enforces everything here (rules R1–R8, listed in its header).

**How the site handles a blended family.** A father's page pulls each pointed-to mother's list and keeps only his items, placing each item from evidence: a wikilinked child's own `father:` frontmatter (exact), or the item's `By …` clause. An item that no evidence places is never hidden — it shows on every father's page, which is the deliberate failure direction: visible and fixable, not silently dropped.

## A father with children by more than one wife

- **Every wife gets her own file**, ancestor or not — that is how his children by more than one wife stay straight, and it is cheaper than it looks. A non-ancestor wife gets a short stub: `mother`/`father` empty with both edges `unassessed`, a short Vital Information table naming her spouse, a paragraph of biography, and her `## Children` list.
- **File her under her own maiden surname** when it is known (`People/<branch>/Lane/Ada_Lane.md`) and under `(Unknown)` when it is not, naming the file `Unknown_Wife_of_<Husband>` or `<Given>_Wife_of_<Husband>`.
- **The father gets one pointer line per wife, in marriage order** — the site groups his page by mother in exactly that order, first wife first.
- **Never write the second sibship inline on the father** instead: a numbered list on a father is an R1 error, and a list of his own suppresses the pulled ones entirely.

## A mother with children by more than one father

- **The list stays one numbered sequence in birth order** on the mother. Her own page shows all of it; each father's page shows only his.
- **A child with a person file needs nothing special**: their own `father:` frontmatter places them exactly.
- **A file-less child (plain bold text) needs a `By …` clause** in its notes — and the SAME clause on every child of that union: `By [[Jordan_Example]];` when the father has a person file, `By her third marriage (Quinn Example).` when he does not.
- **A prose-only union needs an anchor.** Prose clauses place their children by grouping them with a sibling that frontmatter already placed, so at least one child in the group must have a file or carry the father's wikilink; otherwise the site has nothing to anchor the group to and shows the whole union on every father's page (R7).
- **A clause counts as an attribution only when it links someone or names a union** (marriage, wife, husband) — an ordinary note that happens to begin with By ("By 1910 the family had moved to Ohio") is not mistaken for one.
- **Attribute the ITEMS, never a group header line**: the site reads `By …` clauses on numbered items only, and a list split into groups by header alone is pulled onto each father's page whole (R8).
- **Never use `By` to name the MOTHER on her own list** ("By 1st wife Greta Lind"): a wife's children belong on that wife's own file, real or placeholder, and R6 flags an item attributed to a different wife.
