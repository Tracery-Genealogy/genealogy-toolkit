#!/usr/bin/env python3
"""Read-only guard: wikilinks that lead nowhere (advisory).

A wikilink in a published note (person, source, context or hypothesis) must name a
note or a file the vault has. One that names nothing publishes as plain text: a
citation loses its number and its source, a mention loses its link. The usual
causes are a typo, a renamed note, or a source cited before its note was written.

Checked: every [[link]] in the body of a note under People/, Source_Notes/,
Context/ and Hypotheses/, tables included. Not checked: frontmatter (parent and
`people:` links have their own guards, and a parent link may name an ancestor with
no file yet), HTML comments and code, where examples live.

Advisory: it never fails the sweep. Fix the link, write the missing note, or
alias the text out of link form.
"""
import os
import re
import sys

import _vault
from _vault import read_md, split_frontmatter

DIRS = ("People", "Source_Notes", "Context", "Hypotheses")
LINK = re.compile(r"\[\[([^\]|#]+?)\\?(?:#[^\]|]*)?(?:\\?\|[^\]]*)?\]\]")
SKIP = re.compile(r"<!--.*?-->|```.*?```|`[^`\n]*`", re.S)


def main():
    root = _vault.VAULT
    known = set()
    for path in root.rglob("*"):
        if ".git" not in path.parts:
            known.update((path.stem, path.name))
    findings, checked = [], 0
    for d in DIRS:
        for path in sorted((root / d).rglob("*.md")) if (root / d).is_dir() else []:
            checked += 1
            _fm, body = split_frontmatter(read_md(str(path)))
            body = SKIP.sub(" ", body or "")
            seen = set()
            for m in LINK.finditer(body):
                target = m.group(1).strip()
                name = os.path.basename(target)
                if target in seen or target in known or name in known:
                    continue
                seen.add(target)
                findings.append(f"{path.relative_to(root)}: [[{target}]] links to no note")
    extra = f", {len(findings)} advisory" if findings else ""
    print(f"validate-links: ok ({checked} notes{extra})")
    for f in findings:
        print(f"  ~ {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
