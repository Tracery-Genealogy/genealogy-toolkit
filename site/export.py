"""The whole public tree as two plain-text files, for reading by AI assistants.

A website is built for people: answering a question about the whole tree from it
means opening hundreds of pages. These two files carry the same public content in
one download each, so a reader can upload a file to an AI assistant (or point one
at the URL) and ask questions across every person at once.

  /family-tree.md     one table row per person: dates, branch, generation,
                      region, parents, confidence, summary. Small enough for any
                      assistant.
  /family-history.md  the same people with their vital information and
                      biography, plus a list of the context and hypothesis notes.

Both are built from the same public maps as the site itself (vault._people_data
with the excluded people removed, the hidden-note filters already applied), so
they cannot carry more than the site shows: a private (living) person is a name
and parent links, nothing else, exactly as on the site. Inline citations are
dropped (each person's page lists their sources) and the Evidence section is left
out; it is research working, and roughly doubles the size.
"""
from __future__ import annotations

import datetime as _dt
import re

import config
import vault

TREE_PATH = "/family-tree.md"
HISTORY_PATH = "/family-history.md"

# Sections of a person note that the full file carries, in note order.
_KEEP_SECTIONS = ("vital information", "biography")
_H2_SPLIT = re.compile(r"(?m)^## +")
_TABLE_ROW = re.compile(r"^\|(.+)\|\s*$")
_EMBED = re.compile(r"!\[\[[^\]]*\]\]")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_BLANK_RUN = re.compile(r"\n{3,}")


def _cell(text) -> str:
    """One markdown-table cell: no pipes or line breaks."""
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()


def _raw_date(val) -> str:
    return str(val or "").strip().strip('"').strip("'")


def _ordered_people() -> list[dict]:
    """Public people, nearest generation first: the focal people, then each
    generation of ancestors, then the relatives with no generation number.
    Within a generation, by branch order, then name."""
    branch_rank = {b: i for i, b in enumerate(vault.BRANCH_ORDER)}
    def key(d):
        g = d["generations_back"]
        return (g is None, g if g is not None else 0,
                branch_rank.get(d["branch"], len(branch_rank)), d["name"])
    return sorted(vault._people_data().values(), key=key)


def _strip_links(text: str) -> str:
    """Wikilinks to plain text for an export: a person or topic note becomes its
    name, a citation to a source note disappears, and a link to a private note
    vanishes the same way it does on the site (its stem can name a living person)."""
    vault._ensure_sources_index()
    vault._ensure_topic_index()
    people = vault._people_data()
    dropped = False

    def repl(m: re.Match) -> str:
        nonlocal dropped
        stem, alias = m.group(1), m.group(2)
        if stem in people:
            return alias or people[stem]["name"]
        if (vault._notes_by_stem or {}).get(stem) or stem in vault._setaside_notes:
            if alias:  # an aliased source link is prose, not a citation
                return alias
            dropped = True
            return ""
        if stem in vault._private_source_stems or stem in vault._private_topic_stems:
            dropped = True
            return alias or ""
        return alias or stem.replace("_", " ")

    out = vault._WIKILINK_ALIAS.sub(repl, text)
    return vault._tidy_after_drop(out) if dropped else out


def _sections(content: str) -> dict[str, str]:
    """A note body's `## ` sections by lower-cased heading."""
    out = {}
    for chunk in _H2_SPLIT.split(content)[1:]:
        head, _, body = chunk.partition("\n")
        out[head.strip().lower()] = body
    return out


def _vitals(body: str) -> list[str]:
    """The Vital Information table as `- Field: Value` lines, empty rows dropped.
    The table's third column (the citations) is not carried."""
    lines = []
    for ln in body.splitlines():
        # Links first: an aliased one ([[Stem\|Name]]) carries a pipe of its own.
        m = _TABLE_ROW.match(_strip_links(ln).strip())
        if not m:
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        if len(cells) < 2 or set(cells[0]) <= set("-: ") or cells[0].lower() == "field":
            continue
        value = cells[1]
        if value.replace("—", "").replace("-", "").strip():
            lines.append(f"- {cells[0]}: {value}")
    return lines


def _prose(body: str) -> str:
    text = _COMMENT.sub("", _EMBED.sub("", body))
    text = _strip_links(text)
    return _BLANK_RUN.sub("\n\n", text).strip()


def _header(title: str, people: list[dict], lines: list[str]) -> list[str]:
    private = sum(1 for d in people if d["private"])
    today = _dt.date.today().isoformat()
    return [
        f"# {config.SITE_TITLE}: {title}",
        "",
        f"Generated {today} from the family-history website. "
        f"{len(people)} people, {private} of them living or recent and shown by name only.",
        "",
        *lines,
        "",
    ]


_LEGEND = [
    "How to read it:",
    "- ID is the person's identifier. Father and Mother give the parent's ID; "
    "follow them to climb the tree. On the website a person's page is at /person/ID.",
    "- Dates are YYYY-MM-DD when exact, YYYY-MM or YYYY when partly known, "
    "otherwise qualified: abt (about), bef (before), aft (after), bet (between).",
    "- Gen is generations back from the people the tree is built around "
    "(0 = them, 1 = parents, 2 = grandparents). Relatives such as an ancestor's "
    "siblings share that ancestor's generation.",
    "- Direct is \"yes\" for those people and their direct ancestors; other rows are "
    "relatives. Count only direct rows when asking about ancestry.",
    "- Region is the birthplace, or a migration chain with arrows "
    "(\"Sweden → NY\" = born in Sweden, later in New York). US states are postal codes.",
    "- Confidence is how well this person's own identity and facts are established: "
    "confirmed, probable, or uncertain.",
    "- Living or recently born people show their name and parents only.",
    "- This is family-tree research, not DNA. Where a line has no parents listed, "
    "the research has not yet found them.",
]


def build_tree_md() -> str:
    """The compact file: one table row per public person."""
    people = _ordered_people()
    direct = vault._direct_line_slugs()
    public = vault._people_data()
    out = _header("family tree as text", people, [
        "One row per person. A companion file, family-history.md, adds each "
        "person's vital information and biography.",
        "",
        *_LEGEND,
    ])
    out += ["| ID | Name | Sex | Born | Died | Branch | Gen | Direct | Region "
            "| Father | Mother | Confidence | Summary |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in people:
        fm = vault._safe_load(str(d["path"])).metadata
        private = d["private"]
        father = d["father"] if d["father"] in public else ""
        mother = d["mother"] if d["mother"] in public else ""
        summary = "" if private else d["description"]
        if not summary.replace("—", "").replace("-", "").strip():
            summary = ""
        row = [
            d["slug"], d["name"], d["sex"] if d["sex"] in ("M", "F") else "",
            "(private)" if private else _raw_date(fm.get("born")),
            "(private)" if private else _raw_date(fm.get("died")),
            d["branch"],
            "" if d["generations_back"] is None else d["generations_back"],
            "yes" if d["slug"] in direct else "",
            "" if private else (d["region"] or ""),
            father, mother,
            "" if private else d["research_confidence"],
            summary,
        ]
        out.append("| " + " | ".join(_cell(c) for c in row) + " |")
    return "\n".join(out) + "\n"


def build_history_md() -> str:
    """The full file: every public person's facts, vital information and
    biography, then the context and hypothesis notes by title and summary."""
    people = _ordered_people()
    direct = vault._direct_line_slugs()
    public = vault._people_data()
    out = _header("family history as text", people, [
        "Each person's facts, vital information and biography, nearest generation "
        "first. Source citations are left out; the website lists each person's sources.",
        "",
        *_LEGEND,
    ])
    for d in people:
        if d["private"]:
            continue
        post = vault._safe_load(str(d["path"]))
        fm = post.metadata
        facts = [f"ID: {d['slug']}"]
        for label, val in (("Born", _raw_date(fm.get("born"))),
                           ("Died", _raw_date(fm.get("died"))),
                           ("Branch", d["branch"]),
                           ("Gen", "" if d["generations_back"] is None else d["generations_back"]),
                           ("Direct ancestor", "yes" if d["slug"] in direct else ""),
                           ("Region", d["region"] or "")):
            if val != "":
                facts.append(f"{label}: {val}")
        parents = []
        for label, slug in (("Father", d["father"]), ("Mother", d["mother"])):
            if slug in public:
                parents.append(f"{label}: {public[slug]['name']} ({slug})")
        lines = [f"## {d['name']}", "", " · ".join(facts)]
        if parents:
            lines.append(" · ".join(parents))
        lines.append(f"Confidence: {d['research_confidence']}")
        if d["attributes"]:
            lines.append("Attributes: " + ", ".join(d["attributes"]))
        desc = d["description"]
        if desc.replace("—", "").replace("-", "").strip():
            lines.append(f"Summary: {desc}")
        secs = _sections(post.content)
        vit = _vitals(secs.get("vital information", ""))
        if vit:
            lines += ["", "Vital information:", *vit]
        bio = _prose(secs.get("biography", ""))
        if bio:
            lines += ["", bio]
        out += lines + [""]

    vault._ensure_topic_index()
    topics = sorted((vault._topics_by_stem or {}).values(),
                    key=lambda e: (e["section"], e["title"]))
    if topics:
        out += ["## Context and hypothesis notes", "",
                "Background notes shared by several people (context), and open or "
                "settled research questions (hypothesis). Full text is on the website "
                "at the path given.", ""]
        for e in topics:
            kind = e["section"] + (f", {e['status']}" if e.get("status") else "")
            line = f"- {e['title']} ({kind}; {e['note_url']})"
            if e.get("preview"):
                line += f": {e['preview']}"
            out.append(line)
        out.append("")
    return "\n".join(out)
