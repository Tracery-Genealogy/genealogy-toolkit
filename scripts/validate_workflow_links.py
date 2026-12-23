#!/usr/bin/env python3
"""Read-only guard: a published note never wikilinks to a working-folder note.

The vault's numbered working folders (AGENT-INSTRUCTIONS.md, "Working folders")
hold internal research process — the `02_Backlog/` index of cross-person jobs,
`04_Records_To_Order/` request queues, `03_Research_Accounts/` logins and
subscription state, and `01_User_Notes/` scratch. None of it is published, and
none of it should be.

`site/vault.py`'s `_wikify` resolves a `[[stem]]` to a person, a source note, or a
Context/Hypotheses topic. A working-folder stem is none of those, so it falls
through to the display-text branch and publishes as its own slug in plain text:
`[[2026-07-15_Example_descendant_reply_leads]]` reaches a public person page as
"2026-07-15 Example descendant reply leads". The prose around it leaks too, since
these links are written as sentences ("Logged in [[…]]", "orders in [[…]]", "see
the backlog item in [[02_Backlog]]") — internal workflow talk on a reader's page.
Suppressing the link at render time cannot fix that; the sentence has to go.

So the rule is directional: a working-folder note links TO the people it concerns,
never the reverse. Person, source and topic files are the durable record; plans are
ephemeral and get done, culled, or renamed, which is also why forward links to them
rot. Obsidian backlinks already give the person-to-plan hop for free.

Three failures, all hard:

  - a published note links to the stem of a note that lives in a working folder
    (or to a working folder's own name, e.g. `[[04_Records_To_Order]]`);
  - a published note links to a target that resolves NOWHERE and is shaped like a
    working-folder note (a `YYYY-MM-DD_` plan, an `NN_` folder, a worklist). That
    is the same authoring mistake after the plan was renamed or
    culled — it publishes as slug text just the same. Dangling links to PEOPLE stay
    allowed on purpose (an ancestor with no file yet); this pattern set is narrow so
    it cannot reach them.
  - a published note NAMES a working folder in prose, as a path or a bare folder
    name (``queue it in `04_Records_To_Order/` ``, "one line in
    `02_Backlog/_Shared.md`"). A wikilink is not the
    only way to point at a plan, and a raw path publishes verbatim — worse than the
    slug, since it also shows the reader the vault's internal layout. Same rule, same
    fix: state the finding, not where the plan for it lives.

Unlike the three citation-placement guards, this one does not use
`_vault.prose_masked_spans`: that helper deliberately masks frontmatter and table
rows, and a working-folder link publishes from a table cell too (`site/vault.py`
folds a Vitals Source cell into its value). It masks only fenced blocks, code spans
and HTML comments, where a wikilink is an example rather than a link — the same
reason its siblings mask them.

Exits non-zero (listing every violation) on any working-folder link.
"""
import glob
import os
import re
import sys

import _vault
from _vault import WIKILINK

# The vault's internal working folders (AGENT-INSTRUCTIONS.md, "Working folders").
WORKING_ROOTS = ("01_User_Notes", "02_Backlog", "03_Research_Accounts", "04_Records_To_Order")
# Everything the site publishes. `About/Intro.md` is the home page's intro.
PUBLISHED_ROOTS = ("People", "Source_Notes", "Context", "Hypotheses", "About")

# Shapes only a working-folder note has. Kept deliberately narrow so a dangling
# link to a PERSON (legitimate: an ancestor with no file yet) can never match.
WORKING_SHAPE = re.compile(
    r"^(?:\d{4}-\d{2}-\d{2}_"          # 2026-07-19_Riley_Example_1937_naturalization_petition
    r"|\d{2}_[A-Z]"                    # 02_Backlog, 04_Records_To_Order
    r"|project_)"                      # 01_User_Notes project notes
    r"|[Ww]orklist$"
)

# A working folder named in prose, as a path or on its own. Backticks are NOT
# masked for this check the way they are for the link checks: the habit being caught
# writes the path in code style (`04_Records_To_Order/`), which publishes just as
# plainly as bare text.
WORKING_DIR_MENTION = re.compile(r"\b(" + "|".join(WORKING_ROOTS) + r")\b")

# A wikilink inside one of these is an example, not a link.
_FENCE_OR_COMMENT = (r"```.*?```", r"<!--.*?-->")
_CODE_SPAN = (r"`[^`\n]*`",)
_MASKED = _FENCE_OR_COMMENT + _CODE_SPAN
# A whole `[[...]]`, alias and all — used to keep the prose check from re-reporting
# a link the link checks already covered.
_ANY_WIKILINK = (r"\[\[[^\]]*\]\]",)


def spans_for(text, patterns):
    spans = []
    for rx in patterns:
        for m in re.finditer(rx, text, re.S):
            spans.append((m.start(), m.end()))
    return spans


def inside(spans, pos):
    return any(a <= pos < b for a, b in spans)


def stems_under(roots):
    """stem -> vault-relative path, for every .md under the given top-level folders."""
    found = {}
    for top in roots:
        root = os.path.join(str(_vault.VAULT), top)
        if not os.path.isdir(root):
            continue
        for f in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
            stem = os.path.splitext(os.path.basename(f))[0]
            found.setdefault(stem, os.path.relpath(f, str(_vault.VAULT)))
    return found


def main():
    working = stems_under(WORKING_ROOTS)
    # A link can also name a working folder itself, e.g. "see [[04_Records_To_Order]]".
    for top in WORKING_ROOTS:
        if os.path.isdir(os.path.join(str(_vault.VAULT), top)):
            working.setdefault(top, top + "/")
    published = stems_under(PUBLISHED_ROOTS)

    errors = []
    checked = 0
    for top in PUBLISHED_ROOTS:
        root = os.path.join(str(_vault.VAULT), top)
        if not os.path.isdir(root):
            continue
        for f in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
            checked += 1
            rel = os.path.relpath(f, str(_vault.VAULT))
            try:
                text = open(f, encoding="utf-8").read()
            except OSError as e:  # validate_no_conflict_markers/frontmatter report first
                errors.append(f"{rel}: unreadable ({e})")
                continue
            blocked = spans_for(text, _MASKED)
            for m in WIKILINK.finditer(text):
                if inside(blocked, m.start()):
                    continue
                stem = m.group(1).strip()
                # A published note of the same name wins resolution, so nothing leaks.
                if stem in published:
                    continue
                line = text.count("\n", 0, m.start()) + 1
                if stem in working:
                    errors.append(
                        f"{rel}:{line}: links to working-folder note [[{stem}]] "
                        f"({working[stem]}) — publishes as slug text on the site. "
                        "Remove the link and the workflow sentence around it; "
                        "working notes link to people, never the reverse")
                elif WORKING_SHAPE.search(stem):
                    errors.append(
                        f"{rel}:{line}: links to [[{stem}]], which resolves to no note "
                        "and is shaped like a working-folder note (renamed or culled) — "
                        "publishes as slug text. Remove the link and its sentence")

            # A working folder named in prose rather than linked. Skip mentions inside
            # a wikilink (the checks above already reported those) and inside a fenced
            # block or comment; an INLINE code span is deliberately not exempt, since
            # writing the path in backticks is the habit being caught.
            linked = spans_for(text, _ANY_WIKILINK)
            exempt = spans_for(text, _FENCE_OR_COMMENT)
            for m in WORKING_DIR_MENTION.finditer(text):
                if inside(linked, m.start()) or inside(exempt, m.start()):
                    continue
                line = text.count("\n", 0, m.start()) + 1
                errors.append(
                    f"{rel}:{line}: names working folder {m.group(1)}/ in prose — "
                    "the path publishes verbatim. State the finding, not where its "
                    "plan lives")

    if errors:
        sys.stderr.write(
            f"validate-workflow-links: {len(errors)} problem(s) across {checked} published note(s)\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-workflow-links: ok ({checked} published notes; "
          f"no links into {'/'.join(WORKING_ROOTS)})")


if __name__ == "__main__":
    main()
