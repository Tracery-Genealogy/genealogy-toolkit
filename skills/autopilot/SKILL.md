---
name: autopilot
description: Keep a tree's research and cleanup moving unattended, with parallel agent lanes. Use for "/autopilot [cleanup] [branch] [hours]", requests to research continuously, overnight, or on its own, and requests to finish, tidy or clean up a tree unattended without extending it.
---

# Autopilot

Run the pipeline unattended until the time is up (default: up to 12 hours) or the router has nothing left in scope. Read `.toolkit/guidance/research.md` and [lanes.md](lanes.md) first. You direct; lanes do the units.

**Cost.** An unattended run uses a lot of agent time: every lane is an agent working for hours. Before the first run in a vault, say so and suggest a short one (an hour, one branch) to see what it does.

## The goals

These hold however you run it:

- **Work the router's units, unattended.** Each unit is a stage skill (`/1-extend` … `/5-distill`) or a `/sweep` class, done as that skill says.
- **Lanes never collide.** No two lanes, or two runs, work the same person or note at once.
- **Every landing passes the guards.** A lane's changes are checked, and saved only when they pass.
- **Stop cleanly, and report what is blocked:** the exact page or record, and what would unblock it.

## One way to do it

This is how the toolkit's own scripts support it. Your agent may build its own way to the same goals.

A branch turns to finishing on its own once nothing in it is left to grow within its tree's target: the router's lists then carry distill for pages that changed since they passed, and the publish check's work (research.md).

**Cleanup mode** (`/autopilot cleanup …`) finishes a branch as it stands, still growing or not. Add `--cleanup` to every router call: lanes get only audit, distill and `/sweep` work. Follow no new parents, and give `/review` a turn more often.

- **Two kinds of lane.** Browser lanes take units from `.toolkit/scripts/pipeline.py [branch] --next --lane browser`, offline lanes from `--lane offline`; each list ends with that lane's `/sweep` work. Cap the browser lanes at two, since they share one browser and the record sites' limits; run a few more offline. A `sweep:<class>` unit is that class of `/sweep`.
- **Hold what's in hand.** When you hand out a unit, add its stems to `.agent/autopilot-holds.txt` (`stem lane time`), and remove them when it lands. The router skips held stems, so lanes and other runs don't collide.
- **Check, then save.** When a lane lands, run the guards and `.toolkit/scripts/cleanup_check.py --publish` on its manifest, and make sure nothing still links a source note it deleted. Then commit exactly the manifest's files, never everything in the folder. Push only when the remote has nothing new; otherwise leave it for the user.
- **Keep lanes fresh.** Start a fresh agent every couple of units, after following any new parents a generation or two while the context is warm, never past the tree's target.
- **Review now and then.** Every so often, give an offline lane `/review` on what this run landed, on a different model when you can.
- **Keep it going.** An agent that runs background lanes can let their completions drive the loop, with a recurring timer that re-runs `/autopilot <same args>` as a safety net; one that sets goals can set one for the requested time, with subagents as lanes.
- **Stop** when time is up or both lists are empty. Clear your holds and any timer, then report what landed, what was saved and pushed, and what is truly blocked. End with the verdict from `.toolkit/scripts/cleanup_check.py --publish` for each branch that finished: finished, or what is left, with the Open Questions its lanes added for the user.
