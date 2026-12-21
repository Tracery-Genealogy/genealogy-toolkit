#!/usr/bin/env python3
"""Read-only guard: citation consistency between person bodies and source notes'
`people:` frontmatter.

The rendering heuristic: a BARE wikilink to a source note ([[Jordan_Example_death_
cert_1943]]) renders as a numbered superscript citation; an ALIASED wikilink
([[Example_family_photo_c1920|the c.1920 family photo]]) is a normal prose mention,
not a citation. This guard reasons only about bare links (the citation form).

Error: a bare wikilink in a person's body (Vital Information table, Biography,
  Evidence — anywhere except a Conflicting Evidence section, which documents
  REJECTED links) pointing at a source note whose `people:` does not name that
  person. Either the person is missing from the note's `people:`, or the citation
  is wrong.

Advisory: a source note whose `people:` names a person who never links it
  anywhere in their body (bare or aliased — any mention counts here). Most
  sources should be woven in somewhere, so this flags evidence not yet worked
  into the page — but it never fails the guard. Notes under Source_Notes/Photos
  are exempt: for a photo, `people:` attachment (which puts it in the person's
  gallery on the site) IS the finished state, and no prose mention is expected.

Error: a person's `avatar:` that is not an image-bearing source note naming them in
  `people:`. The avatar is chosen by whoever looked at the image (the best one that
  shows the person, else their own grave, house or document), and a pointer at a note
  that does not name them is someone else's picture.

Advisory: a person with no `avatar:` and no image they are the primary subject of,
  who is named on a portrait, photo or gravestone. The site's own pick uses only
  images a person is first in, so a group photo or a family monument reaches their
  page only when someone looks at it and sets `avatar:`. A person whose page carries
  `avatar_checked: YYYY-MM-DD` has had those images looked at, and none shows them
  (a relative's stone is evidence about them, not a picture of them), so the advisory
  stays quiet for them.

Error: `avatar_checked:` that is not a YYYY-MM-DD date, or that sits beside an
  `avatar:` (an avatar settles the question; drop the check date).

Exits non-zero (listing every error) only on the failure-level checks.
"""
import glob
import os
import re
import sys
import _vault
from _vault import field_links, read_md, scalar, split_frontmatter, wikilinks

# A BARE wikilink only — no alias, no escaped-pipe alias. Matches the citation
# citation heuristic; field_links()/wikilinks() deliberately
# resolve both forms to the same stem, so a dedicated regex is needed here to tell
# citation-form links from narrative-mention links.
BARE_WIKILINK = re.compile(r"\[\[([^\]|\\]+?)\]\]")
IMAGE = re.compile(r"\.(?:jpe?g|png)\s*$", re.I)
NOTES = {}  # source note stem -> (people: in order, document_type, has a jpg/png file)
WORTH_A_LOOK = ("portrait", "photo", "gravestone")
CHECK_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def drop_discrepancies(body):
    """Remove Conflicting Evidence SECTIONS (heading through the next heading of the
    same or higher level) — they document REJECTED links, not live citations."""
    out, skip_level = [], None
    for ln in (body or "").split("\n"):
        m = re.match(r"^(#+)\s*(.*?)\s*$", ln)
        if m:
            level = len(m.group(1))
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None and m.group(2).strip().lower() == "conflicting evidence":
                skip_level = level
                continue
        if skip_level is None:
            out.append(ln)
    return "\n".join(out)


def source_people_index():
    """(stem -> set(person slugs named in `people:`), photo stems) across all
    Source_Notes. Photo stems are the notes under the Photos category folder."""
    root = str(_vault.SOURCE_NOTES)
    index = {}
    photo_stems = set()
    for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
        fm, _body = split_frontmatter(read_md(f))
        if fm is None:
            continue
        stem = os.path.splitext(os.path.basename(f))[0]
        listed = field_links(fm, "people")
        index.setdefault(stem, set()).update(listed)
        if os.path.relpath(f, root).split(os.sep)[0] == "Photos":
            photo_stems.add(stem)
        NOTES[stem] = (listed, (scalar(fm, "document_type") or "").strip(),
                       bool(IMAGE.search(scalar(fm, "file") or "")))
    return index, photo_stems


def main():
    people_root = str(_vault.PEOPLE)
    note_people, photo_stems = source_people_index()
    note_stems = set(note_people)

    errors = []      # bare link, but the source's people: omits the citing person
    advisories = []  # source's people: names someone who never links it back

    linked_anywhere = {stem: set() for stem in note_stems}  # stem -> citing/mentioning slugs
    checked = 0
    for f in sorted(glob.glob(os.path.join(people_root, "**", "*.md"), recursive=True)):
        fm, body = split_frontmatter(read_md(f))
        if fm is None or scalar(fm, "type") != "person":
            continue
        checked += 1
        slug = os.path.splitext(os.path.basename(f))[0]
        rel = os.path.relpath(f, people_root)
        clean_body = drop_discrepancies(body)

        # Any mention (bare or aliased) counts toward "linked somewhere" for the
        # reverse advisory.
        for stem in wikilinks(clean_body):
            if stem in linked_anywhere:
                linked_anywhere[stem].add(slug)

        # Only BARE links are citations, and only citations are checked for
        # people: agreement.
        for stem in BARE_WIKILINK.findall(clean_body):
            stem = stem.strip()
            if stem not in note_stems:
                continue
            if slug not in note_people[stem]:
                errors.append(f"{rel}: cites [[{stem}]] as a bare (numbered) citation, "
                              f"but {stem}'s people: does not name {slug}")

        avatar = (field_links(fm, "avatar") or [""])[0]
        avatar_checked = (scalar(fm, "avatar_checked") or "").strip().strip('"\'')
        if avatar_checked and not CHECK_DATE.match(avatar_checked):
            errors.append(f"{rel}: avatar_checked: {avatar_checked!r} is not a YYYY-MM-DD date")
        if avatar_checked and avatar:
            errors.append(f"{rel}: has both avatar: and avatar_checked:; the avatar settles "
                          "it, so drop avatar_checked:")
        if avatar:
            listed, _kind, image = NOTES.get(avatar, (None, "", False))
            why = ("is not a source note" if listed is None else
                   "has no jpg or png image the site can show" if not image else
                   f"does not name {slug} in people:" if slug not in listed else "")
            if why:
                errors.append(f"{rel}: avatar: [[{avatar}]] {why}")
        elif not avatar_checked and not any(image and listed[:1] == [slug]
                                            for listed, _, image in NOTES.values()):
            faces = sorted(stem for stem, (listed, kind, image) in NOTES.items()
                           if image and kind in WORTH_A_LOOK and slug in listed)
            if faces:
                advisories.append(f"{rel}: no avatar; named on {', '.join(faces)}. If one "
                                  "shows them, set avatar:; if none does, avatar_checked:")

    for stem, slugs in sorted(note_people.items()):
        if stem in photo_stems:
            continue
        never_linked = sorted(s for s in slugs if s not in linked_anywhere.get(stem, set()))
        for slug in never_linked:
            advisories.append(f"{stem}: people: names {slug}, who never links it "
                              "anywhere in their body")

    if errors:
        sys.stderr.write(f"validate-citations: {len(errors)} problem(s) across {checked} person files\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    extra = f", {len(advisories)} advisory" if advisories else ""
    print(f"validate-citations: ok ({checked} person files{extra})")
    for a in advisories:
        print(f"  ~ {a}")


if __name__ == "__main__":
    main()
