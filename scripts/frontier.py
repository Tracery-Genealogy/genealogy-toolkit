#!/usr/bin/env python3
"""The tree's open ends: direct ancestors missing a father and/or mother (or
holding only an "Unknown Wife of …" placeholder), shallowest generation first, with
each missing edge's `edge_father`/`edge_mother` state. Read-only.

"Direct" and "generation" count from the focal people of every tree the vault
publishes (site/lineage.py), so a vault with a cousins' tree beside the main one
lists the open ends of both. An optional branch narrows the list.

A tree with a generation target ([research].target_generation) leaves out people past
it, whose parents research no longer seeks, and marks the open ends at the target row:
they wait until the target is raised (scripts/pipeline.py).
"""
import os
import sys

if sys.version_info < (3, 11):  # the site config needs tomllib
    sys.exit(f"{os.path.basename(sys.argv[0])} needs Python 3.11+: run it with $GENEALOGY_PY "
             "or ~/.venvs/genealogy-site/bin/python (SETUP.md)")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site"))
import _vault  # noqa: E402
from _vault import read_md, scalar, split_frontmatter  # noqa: E402

from lineage import direct_line, generations  # noqa: E402
from pipeline import ABOVE, AT, identified, load_trees, people, tree_places  # noqa: E402

branch = sys.argv[1] if len(sys.argv) > 1 else None
roots = _vault.focal_slugs()
parents = _vault.parent_map()
if not any(r in parents for r in roots):
    sys.exit("frontier: no [people].focal slug in any site config matches a person file")
direct = direct_line(parents, roots)
gen = generations(parents, roots)
index = {row.slug: row for row in people(parents)}
place = tree_places(load_trees(parents, _vault.branch_map()))

rows = []
for f in _vault.PEOPLE.rglob("*.md"):
    if f.stem not in direct or place.get(f.stem) == ABOVE:
        continue
    fm, _ = split_frontmatter(read_md(f))
    b = (scalar(fm, "branch") or "").strip()
    if branch and b != branch:
        continue
    missing = [(k, (scalar(fm, f"edge_{k}") or "unassessed").strip())
               for k, p in zip(("father", "mother"), parents[f.stem]) if not identified(p, index)]
    if missing:
        rows.append((gen.get(f.stem, 10**6), b, f.stem, missing))
rows.sort()
print(f"frontier: direct ancestors missing a parent ({len(rows)}), shallowest first:")
for g, b, stem, missing in rows:
    edges = ", ".join(f"{role} ({state})" for role, state in missing)
    held = " (at target)" if place.get(stem) == AT else ""
    print(f"   gen {g}  {stem} [{b}] -- missing {edges}{held}")
