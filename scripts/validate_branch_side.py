#!/usr/bin/env python3
"""Read-only guard: every vault person file carries a valid `branch`; its side is derived.

The allowed branches and the branch->side nesting come from the site config's
[structure] table (branch_order, branch_to_side, side_order), so this guard works
for any tree, not just one family.

Rules:
  - a person's branch is one of the configured branches, and the file sits under
    People/<branch>/. A blank branch is advisory, not an error: a fresh import
    starts that way and the site groups it under "Ancestors" until it is set.
  - every tree's config (the main site config and each `site_config.<name>.toml`
    variant) names focal people that have person files, and lists only known
    branches in [people].branches
  - a person's side is derived from branch via branch_to_side; a leftover stored
    `side` is flagged for removal

Exits non-zero (and lists every problem) if anything is off. Make this part of the
person-editing workflow so `branch` stays maintained going forward.
"""
import glob
import os
import re
import sys
import _vault
from _vault import read_md, scalar, split_frontmatter

SIDE_OF_BRANCH = _vault.branch_to_side()
SIDES = set(_vault.sides())
BRANCHES = set(_vault.branches())


def main():
    if not SIDES or not BRANCHES:
        sys.stderr.write(
            "validate-branch-side: no taxonomy configured. Set [structure].side_order, "
            "branch_order, and branch_to_side in your site config "
            "(see site/site_config.example.toml).\n"
        )
        sys.exit(2)
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors = []
    unassigned = []
    checked = 0
    slugs = set()
    for f in sorted(files):
        fm, _ = split_frontmatter(read_md(f))
        if fm is None or scalar(fm, "type") != "person":
            continue
        checked += 1
        rel = os.path.relpath(f, root)
        top = rel.split(os.sep)[0]
        slugs.add(os.path.splitext(os.path.basename(f))[0])
        side = (scalar(fm, "side") or "").strip()
        branch = (scalar(fm, "branch") or "").strip()

        if not branch:
            unassigned.append(rel)
        elif branch not in BRANCHES:
            errors.append(f"{rel}: branch must be one of {'|'.join(sorted(BRANCHES))} (got {branch!r})")
        elif top != branch:
            errors.append(f"{rel}: filed under People/{top}/ but branch is {branch!r}")
        # side is derived from branch; flag any leftover stored side
        if side and side != SIDE_OF_BRANCH.get(branch):
            errors.append(f"{rel}: stored side {side!r} is derived from branch {branch!r}; remove the side field")

    trees = _vault.trees()
    for name, cfg in trees:
        people = cfg.get("people") or {}
        tree = "site_config.toml" if name == "main" else f"site_config.{name}.toml"
        for slug in people.get("focal") or []:
            if slug not in slugs:
                errors.append(f"{tree}: [people].focal lists {slug!r} but no person file has that name")
        for b in people.get("branches") or []:
            if b not in BRANCHES:
                errors.append(f"{tree}: [people].branches lists {b!r}, which isn't in [structure].branch_order")

    if errors:
        sys.stderr.write(f"validate-branch-side: {len(errors)} problem(s) across {checked} person files\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    focal_note = f", {len(trees)} tree config(s) name real focal people" if trees else ""
    print(f"validate-branch-side: ok ({checked} person files; valid branch, side derived{focal_note}"
          + (f"; {len(unassigned)} with no branch yet" if unassigned else "") + ")")
    for rel in unassigned:
        print(f"  ~ {rel}: no branch yet (one of {'|'.join(sorted(BRANCHES))})")


if __name__ == "__main__":
    main()
