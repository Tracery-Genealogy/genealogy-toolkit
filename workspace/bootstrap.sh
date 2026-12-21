#!/usr/bin/env bash
# Wire a vault up for Claude Code and Codex. Run it once after cloning, and again
# whenever the toolkit gains or retires a skill:
#
#   bash .toolkit/workspace/bootstrap.sh          (from the vault's root)
#   bash .toolkit/workspace/bootstrap.sh <root>   (from anywhere)
#   ... --skills <folder>                         also link the skills in <folder>, a
#                                                 path inside the vault (a link to a
#                                                 skill pack of your own is fine);
#                                                 repeatable
#   ... --settings <file>                         link .claude/settings.json to this
#                                                 file in the vault instead of the
#                                                 toolkit's
#
# The vault's root is the workspace: one folder, one repo, opened as it is in
# Obsidian and in your assistant. It reaches this toolkit as .toolkit, a clone
# inside it or a link to one kept elsewhere. Everything that is not research has a
# dot name, so Obsidian leaves it alone, and the vault's .gitignore keeps what this
# script makes out of the vault's history:
#
#   .gitignore              gains .toolkit, .claude/, .agents/, .agent/, .codex/ and .build/
#   AGENTS.md               written once from the toolkit's template, if there is none
#   .claude/CLAUDE.md       -> ../AGENTS.md, so Claude Code reads the same guidance
#   .claude/settings.json   -> the toolkit's workspace/settings.json: run the guards
#                              when a turn ends
#   .claude/skills/<skill>  -> every skill in the toolkit (and any --skills folder),
#                              for agents that read .claude/skills
#   .agents/skills/<skill>  -> the same, for agents that read .agents/skills
#
# Safe to re-run: it never replaces a real file, only links, and it removes links
# to skills that a source it links from no longer ships.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/_root.sh"
ROOT_ARG="" SOURCES=(.toolkit/skills) SETTINGS=".toolkit/workspace/settings.json"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skills) SOURCES+=("${2%/}"); shift 2 ;;
    --settings) SETTINGS="${2%/}"; shift 2 ;;
    *) ROOT_ARG="$1"; shift ;;
  esac
done
ROOT="$(workspace_root "$ROOT_ARG")" || {
  echo "No vault found: run this from the folder that holds .toolkit, or pass it." >&2
  exit 1
}

link() {  # link <target, relative to the link's own folder> <link path>
  local target="$1" linkpath="$2"
  if [[ -e "$linkpath" && ! -L "$linkpath" ]]; then
    echo "SKIP  ${linkpath#"$ROOT"/} is a real file; leaving it alone" >&2
    return 1
  fi
  [[ -L "$linkpath" && "$(readlink "$linkpath")" == "$target" ]] && return 0
  ln -sfn "$target" "$linkpath"
  echo "link  ${linkpath#"$ROOT"/} -> $target"
}

mkdir -p "$ROOT/.claude/skills" "$ROOT/.agents/skills"

# --- .gitignore: the wiring stays out of the vault's history ----------------------
touch "$ROOT/.gitignore"
for entry in .toolkit .claude/ .agents/ .agent/ .codex/ .build/; do
  grep -qxF "$entry" "$ROOT/.gitignore" && continue
  [[ -s "$ROOT/.gitignore" && -n "$(tail -c 1 "$ROOT/.gitignore")" ]] && echo >> "$ROOT/.gitignore"
  echo "$entry" >> "$ROOT/.gitignore"
  echo "wrote .gitignore: $entry"
done

# --- guidance -------------------------------------------------------------------
if [[ ! -e "$ROOT/AGENTS.md" ]]; then
  cp "$ROOT/.toolkit/AGENTS.md.template" "$ROOT/AGENTS.md"
  echo "wrote AGENTS.md from the toolkit's template"
fi
# A CLAUDE.md of your own at the root is left as the one Claude Code reads.
[[ -e "$ROOT/CLAUDE.md" ]] || link "../AGENTS.md" "$ROOT/.claude/CLAUDE.md" || true

# --- Claude Code settings ---------------------------------------------------------
link "../$SETTINGS" "$ROOT/.claude/settings.json" || {
  echo "      To get the hooks, merge $SETTINGS into it." >&2
}

# --- skills, for both clients -----------------------------------------------------
for dir in "$ROOT/.claude/skills" "$ROOT/.agents/skills"; do
  for src in "${SOURCES[@]}"; do
    [[ -d "$ROOT/$src" ]] || { echo "SKIP  --skills $src: no such folder in the vault" >&2; continue; }
    for skill in "$ROOT/$src"/*/; do
      [[ -f "${skill}SKILL.md" ]] || continue
      name="$(basename "$skill")"
      link "../../$src/$name" "$dir/$name" || true
    done
  done
  # A link into a skill source that no longer resolves is a retired (or moved) skill.
  for l in "$dir"/*; do
    [[ -L "$l" && ! -e "$l" ]] || continue
    target="$(readlink "$l")"
    for src in .toolkit/skills "${SOURCES[@]}"; do
      [[ "$target" == "../../$src/"* ]] || continue
      unlink "$l"
      echo "drop  ${l#"$ROOT"/} (retired)"
      break
    done
  done
done

echo
echo "Vault ready: $ROOT"
echo "Once per computer, if not done yet:"
echo "  python3.12 -m venv ~/.venvs/genealogy-site   (or any newer Python, such as python3.13)"
echo "  ~/.venvs/genealogy-site/bin/pip install -r \"$ROOT/.toolkit/site/requirements.txt\""
