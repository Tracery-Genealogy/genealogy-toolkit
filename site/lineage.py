"""Generation numbers and the direct line, worked out from parent links.

A person's generation and whether they are a direct ancestor depend on whose tree
is being drawn: in a tree for two cousins, their shared grandfather is a direct
ancestor in both, but each cousin's other grandparents are direct ancestors in
only one of them. So nothing here is stored on a person; it is computed
from the `father:`/`mother:` links and a set of focal people each time.

Deliberately dependency-free: the website (vault.py) computes it per tree, and
scripts can compute it over every tree the vault publishes without dragging in Flask.
"""
from __future__ import annotations

from collections import deque
from typing import Iterable, Mapping, Optional, Tuple

Parents = Mapping[str, Tuple[Optional[str], Optional[str]]]


def generations(parents: Parents, roots: Iterable[str]) -> dict[str, int]:
    """slug -> generations back from the nearest root (0 = a root, 1 = a parent).

    1. Climb from the roots breadth-first; the shallowest depth wins, so pedigree
       collapse takes the closest generation.
    2. Give collaterals a number through their linked parents, to a fixpoint: a
       sibling of a generation-2 grandparent has generation-3 parents, so 3 - 1 = 2.
       Values only ever improve (min), so the result doesn't depend on file order.
       Direct-line depths are never relaxed. People with no linked parent on the
       tree (married-in spouses) get no number.
    `parents` maps every person to (father, mother); a link to someone not in the
    map counts as missing."""
    gen: dict[str, int] = {}
    dq = deque((r, 0) for r in roots if r in parents)
    while dq:
        slug, depth = dq.popleft()
        if slug in gen:
            continue
        gen[slug] = depth
        for p in parents[slug]:
            if p and p in parents and p not in gen:
                dq.append((p, depth + 1))
    direct = set(gen)
    for _ in range(len(parents) + 1):  # a parent-link cycle can't relax forever
        changed = False
        for slug, pair in parents.items():
            if slug in direct:
                continue
            known = [gen[p] for p in pair if p and p in gen]
            if known:
                new = min(known) - 1
                if slug not in gen or new < gen[slug]:
                    gen[slug] = new
                    changed = True
        if not changed:
            break
    return gen


def tree_generations(parents: Parents, roots: Iterable[str],
                     branch_of: Optional[Mapping[str, str]] = None,
                     branches: Optional[Iterable[str]] = None) -> dict[str, int]:
    """One tree's people and their generations, counted from its own roots. A tree
    limited to some branches leaves out people on the others, as the site does
    (vault.py); the count still climbs through them."""
    gen = generations(parents, roots)
    keep = set(branches or ())
    if keep:
        gen = {s: g for s, g in gen.items() if (branch_of or {}).get(s, "") in keep}
    return gen


def direct_line(parents: Parents, roots: Iterable[str]) -> set[str]:
    """The roots and every ancestor reachable from them through parent links."""
    seen: set[str] = set()
    stack = [r for r in roots if r in parents]
    while stack:
        slug = stack.pop()
        if slug in seen:
            continue
        seen.add(slug)
        stack.extend(p for p in parents[slug] if p and p in parents and p not in seen)
    return seen
