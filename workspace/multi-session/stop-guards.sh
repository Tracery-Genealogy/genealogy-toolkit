#!/usr/bin/env bash
# Claude Code "Stop" hook for a vault where several sessions work at once: at the
# end of any turn that CHANGED the vault, run the toolkit's guard sweep scoped to
# this session's files, and surface failures (advisory, non-blocking). The toolkit's
# own scripts/stop-guards.sh is the single-session version.
#
# Design goals:
#   - Portable: no hardcoded paths. Project via $CLAUDE_PROJECT_DIR (Claude Code sets
#     this for hooks) with a fallback to the "cwd" field on the event JSON (stdin).
#     Vault via the shared _vault.py resolver (env vars, config, walk-up — one place).
#   - Safe: never blocks the turn, so there is no infinite-loop risk. Silent no-op
#     when the machine is not set up (no venv / no site config) or nothing changed.
#   - Cross-machine clean: the "last checked" mtime stamp lives OUTSIDE the vault
#     (~/.cache) so two synced computers do not clobber each other's state.
#   - Per-session: several agent sessions edit this vault at once. The sweep runs
#     SCOPED to the files this session wrote (record-change.sh keeps the list), so a
#     turn is told about its own breakage and merely counted the rest. Both the
#     stamp and the scope are keyed by session id — with one shared stamp, the first
#     session to finish a turn advanced it and silenced everyone else's next turn.
set -uo pipefail

# --- read the Stop event JSON (cwd fallback + session id) ---
input="$(cat 2>/dev/null || true)"

# --- locate the project dir ---
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-}"
if [ -z "$PROJECT_DIR" ]; then
  PROJECT_DIR="$(printf '%s' "$input" | sed -n 's/.*"cwd"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
fi
[ -n "$PROJECT_DIR" ] || exit 0

RUNNER="$PROJECT_DIR/.toolkit/scripts/run-guards.sh"
[ -f "$RUNNER" ] || exit 0

# --- graceful no-op if this machine is not configured ---
PY="${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}"
[ -x "$PY" ] || exit 0

# --- resolve the vault dir ---
# The shared _vault.py resolver handles every supported layout itself
# ($GENEALOGY_VAULT_DIR, $GENEALOGY_SITE_CONFIG's [vault].path, config walk-up),
# so this works with no env var set and lands on the same vault on any machine.
# Never re-derive the vault from the config's *location* here — the config can
# live in several documented places, and a wrong-but-existing guess makes the
# change-gate silently watch the wrong tree forever.
VAULT="$("$PY" -c 'import sys; sys.path.insert(0, sys.argv[1]); import _vault; print(_vault.VAULT)' "$(dirname "$RUNNER")" 2>/dev/null || true)"
[ -n "$VAULT" ] && [ -d "$VAULT" ] || exit 0

# --- per-session state, kept outside the vault ---
SID="$(printf '%s' "$input" | sed -n 's/.*"session_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
stamp_dir="${XDG_CACHE_HOME:-$HOME/.cache}/genealogy-guards"
mkdir -p "$stamp_dir" 2>/dev/null || true
stamp="$stamp_dir/$(basename "$PROJECT_DIR")${SID:+-$SID}.stamp"
manifest=""
[ -n "$SID" ] && manifest="$stamp_dir/session-$SID.files"

content_dirs=()
for d in People Source_Notes Source_Files Context Hypotheses 02_Backlog 04_Records_To_Order; do
  [ -d "$VAULT/$d" ] && content_dirs+=("$VAULT/$d")
done
[ "${#content_dirs[@]}" -gt 0 ] || exit 0

# --- change-gate ---
# Two triggers, either is enough: this session wrote something (its manifest is
# newer than our last look), or the vault moved at all. The second keeps a turn
# whose only writes came from a script — invisible to the recorder hook — from
# going unchecked.
if [ -f "$stamp" ]; then
  moved=""
  if [ -n "$manifest" ] && [ -f "$manifest" ] && [ "$manifest" -nt "$stamp" ]; then
    moved="own"
  else
    # No -type f: a deletion only bumps the parent DIRECTORY's mtime, and deletions
    # are exactly what breaks reciprocal-link guards — directories must count.
    moved="$(find "${content_dirs[@]}" -newer "$stamp" -print -quit 2>/dev/null)"
  fi
  [ -n "$moved" ] || exit 0   # nothing changed since last run -> silent
fi

# --- run the sweep (scoped when we know what this session wrote), advance stamp ---
if [ -n "$manifest" ] && [ -s "$manifest" ]; then
  summary="$(GENEALOGY_PY="$PY" bash "$RUNNER" --changed --manifest "$manifest" 2>&1)"; rc=$?
else
  summary="$(GENEALOGY_PY="$PY" bash "$RUNNER" 2>&1)"; rc=$?
fi
touch "$stamp" 2>/dev/null || true

# How many problems the scoped run set aside as belonging to other files. Reported
# so the turn knows the vault is red — and knows it is not its to fix.
elsewhere="$(printf '%s\n' "$summary" | sed -n 's/^\([0-9][0-9]*\) further problem.*/\1/p' | tail -n 1)"

if [ "$rc" -eq 0 ]; then
  [ -n "$elsewhere" ] || exit 0   # all clean -> quiet success
  msg="Vault guards: nothing wrong in the files this turn changed, but $elsewhere problem(s) remain elsewhere in the vault — likely another session's work in progress. Mention it; do not fix it."
else
  fail_line="$(printf '%s\n' "$summary" | grep -i 'guards FAILED' | tail -n 1)"
  [ -n "$fail_line" ] || fail_line="guards FAILED"
  msg="Vault $fail_line — in files this turn changed."
  [ -n "$elsewhere" ] && msg="$msg A further $elsewhere problem(s) elsewhere are likely another session's; leave those alone."
  msg="$msg See .toolkit/guidance/guards.md; run the failing guard for details."
fi

# --- advisory systemMessage (non-blocking) ---
msg="$(printf '%s' "$msg" | tr -d '\\"')"
printf '{"systemMessage":"%s"}\n' "$msg"
exit 0
