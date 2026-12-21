# Sourced by the workspace scripts: sets ROOT to the workspace root. That is the
# vault itself: the folder that holds the research and reaches this toolkit as
# .toolkit (a clone inside it, or a link to one kept elsewhere).
#
# Taken from the first argument that is a directory, else $CLAUDE_PROJECT_DIR,
# else found by walking up from the working directory. Never from this file's own
# location: the toolkit may be one checkout linked into several vaults.
workspace_root() {
  local probe
  for probe in "${1:-}" "${CLAUDE_PROJECT_DIR:-}"; do
    if [[ -n "$probe" && -d "$probe/.toolkit" ]]; then
      (cd "$probe" && pwd); return 0
    fi
  done
  probe="$PWD"
  while :; do
    if [[ -d "$probe/.toolkit" ]]; then
      echo "$probe"; return 0
    fi
    [[ "$probe" == "/" || -z "$probe" ]] && break
    probe="$(dirname "$probe")"
  done
  return 1
}
