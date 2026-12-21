#!/usr/bin/env python3
"""Read-only guard: relationship links are well-formed and reciprocal.

Errors (exit 1):
  - Every non-empty `father`/`mother` must be a [[wikilink]]. The wikilink (to a
    file stem) is the canonical, machine-readable parent link that the website
    and the guards rely on. A bare name
    (e.g. father: "Jordan Example") silently drops the parent from the site.
    Dangling links (a known ancestor with no file yet) are allowed — only the
    form is checked.
  - NEAR-MISS parent links: a father/mother wikilink that resolves to no file
    exactly, but WOULD match one with accents, case, spacing, or Unicode
    normalization relaxed (e.g. [[Zoe_Muller]] vs Zoë_Müller.md).
    The site and Obsidian both resolve stems exactly, so such a link silently
    drops the parent everywhere — this guard turns that into an error naming
    the intended file.
  - PARENT-STATUS consistency: an attached-phase
    edge_mother/edge_father (confirmed|probable|disputed) requires a real
    identified parent link, and an unknown-phase value (open|stalled|brick_wall)
    requires NO real link. A "real link" is a parent wikilink to an IDENTIFIED
    person — not an anonymous "Unknown ... of ..." placeholder (name begins
    "Unknown "). `unassessed` is allowed with either.

Warnings (printed, exit unaffected):
  - Spouse reciprocity: when A's structured spouse fields (a Vital Information
    `| Spouse |` / `| First wife |` / `| Husband |` row, or a `Spouse:` prose
    line) wikilink B, then B's file should link A back SOMEWHERE — a spouse row,
    prose, or a children pointer all count. Catches a marriage recorded on one
    side only, and mislinked spouses (e.g. a row linking the son instead of the
    father he was named for). Parenthetical links are descriptive, never the
    spouse. The Conflicting Evidence section documents REJECTED links, so it is
    ignored on both sides. Pairs involving a redirect are skipped.
"""
import glob
import os
import re
import sys
import unicodedata
import _vault
from _vault import read_md, scalar, split_frontmatter, wikilinks


def norm(s):
    """Accent-stripped, case/spacing-insensitive key — used ONLY to detect
    near-miss links, never to resolve them (resolution is exact, like the site)."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[ _]+", "_", s.strip().lower())


def links_outside_parens(text):
    """Links outside parentheses — parentheticals describe a relative ("(dau. of
    [[X]])", "(m. [[Y]] 1786)"), they are never the person the field names."""
    return wikilinks(re.sub(r"\([^)]*\)", " ", text or ""))


def drop_discrepancies(body):
    """Remove Conflicting Evidence SECTIONS (the heading through to the next heading
    of the same or higher level) — they document REJECTED links, which must not
    read as live relationships. Only the section goes: sections after it (Document
    Sources, Evidence continuations) keep counting toward reciprocity."""
    out, skip_level = [], None
    for ln in body.split("\n"):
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


# Structured spouse fields: Vital Information table rows labelled Spouse /
# Spouses / Spouse (1) / [First|Second|Third] wife / Wife / Husband, and
# prose "Spouse:"-style lines.
SPOUSE_ROW = re.compile(
    r"(?im)^\|\s*(?:spouses?\b[^|]*|(?:first|second|third)\s+wife\b[^|]*"
    r"|wife\b[^|]*|husband\b[^|]*)\|([^|\n]*)"
)
SPOUSE_LINE = re.compile(
    r"(?im)^[-*\s>]*(?:spouse|first wife|second wife|wife|husband)\s*:\s*(.+)$"
)


def main():
    root = str(_vault.PEOPLE)
    files = glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
    people = {}  # stem -> dict
    errors = []
    for f in sorted(files):
        fm, body = split_frontmatter(read_md(f))
        if fm is None or scalar(fm, "type") != "person":
            continue
        stem = os.path.basename(f)[:-3]
        rel = os.path.relpath(f, root)

        parents = {}
        for key in ("father", "mother"):
            v = (scalar(fm, key) or "").strip()
            if v and not re.match(r"^\[\[[^\]]+\]\]$", v):
                errors.append(f"{rel}: {key} must be a [[wikilink]], got {v!r}")
            links = wikilinks(v)
            parents[key] = links[0] if links else None

        body = drop_discrepancies(body)
        spouses = set()
        for mm in SPOUSE_ROW.finditer(body):
            spouses.update(links_outside_parens(mm.group(1)))
        for mm in SPOUSE_LINE.finditer(body):
            spouses.update(links_outside_parens(mm.group(1)))
        people[stem] = {
            "rel": rel,
            "parents": parents,
            "spouses": spouses,
            "all_links": set(wikilinks(fm)) | set(wikilinks(body)),
            "redirect": scalar(fm, "type") == "redirect" or bool(scalar(fm, "redirect")),
            "name": (scalar(fm, "name") or "").strip(),
            "edge_mother": (scalar(fm, "edge_mother") or "").strip(),
            "edge_father": (scalar(fm, "edge_father") or "").strip(),
        }

    # Near-miss detection: a link that resolves nowhere exactly but matches a stem
    # with accents/case/spacing/normalization relaxed is a broken link with a known
    # intended target — error for parents, warning for spouses.
    norm2stem = {}
    for stem in people:
        norm2stem.setdefault(norm(stem), stem)

    def is_placeholder(target):
        """A parent link points at an anonymous placeholder (name begins 'Unknown '),
        so the parent is unidentified — a frontier, not a real link."""
        if not target:
            return False
        if target.lower().startswith("unknown_"):
            return True
        return people.get(target, {}).get("name", "").lower().startswith("unknown ")

    ATTACHED = {"confirmed", "probable", "disputed"}
    UNKNOWN = {"open", "stalled", "brick_wall"}

    warnings = []
    for stem, p in sorted(people.items()):
        for key, target in p["parents"].items():
            if not target or target in people:
                continue
            cand = norm2stem.get(norm(target))
            if cand:
                errors.append(
                    f"{p['rel']}: {key} [[{target}]] resolves to no file, but "
                    f"{cand!r} exists — the site and Obsidian drop this link; "
                    f"use the exact stem."
                )
        # Parent-status <-> link consistency
        for key, sfield in (("mother", "edge_mother"), ("father", "edge_father")):
            sv = p[sfield]
            real = bool(p["parents"][key]) and not is_placeholder(p["parents"][key])
            if sv in ATTACHED and not real:
                errors.append(
                    f"{p['rel']}: {sfield} is {sv!r} (a parent is attached) but no "
                    f"identified {key} is linked (empty, or an 'Unknown … of …' placeholder)."
                )
            elif sv in UNKNOWN and real:
                errors.append(
                    f"{p['rel']}: {sfield} is {sv!r} (frontier: {key} unidentified) but "
                    f"an identified {key} IS linked — use an attached value "
                    f"(confirmed|probable|disputed)."
                )
        if p["redirect"]:
            continue
        for sp in sorted(p["spouses"]):
            q = people.get(sp)
            if q is None:
                cand = norm2stem.get(norm(sp))
                if cand and cand != sp:
                    warnings.append(
                        f"{p['rel']}: spouse link [[{sp}]] resolves to no file, "
                        f"but {cand!r} exists — likely a misspelled stem."
                    )
                continue  # truly dangling links are allowed
            if sp == stem or q["redirect"]:
                continue
            if stem not in q["all_links"]:
                warnings.append(
                    f"{p['rel']}: lists spouse [[{sp}]], but {q['rel']} never links "
                    f"{stem} back."
                )

    checked = len(people)
    if warnings:
        sys.stderr.write(f"validate-relationships: {len(warnings)} warning(s)\n")
        for w in warnings:
            sys.stderr.write(f"- {w}\n")
    if errors:
        sys.stderr.write(
            f"validate-relationships: {len(errors)} problem(s) across {checked} person files\n"
        )
        for e in errors:
            sys.stderr.write(f"- {e}\n")
        sys.exit(1)
    print(
        f"validate-relationships: ok ({checked} person files; all parent links are "
        f"wikilinks, spouse links reciprocated)"
        + (f" — {len(warnings)} warning(s)" if warnings else "")
    )


if __name__ == "__main__":
    main()
