#!/usr/bin/env bash
# A new user's first hour, end to end, on whatever computer runs it (CI runs it on
# Linux): make a vault, wire it up, run the guards, serve the site and stop it,
# export the demo vault, route and land one research unit on it, and import the
# demo's GEDCOM into the new vault.
#
#   bash .github/smoke-test.sh            from the toolkit; uses $GENEALOGY_PY,
#                                         else the venv SETUP.md makes
#
# Works in a temporary folder and leaves the toolkit as it found it.
set -euo pipefail

TOOLKIT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${GENEALOGY_PY:-$HOME/.venvs/genealogy-site/bin/python}"
export GENEALOGY_PY="$PY"
unset GENEALOGY_SITE_CONFIG CLAUDE_PROJECT_DIR PORT HOST GENEALOGY_PORT || true
WORK="$(mktemp -d "${TMPDIR:-/tmp}/genealogy-smoke.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

step() { printf '\n==> %s\n' "$*"; }
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }

step "Make a vault"
VAULT="$WORK/smith-genealogy"
mkdir -p "$VAULT"
# A copy of the toolkit as git would give it: tracked files only.
git -C "$TOOLKIT" ls-files -z | (cd "$TOOLKIT" && xargs -0 tar -cf - --) | (mkdir "$VAULT/.toolkit" && tar -xf - -C "$VAULT/.toolkit")
cd "$VAULT"
"$PY" .toolkit/scripts/init_vault.py --name "Smith"
test -f AGENTS.md || fail "init_vault.py wrote no AGENTS.md"

step "Wire up the agent"
bash .toolkit/workspace/bootstrap.sh
for need in .claude/skills/view-tree .agents/skills/import-gedcom .claude/skills/research \
            .agents/skills/autopilot .claude/settings.json; do
  test -e "$need" || fail "bootstrap.sh made no $need"
done

step "Guards on the new vault"
bash .toolkit/scripts/run-guards.sh

step "Serve the new vault's site, then stop it"
out="$("$PY" .toolkit/skills/view-tree/scripts/view_tree.py)"
echo "$out"
url="$(printf '%s\n' "$out" | sed -n 's/^Started: //p')"
test -n "$url" || fail "view_tree.py started no site"
curl -fsS "$url" -o /dev/null || fail "the site did not answer at $url"
curl -fsS "${url}favicon/favicon.svg" -o /dev/null || fail "no icon at ${url}favicon/favicon.svg"
"$PY" .toolkit/skills/view-tree/scripts/view_tree.py --stop
sleep 1
if curl -fsS "$url" -o /dev/null 2>/dev/null; then fail "the site still answers at $url after --stop"; fi

step "Guards on the demo vault, and its static export"
DEMO="$VAULT/.toolkit/examples/demo-vault"
(cd "$DEMO" && bash ../../scripts/run-guards.sh)
(cd "$DEMO" && GENEALOGY_FREEZE_DIR="$WORK/demo-build" "$PY" ../../site/freeze.py)
ls "$WORK"/demo-build/person/*.html >/dev/null || fail "the demo froze with no person pages"
for icon in favicon.svg favicon.ico apple-touch-icon.png; do
  test -s "$WORK/demo-build/favicon/$icon" || fail "the demo froze with no favicon/$icon"
done
test -s "$WORK/demo-build/family-tree.ged" || fail "the demo froze with no family-tree.ged"
grep -q 'hr-ring-distilled' "$WORK/demo-build/index.html" || fail "the demo froze with no research ring"

step "Route one research unit on the demo vault, and land it"
first="$(cd "$DEMO" && "$PY" ../../scripts/pipeline.py --next | head -n 1)"
echo "routed: $first"
slug="${first%% *}"; rest="${first#* }"; stage="${rest%% *}"
case "$stage" in
  extend) done=extended ;; enrich) done=enriched ;; exhaust) done=exhausted ;;
  audit) done=audited ;; *) fail "pipeline.py --next routed no growing or audit stage: $first" ;;
esac
page="$(cd "$DEMO" && find People -name "$slug.md" | head -n 1)"
test -n "$page" || fail "pipeline.py --next routed $slug, which has no page"
sed -i.bak "s/^research_status: .*/research_status: $done/" "$DEMO/$page" && rm "$DEMO/$page.bak"
(cd "$DEMO" && bash ../../scripts/run-guards.sh >/dev/null) || fail "the guards fail after landing $slug as $done"
after="$(cd "$DEMO" && "$PY" ../../scripts/pipeline.py --next | head -n 1)"
echo "then:   $after"
test -n "$after" && test "$after" != "$first" || fail "the router offered $first again after it landed"
(cd "$DEMO" && "$PY" ../../scripts/pipeline.py --problems | grep -q Clara_Webb) || fail "pipeline.py --problems lists no parked page"
(cd "$DEMO" && "$PY" ../../scripts/cleanup_check.py Walter_Avery | grep -q 'Walter_Avery: clear') || fail "the demo's distilled page isn't clear"
(cd "$DEMO" && "$PY" ../../scripts/frontier.py >/dev/null) || fail "frontier.py failed on the demo vault"

step "Import the demo's GEDCOM into the new vault"
"$PY" .toolkit/scripts/gedcom_to_vault.py "$WORK/demo-build/family-tree.ged" .
ls People/*.md >/dev/null || fail "the import wrote no people"
bash .toolkit/scripts/run-guards.sh

step "A static export of the imported vault"
GENEALOGY_FREEZE_DIR="$WORK/smith-build" "$PY" .toolkit/site/freeze.py
ls "$WORK"/smith-build/person/*.html >/dev/null || fail "the imported vault froze with no person pages"

printf '\nAll passed.\n'
