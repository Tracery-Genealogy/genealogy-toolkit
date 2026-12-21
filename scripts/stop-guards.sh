#!/usr/bin/env bash
# Claude Code "Stop" hook: at the end of any turn that changed the vault, run the
# guard sweep and hand what failed back to the agent, which then fixes it. It does
# that once per turn (Claude Code marks the follow-up with stop_hook_active), so it
# never loops; a second failure is shown to you instead. Quiet when nothing changed.
set -uo pipefail

input="$(cat 2>/dev/null || true)"
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-}"
[ -n "$PROJECT_DIR" ] || PROJECT_DIR="$(printf '%s' "$input" | sed -n 's/.*"cwd"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
[ -n "$PROJECT_DIR" ] || exit 0

RUNNER="$PROJECT_DIR/.toolkit/scripts/run-guards.sh"
PY="${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}"
[ -f "$RUNNER" ] || exit 0
if [ ! -x "$PY" ]; then
  printf '{"systemMessage":"The vault guards did not run: no Python at %s. Make the venv (SETUP.md, step 2) or set GENEALOGY_PY where your agent starts."}\n' "$(printf '%s' "$PY" | tr -d '\\"')"
  exit 0
fi
VAULT="$("$PY" -c 'import sys; sys.path.insert(0, sys.argv[1]); import _vault; print(_vault.VAULT)' "$(dirname "$RUNNER")" 2>/dev/null || true)"
[ -n "$VAULT" ] && [ -d "$VAULT" ] || exit 0

# Changed since the last run? The stamp lives outside the vault, so a synced or
# shared vault never carries it. Directories count: a deletion only touches them.
stamp_dir="${XDG_CACHE_HOME:-$HOME/.cache}/genealogy-guards"
mkdir -p "$stamp_dir" 2>/dev/null || true
stamp="$stamp_dir/$(printf '%s' "$VAULT" | cksum | cut -d' ' -f1).stamp"
dirs=()
for d in People Source_Notes Source_Files Context Hypotheses; do
  [ -d "$VAULT/$d" ] && dirs+=("$VAULT/$d")
done
[ "${#dirs[@]}" -gt 0 ] || exit 0
if [ -f "$stamp" ] && [ -z "$(find "${dirs[@]}" -newer "$stamp" -print -quit 2>/dev/null)" ]; then
  exit 0
fi

summary="$(GENEALOGY_PY="$PY" bash "$RUNNER" 2>&1)"; rc=$?
touch "$stamp" 2>/dev/null || true
[ "$rc" -eq 0 ] && exit 0

fail_line="$(printf '%s\n' "$summary" | grep -i 'guards FAILED' | tail -n 1)"
msg="Vault ${fail_line:-guards FAILED}. Run bash .toolkit/scripts/run-guards.sh for details and fix what failed; .toolkit/guidance/guards.md says what each guard checks."
msg="$(printf '%s' "$msg" | tr -d '\\"')"
if printf '%s' "$input" | grep -q '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then
  printf '{"systemMessage":"%s"}\n' "$msg"
else
  printf '{"decision":"block","reason":"%s"}\n' "$msg"
fi
exit 0
