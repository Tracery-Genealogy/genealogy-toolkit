#!/usr/bin/env python3
"""Read-only guard: no unresolved git conflict markers anywhere in the vault.

A `git stash pop` / merge / rebase conflict leaves marker lines
(`<<<<<<<`, `=======`, `>>>>>>>`) in the file. Inside frontmatter these are
invisible to the enum/relationship guards (the fields around them still parse), so
markers can slip through a sweep and get committed and PUBLISHED as corruption.
This guard catches them directly. Scans every .md file under the vault root.

Exits non-zero listing every file and line.
"""
import glob
import os
import re
import sys
import _vault
from _vault import read_md

# Real git markers are exactly seven marker characters at line start, followed by
# a space (<<<<<<< / >>>>>>>) or end-of-line (=======). This avoids matching a
# markdown `=======` heading underline only when it carries trailing text, so keep
# the `=======` match anchored to a bare line.
MARKER = re.compile(r"^(?:<<<<<<< |>>>>>>> |=======$)", re.M)


def main():
    root = str(_vault.VAULT)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    hits = []
    for f in sorted(files):
        text = read_md(f)
        for m in MARKER.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{os.path.relpath(f, root)}:{line}: {text[m.start():m.start()+24].splitlines()[0]}")

    if hits:
        sys.stderr.write(f"validate-no-conflict-markers: {len(hits)} conflict marker(s)\n")
        for h in hits:
            sys.stderr.write(f"- {h}\n")
        sys.exit(1)
    print(f"validate-no-conflict-markers: ok ({len(files)} md files; no conflict markers)")


if __name__ == "__main__":
    main()
