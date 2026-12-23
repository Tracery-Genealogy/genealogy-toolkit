#!/usr/bin/env python3
"""Read-only guard: children are stored once, on the mother.

The numbered `## Children` list is the canonical, hand-maintained sibship and it
lives only on the MOTHER's file. A father's file carries a pointer instead — one
italic line per distinct mother (`_Children recorded under [[Mother_Name]]._`) and
nothing else. Every child must carry a `mother:` link; when the father is known but
the mother is not, a placeholder mother (`Unknown Wife of <Father>`, surname
`(Unknown)`, `sex: F`) holds the list. The website pulls each mother's list onto the
father's page, so storing it twice would only let the two copies drift. The authoring
rules for the blended-family cases R6-R8 guard (a wife's own file, `By ...` clauses on
a mixed list) are in guidance/unusual-families.md.

Rules:
  R1 (error)   Anyone referenced as a `father:` by ≥1 child must NOT have a numbered
               `## Children` list — only pointer line(s) or the empty-state italics.
  R2 (error)   Every person with a non-empty `father:` must have a non-empty `mother:`
               (real or placeholder), so every sibship hangs off a mother.
  R3 (warning) Each `[[Mother]]` a father points to should resolve to an existing
               `sex: F` person, and his pointer should name every mother his children
               imply.
  R4 (warning) Every deceased child whose `mother:` resolves should be linked somewhere
               in that mother's `## Children` section. Living and excluded children are
               deliberately left out of prose lists, so they are skipped.
  R5 (warning) The reverse: each child wikilinked in a numbered `## Children` item's
               label (the text before the first ` — `) should carry `mother:` naming
               the file it is listed on. Catches lists that drifted from frontmatter.
  R6 (warning) No item may be attributed to a DIFFERENT WIFE (`By 2nd wife Avery
               Example`). Those are not this file's children at all — a sibship
               belongs on its own mother's file, real or placeholder — and the site drops
               such an item when it pulls the list onto the father's page.
  R7 (warning) When two or more fathers WITH PERSON FILES pull the same mother's list,
               every item needs something to place it by: a wikilinked child whose
               `father:` is set, or a `By …` clause. An item with neither cannot be
               placed and shows on both fathers' pages.
  R8 (warning) Attribution belongs on the ITEMS, not on group headers. The site reads
               `By …` clauses on numbered items only, so a list split into co-parent
               groups by header line alone is pulled onto every father's page whole.
  R10 (warning) Every numbered item is in the list's shape (Children, guidance/conventions.md):
               `**[[Child]]** — *fate*. notes` for a child with a person file, which
               carries NO dates (the site shows the child's own `born:`/`died:`), and
               `**Name** — b. date, d. date. *fate*. notes` for one without. The fate is
               one of the terms Children lists. A linked item still carrying dates is told
               whether they agree with the child's page, so a disagreement gets checked
               before the copy is dropped.
  R9 (error)   No item on a PUBLISHED page may expose a redacted person: no bare
               `[[Living_Person]]` (it prints their full name), no given name of theirs
               in the label, no exact date beside them. Alias the link instead
               (`[[Stem|Living daughter]]`), which keeps the sibship without the name.

Exit code is non-zero only on R1/R2/R9 errors; R3-R8 and R10 print as warnings. No changes made.
"""
import glob
import os
import re
import sys

import yaml

import _vault

ROOT = str(_vault.PEOPLE)


def split_fm(text):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return None, text
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except Exception:
        fm = {}
    if not isinstance(fm, dict):  # frontmatter parsed to a bare scalar/list
        fm = {}
    return fm, m.group(2)


def first_link(value):
    """First [[wikilink]] target inside a frontmatter value, or '' if none.

    An UNQUOTED `mother: [[X]]` reaches us as YAML's nested list [['X']]; its str()
    form re-adds Python quotes around the stem, so strip them too — the site
    resolves that form (site/vault.py _first_wl) and this guard must agree."""
    if not value:
        return ""
    m = re.search(r"\[\[([^\]|\\]+)", str(value))
    if m:
        # strip stray quotes: str([['X']]) puts Python quotes inside the brackets
        return m.group(1).strip().strip("'\" ")
    if isinstance(value, list):
        while isinstance(value, list) and value:
            value = value[0]
        return str(value).strip().strip("'\" ") if value else ""
    return ""


def all_links(text):
    # stop at \ as well as | and ] so [[Stem\|Display]] yields the bare stem
    return [w.strip() for w in re.findall(r"\[\[([^\]|\\]+)", text or "")]


def children_section(body):
    """Return the markdown of the `## Children` section body (after the heading, up to
    the next `##`), or None if the file has no such section."""
    m = re.search(r"(?ims)^##\s+Children\s*$(.*?)(?=^##\s|\Z)", body)
    return m.group(1) if m else None


def numbered_items(section):
    """Numbered list lines (`1. ...`) in a children section."""
    if not section:
        return []
    return [ln for ln in section.splitlines() if re.match(r"^\s*\d+\.\s", ln)]


# The site's `_CHILD_BY` / `_CHILD_BY_UNION` (site/vault.py): a `By …` clause counts as a
# co-parent attribution only when it links someone or says which union it means, so a note
# that merely opens with "By" ("By 1910 the family had moved") is not one.
# Mirrors site/vault.py `_CHILD_BY`, including the `\.(?=\[\[)` terminator that stops the
# clause at a sentence period a trailing citation hugs — without it a hugged citation is
# read as part of the clause (and by names_someone_else below as part of a wife's name).
_BY_CLAUSE = re.compile(r"\bBy\s+(.*?)(?:;|\.\s|\.$|\.(?=\[\[)|$)")
_BY_UNION = re.compile(r"(?i)\b(marriage|marri?ed|wife|husband|spouse|partner)\b")
# `By 2nd wife …` / `By his first wife …`: the clause names a WIFE, so it is attributing the
# item to a mother, not to a father.
_BY_WIFE = re.compile(
    r"(?i)\b(?:\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|another|his|the)\s+wife\b")
_WORDS = re.compile(r"[^0-9A-Za-zÀ-ÿ]+")


def by_clause(line):
    """A numbered item's `By …` clause text, or None when it carries no attribution."""
    m = _BY_CLAUSE.search(re.sub(r"^\s*\d+\.\s*", "", line))
    if not m:
        return None
    clause = m.group(1)
    return clause if (all_links(clause) or _BY_UNION.search(clause)) else None


def names_someone_else(clause, *own):
    """Whether a `By … wife …` clause names a wife OTHER than this file's person.

    The wife may be named in prose or linked, and is compared token-wise against this
    person's own name and stem, so `By 2nd wife Avery Example` on Avery Quinn Example's file
    reads as herself while `By 1st wife Riley Sample` does not. A clause that names no one at
    all (`By 2nd wife`) counts as someone else: it is explicitly not this file's person."""
    m = _BY_WIFE.search(clause or "")
    if not m:
        return False
    rest = re.sub(r"\[\[([^\]|\\]+)[^\]]*\]\]", r"\1", clause[m.end():])
    named = {w.lower() for w in _WORDS.split(rest.replace("_", " ")) if len(w) > 1}
    mine = {w.lower() for o in own for w in _WORDS.split((o or "").replace("_", " ")) if w}
    return not named or not named <= mine


def item_label_link(line):
    """The child a numbered item is about — the first wikilink in its label. Mirrors the
    site's `_child_item_child_slug`."""
    links = label_links(line)
    return links[0] if links else None


# A father's pointer STATEMENT, mirroring site/vault.py `_CHILDREN_POINTER` /
# `_children_pointer_stems`: the line opens with "Children", says "recorded", and the mother
# is linked inside that sentence. The site reads nothing else, so neither may this guard —
# a mother named only in the prose that follows a pointer (or in an empty-state note) is
# invisible to the website, and R3 has to say so instead of counting her as pointed-to.
_POINTER = re.compile(r"(?i)^children\b[^.]*\brecorded\b[^.]*")


def pointer_stems(line):
    """Wikilink stems inside a line's pointer statement, or [] when it is not one."""
    found = []

    def stash(m):
        found.append(m.group(1))
        return "\x00%d\x00" % (len(found) - 1)

    masked = re.sub(r"[_*]", "", _vault.WIKILINK.sub(stash, line)).strip()
    masked = re.sub(r"\([^)]*\)", " ", masked)
    m = _POINTER.match(masked)
    return [found[int(i)] for i in re.findall(r"\x00(\d+)\x00", m.group(0))] if m else []


def coparent_header_people(line, resolve):
    """Resolved people named by a co-parent-style GROUP HEADER line (`By [[Father]], at
    Springfield:`, `With [[X]]:`, `Children of Y and [[X]]:`), or [] when it is not one."""
    text = re.sub(r"[_*]|<!--|-->", "", line).strip()
    if not re.match(r"(?i)^(by|with|children\s+(of|by))\b", text):
        return []
    return [r for r in (resolve(l) for l in all_links(line)) if r]


# The vitals that open a numbered item's body: `b. abt 1750, d. 1830-01-15.`
_ITEM_DATES = re.compile(r"^b\.\s*(?P<b>[^,]*?),\s*d\.\s*(?P<d>[^,]*?)[.,](?=\s|$)")


FATES = ("stillborn", "died in infancy", "died in childhood", "died young", "adulthood",
         "lived full life", "unknown")
_FATE = "(?:" + "|".join(FATES) + ")"
_LINKED_SHAPE = re.compile(
    r"^\*\*\[\[[^\]]+\]\]\*\*(?: \([^)]*\))? — \*" + _FATE + r"\*\.(?:[ \[]|$)")
_UNLINKED_SHAPE = re.compile(
    r"^\*\*[^*]+\*\*(?: \([^)]*\))? — b\. .*?, d\. [^.]*?\. \*" + _FATE + r"\*\.(?:[ \[]|$)")


def item_dates(line):
    """(born, died) as an item states them, `—` read as blank; None if not stated."""
    text = re.sub(r"^\s*\d+\.\s*", "", line)
    parts = re.split(r"\s+[—–-]\s+", text, maxsplit=1)
    m = _ITEM_DATES.match(parts[1]) if len(parts) == 2 else None
    if not m:
        return None
    return tuple(norm_date(m.group(k)) for k in ("b", "d"))


def norm_date(value):
    text = str(value or "").strip().strip("'\"").strip()
    return "" if text in ("", "—", "–", "-", "None") else text.casefold()


def date_span(value):
    """The span of years a date grammar value allows, or None when it names no year."""
    years = [int(y) for y in re.findall(r"\b(\d{4})\b", value)]
    if not years:
        return None
    if re.search(r"\b\d{4}/\d{1,2}\b", value):  # dual dating: 1685/86
        years.append(years[0] + 1)
    if value.startswith("aft"):
        return years[0], 9999
    if value.startswith("bef"):
        return 0, years[0]
    if value.startswith("abt"):
        return years[0] - 3, years[0] + 3
    if re.search(r"\d{4}s\b", value):
        return years[0], years[0] + 9
    return min(years), max(years)


def contradicts(listed, own):
    a, b = date_span(listed), date_span(own)
    return bool(a and b) and (a[1] < b[0] or b[1] < a[0])


_LABEL_LINK = re.compile(r"\[\[([^\]|\\]+?)(?:\\?\|([^\]]*))?\]\]")
# An exact day-level date. A bare year (`b. 1941`) is coarse enough to publish beside a
# redacted person; a full date is the over-share the site cannot strip for you.
_EXACT_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def item_label(line):
    """The label span of a numbered item — the text before the first spaced dash,
    which is the child. Parentheticals are KEPT here (unlike label_links, which drops
    them to isolate the child link): a name repeated in a parenthetical is exactly the
    kind of exposure R9 looks for."""
    text = re.sub(r"^\s*\d+\.\s*", "", line)
    return re.split(r"\s+[—–-]\s+", text, maxsplit=1)[0]


def label_link_specs(line):
    """(stem, alias) for every wikilink in a numbered item's label; alias is None for a
    bare `[[Stem]]`. A bare link renders as the target's NAME, an aliased one as the
    alias — the distinction R9 turns on."""
    return [(m.group(1).strip(), m.group(2).strip() if m.group(2) is not None else None)
            for m in _LABEL_LINK.finditer(item_label(line))]


def given_name_tokens(name, stem):
    """Given-name words of a person: every whitespace token but the last (the surname),
    length ≥ 3. The published-prose rule is about GIVEN names — a surname is the family's
    own and appears all over a legitimately public page, so matching it would flag every
    correctly-elided item."""
    parts = (name or stem.replace("_", " ")).split()
    return {w for w in parts[:-1] if len(re.sub(r"[^0-9A-Za-zÀ-ÿ]", "", w)) >= 3}


def label_links(section):
    """Wikilinks in the LABEL of each numbered item — the text before the first
    spaced dash separator (` — `, ` – `, or ` - `), minus any parentheticals.
    The label is the child; links after the dash or inside parens are notes
    (spouse, source, a grandchild), never the child."""
    out = []
    for ln in numbered_items(section or ""):
        text = re.sub(r"^\s*\d+\.\s*", "", ln)
        label = re.split(r"\s+[—–-]\s+", text, maxsplit=1)[0]
        label = re.sub(r"\([^)]*\)", " ", label)
        out.extend(all_links(label))
    return out


def main():
    files = sorted(glob.glob(os.path.join(ROOT, "**", "*.md"), recursive=True))
    stem2path = {os.path.basename(f)[:-3]: f for f in files}

    def resolve(link):
        # EXACT match only — the site and Obsidian both resolve stems byte-exactly,
        # so a lenient (accent/case-stripped) match here would bless a link that is
        # broken everywhere else. validate_relationships reports those near-misses.
        if link and link in stem2path:
            return link
        return None

    # Excluded people (the living focal family) get no public page; they are
    # intentionally omitted from prose ## Children lists, so R3 ignores them.
    EXCLUDED = {r for r in (resolve(s) for s in _vault.excluded_config()) if r}

    people = {}  # stem -> dict
    for f in files:
        stem = os.path.basename(f)[:-3]
        fm, body = split_fm(open(f, encoding="utf-8", errors="replace").read())
        if fm is None or fm.get("type") != "person":
            continue
        sec = children_section(body)
        people[stem] = {
            "rel": os.path.relpath(f, ROOT),
            "name": str(fm.get("name") or stem.replace("_", " ")),
            "father": resolve(first_link(fm.get("father"))),
            "mother": resolve(first_link(fm.get("mother"))),
            "father_raw": (str(fm.get("father") or "").strip()),
            "born": norm_date(fm.get("born")),
            "died": norm_date(fm.get("died")),
            "sex": str(fm.get("sex", "") or "").strip(),
            "living": str(fm.get("life_status", "") or "").strip() == "living",
            "private": _vault.is_private(fm),
            "redirect": fm.get("type") == "redirect" or bool(fm.get("redirect")),
            "section": sec,
            "numbered": numbered_items(sec),
            "child_links": set(all_links(sec)) if sec else set(),
            "label_links": [resolve(l) for l in label_links(sec)],
        }

    # Who is a father / mother (referenced as such by ≥1 resolvable child).
    is_father, is_mother = set(), set()
    children_of = {}        # father_stem -> list of child stems (inverted father link)
    mothers_children = {}   # mother_stem -> list of child stems (inverted mother link)
    for stem, p in people.items():
        if p["father"] and p["father"] in people:
            is_father.add(p["father"])
            children_of.setdefault(p["father"], []).append(stem)
        if p["mother"] and p["mother"] in people:
            is_mother.add(p["mother"])
            mothers_children.setdefault(p["mother"], []).append(stem)

    errors, warnings = [], []

    # R1: a father must not carry a numbered list.
    for stem in sorted(is_father):
        p = people[stem]
        if p["numbered"]:
            errors.append(
                f"[R1] {p['rel']}: is a father but has a numbered ## Children list "
                f"({len(p['numbered'])} entries) — move it to the mother and leave a "
                f"pointer (_Children recorded under [[Mother]]._); see guidance/unusual-families.md."
            )

    # R2: every child with a father must have a mother.
    for stem, p in sorted(people.items()):
        if p["father_raw"] and not p["mother"]:
            errors.append(
                f"[R2] {p['rel']}: has a father link but no mother — wire mother: to the "
                f"real or placeholder mother (Unknown Wife of <Father>)."
            )

    # R3 (warning): each mother a father points to should exist, be F, and list the
    # shared children. Pointer targets are the links inside his POINTER STATEMENTS — the
    # same span the website reads (`pointer_stems`), not every link in the section.
    for stem in sorted(is_father):
        p = people[stem]
        pointed = {r for r in (resolve(l)
                               for ln in (p["section"] or "").splitlines()
                               for l in pointer_stems(ln)) if r}
        # Mothers actually implied by his children (the source of truth). An excluded
        # child (the living focal family) is intentionally left out of prose lists —
        # the web render strips it either way — so it doesn't count toward the sibship.
        implied = {}
        for ch in children_of.get(stem, []):
            if ch in EXCLUDED:
                continue
            m = people[ch]["mother"]
            if m:
                implied.setdefault(m, []).append(ch)
        for m, kids in implied.items():
            mp = people.get(m)
            if mp is None:
                warnings.append(f"[R3] {p['rel']}: child's mother {m!r} has no person file.")
                continue
            if mp["sex"] not in ("F", ""):
                warnings.append(f"[R3] {p['rel']}: mother {m} is sex {mp['sex']!r}, expected F.")
        not_pointed = [m for m in implied if m not in pointed]
        if p["section"] is not None and not_pointed:
            warnings.append(
                f"[R3] {p['rel']}: ## Children pointer does not name "
                f"{', '.join(sorted(not_pointed))}."
            )

    # R9 (error): a REDACTED child must not be named in a list the site publishes. The
    # render path strips items linking an EXCLUDED person (_strip_excluded_children_md)
    # but does nothing for a merely redacted one: a bare `[[Living_Person]]` resolves to
    # their stub and prints their full name on this page, which redacting their own page
    # was meant to prevent. Only the LISTING page matters — a private mother's list is
    # never pulled anywhere (site/vault.py gates on `not mstub.private`), so it cannot leak.
    for stem, p in sorted(people.items()):
        if p["redirect"] or p["private"] or stem in EXCLUDED or not p["section"]:
            continue
        for line in p["numbered"]:
            exposed = []
            for target, alias in label_link_specs(line):
                t = resolve(target)
                if t is None or t in EXCLUDED or not people[t]["private"]:
                    continue
                exposed.append(t)
                label = item_label(line)
                given = given_name_tokens(people[t]["name"], t)
                shown = sorted(g for g in given if re.search(rf"\b{re.escape(g)}\b", label))
                if alias is None:
                    kin = {"F": "daughter", "M": "son"}.get(people[t]["sex"], "child")
                    errors.append(
                        f"[R9] {p['rel']}: ## Children names redacted person {t} via a bare "
                        f"[[{target}]] — the site prints their full name here. Alias the link "
                        f"(`[[{target}|Living {kin}]]`) so the sibship link survives "
                        f"without the name."
                    )
                elif shown:
                    errors.append(
                        f"[R9] {p['rel']}: ## Children exposes redacted person {t}'s given "
                        f"name ({', '.join(shown)}) in the item label. Elide it — the towns, "
                        f"counts and relationships were never the evidence."
                    )
            if exposed and _EXACT_DATE.search(line):
                errors.append(
                    f"[R9] {p['rel']}: ## Children publishes an exact date beside redacted "
                    f"person {', '.join(sorted(set(exposed)))}. Write `b. —, d. —` and say "
                    f"the date is withheld, as the rest of the vault does."
                )

    # R4 (warning): every deceased, non-excluded child should be linked somewhere in
    # their mother's ## Children section. Broader than the father-implied sibships of
    # R3: it also covers children whose father is unknown.
    for stem, p in sorted(people.items()):
        m = p["mother"]
        if not m or m not in people:
            continue
        if stem in EXCLUDED or p["living"] or p["redirect"]:
            continue
        mp = people[m]
        if mp["redirect"]:
            continue
        listed = {resolve(l) for l in mp["child_links"]}
        if stem not in listed:
            warnings.append(
                f"[R4] {mp['rel']}: ## Children never links {stem} "
                f"(whose mother: names her)."
            )

    # R5 (warning): the reverse direction — each child wikilinked in a numbered item's
    # label should carry mother: naming the file it is listed on. A father's numbered
    # list is already an R1 error, so skip those here.
    for stem, p in sorted(people.items()):
        if p["redirect"] or stem in is_father:
            continue
        for ch in p["label_links"]:
            if ch is None or ch == stem or ch not in people:
                continue
            cp = people[ch]
            if cp["redirect"]:
                continue
            if cp["mother"] != stem:
                warnings.append(
                    f"[R5] {p['rel']}: ## Children lists {ch}, but {ch}'s mother: is "
                    f"{cp['mother'] or 'empty'}."
                )

    # R10 (warning): every item is in the list's shape. Redacted children are R9's
    # concern (their dates are withheld on purpose), so a private linked child is skipped.
    for stem, p in sorted(people.items()):
        if p["redirect"] or stem in is_father:
            continue
        for n, line in enumerate(p["numbered"], 1):
            body = re.sub(r"^\s*\d+\.\s*", "", line)
            ch = item_label_link(line)
            cp = people.get(ch) if ch else None
            where = f"[R10] {p['rel']}: ## Children item {n}"
            if cp is not None:
                if cp["redirect"] or cp["private"] or _LINKED_SHAPE.match(body):
                    continue
                stated = item_dates(line)
                if stated is None:
                    warnings.append(f"{where} ({ch}) is not in the list's shape; write "
                                    f"`**[[{ch}]]** — *fate*. notes`.")
                    continue
                clash = [f"{lab} {listed} here, {own or 'blank'} on the page"
                         for lab, listed, own in (("b.", stated[0], cp["born"]),
                                                  ("d.", stated[1], cp["died"]))
                         if listed and (not own or contradicts(listed, own))]
                warnings.append(
                    f"{where} copies {ch}'s dates, which the site now takes from the "
                    f"child's page; drop them" + (
                        f" after settling them on the child's page ({'; '.join(clash)})." if clash else "."))
            elif not _UNLINKED_SHAPE.match(body):
                warnings.append(f"{where} is not in the list's shape; write "
                                f"`**Name** — b. date, d. date. *fate*. notes`.")

    # R6-R8 (warnings): can the site place each item of a mother's list onto the right
    # father's page? It decides from frontmatter first, then a `By …` clause linking the
    # father, then the `By …` groups that clause forms (site/vault.py
    # _filter_children_by_father_md). These three rules cover what that cannot place.
    for stem, p in sorted(people.items()):
        if p["redirect"] or stem in is_father or not p["numbered"]:
            continue
        items = p["numbered"]

        # R6: an item attributed to a different wife is a sibship on the wrong file.
        for n, ln in enumerate(items, 1):
            clause = by_clause(ln)
            if clause and names_someone_else(clause, p["name"], stem):
                warnings.append(
                    f"[R6] {p['rel']}: ## Children item {n} says 'By {clause.strip()}' — a "
                    f"wife other than this person (or none named), so those children are "
                    f"not hers. Move them to that wife's own file (a placeholder mother, "
                    f"Unknown Wife of <Father>, is fine) and link her from his pointer; the "
                    f"site drops the item rather than show it under this mother. See "
                    f"guidance/unusual-families.md."
                )

        # R7: with two or more father PAGES pulling this list, an item needs something to
        # place it by — a linked child carrying `father:`, or a `By …` clause.
        fathers = {people[ch]["father"] for ch in mothers_children.get(stem, [])}
        fathers.discard(None)
        if len(fathers) > 1:
            for n, ln in enumerate(items, 1):
                ch = item_label_link(ln)
                if by_clause(ln) or (ch and people.get(ch, {}).get("father")):
                    continue
                warnings.append(
                    f"[R7] {p['rel']}: ## Children item {n} carries no 'By …' clause and no "
                    f"child link with a father, but {len(fathers)} fathers with person files "
                    f"({', '.join(sorted(fathers))}) pull this list — the site cannot place "
                    f"it, so it shows on every one of their pages. See guidance/unusual-families.md."
                )

        # R8: attribution written as a group header is invisible to the site's filter.
        headers = [h for h in (coparent_header_people(ln, resolve) for ln in
                               (p["section"] or "").splitlines()
                               if not re.match(r"^\s*\d+\.\s", ln)) if h]
        if len(headers) > 1 and not any(by_clause(ln) for ln in items):
            named = sorted({h for group in headers for h in group})
            if len(named) > 1:
                warnings.append(
                    f"[R8] {p['rel']}: ## Children is split into co-parent groups by header "
                    f"line ({', '.join(named)}), but the site reads attributions from the "
                    f"numbered items only — it pulls the whole list onto each father's page. "
                    f"Add a 'By …' clause to every item; see guidance/unusual-families.md."
                )

    checked = len(people)
    if warnings:
        sys.stderr.write(f"validate-children-storage: {len(warnings)} warning(s)\n")
        for w in warnings:
            sys.stderr.write(f"- {w}\n")
    if errors:
        sys.stderr.write(
            f"validate-children-storage: {len(errors)} error(s) across {checked} person files\n"
        )
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(
        f"validate-children-storage: ok ({checked} person files; lists on mothers, "
        f"fathers point, every child has a mother)"
        + (f" — {len(warnings)} warning(s)" if warnings else "")
    )


if __name__ == "__main__":
    main()
