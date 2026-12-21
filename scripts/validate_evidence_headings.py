#!/usr/bin/env python3
"""Read-only guard: canonical optional subheadings inside person Evidence.

`## Evidence` has four possible homes, in this relative order:

    Identification · Conflicting Evidence · Negative Findings · Open Questions

Empty homes are intentionally omitted. This guard therefore constrains only the
vocabulary and order of headings that are present; it does not require all four.
Prose placed directly under `## Evidence`, before the first subsection, is
reported as an advisory because older files legitimately carry that shape.
"""
import glob
import os
import re
import sys

import _vault
from _vault import read_md, scalar, split_frontmatter


CANONICAL = (
    "### Identification",
    "### Conflicting Evidence",
    "### Negative Findings",
    "### Open Questions",
)
CANONICAL_INDEX = {heading: i for i, heading in enumerate(CANONICAL)}
CANONICAL_CASEFOLD = {heading.casefold(): heading for heading in CANONICAL}
RETIRED_CASEFOLD = {"### data discrepancies": "### Conflicting Evidence"}

EVIDENCE = re.compile(r"^## Evidence[ \t]*$")
NEXT_H2 = re.compile(r"^## ")
H3 = re.compile(r"^### .+")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def suggestion(heading):
    folded = heading.casefold()
    return CANONICAL_CASEFOLD.get(folded) or RETIRED_CASEFOLD.get(folded)


def evidence_bounds(lines):
    """Yield `(start, end)` slices for each Evidence body, excluding its H2."""
    for i, line in enumerate(lines):
        if not EVIDENCE.match(line):
            continue
        end = len(lines)
        for j in range(i + 1, len(lines)):
            if NEXT_H2.match(lines[j]):
                end = j
                break
        yield i + 1, end


def has_direct_prose(lines, start, end):
    first_h3 = next((i for i in range(start, end) if H3.match(lines[i])), end)
    text = "\n".join(lines[start:first_h3])
    return bool(HTML_COMMENT.sub("", text).strip())


def main():
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors = []
    advisories = []
    checked = 0

    for path in sorted(files):
        text = read_md(path)
        fm, _body = split_frontmatter(text)
        if fm is None or (scalar(fm, "type") or "").strip() == "redirect":
            continue
        rel = os.path.relpath(path, root)
        lines = text.splitlines()

        for start, end in evidence_bounds(lines):
            checked += 1
            headings = []
            for i in range(start, end):
                heading = lines[i].rstrip()
                if not H3.match(heading):
                    continue
                line_no = i + 1
                headings.append((heading, line_no))
                if heading in CANONICAL_INDEX:
                    continue
                replacement = suggestion(heading)
                fix = f"; should be `{replacement}`" if replacement else ""
                errors.append(f"{rel}:{line_no}: unknown Evidence heading `{heading}`{fix}")

            legal = [(heading, line_no) for heading, line_no in headings
                     if heading in CANONICAL_INDEX]
            indices = [CANONICAL_INDEX[heading] for heading, _ in legal]
            if indices != sorted(indices):
                present = " → ".join(heading for heading, _ in legal)
                expected = " → ".join(sorted(
                    (heading for heading, _ in legal), key=CANONICAL_INDEX.get))
                errors.append(
                    f"{rel}:{legal[0][1]}: Evidence headings out of order: "
                    f"{present}; should be {expected}"
                )

            if has_direct_prose(lines, start, end):
                advisories.append(rel)

    if advisories:
        print(f"EVIDENCE-PROSE (advisory): {len(advisories)} person file(s) have "
              "prose directly under `## Evidence` before any subheading:")
        for rel in advisories[:10]:
            print(f"~ {rel}")
        if len(advisories) > 10:
            print(f"~ ... and {len(advisories) - 10} more")

    if errors:
        sys.stderr.write(
            f"validate-evidence-headings: {len(errors)} problem(s) across "
            f"{checked} person files with Evidence\n"
        )
        for error in errors:
            sys.stderr.write(f"- {error}\n")
        sys.exit(1)

    print(f"validate-evidence-headings: ok ({checked} person files with Evidence; "
          f"canonical optional subheadings; {len(advisories)} advisory)")


if __name__ == "__main__":
    main()
