#!/usr/bin/env python3
"""Read-only guard: topic notes (Context/ and Hypotheses/) are well-formed.

Topic notes are the site's analysis layer, in two top-level vault folders:

  Context/<Category>/*.md   descriptive background. `type: context` + a `category` of
                            surname | place | community | migration | event | customs |
                            reference | other.
  Hypotheses/*.md           findings / brick walls. `type: hypothesis`, optional `status`
                            of open | rejected. A resolved hypothesis is folded into the
                            person's page and deleted (guidance/conventions.md, Evidence), so
                            `supported` or `superseded` prints as an advisory to do that.

A note attaches to people through its `people:` wikilinks (a real YAML list; FIRST is
the primary subject for the privacy gate and branch assignment — the same primary-first
shape as a source note's `people:`), which must resolve to real person files. This guard
checks:

  - files under Context/ are `type: context` with a valid `category`;
  - when a Context note sits in a recognized category subfolder, the folder matches the
    `category` (catches a misfiled note);
  - files under Hypotheses/ are `type: hypothesis`, and `status` (if present) is valid;
  - every `people:` wikilink resolves to an existing person file;
  - a `cover:` wikilink (a context note's cover image) resolves to a source note;
  - every body embed (`![[...]]`) in a context note resolves to an OWNING source
    note — by note stem, or by the binary's base name matching a source note's
    `file:`. The site renders embeds as figures through the owning note (that's
    what ships the image, gates privacy, and links the citation); an unowned
    embed silently drops from the page, so it's an authoring error, not a nit.
    Rules: Topic notes in guidance/conventions.md.

Exits non-zero (and lists every problem) on any violation. Absent Context/ or
Hypotheses/ folders are fine (a vault may have neither yet).
"""
import glob
import os
import re
import sys
import _vault
from _vault import field_links, read_md, scalar, split_frontmatter

CATEGORIES = ["surname", "place", "community", "migration", "event", "customs",
              "reference", "other"]
STATUSES = ["open", "rejected"]
RESOLVED = ("supported", "superseded")
ADVISORIES = []
# Capitalized category subfolder name -> category value.
FOLDER_TO_CATEGORY = {c.capitalize(): c for c in CATEGORIES}


def person_slugs():
    root = str(_vault.PEOPLE)
    return {os.path.splitext(os.path.basename(f))[0]
            for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True)}


def source_stems():
    root = str(_vault.PEOPLE.parent / "Source_Notes")
    return {os.path.splitext(os.path.basename(f))[0]
            for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True)}


# A standalone Obsidian embed line, its target captured (optional |caption dropped).
EMBED = re.compile(r"^!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]\s*$", re.MULTILINE)


def source_file_basenames():
    """Lowercased base names of every binary a source note owns (its `file:`) —
    the other way an embed target resolves (`![[Foo.jpg]]`, Obsidian-style)."""
    root = str(_vault.PEOPLE.parent / "Source_Notes")
    names = set()
    for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
        fm, _body = split_frontmatter(read_md(f))
        if fm is None:
            continue
        file_val = (scalar(fm, "file") or "").strip().strip("\"'")
        if file_val:
            names.add(os.path.basename(file_val).lower())
    return names


def check_root(root, section, slugs, src_stems, src_files, errors):
    """Validate every note under one topic root; returns the count checked."""
    if not os.path.isdir(root):
        return 0
    checked = 0
    for f in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
        fm, _body = split_frontmatter(read_md(f))
        if fm is None:
            errors.append(f"{os.path.relpath(f, _vault.VAULT)}: missing YAML frontmatter")
            continue
        rel = os.path.relpath(f, _vault.VAULT)
        checked += 1
        ntype = (scalar(fm, "type") or "").strip().lower()

        if section == "context":
            if ntype != "context":
                errors.append(f"{rel}: under Context/ must be `type: context` (got {ntype!r})")
            category = (scalar(fm, "category") or "").strip().lower()
            if category not in CATEGORIES:
                errors.append(f"{rel}: `category` must be one of {'|'.join(CATEGORIES)} (got {category!r})")
            else:
                parent = os.path.basename(os.path.dirname(f))
                folder_cat = FOLDER_TO_CATEGORY.get(parent)
                if folder_cat and folder_cat != category:
                    errors.append(f"{rel}: filed under {parent}/ but category is {category!r}")
        else:  # hypothesis
            if ntype != "hypothesis":
                errors.append(f"{rel}: under Hypotheses/ must be `type: hypothesis` (got {ntype!r})")
            status = (scalar(fm, "status") or "").strip().lower()
            if status in RESOLVED:
                ADVISORIES.append(f"{rel}: `status: {status}` is resolved; fold the conclusion "
                                  "into the person's page and delete this note")
            elif status and status not in STATUSES:
                errors.append(f"{rel}: `status` must be one of {'|'.join(STATUSES)} or blank (got {status!r})")

        # Legacy keys from before the source model: their silent presence would
        # bypass people:-based privacy gating on the site, so they are hard errors.
        for legacy in ("person", "source", "created", "updated", "tags"):
            if re.search(rf"^{legacy}:", fm, re.MULTILINE):
                errors.append(f"{rel}: legacy key `{legacy}:` (people:/inline citations replaced it)")

        for slug in field_links(fm, "people"):
            if slug not in slugs:
                errors.append(f"{rel}: `people:` link [[{slug}]] does not resolve to a person file")

        for stem in field_links(fm, "cover"):
            if stem not in src_stems:
                errors.append(f"{rel}: `cover:` link [[{stem}]] does not resolve to a source note")

        if section == "context":
            for target in EMBED.findall(_body or ""):
                base = target.strip().rsplit("/", 1)[-1]
                if (base.removesuffix(".md") not in src_stems
                        and base.lower() not in src_files):
                    errors.append(
                        f"{rel}: body embed ![[{target.strip()}]] has no owning source note — "
                        "the site drops it silently. Images ship via source notes "
                        "(see Topic notes in guidance/conventions.md)")
    return checked


def main():
    slugs = person_slugs()
    src_stems = source_stems()
    src_files = source_file_basenames()
    errors = []
    n = check_root(os.path.join(str(_vault.VAULT), "Context"), "context", slugs, src_stems, src_files, errors)
    n += check_root(os.path.join(str(_vault.VAULT), "Hypotheses"), "hypothesis", slugs, src_stems, src_files, errors)
    if errors:
        sys.stderr.write(f"validate-topics: {len(errors)} problem(s) across {n} topic note(s)\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    extra = f", {len(ADVISORIES)} advisory" if ADVISORIES else ""
    print(f"validate-topics: ok ({n} topic notes{extra})")
    for a in ADVISORIES:
        print(f"  ~ {a}")


if __name__ == "__main__":
    main()
