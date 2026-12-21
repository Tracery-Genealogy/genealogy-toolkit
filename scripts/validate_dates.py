#!/usr/bin/env python3
"""Read-only guard: date fields follow the vault date grammar.

Checks `born`/`died` on person files, `date` on source notes, and `start`/`end`
on context notes. It also rejects YAML quote delimiters around qualified dates in
numbered `## Children` prose. Allowed frontmatter values:
  - empty
  - YYYY                       (year)
  - YYYY-MM                    (month + year)
  - YYYY-MM-DD                 (full exact date)
  - abt|bef|aft YYYY[-MM[-DD]] (qualified, quoted)
  - bet YYYY and YYYY          (range, quoted)
  - YYYYs                      (decade, e.g. 1930s; mainly oral-history `date`)

A short ALLOWLIST covers values intentionally kept in their original (e.g. dual-calendar)
form. Exits non-zero and lists every problem. Pair this with validate_branch_side.py in the
person-editing workflow.
"""
import glob
import os
import re
import sys
import _vault
from _vault import read_md, split_frontmatter

PATTERNS = [
    re.compile(r"^$"),
    re.compile(r"^\d{4}$"),
    re.compile(r"^\d{4}-(0[1-9]|1[0-2])$"),
    re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"),
    re.compile(r"^(abt|bef|aft) \d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?$"),
    re.compile(r"^bet \d{4} and \d{4}$"),
    re.compile(r"^\d{4}s$"),
]

# Values intentionally kept in non-standard form (dual-calendar / ambiguous-year).
ALLOWLIST: set[str] = set()

# "transcription" is the pre-2026-07 name for source notes; kept for any straggler.
KEYS_BY_TYPE = {"person": ("born", "died"), "source": ("date",), "transcription": ("date",),
                "context": ("start", "end")}

QUOTED_CHILD_DATE = re.compile(
    r'\b(?:b|bp|d)\.\s+"(?:'
    r'(?:abt|bef|aft) \d{4}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?'
    r'|bet \d{4} and \d{4}'
    r'|\d{4}s'
    r')"'
)


def main():
    root = str(_vault.VAULT)
    errors = []
    checked = 0
    for f in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
        if os.sep + "templates" + os.sep in f:
            continue  # template placeholders carry literal YYYY-MM-DD
        text = read_md(f)
        fm, body = split_frontmatter(text)
        if fm is None:
            continue
        ftype = _vault.scalar(fm, "type") or ""
        keys = KEYS_BY_TYPE.get(ftype)
        if not keys:
            continue
        rel = os.path.relpath(f, root)
        for key in keys:
            val = _vault.scalar(fm, key)
            if val is None:
                continue
            checked += 1
            val = val.strip()
            if val in ALLOWLIST:
                continue
            if not any(p.match(val) for p in PATTERNS):
                errors.append(f"{rel}: {key} {val!r} does not match the date grammar")

        if ftype == "person":
            in_children = False
            body_start = text.find(body)
            base_line = text[:body_start].count("\n") if body_start >= 0 else 0
            for body_line, line in enumerate(body.splitlines(), 1):
                if line.startswith("## "):
                    in_children = line.strip() == "## Children"
                    continue
                if not in_children or not re.match(r"^\d+\. ", line):
                    continue
                match = QUOTED_CHILD_DATE.search(line)
                if match:
                    errors.append(
                        f"{rel}:{base_line + body_line}: qualified date {match.group(0)!r} "
                        "uses YAML quote delimiters in Children prose"
                    )

    if errors:
        sys.stderr.write(f"validate-dates: {len(errors)} problem(s) across {checked} date field(s)\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-dates: ok ({checked} date fields; all match the grammar)")


if __name__ == "__main__":
    main()
