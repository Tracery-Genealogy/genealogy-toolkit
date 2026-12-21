#!/usr/bin/env python3
"""Read-only guard: source notes match the closed schema (vault-templates/source.md).

Every source is one markdown note under Source_Notes/; the schema is CLOSED — an
unknown top-level key is an error, not a warning, because stray fields are how
schemas drift.

Errors:
  - Any top-level frontmatter key outside the allowed set.
  - A required key (`type`, `document_type`, `date`, `people`, `citation`) missing
    or empty. `people:` is exempt from the "empty" half of that (see below).
  - `type` is not exactly `source`.
  - `document_type` is not a slug from the controlled vocabulary.
  - `document_type` doesn't belong under the note's Category folder (the folder
    and the document type disagree about what kind of source this is).
  - `date` (required) / `accessed` (optional) don't match the vault date grammar.
  - `people:` is not written as a real YAML list (`- "[[Slug]]"` per line) — an
    inline scalar can't carry more than one wikilink cleanly and isn't what the
    site/guards parse as the list.
  - a `people:` wikilink that does not resolve to an existing person file.
  - `people:` resolves to zero links, UNLESS `hidden: true` or a Context/Hypotheses
    note references this note (cover, body embed, or appendix wikilink) — the other
    way a source note surfaces on the site. Illustration sources for context notes
    (a period map, an engraving) have no honest person to name.
  - `ids.<key>` not from the configured id-key catalog.
  - `ids.<key>` = value duplicated on another note (vault-wide uniqueness per
    (key, value) — the whole point of `ids:` is that it's the dedup key).
  - `originality`, when present, is not original | derivative | authored.
  - `file:` (the representative kept binary), when present, is not a vault-relative
    `Source_Files/...` path, or does not resolve to a real file.
  - a body embed (`![[Foo.jpg]]`) that does not resolve to a file under
    Source_Files/ — supplementary embeds render on the note's site page, so a
    broken one is a broken page, not just an Obsidian nit.

Advisory (reported, never fails the guard):
  - a `file:` binary whose base name differs from the note's (the mirror
    convention; the representative binary only — supplementary body embeds may
    be named freely, and a multi-page PDF counts as one binary).
  - a note that embeds binaries but has no `file:` — invisible to the media
    grid, avatar picking, and the research page, which key off `file:`.
  - notes with the same `document_type`, date, and exact `people:` set — a
    cross-ID duplicate candidate, unless one names the other in `distinct_from:`
    (checked, and a separate record). Plain dates compare at their shared precision
    (year against year, day against day, and a year-only stub against a precise
    date in that year); census dates compare by collection year. Qualified/range
    dates must match verbatim. Candidates are grouped so a six-note cluster is
    one useful line rather than fifteen pairwise lines.
  - census notes whose citation locators identify the same enumeration (unless
    one names the other in `distinct_from:`):
    collection year and jurisdiction, compatible enumeration district, a shared
    page/sheet, and a shared dwelling/family/household number. Missing ED is
    tolerated; missing page/sheet or household locator is too ambiguous to flag.
  - a gravestone note with a `findagrave` or `billiongraves` id but no `file:`: the
    memorial's stone photo is the one image every such note can usually have
    (guidance/conventions.md, Sources). A memorial with no photo is a true negative:
    a note body saying "no photo" (or "no image") clears the line.
  - a source note with at least 550 body words but neither an exact
    `## Transcription` nor `## Description` heading. The cutoff keeps short notes out of
    the advisory.

Stem uniqueness (across People/Source_Notes/Context/Hypotheses) is validate_stems.py's
job, not this guard's. Exits non-zero (listing every problem) on any hard error.
"""
import glob
import os
import re
import sys
import unicodedata
import _vault
from _vault import block_mapping, read_md, scalar, split_frontmatter, \
    top_level_keys, wikilinks, field_links
from validate_dates import ALLOWLIST, PATTERNS

VOCAB = {
    "portrait", "photo", "photo_place", "photo_item", "gravestone", "map",
    "artwork", "census", "vital_record", "church_record", "will_probate",
    "deed_legal", "military", "immigration", "newspaper", "obituary", "book",
    "letter", "other",
}

# Category folder (Source_Notes/<Category>/...) -> the document_type slugs that
# belong there (vault-templates/source.md's Folders/vocabulary sections). A
# folder name outside this map is skipped, not flagged — a fixture or a not-yet
# -catalogued folder shouldn't hard-fail the guard.
CATEGORY_DOC_TYPES = {
    "Photos": {"portrait", "photo", "photo_place", "photo_item", "gravestone", "map", "artwork"},
    "Census": {"census"},
    "Vital_Records": {"vital_record", "church_record"},
    "Immigration": {"immigration"},
    "Military": {"military"},
    "Legal": {"will_probate", "deed_legal"},
    "Newspaper": {"newspaper", "obituary"},
    # Archive/ is the established catch-all for research-database and repository
    # finds (ArkivDigital church records, census extracts, compiled genealogies),
    # so any document_type is at home there.
    "Archive": None,
}

ORIGINALITY = {"original", "derivative", "authored"}

# The closed schema (vault-templates/source.md): these are the ONLY keys a source
# note may carry. Every field is read by the site, read by this guard, or is the
# citation itself.
ALLOWED_KEYS = {
    "type", "document_type", "date", "place", "people", "citation", "url",
    "accessed", "ids", "originality", "copyright", "file", "file_private", "hidden",
    "contributor", "distinct_from",
}
# `date:` is deliberately NOT required: undated sources (family photos with no
# known date) are legitimate; the grammar is still checked when it is present.
REQUIRED_KEYS = {"type", "document_type", "people", "citation"}

BINARY_EXTS = {".png", ".jpg", ".jpeg", ".pdf"}
EMBED = re.compile(r"!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCED_BLOCK = re.compile(r"^```.*?^```[ \t]*$", re.DOTALL | re.MULTILINE)
STANDARD_BODY_HEADING = re.compile(r"^## (?:Transcription|Description)[ \t]*$", re.MULTILINE)
PLAIN_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
BODY_WORD = re.compile(r"(?u)\b[^\W_]+(?:['’][^\W_]+)?\b")
SUBSTANTIAL_BODY_WORDS = 550
SEARCH_NOTE_STEM = re.compile(r"_search(?:es)?(?:_|\.md$)")

PEOPLE_BLOCK = re.compile(r"^people:[ \t]*\n((?:[ \t]+-[ \t]*.*\n?)+)", re.MULTILINE)


def is_valid_date(val):
    """True if val (already known non-empty) matches the vault date grammar."""
    return val in ALLOWLIST or any(p.match(val) for p in PATTERNS)


def people_list(fm):
    """(links, well_formed). well_formed is False when `people:` is present but
    NOT written as a proper YAML block list (e.g. a one-line scalar) — the closed
    schema requires the list form. Absent/empty is well_formed (the required-key
    check flags a missing key; an empty list is judged separately, see main())."""
    m = PEOPLE_BLOCK.search(fm or "")
    if m:
        return wikilinks(m.group(1)), True
    v = scalar(fm, "people")
    if v not in (None, "", "[]"):
        return wikilinks(v), False
    return [], True


def topic_referenced_stems(vault_root):
    """Every [[stem]] a topic note mentions anywhere (frontmatter cover, appendix
    Document Sources table, body embed, prose) — source notes these reference
    surface on the site without needing a `people:` link."""
    stems = set()
    for top in ("Context", "Hypotheses"):
        for f in glob.glob(os.path.join(str(vault_root / top), "**", "*.md"), recursive=True):
            for m in re.finditer(r"\[\[([^\]|#\\]+?)(?:\\?\|[^\]]*)?\]\]", read_md(f)):
                ref = m.group(1).strip().rsplit("/", 1)[-1]
                stems.add(ref)
                # A file embed (`![[Foo.jpg]]`) reaches the note named `Foo` via
                # the mirror convention (binary base == note base).
                stems.add(os.path.splitext(ref)[0])
    return stems


def source_file_names(vault_root):
    """Base names of every file under Source_Files/ — embeds resolve by unique
    base name, Obsidian-style."""
    names = set()
    for dirpath, _dirs, fnames in os.walk(str(vault_root / "Source_Files")):
        names.update(fnames)
    return names


def person_slugs():
    root = str(_vault.PEOPLE)
    return {os.path.splitext(os.path.basename(f))[0]
            for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True)}


def plain_date_parts(value):
    """Tuple of populated YYYY[-MM[-DD]] parts, or None for a qualified date."""
    m = PLAIN_DATE.fullmatch((value or "").strip())
    return tuple(part for part in m.groups() if part is not None) if m else None


def duplicate_dates_match(left, right, document_type):
    """Precision-aware candidate match, deliberately with no fuzzy day window.

    A year-only stub and an exact record date in that year should meet. Two full
    dates must be the same day, and two month dates the same month. Census notes
    identify a collection by year even when one author stored enumeration day.
    Qualified/range values can be very broad, so only identical text meets.
    """
    left_parts = plain_date_parts(left)
    right_parts = plain_date_parts(right)
    if left_parts and right_parts:
        if document_type == "census":
            return left_parts[0] == right_parts[0]
        precision = min(len(left_parts), len(right_parts))
        return left_parts[:precision] == right_parts[:precision]
    return (left or "").strip().casefold() == (right or "").strip().casefold()


def note_stem(record):
    return os.path.splitext(os.path.basename(record["rel"]))[0]


def declared_distinct(left, right):
    """Whether either note names the other in `distinct_from:`: checked, and separate."""
    return note_stem(right) in left["distinct"] or note_stem(left) in right["distinct"]


def duplicate_source_groups(records):
    """Connected duplicate-candidate groups by type, exact people set, and date,
    leaving out pairs declared distinct."""
    buckets = {}
    for record in records:
        if not record["document_type"] or not record["date"] or not record["people"]:
            continue
        # A search note records an avenue worked, not a record found, and its date is
        # often the date of the search. Two of them over one person are different
        # searches, never one record entered twice.
        if SEARCH_NOTE_STEM.search(record["rel"]):
            continue
        key = (record["document_type"], record["people"])
        buckets.setdefault(key, []).append(record)

    groups = []
    for (document_type, people), bucket in buckets.items():
        parents = list(range(len(bucket)))

        def find(i):
            while parents[i] != i:
                parents[i] = parents[parents[i]]
                i = parents[i]
            return i

        def union(i, j):
            i, j = find(i), find(j)
            if i != j:
                parents[j] = i

        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                if duplicate_dates_match(bucket[i]["date"], bucket[j]["date"], document_type) \
                        and not declared_distinct(bucket[i], bucket[j]):
                    union(i, j)

        components = {}
        for i, record in enumerate(bucket):
            components.setdefault(find(i), []).append(record)
        groups.extend((document_type, people, component)
                      for component in components.values() if len(component) > 1)
    return sorted(groups, key=lambda item: min(record["rel"] for record in item[2]))


def normalized_words(value):
    """Lowercase ASCII words for tolerant comparison of citation place labels."""
    ascii_value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", ascii_value.casefold()).strip()


def census_jurisdiction(place, citation):
    """Stable county/parish/borough + state key, with a conservative fallback."""
    for value, allow_fallback in ((place, True), (citation, False)):
        parts = [normalized_words(part) for part in (value or "").split(",")]
        parts = [part for part in parts if part]
        for i, part in enumerate(parts[:-1]):
            if re.search(r"\b(?:county|parish|borough|city)\b", part):
                return f"{part} {parts[i + 1]}"
        if allow_fallback and len(parts) >= 2:
            return f"{parts[-2]} {parts[-1]}"
    return ""


def locator_value(value):
    """Normalize leading zeroes while preserving ED/page suffixes and ranges."""
    value = normalized_words(value).replace(" ", "-")
    return re.sub(r"(?<!\d)0+(?=\d)", "", value)


def regex_values(pattern, text):
    return {locator_value(value) for value in re.findall(pattern, text or "", re.IGNORECASE)
            if locator_value(value)}


def census_identity(record):
    """Parse census identity fields from date/place frontmatter and citation prose."""
    citation = record["citation"]
    date_parts = plain_date_parts(record["date"])
    if date_parts:
        year = date_parts[0]
    else:
        m = re.search(r"\b(?:17|18|19|20)\d{2}\b", f"{record['date']} {citation}")
        year = m.group(0) if m else ""

    lower = citation.casefold()
    if "state census" in lower:
        schedule = "state"
    elif "slave schedule" in lower:
        schedule = "slave"
    elif "agricultur" in lower:
        schedule = "agricultural"
    elif "mortality" in lower or "persons who died" in lower:
        schedule = "mortality"
    elif "veterans schedule" in lower:
        schedule = "veterans"
    else:
        schedule = "population"

    ed = regex_values(
        r"(?:enumeration\s+district|\bE\.?D\.?)(?:\s+(?:no\.?|number))?"
        r"\s*[:#]?\s*([0-9]+(?:[-–][0-9]+)?[A-Za-z]?)", citation)
    pages = regex_values(
        r"(?:\bsheet|\bpage|\bp\.)(?:\s+no\.?)?\s*[:#]?\s*([0-9]+[A-Za-z]?)",
        citation)

    occupancy = set()
    combined = re.findall(
        r"\bdwelling\s*(?:and|/)\s*family\s*[:#]?\s*"
        r"([0-9]+[A-Za-z]?)(?:\s*/\s*([0-9]+[A-Za-z]?))?", citation, re.IGNORECASE)
    for dwelling, family in combined:
        occupancy.add(("dwelling", locator_value(dwelling)))
        occupancy.add(("family", locator_value(family or dwelling)))
    for label, pattern in (
        ("dwelling", r"\bdwelling(?:\s+(?:no\.?|number))?\s*[:#]?\s*([0-9]+[A-Za-z]?)"),
        ("family", r"\bfamily(?:\s+(?:no\.?|number))?\s*[:#]?\s*([0-9]+[A-Za-z]?)"),
        ("household", r"\bhousehold(?:\s+(?:no\.?|number))?\s*[:#]?\s*([0-9]+[A-Za-z]?)"),
    ):
        occupancy.update((label, value) for value in regex_values(pattern, citation))

    return {
        "collection": (year, census_jurisdiction(record["place"], citation), schedule),
        "ed": ed,
        "pages": pages,
        "occupancy": occupancy,
    }


def duplicate_census_pairs(records):
    """Pairs with enough compatible census locators to identify one enumeration."""
    census = [(record, census_identity(record)) for record in records
              if record["document_type"] == "census"]
    pairs = []
    for i, (left, left_id) in enumerate(census):
        year, jurisdiction, _schedule = left_id["collection"]
        if not year or not jurisdiction or not left_id["pages"] or not left_id["occupancy"]:
            continue
        for right, right_id in census[i + 1:]:
            if left_id["collection"] != right_id["collection"] or declared_distinct(left, right):
                continue
            if left_id["ed"] and right_id["ed"] and left_id["ed"].isdisjoint(right_id["ed"]):
                continue
            if left_id["pages"].isdisjoint(right_id["pages"]):
                continue
            if left_id["occupancy"].isdisjoint(right_id["occupancy"]):
                continue
            pairs.append((left, right, left_id, right_id))
    return pairs


def body_word_count(body):
    """Count source-note content, excluding comments, code examples, and headings."""
    text = HTML_COMMENT.sub("", body or "")
    text = FENCED_BLOCK.sub("", text)
    text = EMBED.sub("", text)
    text = re.sub(r"^#{1,6}[ \t]+.*$", "", text, flags=re.MULTILINE)
    return len(BODY_WORD.findall(text))


def main():
    vault_root = _vault.PEOPLE.parent
    root = str(vault_root / "Source_Notes")
    topic_refs = topic_referenced_stems(vault_root)
    binary_names = source_file_names(vault_root)
    slugs = person_slugs()
    id_keys_allowed = set(_vault.source_id_keys())
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors, advisories = [], []
    checked = 0
    seen_ids = {}  # (id_key, id_value) -> rel path first seen on
    records = []

    for f in sorted(files):
        fm, body = split_frontmatter(read_md(f))
        if fm is None:
            continue
        checked += 1
        rel = os.path.relpath(f, root)
        stem = os.path.splitext(os.path.basename(f))[0]

        keys_present = set(top_level_keys(fm))
        for k in sorted(keys_present - ALLOWED_KEYS):
            errors.append(f"{rel}: unknown key `{k}:` — not in the closed schema "
                          "(vault-templates/source.md)")
        for req in sorted(REQUIRED_KEYS - keys_present):
            errors.append(f"{rel}: missing required key `{req}:`")

        for req in REQUIRED_KEYS & keys_present:
            if req == "people":
                continue  # shape/emptiness judged below, with the hidden/topic carve-out
            if not (scalar(fm, req) or "").strip():
                errors.append(f"{rel}: `{req}:` is required but empty")

        # `citation:` is a PLAIN-TEXT reference string. The site renders it through
        # _linkify_citation, which turns http(s) links into anchors and nothing else,
        # so any other markup publishes as its own symbols: `[[Stem]]` reaches a
        # reader as "[[Stem]]" and `**Name**` as "**Name**". A wikilink here is also
        # a cross-reference into the vault, which a reader cannot follow — the note's
        # `people:` field carries linkage. Say where the record came from, in prose.
        cit = (scalar(fm, "citation") or "")
        for bad, what in (("[[", "a `[[wikilink]]`"), ("**", "`**bold**`"), ("`", "a backtick")):
            if bad in cit:
                errors.append(f"{rel}: `citation:` contains {bad!r} — {what} publishes "
                              "literally on the page. Citations are plain text: keep the "
                              "words, drop the markup, and cut vault cross-references")
                break

        type_val = (scalar(fm, "type") or "").strip()
        if "type" in keys_present and type_val != "source":
            errors.append(f"{rel}: type must be `source` (got {type_val!r})")

        dt = (scalar(fm, "document_type") or "").strip()
        if "document_type" in keys_present and dt:
            if dt.lower() not in VOCAB:
                errors.append(f"{rel}: document_type {dt!r} is not a vocabulary slug")
            else:
                parts = rel.split(os.sep)
                category = parts[0] if len(parts) > 1 else None
                if category not in CATEGORY_DOC_TYPES:
                    errors.append(
                        f"{rel}: unknown category folder {category}/ (allowed: "
                        f"{'|'.join(sorted(CATEGORY_DOC_TYPES))})")
                allowed = CATEGORY_DOC_TYPES.get(category)
                if allowed and dt.lower() not in allowed:
                    errors.append(
                        f"{rel}: document_type {dt!r} does not belong under {category}/ "
                        f"(expected one of {'|'.join(sorted(allowed))})")

        date_val = (scalar(fm, "date") or "").strip()
        if date_val and not is_valid_date(date_val):
            errors.append(f"{rel}: date {date_val!r} does not match the date grammar")
        accessed_val = (scalar(fm, "accessed") or "").strip()
        if accessed_val and not is_valid_date(accessed_val):
            errors.append(f"{rel}: accessed {accessed_val!r} does not match the date grammar")

        hidden = (scalar(fm, "hidden") or "").strip().lower() in ("true", "yes", "1")
        people_links, well_formed = people_list(fm)
        if "people" in keys_present and not well_formed:
            errors.append(f"{rel}: `people:` must be a YAML list (`- \"[[Slug]]\"` "
                          "per line), not an inline value")
        elif "people" in keys_present:
            if not people_links:
                if not hidden and stem not in topic_refs:
                    errors.append(f"{rel}: people: has no [[wikilink]] and no topic "
                                  "note references it; the note can never surface")
            else:
                for slug in people_links:
                    if slug not in slugs:
                        errors.append(f"{rel}: people: link [[{slug}]] does not "
                                      "resolve to a person file")

        records.append({
            "rel": rel,
            "document_type": dt.lower(),
            "date": date_val,
            "place": (scalar(fm, "place") or "").strip(),
            "people": tuple(sorted(set(people_links))),
            "citation": cit,
            "distinct": set(field_links(fm, "distinct_from")),
        })

        orig = (scalar(fm, "originality") or "").strip().lower()
        if orig and orig not in ORIGINALITY:
            errors.append(f"{rel}: originality {orig!r} must be one of "
                          f"{'|'.join(sorted(ORIGINALITY))}")

        for k, v in block_mapping(fm, "ids").items():
            if k not in id_keys_allowed:
                errors.append(f"{rel}: ids.{k} is not a configured id key "
                              f"({'|'.join(sorted(id_keys_allowed))})")
            if not v:
                errors.append(f"{rel}: ids.{k} has an empty value")
                continue
            dup_key = (k, v)
            if dup_key in seen_ids:
                errors.append(f"{rel}: ids.{k} = {v!r} duplicates {seen_ids[dup_key]} "
                              "(ids must be vault-wide unique per key)")
            else:
                seen_ids[dup_key] = rel

        file_val = (scalar(fm, "file") or "").strip()
        memorial = set(block_mapping(fm, "ids")) & {"findagrave", "billiongraves"}
        if (dt.lower() == "gravestone" and memorial and not file_val
                and not re.search(r"(?i)\bno (?:stone )?(?:photo|image)", body or "")):
            advisories.append(f"{rel}: gravestone note with a {sorted(memorial)[0]} id but no "
                              "image kept; save the stone photo if the memorial has one")
        if file_val:
            if not file_val.startswith("Source_Files/"):
                errors.append(f"{rel}: file: {file_val!r} is not a Source_Files/ path")
            elif not (vault_root / file_val).is_file():
                errors.append(f"{rel}: file: {file_val!r} does not exist")
            else:
                bin_base = os.path.splitext(os.path.basename(file_val))[0]
                if stem != bin_base:
                    advisories.append(f"{rel}: binary base name {bin_base!r} != note base name")

        embeds = [e.strip() for e in EMBED.findall(HTML_COMMENT.sub("", body or ""))
                  if os.path.splitext(e.strip())[1].lower() in BINARY_EXTS]
        for e in embeds:
            if os.path.basename(e) not in binary_names:
                errors.append(f"{rel}: embedded binary {e!r} not found under Source_Files/")
        if embeds and not file_val:
            advisories.append(f"{rel}: embeds {len(embeds)} binar{'y' if len(embeds) == 1 else 'ies'} "
                              "but has no file: (invisible to the media grid)")

        words = body_word_count(body)
        if words >= SUBSTANTIAL_BODY_WORDS and not STANDARD_BODY_HEADING.search(body or ""):
            advisories.append(
                f"{rel}: substantial body ({words} words) has no standard "
                "`## Transcription` or `## Description` heading")

    stems = {note_stem(record) for record in records}
    for record in records:
        for other in sorted(record["distinct"] - stems):
            errors.append(f"{record['rel']}: distinct_from: [[{other}]] is not a source note")

    for document_type, people, group in duplicate_source_groups(records):
        group = sorted(group, key=lambda record: record["rel"])
        dates = ", ".join(sorted({record["date"] for record in group}))
        paths = " | ".join(record["rel"] for record in group)
        linked_people = ", ".join(f"[[{person}]]" for person in people)
        advisories.append(
            f"{group[0]['rel']}: possible cross-key duplicate group "
            f"(document_type {document_type!r}; date {dates!r}; people {linked_people}): {paths}")

    for left, right, left_id, right_id in duplicate_census_pairs(records):
        year, jurisdiction, schedule = left_id["collection"]
        shared_ed = sorted(left_id["ed"] & right_id["ed"])
        shared_pages = ",".join(sorted(left_id["pages"] & right_id["pages"]))
        shared_occupancy = ", ".join(
            f"{label} {value}" for label, value
            in sorted(left_id["occupancy"] & right_id["occupancy"]))
        ed_text = f"; ED {','.join(shared_ed)}" if shared_ed else ""
        advisories.append(
            f"{left['rel']}: possible duplicate census enumeration with {right['rel']} "
            f"({year} {schedule}, {jurisdiction}{ed_text}; page/sheet {shared_pages}; "
            f"{shared_occupancy})")

    if errors:
        sys.stderr.write(f"validate-sources: {len(errors)} problem(s) across {checked} source notes\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    extra = f", {len(advisories)} advisory" if advisories else ""
    print(f"validate-sources: ok ({checked} source notes{extra})")
    for a in advisories:
        print(f"  ~ {a}")


if __name__ == "__main__":
    main()
