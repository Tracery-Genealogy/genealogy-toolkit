#!/usr/bin/env python3
"""Read-only guard: a bare source citation never carries whitespace in front of it.

The site renders a BARE, unaliased wikilink to a source note as a numbered
superscript (`<sup class="cite-ref">`, see site/vault.py Citations). A space in
front of it is ordinary markdown and survives the renderer, so the number floats
away from the claim it marks:

    …a scar as his identifying mark [[X]].              ->  "mark 2."
    …the Scotch-Irish migration. [[X]]                ->  "migration. 1"
    …*County History* (1846) [[X]] — and are well     ->  "(1846) 1 — and"

The citation must hug whatever it follows. Where sentence punctuation follows the
citation the punctuation moves in FRONT of it, because the marker belongs after
the punctuation closing the clause; otherwise the whitespace is simply deleted.
Separators inside a run go too, so a multi-source run publishes as one cluster
(the stylesheet comma-separates it — see .cite-run in style.css):

    …his identifying mark [[X]].   ->  …his identifying mark.[[X]]   "mark.2"
    …the migration. [[X]]          ->  …the migration.[[X]]          "migration.1"
    …two panels [[A]], [[B]].      ->  …two panels.[[A]][[B]]        "panels.3,5"

A run may be soft-wrapped across lines; it is still one run, and it joins onto the
claim's line when repaired.

A run may also MIX link kinds — a person link, then citations; citations, then an
aliased source named as prose. The citations are judged wherever they sit: the run
is split into tokens and every maximal contiguous subrun of bare source links is
checked on the gap in front of it (`(see [[Person]], [[Source]])` has a flaggable
gap between the person link and the citation). Judging only all-citation runs
would let one narrative link hide every citation that follows it.

The rule holds in `## Children` too. It once did not: that section rendered without
a citation registry, so a bare source link published as a named hyperlink and
closing the gap would have run the link text into the prose. It now renders
superscripts like the rest of the body (build_person_children_html threads the
page's registry).

Shapes deliberately NOT flagged, each a judgement already made. The guard must not
reopen them:

  * The citation OPENS its line or list item, where the whitespace belongs to the
    `-`/`1.`/`>` marker and deleting it would break the block.
  * The anchor is not a word, a closing delimiter, or sentence punctuation. A dash,
    an arrow or a slash takes the citation as its object, so closing the gap
    publishes "Commons —.1", "image saved →1", "Evidence /1". Nearly all of
    these are image-caption credits.
  * The whitespace holds a paragraph break, where the citation starts a new block.

Only . , ; : ! ? count as punctuation the citation may hug; ) ] " and dashes never.

Frontmatter, table rows, HTML comments and code spans are masked out (shared
`_vault.prose_masked_spans`): table cells reach the reader by a different path
(vault.py folds the Source column into the value), and comments carry editor
guidance that cites by example.

Aliased links are ignored throughout. `[[X|the 1900 census note]]` renders as an
ordinary hyperlink, not a superscript, so a space in front of it is correct prose
— and per guidance/conventions.md (Citing) an alias is how a source is
named in narrative.

Exits non-zero listing every file, line and offending span.
"""
import glob
import os
import re
import sys

import _vault
from _vault import in_masked_span, prose_masked_spans, read_md

# Any wikilink, aliased or not. The run must be scanned in this wide form:
# matching only bare source links would let an aliased or person link inside a
# run swallow the citations behind it — `…[[Person]], [[Source]]` never matched
# the old bare-only RUN, so the space before [[Source]] was invisible to the
# guard. Instead: match the whole mixed run, split it into tokens, and judge
# every maximal contiguous subrun of bare source links on the gap in FRONT of
# it. The gap, not the citation, is the anchor point — the char before the gap
# is what the ANCHOR allowlist judges.
ANY = r"\[\[[^\]\n]+?\]\]"
# links in one run may be separated by spaces, a , or ; and at most ONE
# newline — a stack soft-wrapped across lines is still a single run
BETWEEN = r"[ \t]*[,;]?[ \t]*\n?[ \t]*"
RUN = re.compile(ANY + r"(?:" + BETWEEN + ANY + r")*")
TOKEN = re.compile(ANY)
# a separator may sit before either kind of follower link
ANY_LINK = re.compile(r"\A[ \t]*(?:\n[ \t]*)?\[\[([^\]\n]+?)\]\]")
# the citation may hug a word, a closing delimiter, or sentence punctuation, and
# nothing else — an allowlist, because what must be excluded is open-ended
ANCHOR = re.compile(r"[\w*_)\]\"'”’%}.,;:!?]", re.U)
PUNCT = ".,;:!?"


def main():
    root = str(_vault.VAULT)
    stems = {
        os.path.splitext(os.path.basename(p))[0]
        for p in glob.glob(os.path.join(str(_vault.SOURCE_NOTES), "**", "*.md"), recursive=True)
    }

    files = []
    for sub in ("People", "Hypotheses", "Context"):
        files += glob.glob(os.path.join(root, sub, "**", "*.md"), recursive=True)

    def bare_source(tok: str) -> bool:
        inner = tok[2:-2]
        return "|" not in inner and inner.strip() in stems

    hits = []
    for f in sorted(files):
        text = read_md(f)
        blocked = prose_masked_spans(text)
        for m in RUN.finditer(text):
            toks = [(m.start() + t.start(), t.group(0))
                    for t in TOKEN.finditer(m.group(0))]
            i = 0
            while i < len(toks):
                if not bare_source(toks[i][1]):
                    i += 1
                    continue
                j = i  # maximal contiguous subrun of bare source links
                while j + 1 < len(toks) and bare_source(toks[j + 1][1]):
                    j += 1
                sub_start, sub_end = toks[i][0], toks[j][0] + len(toks[j][1])
                # the gap in front of the subrun: separators/whitespace back to
                # the previous link, or the run's own leading whitespace
                gap_start = m.start() if i == 0 else toks[i - 1][0] + len(toks[i - 1][1])
                if i == 0:
                    while gap_start > 0 and text[gap_start - 1] in " \t\n":
                        gap_start -= 1
                gap = text[gap_start:sub_start]
                i = j + 1
                if not re.search(r"\s", gap):
                    continue  # the citation already hugs; nothing to fix
                if in_masked_span(blocked, gap_start):
                    continue
                before = text[:gap_start]
                line_start = before.rfind("\n") + 1
                if not re.search(r"\w", before[line_start:]):
                    continue  # the citation opens the line; the space is structural
                if not before or not ANCHOR.match(before[-1]):
                    continue  # a dash, arrow or slash takes the citation as its object
                if gap.count("\n") > 1:
                    continue  # a paragraph break, not a soft wrap

                nxt_ch = text[sub_end:sub_end + 1]
                follower = ANY_LINK.match(text[sub_end + 1:]) if nxt_ch in PUNCT else None
                separator = bool(follower and re.split(r"\\?\|", follower.group(1))[0].strip() in stems)
                if nxt_ch in PUNCT and not separator:
                    fix = f"move the '{nxt_ch}' in front of it"
                else:
                    fix = "delete the space"

                heads = re.findall(r"^##+ (.+)$", before, re.M)
                section = heads[-1].strip() if heads else "(no heading)"
                line = text.count("\n", 0, gap_start) + 1
                shown = re.sub(r"\s+", " ", text[gap_start:sub_end] + nxt_ch)
                hits.append(
                    f"{os.path.relpath(f, root)}:{line}: ## {section}: '{shown}' — {fix}"
                )

    if hits:
        sys.stderr.write(
            f"validate-citation-spacing: {len(hits)} citation(s) with whitespace in front\n"
        )
        for h in hits:
            sys.stderr.write(f"- {h}\n")
        sys.stderr.write(
            "  A citation must hug what it follows. Where punctuation follows the\n"
            "  citation, move that punctuation in front of it (\"mark [[X]].\" becomes\n"
            "  \"mark.[[X]]\", publishing \"mark.2\"); otherwise just close the gap.\n"
            "  See guidance/conventions.md (Citing).\n"
        )
        sys.exit(1)
    print(f"validate-citation-spacing: ok ({len(files)} notes)")


if __name__ == "__main__":
    main()
