#!/usr/bin/env python3
"""Read-only guard: the `## Vital Information` table holds only canonical rows,
in canonical order.

The rows are in vault-templates/person.md, the rules in Vital Information in
guidance/conventions.md. The table is a person's identity and how
they attach to the tree; everything else is biography.

  TIER 1 is a checklist, always present: an unknown is '— | —'. Fill it whenever known.
      Full Name  Born  Died  Burial  Father  Mother  Spouse

  TIER 2 is admitted on merit. A blank row is normal.
      Baptized  Immigrated  Naturalized  Partner  Occupation  Residence  Faith  Military

  Admission test for Tier 2: the fact is a standing condition of the life, not a
  dated episode already told in the biography (`Occupation (1910)` fails it), and
  it does not merely restate `description:` or an `attributes:` badge.

Born and Died each carry date and place, so each fact has one place to live.

Reading order: rows that carry a date (Baptized, Immigrated, Naturalized) sort
into the life's timeline; undated conditions (Occupation, Residence, Faith,
Military) follow the kin rows. `check_order`'s message prints the full sequence.

`Partner` is a separate row from `Spouse`: a union the sources document without a
marriage (a register that names a couple and their children but no wedding).
Relabelling it `Spouse` would assert a marriage no source claims.
`validate_relationships.py`'s spouse-reciprocity check does not match `Partner`.

Spouse: one marriage is `Spouse`; two or more are `Spouse (1)`, `Spouse (2)`, ...
in marriage order. The site lays the table out in two columns (`_vitalize`,
site/vault.py), so identically labelled rows can lose their order, which is what
sorts children between mothers; `validate_relationships.py` also matches these
labels.

Cell content is advisory: a cell holds the answer, never the argument for it, and
never names a source in prose (the Source column does that). An over-full cell is
a rewrite item, not corruption, so it never fails the sweep.

Errors carry the fix for common non-canonical labels (FOLD below).

A `type: redirect` file is a pointer to a canonical person and carries no table;
it is skipped. Exits non-zero listing every violation.
"""
import glob
import os
import re
import sys
import _vault
from _vault import read_md, scalar, split_frontmatter, split_table_row

TIER1 = ["Full Name", "Born", "Died", "Burial", "Father", "Mother", "Spouse"]
TIER2 = ["Baptized", "Immigrated", "Naturalized",   # dated: sort chronologically
         "Partner",                                 # kin: sits with the kin rows
         "Occupation", "Residence", "Faith", "Military"]   # undated: append
# Reading order (see the docstring): life events in chronological order, then the
# kin rows, then the undated standing conditions.
CANON = ["Full Name", "Born", "Baptized", "Immigrated", "Naturalized", "Died",
         "Burial", "Father", "Mother", "Spouse", "Partner",
         "Occupation", "Residence", "Faith", "Military"]
assert set(CANON) == set(TIER1) | set(TIER2), "CANON must cover both tiers exactly"
CANON_INDEX = {label: i for i, label in enumerate(CANON)}

# `Spouse (2)` — the numbered form, required as soon as there is more than one.
SPOUSE_NUMBERED = re.compile(r"^Spouse \((\d+)\)$")
# Any label that is trying to be a spouse row. Kept wide on purpose: everything it
# catches gets the same one-line fix, and a near-miss is more useful named than
# swept into the generic message.
SPOUSEISH = re.compile(
    r"(?i)^(spouses?\b.*|spouse\(s\)|wife|husband"
    r"|(first|second|third|1st|2nd|3rd)\s+(wife|husband|marriage))$")
# Labels that split the marriage DATE off into its own row.
MARRIAGE_DATE = re.compile(
    r"(?i)^(married|marriage date|(first|second|third)\s+marriage date)$")

_TO_BIO = ("belongs in the biography")
_TO_NAME = ("fold into the Full Name row, which carries every recorded variant")
# Kin is NOT a safe blanket "delete". The site renders siblings and children from
# frontmatter, so a row naming people who ALREADY have person files is redundant —
# but most of these rows name relatives who are not in the tree at all (an obituary's
# list of surviving siblings, say), and cutting those destroys sourced data. Send
# them to the prose, and say why.
_TO_KIN = ("the site renders kin that is in the tree, so this row is redundant when "
           "every person named has a file — but relatives WITHOUT one (an obituary's "
           "sibling list) are real sourced data: move them to the biography, or to a "
           "`## Children` list, rather than deleting them")

# label (lowercased, whitespace-collapsed) -> the fix.
FOLD = {
    "buried": "use 'Burial'",
    "funeral": "fold into 'Burial' (cemetery, city, state; funeral home if known)",
    "birthplace": "fold into 'Born' — Born carries date AND place",
    "born / christened": "use 'Born'; add a separate 'Baptized' row only when the "
                         "baptism is the earliest record of the person",
    "born (baptized)": "use 'Born'; add a separate 'Baptized' row only when the "
                       "baptism is the earliest record of the person",
    "cause of death": f"{_TO_BIO} — 'Died' carries date and place only",
    "religion": "use 'Faith'",
    "church": "use 'Faith'",
    "immigration": "use 'Immigrated'",
    "emigrated": "use 'Immigrated'",
    "emigration": "use 'Immigrated'",
    "naturalization": "use 'Naturalized'",
    "residences": "use 'Residence'",
    "military service": "use 'Military' — and a negative finding ('never served') "
                        "belongs in Evidence, not a Vitals row",
    "service": "use 'Military'",
    "rev war": "use 'Military', or the `attributes:` badge catalog",
    "rev. war service": "use 'Military', or the `attributes:` badge catalog",
    "occupation / residence": "split into 'Occupation' and 'Residence'",
    "trade / office": "use 'Occupation'",
    "role": "use 'Occupation'",
    "civic": f"{_TO_BIO}, or the `attributes:` badge catalog",
    "servant": f"use 'Occupation', or {_TO_BIO}",
    "ordination": f"{_TO_BIO}, or the `attributes:` badge catalog",
    "ordained": f"{_TO_BIO}, or the `attributes:` badge catalog",
    "description": f"physical description {_TO_BIO}",
    "education": _TO_BIO,
    "schooling": _TO_BIO,
    "literacy": _TO_BIO,
    "training": _TO_BIO,
    "marital status": _TO_BIO,
    "land": _TO_BIO,
    "will": _TO_BIO,
    "estate": _TO_BIO,
    "social security no.": f"an identifier with no genealogical work to do — {_TO_BIO}",
    "status": _TO_BIO,
    "origin": f"{_TO_BIO}; `region:` frontmatter already carries the at-a-glance form",
    "first record": _TO_BIO,
    "last known": _TO_BIO,
    "maiden name": _TO_NAME,
    "maiden surname": _TO_NAME,
    "given name": _TO_NAME,
    "married surnames": _TO_NAME,
    "nickname": _TO_NAME,
    "also known as": _TO_NAME,
    "siblings": _TO_KIN,
    "sibling": _TO_KIN,
    "brother": _TO_KIN,
    "sister": _TO_KIN,
    "sisters": _TO_KIN,
    "parents": "use the 'Father' and 'Mother' rows",
    "children": _TO_KIN,
    "known child": _TO_KIN,
    "family": _TO_KIN,
    "daughter": _TO_KIN,
    "son-in-law": _TO_KIN,
    "familysearch id": "record it in the source note's `ids:` frontmatter",
    "find a grave id": "record it in the source note's `ids:` frontmatter",
    "portrait": "use the person's `avatar:` frontmatter",
    "likeness": "use the person's `avatar:` frontmatter",
    "region": "already carried by `region:` frontmatter",
}

GENERIC = ("not a Vitals row — if it is a standing condition of the life it needs "
           f"a Tier 2 row ({', '.join(TIER2)}); otherwise it {_TO_BIO}")

_VITALS_SECTION = re.compile(
    r"^##\s+Vital Information\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)

# Value-cell thresholds. The vault's median value cell is 34 characters and its
# 90th percentile is 82, so the lean cell is the overwhelming norm and these only
# reach into the tail: 120 is where a value has stopped being a fact and started
# arguing for one, and a cell past 60 with nothing in its Source column is
# commentary by construction ("Unknown; no online memorial located, including at
# …"), since a fact that long would have something to cite.
VALUE_MAX = 120
UNSOURCED_MAX = 60
# "(see Identification)", "(see Conflicting Evidence)" — the table pointing at the
# section that should own the material outright.
CROSS_REF = re.compile(r"\(\s*see\s+[A-Z]")
# A parent cell's own word for how good the link is, which the edge badge already says.
BADGE_WORDS = re.compile(r"(?i)\((?:probable|possible|contested|disputed|confirmed|unproven)\)"
                         r"|\b(?:probably|possibly)\b")


def vitals_rows(body):
    """(label, value, source, line_no) for every data row of the table.

    Header and separator rows are skipped, as is anything that is not a table
    row, so an HTML comment or a stray paragraph inside the section is ignored."""
    m = _VITALS_SECTION.search(body)
    if not m:
        return None
    start_line = body[:m.start(1)].count("\n") + 1
    out = []
    for offset, line in enumerate(m.group(1).splitlines()):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = split_table_row(stripped)
        if len(cells) < 2:
            continue
        label = re.sub(r"\s+", " ", cells[0]).strip()
        if not label or label == "Field" or set(label) <= set("-: "):
            continue
        value = cells[1].strip()
        source = cells[2].strip() if len(cells) >= 3 else ""
        out.append((label, value, source, start_line + offset))
    return out


def prose_length(value):
    """Length of a value cell's own prose: wikilinks are the fact, not commentary,
    so a cell naming three sisters is not penalised for their long file names."""
    return len(re.sub(r"\[\[[^\]]*\]\]", "", value).strip())


def check_content(rows, advisories):
    """Value-column advisories. The row canon holds because it is enforced; cell
    CONTENT is where the section drifts, always in one direction — the argument
    for a fact creeping in beside the fact. These never fail the sweep: they are a
    rewrite worklist, not corruption, and the judgment lives in the template."""
    for label, value, source, line_no in rows:
        bare = re.sub(r"\[\[[^\]]*\]\]", "", value).strip()
        n = prose_length(value)
        if n > VALUE_MAX:
            advisories.append((line_no, f"{label!r} value is {n} chars — a cell this "
                                        "long is carrying an argument; move the "
                                        "reasoning to `## Evidence` or the Biography"))
        elif n > UNSOURCED_MAX and not re.search(r"\[\[", source):
            advisories.append((line_no, f"{label!r} has {n} chars of value and no "
                                        "source — an unsourced cell this long is "
                                        "commentary, not a fact; an unfilled row is "
                                        "an em dash alone"))
        if label in ("Father", "Mother") and BADGE_WORDS.search(bare):
            advisories.append((line_no, f"{label!r} restates the edge, which the site "
                                        "shows as a badge: keep the link and drop "
                                        f"{BADGE_WORDS.search(bare).group(0)!r}"))
        if CROSS_REF.search(bare):
            advisories.append((line_no, f"{label!r} cross-references another section "
                                        "— what it points at should live there only"))


def check_spouses(rows, found):
    """Spouse rows: exactly one is `Spouse`; two or more are `Spouse (1..N)` in
    order, numbered consecutively from 1."""
    spouses = [(lab, ln) for lab, _v, _s, ln in rows
               if lab == "Spouse" or SPOUSE_NUMBERED.match(lab)]
    if len(spouses) <= 1:
        if spouses and spouses[0][0] != "Spouse":
            found.append((spouses[0][1], f"a single marriage uses 'Spouse', "
                                         f"not {spouses[0][0]!r}"))
        return
    numbers = []
    for lab, ln in spouses:
        m = SPOUSE_NUMBERED.match(lab)
        if not m:
            found.append((ln, f"{len(spouses)} spouse rows, so each must be numbered "
                              "in marriage order — 'Spouse (1)', 'Spouse (2)', ..."))
            return
        numbers.append(int(m.group(1)))
    if numbers != list(range(1, len(numbers) + 1)):
        found.append((spouses[0][1], "spouse rows must be numbered consecutively from "
                                     f"1 in marriage order (got {numbers})"))


def check_order(rows, found):
    """Canonical rows appear in canonical order. Reports the first inversion only:
    once a row is out of place the rest of the sequence is not independent."""
    seen = []
    for lab, _v, _s, ln in rows:
        key = "Spouse" if SPOUSE_NUMBERED.match(lab) else lab
        if key not in CANON_INDEX:
            continue
        idx = CANON_INDEX[key]
        for prev_lab, prev_idx, _ in seen:
            if prev_idx > idx:
                found.append((ln, f"{lab!r} must come before {prev_lab!r} "
                                  f"(canonical order: {' · '.join(CANON)})"))
                return
        seen.append((lab, idx, ln))


def main():
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors = []
    advisory_lines = []
    checked = 0
    offending_files = set()
    for f in sorted(files):
        fm, body = split_frontmatter(read_md(f))
        if fm is None or (scalar(fm, "type") or "").strip() == "redirect":
            continue
        rel = os.path.relpath(f, root)
        # vitals_rows numbers lines within `body`; shift by the frontmatter block
        # so reported numbers are real file lines a `file:line` click lands on.
        raw = read_md(f)
        fm_offset = raw[:raw.index(body)].count("\n") if body and body in raw else 0
        rows = vitals_rows(body)
        if rows is None:
            errors.append(f"{rel}: no '## Vital Information' section")
            offending_files.add(rel)
            continue
        rows = [(lab, val, src, ln + fm_offset) for lab, val, src, ln in rows]
        checked += 1
        # (line_no, message) so a file's findings can be read top-to-bottom in the
        # order someone editing it will meet them. Line 0 sorts file-level findings
        # first. This output IS the migration worklist, so the ordering matters.
        found = []

        labels = {"Spouse" if SPOUSE_NUMBERED.match(lab) else lab for lab, _v, _s, _ln in rows}
        missing = [lab for lab in TIER1 if lab not in labels]
        if missing:
            found.append((0, f"missing {', '.join(repr(m) for m in missing)}: the Tier 1 rows "
                             "are always present, as '— | —' when unknown"))

        for label, _value, _source, line_no in rows:
            if label in CANON_INDEX or SPOUSE_NUMBERED.match(label):
                continue
            if MARRIAGE_DATE.match(label):
                fix = ("the marriage date belongs in the Spouse row's parenthetical: "
                       "`[[Name]] (m. 12 June 1850, Springfield)`")
            elif SPOUSEISH.match(label):
                fix = ("use 'Spouse', or 'Spouse (1)' / 'Spouse (2)' in marriage "
                       "order when there is more than one")
            else:
                fix = FOLD.get(label.lower(), GENERIC)
            found.append((line_no, f"{label!r} — {fix}"))

        # Duplicates of a canonical row (numbered spouses excepted, checked below).
        canon_seen = {}
        for label, _value, _source, line_no in rows:
            if label not in CANON_INDEX:
                continue
            if label in canon_seen:
                found.append((line_no, f"duplicate {label!r} row (first at line "
                                       f"{canon_seen[label]})"
                              + (" — number them 'Spouse (1)', 'Spouse (2)'"
                                 if label == "Spouse" else "")))
            else:
                canon_seen[label] = line_no

        check_spouses(rows, found)
        check_order(rows, found)
        if found:
            offending_files.add(rel)
            for line_no, msg in sorted(found, key=lambda p: p[0]):
                where = f"{rel}:{line_no}" if line_no else rel
                errors.append(f"{where}: {msg}")

        advice = []
        check_content(rows, advice)
        for line_no, msg in sorted(advice, key=lambda p: p[0]):
            advisory_lines.append(f"{rel}:{line_no}: {msg}")

    if advisory_lines:
        print(f"CELL CONTENT (advisory): {len(advisory_lines)} value cell(s) holding "
              "more than the fact:")
        for a in advisory_lines:
            print(f"  ~ {a}")

    if errors:
        sys.stderr.write(f"validate-vitals: {len(errors)} problem(s) across "
                         f"{len(offending_files)} of {checked} person files\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-vitals: ok ({checked} person files; {len(CANON)} canonical "
          f"rows, in order; {len(advisory_lines)} advisory)")


if __name__ == "__main__":
    main()
