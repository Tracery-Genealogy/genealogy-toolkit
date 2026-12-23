# Unusual Families

The cases the person page's ordinary rules (guidance/conventions.md) don't settle: people who exist to hold the tree's structure, wives known only through their husbands, and families with children by more than one partner. `validate_children_storage.py` enforces the Children shapes here; its messages say how to fix a failure.

## Structural people

Some people get a file because the tree needs one, not because they were researched: a mother to hold a Children list, a spouse to keep unions straight. They are the only files besides direct ancestors that are created without being asked for.

## Placeholder wives

When a father is known and the mother isn't, a placeholder holds the children: `Unknown Wife of <Husband's Full Name>`, surname `(Unknown)`, `sex: F`, filed in `People/<branch>/(Unknown)/`. With a given name but no surname, she is `<Given> Wife of <Husband>`. When a record names her, rename the file and every link to it.

- **Name and identity.** The designation leads the Full Name row, even when an element of it is doubtful; the doubt goes in Identification. Her biography opens by saying what is missing and why the page exists, then gives what the husband's records show about the household.
- **Description and region.** Taken from the household, at the coarsest level his records support: "Farmer's wife at Skarnes in Odalen, 1700s". Identification says it is inferred. "—" only when not even that is known.
- **Parents.** Empty. A placeholder whose own name is unknown is usually `stalled`: there is nothing to search her parents under until a record names her. Keep any assessment already on the page.
- **Confidence.** `uncertain` by default, since her existence is established and her identity is not. A page may argue higher where her own vitals are sourced, such as a headstone.
- **Citations.** No note's `people:` names her, so her Spouse row and Children list cite the husband's and children's records as aliased mentions inside sentences.
- **Keep the evidence.** Never remove sourced or reasoned evidence to fit her page to this shape.

A wife who needs a file and doesn't have one (a second wife known from one record, say) is a gap for research, not something cleanup creates.

## A father with children by more than one wife

- **Every wife gets her own file**, ancestor or not. A wife who isn't an ancestor gets a short page: parents empty, a short Vital Information table naming her spouse, a paragraph of biography and her Children list. File her under her maiden surname when known, under `(Unknown)` when not.
- **The father has one pointer line per wife, in marriage order.** The site groups his page by mother in that order. Never write a second family as a list on the father: a list of his own hides the ones pulled from his wives.

## A mother with children by more than one father

- **One list, in birth order, on the mother.** Her page shows all of it; each father's page shows only his children.
- **A child with a page needs nothing more:** their `father:` places them.
- **A child without a page needs a `By …` clause,** the same one on every child of that union: `By [[Father_Name]];` when he has a page, `By her third marriage (Quinn Example).` when he doesn't. At least one child of each union needs a page or the father's link, so the site has something to group the rest by.
- **Attribute the items, never a heading line,** and never use `By` to name the mother on her own list: another wife's children belong on that wife's page.
