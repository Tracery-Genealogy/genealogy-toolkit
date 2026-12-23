# Research Method

How to research in a vault, on top of its format. What a finished note holds is in `guidance/conventions.md`; read it first. How anything a reader sees should read is in `guidance/writing.md`. The craft itself (searching, reading records, reasoning about identity) is assumed, not taught.

## Principles

- **Settle it yourself.** Research can run unattended: decide and land whatever the records and this guidance let you decide. Ask, park or queue only what truly needs a person: an approval this guidance reserves for the user, a credential, a purchase.
- **Use only the access the user has.** Search free and public sites, and any account the user has signed in to themselves. Never sign in, solve a CAPTCHA, accept terms or pay for anything: those are the user's, and so is deciding whether a paid record is worth it.
- **A site that refuses automated access is the user's to open.** Look for the same record elsewhere first. Otherwise write the refusal in the site's note, and name the record in the Open Question it would settle.
- **Research the direct tree.** Records about collateral relatives are mined for the direct person, not researched for their own sake. The pipeline routes only direct ancestors and focal people.
- **Research deep, then write once.** Gather across avenues before editing; one thorough pass beats many shallow touches. Close cheap, high-value gaps before writing up.
- **Log negatives and rejections.** An unlogged empty search gets run again; an unlogged rejection gets adopted again. Where they go and how: Evidence in conventions.
- **A wall is a pivot, not a stop.** Log the state and move to the next line.

## The pipeline

Five stages, each a skill (`/1-extend` … `/5-distill`) with its own focus and exit. The first three grow the tree; the last two finish it.

| Stage | Does |
|---|---|
| extend | settles the person's parent edges and lands any parents the records support |
| enrich | works the go-to records for the person's time and place |
| exhaust | works the broad and lateral avenues |
| audit | verifies every source against its record, and every citation against its claim |
| distill | brings the page, and the notes it relies on, to finished |

- **`research_status`** records the last stage completed (Fields in conventions). It is a resume pointer, never a prediction, and the only place pipeline state lives: no pass dates, stage notes or process narration in prose.
- **Don't complete a stage on a stand-in.** If the work that defines a stage can't happen this session, leave the status where it was and say why. One source that won't open is ordinary: log it and carry on.
- **Finishing waits on the generation above.** The router (`scripts/pipeline.py`) holds audit and distill until each linked parent is `exhausted`, because a parent's records often revise the child's page.
- **Every tree has a target.** The site config's `[research].target_generation` is how far back research goes. At the target row no new parents are sought; people already past it stay on the tree, get no new research, and are audited and distilled like everyone else, since they are published.
- **A branch that stops growing turns to finishing.** Once nothing in it is left to extend, enrich or exhaust, the router offers its finishing work on its own: distill for pages that changed since they passed, then the publish check's items.
- **Park what a stage can't settle.** Write the decision and a recommendation in the person's Open Questions, set `research_status: problem`, and move on.

## Finished

A page is finished when it, and the notes it relies on, meet `guidance/conventions.md` and `guidance/writing.md` (and any house style the vault's own instructions add), and every claim rests on what it cites. Distill brings a page there; audit is the part that needs the records.

Once a branch stops growing, the same pass runs again with fresh eyes: the router hands every page in scope whose stamp has lapsed to distill. `/autopilot cleanup` does this for a branch that is still growing, when it has to be finished as it stands. Cleanup reads the records a page already cites, but opens no new searches and adds no people; what needs new records goes in Open Questions for the user. A branch is finished when every page in scope has passed since it, or a note it cites, last changed (`scripts/cleanup_check.py --publish <branch>` says so).

## The three research tiers

- **Tier 1**, owned by enrich: the obvious go-to databases for the person's time and place.
- **Tier 2**, owned by exhaust: the broad sweep (published genealogies, county and local histories, newspapers, book search). Check for a free full-text scan before queueing anything paid.
- **Tier 3**, a last resort: an offline or paid record, queued in `04_Records_To_Order/` (one note per record) only when the free avenues are spent and it would decide a real dead end. Otherwise name the deciding record in the person's Evidence and pivot. A queued record is never waited on: ordering it is the user's call.

## Weighing evidence

- **Cite originals; a derivative is a finding aid.** Mine it for the originals it points to, then fold it per One note per record (conventions).
- **Independence is argued, not counted.** A tree, a book and a website repeating one family's account are one source. Derivatives count separately only when you can name the distinct informants or records behind each.

## Extending a line

Attaching a parent is the highest-stakes edit in the vault: every generation above rides on it. What each edge means is in conventions; this is when to make the call.

- **Link on derivatives only once the originals they point to have come up empty or are out of reach** (a site that refuses automated access). Then the edge is `probable`, and Evidence names the record that would decide it.
- **When derivatives are split, or may share one origin, don't link.** Park the case in the child's Open Questions.
- **A contested link that stands is `disputed`,** and stays work for extend until it is confirmed, made probable, replaced or taken off, or its case is argued in an open Hypotheses note naming the record that would decide it.
- **A lead is not a link.** No person files for unproven candidates; log the candidate family in the child's Evidence, or a Hypotheses note once substantially worked.

## Creating people

- **The focal people come first.** A new vault has none: create the person the user names, from what they tell you (cited to their account, Source notes in conventions), and add their slug to the site config's `[people].focal`. A couple is two focal people.
- **A focal person's spouse and children are recorded, not researched.** The spouse gets a page when the user names them, and the children go on the mother's list from what the user says. To research the spouse's ancestry too, make them focal.
- **Direct ancestors** always get a page, and so do structural people when the tree needs them (`guidance/unusual-families.md`).
- **Everyone else only when the user asks.** A collateral's findings still get recorded: a sibling's dates in the mother's Children list, anything a reader of a direct ancestor would want on that ancestor's page, and the record's note attached to that ancestor through `people:`.
- **A record that informs no direct ancestor is not kept.** Log the coverage as a negative where it settles something. A record set yielding only collaterals is finished, not blocked.

## What to save

- **Save the image when it is about the person, or worth seeing:** a grave from any site, an obituary or clipping, a portrait, a signature, their house, something they made, an original striking as an artifact. Skip it when the person merely appears in a record page (one row of a census sheet). A contributor's photo from a memorial site may be saved and published, credited by name.
- **Delete the download** once the record is dealt with. The note, its citation and `ids:` lead back to it.
- **Most sources stay stubs.** Upgrade one when its evidence matters to an argument or you cite it in prose.

## Logging

- **A negative covers only what was searched.** Before logging an absence, run a control search for a name or place you know the index holds in that place and years; if it finds nothing, the index doesn't cover them and the null says nothing. A session that lost its sign-in, a preview of part of a volume, or a search that didn't finish is not a negative either.
- **Before logging a surname negative, retry with wildcards,** first letter included where the site allows it, and spell the variants out by hand where it doesn't. Spelling varied, and an index inherits the clerk's version. Search a woman under her maiden name as well as her married one.
- **Cross-person work:** if you know the answer, write it now, wherever it lands, reading the whole note you edit. Work that needs research of its own gets a `02_Backlog/` line and a mention in your report.
- **Prune as you go.** Delete answered questions and superseded speculation; a later finding replaces the negative it answers.

## Working folders

- **`02_Backlog/`** holds jobs that span people: a context note serving many, a vault-wide fix, a transcription backlog. One branch's work goes in `02_Backlog/<Branch>/_<Branch>.md`, the rest in `02_Backlog/_Shared.md`: one line per item (what, where, why), deleted when done. Keep each list near empty.
- **`03_Research_Accounts/`** holds one note per research site: read a site's note before using it, and write what you learn into it, starting one from `vault-templates/account.md` when there is none (Research site notes in conventions).

## After a research batch

- A parent edge found, lost, strengthened or weakened: revisit it.
- Evidence about the person stronger or weaker: revisit `research_confidence`.
- New places or facts: revisit `region`, `description`, `attributes` and the Biography.
- Ripples: When facts change (conventions), and any backlog item the finding settles.
- A stage's exit met, or a problem parked: set `research_status`.
