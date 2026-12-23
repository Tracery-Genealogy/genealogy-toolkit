#!/usr/bin/env python3
"""Read-only guard: every person file's `research_status` is one of the research stages.

  research_status  unworked | extended | enriched | exhausted | audited | distilled | problem

It records the last research stage completed (guidance/research.md), and the tree
site's research ring (site/research-ring) matches it as a literal string, so an
invented spelling shows as unworked and then spreads by imitation. A `type: redirect`
file carries no status and is skipped.
"""
import glob
import os
import sys

import _vault
from _vault import read_md, scalar, split_frontmatter

STAGES = ("unworked", "extended", "enriched", "exhausted", "audited", "distilled", "problem")


def main():
    root = str(_vault.PEOPLE)
    errors, checked = [], 0
    for f in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
        fm, _ = split_frontmatter(read_md(f))
        if fm is None or (scalar(fm, "type") or "").strip() == "redirect":
            continue
        checked += 1
        v = (scalar(fm, "research_status") or "").strip()
        if v not in STAGES:
            got = f" (got {v!r})" if v else ""
            hint = "" if v else "; a page research hasn't touched is `unworked`"
            errors.append(f"{os.path.relpath(f, root)}: research_status must be one of {'|'.join(STAGES)}{got}{hint}")
    if errors:
        sys.stderr.write(f"validate-research-status: {len(errors)} problem(s) across {checked} person files\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-research-status: ok ({checked} person files)")


if __name__ == "__main__":
    main()
