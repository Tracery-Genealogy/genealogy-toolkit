# Several sessions in one vault

An example, not a requirement: one way to reach a goal, which your agent may reach its own way.

**The goal.** When several agent sessions edit one vault at once, each is told about the problems in the files it wrote, and only counted the rest. A plain guard sweep is vault-wide, so it shows every session the others' work in progress, and "fix what the guards flag" becomes an instruction to overwrite someone else's half-written file.

**What it takes.** A record of which files each session wrote, kept outside the vault, and a guard run scoped to that record: `run-guards.sh --changed --manifest <file>` does the scoping.

**One way to do it,** for an agent that runs hooks from the settings file `bootstrap.sh` links (`.claude/settings.json`):

- `record-change.sh` runs after each file the session writes and appends its path to a per-session list in `~/.cache/genealogy-guards/`.
- `stop-guards.sh` runs when a turn ends that changed the vault: the sweep, scoped to that list, as a message that never blocks the turn.
- `guards-changed.sh` runs the same scoped sweep by hand: `bash .toolkit/workspace/multi-session/guards-changed.sh`.
- `settings.json` wires the first two up. To use it: `bash .toolkit/workspace/bootstrap.sh --settings .toolkit/workspace/multi-session/settings.json`.

They need `CLAUDE_PROJECT_DIR` and `CLAUDE_CODE_SESSION_ID` (or a session id in the hook's input) from the agent; with neither, they fall back to the full sweep.
