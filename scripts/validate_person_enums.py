#!/usr/bin/env python3
"""Read-only guard: person-file enum fields hold only their allowed values.

Frontmatter fields whose values are fixed menus (vault-templates/person.md is the
spec; the website matches these as literal strings, so an invented spelling
silently breaks rendering and filters, then spreads by imitation):

  type                 person | redirect                        (required)
  life_status          living | deceased | unknown              (required)
  research_confidence       confirmed | probable | uncertain         (required)
  edge_mother        unassessed | open | stalled | brick_wall | disputed | probable | confirmed
  edge_father        (same menu as edge_mother)             (required)

edge_mother/edge_father track the parent edge across its whole life: the
unknown-phase values (open|stalled|brick_wall) mean the parent is unidentified,
the attached-phase values (disputed|probable|confirmed) mean a specific parent is
linked with rising confidence, and unassessed is the not-yet-evaluated default.
See `vault-templates/person.md`. The link<->status consistency invariant
(attached value <=> a real identified parent link) is checked by
validate_relationships.py, not here.

A `type: redirect` file is only a pointer to a canonical person and carries none
of the status fields; it is skipped here.

One advisory (never fails): MAYBE-LIVING — nobody young enough to still be alive
should sit at `deceased`/`unknown` with no `died` recorded. The site's own fallback
redacts an unmarked person only when they were born after `[privacy].birth_year_cutoff`
with no death date, so the band just BELOW that cutoff is unprotected: someone born a
few years earlier can be in their late eighties and publish in full. Excluded people
are skipped (removed from the site entirely, so nothing of theirs can leak).

Keep the *why* behind any flag in the person's prose (Open Questions, Biography),
not in the flag itself. Exits non-zero listing every violation.
"""
import datetime
import glob
import os
import re
import sys
import _vault
from _vault import read_md, scalar, split_frontmatter

# Oldest a person is assumed capable of being. Above it a missing `died` is a research
# gap, not a privacy risk, so flagging would only add noise (the vault's undated
# 18th-century ancestors are exactly that case).
MAX_PLAUSIBLE_AGE = 105

_PARENT_MENU = {"unassessed", "open", "stalled", "brick_wall", "disputed", "probable", "confirmed"}
MENUS = {
    "type": {"person", "redirect"},
    "life_status": {"living", "deceased", "unknown"},
    "research_confidence": {"confirmed", "probable", "uncertain"},
    "edge_mother": set(_PARENT_MENU),
    "edge_father": set(_PARENT_MENU),
}
OPTIONAL = set()


def main():
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    errors = []
    maybe_living = []
    excluded = set(_vault.excluded_config())
    this_year = datetime.date.today().year
    checked = 0
    for f in sorted(files):
        fm, _ = split_frontmatter(read_md(f))
        if fm is None:
            continue
        checked += 1
        rel = os.path.relpath(f, root)
        # A redirect file is just a pointer to a canonical person; it carries none
        # of the status fields, so only its `type` is menu-checked.
        if (scalar(fm, "type") or "").strip() == "redirect":
            continue
        # MAYBE-LIVING (advisory): young enough to be alive, but not marked living and
        # carrying no death date. A known birth year is required — the undated ancestors
        # are unknowable, not suspect.
        stem = os.path.basename(f)[:-3]
        if (stem not in excluded
                and (scalar(fm, "life_status") or "").strip() != "living"
                and not (scalar(fm, "died") or "").strip()):
            born = re.search(r"\b(\d{4})\b", scalar(fm, "born") or "")
            if born and this_year - int(born.group(1)) <= MAX_PLAUSIBLE_AGE:
                maybe_living.append((rel, born.group(1), this_year - int(born.group(1)),
                                     (scalar(fm, "life_status") or "").strip() or "unset"))
        for key, allowed in MENUS.items():
            v = scalar(fm, key)
            v = (v or "").strip()
            if not v:
                if key in OPTIONAL:
                    continue
                errors.append(f"{rel}: {key} is required ({'|'.join(sorted(allowed))})")
                continue
            if v not in allowed:
                errors.append(f"{rel}: {key} must be one of {'|'.join(sorted(allowed))}"
                              f"{' or blank' if key in OPTIONAL else ''} (got {v!r})")

    if maybe_living:
        print(f"MAYBE-LIVING (advisory): {len(maybe_living)} person file(s) not marked "
              f"`living` with no `died` recorded, young enough to be alive:")
        for rel, born, age, life in maybe_living:
            print(f"  ~ {rel}: born {born} (would be {age}), life_status: {life} — set "
                  f"`living` if they are, or record the death.")

    if errors:
        sys.stderr.write(f"validate-person-enums: {len(errors)} problem(s) across {checked} person files\n")
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(f"validate-person-enums: ok ({checked} person files; all enum fields valid"
          + (f"; {len(maybe_living)} advisory)" if maybe_living else ")"))


if __name__ == "__main__":
    main()
