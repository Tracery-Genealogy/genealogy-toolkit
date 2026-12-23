#!/usr/bin/env bash
# Run the read-only genealogy vault guards in sequence and print a compact summary.
#
# One line per guard (its own summary line). A FAILING guard additionally lists
# every error it reported, indented beneath it, capped at $MAX_DETAIL with an
# explicit "(N more)" footer. Advisories — the '~' lines — do not fail a guard
# and number in the hundreds vault-wide, so no sweep ever lists them all; run
# the guard directly for the full set. What IS listed: in --changed mode, the
# ones naming a file you changed; and in every mode, the ones NEW since
# the committed baseline (see "Advisory baseline" below).
#
# Usage:
#   run-guards.sh                  full vault-wide sweep (the authoritative form)
#   run-guards.sh --changed --files A.md B.md      same guards, problems scoped
#                                  to the files you changed; everything else is
#                                  counted, not listed. See "Scoped mode" below.
#   run-guards.sh --changed --manifest <file>      scope to a list on disk
#   run-guards.sh --write-baseline                 full sweep, then freeze the
#                                                  advisory baseline (see below)
#
# ---------------------------------------------------------------------------
# Advisory baseline (delta reporting)
#
# Vault-wide the advisories number in the hundreds, and a flat count carries no
# signal: nothing distinguishes an advisory introduced this turn from one that
# has stood for months. The baseline gives them their signal back. It is a
# committed snapshot of every advisory line, one per line, at
# <vault>/.private/local-config/guard-advisory-baseline.txt (vault data — it
# names vault files, so it can never live in the public toolkit repo). When
# it exists, every sweep diffs the current advisories against it and reports
# the DELTA: new lines are listed by name (in --changed mode, split into yours
# and elsewhere), resolved lines are counted. Advisories still never affect the
# exit status.
#
# Lines are normalized before comparison (the first ":<line-number>:" collapses
# to ":") so mere renumbering — an edit above the flagged line — does not
# resurface an old advisory as new.
#
# The ratchet is deliberately asymmetric. Refreshing the baseline REMOVES
# resolved lines safely, but it also SWALLOWS every new advisory silently, so
# --write-baseline is a deliberate human act, not part of any agent's loop:
# fix your new advisories, or leave them for the report. The sweep suggests a
# refresh only when it would purely shrink (resolved > 0, new = 0), and refuses
# to write while any guard is failing — a failing guard exits before printing
# its advisories, so a red sweep's snapshot is silently incomplete.
#
# Portable by design (works on any machine / for anyone who clones the toolkit):
#   - locates the guard scripts relative to THIS file ($(dirname)), never an absolute path
#   - picks the Python interpreter from $GENEALOGY_PY, else the ~/.venvs/genealogy-site
#     convention documented in SETUP.md
#   - vault/config discovery is the guards' own (_vault.py): $GENEALOGY_VAULT_DIR or
#     $GENEALOGY_SITE_CONFIG when set, else automatic walk-up — no env vars required
#
# Read-only, with one flag-gated exception: --write-baseline writes the advisory
# baseline file and nothing else.
#
# Exit: 0 if every guard passed (scoped: if nothing IN SCOPE failed);
#       1 if any failed (last stdout line lists which);
#       2 on a bad argument; 3 if the Python venv is missing.
#
# ---------------------------------------------------------------------------
# Scoped mode (--changed)
#
# The sweep is vault-wide. When several people or agents edit a vault at once, a
# plain sweep shows each of them the others' work in progress. Scoped mode filters
# the listing down to the files you changed, so "fix anything it flags" is true as
# written.
#
# Where the scope comes from, in order: --files, then --manifest, then the
# manifest $GENEALOGY_CHANGED_FILES names (one path per line). If none of those
# yields anything, scoped mode FALLS
# BACK to the full sweep and says so — "no record of what you changed" must never
# render as "you changed nothing, all clear".
#
# What scoping deliberately does NOT hide:
#   - Guards in $NEVER_SCOPE. compute_sex is a derived-graph
#     check: one added parent reaches a whole subtree, so the files reported
#     are legitimately not the files you edited. validate_no_conflict_markers and
#     validate_frontmatter answer "is this file readable at all", which every
#     guard below them depends on — a filtered view of those two is misleading.
#   - Any line not attributed to a file (a config-level error, or a guard
#     reporting in some shape nobody anticipated). Fail open.
#   - Any line that MENTIONS one of your files, by name or by stem, even when it
#     is reported against a different file. This is what catches the cross-file
#     cases — an unresolved parent link, a source note whose people: no longer
#     names the citing person, a mother/child pair, a duplicate stem — where you
#     edited B and the guard fails on A. Stems are globally unique in the vault
#     (validate_stems enforces exactly that), so a stem is a reliable file
#     identity, and over-matching only over-reports, the safe direction.
#
# Scoping is for the working turn, NOT for a gate: a commit or publish check must
# run the plain, unscoped sweep.
# ---------------------------------------------------------------------------
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
PY="${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}"

# Most error lines to print under a failing guard before pointing at the script
# itself. Truncation is always announced — a silent cut reads as "that's all of
# them", which is the failure this whole block exists to prevent.
MAX_DETAIL="${GENEALOGY_GUARD_MAX_DETAIL:-25}"

# --- arguments ---------------------------------------------------------------
SCOPED=0
MANIFEST=""
WRITE_BASELINE=0
CLI_FILES=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --changed) SCOPED=1; shift ;;
    --write-baseline) WRITE_BASELINE=1; shift ;;
    --manifest)
      [ "$#" -ge 2 ] || { echo "run-guards: --manifest needs a path" >&2; exit 2; }
      SCOPED=1; MANIFEST="$2"; shift 2 ;;
    --files)
      SCOPED=1; shift
      while [ "$#" -gt 0 ] && [ "${1#--}" = "$1" ]; do CLI_FILES+=("$1"); shift; done ;;
    -h|--help)
      sed -n '12,20p;25,44p;56,59p;63,93p' "${BASH_SOURCE[0]:-$0}" | sed 's/^#\{1,\} \{0,1\}//'; exit 0 ;;
    *) echo "run-guards: unknown argument $1 (try --help)" >&2; exit 2 ;;
  esac
done

if [ ! -x "$PY" ]; then
  echo "run-guards: Python venv not found at $PY" >&2
  echo "run-guards: set \$GENEALOGY_PY or create it (see SETUP.md: python3.12 -m venv ~/.venvs/genealogy-site)" >&2
  exit 3
fi

if [ "$WRITE_BASELINE" -eq 1 ] && [ "$SCOPED" -eq 1 ]; then
  # The baseline is a snapshot of the WHOLE vault's advisories; freezing a
  # scoped subset would mark everything outside the scope "new" forever.
  echo "run-guards: --write-baseline requires the full sweep; drop --changed/--files/--manifest" >&2
  exit 2
fi

# --- build the scope ---------------------------------------------------------
# Patterns are BASENAMES (and, for notes, the bare stem). Guard messages print
# vault-relative paths, so a basename match covers the reported path too, and the
# stem covers the "[[Stem]]" a cross-file error names the other file with.
PATFILE=""
SCOPE_SRC=""
SCOPE_N=0
SCOPE_NOTE=""
ADV_CURRENT="$(mktemp "${TMPDIR:-/tmp}/genguards-adv.XXXXXX")" || { echo "run-guards: cannot create temp file" >&2; exit 3; }
cleanup() { [ -n "$PATFILE" ] && rm -f "$PATFILE"; rm -f "$ADV_CURRENT"; }
trap cleanup EXIT

# The advisory baseline lives with the vault's other local config (it names
# vault files, so it must commit with the vault, never the public toolkit).
BASELINE=""
VAULT_DIR="$("$PY" -c "import sys; sys.path.insert(0, '$SCRIPT_DIR'); from _vault import VAULT; print(VAULT)" 2>/dev/null)"
[ -n "$VAULT_DIR" ] && BASELINE="$VAULT_DIR/.private/local-config/guard-advisory-baseline.txt"

if [ "$SCOPED" -eq 1 ]; then
  scope_files=()
  if [ "${#CLI_FILES[@]}" -gt 0 ]; then
    SCOPE_SRC="--files"
    scope_files=("${CLI_FILES[@]}")
  else
    src="$MANIFEST"
    [ -n "$src" ] || src="${GENEALOGY_CHANGED_FILES:-}"
    if [ -n "$src" ] && [ -s "$src" ]; then
      SCOPE_SRC="manifest"
      while IFS= read -r line; do
        [ -n "$line" ] && scope_files+=("$line")
      done < "$src"
    fi
  fi

  if [ "${#scope_files[@]}" -eq 0 ]; then
    # Fail open, loudly. A silent empty scope would report a clean bill of health
    # on a red vault — the exact failure this mode exists to prevent.
    SCOPED=0
    SCOPE_NOTE="scope: no list of changed files — running the FULL sweep instead"
  else
    PATFILE="$(mktemp "${TMPDIR:-/tmp}/genguards.XXXXXX")" || { echo "run-guards: cannot create temp file" >&2; exit 3; }
    for f in "${scope_files[@]}"; do
      bn="${f##*/}"
      [ -n "$bn" ] || continue
      printf '%s\n' "$bn"
      case "$bn" in *.md) printf '%s\n' "${bn%.md}" ;; esac
    done | sort -u > "$PATFILE"
    SCOPE_N="$(printf '%s\n' "${scope_files[@]}" | sort -u | grep -c . || true)"
  fi
fi

# Guards whose failures are never scoped away — see the header for why.
NEVER_SCOPE="validate_no_conflict_markers.py validate_frontmatter.py compute_sex.py"

# A detail line is "attributed" when it opens with the file it is reported
# against — "- People/Foo/Bar.md: …", allowing the guards' list bullet, a rule
# tag ("[R3] ") and a line number (":12:"). Anything else is a config-level or
# unrecognised report, and is always shown.
ATTR_RE='^[[:space:]]*(-[[:space:]]+)?(\[[^]]*\][[:space:]]*)?[^[:space:]]+\.md(:[0-9]+)?:'

# Read-only guard forms, in order. First token is the script; the rest are args.
guards=(
  # File-integrity first: when a note is unreadable, every guard below it reads
  # it with a regex and reports PASS on data the site cannot actually publish,
  # so these two must fail BEFORE that wall of misleading PASS lines.
  "validate_no_conflict_markers.py"
  "validate_frontmatter.py"
  "validate_branch_side.py"
  "compute_sex.py --check"
  "validate_relationships.py"
  "validate_dates.py"
  "validate_children_storage.py"
  "validate_person_enums.py"
  "validate_research_status.py"
  "validate_regions.py"
  "validate_attributes.py"
  "validate_stems.py"
  "validate_workflow_links.py"
  "validate_source_coverage.py"
  "validate_person_tables.py"
  "validate_vitals.py"
  "validate_evidence_headings.py"
  "validate_citation_parens.py"
  "validate_citation_spacing.py"
  "validate_narrative_citations.py"
  "validate_sources.py"
  "validate_citations.py"
  "validate_links.py"
  "validate_topics.py"
)

# A vault's own guards, after the toolkit's: the scripts its site config names in
# [guards].extra, relative to the config. Same contract as the toolkit's: a
# "<name-with-hyphens>: ..." summary line, '~' advisories, non-zero exit to fail.
while IFS= read -r extra; do
  [ -n "$extra" ] && guards+=("$extra")
done < <("$PY" -c 'import sys; sys.path.insert(0, sys.argv[1]); import _vault
for g in _vault.extra_guards(): print(g)' "$SCRIPT_DIR" 2>/dev/null)

[ -n "$SCOPE_NOTE" ] && echo "$SCOPE_NOTE"
if [ "$SCOPED" -eq 1 ]; then
  echo "scope: $SCOPE_N changed file(s) (via $SCOPE_SRC)"
fi

failed=()
elsewhere_total=0
elsewhere_guards=()
for g in "${guards[@]}"; do
  script="${g%% *}"                 # e.g. compute_sex.py
  args="${g#"$script"}"             # e.g. " --check" (or empty)
  case "$script" in /*) path="$script"; script="$(basename "$script")" ;; *) path="$SCRIPT_DIR/$script" ;; esac
  out="$("$PY" "$path" $args 2>&1)"; rc=$?
  # Find the guard's own summary line by NAME, not by position — the position is
  # not stable. validate_citations prints its summary first and its advisories
  # after; validate_source_coverage and validate_person_tables print an advisory
  # block first and the summary last. Taking the last line (as this once did)
  # showed a stray advisory for the first kind; taking the first line shows the
  # advisory BLOCK HEADER for the second. Every validate_* guard labels its
  # summary "<script-name-with-hyphens>: ...", so match that and fall back to the
  # last non-blank line, which is where compute_* put their "[check] ok: ...".
  slug="${script%.py}"; slug="${slug//_/-}"
  headline="$(printf '%s\n' "$out" | grep -E "^${slug}:" | tail -n 1)"
  [ -n "$headline" ] || headline="$(printf '%s\n' "$out" | grep -v '^[[:space:]]*$' | tail -n 1)"
  # Every advisory line, normalized for the baseline diff: leading '~' stripped,
  # the first ":<line-number>:" collapsed to ":" so renumbering (an edit above
  # the flagged line) does not resurface an old advisory as new, and the guard
  # name prefixed so identical text from two guards cannot collide.
  printf '%s\n' "$out" | grep '^[[:space:]]*~' \
    | sed -E "s/^[[:space:]]*~[[:space:]]?//; s/:[0-9]+:/:/" \
    | sed "s/^/[$slug] /" >> "$ADV_CURRENT"
  # Advisories (the '~' lines) never fail a guard and run into the thousands
  # vault-wide, which is why the full sweep still drops them. SCOPED they invert:
  # each names a file:line, and the ones naming a file you changed are the
  # guard talking about the edit just made — the one moment an advisory is still
  # cheap to act on, and the reason a guard can carry judgment the templates would
  # otherwise have to repeat. Listed under PASS as readily as FAIL, and they never
  # touch the exit status.
  my_adv=""
  if [ "$SCOPED" -eq 1 ] && [ -n "$PATFILE" ] && [[ " $NEVER_SCOPE " != *" $script "* ]]; then
    my_adv="$(printf '%s\n' "$out" | grep '^[[:space:]]*~' | grep -F -f "$PATFILE" || true)"
    my_adv="$(printf '%s\n' "$my_adv" | grep -v '^[[:space:]]*$' || true)"
  fi
  print_advisories() {
    [ -n "$my_adv" ] || return 0
    local n_adv
    n_adv="$(printf '%s\n' "$my_adv" | grep -c . || true)"
    printf '%s\n' "$my_adv" | head -n "$MAX_DETAIL" | sed 's/^[[:space:]]*/      /'
    if [ "$n_adv" -gt "$MAX_DETAIL" ]; then
      printf '      (%d more advisory — run scripts/%s%s for the full list)\n' \
        "$((n_adv - MAX_DETAIL))" "$script" "$args"
    fi
  }

  if [ "$rc" -eq 0 ]; then
    printf 'PASS  %-28s %s\n' "$script" "$headline"
    print_advisories
    continue
  fi

  # EVERY error line, not just one: fixing the only error shown, rerunning, and
  # meeting the next is a slow way to learn a guard reported six. Advisories
  # (the '~' lines) are dropped — they never fail a guard and there can be
  # thousands, which is what made showing one line tempting in the first place.
  # Everything except the headline itself, the '~' advisory items, and the
  # "(advisory)" block headers they sit under. Deliberately not restricted to
  # lines starting with "- ": a guard that reports errors some other way must
  # still be heard. Over-showing on a failure is the safe direction.
  details="$(printf '%s\n' "$out" \
    | grep -v '^[[:space:]]*$' \
    | grep -vFx "$headline" \
    | grep -v '^[[:space:]]*~' \
    | grep -v '(advisory)')"

  shown="$details"
  hidden=""
  n_hidden=0
  if [ "$SCOPED" -eq 1 ] && [ -n "$details" ] && [[ " $NEVER_SCOPE " != *" $script "* ]]; then
    # Unattributed lines always show; attributed ones show when they name a file
    # in scope — as the reported path, or anywhere else in the message.
    loose="$(printf '%s\n' "$details" | grep -vE "$ATTR_RE" || true)"
    attributed="$(printf '%s\n' "$details" | grep -E "$ATTR_RE" || true)"
    mine=""; theirs=""
    if [ -n "$attributed" ]; then
      mine="$(printf '%s\n' "$attributed" | grep -F -f "$PATFILE" || true)"
      theirs="$(printf '%s\n' "$attributed" | grep -vF -f "$PATFILE" || true)"
    fi
    shown="$(printf '%s\n%s\n' "$loose" "$mine" | grep -v '^[[:space:]]*$' || true)"
    hidden="$theirs"
  fi

  if [ -n "$hidden" ]; then
    n_hidden="$(printf '%s\n' "$hidden" | grep -c . || true)"
    elsewhere_total=$((elsewhere_total + n_hidden))
    case " ${elsewhere_guards[*]-} " in
      *" ${script%.py} "*) ;;
      *) elsewhere_guards+=("${script%.py}") ;;
    esac
  fi

  if [ -z "$shown" ]; then
    # Every problem this guard found belongs to somebody else's files.
    printf 'OTHER %-28s %s\n' "$script" "$n_hidden problem(s), none in your changed files"
    print_advisories
    continue
  fi

  printf 'FAIL  %-28s %s\n' "$script" "$headline"
  n="$(printf '%s\n' "$shown" | grep -c . || true)"
  printf '%s\n' "$shown" | head -n "$MAX_DETAIL" | sed 's/^[[:space:]]*/      /'
  if [ "$n" -gt "$MAX_DETAIL" ]; then
    printf '      (%d more — run scripts/%s%s for the full list)\n' \
      "$((n - MAX_DETAIL))" "$script" "$args"
  fi
  print_advisories
  failed+=("${script%.py}")
done

echo "----"

# --- advisory delta against the committed baseline ---------------------------
# Never touches the exit status: advisories stay advisory. New lines are the
# signal (listed, scoped to yours when a scope exists); resolved lines only ever
# suggest a refresh, and only when refreshing would purely shrink the baseline.
sort -u -o "$ADV_CURRENT" "$ADV_CURRENT"
adv_total="$(grep -c . "$ADV_CURRENT" || true)"
if [ "$WRITE_BASELINE" -eq 1 ]; then
  if [ -z "$BASELINE" ]; then
    echo "run-guards: cannot locate the vault to write the baseline" >&2
    exit 3
  fi
  if [ "${#failed[@]}" -gt 0 ]; then
    # A failing guard exits before printing its advisories, so a baseline taken
    # from a red sweep is silently missing that guard's whole advisory set —
    # and every one of those lines would surface as "new" the moment the guard
    # goes green. Only a green sweep may be frozen.
    echo "advisories: NOT writing baseline — the sweep is failing (${failed[*]}); fix that first"
  else
    mkdir -p "$(dirname "$BASELINE")"
    cp "$ADV_CURRENT" "$BASELINE"
    echo "advisories: baseline written — $adv_total line(s) -> $BASELINE"
  fi
elif [ -n "$BASELINE" ] && [ -f "$BASELINE" ]; then
  adv_new="$(comm -13 "$BASELINE" "$ADV_CURRENT")"
  n_new="$(printf '%s' "$adv_new" | grep -c . || true)"
  n_resolved="$(comm -23 "$BASELINE" "$ADV_CURRENT" | grep -c . || true)"
  echo "advisories: $adv_total total — $n_new new since baseline, $n_resolved resolved"
  if [ "$n_new" -gt 0 ]; then
    show_new="$adv_new"
    if [ "$SCOPED" -eq 1 ] && [ -n "$PATFILE" ]; then
      mine="$(printf '%s\n' "$adv_new" | grep -F -f "$PATFILE" || true)"
      n_mine="$(printf '%s' "$mine" | grep -c . || true)"
      if [ "$n_mine" -lt "$n_new" ]; then
        echo "      ($((n_new - n_mine)) of the new are outside your changed files — report, don't fix)"
      fi
      show_new="$mine"
    fi
    printf '%s\n' "$show_new" | grep . | head -n "$MAX_DETAIL" | sed 's/^/      ~ /'
    n_show="$(printf '%s' "$show_new" | grep -c . || true)"
    if [ "$n_show" -gt "$MAX_DETAIL" ]; then
      printf '      (%d more new advisory)\n' "$((n_show - MAX_DETAIL))"
    fi
  elif [ "$n_resolved" -gt 0 ] && [ "$SCOPED" -eq 0 ]; then
    echo "      (baseline is stale by $n_resolved resolved line(s) — refresh with run-guards.sh --write-baseline)"
  fi
else
  echo "advisories: $adv_total total (no baseline — run-guards.sh --write-baseline enables delta reporting)"
fi

# The out-of-scope tally is information, never a gate: it tells an agent the
# vault is red — worth a line in its report — without handing it a list of
# someone else's files to "fix".
elsewhere_line=""
if [ "$elsewhere_total" -gt 0 ]; then
  names="$(printf '%s, ' "${elsewhere_guards[@]}")"; names="${names%, }"
  elsewhere_line="$elsewhere_total further problem(s) in files outside your changes ($names) — likely someone else's work in progress; report them, don't fix them"
fi

if [ "${#failed[@]}" -eq 0 ]; then
  if [ "$SCOPED" -eq 1 ]; then
    echo "guards: all pass in your $SCOPE_N changed file(s)"
  else
    echo "guards: all pass"
  fi
  [ -n "$elsewhere_line" ] && echo "$elsewhere_line"
  exit 0
fi
echo "guards FAILED: ${failed[*]}"
[ -n "$elsewhere_line" ] && echo "$elsewhere_line"
exit 1
