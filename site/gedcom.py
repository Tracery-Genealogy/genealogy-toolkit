"""The whole public tree as a GEDCOM 5.5.1 file, for importing into other genealogy
programs (Ancestry, FamilySearch, MyHeritage, RootsMagic, Gramps).

  /family-tree.ged

Built from the same public maps as the site (vault._people_data with the excluded
people removed, hidden and private source notes already dropped), so it carries no
more than the site shows. A private (living or recent) person is a name, sex and
family links, nothing else, as on the site; GEDCOM files get uploaded to public
trees elsewhere, so this matters more here than on the site.

What each person carries:
  - NAME, SEX, and BIRT/DEAT dates from the note's frontmatter.
  - A birth, death or burial place when the Vital Information row is a plain
    place; anything less tidy ("Possibly 1865", a date with a plot number) stays
    in the person's note instead of being guessed at.
  - One NOTE: the summary, confidence, vital information and biography, as on the
    site's text export (family-history.md).
  - A citation to each of the person's public source notes, plus one to the
    family website itself.

No images: a GEDCOM file can only point at media files, not hold them.
"""
from __future__ import annotations

import datetime as _dt
import re

import config
import export
import vault

GEDCOM_PATH = "/family-tree.ged"

_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
           "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
_ISO = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_QUAL = {"abt": "ABT", "bef": "BEF", "aft": "AFT"}
_BET = re.compile(r"^bet\s+(\S+)\s+and\s+(\S+)$", re.I)
_DECADE = re.compile(r"^(\d{3})0s$")
_LINE_MAX = 200

# A Vital Information value is used as a place only when it reads as one: no
# digits (dates, plot numbers), no hedging, no lists.
_NOT_PLACE = re.compile(r"\d|;|\?|\(|\b(possibly|probably|likely|perhaps|unknown|"
                        r"according|between|circa|not|see)\b", re.I)
# A leading date on a Vital Information value ("1850-04-12, Example County",
# "About 1800, Example County", "October 4, 1901, Ohio"), dropped
# segment by segment before the rest is read as a place.
_DATE_SEG = re.compile(
    r"^(?:(?:abt|about|bef|before|aft|after|c\.|circa)\s+)?"
    r"(?:\d{4}(?:-\d{2}){0,2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
    r"(?:\s+\d{1,2})?|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    r"(?:\s+\d{4})?)$", re.I)


def _iso_date(s: str) -> str:
    m = _ISO.match(s)
    if not m:
        return ""
    y, mo, d = m.groups()
    if mo and not 1 <= int(mo) <= 12:
        return y
    if d:
        return f"{int(d)} {_MONTHS[int(mo) - 1]} {y}"
    if mo:
        return f"{_MONTHS[int(mo) - 1]} {y}"
    return y


def ged_date(raw) -> str:
    """A vault date (`1850-04-12`, `1850-04`, `1850`, `abt 1850`, `bef 1900-05`,
    `bet 1850 and 1855`, `1900s`) as a GEDCOM date; anything else as a date
    phrase in parentheses, which GEDCOM allows; "" when empty."""
    s = export._raw_date(raw)
    if not s:
        return ""
    if (out := _iso_date(s)):
        return out
    parts = s.split(None, 1)
    if len(parts) == 2 and parts[0].lower() in _QUAL and (d := _iso_date(parts[1])):
        return f"{_QUAL[parts[0].lower()]} {d}"
    if (m := _BET.match(s)) and (a := _iso_date(m.group(1))) and (b := _iso_date(m.group(2))):
        return f"BET {a} AND {b}"
    if (m := _DECADE.match(s)):
        return f"BET {m.group(1)}0 AND {m.group(1)}9"
    return f"({s.replace('(', '').replace(')', '')})"


def _value(text) -> str:
    """One GEDCOM line value: `@` doubled, whitespace runs single."""
    return re.sub(r"[ \t]+", " ", str(text or "")).replace("@", "@@").strip()


def _long(level: int, tag: str, text: str) -> list[str]:
    """A tag whose value may be long or span lines: CONT for each line break, CONC
    to split a long line (never at a space, which some readers drop)."""
    out = []
    for i, line in enumerate(str(text or "").split("\n")):
        line = _value(line)
        chunks = []
        while len(line) > _LINE_MAX:
            cut = _LINE_MAX
            while cut > 1 and (line[cut - 1] == " " or line[cut] == " "):
                cut -= 1
            chunks.append(line[:cut])
            line = line[cut:]
        chunks.append(line)
        for j, c in enumerate(chunks):
            if i == 0 and j == 0:
                out.append(f"{level} {tag} {c}".rstrip())
            else:
                out.append(f"{level + 1} {'CONC' if j else 'CONT'} {c}".rstrip())
    return out


def _name(d: dict) -> str:
    """`Given /Surname/`: the surname slashed where the name ends with it."""
    name = _value(d["name"]).replace("/", "")
    sur = _value(d.get("fm_surname") or "").replace("/", "")
    if sur and name.endswith(" " + sur):
        return f"{name[: -len(sur)].rstrip()} /{sur}/"
    if sur and name == sur:
        return f"/{sur}/"
    if " " in name:
        given, last = name.rsplit(" ", 1)
        return f"{given} /{last}/"
    return name


def _vital_rows(body: str) -> dict[str, str]:
    """The Vital Information table as {lower-cased field: value}, links resolved."""
    rows = {}
    for ln in export._vitals(body):
        field, _, value = ln[2:].partition(": ")
        rows.setdefault(field.strip().lower(), value.strip())
    return rows


def _place(value: str) -> str:
    segs = [s.strip() for s in (value or "").strip().rstrip(".").split(",")]
    while segs and _DATE_SEG.match(segs[0]):
        segs.pop(0)
    v = ", ".join(s for s in segs if s)
    if not v or v in ("—", "-") or _NOT_PLACE.search(v) or " or " in v:
        return ""
    return v


def _note_text(d: dict, secs: dict) -> str:
    parts = []
    desc = d["description"]
    if desc.replace("—", "").replace("-", "").strip():
        parts.append(desc)
    parts.append(f"Research confidence: {d['research_confidence']}.")
    vit = export._vitals(secs.get("vital information", ""))
    if vit:
        parts.append("Vital information:\n" + "\n".join(v[2:] for v in vit))
    bio = export._prose(secs.get("biography", ""))
    if bio:
        parts.append(bio)
    return "\n\n".join(parts)


def build_gedcom() -> str:
    people = export._ordered_people()
    public = vault._people_data()
    vault._ensure_sources_index()
    # Who researched it ([site].researched_by), else the family itself.
    host = config.RESEARCHED_BY or config.SITE_BRAND
    host_url = config.RESEARCHED_BY_URL or ""
    today = _dt.date.today()

    ids = {d["slug"]: f"@I{i}@" for i, d in enumerate(people, 1)}

    # Families from parent pairs: every child's (father, mother), single parents too.
    fams: dict[tuple, dict] = {}
    for d in people:
        f = d["father"] if d["father"] in ids else None
        m = d["mother"] if d["mother"] in ids else None
        if f or m:
            fams.setdefault((f, m), {"children": []})["children"].append(d["slug"])
    for i, key in enumerate(fams, 1):
        fams[key]["id"] = f"@F{i}@"
    famc = {c: fam["id"] for key, fam in fams.items() for c in fam["children"]}
    fams_of: dict[str, list[str]] = {}
    for (f, m), fam in fams.items():
        for p in (f, m):
            if p:
                fams_of.setdefault(p, []).append(fam["id"])

    # Source records: one for the website, one per public source note cited.
    source_ids: dict[str, str] = {}
    for d in people:
        if d["private"]:
            continue
        for e in vault.get_person_sources(d["slug"]):
            source_ids.setdefault(e["stem"], f"@S{len(source_ids) + 2}@")

    out = [
        "0 HEAD",
        "1 SOUR GENEALOGY_TOOLKIT",
        "2 NAME genealogy-toolkit",
        "1 DEST ANY",
        f"1 DATE {today.day} {_MONTHS[today.month - 1]} {today.year}",
        "1 SUBM @U1@",
        f"1 FILE {GEDCOM_PATH.lstrip('/')}",
        "1 GEDC",
        "2 VERS 5.5.1",
        "2 FORM LINEAGE-LINKED",
        "1 CHAR UTF-8",
        *_long(1, "NOTE", (
            f"{config.SITE_TITLE}"
            + (f", researched by {host}" if config.RESEARCHED_BY else "")
            + (f" ({host_url})" if host_url else "") + ". "
            "Living and recently born people carry their name and family links only. "
            "Every person cites the records behind them; the family website shows "
            "each record in full.")),
        "0 @U1@ SUBM",
        f"1 NAME {_value(host)}",
    ]
    if host_url:
        out += ["1 ADDR", f"2 WWW {host_url}"]

    for d in people:
        slug = d["slug"]
        out += [f"0 {ids[slug]} INDI", f"1 NAME {_name(d)}"]
        if d["sex"] in ("M", "F"):
            out.append(f"1 SEX {d['sex']}")
        if d["private"]:
            out.append("1 RESN privacy")
        else:
            post = vault._safe_load(str(d["path"]))
            fm = post.metadata
            secs = export._sections(post.content)
            rows = _vital_rows(secs.get("vital information", ""))
            for tag, date, place in (
                    ("BIRT", ged_date(fm.get("born")),
                     _place(rows.get("birthplace") or rows.get("born", ""))),
                    ("DEAT", ged_date(fm.get("died")),
                     _place(rows.get("death place") or rows.get("died", ""))),
                    ("BURI", "", _place(rows.get("burial", "")))):
                if date or place:
                    out.append(f"1 {tag}")
                    if date:
                        out.append(f"2 DATE {date}")
                    if place:
                        out.append(f"2 PLAC {_value(place)}")
            occ = rows.get("occupation", "")
            if occ and occ not in ("—", "-"):
                out += _long(1, "OCCU", occ)
            out += _long(1, "NOTE", _note_text(d, secs))
            out += ["1 SOUR @S1@", f"2 PAGE /person/{slug}"]
            for e in vault.get_person_sources(slug):
                out.append(f"1 SOUR {source_ids[e['stem']]}")
        if slug in famc:
            out.append(f"1 FAMC {famc[slug]}")
        for fid in fams_of.get(slug, ()):
            out.append(f"1 FAMS {fid}")
        if not d["private"]:  # a file name can carry a nickname
            out.append(f"1 REFN {_value(slug)}")

    for (f, m), fam in fams.items():
        out.append(f"0 {fam['id']} FAM")
        if f:
            out.append(f"1 HUSB {ids[f]}")
        if m:
            out.append(f"1 WIFE {ids[m]}")
        for c in fam["children"]:
            out.append(f"1 CHIL {ids[c]}")

    out += ["0 @S1@ SOUR",
            *_long(1, "TITL", f"{config.SITE_TITLE} family website"),
            *_long(1, "AUTH", host),
            *_long(1, "PUBL", f"{host}, {today.year}"
                   + (f", {host_url}" if host_url else "")),
            *_long(1, "NOTE", "Each person's page, with every record cited, is at the "
                   "path given as the citation's page, on the family website.")]
    notes = vault._notes_by_stem or {}
    for stem, sid in source_ids.items():
        e = notes[stem]
        out += [f"0 {sid} SOUR", *_long(1, "TITL", e["title"])]
        if e["citation"]:
            out += _long(1, "TEXT", e["citation"])
        bits = [x for x in (e["document_type"], e["date"], e["place"]) if x]
        if e.get("contributor"):
            bits.append(f"sent in by {e['contributor']}")
        bits.append(f"on the family website at {e['note_url']}")
        out += _long(1, "NOTE", "; ".join(bits))
        out.append(f"1 REFN {_value(stem)}")

    out.append("0 TRLR")
    return "\n".join(out) + "\n"
