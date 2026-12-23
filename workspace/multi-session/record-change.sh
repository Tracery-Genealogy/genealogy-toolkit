#!/usr/bin/env bash
# Claude Code "PostToolUse" hook: record every file THIS session wrote, so the
# guard sweep can tell your own edits from another thread's work in progress.
#
# Why this exists. The guard sweep is vault-wide, and this kind of workspace
# routinely has several agent sessions editing different branches of the tree at
# once. Without a per-session record, an agent finishing a pass sees failures
# belonging to a live thread mixed in with its own, and "fix anything the sweep
# flags" becomes an instruction to clobber someone else's half-written file.
# Neither git status (too broad — it sees every session's uncommitted work) nor
# mtime (records when, never who) can separate them. This hook can: Claude Code
# hands it the session id and the path on every write.
#
# Output: one path per line, appended to
#   ${XDG_CACHE_HOME:-~/.cache}/genealogy-guards/session-<session-id>.files
# Read back by stop-guards.sh and guards-changed.sh (run-guards.sh --manifest). Kept OUTSIDE the workspace so a synced
# folder never carries one machine's session state to another, and keyed by
# session id so parallel sessions cannot collide.
#
# Deliberately dependency-free and near-instant: plain `python3` (any 3.x, no
# venv, no imports beyond the stdlib) so it costs nothing per edit and no-ops
# silently on a machine that is not set up. It never blocks or fails a tool call.
#
# Registered in this folder's settings.json:
#   "PostToolUse": [ { "matcher": "Write|Edit|NotebookEdit",
#                      "hooks": [ { "type": "command", "command": "…/record-change.sh" } ] } ]
set -uo pipefail

input="$(cat 2>/dev/null || true)"
[ -n "$input" ] || exit 0
command -v python3 >/dev/null 2>&1 || exit 0

dir="${XDG_CACHE_HOME:-$HOME/.cache}/genealogy-guards"
mkdir -p "$dir" 2>/dev/null || exit 0

printf '%s' "$input" | python3 -c '
import json, os, sys, time

cache = sys.argv[1]
try:
    ev = json.load(sys.stdin)
except Exception:
    sys.exit(0)
if not isinstance(ev, dict):
    sys.exit(0)

sid = ev.get("session_id") or ""
ti = ev.get("tool_input")
ti = ti if isinstance(ti, dict) else {}
path = ti.get("file_path") or ti.get("notebook_path") or ""
if not sid or not path:
    sys.exit(0)

# Absolute, so the sweep can match it whatever directory it runs from.
if not os.path.isabs(path):
    path = os.path.abspath(os.path.join(ev.get("cwd") or os.getcwd(), path))

try:
    with open(os.path.join(cache, "session-%s.files" % sid), "a", encoding="utf-8") as fh:
        fh.write(path + "\n")
except Exception:
    sys.exit(0)

# Retire manifests from sessions that ended over a week ago. Without this the
# cache grows one small file per session forever.
cutoff = time.time() - 7 * 86400
try:
    for name in os.listdir(cache):
        if not name.startswith("session-") or not name.endswith(".files"):
            continue
        p = os.path.join(cache, name)
        if os.path.getmtime(p) < cutoff:
            os.remove(p)
except Exception:
    pass
' "$dir" 2>/dev/null || true

exit 0
