#!/usr/bin/env python3
"""Read-only guard: every note's frontmatter is valid, readable YAML.

Nothing else in the toolchain checks this, and the two halves of the toolchain
fail differently, so a malformed block stays invisible while it loses data:

  - The guards read frontmatter with regexes (`_vault.scalar`, `field_links`,
    `block_mapping`). A regex does not care whether the block is valid YAML, so
    every other guard reads a broken file happily and reports PASS.
  - The site parses it for real (python-frontmatter -> PyYAML), and `_safe_load`
    catches the error and falls back to its own flat `key: value` regex. Block
    fields (`people:`, `ids:`) collapse, so the page silently renders a SUBSET
    of the note and no guard contradicts it.

That combination is the danger: a sweep does not merely stay quiet about a
broken note, it affirmatively certifies a state the published page does not
match. For example, an unescaped nickname inside a double-quoted `citation:`
("Avery "Abby" Example ...") breaks the whole block: the site drops `people:`
links while `validate_source_coverage.py` still reports those people sourced.

Rules (all errors):
  R1  The frontmatter block must parse as YAML. This uses the same parser the
      site does, so "passes this guard" means exactly "the site can read it" —
      the guard cannot disagree with what gets published.
  R2  It must parse to a MAPPING, not a bare scalar or list. `- one\\n- two`
      is valid YAML but gives every downstream `fm.get(...)` an object with no
      keys, which reads as a note with no fields rather than a broken one.
  R3  No control characters in any key or value. These come from YAML escapes
      inside double-quoted scalars, where one stray backslash silently eats the
      next character: `name: "...Example\\Example"` -> `\\E` is invalid YAML
      for U+0085, so the block parses CLEANLY and publishes a control character
      mid-name. Tabs and newlines are allowed (block scalars need them).

Scans every .md file under the vault root; files with no leading `---` block are
skipped. Exits non-zero listing every file, line and reason. No changes made.
"""
import glob
import os
import sys

import yaml

import _vault
from _vault import read_md, split_frontmatter

# Control characters that must never reach a value: C0 minus tab/newline, DEL,
# and the C1 block (U+0080-U+009F) that YAML's \\N, \\_, \\L, \\P escapes produce.
_BAD_CHARS = (
    {chr(c) for c in range(0x00, 0x20)} - {"\t", "\n"}
    | {chr(0x7F)}
    | {chr(c) for c in range(0x80, 0xA0)}
)


def _control_hits(value, path=""):
    """(key_path, codepoint) for every control character in a parsed value."""
    hits = []
    if isinstance(value, str):
        for ch in value:
            if ch in _BAD_CHARS:
                hits.append((path or "(value)", "U+%04X" % ord(ch)))
                break          # one report per value is enough to act on
    elif isinstance(value, dict):
        for k, v in value.items():
            key = str(k)
            hits += _control_hits(key, f"{path}.{key}" if path else key)
            hits += _control_hits(v, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            hits += _control_hits(v, f"{path}[{i}]")
    return hits


def main():
    root = str(_vault.VAULT)
    files = sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True))
    errors = []
    with_fm = 0

    for f in files:
        rel = os.path.relpath(f, root)
        fm, _body = split_frontmatter(read_md(f))
        if fm is None:
            continue
        with_fm += 1

        # R1 — parses at all.
        try:
            data = yaml.safe_load(fm)
        except yaml.YAMLError as exc:
            # problem_mark is 0-based within the block, which starts on file
            # line 2 (line 1 is the opening `---`).
            mark = getattr(exc, "problem_mark", None)
            where = f"{rel}:{mark.line + 2}" if mark else rel
            problem = getattr(exc, "problem", None) or str(exc).splitlines()[0]
            context = getattr(exc, "context", None)
            detail = f"{context}, {problem}" if context else problem
            errors.append(f"{where}: frontmatter is not valid YAML ({detail})")
            continue
        except (ValueError, TypeError, OverflowError) as exc:
            # YAML reads an unquoted 1999-02-30 as a date and fails building it.
            errors.append(f"{rel}: frontmatter holds a value YAML can't build ({exc}); "
                          f"an impossible date is the usual cause")
            continue

        # R2 — parses to a mapping. Empty frontmatter (None) is fine.
        if data is not None and not isinstance(data, dict):
            errors.append(f"{rel}:2: frontmatter parsed to "
                          f"{type(data).__name__}, not a mapping of fields")
            continue

        # R3 — no control characters.
        for key_path, code in _control_hits(data or {}):
            errors.append(f"{rel}: control character {code} in `{key_path}` "
                          f"(check for a stray backslash in a quoted value)")

    if errors:
        sys.stderr.write(f"validate-frontmatter: {len(errors)} problem(s)\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-frontmatter: ok ({len(files)} md files; "
          f"{with_fm} with frontmatter; all valid YAML)")


if __name__ == "__main__":
    main()
