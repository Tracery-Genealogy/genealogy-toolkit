# Lanes

What a lane brief needs, and the rules lanes share. The rules protect the tree; the files and names are one way to keep them.

- **A brief per lane** at `.agent/team-brief-<lane>.md`: the unit, its stage skill, the files it may write, and a reminder that other sessions share the vault. Name lanes for their work.
- **Manifests.** A lane finishes by writing the exact files it changed to `.agent/team-changed-<lane>.txt`, and any it touched outside its scope to `.agent/team-changed-<lane>-outside.txt` (empty if none). It runs `bash .toolkit/scripts/run-guards.sh --changed --manifest <that file>` and fixes its own failures.
- **Own scratch.** Each lane keeps its scripts and working files in `.agent/<lane>/`, so lanes don't overwrite each other.
- **One owner.** A source note belongs to one lane at a time. Keep a mother and the children whose shared list may change in the same lane. Vault-wide writes are the director's.
- **Browser.** At most two lanes use it. Each opens and closes its own tabs and says when it's done with the browser. Downloads go to `.agent/downloads/`. Sign-ins, CAPTCHAs and paid access are the user's: a lane that meets one logs it and moves on.
- **Parent links.** A lane flags a reparenting or a detached parent to the director instead of changing the link.
- **Handback.** Which originals were actually read, what the evidence establishes, what couldn't be reached, and the next open question. An incomplete search is not a negative.
