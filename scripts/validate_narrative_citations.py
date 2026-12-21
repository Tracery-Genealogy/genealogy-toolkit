#!/usr/bin/env python3
"""Read-only guard: a bare source citation must not sit where a noun belongs.

The site renders a BARE, unaliased wikilink to a source note as a numbered
superscript. That is right when the link trails a claim as a footnote marker,
and wrong when the sentence needs the source as a grammatical object:

    Saved as [[Jordan_Example_gravestone]].        ->  "Saved as 1."
    identified as mother in [[Example_parish_1730]]  ->  "identified as mother in 4"

Both publish a number where the reader needs words. The repair is one of two,
and which one applies is a judgement the guard deliberately does not try to make:

  * If the cue word carries no meaning, drop it and let the citation trail the
    claim -- "…from the county history (see [[X]])." becomes
    "…from the county history.[[X]]"
  * If the sentence genuinely wants an object, alias the link so it renders as
    prose -- "Saved as [[Jordan_Example_gravestone|his gravestone note]]."

guidance/conventions.md (Citing) is the authority: an aliased wikilink
names a source as part of the narrative, a bare one cites it.

Detection is a cue word immediately before the link. That is a heuristic, and
'and' in particular also joins citation lists, where a bare link is fine, so
every hit is an advisory for a person to judge, never a failure.

Frontmatter, table rows, HTML comments and code spans are masked out -- table
cells reach the reader by a different path (vault.py folds the Source column
into the value) and comments carry examples.
"""
import glob
import os
import re
import sys

import _vault
from _vault import in_masked_span, prose_masked_spans, read_md

CUES = {
    "see", "per", "in", "at", "on", "by", "from", "cf", "via", "viz",
    "and", "as", "to", "of", "with", "under", "against",
    # prepositions that always take an object, so a bare citation after one is
    # always a superscript standing where a noun belongs ("folded into 7")
    "into", "onto", "upon", "behind", "before", "after", "among", "amongst",
    "through", "throughout", "within", "beyond", "across", "near", "beside",
    "besides", "during", "since", "until", "toward", "towards", "alongside",
    "above", "over", "atop", "amid", "despite",
    # verbs and labels that take the source note as their grammatical object
    "added", "cited", "citing", "cite", "duplicated", "note", "notes",
}

# unaliased only: a | makes it a narrative link, which is the correct form here
CITE = re.compile(r"\[\[([^\]|\n]+?)\]\]")
CUE_BEFORE = re.compile(r"([A-Za-z]+)\s+$")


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
        blocked = prose_masked_spans(text)
        section = ""
        for m in CITE.finditer(text):
            if m.group(1).strip() not in stems:
                continue
            if in_masked_span(blocked, m.start()):
                continue
            cue = CUE_BEFORE.search(text[:m.start()])
            if not cue or cue.group(1).lower() not in CUES:
                continue
            heads = re.findall(r"^##+ (.+)$", text[:m.start()], re.M)
            section = heads[-1].strip() if heads else "(no heading)"
            line = text.count("\n", 0, m.start()) + 1
            hits.append(
                f"{os.path.relpath(f, root)}:{line}: ## {section}: "
                f"'{cue.group(1)} [[{m.group(1)}]]'"
            )

    # Advisory: the cue word is a guess ('and' also joins citation lists), so a
    # person judges each one; it never fails the sweep.
    for h in hits:
        print(f"  ~ {h} (drop the cue word, or alias the link so it reads as prose)")
    print(f"validate-narrative-citations: ok ({len(files)} notes"
          + (f"; {len(hits)} advisory: a bare citation where a noun may belong)" if hits else ")"))


if __name__ == "__main__":
    main()
