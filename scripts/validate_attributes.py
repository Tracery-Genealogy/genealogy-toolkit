#!/usr/bin/env python3
"""Read-only guard: every person's optional `attributes:` tags are known slugs.

`attributes:` is the curated at-a-glance badge list the website renders as colored
pills beside a person (war service, public office, clergy, gentry, ...).
It is OPTIONAL: blank or absent is always fine. When present, every value must be
a slug defined in the site config's `[[tags]]` catalog (or the built-in default
catalog when none is configured).

Keep the *why* in the person's Biography / description; the tag is only the
glanceable summary. Reserve tags for facts already supported by the person's
sources — a badge is a claim like any other.

Exits non-zero (and lists every problem) if any person carries an unknown slug.
"""
import glob
import os
import re
import sys
import _vault
from _vault import read_md, scalar, split_frontmatter

ALLOWED = set(_vault.attributes_tag_slugs())


def attributes_values(fm):
    """The `attributes:` slugs in a frontmatter block — inline flow list, single
    scalar, or a `- item` block list. [] when the field is absent/empty."""
    # inline flow list:  attributes: [a, b]   (a trailing # comment is tolerated)
    m = re.search(r"^attributes:[ \t]*\[(.*?)\][ \t]*(?:#.*)?$", fm, re.MULTILINE)
    if m:
        return [v.strip().strip("\"'") for v in m.group(1).split(",") if v.strip()]
    # block list:
    #   attributes:
    #     - foo
    #     - bar
    m = re.search(r"^attributes:[ \t]*\n((?:[ \t]*-[ \t]*.+\n?)+)", fm, re.MULTILINE)
    if m:
        return [
            re.sub(r"^[ \t]*-[ \t]*", "", line).strip().strip("\"'")
            for line in m.group(1).splitlines()
            if line.strip().startswith("-")
        ]
    # single scalar on the same line:  attributes: foo
    v = scalar(fm, "attributes")
    if v and v not in ("[]", ""):
        return [v]
    return []


def main():
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors = []
    checked = 0
    flagged = 0
    for f in sorted(files):
        fm, _ = split_frontmatter(read_md(f))
        if fm is None or scalar(fm, "type") != "person":
            continue
        checked += 1
        vals = attributes_values(fm)
        if not vals:
            continue
        flagged += 1
        rel = os.path.relpath(f, root)
        for v in vals:
            if v not in ALLOWED:
                errors.append(
                    f"{rel}: attributes tag {v!r} is not in the catalog "
                    f"({'|'.join(sorted(ALLOWED))})"
                )

    if errors:
        sys.stderr.write(
            f"validate-attributes: {len(errors)} problem(s) across {checked} person files\n"
        )
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-attributes: ok ({checked} person files; {flagged} tagged)")


if __name__ == "__main__":
    main()
