---
type: source
document_type: photo                          # one slug from the vocabulary below
date: YYYY-MM-DD                              # date OF the record/image; date grammar applies ("abt 1850", "bet 1860 and 1877", ...)
place: "Place the source records"             # optional; omit if none
people:                                       # required; real YAML list of wikilinks. FIRST is the primary subject (privacy gate, branch folder assignment). This field is the authoritative person↔source link.
  - "[[Person_Slug]]"
  - "[[Other_Person]]"
citation: "Where this came from: record series, repository, page/entry, URL or ark. Always present."
url: "https://familysearch.org/ark:/..."      # optional; ONE best link out to view the record
accessed: YYYY-MM-DD                          # optional; when url/record was last verified live
ids:                                           # optional; hard external identifiers, keys from the site config id-key catalog (fs_ark, fs_pid, findagrave, newspapers_com, arkivdigital, geni, ancestry, gameo, billiongraves, ...); guard enforces vault-wide uniqueness per (key, value). Check here before creating a stub — this is the dedup key.
  fs_ark: "1:1:XXXX-XXX"                       # a RECORD in a FamilySearch collection; a PERSON in the community Family Tree is fs_pid: "XXXX-XXX"
originality: original                         # optional: original (the record/image itself) | derivative (index, transcription, database entry, compiled genealogy) | authored (narrative works)
copyright: "Licensing/publication rationale, usually alongside file_private"   # optional
file: "Source_Files/<Category>/<Branch>/<Same_Base_Name>.jpg"   # ONLY when a binary is kept; vault-relative path to THE representative binary (one per note; a multi-page PDF counts as one). Omit otherwise.
# contributor: "Avery Example"   # optional: the relative who sent it to the tree, as they asked to be credited; thanked by name on each linked person's page. Omit for anonymous.
# file_private: true # optional: the note stays public but its binaries never ship (subscription-licensed scans, e.g. ArkivDigital)
# hidden: true       # optional: never show the NOTE on the site (for images the living-person auto-check can't catch)
# distinct_from:     # optional: source notes checked against this one and found to be separate records (two papers' obituaries, a tax roll and a census); the duplicate check stops pairing them. Real YAML list of wikilinks; naming it on one note of the pair is enough.
#   - "[[Other_Source_Note]]"
---

<!--
Closed schema, guarded by validate_sources.py: these are the only keys a source
note may carry. Every field is read by the site, read by a guard, or is the
citation itself — no ceremony fields.

QUOTING INSIDE citation: (and any other double-quoted value). A citation is the
one field that routinely quotes someone else's words — a Find A Grave nickname,
a contributor handle, an indexed-as spelling — and a bare `"` inside a
double-quoted value ends the string early and breaks the WHOLE frontmatter
block. The site then falls back to flat parsing and silently drops `people:`
and `ids:`, so the page loses person links with nothing reporting it. Escape it
or switch quote style; both forms are already used throughout the vault:

  citation: "... Avery \"Ava\" Example ..."             # escaped
  citation: "... Jordan 'Jordy' Example ..."             # single

Backslashes are the mirror-image trap: inside a double-quoted value `\` starts a
YAML escape, so `"Example\Exámple"` does not represent a literal backslash and
publishes as one. Write `\\` for a literal backslash. validate_frontmatter.py
catches both.

document_type vocabulary (guarded by validate_sources.py):

  Images:   portrait      formal likeness of one person (photo, painting, drawing)
            photo         people: candids, groups, family scenes
            photo_place   houses, farms, buildings, streets, land
            photo_item    objects: a family bible, medal, quilt, book they wrote
            gravestone    gravestones, monuments, memorial pages
            map           maps and plats
            artwork       decorative/heraldic pieces, fraktur, illustrations
  Records:  census        census sheets, household examination rolls, tax/population rolls
            vital_record  birth, marriage, death certificates and civil registrations
            church_record parish registers: baptism, marriage, burial entries
            will_probate  wills, probate and estate files, inventories
            deed_legal    deeds, land records, court records, charters
            military      service, draft, discharge, muster records
            immigration   manifests, naturalizations, passports, border crossings
            newspaper     articles and announcements (not obituaries)
            obituary      obituaries and death notices
            book          published genealogies, county/local histories, book excerpts
            letter        correspondence, postcards, diaries
            other         anything that fits nothing above

Folders: this note lives at Source_Notes/<Category>/<Branch>/<Base_Name>.md; the kept
binary mirrors it at Source_Files/<Category>/<Branch>/<Base_Name>.<ext> (same base
name). <Category> is one of: Photos, Census, Vital_Records, Immigration, Military,
Legal, Newspaper, Archive. <Branch> is the primary subject's branch.

Naming: new notes use <Subject>_<type>_<year> — Avery_Example_death_cert_1911,
Example_census_1850, Jordan_Example_obituary_1920. Subject is the primary person
(or place/family for group records); type is a short natural label (not necessarily
the document_type slug above); year is the record year, undated if unknown.
Underscores, no spaces; the stem (underscores → spaces) is the display title. Stem
uniqueness is global across People, Source_Notes, and Context/Hypotheses — validate_stems.py
guards it, so check before naming a new file.

Multiple binaries: `file:` names ONE representative binary, mirror-named.
  - A multi-page DOCUMENT (will, estate inventory, book excerpt) is one binary:
    consolidate the page images into a single <Base_Name>.pdf (grayscale ~130 dpi
    is plenty for text; verify the densest page stays legible; exclude pages
    about living people; delete the superseded page images).
  - Genuinely distinct SUPPLEMENTARY images (a gravestone's back/detail shots, a
    register-entry closeup beside the full page) stay separate files: embed each
    in the body where it belongs (`![[Detail.jpg]]` on its own line). They render
    as figures on the note's site page and ship with it; they may be named freely
    (no mirror rule), though <Base_Name>_<suffix>.jpg is a good default.
  - Images that are really SEPARATE sources (different provenance, different
    document_type) get their own source notes — don't build gallery notes.

When to keep a binary is your call. A note without a kept binary is a legitimate
middle tier (a transcription/analysis with no image).

Grades are derived, never stored — a stored grade would drift. Every source is a
note; what varies is how rich it is:
  Grade A — note + kept binary (`file:` present).
  Grade B — note with a `## Transcription` / `## Description` body section.
  Grade C — stub: frontmatter only (citation, people, document_type).
Matching effort to evidentiary weight is a choice made per source, not per
person: a routine index hit can stay a ten-second Grade C stub forever; upgrading
later is editing this one file in place, and every page that cites it follows.

There is no avatar flag on a source note: a person's avatar is chosen on the person
file (`avatar:` in person.md), since one note can serve several people. Put the person
an image is really about first in `people:`, because that is whom the site's own pick
treats it as being of.
-->

# Human Readable Title

![[<Same_Base_Name>.jpg]] <!-- embed the kept binary (extension included so it resolves to the file, not this note); delete this line if no binary is kept -->

## Transcription

<!-- For a text record: the full text, original formatting preserved, [illegible] / [partial: best guess] where needed. For an image with no text, rename this heading "## Description" and describe what the image shows (people, dress, setting, apparent date). -->

## Notes

<!-- Interpretation and linkage: what this source establishes, how the people in it connect, discrepancies against other sources, anything a future researcher needs to weigh it. -->

## Per-Person Findings

<!-- OPTIONAL, and only when the record says something DIFFERENT about each person. One line per entry in
     `people:`, in the same order, so the primary subject leads. Omit the section entirely when the record
     says one thing about everyone in it; a line per person that just restates the Notes is padding.

     Shape follows the `## Children` convention in person.md — bold wikilink, em dash, then what THIS
     record establishes about THIS person:

       - **[[Riley_Example]]** — recorded as a ten-year-old grandchild attending school.
       - **[[Avery_Example]]** — recorded with two children in her parents' household.

     Write the finding, not the role title: what the record shows, in the record's own terms where it
     helps. Do not restate the transcription, and do not argue here; reasoning belongs in Notes. Bold is
     correct in this section (AGENT-INSTRUCTIONS.md permits it everywhere outside a person file's Vital
     Information and Biography).

     A CONTEXTUAL ILLUSTRATION is the exception. A public-domain map, streetscape or building photograph
     kept to illustrate a place carries `people: []` and is reached through a Context note, not through a
     person. It establishes nothing about anybody, so it takes `## Relevance` instead, listing who the
     context serves and why, with plain-text names:

       ## Relevance
       - Jordan Example — a historical population map of the region where he lived.
       - Avery Example — a streetscape showing the town where she lived.

     Do not add those people to `people:` to make the section fit. That would put an encyclopedia map in
     a dozen people's galleries as though it were a record about each of them.

     Existing notes may carry the findings block; write new notes this way. -->
