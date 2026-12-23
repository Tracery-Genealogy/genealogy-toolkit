---
name: 5-distill
description: Bring audited people's pages, and the notes they rely on, to finished. Invoke only when the user explicitly names /5-distill, the /research master routes people to the distill stage, or /autopilot hands out a page.
---

# Distill

Read `.toolkit/guidance/research.md`, `.toolkit/guidance/writing.md` and `.toolkit/guidance/conventions.md` first, and any house style the vault's own instructions add. Take up to about five people from one branch, starting with the routed one.

Bring each page, and the source and topic notes it relies on, to finished (Finished in research.md). Read it as a reader would, and fix what the vault's evidence supports: narrow or drop a claim its source doesn't carry, lower a rating the evidence doesn't hold up, and never raise one without a record. Anything only a new record could settle goes in Open Questions. Reading a record the page already cites is fine; a new search is not distill's job.

Then run `"$PY" .toolkit/scripts/cleanup_check.py <slug> ...` and `cleanup_check.py --publish <slug> ...` (`PY` as in `/research`), and clear what they list. Set `research_status: distilled` and `distilled_on:` to today on each person it reports clear. A file with no Evidence and no sources was seeded wrong: report it to the user instead of promoting it.
