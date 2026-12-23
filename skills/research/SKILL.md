---
name: research
description: Run the five-stage genealogy research pipeline, one routed unit at a time. Use for "/research", research on a named person or branch, "keep researching", "keep going", "grow the tree", stage-biased research, or problem review. For unattended, continuous research, use /autopilot.
---

# Research pipeline

Read `.toolkit/guidance/research.md` first, and the vault's own instructions (`AGENTS.md`), which win where they differ. The numbered stage skill owns the routed work; this master owns selection, looping, and reporting.

Interpreter: `PY="${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}"`.

1. Run `"$PY" .toolkit/scripts/pipeline.py [Branch] --next [--stage S] [--person P]`. It prints the next few units, `slug stage [spouse]`. If it says there are no focal people, create the person the user named (Creating people in research.md) and run it again; ask only if they named nobody.
2. Take the first unit unless another person's next stage is clearly better now, on the list or not: one that builds on context you already hold, or one this session's tools can do properly. Work a couple together.
3. Invoke the unit's stage skill (`/1-extend` … `/5-distill`).
4. Land one unit, then report the target, findings including negatives or rejections, files changed, queued decisions or records, wall or pivot, and next route. Suggest committing after a significant landing.

**Momentum.** When a unit's records also serve a nearby direct person, such as a spouse, a parent or the generation above, carry on with them while the context is fresh, for a generation or two. Then return to the router, so the nearer generations of every other line get their turn.

For `/research --problems`, run `"$PY" .toolkit/scripts/pipeline.py [Branch] --problems` and present the parked Open Questions for the user to decide; never loop this mode. Once a case is decided, apply the decision and set `research_status` back to the last stage completed before it was parked (the file's git history shows it).

For unattended runs, `/autopilot` drives this same loop with parallel lanes. When `--next` prints nothing, say the selected scope is complete and list any queued offline records or parked problems.
