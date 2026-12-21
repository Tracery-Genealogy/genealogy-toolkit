#!/usr/bin/env python3
"""Read-only guard: source coverage per person.

Under the new model a source note's `people:` is the only person<->source link —
people never list their sources, so "coverage" inverts from the old table-vs-grid
comparison to: does every person have at least one attached source at all, and
does a `confirmed` person's support actually hold up?

All three checks are advisory (never fail the guard) — coverage gaps are
worklist items, not corruption:

  - COVERAGE: a person with ZERO source notes naming them in `people:`.
    Placeholder people (name: starting "Unknown") are exempt — a person with no
    identity has nothing to search on, so the gap is the parent EDGE's to track
    (edge_mother/edge_father), not a coverage worklist item. Living people are
    exempt too — see CONFIRMED-SUPPORT.
  - CONFIRMED-SUPPORT: a `research_confidence: confirmed` person whose attached
    sources include no `original` (Evidence-Explained sense, via `originality:`)
    record and number fewer than two. `confirmed` claims an original record or
    two independent sources; this is that claim, checked. Living people are
    exempt: their vitals rest on family knowledge, and their pages are redacted
    on the site anyway.
  - FREE-TEXT VITALS: a non-empty `## Vital Information` Source-column cell that
    contains no wikilink at all — dead text duplicating a citation instead of
    linking the source note that has it.

Redirect people are skipped (they are pointers, not subjects). Use
`scripts/person_sources.py <slug>` to see what IS attached to a flagged person.
"""
import glob
import os
import re
import sys
import _vault
from _vault import field_links, read_md, scalar, split_frontmatter, wikilinks


def source_index():
    """(note_people, note_originality): stem -> set(person slugs in `people:`),
    stem -> lowercased `originality:` value (or "" if absent)."""
    root = str(_vault.SOURCE_NOTES)
    note_people, note_originality = {}, {}
    for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
        fm, _body = split_frontmatter(read_md(f))
        if fm is None:
            continue
        stem = os.path.splitext(os.path.basename(f))[0]
        note_people.setdefault(stem, set()).update(field_links(fm, "people"))
        note_originality[stem] = (scalar(fm, "originality") or "").strip().lower()
    return note_people, note_originality


def walk_vitals_table(body):
    """Source-column cells (last cell of each data row) in the '## Vital
    Information' table, in row order. Cells are split with `_vault.split_table_row`
    so a `[[stem|label]]` link keeps its pipe whether or not it is escaped: the
    parser tolerates the Obsidian-unfriendly form rather than misreading it as
    two cells (validate_person_tables flags the unescaped form separately)."""
    cells = []
    in_table = False
    for line in (body or "").splitlines():
        if line.strip().startswith("## Vital Information"):
            in_table = True
            continue
        if not in_table:
            continue
        if line.startswith("## "):
            break
        if not line.strip().startswith("|"):
            continue
        parts = _vault.split_table_row(line)
        first = parts[0] if parts else ""
        if not first or first.lower() == "field" or set(first) <= set("-: "):
            continue
        if len(parts) >= 3:
            cells.append(parts[-1])
    return cells


def main():
    people_root = str(_vault.PEOPLE)
    note_people, note_originality = source_index()

    person_sources = {}  # slug -> set(stems)
    for stem, slugs in note_people.items():
        for slug in slugs:
            person_sources.setdefault(slug, set()).add(stem)

    no_coverage = []       # slugs with zero attached sources
    weak_confirmed = []    # slugs: confirmed but no original/multi-source support
    freetext_vitals = []   # (slug, cell snippet)
    checked = 0

    for f in sorted(glob.glob(os.path.join(people_root, "**", "*.md"), recursive=True)):
        fm, body = split_frontmatter(read_md(f))
        if fm is None or scalar(fm, "type") != "person":
            continue
        redirect = scalar(fm, "type") == "redirect" or bool(scalar(fm, "redirect"))
        if redirect:
            continue
        checked += 1
        slug = os.path.splitext(os.path.basename(f))[0]

        name = (scalar(fm, "name") or "").strip()
        living = (scalar(fm, "life_status") or "").strip().lower() == "living"

        attached = person_sources.get(slug, set())
        if not attached and not name.startswith("Unknown") and not living:
            no_coverage.append(slug)

        research_confidence = (scalar(fm, "research_confidence") or "").strip()
        if research_confidence == "confirmed" and not living:
            has_original = any(note_originality.get(st) == "original" for st in attached)
            if not has_original and len(attached) < 2:
                weak_confirmed.append(slug)

        for cell in walk_vitals_table(body):
            if not cell or set(cell) <= set("-: —"):
                continue
            if not wikilinks(cell):
                freetext_vitals.append((slug, cell[:70]))

    def emit(header, rows, fmt):
        print(header)
        for row in rows:
            print(f"  ~ {fmt(row)}")

    if no_coverage:
        emit(f"COVERAGE (advisory): {len(no_coverage)} person file(s) with zero attached sources:",
             no_coverage, lambda slug: slug)
    if weak_confirmed:
        emit(f"CONFIRMED-SUPPORT (advisory): {len(weak_confirmed)} `confirmed` person file(s) "
             "with no original or multi-source support:",
             weak_confirmed, lambda slug: slug)
    if freetext_vitals:
        emit(f"FREE-TEXT VITALS (advisory): {len(freetext_vitals)} Vital Information Source "
             "cell(s) with no wikilink:",
             freetext_vitals, lambda row: f"{row[0]}: {row[1]}")

    total = len(no_coverage) + len(weak_confirmed) + len(freetext_vitals)
    print(f"validate-source-coverage: ok ({checked} person files; {total} advisory)")


if __name__ == "__main__":
    main()
