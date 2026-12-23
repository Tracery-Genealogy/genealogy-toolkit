#!/usr/bin/env python3
"""Import a GEDCOM file into a vault: one person file per INDI, flat under People/.

Usage:
    python3 scripts/gedcom_to_vault.py tree.ged <vault-dir> [options]

    --dry-run          parse and report, write nothing
    --force            overwrite existing person files (default: skip them)
    --living-cutoff N  born after N with no death event -> life_status: living
                       (default 1940; match [privacy].birth_year_cutoff)

What it imports (deliberately minimal — names, dates, places, links):
  - INDI -> People/<Slug>.md from vault-templates/person.md: name, sex, born/died
    (GEDCOM dates converted to the vault date grammar; each event's place folded
    into its Born / Died cell), region resolved from the birthplace against
    site/regions.py (blank when no segment resolves), `father`/`mother` wikilinks via the FAMC family. A missing SEX tag
    is inferred from a HUSB/WIFE role (matching compute_sex pass 1). Slugs are deduplicated case-insensitively (macOS/Windows treat
    `JANE_DOE.md` and `Jane_Doe.md` as one file), and a redacted (living) child
    appears on a ## Children list only as `[[Slug|Living son]]` etc. All of this
    keeps a fresh import green under the guard sweep.
  - FAM  -> the children convention: the numbered ## Children list on the MOTHER,
    a pointer line on the father, marriage date/place on each spouse's Vital
    Information table. A family with children and a known father but no recorded
    mother gets a placeholder mother file ("Unknown Wife of <Father>", surname
    (Unknown), sex F) so every child still hangs off a mother.
  - SOUR -> citation lines in each cited person's Evidence, flagged for
    conversion to Grade-C source notes (the import can't judge naming/dedup).
  - Baptism, immigration, naturalization, burial, occupation and religion ->
    their Vital Information rows; a nickname -> the Full Name row. Notes, media
    references (files are not copied) and every other fact -> lines in Evidence,
    marked unverified. Nothing in an INDI record is dropped silently.
  - An adopted, foster or step child (PEDI, or Ancestry's _FREL/_MREL) gets no
    `father:`/`mother:` link, since those mean birth parents; the relationship is
    written in the child's Evidence and listed in the report.

What it leaves for curation (by design): `branch` (blank — the home page groups
blank branches under "Ancestors" until you assign them), `description`,
the person-status fields (`research_confidence: uncertain`, `research_status: unworked`,
`edge_mother`/`edge_father`), biographies,
and the nested People/<branch>/<surname>/ layout.
Run the guards after importing: validate_branch_side listing every unassigned
person is the expected starting state, not a failure.

Files are written flat (People/<Slug>.md); the web app renders that fine.
Runs on any Python 3.x, no third-party deps. GEDCOM must be UTF-8 (every major
site exports UTF-8; convert ANSEL files with another tool first).
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

# The place taxonomy (site/regions.py) is dependency-free, so the importer can
# resolve regions against it and never emit one validate_regions.py rejects.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "site"))
from regions import PLACES, REGION_ALIASES  # noqa: E402

_REGION_KEYS = set(PLACES)
# Case-insensitive lookup: canonical keys map to themselves, aliases to their key.
_REGION_LOOKUP = {k.casefold(): k for k in _REGION_KEYS}
_REGION_LOOKUP.update({a.casefold(): k for a, k in REGION_ALIASES.items()})

# ── GEDCOM parsing ─────────────────────────────────────────────────────────────

_LINE = re.compile(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?([A-Za-z0-9_]+)(?:\s(.*))?$")


class Node:
    __slots__ = ("tag", "xref", "value", "kids")

    def __init__(self, tag: str, xref: str | None, value: str):
        self.tag, self.xref, self.value, self.kids = tag, xref, value, []

    def first(self, *path: str) -> "Node | None":
        node = self
        for tag in path:
            node = next((k for k in node.kids if k.tag == tag), None)
            if node is None:
                return None
        return node

    def val(self, *path: str) -> str:
        n = self.first(*path)
        return (n.value or "").strip() if n else ""

    def all(self, tag: str) -> list["Node"]:
        return [k for k in self.kids if k.tag == tag]


def parse_gedcom(path: Path) -> list[Node]:
    """Parse a GEDCOM file into a list of level-0 record nodes."""
    roots: list[Node] = []
    stack: list[Node] = []  # stack[i] = current node at level i
    bad_lines = 0
    for raw in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not raw.strip():
            continue
        m = _LINE.match(raw)
        if not m:
            bad_lines += 1
            continue
        level, xref, tag, value = int(m.group(1)), m.group(2), m.group(3), m.group(4) or ""
        if tag == "CONT" and stack:
            stack[-1].value += "\n" + value
            continue
        if tag == "CONC" and stack:
            stack[-1].value += value
            continue
        node = Node(tag, xref, value)
        if level == 0:
            roots.append(node)
            stack = [node]
        else:
            del stack[min(level, len(stack)):]
            if not stack:  # malformed level jump; skip the orphan line
                bad_lines += 1
                continue
            stack[-1].kids.append(node)
            stack.append(node)
    if bad_lines:
        print(f"gedcom-to-vault: note: skipped {bad_lines} unparseable line(s)")
    return roots


# ── Date conversion (GEDCOM -> vault date grammar) ─────────────────────────────

# GEDCOM standard 3-letter months plus the full/short names Ancestry and other
# sites emit in practice ("12 April 1850", "SEPT 1900").
_MONTHS: dict[str, int] = {}
for _i, _names in enumerate([
    ("JAN", "JANUARY"), ("FEB", "FEBRUARY"), ("MAR", "MARCH"), ("APR", "APRIL"),
    ("MAY",), ("JUN", "JUNE"), ("JUL", "JULY"), ("AUG", "AUGUST"),
    ("SEP", "SEPT", "SEPTEMBER"), ("OCT", "OCTOBER"), ("NOV", "NOVEMBER"),
    ("DEC", "DECEMBER"),
]):
    for _n in _names:
        _MONTHS[_n] = _i + 1
_QUALS = {"ABT": "abt", "EST": "abt", "CAL": "abt", "BEF": "bef", "AFT": "aft"}


def _core_date(s: str) -> str | None:
    """'10 MAY 1866' -> 1866-05-10; 'MAY 1866' -> 1866-05; '1866' -> 1866."""
    m = re.fullmatch(r"(?:(\d{1,2})\s+)?(?:([A-Z]{3,9})\.?\s+)?(\d{4})", s.strip())
    if not m:
        return None
    day, mon, year = m.group(1), m.group(2), m.group(3)
    if mon and mon not in _MONTHS:
        return None
    if mon and day:
        return f"{year}-{_MONTHS[mon]:02d}-{int(day):02d}"
    if mon:
        return f"{year}-{_MONTHS[mon]:02d}"
    return None if day else year


def ged_date(raw: str) -> tuple[str, bool, str | None]:
    """GEDCOM date -> (vault value, needs-YAML-quotes, problem-or-None).

    Problems: 'year-only' (detail didn't parse, kept the year), 'unparsed'
    (no year found at all; value dropped).
    """
    # Parenthetical annotations inside dates ("7 Apr 1850 (Childbirth)") are
    # user notes, not date parts — drop them before parsing.
    s = re.sub(r"\([^)]*\)", " ", raw.upper())
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return "", False, None
    m = re.fullmatch(r"BET\.?\s+(.+?)\s+AND\s+(.+)", s)
    if m:
        y1 = re.search(r"\d{4}", m.group(1))
        y2 = re.search(r"\d{4}", m.group(2))
        if y1 and y2:
            return f"bet {y1.group()} and {y2.group()}", True, None
        return "", False, "unparsed"
    qual = ""
    m = re.match(r"(ABT|EST|CAL|BEF|AFT)\.?\s+(.*)", s)
    if m:
        qual, s = _QUALS[m.group(1)], m.group(2)
    core = _core_date(s)
    if core:
        return (f"{qual} {core}", True, None) if qual else (core, False, None)
    y = re.search(r"\d{4}", s)
    if y:
        val = f"{qual} {y.group()}" if qual else y.group()
        return val, bool(qual), "year-only"
    return "", False, "unparsed"


_MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July",
                "August", "September", "October", "November", "December")
_QUAL_WORDS = {"abt": "About", "bef": "Before", "aft": "After"}


def readable(vault_date: str) -> str:
    """A vault date written out for a reader, as Vital Information wants it:
    1915-08-22 -> 22 August 1915, 1915-08 -> August 1915, abt 1850 -> About 1850,
    bet 1850 and 1860 -> Between 1850 and 1860."""
    if not vault_date:
        return ""
    m = re.fullmatch(r"bet (\S+) and (\S+)", vault_date)
    if m:
        return f"Between {readable(m.group(1))} and {readable(m.group(2))}"
    m = re.fullmatch(r"(abt|bef|aft) (\S+)", vault_date)
    if m:
        return f"{_QUAL_WORDS[m.group(1)]} {readable(m.group(2))}"
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", vault_date)
    if m:
        month = _MONTH_NAMES[int(m.group(2)) - 1]
        return f"{int(m.group(3))} {month} {m.group(1)}" if m.group(3) else f"{month} {m.group(1)}"
    return vault_date


def _mid(text: str) -> str:
    """A written-out date inside a phrase ("m. about 1896"): its qualifier in lower case."""
    return re.sub(r"^(About|Before|After|Between) ", lambda m: m.group(1).lower() + " ", text)


def _year_of(vault_date: str) -> int | None:
    m = re.search(r"\d{4}", vault_date)
    return int(m.group()) if m else None


# ── Region from birthplace ─────────────────────────────────────────────────────

_US_STATES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR",
    "CALIFORNIA": "CA", "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE",
    "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID",
    "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS",
    "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
    "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS",
    "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY",
    "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK",
    "OREGON": "OR", "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC",
    "SOUTH DAKOTA": "SD", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT",
    "VERMONT": "VT", "VIRGINIA": "VA", "WASHINGTON": "WA", "WEST VIRGINIA": "WV",
    "WISCONSIN": "WI", "WYOMING": "WY", "DISTRICT OF COLUMBIA": "DC",
}
_USA = {"USA", "US", "U S A", "UNITED STATES", "UNITED STATES OF AMERICA"}
_CA_PROVINCES = {
    "ALBERTA": "AB", "BRITISH COLUMBIA": "BC", "MANITOBA": "MB", "NEW BRUNSWICK": "NB",
    "NEWFOUNDLAND": "NL", "NEWFOUNDLAND AND LABRADOR": "NL", "NOVA SCOTIA": "NS",
    "NORTHWEST TERRITORIES": "NT", "NUNAVUT": "NU", "ONTARIO": "ON",
    "PRINCE EDWARD ISLAND": "PE", "QUEBEC": "QC", "QUÉBEC": "QC", "SASKATCHEWAN": "SK",
    "YUKON": "YT",
}


def region_from_place(plac: str) -> str:
    """Birthplace -> a region key from site/places.tsv, or "" when none resolves.

    A US or Canadian place gives its 2-letter state or province; anything else
    tries each place segment from the broadest down ("Mainz, Rheinland, Allemagne"
    -> Germany via the alias table). An unrecognized place leaves the region blank
    (= not yet researched) rather than writing a value validate_regions.py would
    reject."""
    raw = _raw_region(plac)
    if raw in _REGION_KEYS:
        return raw
    for seg in reversed([p.strip(" .") for p in plac.split(",")]):
        key = _REGION_LOOKUP.get(seg.casefold())
        if key:
            return key
    return ""


def _raw_region(plac: str) -> str:
    """The place's state or province code, or its last segment, before taxonomy resolution."""
    parts = [p.strip() for p in plac.split(",") if p.strip()]
    if not parts:
        return ""
    last = re.sub(r"[.\s]+", " ", parts[-1].upper()).strip()
    if last in _USA:
        for seg in reversed(parts[:-1]):
            seg_u = seg.upper().strip(". ")
            if seg_u in _US_STATES:
                return _US_STATES[seg_u]
            if re.fullmatch(r"[A-Z]{2}", seg_u) and seg_u in _US_STATES.values():
                return seg_u
        return ""
    if last == "CANADA":
        for seg in reversed(parts[:-1]):
            seg_u = seg.upper().strip(". ")
            if seg_u in _CA_PROVINCES:
                return _CA_PROVINCES[seg_u]
            if seg_u in _CA_PROVINCES.values():
                return seg_u
        return "Canada"
    if last in _US_STATES:
        return _US_STATES[last]
    if last in _CA_PROVINCES:
        return _CA_PROVINCES[last]
    if re.fullmatch(r"[A-Z]{2}", last) and last in _US_STATES.values():
        return last
    country = parts[-1].strip(". ")
    return country.title() if country.isupper() else country


# ── Person model ───────────────────────────────────────────────────────────────

class Person:
    def __init__(self, xref: str):
        self.xref = xref
        self.name = "Unknown"
        self.surname = ""          # heritable surname from the NAME slashes
        self.sex = "unknown"
        self.born = self.died = ""      # vault-grammar values
        self.born_q = self.died_q = False   # need YAML quotes
        self.birthplace = self.deathplace = ""
        self.region = ""
        self.father: str | None = None  # slug
        self.mother: str | None = None  # slug
        self.spouses: list[tuple[str, str, str]] = []  # (slug, m_date, m_place)
        self.sources: list[str] = []
        self.life_status = "unknown"
        self.slug = ""
        self.placeholder = False
        self.private = False  # the site redacts them (see _vault.is_private)
        self.children: list[str] = []       # slugs, mothers only (canonical list)
        self.pointer_mothers: list[str] = []  # slugs, fathers only
        self.nickname = ""
        self.rows: dict[str, str] = {}      # extra canonical Vital rows (label -> value)
        self.notes: list[str] = []          # Evidence lines: notes, media, other facts
        self.not_birth: list[tuple[str, list[str]]] = []  # (relationship, parent xrefs)


def parse_name(indi: Node) -> tuple[str, str]:
    """(display name, heritable surname) from the first NAME record."""
    n = indi.first("NAME")
    raw = (n.value or "").strip() if n else ""
    m = re.search(r"/([^/]*)/", raw)
    surname = m.group(1).strip() if m else ""
    display = re.sub(r"\s+", " ", raw.replace("/", " ")).strip()
    if not surname and n:
        surname = n.val("SURN")
    if not display and n:
        display = re.sub(r"\s+", " ", f'{n.val("GIVN")} {n.val("SURN")}').strip()
    return display or "Unknown", surname


def slugify(name: str) -> str:
    s = re.sub(r"[^\w\s-]", "", name, flags=re.UNICODE)
    s = re.sub(r"[\s-]+", "_", s.strip())
    return s or "Unknown"


def source_citation(node: Node, sours: dict[str, Node]) -> str | None:
    """A SOUR citation node -> one human-readable citation string."""
    val = (node.value or "").strip()
    page = node.val("PAGE")
    if val.startswith("@"):
        rec = sours.get(val)
        if rec is None:
            return None
        title = re.sub(r"\s+", " ", rec.val("TITL")).strip() or f"GEDCOM source {val}"
        return f"{title}, {page}" if page else title
    text = re.sub(r"\s+", " ", val).strip()
    return f"{text}, {page}" if text and page else (text or None)


# ── Everything else in an INDI record ──────────────────────────────────────────

# Events and attributes with a canonical Vital Information row (validate_vitals.py).
_ROW_TAGS = {"BAPM": "Baptized", "CHR": "Baptized", "IMMI": "Immigrated",
             "NATU": "Naturalized", "BURI": "Burial", "OCCU": "Occupation",
             "RELI": "Faith"}
# Read elsewhere in build_people, or bookkeeping with nothing to say about a life.
_HANDLED = {"NAME", "SEX", "BIRT", "DEAT", "FAMC", "FAMS", "SOUR", "NOTE", "OBJE",
            "CHAN", "RIN", "UID", "_UID", "_APID", "RFN", "AFN", "REFN", "_UPD",
            "SUBM", "RESN", "_FSFTID", "_PRIM", "_PHOTO", "SSN"}
_LABELS = {"RESI": "Residence", "EMIG": "Emigrated", "CENS": "Census", "EDUC": "Education",
           "GRAD": "Graduated", "RETI": "Retired", "PROB": "Probate", "WILL": "Will",
           "DSCR": "Description", "TITL": "Title", "NATI": "Nationality",
           "CONF": "Confirmed", "ADOP": "Adopted", "DIV": "Divorced", "ORDN": "Ordained",
           "_MILT": "Military", "_MDCL": "Medical", "BIRT": "Born", "DEAT": "Died"}


def _one_line(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def note_text(node: Node, notes: dict[str, Node]) -> str:
    """A NOTE node's text, following a pointer to a NOTE record."""
    val = (node.value or "").strip()
    if val.startswith("@") and val.endswith("@"):
        rec = notes.get(val)
        val = rec.value if rec else ""
    return _one_line(val)


def event_text(node: Node, raw_date: bool = False) -> str:
    """An event or attribute as one line: its value, date and place. A Vitals row
    takes the vault's date grammar; an Evidence line keeps the date as written."""
    d = node.val("DATE")
    date = (d.lower() if raw_date else readable(ged_date(d)[0])) if d else ""
    parts = [_one_line(node.value) if node.value and not node.value.startswith("@") else "",
             date, _one_line(node.val("PLAC")).strip(" ,")]
    return ", ".join(x for x in parts if x and x.upper() != "Y")


def _cell(s: str) -> str:
    """A table cell: a pipe would end the cell early."""
    return s.replace("|", "\\|")


# ── Person-file rendering ──────────────────────────────────────────────────────

def _y(value: str, quoted: bool) -> str:
    """A frontmatter scalar in the vault's YAML style."""
    if not value:
        return ""
    if quoted:
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return value


def _ystr(value: str) -> str:
    return _y(value, True) if value else ""


def _link(slug: str, people: dict[str, Person]) -> str:
    """[[Slug]] (aliased when the slug isn't just the name with underscores)."""
    name = people[slug].name
    return f"[[{slug}]]" if slug == slugify(name) else f"[[{slug}|{name}]]"


def render_person(p: Person, people: dict[str, Person], today: str) -> str:
    # Emitted in the canonical person-frontmatter order (vault-templates/person.md);
    # fields the importer never populates (aliases, attributes, avatar) are omitted.
    def _pstat(stem):
        # Every parent edge starts `unassessed`: a GEDCOM is one compiled tree, which
        # is a lead, not proof (guidance/conventions.md), and `unassessed` is allowed
        # with a link or without one (validate_relationships.py).
        return "unassessed"
    fm = ["---", "type: person", f"name: {_ystr(p.name)}"]
    fm.append(f"surname: {_ystr(p.surname or '(Unknown)')}")
    fm.append("branch:")
    fm.append(f"life_status: {p.life_status}")
    fm.append(f"born: {_y(p.born, p.born_q)}".rstrip())
    fm.append(f"died: {_y(p.died, p.died_q)}".rstrip())
    fm.append(f"sex: {p.sex}")
    fm.append(f"region: {_ystr(p.region)}".rstrip())
    fm.append('description: "—"')
    fm.append(f'mother: {_ystr(f"[[{p.mother}]]") if p.mother else ""}'.rstrip())
    fm.append(f'father: {_ystr(f"[[{p.father}]]") if p.father else ""}'.rstrip())
    fm.append(f"edge_mother: {_pstat(p.mother)}")
    fm.append(f"edge_father: {_pstat(p.father)}")
    fm.append("research_confidence: uncertain")
    fm.append("research_status: unworked")
    fm.append("---")

    src = "GEDCOM import"
    dash = "—"
    def _event(date: str, place: str) -> str:
        # Born / Died carry date AND place in one cell (validate_vitals.py).
        return ", ".join(x for x in (readable(date), place) if x) or dash

    full = p.name
    if p.nickname:
        sur = p.surname if p.surname and p.name.endswith(" " + p.surname) else ""
        full = (f'{p.name[:-len(sur)].strip()} "{p.nickname}" {sur}' if sur
                else f'{p.name} "{p.nickname}"')
    x = p.rows
    rows = [("Full Name", full)]
    rows.append(("Born", _event(p.born, p.birthplace)))
    rows += [(k, x[k]) for k in ("Baptized", "Immigrated", "Naturalized") if k in x]
    rows.append(("Died", _event(p.died, p.deathplace)))
    rows.append(("Burial", x.get("Burial", dash)))  # Tier 1: always present (validate_vitals.py)
    rows.append(("Father", _link(p.father, people) if p.father else dash))
    rows.append(("Mother", _link(p.mother, people) if p.mother else dash))
    # Two or more marriages are numbered in marriage order (validate_vitals.py).
    spouses = sorted(p.spouses, key=lambda s: _year_of(s[1]) or 9999)
    for i, (sp, mdate, mplace) in enumerate(spouses, 1):
        detail = ", ".join(x for x in (f"m. {_mid(readable(mdate))}" if mdate else "", mplace) if x)
        label = f"Spouse ({i})" if len(spouses) > 1 else "Spouse"
        rows.append((label, _link(sp, people) + (f" ({detail})" if detail else "")))
    if not spouses:
        rows.append(("Spouse", dash))
    rows += [(k, x[k]) for k in ("Occupation", "Faith") if k in x]
    table = ["| Field | Value | Source |", "|---|---|---|"]
    table += [f"| {f} | {_cell(v)} | {dash if v == dash else src} |" for f, v in rows]
    not_birth = []
    for rel, slugs in p.not_birth:
        names = " and ".join(_link(s, people) for s in slugs)
        not_birth.append(f"- {rel.capitalize()} by {names}, per the GEDCOM. Not linked as "
                         "parents: `father:` and `mother:` name birth parents.")

    if p.children:
        kids = []
        for i, ch in enumerate(p.children, 1):
            c = people[ch]
            if c.private:
                # A redacted child is never named on a published list (guard R9):
                # alias the link and withhold the dates.
                kin = {"M": "son", "F": "daughter"}.get(c.sex, "child")
                kids.append(f"{i}. **[[{ch}|Living {kin}]]** — b. {dash}, d. {dash}; "
                            "details withheld. [GEDCOM import]")
                continue
            # A linked child carries no dates: the site shows the child's own.
            kids.append(f"{i}. **{_link(ch, people)}** — *unknown*. [GEDCOM import]")
        children = "\n".join(kids)
    elif p.pointer_mothers:
        children = "\n".join(
            f"_Children recorded under {_link(m, people)}._" for m in p.pointer_mothers)
    else:
        children = "_Children not yet researched._"

    body = [
        f"# {p.name}", "",
        "## Vital Information", "",
        *table, "",
        "## Biography", "",
        "_Biography not yet written._", "",
        "## Children", "",
        children, "",
        "## Evidence", "",
        "### Identification", "",
        f"- {today}: imported from GEDCOM; facts not yet verified against original sources.",
        # GEDCOM SOUR citations land here as plain text: the source model wants
        # each as a Grade-C source note, but minting notes (naming, dedup,
        # people: assembly) is research-time judgment, not import mechanics.
        *([f"- Imported GEDCOM citation (convert to a source note): {s}" for s in p.sources]),
        *not_birth,
        *([f"- Imported from GEDCOM, unverified: {n}" for n in p.notes]),
        "",
        "### Open Questions", "",
        "- Verify the imported vital facts against original records.", "",
    ]
    return "\n".join(fm) + "\n\n" + "\n".join(body)


# ── Import driver ──────────────────────────────────────────────────────────────

def build_people(roots: list[Node], cutoff: int,
                 existing_stems: set[str] | None = None,
                 existing_flat: dict[str, tuple[str, int | None]] | None = None,
                 ) -> tuple[dict[str, Person], dict, list[str]]:
    existing_stems = existing_stems or set()
    existing_flat = existing_flat or {}
    indis = {r.xref: r for r in roots if r.tag == "INDI" and r.xref}
    fams = {r.xref: r for r in roots if r.tag == "FAM" and r.xref}
    sours = {r.xref: r for r in roots if r.tag == "SOUR" and r.xref}
    notes = {r.xref: r for r in roots if r.tag == "NOTE" and r.xref}
    date_notes: list[str] = []

    people: dict[str, Person] = {}  # xref -> Person (placeholders get pseudo-xrefs)
    for xref, indi in indis.items():
        p = Person(xref)
        p.name, p.surname = parse_name(indi)
        sex = indi.val("SEX").upper()
        p.sex = sex if sex in ("M", "F") else "unknown"
        for event, attr in (("BIRT", "born"), ("DEAT", "died")):
            ev = indi.first(event)
            if ev is None:
                continue
            val, quoted, note = ged_date(ev.val("DATE"))
            setattr(p, attr, val)
            setattr(p, attr + "_q", quoted)
            if note:
                date_notes.append(f"{p.name}: {event} {ev.val('DATE')!r} -> {val or '(dropped)'}")
            plac = re.sub(r"\s+", " ", ev.val("PLAC")).strip(" ,")
            if event == "BIRT":
                p.birthplace = plac
                p.region = region_from_place(plac)
            else:
                p.deathplace = plac
        # Living inference: a death event (even undated) means deceased; born
        # after the cutoff with no death event means treated-as-living.
        if indi.first("DEAT") is not None:
            p.life_status = "deceased"
        else:
            y = _year_of(p.born)
            p.life_status = "living" if y and y > cutoff else "unknown"
        # Mirrors _vault.is_private: living, or born after the cutoff with no death.
        p.private = p.life_status == "living" or bool(
            not p.died and _year_of(p.born) and _year_of(p.born) > cutoff)
        # Source citations: person-level and event-level SOUR references.
        seen = set()
        for node in [*indi.all("SOUR"),
                     *(indi.first("BIRT").all("SOUR") if indi.first("BIRT") else []),
                     *(indi.first("DEAT").all("SOUR") if indi.first("DEAT") else [])]:
            cite = source_citation(node, sours)
            if cite and cite not in seen:
                seen.add(cite)
                p.sources.append(cite)
        # Everything else in the record: a canonical Vitals row where there is one,
        # else a line in Evidence, so the import drops nothing silently.
        p.nickname = _one_line(indi.val("NAME", "NICK") or indi.val("NICK"))
        for node in indi.kids:
            tag = node.tag
            for sub in node.all("NOTE") if tag != "NOTE" else []:
                if note_text(sub, notes):
                    p.notes.append(f"note ({_LABELS.get(tag) or _ROW_TAGS.get(tag) or tag}): "
                                   f"{note_text(sub, notes)}")
            if tag in _ROW_TAGS and _ROW_TAGS[tag] not in p.rows and event_text(node):
                p.rows[_ROW_TAGS[tag]] = event_text(node)
                for s in node.all("SOUR"):
                    cite = source_citation(s, sours)
                    if cite and cite not in seen:
                        seen.add(cite)
                        p.sources.append(cite)
            elif tag == "NOTE":
                if note_text(node, notes):
                    p.notes.append(f"note: {note_text(node, notes)}")
            elif tag == "OBJE":
                f, title = node.val("FILE"), _one_line(node.val("TITL") or node.val("FILE", "TITL"))
                if f or title:
                    p.notes.append("media (file not copied): " + " — ".join(x for x in (f, title) if x))
            elif tag not in _HANDLED and tag != "NICK" and (tag in _ROW_TAGS or event_text(node)):
                label = _one_line(node.val("TYPE")) or _LABELS.get(tag, tag)
                p.notes.append(f"{label}: {event_text(node, raw_date=True) or 'yes'}")
        people[xref] = p

    # Birth or not, per child and family: FAMC.PEDI (GEDCOM 5.5.1) on the child,
    # or Ancestry's _FREL/_MREL under the family's CHIL line.
    def _kind(v: str) -> str:
        v = (v or "").strip().lower()
        return "" if v in ("", "birth", "natural", "biological") else v
    pedigree: dict[tuple[str, str], tuple[str, str]] = {}  # (child, fam) -> (father, mother)
    for xref, indi in indis.items():
        for famc in indi.all("FAMC"):
            k = _kind(famc.val("PEDI"))
            if k:
                pedigree[(xref, (famc.value or "").strip())] = (k, k)
    for fx, fam in fams.items():
        for c in fam.all("CHIL"):
            f, m = _kind(c.val("_FREL")), _kind(c.val("_MREL"))
            if f or m:
                pedigree[((c.value or "").strip(), fx)] = (f, m)

    # Slugs: name, then name_birthyear, then a numeric suffix. The vault's EXISTING
    # stems are pre-claimed: wikilinks resolve by basename, so an import must never
    # produce a stem that already belongs to a DIFFERENT person anywhere under
    # People/ — that silently rewires relationships (or, nested, duplicates a
    # basename). The one exception: an existing FLAT file whose name and birth year
    # match is treated as the same person re-imported, so it keeps its slug and the
    # skip/--force logic applies to it.
    # Stems are compared CASE-FOLDED: macOS and Windows filesystems are
    # case-insensitive, so `JANE_DOE.md` and `Jane_Doe.md` are one file there and
    # the second write would silently replace the first person.
    taken: set[str] = {s.casefold() for s in existing_stems}
    # (name, birth year) -> existing flat stem, so a re-imported person finds the
    # stem a previous import gave them even when it carries a collision suffix.
    identity_to_stem = {ident: stem for stem, ident in existing_flat.items()}
    claimed: set[str] = set()  # stems already given to someone in THIS import

    def assign_slug(p: Person) -> None:
        base = slugify(p.name)
        prior = identity_to_stem.get((p.name, _year_of(p.born)))
        if prior and prior.casefold() not in claimed:
            p.slug = prior
            taken.add(prior.casefold())
            claimed.add(prior.casefold())
            return
        slug = base
        if slug.casefold() in taken:
            y = _year_of(p.born)
            if y and f"{base}_{y}".casefold() not in taken:
                slug = f"{base}_{y}"
        n = 2
        while slug.casefold() in taken:
            slug = f"{base}_{n}"
            n += 1
        taken.add(slug.casefold())
        claimed.add(slug.casefold())
        p.slug = slug

    for p in people.values():
        assign_slug(p)
    slug_of = {xref: p.slug for xref, p in people.items()}

    # Families: parent links, spouse rows, the children convention.
    placeholders = 0
    for fx, fam in fams.items():
        husb, wife = fam.val("HUSB"), fam.val("WIFE")
        chil = [c.value.strip() for c in fam.all("CHIL") if c.value and c.value.strip() in people]
        husb = husb if husb in people else ""
        wife = wife if wife in people else ""
        # A missing SEX tag on a spouse is inferred from the family role — the
        # same rule as compute_sex pass 1, so the import passes its --check.
        if husb and people[husb].sex == "unknown":
            people[husb].sex = "M"
        if wife and people[wife].sex == "unknown":
            people[wife].sex = "F"
        mother_slug = slug_of.get(wife)
        if chil and husb and not wife:
            # Placeholder mother so every sibship hangs off a mother (guard R2).
            ph = Person(f"PH:{fx}")
            ph.name = f"Unknown Wife of {people[husb].name}"
            ph.surname = "(Unknown)"
            ph.sex = "F"
            ph.placeholder = True
            assign_slug(ph)
            people[ph.xref] = ph
            slug_of[ph.xref] = ph.slug
            wife = ph.xref
            mother_slug = ph.slug
            placeholders += 1
        marr = fam.first("MARR")
        mdate = ged_date(marr.val("DATE"))[0] if marr else ""
        mplace = re.sub(r"\s+", " ", marr.val("PLAC")).strip(" ,") if marr else ""
        if husb and wife:
            # Both sides get a Spouse row — placeholders included, so the
            # placeholder's file links her husband back (spouse reciprocity).
            people[husb].spouses.append((slug_of[wife], mdate, mplace))
            people[wife].spouses.append((slug_of[husb], mdate, mplace))
        for cx in chil:
            child = people[cx]
            fk, mk = pedigree.get((cx, fx), ("", ""))
            if child.father is None and husb and not fk:
                child.father = slug_of[husb]
            if child.mother is None and wife and not mk:
                child.mother = slug_of[wife]
            kinds = {}
            if husb and fk:
                kinds.setdefault(fk, []).append(slug_of[husb])
            if wife and mk and not people[wife].placeholder:
                kinds.setdefault(mk, []).append(slug_of[wife])
            child.not_birth += list(kinds.items())
            for kind, slugs in kinds.items():
                for s in slugs:
                    parent = next(q for q in people.values() if q.slug == s)
                    parent.notes.append(f"{kind} child: [[{child.slug}]], per the GEDCOM "
                                        "(not a birth child, so not on the Children list)")
        if chil and wife:
            # Children convention: a child appears only on the list of the mother
            # their `mother:` names (first family wins for a child in two FAMs) —
            # never on two mothers' lists at once.
            people[wife].children.extend(
                slug_of[c] for c in chil if people[c].mother == slug_of[wife])
        if chil and husb and mother_slug and mother_slug not in people[husb].pointer_mothers:
            people[husb].pointer_mothers.append(mother_slug)

    # Order each mother's list by birth year (unknown years last, GEDCOM order kept).
    by_slug = {p.slug: p for p in people.values()}
    for p in people.values():
        if p.children:
            p.children = list(dict.fromkeys(p.children))
            p.children.sort(key=lambda s: _year_of(by_slug[s].born) or 9999)

    counts = {
        "indi": len(indis), "fam": len(fams), "sour": len(sours),
        "placeholders": placeholders,
    }
    return people, counts, date_notes


def main() -> None:
    ap = argparse.ArgumentParser(description="Import a GEDCOM file into a vault's People/ folder.")
    ap.add_argument("gedcom", help="the .ged file to import")
    ap.add_argument("vault", help="the vault folder (files go to <vault>/People/)")
    ap.add_argument("--dry-run", action="store_true", help="parse and report, write nothing")
    ap.add_argument("--force", action="store_true", help="overwrite existing person files")
    ap.add_argument("--living-cutoff", type=int, default=1940, metavar="N",
                    help="born after N with no death event -> living (default 1940)")
    args = ap.parse_args()

    ged = Path(args.gedcom).expanduser()
    if not ged.is_file():
        sys.exit(f"error: {ged} not found")
    vault = Path(args.vault).expanduser()
    if not vault.is_dir():
        # A typo'd path would silently spawn an orphan People/ tree.
        sys.exit(f"error: vault folder {vault} does not exist — create it first "
                 f"(scripts/init_vault.py) or check the path")
    people_dir = vault / "People"

    # Existing person files: every stem is reserved (a colliding import must get a
    # disambiguated slug, never rewire links to a stranger); flat files also carry
    # their identity so a re-import of the same person keeps its slug.
    existing_stems: set[str] = set()
    existing_flat: dict[str, tuple[str, int | None]] = {}
    if people_dir.is_dir():
        for f in people_dir.rglob("*.md"):
            existing_stems.add(f.stem)
            if f.parent == people_dir:
                m = re.match(r"^---\n(.*?)\n---", f.read_text(encoding="utf-8", errors="replace"), re.S)
                fm = m.group(1) if m else ""
                nm = re.search(r'^name:[ \t]*"?([^"\n]*)"?[ \t]*$', fm, re.M)
                bm = re.search(r"^born:.*?(\d{4})", fm, re.M)  # first year, any form ("abt 1870")
                existing_flat[f.stem] = ((nm.group(1).strip() if nm else ""),
                                         (int(bm.group(1)) if bm else None))

    roots = parse_gedcom(ged)
    people, counts, date_notes = build_people(roots, args.living_cutoff,
                                              existing_stems, existing_flat)
    if not people:
        sys.exit("error: no INDI records found — is this a GEDCOM 5.5.x file?")

    today = datetime.date.today().isoformat()
    written = skipped = 0
    for p in sorted(people.values(), key=lambda p: p.slug):
        path = people_dir / f"{p.slug}.md"
        if path.exists() and not args.force:
            skipped += 1
            continue
        if not args.dry_run:
            people_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(render_person(p, {q.slug: q for q in people.values()}, today),
                            encoding="utf-8")
        written += 1

    status = {"living": 0, "deceased": 0, "unknown": 0}
    for p in people.values():
        status[p.life_status] += 1

    everyone = sorted(people.values(), key=lambda p: p.slug)
    living = [p for p in everyone if p.private]
    renamed = [p for p in everyone if not p.placeholder and p.slug != slugify(p.name)]
    not_birth = [p for p in everyone if p.not_birth]
    carried = sum(len(p.notes) for p in everyone)
    verb = "would write" if args.dry_run else "wrote"
    print(f"gedcom-to-vault: parsed {counts['indi']} INDI, {counts['fam']} FAM, "
          f"{counts['sour']} SOUR from {ged.name}")
    print(f"  {verb} {written} person files to {people_dir}/ "
          f"(incl. {counts['placeholders']} placeholder mothers)"
          + (f"; skipped {skipped} existing (use --force to overwrite)" if skipped else ""))
    print(f"  life_status: {status['living']} living, {status['deceased']} deceased, "
          f"{status['unknown']} unknown (cutoff {args.living_cutoff})")
    if living:
        print(f"  private on the site (living, or born after {args.living_cutoff} with no death): "
              + ", ".join(p.name for p in living))
    if renamed:
        print("  names shared by more than one person, told apart by file name: "
              + ", ".join(f"{p.name} -> {p.slug}" for p in renamed))
    if not_birth:
        print("  not linked to these parents (adopted, foster or step; noted in Evidence): "
              + ", ".join(p.name for p in not_birth))
    if carried:
        print(f"  {carried} notes, media references and other facts written to Evidence, "
              "marked unverified (media files are not copied)")
    if date_notes:
        print(f"  {len(date_notes)} date(s) simplified or dropped:")
        for n in date_notes[:20]:
            print(f"    - {n}")
        if len(date_notes) > 20:
            print(f"    ... and {len(date_notes) - 20} more")
    expected = counts["indi"] + counts["placeholders"]
    if written + skipped != expected:
        print(f"  WARNING: {expected} people parsed but {written + skipped} accounted for")
    print("  next: set [people].focal in your site config to your focal slugs, then start"
          "\n  the site. branch/region/description are curation fields; run the guards to"
          "\n  see the curation worklist (validate_branch_side flags unassigned branches).")


if __name__ == "__main__":
    main()
