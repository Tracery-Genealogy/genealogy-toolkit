#!/usr/bin/env python3
"""Read-only guard: every note stem (filename base) is globally unique across
People/, Source_Notes/, Context/, and Hypotheses/.

`_wikify` (the site) and Obsidian both resolve a `[[stem]]` wikilink by base name
alone, trying person -> source -> topic in that order, with no folder in the
picture. Two notes anywhere in those four trees sharing a stem are therefore
indistinguishable to every wikilink pointing at either one — a collision silently
misroutes links to whichever note the resolver happens to find first.

Exits non-zero (listing every collision) on any duplicate stem.
"""
import glob
import os
import sys
import _vault

ROOTS = ("People", "Source_Notes", "Context", "Hypotheses")


def main():
    vault_root = _vault.VAULT
    stems = {}  # stem -> first rel path seen
    errors = []
    checked = 0
    for top in ROOTS:
        root = str(vault_root / top)
        if not os.path.isdir(root):
            continue
        for f in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
            checked += 1
            stem = os.path.splitext(os.path.basename(f))[0]
            rel = os.path.relpath(f, vault_root)
            if stem in stems:
                errors.append(f"{rel}: duplicate stem {stem!r} (also {stems[stem]}); "
                              "wikilinks cannot tell them apart — merge or rename")
            else:
                stems[stem] = rel

    if errors:
        sys.stderr.write(f"validate-stems: {len(errors)} problem(s) across {checked} notes\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-stems: ok ({checked} notes across {'/'.join(ROOTS)}; all stems unique)")


if __name__ == "__main__":
    main()
