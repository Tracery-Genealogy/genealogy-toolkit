#!/usr/bin/env python3
"""Read-only guard: every `region:` value resolves to the site's place taxonomy.

The region field is free text with structure: a place, or a migration chain
joined by " → " (U+2192). Each segment must be a key from site/places.tsv (every
continent and country, plus US states and Canadian provinces by postal code) or
an alias of one (site/regions.py, or the vault's site config). Otherwise the
website files the person under a gray "Other" bucket, which is how junk values
used to accumulate. Blank region = origin not yet researched, always fine.

A tag names where the place is on today's map. Old names split between today's
countries (Prussia, Pomerania, Galicia) have no alias: tag the modern country
the town lies in, or "Europe" when no town is known. A town or old name that lies
inside one key can be added to the vault's site config, under [regions] `aliases`
("Mainz" = "Germany"). Exits non-zero listing every violation.
"""
import glob
import os
import sys

import _vault
from _vault import read_md, scalar, split_frontmatter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site"))
import regions  # noqa: E402

regions.extend(_vault._config_data()[0].get("regions"))
GUIDANCE = ("tag the place as it lies on today's map: a US state or Canadian province "
            "code, else the country spelled out (site/places.tsv). A name split between "
            "today's countries (Prussia, Pomerania) needs the country its town is in now. "
            "A town or old name inside one key can go in the site config's [regions] `aliases`")


def main():
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors = []
    checked = 0
    for f in sorted(files):
        fm, _ = split_frontmatter(read_md(f))
        if fm is None:
            continue
        checked += 1
        rel = os.path.relpath(f, root)
        region = (scalar(fm, "region") or "").strip()
        if not region:
            continue
        if "->" in region:
            errors.append(f"{rel}: region chains join with ' → ' (U+2192), not '->' (got {region!r})")
            continue
        for seg in region.split("→"):
            seg = seg.strip()
            if not seg:
                errors.append(f"{rel}: region has an empty chain segment (got {region!r})")
            elif not regions.is_known(seg):
                errors.append(f"{rel}: unknown region {seg!r}: {GUIDANCE}")

    if errors:
        sys.stderr.write(f"validate-regions: {len(errors)} problem(s) across {checked} person files\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-regions: ok ({checked} person files; every region resolves to the taxonomy)")


if __name__ == "__main__":
    main()
