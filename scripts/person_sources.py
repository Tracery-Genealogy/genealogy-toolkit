#!/usr/bin/env python3
"""Discovery helper: every source note attached to a person (vault's source-model
spec, S2 and S6).

Under the new model people never list their sources — a source note's `people:`
frontmatter is the only person<->source link, so there is no on-person place to
look. This is the agent-facing equivalent of the site's derived person page:
before working on any person, run this to see what's already attached
(`AGENT-INSTRUCTIONS.md` makes it the opening move).

Usage:
    person_sources.py <slug>

Prints one line per source note whose `people:` names the slug, sorted by date
(undated last), each: grade, document_type, date, stem, and a truncated citation.
Then "Also stated on": every other person, context or hypothesis note that links the
person, with the field or section it sits in (the mother's `## Children`, a spouse's
Vital Information row, a child's `mother:`), so a changed fact reaches every copy.
Exits 1 (with a message on stderr) if the slug resolves to no person file, so a
typo doesn't silently print an empty, technically-successful list.
"""
import glob
import re
import os
import sys
import _vault
from _vault import field_links, read_md, scalar, split_frontmatter


def person_exists(slug):
    root = str(_vault.PEOPLE)
    return any(os.path.splitext(os.path.basename(f))[0] == slug
               for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True))


def main():
    if len(sys.argv) != 2:
        sys.stderr.write("usage: person_sources.py <slug>\n")
        sys.exit(2)
    slug = sys.argv[1]

    if not person_exists(slug):
        sys.stderr.write(f"person_sources: no person file with stem {slug!r}\n")
        sys.exit(1)

    root = str(_vault.SOURCE_NOTES)
    rows = []
    for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
        fm, body = split_frontmatter(read_md(f))
        if fm is None:
            continue
        if slug not in field_links(fm, "people"):
            continue
        stem = os.path.splitext(os.path.basename(f))[0]
        grade = _vault.source_grade(fm, body)
        doc_type = (scalar(fm, "document_type") or "").strip()
        date = (scalar(fm, "date") or "").strip()
        citation = (scalar(fm, "citation") or "").strip()
        rows.append((date, grade, doc_type, stem, citation))

    if not rows:
        print(f"{slug}: no attached sources")
    else:
        rows.sort(key=lambda r: (r[0] == "", r[0]))
        print(f"{slug}: {len(rows)} attached source(s)")
        for date, grade, doc_type, stem, citation in rows:
            cite = citation[:80] + ("..." if len(citation) > 80 else "")
            print(f"  {grade}  {doc_type or '?':<13} {date or '—':<12} {stem:<45} {cite}")

    stated = stated_on(slug)
    if stated:
        print(f"\nAlso stated on ({len(stated)}): pages that say something about {slug}, "
              "to update when a fact about them changes")
        for rel, where in stated:
            print(f"  {rel}: {', '.join(where)}")


def stated_on(slug):
    """Every person, context and hypothesis note other than the person's own that links
    them, with where: the frontmatter field, or the body section (and the Vital
    Information row) the link sits in."""
    link = re.compile(r"\[\[" + re.escape(slug) + r"(?:\]\]|\\?\|)")
    out = []
    for folder in (_vault.PEOPLE, _vault.VAULT / "Context", _vault.VAULT / "Hypotheses"):
        for f in sorted(glob.glob(os.path.join(str(folder), "**", "*.md"), recursive=True)):
            if os.path.splitext(os.path.basename(f))[0] == slug:
                continue
            text = read_md(f)
            if not link.search(text):
                continue
            fm, body = split_frontmatter(text)
            where = [f"{key}:" for key in re.findall(r"(?m)^([a-z_]+):", fm or "")
                     if slug in field_links(fm, key)]
            section = ""
            for line in (body or "").splitlines():
                if line.startswith("## "):
                    section = line[3:].strip()
                if link.search(line):
                    row = re.match(r"^\|\s*([^|]+?)\s*\|", line)
                    label = f"{section} ({row.group(1)} row)" if row and section == "Vital Information" else section
                    if label and label not in where:
                        where.append(label)
            out.append((os.path.relpath(f, str(_vault.VAULT)), where or ["body"]))
    return out

if __name__ == "__main__":
    main()
