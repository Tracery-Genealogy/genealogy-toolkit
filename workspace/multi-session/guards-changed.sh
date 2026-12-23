#!/usr/bin/env bash
# The guard sweep, scoped to the files THIS session wrote (record-change.sh keeps
# the list, keyed by Claude Code's session id). Several sessions work a vault at
# once, so a plain sweep mixes their work in progress with yours.
#
#   bash .toolkit/workspace/multi-session/guards-changed.sh
#
# With no record of this session's files it says so and runs the full sweep.
set -uo pipefail
ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
manifest="${XDG_CACHE_HOME:-$HOME/.cache}/genealogy-guards/session-${CLAUDE_CODE_SESSION_ID:-none}.files"
if [ -s "$manifest" ]; then
  exec bash "$ROOT/.toolkit/scripts/run-guards.sh" --changed --manifest "$manifest"
fi
echo "guards-changed: no record of this session's files; running the full sweep"
exec bash "$ROOT/.toolkit/scripts/run-guards.sh"
