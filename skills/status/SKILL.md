---
name: status
description: Say where a tree's research stands, without changing anything. Use for "/status [branch]", "where are we", "how far along is this tree", or other progress questions.
---

# Status

Answer "where does this tree stand?" in a few plain lines, writing nothing. The numbers already exist, from the scripts in `.toolkit/scripts/` (run them with `"${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}"`):

- `pipeline.py [branch]`: stage counts, and progress toward each tree's generation target when one is set.
- `cleanup_check.py --sweep` and `--distilled`: the cleanup left; `--publish <branch>`: what stands between the branch and finished.
- The last week of `git log`: what landed. `.agent/autopilot-holds.txt`: whether a run is working now, and on what.
- `pipeline.py [branch] --problems` and `04_Records_To_Order/`: what is parked or waiting on a record.

Lead with what matters most now, not every number.
