#!/usr/bin/env python3
"""Select and rewind people in the five-stage research pipeline.

Modes:
  (default)                         ordered work-list and status tally
  --next [--stage S] [--person P]  print the next few units, one per line:
                                   ``slug stage [spouse]``
  --next --lane browser|offline    only units that lane can do, then `/sweep` work
                                   for it: ``target sweep:<class> [other,stems]``
  --next --cleanup [--lane L]      only audit, distill and `/sweep` work: finish what's
                                   there now and grow nothing (a branch done growing
                                   gets this without the flag; see below)
  --problems                       list parked people and Open Questions
  --rewind S [--from S] [--write]  move a branch back so stage S runs next
  --rewind S --pages SLUGS|@FILE   the same, for named pages only (any branch)

An optional branch limits every mode. Ordering is by generation ascending, counted
from the focal people of every tree the vault publishes (site/lineage.py), then name, so the nearest generation is worked first and no single line runs ahead
of the rest. Audit and distill wait until every linked parent has reached
``exhausted`` (or is parked as ``problem``): a parent's records often revise the
child's page, so a page is finished only after the generation above it is
researched. A distilled page whose missing parent is still `open` or `unassessed`, or
whose `disputed` link no open Hypotheses note argues yet, is offered extend again. A couple sharing their next stage is offered as one unit, the spouse
named third. Anyone off the direct line of every tree is excluded from every mode
(research targets the direct tree); ``--all`` includes them, and ``--person`` selects anyone explicitly.

Every tree sets ``[research].target_generation`` in its site config: how many
generations back from its own focal people research goes. Below it every stage runs;
at it every stage but extend (open parent edges wait until the target is raised).
Past it nothing new is researched, but the people already there are published, so
they go straight to audit and distill and are finished like the rest. A person is
within target when any tree puts them within its own; ``--person`` overrides the
target. The default list prints each tree's progress.

A branch that has nothing left to grow (no extend, enrich or exhaust in scope) turns
to finishing by itself: ``--next`` then also offers distill for its pages whose stamp
lapsed, and with ``--lane`` the publish level's work. ``--cleanup`` does the same
for a branch that is still growing, and offers no growth.
Rewind is dry-run by default, never touches ``problem``, and requires a
branch plus an explicit stage.

Lanes are for unattended runs (`/autopilot`). Extend, enrich, exhaust and audit need a
browser; distill doesn't. With ``--lane`` the routed stages for that lane come first,
then `/sweep`'s cleanup for it (cleanup_check.sweep_units); with ``--cleanup``, last,
what each page must clear to be finished (cleanup_check.publish_units). ``--next`` skips any person
or note listed in ``.agent/autopilot-holds.txt`` (one ``stem lane time`` per line, for
work a lane has in hand; a hold older than six hours counts as abandoned, and a bare
clock time is read as its latest past occurrence).
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

if sys.version_info < (3, 11):  # the site config needs tomllib
    sys.exit(f"{os.path.basename(sys.argv[0])} needs Python 3.11+: run it with $GENEALOGY_PY "
             "or ~/.venvs/genealogy-site/bin/python (SETUP.md)")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site"))
import _vault  # noqa: E402

from lineage import direct_line, generations, tree_generations  # noqa: E402


STAGES = ("extend", "enrich", "exhaust", "audit", "distill")
STATUSES = ("unworked", "extended", "enriched", "exhausted", "audited", "distilled")
NEXT_STAGE = dict(zip(STATUSES, STAGES))
PREDECESSOR = dict(zip(STAGES, STATUSES))
COMPLETED = dict(zip(STAGES, STATUSES[1:]))
STATUS_RANK = {status: rank for rank, status in enumerate(STATUSES)}
FINISHING = ("audit", "distill")
GROWING = ("extend", "enrich", "exhaust")
LANES = {"extend": "browser", "enrich": "browser", "exhaust": "browser",
         "audit": "browser", "distill": "offline"}
HOLD_HOURS = 6
_WIKILINK = re.compile(r"\[\[([^\]|\\]+)")

_STAGE_ALIASES = {
    "1": "extend", "extend": "extend", "extended": "extend",
    "2": "enrich", "enrich": "enrich", "enriched": "enrich",
    "3": "exhaust", "exhaust": "exhaust", "exhausted": "exhaust",
    "4": "audit", "audit": "audit", "audited": "audit",
    "5": "distill", "distill": "distill", "distilled": "distill",
}


@dataclass(frozen=True)
class PersonRow:
    gen: int | None
    name: str
    status: str
    life: str
    slug: str
    branch: str
    direct: bool
    edge_mother: str
    edge_father: str
    father: str
    mother: str
    body: str
    path: str


# A person's place against a tree's generation target ([research].target_generation):
# below it (or the tree has none), at it, or past it. Lower is more permissive.
BELOW, AT, ABOVE = 0, 1, 2


def target_generation(cfg):
    """A tree's [research].target_generation: how many generations back from its focal
    people research goes. None when unset; a variant tree inherits it from its base."""
    value = (cfg.get("research") or {}).get("target_generation")
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise SystemExit(f"site config: [research].target_generation must be a non-negative "
                         f"integer, not {value!r}")
    return value


def places(trees) -> dict[str, int]:
    """slug -> place, for everyone some tree numbers, from each tree's
    (generations, target). The most permissive tree wins: a person a tree
    without a target includes is BELOW. People no tree numbers are left out."""
    out: dict[str, int] = {}
    for gens, target in trees:
        for slug, g in gens.items():
            place = BELOW if target is None or g < target else AT if g == target else ABOVE
            if place < out.get(slug, ABOVE + 1):
                out[slug] = place
    return out


@dataclass(frozen=True)
class Tree:
    name: str
    target: int | None
    gens: dict[str, int]  # its people, collaterals too, by generation from its focal people
    line: frozenset[str]  # its focal people and their direct ancestors


def load_trees(parents: dict, branch_of: dict[str, str]) -> list[Tree]:
    """Every tree the vault publishes, each counted from its own focal people."""
    out = []
    for name, cfg in _vault.trees():
        people_cfg = cfg.get("people") or {}
        roots = [str(s) for s in people_cfg.get("focal") or []]
        gens = tree_generations(parents, roots, branch_of, people_cfg.get("branches"))
        line = frozenset(direct_line(parents, roots) & gens.keys())
        out.append(Tree(name, target_generation(cfg), gens, line))
    return out


def tree_places(trees: list[Tree]) -> dict[str, int]:
    """slug -> BELOW, AT or ABOVE its trees' targets; a person missing is BELOW."""
    return places((tree.gens, tree.target) for tree in trees)


def normalize_stage(value: str) -> str:
    key = value.strip().lower().lstrip("/")
    if key not in _STAGE_ALIASES:
        raise argparse.ArgumentTypeError(
            f"unknown stage {value!r}; use extend, enrich, exhaust, audit, or distill")
    return _STAGE_ALIASES[key]


def normalize_from(value: str) -> str:
    key = value.strip().lower().lstrip("/")
    if key in STATUSES or key == "problem":
        return key
    stage = normalize_stage(key)
    return COMPLETED[stage]


def resolve_branch(value: str | None) -> str | None:
    if value is None:
        return None
    matches = [b for b in _vault.branches() if b.casefold() == value.casefold()]
    if not matches:
        allowed = ", ".join(_vault.branches()) or "(none configured)"
        raise SystemExit(f"Unknown branch {value!r}. Known branches: {allowed}")
    return matches[0]


def people(parents: dict, branch: str | None = None) -> list[PersonRow]:
    roots = _vault.focal_slugs()
    gens = generations(parents, roots)
    on_line = direct_line(parents, roots)
    rows: list[PersonRow] = []
    for path in glob.glob(os.path.join(str(_vault.PEOPLE), "**", "*.md"), recursive=True):
        fm, body = _vault.split_frontmatter(_vault.read_md(path))
        if fm is None or _vault.scalar(fm, "type") != "person":
            continue
        if branch and (_vault.scalar(fm, "branch") or "").strip() != branch:
            continue
        slug = os.path.basename(path)[:-3]
        gen = gens.get(slug)
        rows.append(PersonRow(
            gen=gen,
            name=_vault.scalar(fm, "name") or slug.replace("_", " "),
            status=(_vault.scalar(fm, "research_status") or "unworked").strip(),
            life=(_vault.scalar(fm, "life_status") or "").strip(),
            slug=slug,
            branch=(_vault.scalar(fm, "branch") or "").strip(),
            direct=slug in on_line,
            edge_mother=(_vault.scalar(fm, "edge_mother") or "unassessed").strip(),
            edge_father=(_vault.scalar(fm, "edge_father") or "unassessed").strip(),
            father=_link(_vault.scalar(fm, "father")),
            mother=_link(_vault.scalar(fm, "mother")),
            body=body,
            path=path,
        ))
    rows.sort(key=lambda r: (
        r.gen is None, r.gen if r.gen is not None else 0, r.name.casefold(), r.slug.casefold()))
    return rows


def _link(value: str | None) -> str:
    match = _WIKILINK.search(str(value or ""))
    return match.group(1).strip() if match else ""


def tally(rows: list[PersonRow]) -> str:
    counts = {status: 0 for status in (*STATUSES, "problem")}
    extras: dict[str, int] = {}
    for row in rows:
        if row.status in counts:
            counts[row.status] += 1
        else:
            extras[row.status] = extras.get(row.status, 0) + 1
    parts = [f"{status}={counts[status]}" for status in (*STATUSES, "problem")]
    parts.extend(f"{status}={extras[status]}" for status in sorted(extras))
    return f"{len(rows)} people · " + " · ".join(parts)


def researched(row: PersonRow | None) -> bool:
    """Whether a parent's research no longer holds up the child's finishing stages."""
    if row is None or row.status == "problem" or row.status not in STATUS_RANK:
        return True
    return STATUS_RANK[row.status] >= STATUS_RANK["exhausted"]


_ARGUED: set[str] | None = None


def argued() -> set[str]:
    """People an open Hypotheses note names: a `disputed` edge whose case is written up
    there, with the record that would decide it, waits for that record."""
    global _ARGUED
    if _ARGUED is None:
        _ARGUED = set()
        for path in glob.glob(os.path.join(str(_vault.VAULT), "Hypotheses", "**", "*.md"), recursive=True):
            fm, _ = _vault.split_frontmatter(_vault.read_md(path))
            if fm and (_vault.scalar(fm, "status") or "").strip() == "open":
                _ARGUED.update(_vault.field_links(fm, "people"))
    return _ARGUED


def identified(parent: str, index: dict[str, PersonRow]) -> bool:
    """Whether a parent link names someone. An "Unknown Wife of …" placeholder only holds
    the children together: her edge is still a missing parent's (as in
    validate_relationships.py)."""
    if not parent or parent.lower().startswith("unknown_"):
        return False
    return parent not in index or not index[parent].name.lower().startswith("unknown ")


def open_edge(row: PersonRow, index: dict[str, PersonRow]) -> bool:
    """Whether a parent edge is still work for extend: a missing parent (or only a
    placeholder) with a lead or never assessed, or a `disputed` link whose case no open
    Hypotheses note holds yet."""
    edges = ((row.father, row.edge_father), (row.mother, row.edge_mother))
    return (any(edge in ("open", "unassessed") and not identified(parent, index)
                for parent, edge in edges)
            or (any(edge == "disputed" for _, edge in edges) and row.slug not in argued()))


def next_stage(row: PersonRow, index: dict[str, PersonRow], place: dict[str, int],
               override: bool = False) -> str | None:
    """The stage to run on this person next, or None. `place` holds each person's
    place against the generation targets; `override` (a person named with --person)
    treats this one as below every target."""
    own = BELOW if override else place.get(row.slug, BELOW)
    stage = NEXT_STAGE.get(row.status)
    if own == ABOVE:  # past the target: no new research, but finish what's published
        return stage if stage in FINISHING else ("audit" if stage else None)
    # A finished page whose missing parent still has a lead (or was never assessed) goes
    # back to extend; only its edges change there, and research_status stays `distilled`.
    # At the target row those edges wait until the target is raised.
    if row.status == "distilled" and open_edge(row, index):
        return "extend" if own == BELOW else None
    # Extend evaluates parent edges, so it runs while an edge is unassessed, an open
    # lead exists, or a disputed link isn't argued yet. Edges already resolved leave
    # extend nothing to do: skip straight to enrich rather than dead-ending. At the
    # target row extend doesn't run.
    if stage == "extend" and (own == AT or not open_edge(row, index)):
        stage = "enrich"
    # A parent past the target gets no more research, so it doesn't hold the child up.
    if stage in FINISHING and not all(
            researched(index.get(parent)) or place.get(parent) == ABOVE
            for parent in (row.father, row.mother) if parent):
        return None
    return stage


def spouses(rows: list[PersonRow]) -> dict[str, set[str]]:
    """Couples implied by children: each child's father and mother are partners."""
    pairs: dict[str, set[str]] = {}
    for row in rows:
        if row.father and row.mother:
            pairs.setdefault(row.father, set()).add(row.mother)
            pairs.setdefault(row.mother, set()).add(row.father)
    return pairs


def select_person(rows: list[PersonRow], value: str) -> list[PersonRow]:
    needle = value.strip().removesuffix(".md").casefold().replace(" ", "_")
    exact_slug = [row for row in rows if row.slug.casefold() == needle]
    if exact_slug:
        return exact_slug
    exact_name = [row for row in rows if row.name.casefold() == value.strip().casefold()]
    if len(exact_name) == 1:
        return exact_name
    if len(exact_name) > 1:
        choices = ", ".join(row.slug for row in exact_name)
        raise SystemExit(f"Person name {value!r} is ambiguous; use a slug: {choices}")
    raise SystemExit(f"No person matches {value!r}")


def holds() -> set[str]:
    """Stems a lane has in hand, from .agent/autopilot-holds.txt."""
    path = _vault.VAULT / ".agent" / "autopilot-holds.txt"
    if not path.exists():
        return set()
    cutoff = datetime.now() - timedelta(hours=HOLD_HOURS)
    held = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts:
            continue
        if len(parts) < 3:  # stem lane time: a line without its time never expires, so skip it
            continue
        try:
            stamp = datetime.fromisoformat(parts[-1]).replace(tzinfo=None)
        except ValueError:
            try:  # a bare clock time ("08:24"): the most recent such moment
                clock = datetime.strptime(parts[-1], "%H:%M").time()
            except ValueError:
                continue  # unreadable: treat as stale rather than held forever
            stamp = datetime.combine(datetime.now().date(), clock)
            if stamp > datetime.now():
                stamp -= timedelta(days=1)
        if stamp >= cutoff:
            held.add(parts[0])
    return held


def cmd_next(rows: list[PersonRow], index: dict[str, PersonRow], place: dict[str, int],
             stage: str | None, person: str | None, count: int,
             lane: str | None = None, branch: str | None = None,
             cleanup: bool = False) -> None:
    eligible = {row.slug for row in rows}
    partners = spouses(list(index.values()))
    held = holds()
    if person:
        rows = select_person(rows, person)
    offered: set[str] = set()
    # Branches still growing; the rest turn to finishing without --cleanup.
    growing = set() if cleanup else {
        row.branch for row in rows if next_stage(row, index, place) in GROWING}
    finishing = lambda b: b not in growing  # noqa: E731
    from cleanup_check import stale_slugs
    stale = stale_slugs(branch)
    for row in rows:
        routed = next_stage(row, index, place, override=bool(person))
        if (not routed and row.status == "distilled" and row.slug in stale
                and finishing(row.branch)):
            routed = "distill"  # finished once, changed since: read it again
        if (not routed or row.slug in offered or row.slug in held
                or (stage and routed != stage) or (lane and LANES[routed] != lane)
                or (cleanup and routed not in FINISHING)):
            continue
        spouse = next((s for s in sorted(partners.get(row.slug, ()))
                       if s in eligible and s not in offered and s not in held
                       and next_stage(index[s], index, place) == routed), None)
        offered.update({row.slug, spouse} - {None})
        print(" ".join(filter(None, (row.slug, routed, spouse))))
        count -= 1
        if count == 0:
            return
    if not (lane or cleanup) or stage or person:
        return
    from cleanup_check import publish_units, sweep_units
    units = sweep_units() + [u for u in publish_units(branch) if all(
        finishing(index[s].branch) for s in u["people"] if s in index)]
    for unit in units:
        touched = {unit["target"], *unit["others"], *unit["people"]}
        if (lane and unit["lane"] != lane) or touched & (held | offered):
            continue
        if branch and not (unit["branch"] == branch or any(
                index[s].branch == branch for s in unit["people"] if s in index)):
            continue
        offered.update(touched)
        print(" ".join(filter(None, (unit["target"], f"sweep:{unit['cls']}",
                                     ",".join(unit["others"])))))
        count -= 1
        if count == 0:
            return


def route_label(row: PersonRow, index: dict[str, PersonRow], place: dict[str, int]) -> str:
    routed = next_stage(row, index, place)
    if routed:
        return routed
    own = place.get(row.slug, BELOW)
    if own == AT and row.status == "distilled" and open_edge(row, index):
        return "at target"
    return "waiting" if NEXT_STAGE.get(row.status) else "-"


def progress(trees: list[Tree], index: dict[str, PersonRow]) -> list[str]:
    """One line per tree: how many of its direct ancestors (and focal people) are
    distilled, those past its target included, since they are published too.
    Derived each run, never stored."""
    lines = []
    for tree in trees:
        if tree.target is None:
            lines.append(f"{tree.name}: no target_generation set, so research never stops")
            continue
        line = [index[s] for s in tree.line if s in index]
        done = sum(row.status == "distilled" for row in line)
        parked = sum(row.status == "problem" for row in line)
        past = sum(tree.gens[row.slug] > tree.target for row in line)
        note = (f", {past} past it" if past else "") + (f", {parked} parked" if parked else "")
        if done == len(line):
            lines.append(f"{tree.name}: target g{tree.target}, all {done} finished{note}")
            continue
        lines.append(f"{tree.name}: target g{tree.target}, {done} of {len(line)} finished{note}")
    return lines


def cmd_list(branch: str | None, rows: list[PersonRow], index: dict[str, PersonRow],
             place: dict[str, int], trees: list[Tree], skipped: int = 0) -> None:
    note = f" · {skipped} collateral(s) excluded (--all includes)" if skipped else ""
    print(f"[{branch or 'all branches'}] {tally(rows)}{note}")
    for line in progress(trees, index):
        print(line)
    print()
    for row in rows:
        gen = str(row.gen) if row.gen is not None else "-"
        life = f" ({row.life})" if row.life and row.life != "deceased" else ""
        print(f"  {row.status:<10} g{gen:<3} {route_label(row, index, place):<8} {row.slug}{life}")


_OPEN_QUESTIONS = re.compile(
    r"^### Open Questions[ \t]*\n(?P<content>.*?)(?=^#{1,3}[ \t]+|\Z)", re.M | re.S)


def cmd_problems(branch: str | None, rows: list[PersonRow]) -> None:
    parked = [row for row in rows if row.status == "problem"]
    print(f"[{branch or 'all branches'}] {len(parked)} parked problem(s)")
    for row in parked:
        match = _OPEN_QUESTIONS.search(row.body)
        questions = match.group("content").strip() if match else "(no Open Questions recorded)"
        print(f"\n{row.slug} — {row.name}\n{questions}")


def cmd_rewind(branch: str | None, rows: list[PersonRow], stage: str,
               from_status: str | None, write: bool) -> None:
    target = PREDECESSOR[stage]
    target_rank = STATUS_RANK[target]
    eligible = [
        row for row in rows
        if row.status != "problem"
        and row.status in STATUS_RANK
        and STATUS_RANK[row.status] > target_rank
        and (from_status is None or row.status == from_status)
    ]
    preserved = sum(row.status == "problem" for row in rows)
    print(f"[{branch or 'named pages'}] {tally(rows)}")
    qualifier = f" currently at `{from_status}`" if from_status else ""
    if not write:
        print(
            f"\n[dry-run] would rewind {len(eligible)} people{qualifier} to `{target}` "
            f"so `{stage}` runs next; would preserve {preserved} `problem`.\n"
            "After plain-language confirmation, re-run with --write to apply.")
        return
    changed = 0
    for row in eligible:
        text = _vault.read_md(row.path)
        new = re.sub(
            r"^research_status:[ \t]*.*$", f"research_status: {target}",
            text, count=1, flags=re.MULTILINE)
        if new != text:
            with open(row.path, "w", encoding="utf-8") as handle:
                handle.write(new)
            changed += 1
    print(
        f"\n[write] rewound {changed} people{qualifier} to `{target}` so `{stage}` "
        f"runs next; preserved {preserved} `problem`.")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("branch", nargs="?", help="optional configured branch")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--next", action="store_true", help="print the next units to work")
    modes.add_argument("--problems", action="store_true", help="list parked decisions")
    modes.add_argument("--rewind", type=normalize_stage, metavar="STAGE",
                       help="rewind a branch so STAGE runs next")
    p.add_argument("--stage", type=normalize_stage, help="limit --next to one stage")
    p.add_argument("--person", help="limit --next to one person slug or exact name")
    p.add_argument("--lane", choices=("browser", "offline"),
                   help="limit --next to what this lane can do, then its /sweep work")
    p.add_argument("--cleanup", action="store_true",
                   help="limit --next to audit, distill and /sweep work")
    p.add_argument("--count", type=int, metavar="N",
                   help="units --next offers (default 3)")
    p.add_argument("--all", action="store_true",
                   help="include collaterals (default: direct ancestors and focal people only)")
    p.add_argument("--from", dest="from_status", type=normalize_from, metavar="STAGE",
                   help="rewind only people currently at this stage/status")
    p.add_argument("--write", action="store_true", help="apply a rewind after confirmation")
    p.add_argument("--pages", metavar="SLUGS",
                   help="rewind only these pages: comma-separated slugs, or @FILE with one per line")
    return p


def main() -> None:
    args = parser().parse_args()
    if (args.stage or args.person or args.count or args.lane or args.cleanup) and not args.next:
        parser().error("--stage, --person, --count, --lane and --cleanup require --next")
    if (args.from_status or args.write or args.pages) and args.rewind is None:
        parser().error("--from, --write and --pages require --rewind")
    branch = resolve_branch(args.branch)
    if args.rewind is not None and branch is None and not args.pages:
        parser().error("--rewind requires a branch or --pages")
    parents = _vault.parent_map()
    roots = _vault.focal_slugs()
    if not any(r in parents for r in roots):
        sys.exit("pipeline: no [people].focal in the site config names a person file; research "
                 "counts generations from the focal people, so create them first "
                 "(guidance/research.md, Creating people)")
    everyone = people(parents)
    index = {row.slug: row for row in everyone}
    trees = load_trees(parents, {row.slug: row.branch for row in everyone})
    place = tree_places(trees)
    rows = [row for row in everyone if branch is None or row.branch == branch]
    skipped = 0
    if not (args.all or args.person):
        direct = [row for row in rows if row.direct]
        skipped = len(rows) - len(direct)
        rows = direct
    if args.next:
        cmd_next(rows, index, place, args.stage, args.person, max(args.count or 3, 1),
                 args.lane, branch, args.cleanup)
    elif args.problems:
        cmd_problems(branch, rows)
    elif args.rewind is not None:
        if args.pages:
            spec = args.pages
            names = (open(spec[1:], encoding="utf-8").read().split() if spec.startswith("@")
                     else [s.strip() for s in spec.split(",")])
            missing = [n for n in names if n and n not in index]
            if missing:
                parser().error(f"no person page for {', '.join(missing)}")
            rows = [index[n] for n in names if n]
        cmd_rewind(branch, rows, args.rewind, args.from_status, args.write)
    else:
        cmd_list(branch, rows, index, place, trees, skipped)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:  # e.g. `pipeline.py | head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
