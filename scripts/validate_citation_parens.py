#!/usr/bin/env python3
"""Read-only guard: no literal parens or brackets wrapped around a bare
source-note citation, and no `[[[` anywhere in prose.

The site turns a BARE, unaliased wikilink to a source note into a numbered
superscript (`<sup class="cite-ref">`, see site/vault.py Citations). Parentheses
around it are ordinary markdown text and pass straight through the renderer, so
`([[Example_census_1910]])` publishes as "(11)" — which reads as a figure number
or a typo rather than a footnote marker. The fix is always to drop the two
parens; the superscript is already visually set apart and needs no delimiter.

Square brackets share the rationale and add a failure mode of their own: the
renderer's wikilink regex allows `[` inside a stem, so `[[[X]]]` is parsed as a
link to the stem `[X`, which resolves to nothing and publishes as literal text
("[X the display form]") — the citation loses its superscript AND its row in
the reference list. That mis-parse happens for ANY wikilink, aliased or not,
person or source, so on top of the bracket twin of the paren check, a literal
`[[[` anywhere in prose is always an error.

Scope is a paren pair holding NOTHING BUT citations -- one, or several with only
separators between them. Both are errors and both are repaired by deleting the
parens; a multi-citation group also loses its separators, so the superscripts
publish as one cluster hugging the punctuation that closes the clause:

    …between their two panels ([[A]], [[B]]).  ->  …between their two panels.[[A]][[B]]

publishing "panels.35". Where no punctuation closes the clause the citations
attach straight onto the last word ("…for the era[[A]][[B]][[C]] — Moderate").

One shape is left alone on purpose, because there the parens are doing real work
and the repair is a judgement call rather than a deletion:

    ([[Jordan_Example_naturalization_1866]], upgraded from the stub)  + prose

Only unaliased links count. `[[X|the c.1920 family photo]]` renders as an ordinary
hyperlink, not a superscript, so parens around it may be perfectly good prose —
and per guidance/conventions.md (Citing) an alias is the correct way to
name a source as part of the narrative.

Frontmatter, HTML comments and code spans are masked out: comments carry editor
guidance that may cite by way of example. Table rows are prose masking's blind spot
(it skips lines starting with `|`), so they get their own pass: a wrapped citation
in a cell (`1850 ([[A]])`, the shape the Conflicting Evidence table used to teach)
publishes as "(11)" just the same.

Exits non-zero listing every file, line and offending span.
"""
import glob
import os
import re
import sys

import _vault
from _vault import in_masked_span, prose_masked_spans, read_md

# A paren pair holding only unaliased wikilinks, separated by nothing but
# whitespace and an optional , or ; -- one citation or a whole list. The
# bracket twin needs no lookarounds: its opening `\[` plus LINK's own `\[\[`
# demands three brackets in a row (or `[ [[X]]`), which a legitimate hugging
# run like `[[A]][[B]]` never produces.
LINK = r"\[\[[^\]|\n]+?\]\]"
BETWEEN = r"(?:[ \t]*[,;]?[ \t]*\n?[ \t]*" + LINK + r")*"
WRAPPED = re.compile(r"\((" + LINK + BETWEEN + r")\)")
BRACKETED = re.compile(r"\[[ \t]*(" + LINK + BETWEEN + r")[ \t]*\]")
TRIPLE = re.compile(r"\[\[\[")
STEM = re.compile(r"\[\[([^\]|\n]+?)\]\]")


def main():
    root = str(_vault.VAULT)
    stems = {
        os.path.splitext(os.path.basename(p))[0]
        for p in glob.glob(os.path.join(str(_vault.SOURCE_NOTES), "**", "*.md"), recursive=True)
    }

    files = []
    for sub in ("People", "Hypotheses", "Context"):
        files += glob.glob(os.path.join(root, sub, "**", "*.md"), recursive=True)

    hits = []
    for f in sorted(files):
        text = read_md(f)
        if "([[" not in text and "[[[" not in text and "[ [[" not in text:
            continue
        blocked = prose_masked_spans(text)
        # Prose masking hides table rows, but a cell renders a wrapped citation the
        # same way; unmask them for this guard alone.
        blocked = [(a, b) for a, b in blocked if not text[a:b].lstrip().startswith("|")]
        seen = set()
        for wrapper in (WRAPPED, BRACKETED):
            for m in wrapper.finditer(text):
                links = STEM.findall(m.group(1))
                if not links or not all(l.strip() in stems for l in links):
                    continue  # a person, context or topic link — wrapping may be correct prose
                if in_masked_span(blocked, m.start()):
                    continue
                seen.add(m.start())
                line = text.count("\n", 0, m.start()) + 1
                shown = re.sub(r"\s+", " ", m.group(0))
                hits.append(f"{os.path.relpath(f, root)}:{line}: {shown}")
        for m in TRIPLE.finditer(text):
            # `[[[Anything]]]` breaks the renderer no matter what the link is;
            # skip starts a BRACKETED hit already reported.
            if m.start() in seen or in_masked_span(blocked, m.start()):
                continue
            line = text.count("\n", 0, m.start()) + 1
            shown = re.sub(r"\s+", " ", text[m.start():m.start() + 60])
            hits.append(f"{os.path.relpath(f, root)}:{line}: broken '[[[' — {shown}…")

    if hits:
        sys.stderr.write(
            f"validate-citation-parens: {len(hits)} citation(s) wrapped in literal "
            "parens/brackets\n"
        )
        for h in hits:
            sys.stderr.write(f"- {h}\n")
        sys.stderr.write(
            "  Drop the parens/brackets, and any separators between citations, and\n"
            "  attach the run after the punctuation closing the clause: the superscripts\n"
            "  are their own marker. If the wrapper holds prose or aliased links too,\n"
            "  rephrase instead — a `[[[` always breaks the renderer either way.\n"
        )
        sys.exit(1)
    print(f"validate-citation-parens: ok ({len(files)} notes; no wrapped citations)")


if __name__ == "__main__":
    main()
