#!/usr/bin/env python3
"""Read-only guard: markdown table hygiene in person files (advisory).

A single check, and a deliberately soft one. An aliased wikilink written the
Obsidian way inside a table cell, `[[stem|label]]`, carries a `|` that a markdown
table reads as a column boundary unless it is escaped, `[[stem\\|label]]`. The
PUBLISHED SITE is immune: `site/vault.py`'s `_wikify` rewrites every wikilink to
a plain markdown link before the table is ever parsed, so both forms render the
same. But the two consumers that see the raw text do not:

  - Obsidian's editor splits the cell, so the row grows a spurious column and the
    table looks broken while someone is working in it;
  - any raw-text guard that walks the table (e.g. validate_source_coverage's
    Vitals parser) miscounts the cell.

So this is an editing-surface/tooling concern, not a data-integrity one, and it
is ADVISORY: it never fails the sweep. It exists so the unescaped form is visible
and gets tidied, not to block anyone. The fix is always the same and lossless:
escape the pipe. `_vault.split_table_row` is the shared splitter that tolerates
either form, so the guard and the parser agree on where cells begin.

Exit status is always 0 (advisory). Run from anywhere; vault discovery is
`_vault`'s own.
"""
import glob
import os
import sys
import _vault
from _vault import read_md, unescaped_table_pipes


def main():
    people_root = str(_vault.PEOPLE)
    findings = []  # (slug, line_no, row_excerpt)
    checked = 0
    for f in sorted(glob.glob(os.path.join(people_root, "**", "*.md"), recursive=True)):
        checked += 1
        slug = os.path.splitext(os.path.basename(f))[0]
        for i, line in enumerate(read_md(f).splitlines(), 1):
            if unescaped_table_pipes(line):
                findings.append((slug, i, line.strip()[:90]))

    if findings:
        print(f"TABLE PIPES (advisory): {len(findings)} table cell(s) with an "
              "unescaped `|` inside a wikilink (escape as `[[stem\\|label]]`):")
        for slug, line_no, row in findings:
            print(f"  ~ {slug}:{line_no}: {row}")

    print(f"validate-person-tables: ok ({checked} person files; {len(findings)} advisory)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
