#!/usr/bin/env python3
"""Read-only report: derivative sources still cited beside an original.

A derivative source is a finding aid, not proof (One note per record, guidance/conventions.md). When an
original turns up later for the same claim, the derivative's citation should
come off that claim -- otherwise the page keeps footnoting a community tree for
a date a parish register already carries, and the reader cannot tell which one
is doing the work.

This is a REPORT, not a guard, and it is deliberately not in run-guards.sh. The
reason is that the check cannot be decided by machine. Roughly a third of the
mixed clusters in a mature vault are correct as they stand, because the
derivative supplies a detail the original does not:

  * a gravestone gives dates but never names parents, so a Father/Mother row
    cited to a headstone legitimately keeps its tree
  * a record proves a marriage happened; the wedding DAY is often tree-only
  * a cell that names its own source in prose ("FS gives 1900", "the exact day
    is tree-derived") breaks if the citation behind it is removed

So the output is a worklist for a human, not a pass/fail. Each row prints the
claim and what every cited source actually says, which is enough to decide
without opening the files.

Usage:
    report_derivative_citations.py [--tree-only] [--out FILE]

    --tree-only   restrict to compiled online trees and index snippets, the
                  weakest tier, rather than every derivative
"""
import argparse
import collections
import glob
import os
import re
import sys

import _vault
from _vault import read_md, scalar, split_frontmatter

# Compiled online trees and bare index snippets: the weakest derivative tier.
TREEISH = re.compile(
    r"(_tree_undated|_fs_tree|_FS_tree|myheritage|billiongraves|_ancestry_tree)", re.I)

BARE = re.compile(r"\[\[([^\]|\\]+?)\]\]")
# One CLAIM's citations: bare links run together, or joined by "; " in a table
# Source cell. An aliased link is a narrative mention, not a citation, so the
# character class excludes "|" and those never match.
CLUSTER = re.compile(r"(?:\[\[[^\]|\\]+?\]\])(?:\s*[;,]?\s*\[\[[^\]|\\]+?\]\])*")


def drop_discrepancies(body):
    """Blank out `### Conflicting Evidence` sections.

    Those tables document REJECTED and conflicting readings on purpose, so a
    derivative cited there is the point, not a defect. validate_citations.py
    skips them for the same reason.
    """
    out, skip = [], None
    for line in body.split("\n"):
        m = re.match(r"^(#+)\s*(.*?)\s*$", line)
        if m:
            level = len(m.group(1))
            if skip is not None and level <= skip:
                skip = None
            if skip is None and m.group(2).strip().lower() == "conflicting evidence":
                skip = level
                out.append(None)
                continue
        out.append(None if skip is not None else line)
    return out


def index_sources(vault):
    """stem -> {originality, document_type, citation} for every source note."""
    index = {}
    for path in glob.glob(os.path.join(vault, "Source_Notes", "**", "*.md"),
                          recursive=True):
        fm, _ = split_frontmatter(read_md(path))
        if fm is None:
            continue
        index[os.path.splitext(os.path.basename(path))[0]] = {
            "originality": scalar(fm, "originality") or "",
            "document_type": scalar(fm, "document_type") or "",
            "citation": scalar(fm, "citation") or "",
        }
    return index


def find_mixed(vault, sources, tree_only):
    """Citation clusters mixing a derivative with an original on one claim."""
    rows = []
    for path in sorted(glob.glob(os.path.join(vault, "People", "**", "*.md"),
                                 recursive=True)):
        text = read_md(path)
        fm, body = split_frontmatter(text)
        if fm is None:
            continue
        # line number of the body's first line, so reported lines match the file
        offset = text[:text.index(body)].count("\n") if body in text else 0
        section = ""
        for i, line in enumerate(drop_discrepancies(body)):
            if line is None:
                continue
            heading = re.match(r"^#+\s*(.*?)\s*$", line)
            if heading:
                section = heading.group(1)
                continue
            for match in CLUSTER.finditer(line):
                stems = [s.strip() for s in BARE.findall(match.group(0))
                         if s.strip() in sources]
                weak = [s for s in stems
                        if sources[s]["originality"] == "derivative"
                        and (TREEISH.search(s) or not tree_only)]
                strong = [s for s in stems
                          if sources[s]["originality"] == "original"]
                if weak and strong:
                    rows.append({
                        "file": os.path.relpath(path, vault),
                        "line": offset + i + 1,
                        "section": section,
                        "text": line.strip(),
                        "weak": weak,
                        "stems": stems,
                    })
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tree-only", action="store_true",
                    help="only compiled trees and index snippets")
    ap.add_argument("--out", help="write the full worklist here (markdown)")
    args = ap.parse_args()

    vault = _vault.find_vault()
    sources = index_sources(vault)
    rows = find_mixed(vault, sources, args.tree_only)

    scope = "tree/index" if args.tree_only else "derivative"
    print(f"report-derivative-citations: {len(rows)} {scope} citation(s) sitting "
          f"beside an original, across {len({r['file'] for r in rows})} person files")
    if rows:
        print("\nby section:")
        for sec, n in collections.Counter(r["section"] for r in rows).most_common():
            print(f"  {n:5d}  {sec or '(top of file)'}")
        print("\nNot all of these are wrong -- see this script's docstring. Confirm "
              "the derivative carries nothing the original already does before "
              "removing it.")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(f"# Derivative citations beside an original ({len(rows)})\n")
            current = None
            for n, r in enumerate(rows, 1):
                if r["file"] != current:
                    current = r["file"]
                    fh.write(f"\n\n## {current}\n")
                fh.write(f"\n### [{n}] {r['section']}  (line {r['line']})\n")
                fh.write(f"```\n{r['text']}\n```\n")
                for stem in r["stems"]:
                    info = sources[stem]
                    mark = "WEAK" if stem in r["weak"] else info["originality"][:4].upper()
                    fh.write(f"- **{mark}** `{stem}` [{info['document_type']}] — "
                             f"{info['citation'][:210]}\n")
        print(f"\nworklist written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
