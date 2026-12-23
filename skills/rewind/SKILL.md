---
name: rewind
description: Move a branch's research-status pointer back so a named stage runs again, without deleting research. Invoke only for "/rewind", a request to rewind a named branch to a named stage, or an explicit request to rerun a pipeline stage across a branch.
---

# Rewind

Require a configured branch and an explicit stage. Run the dry-run first:

`"${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}" .toolkit/scripts/pipeline.py <Branch> --rewind <stage> [--from <stage>]`

Explain the tally in plain language and wait for clear confirmation. Only then re-run the same command with `--write`.

The script moves eligible people to the chosen stage's predecessor status and preserves every `problem`; it deletes no research. Report the changed and preserved counts and suggest committing after the write.
