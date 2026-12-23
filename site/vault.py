from __future__ import annotations

import datetime as _dt
import html as _html
import re
import sys
import unicodedata
import urllib.parse
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import frontmatter
import markdown
from markupsafe import Markup

import config
import lineage
import thumbs
# The place taxonomy (keys, geographic order, aliases) lives in regions.py and
# places.tsv so the vault guards can import it without the Flask stack.
import regions
from regions import PLACES, REGION_ALIASES, REGION_GROUPS

VAULT = config.VAULT_DIR
PEOPLE = VAULT / "People"
SOURCES_DISK_ROOT = VAULT / "Source_Files"

# `[ \t]*`, NOT `\s*`: `\s` matches a newline, so a key whose value is on the
# following lines (`people:` / `ids:`, any block field) used to swallow the first
# of those lines as its value — `people:` became the string `- "[[First_Slug]]"`,
# which still yields ONE wikilink downstream, so the page rendered a plausible
# subset of the note's people instead of visibly losing them. A block field must
# come out EMPTY here: this fallback cannot represent lists or nested mappings,
# and an obviously blank field is recoverable where a quietly-short one is not.
_FM_FIELD = re.compile(r"^([\w_-]+):[ \t]*(.*)$", re.MULTILINE)
_FM_BLOCK = re.compile(r"^---\n(.*?)\n---", re.DOTALL)

_warned_bad_fm: set[str] = set()


def _safe_load(path: str):
    """Load a frontmatter file, falling back to regex parsing on YAML errors.

    The fallback exists so one malformed note cannot take the whole site (or a
    `/publish` freeze) down — but it is LOSSY: it reads flat `key: value` only,
    so every block field on that note comes back empty. It therefore warns, once
    per file, rather than degrading in silence. `validate_frontmatter.py` is what
    actually catches these; reaching this path at all means a note needs fixing.
    """
    try:
        return frontmatter.load(path)
    except Exception as exc:
        if path not in _warned_bad_fm:
            _warned_bad_fm.add(path)
            print(f"vault: WARNING invalid YAML frontmatter in {path} "
                  f"({type(exc).__name__}) — block fields (people:, ids:, ...) "
                  f"will be EMPTY on this note; run validate_frontmatter.py",
                  file=sys.stderr)
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        fm_match = _FM_BLOCK.match(text)
        if not fm_match:
            post = frontmatter.Post("")
            post.content = text
            return post
        fm_raw = fm_match.group(1)
        content = text[fm_match.end():].lstrip("\n")
        metadata: dict = {}
        for m in _FM_FIELD.finditer(fm_raw):
            key, val = m.group(1), m.group(2).strip().strip('"').strip("'")
            metadata[key] = val
        post = frontmatter.Post(content, **metadata)
        return post

_WIKILINK = re.compile(r"\[\[([^\]|\\]+?)(?:\\?\|[^\]]+)?\]\]")

# ── Region badge colors ─────────────────────────────────────────────────────
#
# Colors are GENERATED, not hand-picked, so no tag stands out more than any other.
# Each region gets a hue based on geography; lightness and chroma are held constant
# across every tag (in OKLCH, a perceptually-uniform space). Because background and
# text share the same hue but sit at a fixed, large lightness gap, contrast — and so
# readability — is essentially identical for every region (~7:1 light, ~8:1 dark,
# above WCAG AAA). Dark-theme variants are derived from the same hue assignment.
#
# New World (the Americas, Oceania) = warm hues, in geographic order (north→south
# in the Americas) running yellow-green → amber → red → red-purple.
# Old World (Europe, Africa, Asia) = cool hues, in geographic order (west→east in
# Europe) running green → teal → blue → purple → magenta.
# Each ramp spreads over only the places the tree uses (_build_region_colors).
#
# Tunable knobs — change these to reshape the whole palette at once. Chroma is
# kept moderate so the chips read as map tints on the paper page, not as neon:
_LIGHT_BG = (0.93, 0.045)   # (OKLCH lightness, chroma) for light-theme background
_LIGHT_FG = (0.42, 0.10)    # ... light-theme text
_DARK_BG = (0.32, 0.045)    # ... dark-theme background
_DARK_FG = (0.86, 0.06)     # ... dark-theme text


def _oklch_hex(L: float, C: float, h_deg: float) -> str:
    """Convert an OKLCH color to an sRGB hex string.

    If the requested chroma falls outside the sRGB gamut, chroma is reduced (never
    lightness) until the color fits, so the lightness/contrast guarantee always holds.
    """
    import math

    def _linear_srgb(chroma: float) -> tuple[float, float, float]:
        h = math.radians(h_deg)
        a, b = chroma * math.cos(h), chroma * math.sin(h)
        l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
        m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
        s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
        return (
            4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
        )

    # Binary-search chroma down to the gamut boundary if needed.
    lo, hi = 0.0, C
    if any(v < -0.001 or v > 1.001 for v in _linear_srgb(C)):
        for _ in range(25):
            mid = (lo + hi) / 2
            if all(-0.001 <= v <= 1.001 for v in _linear_srgb(mid)):
                lo = mid
            else:
                hi = mid
        C = lo
    rgb = _linear_srgb(C)

    def _gamma(x: float) -> int:
        x = max(0.0, min(1.0, x))
        x = 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
        return round(x * 255)

    return "#%02x%02x%02x" % tuple(_gamma(v) for v in rgb)


def _build_region_colors(present: set[str]) -> dict[str, tuple[str, str, str, str]]:
    """Generate (light_bg, light_fg, dark_bg, dark_fg) hex for the places this tree
    uses. Each world gets its own ramp, spread over only the places present, so
    neighbours stay distinct however many countries the taxonomy holds. A place's
    color is therefore the tree's, not fixed across trees. Continents ("Europe",
    an undocumented origin) get none: the neutral badge."""
    colors: dict[str, tuple[str, str, str, str]] = {}

    def add(keys: list[str], hue_at):
        n = len(keys)
        for i, key in enumerate(keys):
            pos = i / (n - 1) if n > 1 else 0.0
            hue = hue_at(pos)
            colors[key] = (
                _oklch_hex(*_LIGHT_BG, hue),
                _oklch_hex(*_LIGHT_FG, hue),
                _oklch_hex(*_DARK_BG, hue),
                _oklch_hex(*_DARK_FG, hue),
            )

    keys = [k for k in regions.ordered(present) if k in PLACES and PLACES[k].kind != "continent"]
    # New World warm ramp: yellow-green (105°) → red → red-purple (−5° ≡ 355°).
    add([k for k in keys if regions.is_new_world(k)], lambda pos: 105 - 110 * pos)
    # Old World cool ramp: green (135°) → teal → blue → purple → magenta (340°).
    add([k for k in keys if not regions.is_new_world(k)], lambda pos: 135 + 205 * pos)
    return colors


_region_colors: Optional[dict[str, tuple[str, str, str, str]]] = None


def _get_region_colors() -> dict[str, tuple[str, str, str, str]]:
    """The tree's badge colors, from every place its people and context notes carry."""
    global _region_colors
    if _region_colors is None:
        present: set[str] = set()
        for d in _people_data_all().values():
            present.update(_resolved_chain(d.get("region")))
        present |= _topic_region_presence()
        _region_colors = _build_region_colors(present)
    return _region_colors

# Branch bar colors (Names page): same generated-OKLCH discipline as the region
# badges — one hue per branch at fixed lightness/chroma so no branch outweighs
# another. Hues come from config (or are auto-spread around the wheel).
_BRANCH_HUES = config.BRANCH_HUES
_BRANCH_BAR_LIGHT = (0.68, 0.09)   # (OKLCH lightness, chroma), light theme
_BRANCH_BAR_DARK = (0.60, 0.08)    # ... dark theme


def get_branch_colors() -> dict[str, dict[str, str]]:
    """One generated bar color per branch, light + dark variants.

    ``fg`` is a same-hue dark foreground for text drawn *on* the branch color
    (the lettered branch chips on the Days/Timeline views). The chip background
    stays mid-lightness in both themes, so a single dark ink reads in both.
    """
    return {
        b: {
            "light": _oklch_hex(*_BRANCH_BAR_LIGHT, h),
            "dark": _oklch_hex(*_BRANCH_BAR_DARK, h),
            "fg": _oklch_hex(0.32, 0.06, h),
        }
        for b, h in _BRANCH_HUES.items()
    }


def branch_tag(branch: str | None) -> Markup:
    """Render a branch as the full name inside a colored box.

    The new branch aesthetic: the same generated branch hue the Days/Timeline
    swatches use, but the person header/panel has room for the whole name inside
    the chip rather than a single-letter square. Colors come from
    ``get_branch_colors`` as inline custom props, read by ``.branch-tag`` with a
    dark-theme background override — the same pattern as the region badges. A
    falsy/unknown branch yields nothing.
    """
    if not branch:
        return Markup("")
    c = get_branch_colors().get(branch)
    if not c:
        return Markup("")
    name = _html.escape(branch)
    return Markup(
        f'<span class="branch-tag" '
        f'style="--bs-bg:{c["light"]};--bs-bgd:{c["dark"]};--bs-fg:{c["fg"]}" '
        f'title="{name} branch">{name}</span>'
    )


def _branches_for_slugs(slugs) -> list[str]:
    """Branches of the people a note names, deduped and ordered by BRANCH_ORDER.

    Resolves through the *public* people map, so a note that names only an
    excluded/living person contributes no branch (privacy preserved). The first
    element is the note's "primary" branch — the bucket it files under when the
    Research page is grouped by branch.
    """
    pd = _people_data()
    out: list[str] = []
    for s in slugs:
        rec = pd.get(s)
        if rec and rec["branch"] and rec["branch"] not in out:
            out.append(rec["branch"])
    order = {b: i for i, b in enumerate(BRANCH_ORDER)}
    out.sort(key=lambda b: order.get(b, 99))
    return out


def _off_side_source(path) -> bool:
    """In a tree limited to some branches, a source note filed under another
    branch (Source_Notes/<Category>/<Branch>/...) is withheld like a private note."""
    if not ONLY_BRANCHES:
        return False
    try:
        parts = Path(path).resolve().relative_to((VAULT / "Source_Notes").resolve()).parts
    except ValueError:
        return False
    return len(parts) >= 3 and parts[1] in config.ALL_BRANCHES and parts[1] not in SCOPE_BRANCHES


def _off_side_topic(fm) -> bool:
    """A context or hypothesis note about people this tree leaves out, all of them on
    other branches, is withheld like a private note. One that names nobody stays."""
    slugs = [s for s in _note_people(fm) if s in _people_data_all()]
    return bool(slugs) and all(s in _OFF_BRANCH for s in slugs)


def _branch_from_source_path(path) -> Optional[str]:
    """The branch encoded in a source note's folder, or None.

    Source notes file under ``Source_Notes/<Category>/<Branch>/…``; the second
    path component is the branch. Used as a fallback when a note's linked people
    resolve to no public branch (all living/excluded/unresolved), so the note
    still groups under its real branch instead of "General". Returns None for a
    note filed directly under a category (no branch segment) or an unrecognized
    segment.
    """
    try:
        rel = Path(path).resolve().relative_to((VAULT / "Source_Notes").resolve())
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) >= 3 and parts[1] in BRANCH_ORDER:
        return parts[1]
    return None


def region_badge_style(region: str) -> str:
    """Return inline CSS custom properties for a single-place region badge.

    Emits light- and dark-theme background/text pairs as custom properties; the CSS
    picks the right pair per theme. Returns "" for an unknown place so the badge falls
    back to the neutral default defined in CSS.
    """
    key = region.split("→")[-1].strip() if "→" in region else region.strip()
    key = REGION_ALIASES.get(key, key)
    entry = _get_region_colors().get(key)
    if not entry:
        return ""
    l_bg, l_fg, d_bg, d_fg = entry
    return f"--rb-bg:{l_bg};--rb-fg:{l_fg};--rb-bgd:{d_bg};--rb-fgd:{d_fg}"


def region_keys(region: Optional[str]) -> str:
    """Canonical pipe-joined place keys for a region value: "TX → Germany" → "TX|Germany".

    Keys are alias-resolved (so "New Netherland (NY)" matches an NY filter) and
    de-duplicated. This is the ``data-regions`` attribute the client-side region
    filter (static/tree-filter.js) matches against.
    """
    if not region:
        return ""
    keys: list[str] = []
    for part in str(region).split("→"):
        key = REGION_ALIASES.get(part.strip(), part.strip())
        if key and key not in keys:
            keys.append(key)
    # Old World → New World crossers also carry the reserved Immigrants key, so
    # the filter's pinned Immigrants option matches through the same predicate.
    if keys and is_immigrant_chain(region):
        keys.append(IMMIGRANT_KEY)
    return "|".join(keys)


def _ordered_places(present: set[str]) -> list[tuple[str, list[str]]]:
    """(group label, ordered keys) for a set of place keys, in the geographic order
    the palette runs on (regions.sort_key): a country with states or provinces is
    its own group (USA, Canada), other places group by continent, and anything
    outside the taxonomy lands in an alphabetical "Other" group."""
    groups: list[tuple[str, list[str]]] = []
    for k in regions.ordered(present - {IMMIGRANT_KEY}):
        label = regions.group_label(k)
        if groups and groups[-1][0] == label:
            groups[-1][1].append(k)
        else:
            groups.append((label, [k]))
    return groups


def _region_option_groups(present: set[str]) -> list[dict]:
    """_ordered_places as _filter_dropdown macro groups
    ({"label", "options": [{"value", "label", "style"}]})."""
    return [
        {
            "label": label,
            "options": [
                {"value": k, "label": k, "style": region_badge_style(k)} for k in keys
            ],
        }
        for label, keys in _ordered_places(present)
    ]


def get_region_options() -> list[dict]:
    """Grouped options for the region-filter dropdown, from the places people
    carry. Only groups with at least one key present in the vault are returned;
    the reserved Immigrants key never appears here — the partial pins it
    separately."""
    present: set[str] = set()
    for d in _people_data().values():
        if d.get("region"):
            present.update(region_keys(d["region"]).split("|"))
    return _region_option_groups(present)


def _topic_region_presence() -> set[str]:
    """Place keys present in context notes' region chains (Immigrants excluded)."""
    _ensure_topic_index()
    present: set[str] = set()
    for e in _topics_by_stem.values():
        if e["section"] == "context" and e.get("region_keys"):
            present.update(e["region_keys"].split("|"))
    return present - {IMMIGRANT_KEY}


def get_topic_region_options() -> list[dict]:
    """Region-filter dropdown options for the /context page — built from the
    places context notes actually carry, not from people."""
    return _region_option_groups(_topic_region_presence())


def get_topic_region_order() -> list[str]:
    """Flat canonical place order for the /context page's region axis (the
    geographic order of regions.sort_key, then other alphabetical)."""
    return [k for _, keys in _ordered_places(_topic_region_presence()) for k in keys]


def region_badges(region: str) -> Markup:
    """Render a region string as one colored pill per place, joined by arrows.

    "TX → Germany" becomes two separately-colored ``.region-badge`` spans with a
    plain ``.region-arrow`` between them. A single-place value yields one pill.
    """
    if not region:
        return Markup("")
    parts = [p.strip() for p in region.split("→")]
    parts = [p for p in parts if p]
    pills = [
        f'<span class="region-badge" style="{region_badge_style(p)}">'
        f"{_html.escape(p)}</span>"
        for p in parts
    ]
    inner = '<span class="region-arrow">→</span>'.join(pills)
    return Markup(
        f'<span class="region-tags" title="{_html.escape(region)}">{inner}</span>'
    )


def _resolved_chain(region: Optional[str]) -> list[str]:
    """Alias-resolved place segments of a region value, in chain order."""
    if not region:
        return []
    out: list[str] = []
    for part in str(region).split("→"):
        key = REGION_ALIASES.get(part.strip(), part.strip())
        if key:
            out.append(key)
    return out


# Reserved region-filter key for Old World → New World crossers. Never a place:
# region_keys() appends it to a matching person's data-regions, get_region_options()
# keeps it out of the place groups, and the filter dropdown pins it above them.
IMMIGRANT_KEY = "Immigrants"


def is_immigrant_chain(region: Optional[str]) -> bool:
    """True when a region chain crosses Old World → New World: it starts in Europe,
    Africa or Asia and later reaches the Americas or Oceania. Moves within a world
    (VA → NC, QC → VT, Finland → Sweden) don't count."""
    chain = _resolved_chain(region)
    if len(chain) < 2 or chain[0] not in PLACES or regions.is_new_world(chain[0]):
        return False
    return any(regions.is_new_world(p) for p in chain[1:])


_region_index: Optional[dict] = None


def build_region_index() -> dict:
    """Group people by place for the /regions page.

    Returns ``{"new_world", "old_world", "immigrants", "place_count",
    "people_count", "immigrant_count"}``. new_world/old_world are lists of
    ``{"key", "people"}`` place entries: the Americas and Oceania, then Europe,
    Africa and Asia, each in the palette's geographic order (regions.sort_key),
    with places outside the taxonomy appended alphabetically; a person with a
    migration chain appears under every place in it. immigrants holds the Old World → New World crossers grouped by origin.
    People are oldest first. Counts/bars are computed client-side (regions.js),
    so this only orders the data.
    """
    global _region_index
    if _region_index is not None:
        return _region_index

    def _sort_key(d):
        m = re.search(r"\d{4}", str(d.get("born_year") or ""))
        return (0, int(m.group())) if m else (1, 0)  # unknown birth year last

    by_place: dict[str, list] = {}
    by_origin: dict[str, list] = {}
    people_count = 0
    for d in _people_data().values():
        if d["private"] or not d.get("region"):
            continue
        people_count += 1
        chain = _resolved_chain(d["region"])
        for key in dict.fromkeys(chain):
            by_place.setdefault(key, []).append(d)
        if is_immigrant_chain(d["region"]):
            by_origin.setdefault(chain[0], []).append(d)

    def _entries(keys, buckets):
        return [
            {"key": k, "people": [_row_person(d) for d in sorted(buckets[k], key=_sort_key)]}
            for k in keys
        ]

    places = regions.ordered(by_place)
    new_world = [k for k in places if regions.is_new_world(k)]
    old_world = [k for k in places if not regions.is_new_world(k)]
    origins = regions.ordered(by_origin)
    _region_index = {
        "new_world": _entries(new_world, by_place),
        "old_world": _entries(old_world, by_place),
        "immigrants": _entries(origins, by_origin),
        "place_count": len(by_place),
        "people_count": people_count,
        "immigrant_count": sum(len(v) for v in by_origin.values()),
    }
    return _region_index


def region_count() -> int:
    """Public, non-private people carrying a region (for nav/freeze gating)."""
    return sum(1 for d in _people_data().values() if not d["private"] and d.get("region"))


# ── Attributes tags ─────────────────────────────────────────────────────────────
#
# Curated at-a-glance badges (the `attributes:` frontmatter list): war service,
# public office, clergy, gentry. Colors reuse the region badges' OKLCH
# knobs (_LIGHT_BG/_LIGHT_FG/_DARK_BG/_DARK_FG) but INVERTED — saturated dark
# pill with pale text in light mode (and vice versa in dark) — so the pills read
# as a different species from the pastel region badges when scanning a tree.
# Contrast is the same ~7:1/8:1 by construction since the pairs just swap roles.
# Each tag's hue comes from config (wars warm, red for the Revolution; non-war
# cool). The catalog and its order come from config.
_TAG_CATALOG = {t["slug"]: t for t in config.TAGS}
_TAG_ORDER = {t["slug"]: i for i, t in enumerate(config.TAGS)}


def get_tag_colors() -> dict[str, tuple[str, str, str, str]]:
    """(light_bg, light_fg, dark_bg, dark_fg) hex per tag slug, generated from the
    catalog hues with the region badges' lightness/chroma pairs swapped, so each
    pill is a dark chip with pale ink in light mode (pale chip in dark mode)."""
    return {
        slug: (
            _oklch_hex(*_LIGHT_FG, t["hue"]),
            _oklch_hex(*_LIGHT_BG, t["hue"]),
            _oklch_hex(*_DARK_FG, t["hue"]),
            _oklch_hex(*_DARK_BG, t["hue"]),
        )
        for slug, t in _TAG_CATALOG.items()
    }


_TAG_COLORS = get_tag_colors()

_attributes_index: Optional[dict] = None
_spouse_idx: Optional[dict] = None
_direct_idx: Optional[set] = None
_lineage_idx: Optional[dict] = None


def _direct_line_slugs() -> set:
    """Slugs on the family's direct ancestral line: the focal people plus every
    ancestor reached by climbing father/mother from them. Everyone else in the
    vault (an ancestor's siblings, their in-laws' other kin, cousins) is a
    collateral relative.

    A generation number is NOT a direct-line marker (lineage.generations gives
    one to collaterals like an ancestor's siblings), so membership comes from the
    father/mother links themselves. Built on the full map (excluded people
    included) so it is complete; callers test public slugs against it. Cached;
    reset in reload_data()."""
    global _direct_idx
    if _direct_idx is not None:
        return _direct_idx
    data = _people_data_all()
    _direct_idx = lineage.direct_line(
        {s: (d["father"], d["mother"]) for s, d in data.items()}, FOCAL_SLUGS)
    return _direct_idx


def build_lineage_index() -> dict:
    """Compact slug -> parent-links map for /lineage.json, the data behind the
    client-side focal-person filter (static/focal-filter.js): the browser BFS-climbs
    `f`/`m` to build "this person + all their ancestors", the same closure
    _direct_line_slugs computes server-side from the configured focal people.

    Built strictly from the PUBLIC map — excluded people never appear as keys, and a
    parent link pointing at an excluded (or unknown) slug is nulled, since a slug is
    effectively a name. Private-but-not-excluded people stay in: their names already
    render throughout the site. `n` labels the topbar chip on direct-URL arrivals;
    `g` (generations_back, nullable) lets /generations re-base its slot math on the
    chosen focal person. Cached; reset in reload_data()."""
    global _lineage_idx
    if _lineage_idx is not None:
        return _lineage_idx
    data = _people_data()
    _lineage_idx = {
        slug: {
            "n": d["name"],
            "f": d["father"] if d["father"] in data else None,
            "m": d["mother"] if d["mother"] in data else None,
            "g": d["generations_back"],
        }
        for slug, d in data.items()
    }
    return _lineage_idx


def _spouse_index() -> dict[str, set]:
    """slug -> set of spouse slugs, derived (once) from co-parenthood: the
    `father` and `mother` of any shared child are spouses of each other. This is
    the same pairing the /generations couples use; there is no explicit spouse
    field in the vault."""
    global _spouse_idx
    if _spouse_idx is not None:
        return _spouse_idx
    idx: dict[str, set] = {}
    for d in _people_data().values():
        f, m = d.get("father"), d.get("mother")
        if f and m:
            idx.setdefault(f, set()).add(m)
            idx.setdefault(m, set()).add(f)
    _spouse_idx = idx
    return idx


def build_attributes_index() -> dict:
    """Group tagged people by attributes tag, for the /attributes page.

    Returns ``{"groups": [{"key", "label", "tags": [...]}]}`` where each tag is
    ``{"slug", "label", "title", "people": [...]}`` — only tags carried by at least
    one public, non-private person, in catalog order, bucketed by the tag's
    ``group`` (group order = first appearance in the catalog). Each person is
    ``{"name", "url", "dates", "branch", "description", "born_year"}``, oldest first.
    Counts/bars are computed client-side (attributes.js), so this only orders the data.
    """
    global _attributes_index
    if _attributes_index is not None:
        return _attributes_index
    by_tag: dict[str, list] = {}
    for d in _people_data().values():
        if d["private"]:
            continue
        for slug in d.get("attributes") or []:
            if slug in _TAG_CATALOG:
                by_tag.setdefault(slug, []).append(d)

    def _sort_key(d):
        m = re.search(r"\d{4}", str(d.get("born_year") or ""))
        return (0, int(m.group())) if m else (1, 0)  # unknown birth year last

    def _person(d):
        return {**_row_person(d), "paired": False}

    spouses = _spouse_index()

    def _paired(records):
        """Order a tag's people oldest-first, but pull each person's spouse (if
        that spouse also carries the tag) up directly beneath them, flagged
        ``paired`` so the template can nest/indent the partner."""
        plist = [_person(d) for d in sorted(records, key=_sort_key)]
        by_slug = {p["slug"]: p for p in plist}
        placed: set = set()
        out: list = []
        for p in plist:
            if p["slug"] in placed:
                continue
            placed.add(p["slug"])
            out.append(p)
            partners = [by_slug[s] for s in spouses.get(p["slug"], ()) if s in by_slug]
            for partner in sorted(partners, key=lambda q: _sort_key({"born_year": q["born_year"]})):
                if partner["slug"] in placed:
                    continue
                partner["paired"] = True
                placed.add(partner["slug"])
                out.append(partner)
        return out

    groups: list = []
    group_index: dict[str, dict] = {}
    for t in config.TAGS:
        people = by_tag.get(t["slug"])
        if not people:
            continue
        g = group_index.get(t["group"])
        if g is None:
            g = {"key": t["group"], "label": t["group"], "tags": []}
            group_index[t["group"]] = g
            groups.append(g)
        g["tags"].append({
            "slug": t["slug"],
            "label": t["label"],
            "title": t["title"],
            "people": _paired(people),
        })
    _attributes_index = {"groups": groups}
    return _attributes_index


def attributes_count() -> int:
    """Public, non-private people carrying at least one known tag (for nav hiding)."""
    n = 0
    for d in _people_data().values():
        if d["private"]:
            continue
        if any(s in _TAG_CATALOG for s in (d.get("attributes") or [])):
            n += 1
    return n


def tag_badges(attributes) -> Markup:
    """Render a person's `attributes:` slugs as colored pills, in catalog order.

    Each known slug becomes a ``.tag-badge`` span carrying its label, a full-name
    ``title``, and inline color custom props (read by the CSS with a dark-theme
    override, exactly like the region badges). An unknown slug renders as a
    neutral-gray pill so a typo is visible on the page (and validate_attributes flags
    it). An empty/absent value yields nothing.
    """
    slugs = _as_str_list(attributes)
    if not slugs:
        return Markup("")
    ordered, seen = [], set()
    for s in slugs:
        if s not in seen:
            seen.add(s)
            ordered.append(s)
    ordered.sort(key=lambda s: _TAG_ORDER.get(s, len(_TAG_ORDER)))
    pills = []
    for s in ordered:
        t = _TAG_CATALOG.get(s)
        if t:
            l_bg, l_fg, d_bg, d_fg = _TAG_COLORS[s]
            style = f"--tag-bg:{l_bg};--tag-fg:{l_fg};--tag-bgd:{d_bg};--tag-fgd:{d_fg}"
            pills.append(
                f'<span class="tag-badge" style="{style}" '
                f'title="{_html.escape(t["title"])}">{_html.escape(t["label"])}</span>'
            )
        else:
            pills.append(
                f'<span class="tag-badge tag-badge-unknown" '
                f'title="Unknown tag: {_html.escape(s)}">{_html.escape(s)}</span>'
            )
    return Markup(f'<span class="tag-tags">{"".join(pills)}</span>')


def tag_keys(attributes) -> str:
    """Canonical pipe-joined catalog slugs for a `attributes:` value ("rev_war|gentry").

    This is the ``data-tags`` attribute the client-side Attributes filter matches
    against; unknown slugs are dropped (they have no dropdown option to match).
    """
    slugs = [s for s in _as_str_list(attributes) if s in _TAG_CATALOG]
    return "|".join(dict.fromkeys(slugs))


def get_tag_options() -> list[dict]:
    """Grouped options for the Attributes filter dropdown (_filter_dropdown macro
    format), in catalog order, only tags borne by ≥1 public non-private person.
    Options render as the tag's own inverted pill."""
    present: set[str] = set()
    for d in _people_data().values():
        if d["private"]:
            continue
        present.update(s for s in (d.get("attributes") or []) if s in _TAG_CATALOG)
    groups: list = []
    group_index: dict[str, dict] = {}
    for t in config.TAGS:
        if t["slug"] not in present:
            continue
        g = group_index.get(t["group"])
        if g is None:
            g = {"label": t["group"], "options": []}
            group_index[t["group"]] = g
            groups.append(g)
        l_bg, l_fg, d_bg, d_fg = _TAG_COLORS[t["slug"]]
        g["options"].append({
            "value": t["slug"],
            "label": t["label"],
            "style": f"--tag-bg:{l_bg};--tag-fg:{l_fg};--tag-bgd:{d_bg};--tag-fgd:{d_fg}",
            "badge_class": "tag-badge",
        })
    return groups


def get_generation_options() -> list[dict]:
    """Options for the Generations filter dropdown (_filter_dropdown macro
    format): one entry per generations_back value present among public
    non-private people ("4 · Great-great-grandparents"), plus an Unknown entry
    (matching a blank data-gen) when some people have no derivable generation."""
    values: set[int] = set()
    blank = False
    for d in _people_data().values():
        if d["private"]:
            continue
        g = d.get("generations_back")
        if g is None:
            blank = True
        else:
            values.add(int(g))
    options = [
        {"value": str(n), "label": f"{n} · {_generation_label(n)}"}
        for n in sorted(values)
    ]
    if blank:
        options.append({"value": "", "label": "Unknown"})
    return [{"label": "Generations", "options": options}]


# ── Person-status model markers ───────────────────────────────────────────────
#
# Three fields, three SHAPES — one shape per field, so no two signals collide:
#   research_confidence         -> tier_marker  (3-bar meter; genuinely ordinal)
#   edge_mother/_father  -> a colored └ elbow, everywhere:
#                             * the tree connector into each row (edge_status on the
#                               node) + edge_stub_html for missing parents
#                             * edge_pair_marker — both parents stacked (father top,
#                               mother bottom) + word, in the person header's status
#                               group, after the meter
#                             * edge_badge_html — one elbow + word under the
#                               Mother/Father label of the vitals grid (via _vitalize)
#
# A vault's extensions add markers of their own (the tree_row_end and person_status
# slots), from the frontmatter fields [site].person_fields carries (Person.fields).
#
# Whether a person is a research frontier is NOT a fourth signal: the person header
# says "research frontier" in plain text exactly when count_ancestors() is 0 (i.e.
# nothing is documented above them), and the elbows carry the per-parent confidence.

# research_confidence: confidence in the person's own facts. Context/topic notes store
# the same vocabulary under the legacy field name `evidence_tier` (they share this
# filter), so the pre-migration *_signal spellings are tolerated as a safety net.
_TIER_KEY = {
    "confirmed": "confirmed", "probable": "probable", "uncertain": "uncertain",
    "strong_signal": "confirmed", "moderate_signal": "probable", "speculative": "uncertain",
    "strong": "confirmed", "moderate": "probable",
}

# edge_mother / edge_father: one parent EDGE across its whole lifecycle. An
# unknown phase (parent unidentified -> a research frontier) and an attached phase
# (a specific parent is linked). The palette is deliberately NON-linear (see the
# design doc): cool = still searching, warm-good = solid, warm-bad = trouble.
_EDGE_UNKNOWN = frozenset({"open", "stalled", "brick_wall", "unassessed"})
_EDGE_VALUES = ("unassessed", "brick_wall", "stalled", "open", "disputed", "probable", "confirmed")
_EDGE_LABEL = {
    "unassessed": "unassessed", "brick_wall": "brick wall", "stalled": "stalled",
    "open": "open lead", "disputed": "disputed", "probable": "probable",
    "confirmed": "confirmed",
}

def _edge_norm(status: str | None) -> str:
    """A parent-edge status normalized to one of _EDGE_VALUES (default unassessed)."""
    s = (status or "").strip()
    return s if s in _EDGE_LABEL else "unassessed"


def tier_marker(tier: str | None, label: bool = False) -> Markup:
    """Render the evidence-signal strength as a small monochrome 3-bar meter.

    A quantity form (more bars = stronger evidence) rather than a colored dot, so
    it no longer collides with the branch chips. The
    fill level comes from the class; CSS draws the bars. A falsy ``tier`` (label-
    only tree rows) yields an invisible spacer so row alignment is preserved.

    With ``label=True`` (the person page + side panel) a text word follows the
    bars, wrapped with them in one inline-flex ``.tier-marker`` unit so the
    surrounding meta row's flex ``gap`` can't push the bars away from the word
    (mirrors ``edge_pair_marker``, its neighbour in that row).
    """
    key = _TIER_KEY.get((tier or "").strip())
    if key is None:
        meter = Markup('<span class="tier-meter tier-meter-blank"><i></i><i></i><i></i></span>')
    else:
        meter = Markup(
            f'<span class="tier-meter tier-meter-{key}" '
            f'title="{key} profile confidence"><i></i><i></i><i></i></span>'
        )
    if not label:
        return meter
    text = key or ""
    return Markup(
        f'<span class="tier-marker">{meter}'
        f'<span class="tier-text tier-text-{_html.escape(key or "blank")}">{_html.escape(text)}</span></span>'
    )


def edge_stub_html(sm: str, sf: str, has_mother: bool, has_father: bool) -> str:
    """Dead-end stub lines for a person's UNKNOWN-phase parent edges that have NO
    linked parent row (an empty link — the true frontier). One short colored line
    descending into nowhere per missing parent. When a parent IS linked (even a
    placeholder), the connecting row carries the color instead, so no stub. Empty
    string when nothing is missing."""
    stubs = []
    # Father on top, mother on bottom (the stubs stack vertically in CSS).
    for role, st, present in (("father", _edge_norm(sf), has_father),
                              ("mother", _edge_norm(sm), has_mother)):
        if not present and st in _EDGE_UNKNOWN:
            stubs.append(
                f'<i class="edge-stub edge-{st}" '
                f'title="{role.title()}: {_html.escape(_EDGE_LABEL[st])}"></i>'
            )
    return f'<span class="edge-stubs">{"".join(stubs)}</span>' if stubs else ""


def edge_badge_html(role: str, status: str) -> str:
    """One parent edge as a colored └ elbow + word, for the Mother/Father rows of
    the vitals grid (_vitalize). The same elbow the tree draws (`.edge-swatch`
    shares its geometry with `.edge-stub`), so the vitals row and the tree
    connector read as one signal. Its arms point up and RIGHT — toward the parent's
    name in the adjacent cell — so it reads as the line turning toward them; don't
    flip it. The values are NOT ordinal, so no meter. ``unassessed`` — the default,
    on most files — renders nothing rather than a grey chip on every page (the
    header's edge_pair_marker always shows it, so the page never loses the signal).
    """
    st = _edge_norm(status)
    if st == "unassessed":
        return ""
    word = _html.escape(_EDGE_LABEL[st])
    return (f'<span class="edge-badge edge-{st}" '
            f'title="{role.title()} link: {word}">'
            f'<i class="edge-swatch"></i>{word}</span>')


def edge_pair_marker(obj) -> Markup:
    """BOTH parent edges as one stacked-elbow glyph + word, for the person header's
    status group (after tier_marker). ``obj`` may be a dict or a
    PersonStub/Person.

    The elbows are the same └ the tree draws on every row — `.edge-stub` geometry,
    father on top and mother on bottom, matching edge_stub_html's stacking — so the
    header and the tree below it speak one shape. The word is the shared edge
    vocabulary: one word when both edges agree, otherwise ``father / mother`` in the
    glyph's own top-to-bottom order, so the slash maps onto the stack.

    Unlike edge_badge_html this ALWAYS renders, ``unassessed`` included (dimmed),
    because nothing in the status group ever vanishes — tier_marker keeps a blank
    spacer rather than disappearing.
    """
    def _get(name: str) -> str:
        return obj.get(name, "") if isinstance(obj, dict) else getattr(obj, name, "")

    # Father first throughout: the elbows stack father-over-mother, and the word
    # order has to match or the slash means nothing.
    f, m = _edge_norm(_get("edge_father")), _edge_norm(_get("edge_mother"))
    elbows = "".join(f'<i class="edge-stub edge-{st}"></i>' for st in (f, m))

    def _word(st: str) -> str:
        return f'<span class="edge-word edge-{st}">{_html.escape(_EDGE_LABEL[st])}</span>'

    words = _word(f) if f == m else (
        f'{_word(f)}<span class="edge-pair-sep" aria-hidden="true">/</span>{_word(m)}'
    )
    return Markup(
        f'<span class="edge-pair" title="Parent links — father: {_html.escape(_EDGE_LABEL[f])}, '
        f'mother: {_html.escape(_EDGE_LABEL[m])}">'
        f'<span class="edge-pair-elbows">{elbows}</span>{words}</span>'
    )


# ── Data classes ───────────────────────────────────────────────────────────────

@dataclass
class PersonStub:
    side: str          # first folder under People/ ("" in a flat, uncurated vault)
    surname: str
    slug: str
    name: str
    born_year: str = ""
    died_year: str = ""
    private: bool = False
    research_confidence: str = "uncertain"       # confidence in this person's own facts
    # The frontmatter fields [site].person_fields names, for extensions to show
    # ({} for a private person).
    fields: dict = field(default_factory=dict)
    edge_mother: str = "unassessed"       # parent EDGE up to the mother
    edge_father: str = "unassessed"       # parent EDGE up to the father
    fm_side: str = ""  # `side` from frontmatter (one of the configured sides)
    branch: str = ""   # `branch` from frontmatter (one of the configured branches)
    generations_back: Optional[int] = None  # ancestral steps from focal people; None if not derivable
    description: str = ""
    region: Optional[str] = None
    attributes: list = field(default_factory=list)  # curated at-a-glance tags (the `attributes:` frontmatter list), rendered as colored badges
    sex: str = "U"  # M / F / U (normalized first letter); drives the Sex filter's data-sex

    @property
    def url(self) -> str:
        return f"/person/{self.slug}"

    @property
    def display_dates(self) -> str:
        if self.private:
            return "(private)"
        if self.born_year and self.died_year:
            return f"{self.born_year}–{self.died_year}"
        if self.born_year:
            return f"b. {self.born_year}"
        return ""


@dataclass
class Person(PersonStub):
    body_html: str = ""
    # The body AFTER the ## Children slot (Evidence etc.), kept as raw markdown
    # and rendered by render_body_post — deliberately NOT at load time. The Children
    # section sits between this and body_html on the page, and citations number by
    # first appearance, so the three have to render in reading order: body_html →
    # children → this. See render_body_post.
    post_md: str = ""
    father_slug: Optional[str] = None
    mother_slug: Optional[str] = None
    avatar_stem: str = ""  # `avatar:` wikilink target (a source-note stem), or ""
    # Per-page citation collector, populated while the body is rendered: the bare
    # source-note wikilinks found in the body (incl. the Vitals Source column), in
    # first-appearance order. build_person_sources turns it into the numbered
    # reference list. See Citations / _wikify.
    cites: Optional["Citations"] = None
    age_at_death: str = ""  # computed "aged N" label for the header; "" when dates are too coarse or private


@dataclass
class TreeNode:
    stub: Optional[PersonStub]
    label: str
    children: list  # List[TreeNode]
    # Confidence of the parent-child link to the node directly ABOVE this one in
    # the tree (colors that connector). "" for a root, which has nothing above it.
    edge_status: str = ""
    # Pre-rendered dead-end stub lines for this person's own unlinked frontier
    # parents (ancestry direction only); "" when nothing is missing.
    missing_html: str = ""


# ── People index (built once, cached) ─────────────────────────────────────────

_pdata: Optional[dict[str, dict]] = None       # public map: EXCLUDED_SLUGS removed
_pdata_all: Optional[dict[str, dict]] = None   # full map, including excluded people

# Focal people used to locate the roots of the pedigree branches.
FOCAL_SLUGS = config.FOCAL_SLUGS
# People removed from the public site entirely (not merely redacted): typically the
# living focal couple and their parents. Their markdown stays in the vault as-is; every
# view the website builds reads through _people_data(), which drops these slugs,
# so they never resolve, render, link, or appear in any tree. The home pedigree
# (get_pedigree_forest) climbs past them via the unfiltered _people_data_all().
EXCLUDED_SLUGS = config.EXCLUDED_SLUGS
# A tree limited to some branches ([people].branches) adds everyone on the other
# branches to EXCLUDED_SLUGS when the people load; they are kept here too, so the
# notes below can tell "off this tree's branches" from "living or withheld".
ONLY_BRANCHES = config.ONLY_BRANCHES
SCOPE_BRANCHES = config.SCOPE_BRANCHES
_OFF_BRANCH: set[str] = set()
# Anyone born after this year with no death date is treated as living (see _is_private).
PRIVACY_BIRTH_CUTOFF = config.PRIVACY_BIRTH_CUTOFF
SIDE_ORDER = config.SIDE_ORDER
SIDE_BLURB = config.SIDE_BLURB
BRANCH_ORDER = config.BRANCH_ORDER
BRANCH_BLURB = config.BRANCH_BLURB
_BRANCH_TO_SIDE = config.BRANCH_TO_SIDE


def _derive_side(branch: str, folder: str = "") -> str:
    """A person's side, derived from `branch` via the configured branch_to_side
    map (so it never needs storing on the file); the folder name is a
    last-resort fallback for an unmapped branch."""
    return _BRANCH_TO_SIDE.get(branch) or folder


def _first_wl(val) -> Optional[str]:
    """First wikilink target inside a frontmatter value, or None.

    An unquoted `father: [[Slug]]` reaches YAML as a nested list, whose str()
    form wraps the slug in Python quotes — strip them so the link still resolves.
    """
    if not val:
        return None
    m = _WIKILINK.findall(str(val))
    return m[0].strip("'\" ") if m else None


def _people_data() -> dict[str, dict]:
    """Build (once) a slug -> record map straight from frontmatter.

    Every person file carries `father`/`mother`/`branch` in frontmatter, so this
    is the single source of truth for the index, the pedigree, and the browse
    list. The person's side is derived from `branch` (via branch_to_side) and is
    not stored on the file.

    The canonical layout is People/<branch>/<surname>/<slug>.md, but any depth
    indexes fine — a flat GEDCOM-imported People/*.md included. Missing path
    segments fall back to frontmatter (`surname:`, then the name's last word).
    """
    global _pdata, _pdata_all
    if _pdata is not None:
        return _pdata
    _pdata_all = {}
    for f in PEOPLE.rglob("*.md"):
        parts = f.relative_to(PEOPLE).parts
        folder_side = parts[0] if len(parts) > 1 else ""
        path_surname = parts[-2] if len(parts) > 2 else ""
        fm = _safe_load(str(f)).metadata
        branch = str(fm.get("branch", "") or "").strip()
        fm_surname = str(fm.get("surname", "") or "").strip()
        name = str(fm.get("name") or f.stem.replace("_", " "))
        surname = path_surname or fm_surname or (name.rsplit(None, 1)[-1] if name.strip() else "(Unknown)")
        _sm = _edge_norm(fm.get("edge_mother"))
        _sf = _edge_norm(fm.get("edge_father"))
        _pdata_all[f.stem] = {
            "path": f,
            "folder_side": folder_side,
            "surname": surname,
            "slug": f.stem,
            "name": name,
            "born": _date_text(fm.get("born")),
            "died": _date_text(fm.get("died")),
            "born_year": _year(fm.get("born")),
            "died_year": _year(fm.get("died")),
            "born_approx": _is_approx(fm.get("born")),
            "died_approx": _is_approx(fm.get("died")),
            "born_yr": _year_token(fm.get("born")),
            "died_yr": _year_token(fm.get("died")),
            "born_md_label": _md_label(fm.get("born")),
            "died_md_label": _md_label(fm.get("died")),
            "born_md": _month_day(fm.get("born")),
            "died_md": _month_day(fm.get("died")),
            "private": _is_private(fm),
            # Person-status fields; live enums are defined in vault-templates/person.md.
            "research_confidence": str(fm.get("research_confidence", "uncertain") or "uncertain").strip(),
            "fields": person_fields(fm),
            "edge_mother": _sm,
            "edge_father": _sf,
            "side": _derive_side(branch, folder_side),
            "branch": branch,
            "father": _first_wl(fm.get("father")),
            "mother": _first_wl(fm.get("mother")),
            "generations_back": None,  # set per tree below (lineage.py)
            # A private (living) person is a name only: no description, place
            # or badges anywhere on the site, so nothing downstream has to remember.
            "description": "" if _is_private(fm) else str(fm.get("description", "") or "").strip(),
            "region": None if _is_private(fm) else (str(fm.get("region", "") or "").strip() or None),
            "attributes": [] if _is_private(fm) else _as_str_list(fm.get("attributes")),
            "fm_surname": fm_surname or surname,
            "sex": (str(fm.get("sex", "") or "").strip().upper()[:1] or "U"),
            "avatar_stem": _first_wl(fm.get("avatar")) or "",
            "age_at_death": _age_at_death(fm.get("born"), fm.get("died")),
        }
    # Generation numbers count from this tree's focal people, over everyone (the
    # excluded included, so the count climbs through them).
    gens = lineage.generations(
        {s: (d["father"], d["mother"]) for s, d in _pdata_all.items()}, FOCAL_SLUGS)
    for s, d in _pdata_all.items():
        d["generations_back"] = gens.get(s)
    if ONLY_BRANCHES:
        off = {s for s, d in _pdata_all.items() if d["branch"] not in SCOPE_BRANCHES}
        _OFF_BRANCH.update(off)
        EXCLUDED_SLUGS.update(off)
    # Public map drops the web-excluded people; every downstream consumer
    # (resolve, browse, names, trees, sources) reads this one.
    _pdata = {s: d for s, d in _pdata_all.items() if s not in EXCLUDED_SLUGS}
    _report_load()
    return _pdata


def _report_load() -> None:
    """One startup line with the load counts, plus loud warnings for the two
    misconfigurations that otherwise render as a silently blank site (an empty
    or mislocated People/ tree, and focal slugs that match no file) and a note
    when excluded people leave gaps in the tree."""
    print(f"genealogy-site: loaded {len(_pdata)} people "
          f"({len(_pdata_all)} incl. excluded) from {VAULT}")
    if not _pdata_all:
        print(f"genealogy-site: WARNING: no person files found under {PEOPLE}/ — "
              "the site will render empty. Check [vault].path in the site config; "
              "person files are markdown with YAML frontmatter, anywhere under People/.")
        return
    missing = [s for s in FOCAL_SLUGS if s not in _pdata_all]
    if missing:
        print(f"genealogy-site: WARNING: focal people not found in the vault: "
              f"{', '.join(missing)} — the home pedigree is rooted at the focal "
              "people's grandparents, so it will be empty. Each [people].focal "
              "entry must match a person's file name (without .md).")
    gapped = sorted({p for d in _pdata.values()
                     for p in (d["father"], d["mother"])
                     if p in EXCLUDED_SLUGS and p not in _OFF_BRANCH})
    if gapped:
        print(f"genealogy-site: NOTE: excluded people are parents of people on "
              f"the site: {', '.join(gapped)} — their tree links and children "
              "entries are gaps by design. If someone is excluded only because "
              "they are living, drop them from [people].excluded: living people "
              "already render as redacted stubs, which keeps the ancestry "
              "chain intact.")


def _people_data_all() -> dict[str, dict]:
    """Full slug -> record map, including web-excluded people. Use only where the
    excluded people must still be traversed (the pedigree forest climbs through
    them to reach the grandparent roots)."""
    if _pdata_all is None:
        _people_data()
    return _pdata_all


_children_idx: Optional[dict[str, list[str]]] = None


def _children_index() -> dict[str, list[str]]:
    """Build (once) a parent-slug -> child-slugs map, inverted from every
    person's `father`/`mother` frontmatter.

    This is the authoritative source for descendants. It uses the validated
    parent links (guarded by validate_relationships.py) instead of scraping the
    prose "Children" section, which also picks up spouses and grandchildren
    mentioned in a child's description. Children are ordered by birth year.
    """
    global _children_idx
    if _children_idx is not None:
        return _children_idx
    data = _people_data()
    idx: dict[str, list[str]] = {}
    for slug, d in data.items():
        for parent in (d["father"], d["mother"]):
            if parent and parent in data:
                idx.setdefault(parent, []).append(slug)
    for parent, kids in idx.items():
        deduped = list(dict.fromkeys(kids))  # guard against father == mother
        deduped.sort(key=lambda s: (data[s]["born_year"] or "", data[s]["name"]))
        idx[parent] = deduped
    _children_idx = idx
    return _children_idx


def resolve(slug: str) -> Optional[tuple[str, str, str]]:
    d = _people_data().get(slug)
    return (d["folder_side"], d["surname"], d["slug"]) if d else None


def _person_path(slug: str) -> Optional[Path]:
    """The markdown file behind a public person, or None. The path is recorded
    at scan time, so it works for any layout depth under People/."""
    d = _people_data().get(slug)
    return d["path"] if d else None


def _stub_from_data(d: dict) -> PersonStub:
    return PersonStub(
        side=d["folder_side"], surname=d["surname"], slug=d["slug"], name=d["name"],
        born_year=d["born_year"], died_year=d["died_year"], private=d["private"],
        research_confidence=d["research_confidence"], fields=d["fields"],
        edge_mother=d["edge_mother"], edge_father=d["edge_father"],
        fm_side=d["side"], branch=d["branch"], generations_back=d["generations_back"],
        description=d["description"], region=d.get("region"),
        attributes=d.get("attributes", []),
        sex=d.get("sex", "U"),
    )


def _row_person(d: dict) -> dict:
    """Normalized person dict for the shared person_row macro (_person_row.html),
    which every Explore page renders its people through. One shape everywhere:
    identity + display fields (name, url, dates, branch, description, region,
    attributes) plus the data-attribute keys the client-side filters match on
    (region_keys, tags, gen, sex, direct). A private (living) person keeps their
    name and "(private)" dates but sheds description, region, and attributes —
    the same redaction the tree applies."""
    stub = _stub_from_data(d)
    private = d["private"]
    region = None if private else d.get("region")
    attributes = [] if private else (d.get("attributes") or [])
    description = "" if private else (d["description"] or "")
    if not description.replace("–", "").replace("-", "").strip():
        description = ""  # placeholder-dash descriptions render as nothing (tree rule)
    return {
        "slug": d["slug"],
        "name": d["name"],
        "url": stub.url,
        "dates": stub.display_dates,
        "branch": d["branch"],
        "born_year": d["born_year"],
        "description": description,
        "region": region,
        "region_keys": region_keys(region),
        "attributes": attributes,
        "tags": tag_keys(attributes),
        "gen": "" if d.get("generations_back") is None else str(d["generations_back"]),
        "sex": d["sex"] if d.get("sex") in ("M", "F") else "U",
        "direct": d["slug"] in _direct_line_slugs(),
    }


# ── Frontmatter helpers ────────────────────────────────────────────────────────

def _date_text(val) -> str:
    """A `born:`/`died:` value as the vault's date grammar writes it ("" when blank)."""
    text = str(val if val is not None else "").strip().strip("'\"").strip()
    return "" if text in ("—", "–", "-", "None") else text


def _year(val) -> str:
    if val is None:
        return ""
    if isinstance(val, int):
        return str(val)
    if hasattr(val, "year"):
        return str(val.year)
    m = re.search(r"\b(\d{4})\b", str(val))
    return m.group(1) if m else ""


def _is_approx(val) -> bool:
    """True when a date value is inexact: a GEDCOM qualifier ("abt/bef/aft/bet
    1850"), a decade ("1850s"), or anything coarser than a full year. An exact
    date object or a bare YYYY / YYYY-MM / YYYY-MM-DD is not approximate."""
    if val is None or val == "":
        return False
    if hasattr(val, "year") and not isinstance(val, str):
        return False
    s = str(val).strip()
    if re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", s):
        return False
    return bool(re.search(r"\d", s))  # has a year but isn't a clean date → inexact


_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _year_token(val) -> str:
    """The leading YEAR for a timeline row, year-first and keeping qualifiers:
    1850 / c. 1850 (abt) / 1850s / bef 1850 / 1850–1860 (from "bet … and …").
    The month/day, if any, is rendered separately by _md_label."""
    if val is None or val == "":
        return ""
    if hasattr(val, "year") and not isinstance(val, str):
        return str(val.year)
    s = str(val).strip()
    m = re.fullmatch(r"(\d{4})-\d{2}(-\d{2})?", s)  # YYYY-MM or YYYY-MM-DD → year
    if m:
        return m.group(1)
    if re.fullmatch(r"\d{4}", s):
        return s
    m = re.fullmatch(r"bet\.?\s+(\d{4})\s+and\s+(\d{4})", s, re.I)
    if m:
        return f"{m.group(1)}–{m.group(2)}"
    return re.sub(r"^abt\.?\s+", "c. ", s)  # "abt 1850" → "c. 1850"; bef/aft/1850s kept


def _md_label(val) -> str:
    """The month (and day, if known) of a date, with no year: "Mar 14", "Mar",
    or "" when the value carries no month. Pairs with _year_token."""
    if val is None or val == "":
        return ""
    if hasattr(val, "month") and hasattr(val, "day") and not isinstance(val, str):
        return f"{_MONTH_ABBR[val.month - 1]} {val.day}"
    s = str(val).strip()
    m = re.fullmatch(r"\d{4}-(\d{2})-(\d{2})", s)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{_MONTH_ABBR[int(m.group(1)) - 1]} {int(m.group(2))}"
    m = re.fullmatch(r"\d{4}-(\d{2})", s)
    if m and 1 <= int(m.group(1)) <= 12:
        return _MONTH_ABBR[int(m.group(1)) - 1]
    return ""


def _month_day(val) -> Optional[tuple[int, int]]:
    """(month, day) for a FULL calendar date only; None otherwise.

    Only an exact YYYY-MM-DD can be pinned to a day of the year — year-only,
    YYYY-MM, and qualified values ("abt 1850") all return None and so drop off
    the calendar. YAML parses a bare YYYY-MM-DD into a datetime.date (hence the
    duck-typed month/day check); partial/quoted dates stay strings."""
    if val is None:
        return None
    if hasattr(val, "month") and hasattr(val, "day") and not isinstance(val, str):
        return (val.month, val.day)
    m = re.fullmatch(r"\s*(\d{4})-(\d{2})-(\d{2})\s*", str(val))
    if not m:
        return None
    mo, da = int(m.group(2)), int(m.group(3))
    return (mo, da) if 1 <= mo <= 12 and 1 <= da <= 31 else None


def _age_at_death(born, died) -> str:
    """Age at death as a parenthetical label ("aged 67", "aged 66–67",
    "aged ~67", "aged 4 months"), computed from the raw born/died frontmatter
    values, or "" when the dates are too coarse to state honestly.

    Precision follows the data: two full YYYY-MM-DD dates give an exact age (or
    months/days for an infant); year-only precision gives the honest two-value
    range that a missing birthday leaves open; an "abt"/decade qualifier gives a
    "~" estimate. Bounded qualifiers (bef/aft/bet) and missing dates say nothing,
    since the true age could span many years."""
    by, dy = _year(born), _year(died)
    if not by or not dy:
        return ""
    # bef/aft/bet leave the age open across too wide a span to state.
    for v in (born, died):
        if re.match(r"\s*(bef|aft|bet)\b", str(v), re.I):
            return ""
    by, dy = int(by), int(dy)
    if dy < by:
        return ""  # bad data: died before born
    bmd, dmd = _month_day(born), _month_day(died)

    # Both full calendar dates → exact age, to the day.
    if bmd and dmd:
        try:
            bd, dd = _dt.date(by, *bmd), _dt.date(dy, *dmd)
        except ValueError:
            bd = dd = None
        if bd and dd:
            years = dy - by - ((dmd[0], dmd[1]) < (bmd[0], bmd[1]))
            if years >= 1:
                return f"aged {years}"
            # Infant: express in months, or days under a month old.
            months = (dy - by) * 12 + (dmd[0] - bmd[0]) - (dmd[1] < bmd[1])
            if months >= 1:
                return f"aged {months} month{'' if months == 1 else 's'}"
            days = (dd - bd).days
            if days >= 1:
                return f"aged {days} day{'' if days == 1 else 's'}"
            return "aged under 1 day"

    # Any "abt"/decade qualifier → a single estimated year.
    if _is_approx(born) or _is_approx(died):
        return f"aged ~{dy - by}"

    # Year-only precision (a missing birthday) → honest two-value range.
    high = dy - by
    low = max(0, high - 1)
    return f"aged {low}" if low == high else f"aged {low}–{high}"


def _numeric_age(d: dict) -> Optional[tuple[int, bool]]:
    """Age at death as a single integer for aggregate stats, or None when the
    dates are too coarse to age. The numeric mirror of _age_at_death: it works
    off the already-derived per-person fields (born_year/died_year plus the
    born_md/died_md day tuples) rather than the raw frontmatter. Excludes
    bef/aft/bet (unbounded or wide ranges — the year tokens carry "bef"/"aft" or
    an en-dash) and died-before-born. Returns (age, approx) where approx is True
    for abt/decade dates, so callers can flag estimated ages."""
    by, dy = d["born_year"], d["died_year"]
    if not by or not dy:
        return None
    for tok in (d["born_yr"], d["died_yr"]):
        s = str(tok)
        if re.match(r"^\s*(bef|aft|bet)\b", s, re.I) or "–" in s:
            return None
    by, dy = int(by), int(dy)
    if dy < by:
        return None
    age = dy - by
    bmd, dmd = d["born_md"], d["died_md"]
    if bmd and dmd and dmd < bmd:  # birthday not yet reached in the death year
        age -= 1
    if age < 0:
        return None
    return age, bool(d["born_approx"] or d["died_approx"])


def _is_private(fm: dict) -> bool:
    if str(fm.get("life_status", "")).lower() == "living":
        return True
    if not fm.get("died"):
        born_year = _year(fm.get("born"))
        try:
            if int(born_year) > PRIVACY_BIRTH_CUTOFF:
                return True
        except (ValueError, TypeError):
            pass
    return False


# ── Markdown rendering ─────────────────────────────────────────────────────────

_WIKILINK_ALIAS = re.compile(r"\[\[([^\]|\\]+?)(?:\\?\|([^\]]+))?\]\]")


class Citations:
    """A per-page numbering registry for inline source-note citations.

    A BARE wikilink to a source note renders as a numbered superscript
    (`<sup><a href="#src-N">N</a></sup>`); the number is assigned by first
    appearance across the whole page body and reused on repeats. One instance is
    shared across every `_render` call for a single page (Vitals table, biography,
    the Children section, research notes) so the numbering — and the reference list
    built from it — is page-global. `order` maps stem → number in citation order.

    First appearance means the caller must render a page's pieces in READING order.
    See load_person, which renders only the first of them, and render_body_post.

    `seal()` closes the registry once the numbers have been read off into the page's
    reference rows (build_person_sources). Allocating a NEW number after that point
    is always a bug — the superscript would have no row to point at — and it is the
    one way this scheme fails silently, so it raises instead. Repeat lookups of a
    stem already numbered stay fine; only a new allocation is a mistake.
    """

    def __init__(self) -> None:
        self.order: dict[str, int] = {}
        self.sealed = False

    def seal(self) -> None:
        self.sealed = True

    def number(self, stem: str) -> int:
        if stem not in self.order:
            if self.sealed:
                raise RuntimeError(
                    f"citation [[{stem}]] was numbered after the page's reference list "
                    "was built, so it would point at a row that does not exist. A body "
                    "render is running out of order — a page renders body_html, then "
                    "build_person_children_html, then render_body_post, and only then "
                    "build_person_sources. See app.py's person routes."
                )
            self.order[stem] = len(self.order) + 1
        return self.order[stem]


def _wikify(body: str, cites: "Citations | None" = None) -> str:
    """Replace [[Slug]] / [[Slug|Display]] with markdown links: a person → /person/,
    a source note → /source/, a topic note → /note/, otherwise plain display text.

    Citation heuristic: when a `cites` registry is supplied, a BARE
    wikilink to a source note (no `|alias`) renders as a numbered superscript
    citation instead of a prose link; an ALIASED wikilink to a source note stays a
    normal prose link. Without a registry (source/topic embeds, the About page) a
    bare source link falls back to a plain /source/ link.

    Withheld notes (no /source/ page to link to) split by why — see
    _private_source_stems / _setaside_notes. A PRIVATE note's link vanishes
    entirely rather than falling back to display text: the stem is typically the
    living person's own name, so printing it would leak exactly what suppressing
    the note protects. A SET-ASIDE note still cites normally — same superscript,
    same numbered reference row — the row just isn't a link.
    """
    _ensure_sources_index()
    _ensure_topic_index()
    dropped = False
    def repl(m: re.Match) -> str:
        nonlocal dropped
        slug = m.group(1)
        alias = m.group(2)
        display = alias or slug.replace("_", " ")
        info = resolve(slug)
        if info:
            return f"[{display}](/person/{info[2]})"
        # Precedence: source note wins over topic note on a stem collision. Post
        # context-note migration the two stem namespaces don't overlap.
        note = _notes_by_stem.get(slug) if _notes_by_stem else None
        if note or slug in _setaside_notes:
            if alias is None and cites is not None:
                n = cites.number(slug)
                return (f'<sup class="cite-ref"><a href="#src-{n}">{n}</a></sup>')
            return f"[{display}]({note['note_url']})" if note else display
        topic = _topics_by_stem.get(slug) if _topics_by_stem else None
        if topic:
            return f"[{display}]({topic['note_url']})"
        if slug in _private_source_stems or slug in _private_topic_stems:
            dropped = True
            return alias or ""
        return display
    # Code is quoted, not linked. A note that writes about a link — "the `people:`
    # list includes `[[Jordan_Example]]`" — means the stem literally, and
    # rewriting it inside the span published the half-converted markdown
    # "[Jordan Example](/person/Jordan_Example)" as code, since the
    # backticks become <code> only after this runs. Fenced blocks and comments are
    # skipped for the same reason.
    protected = [(m.start(), m.end()) for rx in _WIKIFY_LITERAL
                 for m in re.finditer(rx, body, re.S)]
    out = _WIKILINK_ALIAS.sub(
        lambda m: m.group(0) if any(a <= m.start() < b for a, b in protected) else repl(m),
        body)
    return _tidy_after_drop(out) if dropped else out


# Spans where a `[[stem]]` is being shown rather than used (see _wikify).
_WIKIFY_LITERAL = (r"```.*?```", r"`[^`\n]*`", r"<!--.*?-->")


# Punctuation left stranded when a private note's link is removed. A citation
# written as a parenthetical ("born 12 April 1850 ([[note]])") leaves an empty
# "()"; one in a `[[a]]; [[b]]` source list leaves a dangling or doubled ";";
# one after a word leaves a doubled space. The \S guards keep these off leading
# indentation (nested list items) and off a trailing double space (a markdown
# hard line break).
_EMPTY_PARENS_RE = re.compile(r"[ \t]*\(\s*\)")
_SEMI_RUN_RE = re.compile(r";(?:[ \t]*;)+")
_ORPHAN_SEMI_RE = re.compile(r"(?m)(^|[|.,:])[ \t]*;[ \t]*")
_TRAILING_SEMI_RE = re.compile(r"(?m);[ \t]*(?=$|\|)")
_DOUBLE_SPACE_RE = re.compile(r"(?<=\S)[ \t]{2,}(?=\S)")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"(?<=\S)[ \t]+([,.;:)])")


def _tidy_after_drop(text: str) -> str:
    """Close up the punctuation a dropped link leaves behind. Only ever runs on a
    line that actually lost a link, so it can be liberal about separators."""
    text = _EMPTY_PARENS_RE.sub("", text)
    text = _SEMI_RUN_RE.sub(";", text)
    text = _ORPHAN_SEMI_RE.sub(r"\1 ", text)
    text = _TRAILING_SEMI_RE.sub("", text)
    text = _DOUBLE_SPACE_RE.sub(" ", text)
    return _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)


_H2_SECTION_RE = re.compile(r"<h2>(.*?)</h2>(.*?)(?=<h2|\Z)", re.DOTALL)

# Section titles that start collapsed; every other section starts open.
_COLLAPSED_SECTIONS = {"Evidence"}

# The vault's convention headings and field names are Title Case; the site shows
# them in sentence case, like every other heading and label. Display only: the
# vault, the slugs and the checks keep the authored names.
_DISPLAY_NAMES = {
    "Vital Information": "Vital information",
    "Open Questions": "Open questions",
    "Negative Findings": "Negative findings",
    "Conflicting Evidence": "Conflicting evidence",
    "Research Notes": "Research notes",
    "Full Name": "Full name",
}


def _display_name(text: str) -> str:
    return _DISPLAY_NAMES.get(text.strip(), text)


_H3_RE = re.compile(r"<h3>([^<]+)</h3>")


def _collapse_body_sections(html: str) -> str:
    """Wrap each top-level h2 section (h2 through the next h2) in a <details> header bar.

    Open by default unless the title is in _COLLAPSED_SECTIONS. Nested h3 subheadings
    (e.g. Open Questions under Evidence) stay inside their section's content.
    """
    def repl(m):
        title, content = m.group(1), m.group(2)
        open_attr = "" if title.strip() in _COLLAPSED_SECTIONS else " open"
        slug = re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")
        return (
            f'<details class="body-section body-section--{slug}"{open_attr}>'
            f'<summary>{_display_name(title)}</summary>'
            f'<div class="body-section-content">{content}</div>'
            '</details>'
        )
    return _H2_SECTION_RE.sub(repl, html)


_CALLOUT_HEADER_RE = re.compile(r"^>\s*\[!(?P<type>\w+)\][+-]?\s*(?P<title>.*)$")


def _convert_callouts(body: str) -> str:
    """Convert Obsidian callout blocks to styled HTML the markdown renderer keeps intact.

    A callout is a run of consecutive ``>``-prefixed lines whose first line is a header
    like ``> [!note] Title`` (the optional ``+``/``-`` fold marker is accepted and ignored).
    Emits a ``<div class="callout callout--{type}" markdown="1">`` whose body is still
    markdown (processed by the ``md_in_html`` extension), so inner formatting and the
    ``[[wikilinks]]`` already turned into links by ``_wikify`` continue to render. Plain
    ``>`` blockquotes (no ``[!type]`` header) are left untouched.
    """
    lines = body.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        m = _CALLOUT_HEADER_RE.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        ctype = m.group("type").lower()
        header_text = m.group("title").strip()
        # Gather the rest of the contiguous blockquote (lines starting with '>').
        block: list[str] = []
        i += 1
        while i < len(lines) and lines[i].startswith(">"):
            block.append(re.sub(r"^>\s?", "", lines[i]))
            i += 1
        # Obsidian treats everything after [!type] as the (bold) title. That reads
        # well as a short headline above a body, but badly when an author puts a
        # whole paragraph there with no body: it all renders bold. So when there's
        # a body, the header line is the bold title; when there isn't, demote the
        # header text to a normal-weight paragraph under a short type label.
        if block:
            title, body = header_text or ctype.capitalize(), block
        else:
            title, body = ctype.capitalize(), ([header_text] if header_text else [])
        out.append(f'<div class="callout callout--{ctype}" markdown="1">')
        out.append(f'<p class="callout-title" markdown="span">{title}</p>')
        out.append("")
        out.extend(body)
        out.append("</div>")
    return "\n".join(out)


def _render(body: str, cites: "Citations | None" = None) -> str:
    # A table row directly followed by an ATX heading (no blank line) makes the
    # markdown table extension swallow the heading as a data row — a widespread
    # authoring shape in the vault (`| ... |` then `## Biography`). Normalize the
    # blank line in so the heading renders (and sections collapse) as intended.
    body = re.sub(r"(^\|[^\n]*)\n(#{1,6} )", r"\1\n\n\2", body, flags=re.M)
    html = markdown.markdown(
        _convert_callouts(_wikify(body, cites)),
        extensions=["tables", "md_in_html"],
    )
    # Strip a leading <h1> that duplicates the person's name shown in the page header.
    html = re.sub(r"^\s*<h1>[^<]*</h1>\s*", "", html)
    html = _H3_RE.sub(lambda m: f"<h3>{_display_name(m.group(1))}</h3>", html)
    return _wrap_cite_runs(_collapse_body_sections(html))


# Two or more citation superscripts with nothing between them are one citation
# list, and unseparated they read as a single number — "panels.35" for sources 3
# and 5. Wrapping the run in .cite-run lets the stylesheet comma-separate them
# (style.css, the same rule the merged vitals Source cell relies on). The class
# is what scopes it: the CSS sibling combinator ignores text nodes, so an
# unscoped rule would also comma-prefix a citation that merely happens to follow
# another one later in the same paragraph.
#
# Runs here are adjacent because the vault writes them that way ("panels.[[A]][[B]]",
# see validate_citation_spacing.py). A citation separated from the next by prose,
# or by the "; " of a table's Source cell, is left alone.
_CITE_RUN_RE = re.compile(r'(?:<sup class="cite-ref"><a href="#src-\d+">\d+</a></sup>){2,}')


def _wrap_cite_runs(html: str) -> str:
    """Mark each run of directly-adjacent citation superscripts so CSS can
    comma-separate the numbers."""
    return _CITE_RUN_RE.sub(lambda m: f'<span class="cite-run">{m.group(0)}</span>', html)


# ── Place-search shortcuts ─────────────────────────────────────────────────────
# Vital-table rows whose value names a place (alone or after a date, e.g.
# "12 April 1850, France") get a small Google-search icon after the text.

_PLACE_ROW_LABELS = {
    "born", "died", "birth", "death", "birthplace", "deathplace", "burial",
    "buried", "residence", "immigrated", "immigration", "married", "marriage",
    "marriage place", "birth place", "death place", "burial place",
}

# Tokens that make up a date-only value ("abt 1850", "12 April 1850"), which
# has no place to search for.
_DATE_ONLY_TOKENS = {
    "jan", "january", "feb", "february", "mar", "march", "apr", "april", "may",
    "jun", "june", "jul", "july", "aug", "august", "sep", "sept", "september",
    "oct", "october", "nov", "november", "dec", "december",
    "abt", "about", "bef", "before", "aft", "after", "bet", "between", "and",
    "circa", "ca", "c", "est", "estimated", "say", "unknown", "s",
}

_PLACE_ROW_RE = re.compile(
    r"(<tr>\s*<td>(?P<label>[^<]+)</td>\s*<td>)(?P<value>.*?)(</td>)",
    re.DOTALL,
)

_SEARCH_ICON_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>'
)


def _searchable_place(value_html: str) -> Optional[str]:
    """The plain text to Google for a vital-table value cell, or None when a
    search would be useless: empty/unknown cells, date-only values, and long
    discussion-style cells (contested birthplaces etc.) that aren't a place string."""
    text = _html.unescape(re.sub(r"<[^>]+>", "", value_html))
    text = re.sub(r"\s+", " ", text).strip()
    if not text or len(text) > 80 or text.startswith("(") or text in {"—", "-", "?"}:
        return None
    tokens = re.findall(r"[A-Za-zÀ-ÿ]+|\d+", text)
    if all(t.isdigit() or t.lower() in _DATE_ONLY_TOKENS for t in tokens):
        return None
    return text


def _add_place_search(html: str) -> str:
    """Append a Google-search icon link to place-bearing vital-table value cells."""
    def repl(m: re.Match) -> str:
        if m.group("label").strip().lower() not in _PLACE_ROW_LABELS:
            return m.group(0)
        text = _searchable_place(m.group("value"))
        if text is None:
            return m.group(0)
        url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(text)
        icon = (
            f' <a class="place-search" href="{_html.escape(url)}" target="_blank" '
            f'rel="noopener" title="Search this place on Google">{_SEARCH_ICON_SVG}</a>'
        )
        return m.group(1) + m.group("value") + icon + m.group(4)
    return _PLACE_ROW_RE.sub(repl, html)


# ── Vitals table → label-above-value grid ─────────────────────────────────────
# The authored `Field | Value | Source` table renders poorly as a table now that
# the Source column is just citation superscripts (and empty in a quarter of
# rows): _vitalize rewrites it into a responsive grid of label-above-value items
# with the citations attached directly to the value. Only a table whose header
# is exactly Field|Value or Field|Value|Source is touched — other body tables
# (Conflicting Evidence etc.) stay tables. Runs AFTER _add_place_search, whose
# icon rides along inside the value cell.

_VITALS_TABLE_RE = re.compile(
    r"<table>\s*<thead>\s*<tr>\s*<th>Field</th>\s*<th>Value</th>"
    r"(?:\s*<th>Source</th>)?\s*</tr>\s*</thead>\s*<tbody>(?P<rows>.*?)"
    r"</tbody>\s*</table>",
    re.DOTALL,
)
_VITALS_ROW_RE = re.compile(
    r"<tr>\s*<td>(?P<label>.*?)</td>\s*<td>(?P<value>.*?)</td>"
    r"(?:\s*<td>(?P<source>.*?)</td>)?\s*</tr>",
    re.DOTALL,
)
_CITE_SUP_RE = re.compile(r'<sup class="cite-ref">.*?</sup>', re.DOTALL)

# A value whose prose exceeds this gets a "more"/"less" clamp (vitals.js) so a
# paragraph-length cell doesn't dominate the section; its citation superscripts
# and the toggle sit in an always-visible tail, so the numbers show either way.
_VITAL_CLAMP_CHARS = 180

# A trailing Google-search icon on a place value (added by _add_place_search).
# _vitalize peels it off so the citation numbers slot in before it.
_PLACE_ICON_TAIL_RE = re.compile(r'\s*<a class="place-search".*?</a>\s*$', re.S)


def _vitalize(html: str, sm: str = "", sf: str = "") -> str:
    """Rewrite the Vital Information table into a `<div class="vitals-grid">` of
    label|value items (laid out as two column-first tables by CSS), merging each
    row's Source cell into the value: citation superscripts attach directly after
    it (their `; ` separators dropped), leftover free text becomes a muted
    parenthetical, empty cells add nothing. A long value is split into clampable
    prose plus an always-visible tail (the merged citations + a more/less
    toggle), so the numbers stay shown when the prose is collapsed.

    ``sm``/``sf`` are the person's edge_mother / edge_father;
    a non-``unassessed`` edge puts an edge_badge_html marker under the Mother /
    Father label, so the status lives in the frontmatter rather than being
    hand-written into the cell (bold in this table is banned anyway)."""
    def row(m: re.Match) -> str:
        value = m.group("value").strip()
        src = (m.group("source") or "").strip()
        sups = _CITE_SUP_RE.findall(src)
        leftover = _CITE_SUP_RE.sub("", src)
        leftover = re.sub(r"\s*;\s*", " ", leftover).strip(" ;,")
        # Wrapped so the comma separator can be scoped to this run alone: the CSS
        # sibling combinator ignores text nodes, so an unscoped rule would also
        # comma-prefix every citation after the first in any prose paragraph.
        tail = f'<span class="cite-run">{"".join(sups)}</span>' if sups else ""
        # Judge leftover by its text content: subtracting the sups from a
        # multi-citation cell leaves the empty .cite-run shell _wrap_cite_runs
        # wrapped them in, which would otherwise render as a bare "()".
        leftover_text = re.sub(r"<[^>]+>", "", leftover).strip(" ;,")
        if leftover_text and leftover_text not in {"—", "-", "?"}:
            tail += f' <span class="vital-src-text">({leftover})</span>'
        label = _display_name(m.group("label").strip())
        # The parent rows carry their edge status from the frontmatter, keyed off
        # the field name as authored. A combined "Parents" row (rare) shows one
        # badge when both edges agree, otherwise father's then mother's.
        key = re.sub(r"<[^>]+>", "", label).strip().lower()
        if key in ("mother", "father"):
            label += edge_badge_html(key, sm if key == "mother" else sf)
        elif key == "parents":
            label += (edge_badge_html("parents", sm) if sm == sf
                      else edge_badge_html("father", sf) + edge_badge_html("mother", sm))
        if len(re.sub(r"<[^>]+>", "", value)) > _VITAL_CLAMP_CHARS:
            # "more" leads the tail, right at the cut-off point, then the numbers.
            return (
                '<div class="vital-item">'
                f'<div class="vital-label">{label}</div>'
                '<div class="vital-value vital-value--clampable">'
                f'<span class="vital-prose">{value}</span>'
                '<span class="vital-tail">'
                '<button type="button" class="vital-more" aria-expanded="false">more</button>'
                f'{tail}</span></div></div>'
            )
        # Keep the citation numbers before any trailing place-search icon, so the
        # icon reads as coming after the numbers.
        icon = ""
        mi = _PLACE_ICON_TAIL_RE.search(value)
        if mi:
            icon, value = mi.group(0).lstrip(), value[:mi.start()]
        if icon:
            # Bind the last word + citations + icon into one no-wrap run so the
            # icon can never land on a line by itself (a non-breaking space does
            # not hold before an inline-block, but white-space: nowrap does).
            mw = re.search(r"(\S+)\s*$", value)
            head, last = (value[:mw.start(1)], mw.group(1)) if mw else ("", value)
            body = (f'{head}<span class="vital-nowrap">{last}{tail} {icon}</span>')
        else:
            body = f'{value}{tail}'
        return ('<div class="vital-item">'
                f'<div class="vital-label">{label}</div>'
                f'<div class="vital-value">{body}</div></div>')

    def table(m: re.Match) -> str:
        items = _VITALS_ROW_RE.sub(row, m.group("rows"))
        return f'<div class="vitals-grid">{items}</div>'

    return _VITALS_TABLE_RE.sub(table, html)


_BIO_SECTION_MARK = '<details class="body-section body-section--biography"'
_VITALS_SECTION_END_RE = re.compile(
    r'<details class="body-section body-section--vital-information".*?</details>',
    re.DOTALL,
)


def split_before_biography(html: str) -> tuple[str, str]:
    """Split a rendered person body into (before, rest) at the Biography section,
    so the media strip can slot between Vitals and Biography. Falls back to
    splitting after the Vital Information section, else ('', html)."""
    i = html.find(_BIO_SECTION_MARK)
    if i >= 0:
        return html[:i], html[i:]
    m = _VITALS_SECTION_END_RE.search(html)
    if m:
        return html[:m.end()], html[m.end():]
    return "", html


# ── Public API ─────────────────────────────────────────────────────────────────

def load_person(slug: str) -> Optional[Person]:
    path = _person_path(slug)
    if path is None or not path.exists():
        return None
    d = _people_data()[slug]
    post = _safe_load(str(path))
    fm = post.metadata
    private = _is_private(fm)
    branch = str(fm.get("branch", "") or "").strip()
    # The Children section is rendered separately (build_person_children_html): split the
    # body so the rest renders in place — Biography before, Evidence after.
    pre, post_md = _split_at_children(post.content)
    # One citation registry per page, shared by every render that page performs —
    # Vitals + Biography here, then the Children section, then Evidence — so
    # inline superscripts and the reference list number consistently page-wide.
    #
    # Only `pre` renders here. Numbers are assigned by FIRST APPEARANCE, and the
    # Children section sits between `pre` and `post_md` on the page, so rendering
    # `post_md` now would allocate the Evidence numbers ahead of the Children
    # ones sitting above them — the reader would see 1,2,3 … 40,41 … 12,13. The
    # caller renders the two remaining pieces in reading order instead:
    # build_person_children_html, then render_body_post, then build_person_sources
    # (which snapshots the registry into the numbered reference rows, so it goes
    # last). See app.py's person routes.
    cites = None if private else Citations()
    return Person(
        side=d["folder_side"],
        surname=d["surname"],
        slug=slug,
        name=fm.get("name", slug.replace("_", " ")),
        born_year=_year(fm.get("born")),
        died_year=_year(fm.get("died")),
        private=private,
        # Person-status fields; live enums are defined in vault-templates/person.md.
        research_confidence=str(fm.get("research_confidence", "uncertain") or "uncertain").strip(),
        fields=person_fields(fm),
        edge_mother=_edge_norm(fm.get("edge_mother")),
        edge_father=_edge_norm(fm.get("edge_father")),
        fm_side=_derive_side(branch, d["folder_side"]),
        branch=branch,
        generations_back=_people_data_all()[slug]["generations_back"],
        description="" if private else str(fm.get("description", "") or "").strip(),
        region=None if private else (str(fm.get("region", "") or "").strip() or None),
        attributes=[] if private else _as_str_list(fm.get("attributes")),
        body_html=(_vitalize(_add_place_search(_render(pre, cites)),
                             _edge_norm(fm.get("edge_mother")),
                             _edge_norm(fm.get("edge_father")))
                   if not private else ""),
        post_md=(post_md if (post_md.strip() and not private) else ""),
        father_slug=_first_wl(fm.get("father")),
        mother_slug=_first_wl(fm.get("mother")),
        avatar_stem="" if private else (_first_wl(fm.get("avatar")) or ""),
        cites=cites,
        age_at_death="" if private else _age_at_death(fm.get("born"), fm.get("died")),
    )


def render_body_post(person: "Person") -> str:
    """Render the body BELOW the Children section (Evidence etc.) into the
    page's citation registry.

    Deliberately not done in load_person: this is the LAST of a page's three body
    renders, and citation numbers go by first appearance, so it has to run after
    build_person_children_html or the Children superscripts — which sit above these
    on the page — would carry the higher numbers. Call order per page is
    body_html → build_person_children_html → this → build_person_sources.

    Returns "" for a private person and for a body with nothing after the section.
    Cheap to skip: tree traversal loads people by the hundred and never needs it."""
    if person.private or not person.post_md.strip():
        return ""
    return _add_place_search(_render(person.post_md, person.cites))


def stub_for_slug(slug: str) -> Optional[PersonStub]:
    d = _people_data().get(slug)
    return _stub_from_data(d) if d else None


def get_parents(person: Person) -> list[PersonStub]:
    stubs = []
    for slug in filter(None, [person.father_slug, person.mother_slug]):
        s = stub_for_slug(slug)
        if s:
            stubs.append(s)
    return stubs


def get_grandparents(person: Person) -> list[PersonStub]:
    stubs = []
    for parent_slug in filter(None, [person.father_slug, person.mother_slug]):
        parent = load_person(parent_slug)
        if not parent:
            continue
        for gp_slug in filter(None, [parent.father_slug, parent.mother_slug]):
            s = stub_for_slug(gp_slug)
            if s:
                stubs.append(s)
    return stubs


def get_children(person: Person) -> list[PersonStub]:
    # Children are derived by inverting father/mother (see _children_index),
    # already ordered by birth year.
    return [s for slug in _children_index().get(person.slug, []) if (s := stub_for_slug(slug))]


# ── Tree traversal ─────────────────────────────────────────────────────────────

def _make_tree_stub(slug: str) -> Optional[PersonStub]:
    return stub_for_slug(slug)


def get_ancestors_tree(person: Person, depth: int = 15) -> TreeNode:
    seen: set[str] = set()

    def _build(slug: str, remaining: int, edge: str = "") -> TreeNode:
        stub = _make_tree_stub(slug)
        label = stub.name if stub else slug.replace("_", " ")
        edge = _edge_norm(edge) if edge else ""
        if remaining == 0 or slug in seen:
            suffix = " [loop]" if slug in seen else ""
            return TreeNode(stub=stub, label=label + suffix, children=[], edge_status=edge)
        seen.add(slug)
        p = load_person(slug)
        if not p:
            return TreeNode(stub=stub, label=label, children=[], edge_status=edge)
        kids = [_build(s, remaining - 1, e)
                for s, e in ((p.father_slug, p.edge_father), (p.mother_slug, p.edge_mother))
                if s]
        missing = edge_stub_html(p.edge_mother, p.edge_father,
                                 bool(p.mother_slug), bool(p.father_slug))
        return TreeNode(stub=stub, label=label, children=kids, edge_status=edge, missing_html=missing)

    root_stub = PersonStub(
        side=person.side, surname=person.surname, slug=person.slug,
        name=person.name, born_year=person.born_year, died_year=person.died_year,
        private=person.private, research_confidence=person.research_confidence,
        fields=person.fields,
        edge_mother=person.edge_mother, edge_father=person.edge_father,
        generations_back=person.generations_back,
        description=person.description, region=person.region,
        attributes=person.attributes,
    )
    parent_nodes = [_build(s, depth, e)
                    for s, e in ((person.father_slug, person.edge_father),
                                 (person.mother_slug, person.edge_mother))
                    if s]
    root_missing = edge_stub_html(person.edge_mother, person.edge_father,
                                  bool(person.mother_slug), bool(person.father_slug))
    return TreeNode(stub=root_stub, label=person.name, children=parent_nodes,
                    missing_html=root_missing)


def get_descendants_tree(person: Person, depth: int = 15) -> TreeNode:
    idx = _children_index()
    seen: set[str] = set()

    def _edge_to(child_slug: str, parent_slug: str) -> str:
        """The child's parent-edge status pointing back at parent_slug (its parent
        in this descendants tree) — the confidence of the connecting link."""
        cd = _people_data().get(child_slug) or {}
        if cd.get("father") == parent_slug:
            return cd.get("edge_father", "")
        if cd.get("mother") == parent_slug:
            return cd.get("edge_mother", "")
        return ""

    def _build(slug: str, remaining: int, edge: str = "") -> TreeNode:
        stub = _make_tree_stub(slug)
        label = stub.name if stub else slug.replace("_", " ")
        edge = _edge_norm(edge) if edge else ""
        if remaining == 0 or slug in seen:
            suffix = " [loop]" if slug in seen else ""
            return TreeNode(stub=stub, label=label + suffix, children=[], edge_status=edge)
        seen.add(slug)
        kids = [_build(s, remaining - 1, _edge_to(s, slug)) for s in idx.get(slug, [])]
        return TreeNode(stub=stub, label=label, children=kids, edge_status=edge)

    root_stub = PersonStub(
        side=person.side, surname=person.surname, slug=person.slug,
        name=person.name, born_year=person.born_year, died_year=person.died_year,
        private=person.private, research_confidence=person.research_confidence,
        fields=person.fields,
        edge_mother=person.edge_mother, edge_father=person.edge_father,
        generations_back=person.generations_back,
        description=person.description, region=person.region,
        attributes=person.attributes,
    )
    child_nodes = [_build(s, depth, _edge_to(s, person.slug)) for s in idx.get(person.slug, [])]
    return TreeNode(stub=root_stub, label=person.name, children=child_nodes)


# The extensions' markers at the end of a tree row: set by the app to render the
# tree_row_end slot for a PersonStub. None renders nothing.
ROW_END = None


def person_fields(fm: dict) -> dict:
    """The frontmatter fields [site].person_fields names, for extensions to show.
    Empty for a private person, whose page withholds everything but the name."""
    if _is_private(fm):
        return {}
    return {k: fm[k] for k in config.PERSON_FIELDS if fm.get(k) not in (None, "")}


def render_tree_html(root: TreeNode, variant: str = "") -> str:
    if not root.children and not root.missing_html:
        return '<p class="tree-empty">None recorded.</p>'

    def _content(node: TreeNode) -> str:
        if node.stub:
            stub = node.stub
            gen = stub.generations_back
            gen_html = f'<span class="gen-gutter" title="Generations back">{gen if gen is not None else ""}</span>'
            dot_html = str(tier_marker(stub.research_confidence))
            name_html = f'<a href="{stub.url}">{_html.escape(stub.name)}</a>'
            dates = stub.display_dates
            dates_html = f'<span class="tree-dates">{_html.escape(dates)}</span>' if dates else ""
            region_html = ""
            if stub.region and not stub.private:
                region_html = str(region_badges(stub.region))
            # Per-parent confidence lives on the connectors (edge_status colors) and,
            # for unlinked frontier parents, the dead-end dots (node.missing_html).
            # The extensions' markers ride the trailing .tree-tail cluster (see _render_node).
            tags_html = str(tag_badges(stub.attributes)) if (stub.attributes and not stub.private) else ""
            desc_html = ""
            if not stub.private:
                desc = stub.description.strip(" –—-")
                desc_html = f'<span class="tree-desc">{_html.escape(desc)}</span>' if desc else ""
            return (gen_html + dot_html + name_html + dates_html + node.missing_html
                    + region_html + tags_html + desc_html)
        return (
            f'<span class="gen-gutter"></span>'
            f'{tier_marker(None)}'
            f'{_html.escape(node.label)}'
        )

    def _attrs(node: TreeNode) -> str:
        # data-name / data-regions / data-tags / data-gen feed the shared search +
        # filter dropdowns (static/tree-filter.js); label-only nodes get none and
        # never match. Region/tag data is withheld for private people.
        if not node.stub:
            return ""
        stub = node.stub
        attrs = f' data-slug="{_html.escape(stub.slug)}"'
        attrs += f' data-name="{_html.escape(stub.name.lower())}"'
        if stub.region and not stub.private:
            attrs += f' data-regions="{_html.escape(region_keys(stub.region))}"'
        if stub.attributes and not stub.private:
            attrs += f' data-tags="{_html.escape(tag_keys(stub.attributes))}"'
        if stub.generations_back is not None:
            attrs += f' data-gen="{stub.generations_back}"'
        if stub.sex in ("M", "F"):
            attrs += f' data-sex="{stub.sex}"'
        return attrs

    def _render_node(node: TreeNode, is_root: bool = False, cur_depth: int = 0) -> str:
        content = _content(node)
        # Color the connector up to this node's child by its parent-edge status.
        edge_cls = f" edge-{node.edge_status}" if node.edge_status else ""
        # Trailing controls: expand/collapse (nodes only) ride the in-flow, right-
        # aligned .tree-tail (they may scroll off when tight — that's fine). The
        # extensions' markers (ROW_END) sit in a separate .tree-row-end pinned sticky
        # to the column's right edge so they stay visible however wide the row gets.
        ring_inner = str(ROW_END(node.stub)) if (node.stub and ROW_END) else ""
        ring = f'<span class="tree-row-end">{ring_inner}</span>' if ring_inner.strip() else ""
        if node.children:
            items = "".join(
                f"<li>{_render_node(c, cur_depth=cur_depth + 1)}</li>"
                for c in node.children
            )
            open_attr = " open" if cur_depth < 3 else ""
            node_cls = ("tree-node tree-root" if is_root else "tree-node") + edge_cls
            return (
                f'<details class="{node_cls}"{open_attr}{_attrs(node)}>'
                f'<summary>{content}'
                f'<span class="tree-tail">'
                f'<span class="ec-control" data-ec-scope="self-tree">'
                f'<button type="button" class="ec-btn ec-expand" title="Expand all" aria-label="Expand all">&#9660;</button>'
                f'<button type="button" class="ec-btn ec-collapse" title="Collapse all" aria-label="Collapse all">&#9650;</button>'
                f'</span></span>{ring}'
                f'</summary>'
                f'<ul class="tree-children">{items}</ul>'
                f'</details>'
            )
        leaf_cls = ("tree-leaf tree-root" if is_root else "tree-leaf") + edge_cls
        return f'<div class="{leaf_cls}"{_attrs(node)}>{content}{ring}</div>'

    wrapper_cls = f"pedigree-tree pedigree-tree--{variant}" if variant else "pedigree-tree"
    return f'<div class="{wrapper_cls}">{_render_node(root, is_root=True)}</div>'


# ── Names index (the /names page) ─────────────────────────────────────────────
#
# Derived entirely from person frontmatter at load time: given names are parsed
# out of the free-form `name:` string (minus surname tokens, titles,
# suffixes, nicknames-in-quotes, patronymics), surnames come from the `surname:`
# field, and the M/F tab split comes from the `sex:` field (maintained by
# scripts/compute_sex.py).

_name_index: Optional[dict] = None
_calendar_index: Optional[dict] = None
_timeline_index: Optional[dict] = None
_lifespan_index: Optional[dict] = None

# Leading title tokens stripped from names (kept in sync by eye with TITLES in
# scripts/compute_sex.py).
_NAME_TITLES = {"bishop", "deacon", "lady", "sir", "gen", "capt", "col", "rev",
                "dr", "bergsman", "got"}
_NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
# Particles that belong to a surname, never a given name — dropped only when at
# least one other token survives (e.g. the stranded "De" of "De Example"
# when the surname field is just "Example").
_SURNAME_PARTICLES = {"de", "da", "van", "von", "der", "den", "la", "le", "du",
                      "des", "st", "ten", "ter", "of", "the"}
_QUOTED_NICK = re.compile(r'["“”]([^"“”]+)["“”]')
_BRACKETED = re.compile(r"\([^)]*\)|\[[^\]]*\]")


def _norm_token(s: str) -> str:
    """Diacritic-stripped lowercase grouping key (Måns and Mans merge)."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def _is_patronymic(tok: str) -> bool:
    n = _norm_token(tok)
    return n.endswith(("sson", "ssen", "sdotter", "dotter"))


def _within_one_edit(a: str, b: str) -> bool:
    """True if a and b differ by at most one insertion, deletion, or substitution."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    i = 0
    while i < min(la, lb) and a[i] == b[i]:
        i += 1
    if la == lb:                       # substitution: tails must match
        return a[i + 1:] == b[i + 1:]
    if la < lb:                        # b has one extra char
        return a[i:] == b[i + 1:]
    return a[i + 1:] == b[i:]           # a has one extra char


def _is_own_surname_variant(tok_norm: str, exclude: set[str]) -> bool:
    """True if a name token is a one-letter spelling variant of the person's own
    surname field — e.g. "Exampl" vs the recorded surname "Example". Both
    sides must be >=4 chars so short given names can't collide (Avery/Averys is
    edit-distance 3, so unaffected). Lets a documented variant spelling stay in
    `name:` without leaking as a phantom middle name on the Names page."""
    if len(tok_norm) < 4:
        return False
    return any(len(e) >= 4 and _within_one_edit(tok_norm, e) for e in exclude)


def _parse_given_names(d: dict) -> list[tuple[str, str]]:
    """Extract (token, usage) given-name pairs from a person record.

    usage is "first", "middle", or "nick". Returns [] when nothing survives
    (initials-only names, or a bare name fully consumed by the surname field).
    """
    name = str(d["name"])

    # 1. Quoted nicknames out first ("Jennie", "Fannie"); drop short initialisms.
    nicks = [n.strip() for n in _QUOTED_NICK.findall(name) if len(n.strip()) >= 3]
    name = _QUOTED_NICK.sub(" ", name)
    # 2. Bracketed segments are married names / disambiguators, never given names.
    name = _BRACKETED.sub(" ", name)

    tokens = [t.strip(".,;") for t in name.split()]
    tokens = [t for t in tokens if t]
    # 3. Swedish "gift X" = "married X": cut there.
    for i, t in enumerate(tokens):
        if t == "gift":
            tokens = tokens[:i]
            break
    # 4. Suffixes, leading titles, single-letter initials.
    tokens = [t for t in tokens if _norm_token(t) not in _NAME_SUFFIXES]
    while tokens and _norm_token(tokens[0]) in _NAME_TITLES:
        tokens.pop(0)
    tokens = [t for t in tokens if len(t.strip(".")) > 1]

    # 5. Surname token exclusion (case- and diacritic-insensitive).
    exclude: set[str] = set()
    for fieldval in (d.get("fm_surname", ""),):
        if not fieldval or fieldval.startswith("("):
            continue
        for part in re.split(r"[\s/\\]+", fieldval):
            part = part.strip(".,")
            if part:
                exclude.add(_norm_token(part))
    def _excluded(tok: str) -> bool:
        nt = _norm_token(tok)
        return nt in exclude or _is_own_surname_variant(nt, exclude)

    tokens = [t for t in tokens if not _excluded(t)]

    # 6. Patronymics are father-derived, not chooseable given names. Slashed
    #    spelling variants keep their first form, then re-check.
    kept: list[str] = []
    for t in tokens:
        if "/" in t or "\\" in t:
            t = re.split(r"[/\\]", t)[0].strip(".,")
        if not t or _excluded(t) or _is_patronymic(t):
            continue
        kept.append(t)

    # 7. Stranded surname particles drop only if something else remains.
    non_particle = [t for t in kept if _norm_token(t) not in _SURNAME_PARTICLES]
    if non_particle:
        kept = non_particle

    out = [(t, "first" if i == 0 else "middle") for i, t in enumerate(kept)]
    out += [(n, "nick") for n in nicks]
    return out


def _homeland_group(region: Optional[str]) -> str:
    """A bearer's homeland vote: first segment of the region chain, with states
    and provinces collapsed into their country ("USA", "Canada"). "" when the
    region is blank."""
    if not region:
        return ""
    first = str(region).split("→")[0].strip()
    return regions.homeland(REGION_ALIASES.get(first, first))


def _vote_origin(bearer_slugs: list[str], people: dict[str, dict]) -> str:
    """A name's origin group: majority of its bearers' homelands; ties go to
    the earliest-born bearer (oldest usage wins); no votes -> "Unplaced"."""
    votes = Counter()
    for s in bearer_slugs:
        g = people[s]["homeland_group"]
        if g:
            votes[g] += 1
    if not votes:
        return "Unplaced"
    top = votes.most_common()
    best = top[0][1]
    tied = [g for g, n in top if n == best]
    if len(tied) == 1:
        return tied[0]
    earliest: tuple[str, str] = ("9999", tied[0])
    for s in bearer_slugs:
        g = people[s]["homeland_group"]
        born = people[s]["born_year"] or "9999"
        if g in tied and born < earliest[0]:
            earliest = (born, g)
    return earliest[1]


def _all_origins(bearer_slugs: list[str], people: dict[str, dict], primary: str) -> list[str]:
    """Every homeland group among a name's bearers, the voted origin first,
    then the rest by descending bearer count (ties alphabetical)."""
    votes = Counter()
    for s in bearer_slugs:
        g = people[s]["homeland_group"]
        if g:
            votes[g] += 1
    if not votes:
        return ["Unplaced"]
    rest = sorted((g for g in votes if g != primary), key=lambda g: (-votes[g], g))
    return [primary] + rest


def _display_form(forms: Counter) -> str:
    """Most frequent raw spelling; ALL-CAPS winners are title-cased (MARIT -> Marit)."""
    best = forms.most_common(1)[0][0]
    if best.isupper() and len(best) > 1:
        return best.title()
    return best


def build_name_index() -> dict:
    """Aggregate every person's names into the four /names buckets.

    Returns {"people", "given", "surnames", "origin_order", "skipped"} — see
    names.html. `given` entries are per (name, tab) pair: a name borne by both
    sexes appears once on each tab with only that tab's bearers.
    """
    global _name_index
    if _name_index is not None:
        return _name_index
    data = _people_data()

    people: dict[str, dict] = {}
    for slug, d in data.items():
        # The origin vote reads the raw region even for private people (a living
        # bearer still anchors a name's homeland); the row fields themselves come
        # privacy-gated from _row_person.
        people[slug] = {
            **_row_person(d),
            "homeland_group": _homeland_group(d["region"]),
        }

    # Collect given-name occurrences.
    occ: dict[str, dict] = {}   # norm key -> {"forms": Counter, "bearers": [(slug, use)]}
    skipped: list[str] = []
    for slug, d in data.items():
        pairs = _parse_given_names(d)
        if not pairs:
            skipped.append(slug)
            continue
        for tok, use in pairs:
            e = occ.setdefault(_norm_token(tok), {"forms": Counter(), "bearers": []})
            e["forms"][tok] += 1
            e["bearers"].append((slug, use))

    # Collect surnames (skip "(Patronymic)" / "(Unknown)" placeholders).
    s_occ: dict[str, dict] = {}
    for slug, d in data.items():
        sn = d["fm_surname"]
        if not sn or sn.startswith("("):
            continue
        e = s_occ.setdefault(_norm_token(sn), {"forms": Counter(), "bearers": []})
        e["forms"][sn] += 1
        e["bearers"].append((slug, "surname"))

    # Bearer ordering inside an expanded name: people who carry it as a first
    # name come before middle/nickname uses, then oldest birth year first
    # (missing year sorts last).
    def _bearer_order(slug_use):
        slug, use = slug_use
        by = people[slug]["born_year"]
        return (0 if use == "first" else 1, int(by) if by else 9999)

    # Route each given name onto the M and/or F tab by bearer sex.
    given: list[dict] = []
    for key, e in occ.items():
        by_sex = {"M": [], "F": [], "U": []}
        for slug, use in e["bearers"]:
            by_sex[people[slug]["sex"]].append((slug, use))
        # Unknown-sex bearers ride along with the majority tab.
        if by_sex["U"]:
            target = "M" if len(by_sex["M"]) >= len(by_sex["F"]) else "F"
            if by_sex["M"] or by_sex["F"]:
                by_sex[target].extend(by_sex["U"])
        for tab in ("M", "F"):
            bearers = by_sex[tab]
            if not bearers:
                continue
            bearers.sort(key=_bearer_order)
            slugs = [s for s, _ in bearers]
            origin = _vote_origin(slugs, people)
            given.append({
                "key": key,
                "letter": key[0].upper(),
                "display": _display_form(e["forms"]),
                "tab": tab,
                "origin": origin,
                "origins": _all_origins(slugs, people, origin),
                "is_surname_too": key in s_occ,
                "surname_count": len(s_occ[key]["bearers"]) if key in s_occ else 0,
                "bearers": [{"slug": s, "use": u} for s, u in bearers],
            })
    given.sort(key=lambda g: g["key"])

    surnames: list[dict] = []
    for key, e in s_occ.items():
        e["bearers"].sort(key=_bearer_order)
        slugs = [s for s, _ in e["bearers"]]
        origin = _vote_origin(slugs, people)
        entry = {
            "key": key,
            "letter": key[0].upper(),
            "display": _display_form(e["forms"]),
            "origin": origin,
            "origins": _all_origins(slugs, people, origin),
            "as_given": key in occ,
            "bearers": [{"slug": s, "use": u} for s, u in e["bearers"]],
        }
        if entry["as_given"]:
            # Who carries this surname as a given/middle name — shown on the
            # "hiding in the surnames" card so the cross-use is visible.
            entry["given_bearers"] = [
                {"slug": s, "use": u} for s, u in sorted(occ[key]["bearers"], key=_bearer_order)
            ]
        surnames.append(entry)
    surnames.sort(key=lambda g: g["key"])

    # Stable origin-group ordering for the by-origin view: the Old World first
    # (names come from there), then the New World, each in the region palette's
    # geographic order, then anything outside the taxonomy, then Unplaced.
    present = {g["origin"] for g in given} | {s["origin"] for s in surnames}
    known = [c for c in present if c in PLACES]
    origin_order = sorted(known, key=lambda c: (regions.is_new_world(c), regions.sort_key(c)))
    origin_order += sorted(present - set(origin_order) - {"Unplaced"})
    if "Unplaced" in present:
        origin_order.append("Unplaced")

    _name_index = {
        "people": people,
        "given": given,
        "surnames": surnames,
        "origin_order": origin_order,
        "skipped": sorted(skipped),
    }
    return _name_index


_MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def build_calendar_index() -> dict:
    """Group births and deaths by day of the year for the perpetual /calendar.

    Only people in the public map who are not private contribute, and only their
    FULL (YYYY-MM-DD) born/died dates — year-only and qualified dates can't be
    pinned to a day and are silently skipped. The result is a list of 12 months,
    each holding only the days that carry at least one event, ready to render.
    "Today" is deliberately NOT computed here: the static build is frozen once,
    so the "on this day" highlight is resolved client-side from data-md tags.
    """
    global _calendar_index
    if _calendar_index is not None:
        return _calendar_index
    data = _people_data()

    # (month, day) -> list of events
    by_md: dict[tuple[int, int], list[dict]] = {}
    born_n = died_n = 0
    for slug, d in data.items():
        if d["private"]:
            continue
        for kind, md, year in (
            ("born", d["born_md"], d["born_year"]),
            ("died", d["died_md"], d["died_year"]),
        ):
            if not md:
                continue
            by_md.setdefault(md, []).append({**_row_person(d), "kind": kind, "year": year})
            if kind == "born":
                born_n += 1
            else:
                died_n += 1

    # Within a day: births before deaths, then oldest year first (blank last).
    def _event_order(e):
        return (0 if e["kind"] == "born" else 1, int(e["year"]) if e["year"] else 9999)

    months: list[dict] = []
    for mo in range(1, 13):
        days = []
        for da in range(1, 32):
            events = by_md.get((mo, da))
            if not events:
                continue
            events.sort(key=_event_order)
            days.append({
                "day": da,
                "md": f"{mo:02d}-{da:02d}",
                "label": f"{_MONTH_NAMES[mo - 1]} {da}",
                "events": events,
            })
        months.append({
            "num": mo,
            "name": _MONTH_NAMES[mo - 1],
            "days": days,
            "count": sum(len(d["events"]) for d in days),
        })

    _calendar_index = {
        "months": months,
        "born_count": born_n,
        "died_count": died_n,
        "total": born_n + died_n,
        "day_count": sum(len(m["days"]) for m in months),
    }
    return _calendar_index


def _group_by_century(entries: list[dict]) -> list[dict]:
    """Group year-stamped entries into centuries → decades, each chronological.

    Within a decade, sort by year, then births before deaths, then name. Only
    non-empty decades and centuries are emitted, so sparse early eras stay tight."""
    def _order(e):
        kind_rank = 1 if e["kind"] == "died" else 0  # born/person first, died last
        # Sort by full date where day precision exists (mo/da = 0 when unknown),
        # so within a year exact dates fall in calendar order before vaguer ones.
        return (e["year"], e.get("mo", 0), e.get("da", 0), kind_rank, e["name"])

    by_century: dict[int, dict[int, list[dict]]] = {}
    for e in entries:
        c = (e["year"] // 100) * 100
        d = (e["year"] // 10) * 10
        by_century.setdefault(c, {}).setdefault(d, []).append(e)

    centuries = []
    for c in sorted(by_century):
        decades = []
        for d in sorted(by_century[c]):
            evs = sorted(by_century[c][d], key=_order)
            decades.append({"label": f"{d}s", "start": d, "entries": evs})
        centuries.append({
            "label": f"{c}s",
            "start": c,
            "decades": decades,
            "count": sum(len(dec["entries"]) for dec in decades),
        })
    return centuries


def build_timeline_index() -> dict:
    """Group births and deaths by YEAR for the chronological /timeline page.

    Unlike the day-precise /calendar, this reads the already-extracted year
    (vault._year handles exact dates, bare years, and qualifiers like "abt 1850"
    or "1850s" alike), so nearly every dated person appears. Two arrangements are
    built from the same people so the client view toggle is a pure show/hide:
      - "events": each birth and each death as its own entry, in its own year.
      - "people": one entry per person, placed at their birth year (death year
        if birth is unknown), carrying a lifespan label.
    People with no usable year at all are counted (undated_count), not hidden."""
    global _timeline_index
    if _timeline_index is not None:
        return _timeline_index
    data = _people_data()

    events: list[dict] = []
    people: list[dict] = []
    born_n = died_n = person_n = undated_n = 0

    for slug, d in data.items():
        if d["private"]:
            continue
        by = int(d["born_year"]) if d["born_year"] else None
        dy = int(d["died_year"]) if d["died_year"] else None
        bmo, bda = d["born_md"] or (0, 0)
        dmo, dda = d["died_md"] or (0, 0)
        base = _row_person(d)

        if by is not None:
            events.append({**base, "kind": "born", "year": by, "mo": bmo, "da": bda,
                           "year_label": d["born_yr"], "md_label": d["born_md_label"]})
            born_n += 1
        if dy is not None:
            events.append({**base, "kind": "died", "year": dy, "mo": dmo, "da": dda,
                           "year_label": d["died_yr"], "md_label": d["died_md_label"]})
            died_n += 1

        # One-row-per-person arrangement: anchor on birth, fall back to death. The
        # lifespan span goes in year_label (no separate md tier — it has two dates).
        if by is not None:
            anchor, amo, ada = by, bmo, bda
        elif dy is not None:
            anchor, amo, ada = dy, dmo, dda
        else:
            undated_n += 1
            continue
        b = (d["born_yr"] + (" " + d["born_md_label"] if d["born_md_label"] else "")) if by is not None else ""
        dd = (d["died_yr"] + (" " + d["died_md_label"] if d["died_md_label"] else "")) if dy is not None else ""
        if b and dd:
            span = f"{b}–{dd}"
        elif b:
            span = f"b. {b}"
        else:
            span = f"d. {dd}"
        people.append({**base, "kind": "person", "year": anchor, "mo": amo, "da": ada,
                       "year_label": span, "md_label": ""})
        person_n += 1

    _timeline_index = {
        "events": _group_by_century(events),
        "people": _group_by_century(people),
        "born_count": born_n,
        "died_count": died_n,
        "person_count": person_n,
        "total": born_n + died_n,
        "undated_count": undated_n,
        # History events for the column; timeline.js picks and places them.
        "history": _history_for_page(),
    }
    return _timeline_index


# ── World-history context ──────────────────────────────────────────────────────
# history.toml (beside this file) is a hand-curated list of world events, each
# tagged with the places it touched. Two views read it: the Timeline page's
# history column (build_timeline_index → "history") and a person's "In their
# lifetime" list (build_lifetime). It is generic history, the same for every
# family, so it lives in the toolkit, not a vault.

HISTORY_LANES = ("politics", "migration", "records", "life")
_history: Optional[list] = None


def load_history() -> list[dict]:
    """The parsed history.toml events, oldest first, with each event's places
    expanded to canonical region keys (``keys``; None for "World"). Fails loudly
    on an unknown place or lane, so a typo can't silently hide an event."""
    global _history
    if _history is not None:
        return _history
    raw = config.tomllib.loads((Path(__file__).parent / "history.toml").read_text(encoding="utf-8"))
    known = set(PLACES)
    out = []
    for e in raw.get("event", []):
        if e.get("lane") not in HISTORY_LANES:
            raise ValueError(f"history.toml: {e.get('title')!r} has unknown lane {e.get('lane')!r}")
        keys: Optional[set] = set()
        groups: dict[str, str] = {}   # key → the group that brought it in
        for place in e.get("places", []):
            if place == "World":
                keys = None
                break
            if place in REGION_GROUPS:
                keys.update(REGION_GROUPS[place])
                for k in REGION_GROUPS[place]:
                    groups.setdefault(k, place)
            elif place in known:
                keys.add(place)
                groups[place] = place
            else:
                raise ValueError(f"history.toml: {e['title']!r} has unknown place {place!r}")
        year, end = int(e["year"]), int(e.get("end") or e["year"])
        out.append({
            "year": year,
            "end": end,
            "label": f"{year}–{end}" if end != year else str(year),
            "title": e["title"],
            "note": e.get("note", ""),
            "lane": e["lane"],
            "weight": int(e.get("weight", 1)),
            "keys": keys,
            "groups": groups,
            # For the client-side match on the Timeline page: "*" for World.
            "places_attr": "*" if keys is None else "|".join(sorted(keys)),
            "source": e.get("source", ""),
        })
    out.sort(key=lambda e: (e["year"], -e["weight"]))
    _history = out
    return _history


def _history_for_page() -> list[dict]:
    """History events as the Timeline page's script needs them. Where each lands
    depends on which decades are on screen after filtering, so timeline.js
    places them: in its own decade, carried into the first later one a span
    overlaps, or as a gap line between decades."""
    return [{k: e[k] for k in ("year", "end", "label", "title", "note", "lane",
                               "weight", "source")}
            | {"places": e["places_attr"]}
            for e in load_history()]


# Most events a lifetime list shows; the heaviest win, then they read in order.
_LIFETIME_MAX = 8
# ...and at most this many of one lane, so census years don't crowd out the rest.
_LIFETIME_PER_LANE = 3


def build_lifetime(slug: str) -> list[dict]:
    """History events from one person's life, for their "In their lifetime" list.

    Needs a birth and a death year (a public person with no death year is left
    out rather than guessed at). An event counts when it overlaps the life and
    touches a place in the person's region chain, or is world-wide. Each carries
    ``age``, the person's age when it began (or at birth, for one already under
    way), ``rough`` when the birth year is approximate, and ``where`` naming the
    place when the event touches only places the person had left or would leave
    (not their last). The heaviest are kept, _LIFETIME_PER_LANE a lane and _LIFETIME_MAX in
    all, then put back in date order."""
    d = _people_data().get(slug)
    if not d or d["private"] or not d["born_year"] or not d["died_year"]:
        return []
    by, dy = int(d["born_year"]), int(d["died_year"])
    if dy < by:
        return []
    chain = set(_resolved_chain(d.get("region")))
    hits = [e for e in load_history()
            if e["year"] <= dy and e["end"] >= by
            and (e["keys"] is None or e["keys"] & chain)]
    kept, per_lane = [], Counter()
    for e in sorted(hits, key=lambda e: -e["weight"]):
        if len(kept) < _LIFETIME_MAX and per_lane[e["lane"]] < _LIFETIME_PER_LANE:
            kept.append(e)
            per_lane[e["lane"]] += 1
    hits = kept
    # A rough birth year makes every age rough ("about age 21").
    rough = bool(d["born_approx"]) or "–" in str(d["born_yr"]) or bool(
        re.match(r"^\s*(bef|aft|bet)\b", str(d["born_yr"]), re.I))
    # An event that touches only places earlier in their path, never where they
    # ended up, names the place ("in Germany"): true before and after they left.
    order = _resolved_chain(d.get("region"))
    out = []
    for e in sorted(hits, key=lambda e: e["year"]):
        where = ""
        if e["keys"] is not None and len(set(order)) > 1 and order[-1] not in e["keys"]:
            k = next((k for k in order if k in e["keys"]), "")
            where = e["groups"].get(k, k)   # an area-wide event names the area
        out.append({**e, "age": max(e["year"], by) - by, "rough": rough, "where": where})
    return out


# ── Lifespans index ────────────────────────────────────────────────────────────

# Ten-year age bands for the /lifespans distribution. The last band is open-ended
# (100+); every other is [lo, lo+9]. The template and lifespans.js both bucket
# against these bounds, so they must agree — hence one shared definition.
_LIFE_BANDS = [(lo, lo + 9) for lo in range(0, 100, 10)] + [(100, 200)]


def _life_band_label(lo: int, hi: int) -> str:
    return "100+" if lo >= 100 else f"{lo}–{hi}"


def _median(nums: list) -> Optional[float]:
    if not nums:
        return None
    s = sorted(nums)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def build_lifespan_index() -> dict:
    """Aggregate age-at-death across every public person for the /lifespans page.

    Loops the shared people map, skips private (living/redacted) people, and
    computes a numeric age via _numeric_age (the same precision rules as the
    per-person "aged N" header). Ageable people are grouped three ways so the
    client view toggle is a pure show/hide: a ten-year-band distribution, a
    birth-half-century breakdown, and (reusing the band DOM) a by-sex split.
    People whose dates are too coarse to age are NOT dropped — they are collected
    into `unknown` and surfaced in their own bucket on the page, so nobody in the
    tree silently disappears from the count."""
    global _lifespan_index
    if _lifespan_index is not None:
        return _lifespan_index
    data = _people_data()

    ageable: list[dict] = []       # {**row, age, approx}
    unknown: list[dict] = []       # {**row, has_year}
    approx_n = 0

    for slug, d in data.items():
        if d["private"]:
            continue
        row = _row_person(d)
        r = _numeric_age(d)
        if r is None:
            unknown.append({**row, "has_year": bool(d["born_year"] or d["died_year"])})
            continue
        age, approx = r
        approx_n += 1 if approx else 0
        ageable.append({**row, "age": age, "approx": approx})

    ageable.sort(key=lambda p: (-p["age"], p["name"]))          # oldest first within a band
    unknown.sort(key=lambda p: (0 if p["has_year"] else 1, p["name"]))  # has-a-year first

    # Distribution: one entry per ten-year band, its people oldest-first.
    bands = []
    for lo, hi in _LIFE_BANDS:
        people = [p for p in ageable if lo <= p["age"] <= hi]
        bands.append({"lo": lo, "hi": hi, "label": _life_band_label(lo, hi),
                      "count": len(people), "people": people})

    # By era: birth half-centuries that actually hold someone, oldest first.
    era_map: dict[int, list] = {}
    for p in ageable:
        by = int(p["born_year"])          # ageable ⇒ born_year is present and numeric
        era_map.setdefault((by // 50) * 50, []).append(p)
    eras = []
    for start in sorted(era_map):
        # A time bucket reads chronologically: birth year, then name.
        people = sorted(era_map[start], key=lambda p: (int(p["born_year"]), p["name"]))
        aa = [p["age"] for p in people]
        eras.append({"start": start, "label": f"{start}–{start + 49}",
                     "count": len(people), "avg": round(sum(aa) / len(aa)),
                     "median": _median(aa), "people": people})

    all_ages = [p["age"] for p in ageable]
    longest = max(ageable, key=lambda p: p["age"], default=None)
    _lifespan_index = {
        "bands": bands,
        "eras": eras,
        "unknown": unknown,
        "unknown_count": len(unknown),
        "approx_count": approx_n,
        "stats": {
            "count": len(ageable),
            "median": _median(all_ages),
            "mean": round(sum(all_ages) / len(all_ages)) if all_ages else None,
            "longest": ({"name": longest["name"], "age": longest["age"],
                         "url": longest["url"]} if longest else None),
        },
    }
    return _lifespan_index


# ── Sources index ──────────────────────────────────────────────────────────────

_sources_index: Optional[dict] = None   # person slug -> [entry]
_notes_by_stem: Optional[dict] = None    # note file stem -> entry

# Notes that EXIST in the vault but are withheld from the public site, split by
# WHY — because a [[link]] to each renders differently (see _wikify). Kept so
# _wikify can tell a withheld note from a typo, and rebuilt by the index build
# alongside the visible-note map each one complements.
#
# `_private_*_stems`: withheld to protect a LIVING person. A link to one vanishes
# entirely — the fallback of printing the stem as prose would spell out the very
# person the suppression protects (the stem is usually their name).
#
# `_setaside_notes`: withheld by an explicit `hidden: true` on a note about
# nobody living — an unpublishable scan, a note held back for review. No privacy
# stake, and the citation is real scholarship, so a link to one still renders as
# a numbered citation; only the reference row loses its link to the missing page.
_private_source_stems: set[str] = set()
_private_topic_stems: set[str] = set()
_setaside_notes: dict[str, dict] = {}

# Topic notes — a parallel index to the source-note one above, served at
# /note/<relpath>. Two sections, by top-level vault folder: Context/ holds
# descriptive background (subdivided by `category`), Hypotheses/ holds findings.
_topics_by_stem: Optional[dict] = None    # topic note stem -> entry
_topics_by_person: Optional[dict] = None  # person slug -> [topic entry]

# Full-text search index — one privacy-safe record per public page (person body,
# source note, topic note), searched client-side. Built lazily from the public
# maps above so private/excluded people never contribute text. See build_search_index.
_search_index: Optional[list] = None

_TOPIC_ROOTS = ("Context", "Hypotheses")   # top-level vault folders scanned
_CONTEXT_CATEGORY_ORDER = ["surname", "place", "community", "migration", "event",
                           "customs", "reference", "other"]
_CONTEXT_CATEGORY_LABELS = {"surname": "Surnames", "place": "Places",
                            "community": "Communities", "migration": "Migrations",
                            "event": "Events", "customs": "Customs",
                            "reference": "Reference", "other": "Other"}
_HYPOTHESIS_STATUS_ORDER = ["open", "supported", "rejected", "superseded"]
_HYPOTHESIS_STATUS_LABELS = {"open": "Open", "supported": "Supported",
                             "rejected": "Rejected", "superseded": "Superseded"}


def reload_data() -> None:
    """Drop every lazily-built cache so the next request re-reads the vault.

    All vault data is parsed once and memoized in module globals (see _pdata,
    _children_idx, _sources_index, _notes_by_stem). Resetting them to None forces
    a fresh read on next access, picking up newly added or edited person and
    source files without restarting the server.
    """
    global _pdata, _pdata_all, _children_idx, _sources_index, _notes_by_stem, _name_index
    global _calendar_index, _timeline_index, _lifespan_index, _topics_by_stem, _topics_by_person
    global _search_index, _attributes_index, _region_index, _region_colors, _spouse_idx, _direct_idx
    global _lineage_idx, _binary_index, _history
    _binary_index = None
    _history = None
    _lineage_idx = None
    _pdata = None
    _pdata_all = None
    _children_idx = None
    _sources_index = None
    _notes_by_stem = None
    _name_index = None
    _calendar_index = None
    _timeline_index = None
    _lifespan_index = None
    _topics_by_stem = None
    _topics_by_person = None
    _search_index = None
    _attributes_index = None
    _region_index = None
    _region_colors = None
    _spouse_idx = None
    _direct_idx = None


def _person_is_living(slug: str) -> bool:
    """True if a person slug is web-excluded or `_is_private` (living/recent)."""
    _people_data()  # loads first, so a branch-limited tree's exclusions are in place
    if slug in EXCLUDED_SLUGS:
        return True
    rec = _people_data_all().get(slug)
    return bool(rec and rec["private"])


def _note_people(fm) -> list[str]:
    """Wikilink stems in a note's `people:` field, first = primary subject.

    `people:` is a real YAML list of quoted wikilink strings
    (`- "[[Jordan_Example]]"`), so its parsed value is a Python list; str() over
    it preserves list order, and `_WIKILINK.findall` pulls the stems out in that
    order. Shared by source notes and topic (context/hypothesis) notes."""
    return [s.strip("'\" ") for s in _WIKILINK.findall(str(fm.get("people", "")))]


def _explicit_hidden(fm: dict) -> bool:
    h = fm.get("hidden")
    return h is True or str(h).strip().lower() in ("true", "yes", "1")


def _source_note_private(fm: dict) -> bool:
    """True when a source note exposes a LIVING person and so must not be
    published. A photo/portrait DEPICTS everyone it names, so it is private if ANY
    person in `people:` is living/excluded. Other records (census, legal,
    newspaper) are private only when their PRIMARY subject (the first name in
    `people:`) is living — a census of a deceased ancestor that merely tags a
    living descendant stays visible."""
    slugs = _note_people(fm)
    if not slugs:
        return False
    doc_type = str(fm.get("document_type", "")).strip().lower()
    if doc_type in ("photo", "portrait"):
        return any(_person_is_living(s) for s in slugs)
    return _person_is_living(slugs[0])


def _source_note_hidden(fm: dict) -> bool:
    """True when a source note must not be published: either it is private (a
    living subject — see _source_note_private) or it is a deliberate set-aside
    (`hidden: true`, the manual override for a note the living-person check can't
    catch, or one whose scan can't be republished). Either way it 404s at /source
    and never appears in any media strip; the two differ only in how a [[link]] to
    the note renders in prose (see _wikify)."""
    return _explicit_hidden(fm) or _source_note_private(fm)


# Source-note frontmatter: `file:` is the representative kept binary's
# vault-relative path (supplementary binaries are body embeds — see
# _source_embed_files), `citation:` the provenance display string.
def _source_binary_path(fm) -> str:
    return str(fm.get("file") or "").strip('"').strip("'")


_TRANSCRIPTION_HEADS = {"transcription", "description"}


def _source_grade(fm, content: str) -> str:
    """A source note's derived grade, never stored:

    A = note + kept binary (`file:` present); B = a `## Transcription` /
    `## Description` body section; C = frontmatter-only stub. Derived so it can
    never drift from the note's actual richness."""
    if _source_binary_path(fm):
        return "A"
    for line in (content or "").splitlines():
        s = line.strip()
        if s.startswith("## ") and s[3:].strip().lower() in _TRANSCRIPTION_HEADS:
            return "B"
    return "C"


# Hard-identifier display labels and (where a stable pattern exists) a link-out
# builder for the `ids:` field. Unknown keys still render (key + value), just
# unlinked. The vocabulary mirrors the site-config id-key catalog.
_ID_LABELS = {
    "fs_ark": "FamilySearch", "fs_pid": "FamilySearch",
    "findagrave": "Find a Grave", "wikitree": "WikiTree",
    "newspapers_com": "Newspapers.com", "arkivdigital": "ArkivDigital",
    "geni": "Geni", "ancestry": "Ancestry", "gameo": "GAMEO",
    "billiongraves": "BillionGraves", "myheritage": "MyHeritage",
}
_ID_URLS = {
    "fs_ark": lambda v: f"https://www.familysearch.org/ark:/61903/{v.lstrip('/')}",
    "fs_pid": lambda v: f"https://www.familysearch.org/tree/person/details/{v}",
    "findagrave": lambda v: f"https://www.findagrave.com/memorial/{v}",
    "wikitree": lambda v: f"https://www.wikitree.com/wiki/{v}",
    "billiongraves": lambda v: f"https://billiongraves.com/grave/{v}",
    "geni": lambda v: f"https://www.geni.com/people/{v}",
}


def _source_ids(fm) -> list[dict]:
    """The note's `ids:` mapping as an ordered list of {key, label, value, url}
    for the source hub page. A non-mapping value yields nothing."""
    raw = fm.get("ids")
    if not isinstance(raw, dict):
        return []
    out = []
    for key, value in raw.items():
        v = str(value).strip()
        if not v:
            continue
        maker = _ID_URLS.get(key)
        out.append({"key": key, "label": _ID_LABELS.get(key, key),
                    "value": v, "url": maker(v) if maker else ""})
    return out


def _source_file_private(fm) -> bool:
    """True when a note's binaries must never reach the public site
    (`file_private: true`) — e.g. subscription-licensed scans (ArkivDigital).
    Unlike `hidden:`, the note itself stays public: its page renders the
    transcription and metadata but no image, and the freezer ships none of the
    note's binaries."""
    v = fm.get("file_private")
    return v is True or str(v).strip().lower() in ("true", "yes", "1")


_binary_index = None


def _binary_by_name(name: str) -> str:
    """Resolve a bare embed target (`Foo.jpg`) to its vault-relative
    `Source_Files/...` path Obsidian-style (by unique base name), or ""."""
    global _binary_index
    if _binary_index is None:
        idx = {}
        root = VAULT / "Source_Files"
        if root.exists():
            for f in root.rglob("*"):
                if f.is_file():
                    idx.setdefault(f.name, f.relative_to(VAULT).as_posix())
        _binary_index = idx
    return _binary_index.get(name.strip(), "")


_BINARY_EXTS = {"png", "jpg", "jpeg", "pdf"}


def _source_embed_files(fm, content: str) -> list:
    """Vault-relative paths of the supplementary binaries a note's body embeds
    (standalone `![[Foo.jpg]]` lines), excluding the `file:` binary itself.
    These render as figures on the note's page and ship with it; empty when the
    note is `file_private`."""
    if _source_file_private(fm):
        return []
    hero = Path(_source_binary_path(fm)).name
    out = []
    for name, _cap in _EMBED_FIGURE.findall(content or ""):
        name = name.strip()
        if name == hero or name.rsplit(".", 1)[-1].lower() not in _BINARY_EXTS:
            continue
        rel = _binary_by_name(name)
        if rel and rel not in out:
            out.append(rel)
    return out


# document_type slugs (validate_sources.py) -> display labels for card groups.
_DOC_TYPE_LABELS = {
    "portrait": "Portrait", "photo": "Photo", "photo_place": "Place",
    "photo_item": "Object", "gravestone": "Gravestone", "map": "Map",
    "artwork": "Artwork", "census": "Census", "vital_record": "Vital Record",
    "church_record": "Church Record", "will_probate": "Will & Probate",
    "deed_legal": "Deed & Legal", "military": "Military",
    "immigration": "Immigration", "newspaper": "Newspaper",
    "obituary": "Obituary", "book": "Book", "article": "Article",
    "letter": "Letter", "account": "Account", "other": "Other",
}


def _doc_type_label(raw: str) -> str:
    raw = str(raw or "").strip()
    return _DOC_TYPE_LABELS.get(raw.lower(), raw)


def _build_sources_index() -> None:
    global _sources_index, _notes_by_stem
    by_person: dict[str, list[dict]] = {}
    by_stem: dict[str, dict] = {}
    _private_source_stems.clear()
    _setaside_notes.clear()
    sources_dir = VAULT / "Source_Notes"
    if sources_dir.exists():
        for f in sources_dir.rglob("*.md"):
            try:
                post = _safe_load(str(f))
            except Exception:
                continue
            fm = post.metadata
            if _source_note_private(fm) or _off_side_source(f):
                _private_source_stems.add(f.stem)
                continue
            if _explicit_hidden(fm):
                # No page, no binary, no media card — just enough to render an
                # unlinked reference row when the body cites it.
                _setaside_notes[f.stem] = {
                    "stem": f.stem, "title": f.stem.replace("_", " "),
                    "citation": str(fm.get("citation", "") or "").strip(),
                    "grade": _source_grade(fm, post.content),
                    "document_type": _doc_type_label(fm.get("document_type", "")),
                    "date": str(fm.get("date", "") or "").strip(),
                    "place": str(fm.get("place", "") or "").strip()}
                continue
            raw_path = _source_binary_path(fm)
            type_slug = str(fm.get("document_type", "") or "").strip().lower()
            doc_type = _doc_type_label(fm.get("document_type", ""))
            slugs = _note_people(fm)
            # file_private: the note stays public but its binaries never ship —
            # blank the URL so no page (or the freezer) can reference them.
            src_url = "" if _source_file_private(fm) else _source_file_url(raw_path)
            note_url = "/source/" + f.relative_to(sources_dir).with_suffix("").as_posix()
            branches = _branches_for_slugs(slugs) or [
                pb for pb in (_branch_from_source_path(f),) if pb]
            date = str(fm.get("date", "") or "").strip()
            place = str(fm.get("place", "") or "").strip()
            # Preview line: type · date · place · people. Drop living people
            # (a non-photo record can show because its primary subject is
            # deceased while a secondary tagged person is still living).
            pd = _people_data()
            names = [(pd.get(s) or {}).get("name") or s.replace("_", " ")
                     for s in slugs if not _person_is_living(s)]
            preview = " · ".join(x for x in (doc_type.strip(), date, place,
                                             ", ".join(names)) if x)
            entry = {"stem": f.stem, "title": f.stem.replace("_", " "),
                     "document_type": doc_type, "type_slug": type_slug,
                     "grade": _source_grade(fm, post.content),
                     "citation": str(fm.get("citation", "") or "").strip(),
                     # Who sent it to the tree, credited on
                     # the person's page.
                     "contributor": str(fm.get("contributor", "") or "").strip(),
                     "src_url": src_url,
                     "note_url": note_url,
                     "date": date, "place": place, "people": slugs,
                     # Public-map subset of `people` — the raw list may name
                     # excluded slugs, which must never be stamped into HTML.
                     "people_public": [s for s in slugs if s in pd],
                     "is_image": _is_image_url(src_url),
                     "branches": branches,
                     # Supplementary body-embedded binaries (rendered as
                     # figures on the note page) — the freezer ships these
                     # alongside the `file:` binary.
                     "embed_files": _source_embed_files(fm, post.content),
                     "decade": _decade_label(date), "preview": preview}
            by_stem[f.stem] = entry
            for slug in slugs:
                by_person.setdefault(slug, []).append(entry)
    _sources_index, _notes_by_stem = by_person, by_stem


def _ensure_sources_index() -> None:
    if _sources_index is None:
        _build_sources_index()


def get_person_sources(person_slug: str) -> list[dict]:
    _ensure_sources_index()
    return _sources_index.get(person_slug, [])


_IMAGE_EXTS = {"png", "jpg", "jpeg"}


def _is_image_url(url: str) -> bool:
    return bool(url) and url.rsplit(".", 1)[-1].lower() in _IMAGE_EXTS


# No trailing \b: a decade-grammar value like "1900s" must still match its year
# (the trailing "s" leaves no word boundary after the 4 digits).
_YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20\d\d)")


def _decade_label(date_str: str) -> str:
    """First 4-digit year in a date string floored to a decade (`1850s`); else `Undated`."""
    m = _YEAR_RE.search(date_str or "")
    return f"{int(m.group(1)) // 10 * 10}s" if m else "Undated"


def build_sources_index() -> dict:
    """The Research page's Sources tab: source notes grouped by document type.

    Document type is the default (server-rendered) axis; the branch and decade
    axes are re-bucketed client-side from each card's data-* attributes
    (research.js), so cards ship once. Blank type -> "Other" (sorted last)."""
    _ensure_sources_index()
    buckets: dict[str, list[dict]] = {}
    for e in (_notes_by_stem or {}).values():
        buckets.setdefault(e["document_type"].strip() or "Other", []).append(e)
    groups = []
    for key in sorted(buckets, key=lambda k: (k == "Other", k.lower())):
        items = sorted(buckets[key], key=lambda e: e["title"].lower())
        groups.append({"key": key, "label": key, "entries": items})
    return {"groups": groups}


# A person's avatar is no longer a per-note flag: it is simply the first image
# in the person's ordered source list (build_person_sources). To change it, move
# a different image row to the top of the person's Document Sources table.


# ── Source-note page ─────────────────────────────────────────────────────────────

# Standalone Obsidian embed line, e.g. `![[Foo.jpg]]` — the `file:` hero renders
# at the top of the page, supplementary embeds render as in-place figures
# (_render_source_embeds), and anything unresolvable is dropped.
_EMBED_LINE = re.compile(r"^!\[\[[^\]]+\]\]\s*$", re.MULTILINE)

# HTML comments (template boilerplate copied into note bodies) — multi-line, so a
# line-based scan can't catch their continuation lines.
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

# A standalone embed line with its target and optional |caption captured — the
# figure-rendering counterpart of _EMBED_LINE, for topic-note bodies.
_EMBED_FIGURE = re.compile(r"^!\[\[([^\]|]+?)(?:\|([^\]]+))?\]\]\s*$", re.MULTILINE)


def _source_file_url(raw_path: str) -> str:
    raw_path = raw_path.strip('"').strip("'")
    if raw_path.startswith("Source_Files/"):
        return "/src/" + raw_path[len("Source_Files/"):]
    if raw_path.startswith("http://") or raw_path.startswith("https://"):
        return raw_path
    return ""


def _render_source_embeds(body: str, hero_name: str) -> str:
    """Replace a source body's standalone `![[...]]` lines with in-place HTML:
    the hero (the `file:` binary, already rendered at the top of the page)
    drops; other binaries render as a linked <figure> (images) or a plain link
    (PDFs); unresolvable targets drop silently."""
    def repl(m):
        name = m.group(1).strip()
        if name == hero_name:
            return ""
        url = _source_file_url(_binary_by_name(name))
        if not url:
            return ""
        caption = (m.group(2) or "").strip()
        if _is_image_url(url):
            cap = f"<figcaption>{_html.escape(caption)}</figcaption>" if caption else ""
            return (
                f'\n<figure class="note-figure">'
                f'<a href="{_html.escape(url)}" target="_blank" rel="noopener" data-lb'
                f' data-lb-full="{_html.escape(url)}"'
                f' data-lb-title="{_html.escape(caption or name)}">'
                f'<img src="{_html.escape(url)}" alt="{_html.escape(caption or name)}" loading="lazy">'
                f'</a>{cap}</figure>\n'
            )
        label = caption or name.replace("_", " ")
        return (f'\n<p><a href="{_html.escape(url)}" target="_blank" '
                f'rel="noopener">{_html.escape(label)} ↗</a></p>\n')
    return _EMBED_FIGURE.sub(repl, body)


def load_source_note(relpath: str) -> Optional[dict]:
    """Load a single source note for its own page (image + full rendered body)."""
    sources_dir = (VAULT / "Source_Notes").resolve()
    target = (sources_dir / f"{relpath}.md").resolve()
    if not str(target).startswith(str(sources_dir)) or not target.exists():
        return None
    post = _safe_load(str(target))
    fm = post.metadata
    if _source_note_hidden(fm):
        return None
    if _source_file_private(fm):
        # Binaries never ship: no hero, and every embed drops from the body.
        body = _EMBED_LINE.sub("", post.content)
    else:
        body = _render_source_embeds(post.content, Path(_source_binary_path(fm)).name)
        body = _EMBED_LINE.sub("", body)  # leftovers: hero + unresolvable targets
    people = []
    for slug in _note_people(fm):
        info = resolve(slug)
        if not info:
            continue
        people.append({"name": slug.replace("_", " "),
                       "url": f"/person/{info[2]}"})
    file_url = "" if _source_file_private(fm) else _source_file_url(_source_binary_path(fm))
    return {
        "title": Path(relpath).stem.replace("_", " "),
        "document_type": _doc_type_label(fm.get("document_type", "")),
        "grade": _source_grade(fm, post.content),
        # Linkified exactly like a "Cited references" row (_linkify_citation). The
        # same string is displayed in both places, so rendering it raw here made a
        # citation's URL publish as literal markdown on the note's own page while
        # the identical citation rendered as a link in the reference list.
        "citation": _linkify_citation(str(fm.get("citation", "") or "").strip()),
        "date": str(fm.get("date", "") or "").strip(),
        "place": str(fm.get("place", "") or "").strip(),
        "url": str(fm.get("url", "") or "").strip(),
        "accessed": str(fm.get("accessed", "") or "").strip(),
        "ids": _source_ids(fm),
        "originality": str(fm.get("originality", "") or "").strip(),
        "copyright": str(fm.get("copyright", "") or "").strip(),
        "file_url": file_url,
        "is_image": _is_image_url(file_url),
        "body_html": _render(body),
        "people": people,
    }


# ── Person document sources (unified Sources section) ───────────────────────────

def _split_at_children(content: str) -> tuple[str, str]:
    """Split a person body at the `## Children` section: (everything before it,
    everything from the next `##` after it). The Children section itself is dropped
    from both halves — it is rendered separately by build_person_children_html."""
    lines = content.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith("## Children")), None)
    if start is None:
        return content, ""
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    return "\n".join(lines[:start]).rstrip() + "\n", "\n".join(lines[end:]).strip("\n")


def _keep_children_items_md(inner: str, keep) -> str:
    """Rebuild a `## Children` list with only the numbered items `keep(index, line)` allows,
    renumbered from 1.

    A dropped item takes its own continuation with it — the notes indented under it, and any
    blank-line-separated indented paragraph that follows — since those belong to the child
    just removed and would otherwise be left stranded under someone else's entry.
    Non-indented lines (co-parent group headers, a closing "other children are living" note)
    are list-wide, not per-item, and always pass through."""
    out: list[str] = []
    n = 0
    dropped = False
    for i, ln in enumerate(inner.splitlines()):
        if re.match(r"^\s*\d+\.\s", ln):
            dropped = not keep(i, ln)
            if dropped:
                continue
            n += 1
            ln = re.sub(r"^(\s*)\d+\.", lambda mm, n=n: f"{mm.group(1)}{n}.", ln, count=1)
        elif dropped:
            if ln.startswith((" ", "\t")):
                continue
            if ln.strip():
                dropped = False
        out.append(ln)
    return "\n".join(out)


def _strip_excluded_children_md(inner: str) -> str:
    """Drop numbered `## Children` items whose child links an EXCLUDED person, and
    renumber the survivors.

    An excluded person (the living focal family) gets no public page, so a
    hand-authored `1. **[[Excluded]]** …` line would render the name as plain text
    (the wikilink can't resolve, so `_wikify` falls back to display text). Filtering
    it here keeps the verbatim list in step with the derived children layer, which is
    built from the public map and so never surfaces an excluded child. The item's
    indented notes go with it (`_keep_children_items_md`) — they are about the excluded
    person too.

    The child is read from the item's LABEL (`_child_item_child_slug`), never from the
    first wikilink anywhere on the line: most items link somebody in their notes — a
    spouse, a source, a grandchild — and the excluded people are the living family who
    turn up in exactly those notes on recent-generation lists. Matching the first link
    would drop the whole item over an excluded SPOUSE, hiding a child who has every right
    to be on the page."""
    if not EXCLUDED_SLUGS:
        return inner
    def keep(_i: int, ln: str) -> bool:
        return _child_item_child_slug(ln) not in EXCLUDED_SLUGS
    return _keep_children_items_md(inner, keep)


# A `By …` clause ends at a `;`, at the end of its sentence, or at a sentence period
# that a CITATION hugs. That last terminator keeps a trailing citation out of the
# clause: citations carry no space in front of them (validate_citation_spacing), so
# `By [[Jordan_Example]].[[some_source]]` offers no `. ` to stop at and the clause
# would otherwise run to the end of the line, taking the source stem with it. That
# would put one union under two different group keys depending on whether the item
# happens to cite anything, and could read a source stem as a co-parent link. The
# period is required in that alternative — a bare `(?=\[\[)` would match at the very
# start of the clause and swallow `By [[Jordan_Example]]` itself.
_CHILD_BY = re.compile(r"\bBy\s+(.*?)(?:;|\.\s|\.$|\.(?=\[\[)|$)")

# A `By …` clause only counts as a co-parent attribution when it either links a person or
# says which union it means. Every attribution written in the vault does one or the other
# (`By [[Jordan_Example]]`, `By 1st marriage (Quinn Example)`, `By her third marriage
# (Morgan Sample)`, `By 2nd wife Avery Sample`), while a note that merely
# opens with the word By — `By 1910 the family had moved to Ohio` — does neither, and must
# not be mistaken for one: a phantom attribution puts the child in a group of their own and
# drops them from their father's page.
_CHILD_BY_UNION = re.compile(r"\b(marriage|marri?ed|wife|husband|spouse|partner)\b", re.I)


def _child_item_child_slug(ln: str) -> str | None:
    """The child a numbered `## Children` item is about: the first wikilink in its LABEL —
    the text before the first spaced dash, parentheticals removed.

    Links after the dash are notes (a spouse, a source, a grandchild), never the child, so
    only the label counts. `validate_children_storage.py` R5 reads the label the same way
    and checks that the child it names carries `mother:` back."""
    text = re.sub(r"^\s*\d+\.\s*", "", ln)
    label = re.split(r"\s+[—–-]\s+", text, maxsplit=1)[0]
    label = re.sub(r"\([^)]*\)", " ", label)
    m = _WIKILINK.search(label)
    return m.group(1) if m else None


def _child_item_by_clause(ln: str) -> tuple[str | None, str | None]:
    """A numbered item's `By …` clause as `(group_key, linked_slug)` — both None when the
    item carries no clause.

    `group_key` is the clause flattened for comparison (parentheticals dropped, case and
    spacing normalized), so `By 1st marriage (Quinn Example)` and `By 1st marriage` describe
    the same co-parent and land in the same group.

    `linked_slug` is the first wikilink stem in the clause, whatever it points at. In
    practice that is as often the MOTHER (`By 1st marriage (to [[Avery_Example]])`) or a
    trailing source note as it is a father, so it is only ever used to CONFIRM a father
    (`== father_slug`), never to rule one out.

    A clause that neither links anyone nor names a union (`_CHILD_BY_UNION`) is not an
    attribution at all and reads as absent."""
    body = re.sub(r"^\s*\d+\.\s*", "", ln)
    m = _CHILD_BY.search(body)
    if not m:
        return None, None
    clause = m.group(1)
    link = _WIKILINK.search(clause)
    if not link and not _CHILD_BY_UNION.search(clause):
        return None, None
    key = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", clause)).strip(" .,;:").lower()
    return (key or None), (link.group(1) if link else None)


def _same_by_group(a: str, b: str) -> bool:
    """Whether two `By …` group keys describe the same co-parent. Prefix-tolerant, so an
    item abbreviated `By 2nd wife` groups with `By 2nd wife Avery Sample`."""
    return a == b or a.startswith(b) or b.startswith(a)


def _filter_children_by_father_md(inner: str, father_slug: str) -> str:
    """Narrow a mother's `## Children` list to the children she had with `father_slug`,
    renumber the survivors, and take each dropped item's indented notes with it.

    A mother's list is the canonical store for children by ALL of her partners, so pulling
    it wholesale onto one father's page can show him another man's child. Each item is
    placed from EVIDENCE, in this order:

      1. FRONTMATTER, which is authoritative. The item's label links a child whose
         `father:` is this father — keep it; whose `father:` is a different person — drop
         it. This is exact, and it covers every child who has a person file.
      2. A `By …` clause LINKING this father (`By [[Jordan_Example]]`) — keep it. A
         clause linking somebody else is NOT evidence against him: that link is as often
         the mother (`By 1st marriage (to [[Avery_Example]])`) or a trailing source note
         as it is a father, and treating those as father attributions emptied whole pages.
      3. `By …` GROUPS. Once (1) or (2) has placed some item with this father, items whose
         clause describes a different co-parent belong to that other partner and are
         dropped. This is what carries the file-less children, who have no frontmatter of
         their own to go on (`By 1st marriage (Quinn Example)` against `By 2nd marriage
         (Morgan Sample)`). Without such an anchor nothing is dropped, which is the
         ordinary single-father list.

    An item no evidence speaks to is always KEPT: a leftover shown under its own visible
    `By …` note is a smaller error than a child silently missing from their father's page.
    `validate_children_storage.py` R6-R8 flag the shapes this cannot place — a sibship
    stored on the wrong mother's file, an unattributed item with more than one father's
    page to land on, and attribution written as a group HEADER, which is invisible here."""
    data = _people_data_all()
    lines = inner.splitlines()
    keep: dict[int, bool] = {}
    group: dict[int, str | None] = {}
    anchors: list[str] = []
    for i, ln in enumerate(lines):
        if not re.match(r"^\s*\d+\.\s", ln):
            continue
        child = _child_item_child_slug(ln)
        key, linked = _child_item_by_clause(ln)
        group[i] = key
        # Only a father who exists counts as "somebody else" — a broken or unresolvable
        # `father:` stem is unknown parentage, not a reason to hide the child.
        his = (data.get(child) or {}).get("father") if child else None
        own = his == father_slug or linked == father_slug
        anothers = bool(his) and his in data and his != father_slug  # provably another man's
        keep[i] = own or not anothers
        if own and key:
            anchors.append(key)
    if anchors:
        for i, key in group.items():
            if key and not any(_same_by_group(key, a) for a in anchors):
                keep[i] = False
    return _keep_children_items_md(inner, lambda i, _ln: keep[i])


def _children_inner_md(slug: str, for_father: str | None = None) -> str:
    """The raw markdown inside a person's `## Children` section, or "" if it holds no
    numbered list (a father's pointer or an empty-state italic line counts as none).

    With `for_father`, the list is narrowed to the children she had with him
    (`_filter_children_by_father_md`); the mother's own page always shows all of them.
    Excluded children are stripped (`_strip_excluded_children_md`), so an all-excluded list
    collapses to "" and the caller falls back to the empty-state handling.

    The father filter runs BEFORE the exclusion strip, so an excluded child still anchors
    their own `By …` group: strip first and a group whose only wikilinked child is excluded
    would look unattributed, which would spill their half-siblings onto this father's
    page."""
    path = _person_path(slug)
    if path is None or not path.exists():
        return ""
    body = _safe_load(str(path)).content
    lines = body.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith("## Children")), None)
    if start is None:
        return ""
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    inner = "\n".join(lines[start + 1:end]).strip("\n")
    if for_father:
        inner = _filter_children_by_father_md(inner, for_father)
    inner = _strip_excluded_children_md(inner)
    inner = _child_dates_from_pages_md(inner)
    inner = _child_fate_labels_md(inner)
    return inner if any(re.match(r"^\s*\d+\.\s", ln) for ln in inner.splitlines()) else ""


# A numbered item's date slot: the bold label, an optional parenthetical, the spaced dash,
# and (on an item not yet migrated) a `b. …, d. ….` pair standing before the italic fate.
_CHILD_SLOT = re.compile(
    r"^(?P<num>\s*\d+\.\s+)(?P<label>\*\*[^*]+\*\*(?:\s\([^)]*\))?)\s+[—–]\s+"
    r"(?:b\.\s.*?,\s*d\.\s[^.]*?\.\s+(?=\*))?(?P<rest>.*)$")


def _child_dates_from_pages_md(inner: str) -> str:
    """Give each item that links its child that child's own `born:`/`died:`.

    A list entry that copied the dates went stale whenever later research changed the
    child's page, so a linked item carries none: the fate, notes and sources only
    (Children in `guidance/conventions.md`). The dates are read off the child's page here and set in
    the slot after the label, where an unlinked item writes its own. A private child gets
    none, and an item not in the list's shape is left as written (the children guard
    flags it). Off-branch children keep their dates; excluded ones were stripped upstream."""
    data = _people_data_all()
    out = []
    for ln in inner.splitlines():
        m = _CHILD_SLOT.match(ln) if re.match(r"^\s*\d+\.\s", ln) else None
        child = _child_item_child_slug(ln) if m else None
        d = data.get(child) if child else None
        if d and not d["private"] and child in m.group("label"):
            ln = (f"{m.group('num')}{m.group('label')} — "
                  f"b. {d['born'] or '—'}, d. {d['died'] or '—'}. {m.group('rest')}")
        out.append(ln)
    return "\n".join(out)


# The controlled fate vocabulary (Children in `guidance/conventions.md`; enforced by
# scripts/validate_children_storage.py) and the label each shows as on the site.
_CHILD_FATE_LABELS = {
    "stillborn": "Stillborn",
    "died in infancy": "Died in infancy",
    "died in childhood": "Died in childhood",
    "died young": "Died young",
    "adulthood": "Adulthood",
    "lived full life": "Lived full life",
    "unknown": "Fate unknown",
}
_CHILD_FATE = re.compile(
    r"^\*(?P<fate>" + "|".join(map(re.escape, _CHILD_FATE_LABELS)) + r")\*\.(?=[ \[]|$)")


def _child_fate_labels_md(inner: str) -> str:
    """Set each item's fate as a small label instead of an italic word in the sentence.

    The fate sits in a fixed slot: right after the dash, or after the `b. …, d. ….` dates
    (which `_child_dates_from_pages_md` has already set in for a linked child). Only an
    exact controlled term in that slot becomes a label, its closing period dropped; the
    notes and sources after it, and any item not in the list's shape, stay as written."""
    out = []
    for ln in inner.splitlines():
        m = _CHILD_SLOT.match(ln) if re.match(r"^\s*\d+\.\s", ln) else None
        f = _CHILD_FATE.match(m.group("rest")) if m else None
        if f:
            label = f'<span class="child-fate">{_CHILD_FATE_LABELS[f.group("fate")]}</span>'
            ln = ln[:m.start("rest")] + label + m.group("rest")[f.end():]
        out.append(ln)
    return "\n".join(out)


def _children_section_wrap(inner_html: str) -> str:
    return (
        '<details class="body-section body-section--children" open>'
        "<summary>Children</summary>"
        f'<div class="body-section-content">{inner_html}</div></details>'
    )


def _children_prose_html(slug: str, cites: "Citations | None" = None) -> str:
    """The `## Children` section rendered from its PROSE alone — used only when nothing else
    fills the section, so a page never drops it in silence.

    This is the empty-state line the person template calls for (`_No children recorded._`,
    `_Children not yet researched._`) and the notes that stand in for a list where there is
    none: why a former child link was detached, where a sibship was moved to, a count from a
    source whose names are not yet recovered. Without this the whole section vanished and the
    page simply said nothing about children, which reads the same as never having looked.

    Pointer statements are left out — they name a mother whose list produced nothing here, so
    they would promise children the page cannot show — as are HTML comments (editor guidance,
    not content) and numbered items (there are none, or they were filtered out upstream)."""
    path = _person_path(slug)
    if path is None or not path.exists():
        return ""
    lines = _safe_load(str(path)).content.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith("## Children")), None)
    if start is None:
        return ""
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    inner = re.sub(r"<!--.*?-->", "", "\n".join(lines[start + 1:end]), flags=re.S)
    prose = [ln for ln in inner.splitlines()
             if not re.match(r"^\s*\d+\.\s", ln) and not _children_pointer_stems(ln)]
    md = "\n".join(prose).strip()
    return _children_section_wrap(_render(md, cites)) if md else ""


def build_person_children_html(person: "Person") -> str:
    """Render a person's children. A person who authored their own `## Children` list (a
    mother, or a not-yet-migrated father) shows it verbatim. A migrated father — pointer
    only, no list — shows his children dynamically, grouped by mother, each group pulling
    that mother's authored list in under a linked header. DRY in the markdown, complete on
    the page.

    When neither route yields anything the section falls back to the file's own prose
    (`_children_prose_html`) — the empty-state line, or the note explaining why there is no
    list — rather than disappearing from the page.

    Bare source citations in a list number into THIS page's registry (`person.cites`),
    like any other body citation, so they publish as superscripts and earn a row in the
    page's Sources list. A list pulled onto a father's page therefore numbers against his
    page, not the mother's — the same markdown carries different numbers on each, which is
    what page-global numbering means. It also means a father's reference list can hold a
    row for a note whose `people:` does not name him (his children's sources are cited on
    his page, but attached to them); the row is honest and the media strip, which is
    attachment-driven, simply has no card for it.

    Must be called BEFORE render_body_post so the numbering runs in reading order."""
    if person.private:
        return ""
    own = _children_inner_md(person.slug)
    if own:
        return _children_section_wrap(_render(own, person.cites))

    data = _people_data()
    # Group this person's children (machine layer) by the co-parent.
    groups: dict = {}  # co-parent slug ("" = unknown) -> [(child_slug, is_father_of_child)]
    for k in _children_index().get(person.slug, []):
        d = data.get(k) or {}
        is_father = d.get("father") == person.slug
        other = (d.get("mother") if is_father else d.get("father")) or ""
        groups.setdefault(other, []).append((k, is_father))
    # The father's pointer (`_Children recorded under [[Mother]]._`) is the authoritative
    # list of mothers — it names wives whose children may all be file-less (so the machine
    # layer misses them). Lead with the pointer order, then any extra co-parents.
    ordered = [m for m in _children_section_links(person.slug)]
    ordered += [k for k in groups if k not in ordered]
    if not ordered:
        return _children_prose_html(person.slug, person.cites)

    parts = []
    multi = len(ordered) > 1 or (len(ordered) == 1 and ordered[0] != "")
    for key in ordered:
        glist = groups.get(key, [])
        if glist:
            k0, is_father = glist[0]
            mslug = (data.get(k0) or {}).get("mother") if is_father else person.slug
        else:
            mslug = key  # pointer-only group: person is the father, key is the mother
            is_father = True
        mstub = stub_for_slug(mslug) if mslug else None
        # Pulling a mother's list onto a father's page: narrow it to the children she had
        # with him. Her own page (handled above) always shows the full list.
        for_father = person.slug if (is_father and mslug != person.slug) else None
        inner_md = _children_inner_md(mslug, for_father) if (mstub and not mstub.private) else ""
        # Build the group body first; a co-parent whose children are all excluded or
        # living yields nothing, and must not leave an empty "Children with X" header.
        body: list[str] = []
        if inner_md:
            body.append(_render(inner_md, person.cites))
            if mstub and mslug != person.slug:
                body.append(
                    f'<p class="children-source-link"><a href="{mstub.url}">'
                    f"Full record on {_html.escape(mstub.name)}’s page →</a></p>"
                )
        elif glist:
            items = "".join(f'<li>{_ec_child_link(k)}</li>' for k, _ in glist)
            body.append(f'<ul class="children-stub-list">{items}</ul>')
        if not body:
            continue
        if multi:
            ostub = stub_for_slug(key) if key else None
            label = (f'Children with <a href="{ostub.url}">{_html.escape(ostub.name)}</a>'
                     if ostub else "Children (mother unknown)")
            parts.append(f'<p class="children-mother-head">{label}</p>')
        parts.extend(body)
    return (_children_section_wrap("".join(parts)) if parts
            else _children_prose_html(person.slug, person.cites))


# A father's pointer STATEMENT: `_Children recorded under [[Mother_Name]]._`, plus the
# variants that name the wife before the verb (`Children by his first wife
# [[Avery_Example]] recorded under her file.`) or carry two wives at once. Every pointer in
# the vault opens the line with "Children" and says "recorded"; the empty-state prose that
# also links people — `_No children. The child ([[Riley_Example]]) once listed here …_`,
# `_Descent … runs through his daughter [[Casey_Example]] …_` — never does.
#
# The match stops at the end of the pointer SENTENCE (`[^.]*` cannot cross a period), because
# a pointer is regularly followed on the same line by prose naming other people — children
# the will enumerates, or a namesake explicitly ruled OUT (`_Children recorded under
# [[Avery_Example]]._ [[Riley_Example]] is **not** among them …`).
_CHILDREN_POINTER = re.compile(r"(?i)^children\b[^.]*\brecorded\b[^.]*")


def _children_pointer_stems(ln: str) -> list[str]:
    """The wikilink stems inside a line's pointer statement, or [] when it isn't one.

    Each `[[…]]` is masked to a digits-only placeholder before the line is flattened, so
    stripping the `_`/`*` emphasis markers cannot eat the underscores in a slug, and so a
    stem's own punctuation cannot pass for the end of the sentence.

    A parenthetical inside the statement is an aside, not a pointer target — the same rule
    the numbered items follow (`_child_item_child_slug`). The pointer's own aside routinely
    names the child the line descends through (`… recorded under [[Avery_Example]] (the
    line descends through their son [[Riley_Example]])`), and reading that as a mother
    pulled the son's own children onto his father's page."""
    found: list[str] = []

    def stash(m: re.Match) -> str:
        found.append(m.group(1))
        return f"\x00{len(found) - 1}\x00"

    masked = re.sub(r"[_*]", "", _WIKILINK.sub(stash, ln)).strip()
    masked = re.sub(r"\([^)]*\)", " ", masked)
    m = _CHILDREN_POINTER.match(masked)
    return [found[int(i)] for i in re.findall(r"\x00(\d+)\x00", m.group(0))] if m else []


def _children_section_links(slug: str) -> list[str]:
    """Resolved wikilink targets inside the POINTER statements of a person's own
    `## Children` section — the mothers a father's pointer names. Order preserved,
    de-duplicated.

    Only pointer statements count (`_CHILDREN_POINTER`). These links decide which mothers'
    lists get pulled onto this page, and a Children section also carries prose that mentions
    other people — a detached parent link, a child moved elsewhere, a daughter named as the
    line of descent, the children a will enumerates. Reading those as pointers pulled
    strangers' children onto the page: it is how a file saying "No children" came to render
    one, and how a daughter's sibship came to render as her father's."""
    path = _person_path(slug)
    if path is None or not path.exists():
        return []
    lines = _safe_load(str(path)).content.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith("## Children")), None)
    if start is None:
        return []
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    out: list[str] = []
    for ln in lines[start + 1:end]:
        for stem in _children_pointer_stems(ln):
            r = resolve(stem)
            if r and r[2] not in out:
                out.append(r[2])
    return out


def _ec_child_link(slug: str) -> str:
    s = stub_for_slug(slug)
    if not s:
        return _html.escape(slug.replace("_", " "))
    dates = f" ({s.display_dates})" if s.display_dates else ""
    return f'<a href="{s.url}">{_html.escape(s.name)}</a>{_html.escape(dates)}'


def _as_str_list(val) -> list[str]:
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x).strip()]
    return [s.strip() for s in str(val).splitlines() if s.strip()]


# Markdown links `[label](url)` and bare http(s) URLs inside a raw citation or
# evidence string, so demoted external references stay clickable in "Cited
# references". A `/`-relative target is admitted because _wikify emits one when a
# `[[stem]]` in an evidence field resolves (see _render_inline_field).
_CITE_LINK = re.compile(
    r'\[([^\]]+)\]\((/[^\s)]+|https?://[^\s)]+)\)|(https?://[^\s<]+)')

# `*A Work's Title*`. These fields are plain-text YAML values that reach the reader
# with no markdown pass, so italics were publishing as their own asterisks. A title
# set in italics is bibliographic convention, so this is the one inline mark they
# get — bold is not (validate_sources.py rejects `**` in a citation).
_FIELD_EMPHASIS = re.compile(r"(?<![*\w])\*(?!\*)([^*\n]+?)\*(?!\*)")


def _italicize_field(text: str) -> str:
    return _FIELD_EMPHASIS.sub(r"<em>\1</em>", text)


def _link_field(m: re.Match) -> str:
    label, url = m.group(1), m.group(2)
    if url:                                         # [label](url)
        if url.startswith("/"):                     # in-site: same tab, no rel
            return f'<a href="{url}">{label}</a>'
        return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>'
    # bare url: peel trailing prose punctuation back out of the link. Not
    # ';' — a URL escaped to end in "&amp;" would be corrupted by it.
    url, trail = m.group(3), ""
    while url and url[-1] in ".,):":
        url, trail = url[:-1], url[-1] + trail
    return f'<a href="{url}" target="_blank" rel="noopener">{url}</a>{trail}'


def _linkify_citation(text: str) -> str:
    """HTML-escape a citation, then turn italics, markdown links and bare URLs into
    HTML. Returned string is safe to render with `| safe`."""
    return _CITE_LINK.sub(_link_field, _italicize_field(_html.escape(str(text))))


def _render_inline_field(text: str) -> str:
    """A one-line frontmatter field that reaches the reader: a hypothesis note's
    `points_for:` / `points_against:` / `deciding_record:`.

    These are plain YAML strings, so nothing ever resolved their `[[wikilinks]]` and
    a cited source note published as its raw stem. Escape first (so the field can
    never inject markup), then wikify, then italics and links. No citation registry
    is passed: a bare source link becomes a plain `/source/` link rather than a
    numbered superscript, which is _wikify's documented registry-less fallback and
    the right shape here — these fields sit outside the page's reference list."""
    if not str(text).strip():
        return ""
    wikified = _wikify(_html.escape(str(text)))
    return _CITE_LINK.sub(_link_field, _italicize_field(wikified))


# The image ladder: the document_type order the media strip runs in
# and the person avatar auto-picks from — portrait first, gravestone last.
_IMAGE_LADDER = ["portrait", "photo", "photo_item", "artwork",
                 "photo_place", "map", "gravestone"]
_IMAGE_LADDER_RANK = {t: i for i, t in enumerate(_IMAGE_LADDER)}


def _source_media_rank(e: dict) -> tuple:
    """Ordering key for the media strip: images first, in ladder order (unknown
    image types last), then other binaries (PDFs); ties break by the note's
    `date:`, then title. Non-image binaries carry no ladder position."""
    if e.get("is_image"):
        return (0, _IMAGE_LADDER_RANK.get(e.get("type_slug", ""), len(_IMAGE_LADDER)),
                e.get("date", ""), e["title"].lower())
    return (1, 0, e.get("date", ""), e["title"].lower())


def _avatar_rank(e: dict) -> tuple:
    """Ordering key for a person's auto-picked avatar, among the images they are the
    PRIMARY subject of (`people:` first entry): the media ladder, then the note's date.

    Deliberately separate from `_source_media_rank`: the media strip is a gallery and
    its order also drives the uncited-reference numbering, so it stays a pure ladder."""
    return (_IMAGE_LADDER_RANK.get(e.get("type_slug", ""), len(_IMAGE_LADDER)),
            e.get("date", ""), e["title"].lower())


def _media_card(e: dict, cites: "Citations | None" = None) -> dict:
    """A source-index entry as a media-strip card (the _media_strip.html shape).
    `anchor` targets the note's row in the page's Sources list: `#src-N` when the
    note is cited inline, `#att-<stem>` when merely attached."""
    n = cites.order.get(e["stem"]) if cites else None
    return {"title": e["title"], "document_type": e["document_type"],
            "src_url": e["src_url"], "note_url": e["note_url"],
            "is_image": e["is_image"], "n": n, "stem": e["stem"],
            "date": e["date"], "place": e["place"],
            "anchor": f"#src-{n}" if n else f"#att-{e['stem']}"}


def _page_references(cites: "Citations | None") -> list[dict]:
    """The numbered reference list for a page, from its citation registry: one
    entry per inline-cited source note, in first-appearance order, with the
    resolved `citation:` string (URLs/links made clickable) and a link to the
    note's /source/ page. A set-aside note (`hidden: true`, no page) still earns
    its row — blank `note_url`/`src_url` render it unlinked and thumbnail-less.
    Private and unknown stems never reach here (_wikify emits no number for
    them)."""
    if cites is None:
        return []
    out = []
    for stem, n in cites.order.items():
        e = _notes_by_stem.get(stem) or _setaside_notes.get(stem)
        if not e:
            continue
        out.append({"n": n, "stem": stem, "title": e["title"],
                    "note_url": e.get("note_url", ""), "grade": e["grade"],
                    "document_type": e["document_type"], "date": e["date"],
                    "place": e["place"], "src_url": e.get("src_url", ""),
                    "is_image": e.get("is_image", False),
                    "citation": _linkify_citation(e["citation"]) if e["citation"]
                    else _html.escape(e["title"])})
    return out


def build_person_sources(person: "Person") -> dict:
    """The unified Sources section for a person page.

    Person↔source linkage is derived entirely from source notes' `people:`
    (get_person_sources); nothing lives on the person file except the optional
    `avatar:` pointer. Returns:

    - `documents` — the media strip: the person's attached source notes that carry
      a binary, images first in ladder order then other binaries.
    - `references` — the numbered reference list, from the bare inline citations
      collected while the body rendered (person.cites), in first-appearance order.
    - `uncited` — sources attached via `people:` but never cited inline, listed
      after the numbered ones. Sorted file-bearing-first in media-ladder order
      (mirroring the strip), then by grade; numbered continuing the reference
      sequence so every strip caption has a (N) that resolves to a row.
    - `avatar` — the explicit `avatar:` image note, else the best image the person
      is the primary subject of (`_avatar_note`). None for private people.
    """
    _ensure_sources_index()
    # Last of a page's steps: the numbers are read off into rows here, so nothing may
    # allocate a new one afterwards. Sealing makes an out-of-order render raise rather
    # than quietly publish a superscript with no row (see Citations).
    if person.cites is not None:
        person.cites.seal()
    grid = get_person_sources(person.slug)
    media = sorted((e for e in grid if e["src_url"]), key=_source_media_rank)
    documents = [_media_card(e, person.cites) for e in media]

    references = _page_references(person.cites)
    cited_stems = set(person.cites.order) if person.cites else set()
    uncited_entries = sorted((e for e in grid if e["stem"] not in cited_stems),
                             key=lambda e: (0 if e["src_url"] else 1,
                                            _source_media_rank(e), e["grade"]))
    start = max((r["n"] for r in references), default=0)
    uncited = [{"stem": e["stem"], "title": e["title"], "note_url": e["note_url"],
                "grade": e["grade"], "document_type": e["document_type"],
                "date": e["date"], "place": e["place"], "n": start + i + 1,
                "src_url": e["src_url"], "is_image": e["is_image"],
                "citation": _linkify_citation(e["citation"]) if e["citation"]
                else _html.escape(e["title"])}
               for i, e in enumerate(uncited_entries)]

    # Backfill the uncited numbering onto the strip cards (cited cards already
    # carry their citation number from _media_card).
    uncited_n = {u["stem"]: u["n"] for u in uncited}
    for d in documents:
        if d["n"] is None:
            d["n"] = uncited_n.get(d["stem"])

    avatar = None
    if not person.private:
        e = _avatar_note(person.slug, person.avatar_stem)
        if e:
            avatar = {"src_url": e["src_url"], "note_url": e["note_url"],
                      "title": e["title"]}
    # Relatives who sent any of this person's sources, credited by name, in the
    # order their sources first appear.
    contributors = list(dict.fromkeys(e["contributor"] for e in media + uncited_entries
                                      if e.get("contributor")))
    return {"documents": documents, "references": references,
            "uncited": uncited, "avatar": avatar, "contributors": contributors}


def _avatar_note(slug: str, avatar_stem: str) -> Optional[dict]:
    """A person's avatar source note: the explicit `avatar:` image, else the best image
    they are the primary subject of (`_avatar_rank`), else none. The caller rules out
    private people.

    `people:` says who a record NAMES, not who an image shows, so an image led by
    someone else (a group photo, a spouse's stone, a child's obituary) is never picked
    for a person on its own. Whoever looks at the image chooses it with `avatar:`
    (validate_citations.py checks the pointer)."""
    e = _image_note_for(avatar_stem) if avatar_stem else None
    if e is None:
        imgs = sorted((x for x in get_person_sources(slug)
                       if x["is_image"] and x["src_url"] and (x.get("people") or [None])[0] == slug),
                      key=_avatar_rank)
        e = imgs[0] if imgs else None
    return e


def _thumb_url(e: Optional[dict]) -> str:
    """The `/thumb/<hash>.webp` URL of a source note's image, or ""."""
    src = e["src_url"] if e else ""
    if not src.startswith("/src/"):
        return ""
    name = thumbs.name_for(SOURCES_DISK_ROOT / src[len("/src/"):])
    return f"/thumb/{name}" if name else ""


# The tree's rows show a picture only when it is of the person: a portrait, a
# photo, or a painting. A gravestone or a record scan may lead their page (even as
# their chosen `avatar:`), but in a list of names it reads as a blank or a stone,
# so the row shows a page stack instead.
_FACE_TYPES = {"portrait", "photo", "artwork"}


def face_thumb(slug: str) -> str:
    """The `/thumb/<hash>.webp` URL of a picture of the person themselves (see
    _FACE_TYPES), or "" (private, none, or one hosted elsewhere)."""
    d = _people_data().get(slug)
    if not d or d["private"]:
        return ""
    e = _avatar_note(slug, d["avatar_stem"])
    if e and e.get("type_slug") not in _FACE_TYPES and d["avatar_stem"]:
        e = _avatar_note(slug, "")   # a chosen stone; a portrait may still be attached
    if not e or e.get("type_slug") not in _FACE_TYPES:
        return ""
    return _thumb_url(e)


def image_count(slug: str) -> int:
    """How many images a public person's page shows (photos, stones, scans)."""
    d = _people_data().get(slug)
    if not d or d["private"]:
        return 0
    return sum(1 for x in get_person_sources(slug) if x["is_image"] and x["src_url"])


def avatar_thumb_names() -> list[str]:
    """Every public person's avatar thumbnail filename, for the freezer."""
    return sorted({u[len("/thumb/"):] for u in map(face_thumb, _people_data())
                   if u})


# ── Topic notes (Context by category, + Hypotheses) ─────────────────────────────
#
# A parallel system to source notes: analysis notes under Context/ and Hypotheses/
# in the vault, served at /note/<relpath>, browsable at /context and /hypotheses,
# linkable via [[stem]], attached to people through their `person:` frontmatter.

def _topic_note_hidden(fm: dict) -> bool:
    """True when a topic note must not be published. Honors an explicit
    `hidden: true`; otherwise hides only when the PRIMARY person (first `person:`
    wikilink) is living/excluded. A note that names nobody is general analysis and
    stays visible."""
    h = fm.get("hidden")
    if h is True or str(h).strip().lower() in ("true", "yes", "1"):
        return True
    slugs = _note_people(fm)
    if not slugs:
        return False
    return _person_is_living(slugs[0])


_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_WL_TEXT = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def _wl_plaintext(text: str) -> str:
    """[[wikilinks]] → their display text, for plain-text extraction (search index,
    card previews). Mirrors _wikify's privacy rule: a link to a PRIVATE note
    yields nothing, since its stem names the living person the note was hidden to
    protect and would otherwise become searchable text."""
    def repl(m: re.Match) -> str:
        if m.group(1) in _private_source_stems or m.group(1) in _private_topic_stems:
            return m.group(2) or ""
        return m.group(2) or m.group(1).replace("_", " ")
    return _WL_TEXT.sub(repl, text)


def _topic_preview(content: str, limit: int = 140) -> str:
    """First real paragraph of a topic body as plain text, for the index card.

    The body is already in memory at index-build time, so this is free: drop
    HTML comments (multi-line template boilerplate would otherwise leak in as
    "prose"), skip a leading H1/headings, embeds, tables and list markers, take
    the first prose line — preferring the note's `> ` summary blockquote, which
    is the authored abstract — strip wiki/markdown syntax, and truncate at a
    sentence or `limit`.
    """
    text = _HTML_COMMENT.sub("", _EMBED_LINE.sub("", content or ""))
    para = ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(">"):
            s = s.lstrip("> ").strip()
            if s.startswith("[!"):  # an Obsidian callout header, not a summary
                continue
        if not s or s.startswith(("#", "![", "|", "-", "*", "```", "<")):
            continue
        para = s
        break
    para = _wl_plaintext(para)
    para = _MD_LINK.sub(r"\1", para)
    para = re.sub(r"[*_`]", "", para)
    para = re.sub(r"\s+", " ", para).strip()
    if len(para) > limit:
        cut = para[:limit]
        para = cut[:cut.rfind(".") + 1] if "." in cut else cut.rstrip() + "…"
    return para


_FENCE_RE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def _plaintext(content: str) -> str:
    """Whole body as plain text for the search index — the full-body counterpart
    of _topic_preview. Drops embeds, fenced code and table-rule lines, converts
    [[wikilinks]]/[markdown](links) to their display text (so linked names stay
    searchable and no slug or URL leaks into a snippet), strips heading/quote/list
    and emphasis markers, and collapses whitespace. Works from RAW markdown, not
    _render() HTML, so no <details>/<summary> wrappers or resolved hrefs pollute it."""
    text = _FENCE_RE.sub(" ", content or "")
    text = _HTML_COMMENT.sub(" ", _EMBED_LINE.sub("", text))
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s or set(s) <= set("|-: "):  # blank or a table separator/rule line
            continue
        s = re.sub(r"^#{1,6}\s+", "", s)        # heading markers
        s = re.sub(r"^>\s?", "", s)             # quote markers
        s = re.sub(r"^[-*+]\s+", "", s)         # bullet markers
        s = re.sub(r"^\d+\.\s+", "", s)         # ordered-list markers
        s = s.replace("|", " ")                 # table cell pipes
        out.append(s)
    joined = "\n".join(out)
    joined = _wl_plaintext(joined)
    joined = _MD_LINK.sub(r"\1", joined)
    joined = re.sub(r"[*_`#]", "", joined)
    return re.sub(r"\s+", " ", joined).strip()


SEARCH_BODY_LIMIT = 4000


def _dates_label(d: dict) -> str:
    """Compact `born–died` string from a person record's year tokens, or ''."""
    b, dd = d.get("born_yr", ""), d.get("died_yr", "")
    if not b and not dd:
        return ""
    return f"{b}–{dd}".strip("–")


def build_search_index() -> list[dict]:
    """One privacy-safe record per public page for client-side full-text search.

    Drives strictly off the public maps (_people_data with EXCLUDED_SLUGS removed,
    _notes_by_stem / _topics_by_stem with the hidden-note filters applied) — never a
    raw rglob — and skips any `private` person, so living/excluded people contribute
    no text. Each body is re-read from disk (the cached records don't keep it),
    reduced to plain text, and capped at SEARCH_BODY_LIMIT chars."""
    global _search_index
    if _search_index is not None:
        return _search_index
    _ensure_sources_index()
    _ensure_topic_index()
    records: list[dict] = []

    # People — biography + research notes (the doc-sources table is structured data, dropped).
    for slug, d in _people_data().items():
        if d["private"]:
            continue
        try:
            content = _safe_load(str(d["path"])).content
        except Exception:
            continue
        text = _plaintext(content)
        if not text:
            continue
        rec = {"url": f"/person/{slug}", "title": d["name"], "type": "person",
               "text": text[:SEARCH_BODY_LIMIT]}
        if d.get("branch"):
            rec["branch"] = d["branch"]
        if d.get("region"):
            rec["region"] = d["region"]
        dl = _dates_label(d)
        if dl:
            rec["dates"] = dl
        records.append(rec)

    # Source notes (note_url is /source/<relpath under Source_Notes/>).
    sources_dir = VAULT / "Source_Notes"
    for entry in (_notes_by_stem or {}).values():
        rel = entry["note_url"][len("/source/"):]
        path = sources_dir / f"{rel}.md"
        try:
            content = _safe_load(str(path)).content
        except Exception:
            continue
        text = _plaintext(content)
        rec = {"url": entry["note_url"], "title": entry["title"], "type": "source",
               "text": text[:SEARCH_BODY_LIMIT]}
        if entry.get("date"):
            rec["dates"] = entry["date"]
        records.append(rec)

    # Topic notes (note_url is /note/<relpath under the vault root>).
    for entry in (_topics_by_stem or {}).values():
        rel = entry["note_url"][len("/note/"):]
        path = VAULT / f"{rel}.md"
        try:
            content = _safe_load(str(path)).content
        except Exception:
            continue
        text = _plaintext(content)
        records.append({"url": entry["note_url"], "title": entry["title"],
                        "type": entry["section"], "text": text[:SEARCH_BODY_LIMIT]})

    _search_index = records
    return _search_index


def _image_note_for(target: str) -> Optional[dict]:
    """Resolve an embed/cover target to an image-bearing source-note entry.

    `target` may be a source-note stem ("Example_Farm_Photo") or a binary's
    filename the way Obsidian embeds it ("Example_Farm.jpg" — matched against
    each source note's `file:` basename). Hidden source notes are absent from
    the index, so a private image can never resolve. None when nothing matches
    or the match carries no image."""
    _ensure_sources_index()
    stem = target.strip().removesuffix(".md")
    e = _notes_by_stem.get(stem)
    if e is None:
        base = target.strip().rsplit("/", 1)[-1].lower()
        e = next((n for n in _notes_by_stem.values()
                  if n.get("src_url", "").rsplit("/", 1)[-1].lower() == base), None)
    if e and _is_image_url(e.get("src_url", "")):
        return e
    return None


def _topic_cover(fm, content: str) -> Optional[dict]:
    """A context note's cover image, or None: the frontmatter `cover:` wikilink
    (any image-bearing source note). With the Document Sources table gone, cover
    is explicit only — an inline-cited image is not auto-promoted to the banner."""
    m = _WIKILINK.search(str(fm.get("cover", "") or ""))
    if not m:
        return None
    e = _image_note_for(m.group(1))
    if e:
        return {"src_url": e["src_url"], "note_url": e["note_url"], "title": e["title"]}
    return None


def _render_topic_embeds(body: str) -> str:
    """Replace standalone `![[...]]` lines in a topic body with <figure> HTML.

    `![[Source_Note_Stem]]`, `![[Source_Note_Stem|Caption]]`, and the natural
    Obsidian form `![[File.jpg]]` all resolve through the owning source note
    (_image_note_for), so the image ships via the note's existing /src/ binary
    and links back to its citation. An unresolvable or hidden target drops
    silently — the pre-figure behavior for every embed."""
    def repl(m):
        e = _image_note_for(m.group(1))
        if not e:
            return ""
        caption = (m.group(2) or e["title"]).strip()
        return (
            f'\n<figure class="note-figure">'
            f'<a href="{_html.escape(e["note_url"])}" data-lb'
            f' data-lb-full="{_html.escape(e["src_url"])}"'
            f' data-lb-title="{_html.escape(caption)}"'
            f' data-lb-note="{_html.escape(e["note_url"])}">'
            f'<img src="{_html.escape(e["src_url"])}" alt="{_html.escape(caption)}" loading="lazy">'
            f'</a>'
            f'<figcaption>{_html.escape(caption)}</figcaption>'
            f'</figure>\n'
        )
    return _EMBED_FIGURE.sub(repl, body)


def _first_year(value) -> Optional[int]:
    """First 4-digit year in a date-grammar value ("abt 1712" → 1712), or None."""
    m = re.search(r"\d{4}", str(value or ""))
    return int(m.group()) if m else None


def _topic_period(fm) -> str:
    """A context note's display period from optional `start`/`end` frontmatter
    (vault date grammar), falling back to the legacy bare `date:` field.
    "1638–1665", "1635" (start only), "until 1721" (end only), or ""."""
    start = str(fm.get("start", "") or "").strip()
    end = str(fm.get("end", "") or "").strip()
    if start and end:
        return f"{start}–{end}"
    if start:
        return start
    if end:
        return f"until {end}"
    return str(fm.get("date", "") or "").strip()


def _build_topic_index() -> None:
    global _topics_by_stem, _topics_by_person
    by_stem: dict[str, dict] = {}
    by_person: dict[str, list[dict]] = {}
    _private_topic_stems.clear()
    # Card previews below run wikilinks through _wl_plaintext, which needs the
    # withheld-source stems to already be known. No cycle: the sources index
    # never reads the topic index.
    _ensure_sources_index()
    for root_name in _TOPIC_ROOTS:
        root = VAULT / root_name
        if not root.exists():
            continue
        section = "hypothesis" if root_name == "Hypotheses" else "context"
        for f in root.rglob("*.md"):
            try:
                post = _safe_load(str(f))
            except Exception:
                continue
            fm = post.metadata
            if _topic_note_hidden(fm) or _off_side_topic(fm):
                # Only the living-person case is a privacy hide; an explicit
                # `hidden: true` topic note has no citation to fall back on, so
                # its links keep rendering as plain text.
                if not _explicit_hidden(fm):
                    _private_topic_stems.add(f.stem)
                continue
            # note_url is rooted at the vault, so it carries Context/ or Hypotheses/
            note_url = "/note/" + f.relative_to(VAULT).with_suffix("").as_posix()
            slugs = _note_people(fm)
            entry = {"stem": f.stem, "title": f.stem.replace("_", " "),
                     "section": section, "note_url": note_url,
                     "category": str(fm.get("category", "") or "").strip().lower(),
                     "status": str(fm.get("status", "") or "").strip().lower(),
                     "evidence_tier": str(fm.get("evidence_tier", "") or "").strip(),
                     "region": str(fm.get("region", "") or "").strip(),
                     "region_keys": region_keys(str(fm.get("region", "") or "").strip()),
                     "period": _topic_period(fm),
                     "start_year": _first_year(fm.get("start")) or _first_year(fm.get("end")) or "",
                     "cover": _topic_cover(fm, post.content) if section == "context" else None,
                     "people": slugs,
                     # Public-map subset of `people` — the raw list may name
                     # excluded slugs, which must never be stamped into HTML.
                     "people_public": [s for s in slugs if s in _people_data()],
                     "branches": _branches_for_slugs(slugs),
                     "preview": _topic_preview(post.content)}
            by_stem[f.stem] = entry
            for slug in slugs:
                by_person.setdefault(slug, []).append(entry)
    _topics_by_stem, _topics_by_person = by_stem, by_person


def _ensure_topic_index() -> None:
    if _topics_by_stem is None:
        _build_topic_index()


def get_person_topics(person_slug: str) -> list[dict]:
    """Topic notes naming this person — context (by category) then hypotheses (by status)."""
    _ensure_topic_index()
    cat = {c: i for i, c in enumerate(_CONTEXT_CATEGORY_ORDER)}
    st = {s: i for i, s in enumerate(_HYPOTHESIS_STATUS_ORDER)}
    def sort_key(e):
        if e["section"] == "context":
            return (0, cat.get(e["category"], 99), e["title"].lower())
        return (1, st.get(e["status"], 99), e["title"].lower())
    return sorted(_topics_by_person.get(person_slug, []), key=sort_key)


def _grouped(entries, order, labels, fallback_key, fallback_label, field):
    """Group entries by a field (category or status) into ordered, non-empty groups."""
    groups = []
    for k in order:
        items = sorted((e for e in entries if e[field] == k), key=lambda e: e["title"].lower())
        if items:
            groups.append({"key": k, "label": labels[k], "entries": items})
    known = set(order)
    other = sorted((e for e in entries if e[field] not in known), key=lambda e: e["title"].lower())
    if other:
        groups.append({"key": fallback_key, "label": fallback_label, "entries": other})
    return {"groups": groups}


def build_context_index() -> dict:
    """The /context page: context notes grouped by category (non-empty, ordered)."""
    _ensure_topic_index()
    ctx = [e for e in _topics_by_stem.values() if e["section"] == "context"]
    return _grouped(ctx, _CONTEXT_CATEGORY_ORDER, _CONTEXT_CATEGORY_LABELS,
                    "uncategorized", "Uncategorized", "category")


def build_hypothesis_index() -> dict:
    """The /hypotheses page: hypotheses grouped by status (non-empty, ordered)."""
    _ensure_topic_index()
    hyp = [e for e in _topics_by_stem.values() if e["section"] == "hypothesis"]
    return _grouped(hyp, _HYPOTHESIS_STATUS_ORDER, _HYPOTHESIS_STATUS_LABELS,
                    "unassessed", "Unassessed", "status")


def topic_counts() -> dict:
    """Per-section counts for the nav (hide the Hypotheses link when zero)."""
    _ensure_topic_index()
    vals = (_topics_by_stem or {}).values()
    return {"context": sum(1 for e in vals if e["section"] == "context"),
            "hypotheses": sum(1 for e in vals if e["section"] == "hypothesis")}


def _cited_media(cites: "Citations") -> list[dict]:
    """The media strip for a topic page: the inline-cited source notes that carry a
    binary (topics have no `people:` attachment of their own), images first in
    ladder order then other binaries. Cards use the _media_strip.html shape."""
    seen, entries = set(), []
    for stem in cites.order:
        e = _notes_by_stem.get(stem)
        if e and e["src_url"] and stem not in seen:
            seen.add(stem)
            entries.append(e)
    entries.sort(key=_source_media_rank)
    return [_media_card(e, cites) for e in entries]


def load_topic_note(relpath: str) -> Optional[dict]:
    """Load a single topic note (context or hypothesis) for its page at
    /note/<relpath>.

    `relpath` is rooted at the vault, so it begins with Context/ or Hypotheses/.
    The body renders through the same citation machinery as person pages (spec
    §4): bare source-note wikilinks become numbered superscripts and drive the
    Sources section (media strip of cited binaries + numbered reference list)."""
    target = (VAULT / f"{relpath}.md").resolve()
    roots = {r: (VAULT / r).resolve() for r in _TOPIC_ROOTS}
    section = next((("hypothesis" if r == "Hypotheses" else "context")
                    for r, rt in roots.items() if str(target).startswith(str(rt))), None)
    if section is None or not target.exists():
        return None
    post = _safe_load(str(target))
    fm = post.metadata
    if _topic_note_hidden(fm):
        return None
    body = _render_topic_embeds(post.content) if section == "context" else _EMBED_LINE.sub("", post.content)
    _ensure_sources_index()
    cites = Citations()
    body_html = _render(body, cites)
    people = []
    for slug in _note_people(fm):
        info = resolve(slug)
        if not info:
            continue
        people.append({"name": slug.replace("_", " "),
                       "url": f"/person/{info[2]}"})
    note = {
        "title": Path(relpath).stem.replace("_", " "),
        "section": section,
        "evidence_tier": str(fm.get("evidence_tier", "") or "").strip(),
        "body_html": body_html,
        "documents": _cited_media(cites),
        "references": _page_references(cites),
        "people": people,
    }
    if section == "hypothesis":
        note["status"] = str(fm.get("status", "") or "").strip().lower()
        # Rendered, not raw: these carry `[[stem]]` citations of the notes that
        # decide the question (see _render_inline_field). Templates use `| safe`.
        note["points_for"] = [_render_inline_field(e)
                              for e in _as_str_list(fm.get("points_for"))]
        note["points_against"] = [_render_inline_field(e)
                                  for e in _as_str_list(fm.get("points_against"))]
        note["deciding_record"] = _render_inline_field(fm.get("deciding_record", ""))
    else:  # context
        note["category"] = str(fm.get("category", "") or "").strip().lower()
        note["region"] = str(fm.get("region", "") or "").strip()
        note["period"] = _topic_period(fm)
        note["cover"] = _topic_cover(fm, post.content)
    return note


def load_intro() -> str:
    """The home page's intro: the vault's About/Intro.md ([site].intro names
    another), rendered, or "" when there is none or it says nothing (a starter
    with only a comment). The heading, if any, is dropped: the home page has its own."""
    target = VAULT / config.INTRO_PAGE
    if not target.exists():
        return ""
    body = re.sub(r"<!--.*?-->", "", _safe_load(str(target)).content, flags=re.S)
    body = re.sub(r"\A\s*# .*\n", "", body).strip()
    return _render(body) if body else ""


# ── Generations summary (/generations) ─────────────────────────────────────────

_GEN_LABELS = {1: "Parents", 2: "Grandparents", 3: "Great-grandparents"}


def _generation_label(n: int) -> str:
    if n == 0:
        return "Focal person" if len(FOCAL_SLUGS) == 1 else "Focal couple"
    return _GEN_LABELS.get(n) or f"{n - 2}×great-grandparents"


def _share_pct_label(pct: float) -> str:
    """Format an average-share percentage compactly: 100, 50, 12.5, 3.1, 0.098."""
    if pct >= 1:
        s = f"{pct:.1f}"
        return s[:-2] if s.endswith(".0") else s
    return f"{pct:.2g}"


def _generations_slot_model(depth: dict[str, int], data: dict) -> dict[str, dict]:
    """Per-branch theoretical-slot parameters for the /generations coverage bars.

    Numbering follows `generations_back`: the focal people are generation 0,
    parents 1, grandparents 2. Each ancestral branch (one that appears when
    climbing father/mother from the focal people) doubles upward from its
    shallowest documented generation. Per branch b we derive:
      focal0 — focal people (depth 0) carrying b (its generation-0 slot count),
      root   — b's shallowest depth >= 1 holding a documented ancestor,
      base   — documented count at that root depth.
    Theoretical slots at generation g are then focal0 (g == 0), else
    base * 2**(g-root) for g >= root, else 0 (see _slot_possible). Deriving
    root/base from the data — rather than assuming parents sit at generation 1 —
    keeps this correct for a vault whose branches start at a different generation
    or that uses a single branch for a whole family (where base = 2 parents, so
    the branch doubles as 2, 4, 8...). The one assumption is that a branch's
    shallowest ancestral generation is fully documented, which holds near the top
    of a pedigree."""
    focal0: dict[str, int] = {}
    by_gen: dict[str, dict[int, int]] = {}
    for slug, d in depth.items():
        branch = data[slug]["branch"] or "(none)"
        if d == 0:
            focal0[branch] = focal0.get(branch, 0) + 1
        else:
            by_gen.setdefault(branch, {})[d] = by_gen.setdefault(branch, {}).get(d, 0) + 1
    model: dict[str, dict] = {}
    for b in set(focal0) | set(by_gen):
        gens = by_gen.get(b, {})
        root = min(gens) if gens else 0
        base = gens.get(root, 0)
        model[b] = {"focal0": focal0.get(b, 0), "root": root, "base": base}
    return model


def _slot_possible(m: dict, g: int) -> int:
    if g == 0:
        return m["focal0"]
    if m["base"] and g >= m["root"]:
        return m["base"] * 2 ** (g - m["root"])
    return 0


def generations_summary() -> dict:
    """Per-generation ancestor tally for /generations: how many direct ancestors
    the vault documents at each generation, broken down by branch, plus the
    average genetic share each ancestor at that depth passes down and the named
    ancestors themselves.

    Numbering matches the rest of the site (`generations_back` / the Tree
    gutter): the focal people are generation 0, so a focal person is 1/2 of each
    parent (generation 1), 1/4 of each grandparent (generation 2), the count of
    slots doubling (2**g) while the average share halves (1/2**g). Depths come
    from a BFS up the father/mother links from the focal people (minimum depth
    wins under pedigree collapse), not from `generations_back`, which
    lineage.generations also gives to collaterals like an ancestor's siblings.

    Two maps are used deliberately. The BFS and the documented/possible counts
    run on the full map (excluded people included) so generation 0 (the focal
    couple) and generation 1 (their parents) still show their slot counts. The
    `people` chip lists are built through `stub_for_slug`, which reads the PUBLIC
    map, so excluded people (the focal couple and their parents) drop out
    automatically while living ancestors appear by name with "(private)" dates,
    exactly as the Tree renders them.

    Returns {"rows": [...], "slot_model": {branch: {focal0, root, base}}}. Each
    row carries `by_branch` (documented count per branch) and the `slot_model`
    lets the client re-sum documented and possible for the active branch filter;
    the server-rendered `documented`/`possible`/`bar_pct` are the all-branches
    defaults (correct before JS runs)."""
    data = _people_data_all()
    depth: dict[str, int] = {}
    queue = deque((slug, 0) for slug in FOCAL_SLUGS if slug in data)
    while queue:
        slug, n = queue.popleft()
        if slug in depth:  # already reached at an equal-or-shallower depth
            continue
        depth[slug] = n
        for parent in (data[slug]["father"], data[slug]["mother"]):
            if parent in data and parent not in depth:
                queue.append((parent, n + 1))
    if not depth:
        return {"rows": [], "slot_model": {}}
    counts: dict[int, dict[str, int]] = {}
    for slug, d in depth.items():
        counts.setdefault(d, {})
        branch = data[slug]["branch"] or "(none)"
        counts[d][branch] = counts[d].get(branch, 0) + 1
    # Group each generation's ancestors into spouse pairs. A child ties its two
    # parents (father, mother) into a couple one generation up — the same
    # co-parent logic the ## Children lists use. Deduped per generation so
    # pedigree collapse can't list a person in two pairs; any straggler (a rare
    # collapse case) falls through as a singleton.
    couples_by_gen: dict[int, list[list[str]]] = {}
    placed: dict[int, set] = {}
    for child, d in depth.items():
        g = d + 1
        pair = [s for s in (data[child]["father"], data[child]["mother"])
                if s in depth and depth.get(s) == g]
        if not pair:
            continue
        placed.setdefault(g, set())
        if any(s in placed[g] for s in pair):
            continue
        placed[g].update(pair)
        couples_by_gen.setdefault(g, []).append(pair)
    for slug, d in depth.items():
        if d >= 1 and slug not in placed.get(d, set()):
            couples_by_gen.setdefault(d, []).append([slug])
            placed.setdefault(d, set()).add(slug)
    slot_model = _generations_slot_model(depth, data)
    branch_rank = {b: i for i, b in enumerate(BRANCH_ORDER)}
    rows = []
    for n in range(0, max(counts) + 1):
        pct = 100.0 / (2 ** n)
        by_branch = counts.get(n, {})
        documented = sum(by_branch.values())
        possible = sum(_slot_possible(m, n) for m in slot_model.values())
        couples = []
        for pair in couples_by_gen.get(n, []):
            members = []
            for s in pair:  # father then mother; excluded (focal + parents) drop out
                pd = _people_data().get(s)  # PUBLIC map, like stub_for_slug
                if pd:
                    row = _row_person(pd)
                    row["branch"] = row["branch"] or "(none)"
                    members.append(row)
            if members:
                couples.append({"branch": members[0]["branch"], "members": members})
        couples.sort(key=lambda c: (branch_rank.get(c["branch"], len(BRANCH_ORDER)), c["members"][0]["name"]))
        rows.append({
            "n": n,
            "label": _generation_label(n),
            "documented": documented,
            "possible": possible,
            "bar_pct": min(100.0, 100.0 * documented / possible) if possible else 0.0,
            "by_branch": by_branch,
            "couples": couples,
            "share_denom": 2 ** n,
            "share_pct": pct,
            "share_pct_label": _share_pct_label(pct),
        })
    return {"rows": rows, "slot_model": slot_model}


# ── Pedigree (home page) ───────────────────────────────────────────────────────

def _pedigree_node(slug: str, depth: int, path: set, max_depth: int = 30) -> Optional[dict]:
    d = _people_data().get(slug)
    if d is None:
        return None
    looped = slug in path or depth >= max_depth
    children = []
    if not looped:
        path = path | {slug}
        # Each child is a parent of this person; stamp the edge_status of the link
        # up to this person onto the child, so the tree can color the connector.
        for parent, edge in ((d["father"], d["edge_father"]), (d["mother"], d["edge_mother"])):
            if parent:
                node = _pedigree_node(parent, depth + 1, path, max_depth)
                if node:
                    node["edge_status"] = _edge_norm(edge)
                    children.append(node)
    if d["private"]:
        dates = "(private)"
    elif d["born_year"] and d["died_year"]:
        dates = f"{d['born_year']}–{d['died_year']}"
    elif d["born_year"]:
        dates = f"b. {d['born_year']}"
    else:
        dates = ""
    # Age at death after the years, as the person page computes it ("48", "66–67",
    # "~67", "4 months"), without its "aged": beside the years it reads plainly.
    age = "" if d["private"] else d["age_at_death"].removeprefix("aged ")
    return {
        "slug": slug,
        "name": d["name"] + (" ↻" if looped and (d["father"] or d["mother"]) else ""),
        "dates": dates,
        "age": age,
        "thumb": face_thumb(slug),
        "images": image_count(slug),
        "initial": next((c for c in d["name"] if c.isalpha()), "?").upper(),
        "private": d["private"],
        "url": f"/person/{slug}",
        "surname": d["surname"],
        "tier": d["research_confidence"],
        "branch": d["branch"],
        "depth": depth,
        "generations_back": d["generations_back"],
        "description": d["description"],
        "region": d.get("region"),
        "fields": d["fields"],
        "edge_mother": d["edge_mother"],
        "edge_father": d["edge_father"],
        # edge_status = confidence of the link UP to this node's child; set by the
        # parent loop above ("" for a forest root, which has no child above it).
        "edge_status": "",
        # Dead-end stubs for this person's own unlinked frontier parents.
        "edge_stub_html": edge_stub_html(
            d["edge_mother"], d["edge_father"], bool(d["mother"]), bool(d["father"])),
        "attributes": d.get("attributes", []),
        "sex": d.get("sex", "U"),
        "children": children,
    }


def count_ancestors(slug: str) -> int:
    """Number of distinct direct ancestors reachable from `slug` via father/mother.

    Walks the full map (living/excluded stubs included, matching the person page's
    own ancestor tree, which climbs through them). Cycle-safe; excludes `slug`."""
    data = _people_data_all()
    seen: set[str] = set()

    def _walk(s: str) -> None:
        d = data.get(s)
        if not d:
            return
        for parent in (d["father"], d["mother"]):
            if parent and parent not in seen:
                seen.add(parent)
                _walk(parent)

    _walk(slug)
    return len(seen)


def _branch_tree_stats(roots: list[dict]) -> tuple[int, Optional[int]]:
    """Distinct-person count and max generations_back across a branch's forest
    nodes. Duplicates from pedigree collapse / loops are counted once (by slug)."""
    seen: set[str] = set()
    max_gen: Optional[int] = None

    def _walk(node: dict) -> None:
        nonlocal max_gen
        slug = node["slug"]
        gen = node.get("generations_back")
        if gen is not None and (max_gen is None or gen > max_gen):
            max_gen = gen
        if slug in seen:
            return
        seen.add(slug)
        for child in node["children"]:
            _walk(child)

    for root in roots:
        _walk(root)
    return len(seen), max_gen


def roots_stats(roots: list[dict]) -> dict:
    """Totals for a set of pedigree roots (a branch, or the whole forest):
    distinct ancestors (anyone reached twice counted once), how far back the lines
    reach (the generation where the shortest line ends, and the deepest), and the
    years they reach back to (the birth years of the people they end at, earliest
    and latest, from those whose year is known). A line ends at anyone with a
    parent still unknown."""
    count, max_gen = _branch_tree_stats(roots)
    ends: set[int] = set()
    end_years: list[tuple[int, bool]] = []
    seen: set[str] = set()
    people = _people_data()

    def _walk(node: dict) -> None:
        if node["slug"] in seen:
            return
        seen.add(node["slug"])
        if len(node["children"]) < 2:
            if node.get("generations_back") is not None:
                ends.add(node["generations_back"])
            d = people.get(node["slug"]) or {}
            if d.get("born_year"):
                end_years.append((int(d["born_year"]), bool(d.get("born_approx"))))
        for child in node["children"]:
            _walk(child)

    for root in roots:
        _walk(root)
    oldest = min(end_years, default=None)
    newest = max(end_years, default=None)
    return {"ancestors": count, "generations": max_gen, "shortest_line": min(ends, default=None),
            "line_years": {"oldest": oldest[0], "oldest_approx": oldest[1],
                           "newest": newest[0], "dated": len(end_years)} if oldest else None}


def forest_stats(forest: list[dict]) -> dict:
    """Tree-level totals for the home page: roots_stats over every branch at once,
    plus the number of branches."""
    stats = roots_stats([root for section in forest for root in section["roots"]])
    stats["branches"] = len(forest)
    return stats


# The home page's welcome box (static/welcome.js) suggests three people to start
# with. A fixed formula, so every visitor sees the same three until the research
# changes: a picture of the person first, then the fullest story, the most
# sources, the surest facts, and a middle generation (grandparents are known to
# the family already; the oldest lines are thin). One per branch where it can.
_WELCOME_SURE = {"confirmed": 1.0, "probable": 0.6}


def _story_chars(path: Path) -> int:
    """Length of a person's story: the body before its Evidence section."""
    try:
        body = _safe_load(str(path)).content
    except Exception:
        return 0
    return len(body.split("\n## Evidence", 1)[0])


def _welcome_score(node: dict) -> float:
    d = _people_data()[node["slug"]]
    g = node.get("generations_back")
    gen = 1.0 if g is not None and 4 <= g <= 8 else 0.5 if g in (3, 9, 10) else 0.0
    return (3 * min(_story_chars(d["path"]) / 6000, 1)
            + 2 * min(len(get_person_sources(node["slug"])) / 25, 1)
            + _WELCOME_SURE.get(node["tier"], 0.0) + gen)


def welcome_picks(forest: list[dict], n: int = 3) -> dict:
    """The welcome box's suggestions: `all` for the whole tree (the best of each
    branch, best first) and one list per branch (for a member whose tree opens on
    it). Each is a pedigree node; no two share a picture."""
    by_branch: dict[str, list[tuple]] = {}
    for section in forest:
        seen: set[str] = set()
        stack = list(section["roots"])
        while stack:
            node = stack.pop()
            if node["slug"] in seen:
                continue
            seen.add(node["slug"])
            stack.extend(node["children"])
            if node["private"] or not node["description"]:
                continue
            key = (bool(node["thumb"]), _welcome_score(node), node["name"])
            by_branch.setdefault(section["side"], []).append((key, node))
    for ranked in by_branch.values():
        ranked.sort(key=lambda kn: (not kn[0][0], -kn[0][1], kn[0][2]))

    def take(ranked: list[tuple]) -> list[dict]:
        out, used = [], set()
        for _, node in ranked:
            if node["thumb"] and node["thumb"] in used:
                continue
            if node["slug"] in {o["slug"] for o in out}:
                continue
            used.add(node["thumb"])
            out.append(node)
            if len(out) == n:
                break
        return out

    firsts = sorted((r[0] for r in by_branch.values() if r),
                    key=lambda kn: (not kn[0][0], -kn[0][1], kn[0][2]))
    rest = sorted((kn for r in by_branch.values() for kn in r[1:]),
                  key=lambda kn: (not kn[0][0], -kn[0][1], kn[0][2]))
    pool = firsts + rest
    pool.sort(key=lambda kn: not kn[0][0])   # a face beats spreading across branches
    return {"all": take(pool),
            "branches": {b: take(r) for b, r in by_branch.items()}}


def get_pedigree_forest() -> list[dict]:
    """Group the configured starting generation's visible roots by branch."""
    all_data = _people_data_all()
    candidates = [(slug, "") for slug in FOCAL_SLUGS]
    for _ in range(config.TREE_START_GENERATION):
        climbed = []
        for slug, branch in candidates:
            if slug not in all_data:
                continue
            parents = [p for p in (all_data[slug]["father"], all_data[slug]["mother"]) if p]
            # A line that ends before the starting generation keeps its last
            # person, so it still shows on the home page.
            climbed += ([(p, all_data[slug]["branch"]) for p in parents] if parents
                        else [(slug, branch)])
        candidates = climbed

    sections: dict[str, dict] = {}
    for slug, child_branch in candidates:
        # Traversal can pass through excluded people, while displayed roots use
        # the same visibility rules as other public person pages.
        node = _pedigree_node(slug, 0, set())
        if not node:
            continue
        branch = node["branch"] or child_branch or "Ancestors"
        section = sections.setdefault(branch, {
            "side": branch,
            "blurb": BRANCH_BLURB.get(branch, ""),
            "roots": [],
        })
        section["roots"].append(node)
    # Annotate each branch with the same figures the home header gives the whole tree.
    for section in sections.values():
        section["stats"] = roots_stats(section["roots"])
    # Configured branches in their configured order, then anything unconfigured.
    ordered = [b for b in BRANCH_ORDER if b in sections]
    ordered += [b for b in sections if b not in BRANCH_ORDER]
    return [sections[b] for b in ordered if sections[b]["roots"]]
