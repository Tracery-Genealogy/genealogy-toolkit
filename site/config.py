"""Site configuration loader.

Every family-specific value (vault location, focal/excluded people, the side and
branch structure, the privacy cutoff, and the site title/branding) lives in a TOML
file *outside* this code, so the app can be shared as a toolkit without carrying
any one family's data.

Resolution order for the config file:
  1. $GENEALOGY_SITE_CONFIG  — absolute (or ~-relative) path to a .toml file
  2. .private/local-config/site_config.toml  — the vault's own, walked up to from
     $CLAUDE_PROJECT_DIR, then the working directory: the vault this was run from
  3. site/instance/site_config.toml  — gitignored local default
  4. the same vault config, walked up to from site/, so discovery is
     path-independent across machines (no env var needed)
  5. error, pointing at site_config.example.toml

Relative paths inside the file (e.g. [vault].path) resolve against the config
file's own directory, so a config that lives next to the vault stays portable
across machines. See site_config.example.toml for the full schema.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover - fallback for older interpreters
    import tomli as tomllib  # type: ignore

_SITE_DIR = Path(__file__).resolve().parent
_EXAMPLE = _SITE_DIR / "site_config.example.toml"


def _config_path() -> Path:
    env = os.environ.get("GENEALOGY_SITE_CONFIG")
    if env:
        p = Path(env).expanduser()
        if not p.is_file():
            raise FileNotFoundError(
                f"GENEALOGY_SITE_CONFIG points to a missing file: {p}"
            )
        return p
    # The caller's own workspace first, so one toolkit checkout linked into several
    # workspaces serves each its own vault (see _caller_dirs).
    for start in _caller_dirs():
        cand = _vault_config_above(start)
        if cand:
            return cand
    local = _SITE_DIR / "instance" / "site_config.toml"
    if local.is_file():
        return local
    # Walk up from site/ for the vault's canonical private config, so discovery
    # needs no env var and lands on the same file on any machine (the vault
    # can sit at a different absolute path on each machine).
    cand = _vault_config_above(_SITE_DIR)
    if cand:
        return cand
    raise FileNotFoundError(
        "No site config found. Set $GENEALOGY_SITE_CONFIG to a .toml file, or create "
        f"site/instance/site_config.toml (copy {_EXAMPLE.name} as a starting point)."
    )


def _vault_config_above(start: Path) -> Path | None:
    for parent in (start, *start.parents):
        cand = parent / ".private" / "local-config" / "site_config.toml"
        if cand.is_file():
            return cand
    return None


def _caller_dirs() -> list[Path]:
    """The agent's project directory, then the working directory as the shell
    names it ($PWD keeps a symlink that `cd` came in through; getcwd() doesn't)."""
    dirs = []
    proj = os.environ.get("CLAUDE_PROJECT_DIR")
    if proj:
        dirs.append(Path(proj).expanduser())
    cwd = Path.cwd()
    pwd = os.environ.get("PWD")
    try:
        if pwd and os.path.samefile(pwd, cwd):
            cwd = Path(pwd)
    except OSError:
        pass
    dirs.append(cwd)
    return dirs


def _merge(base: dict, over: dict) -> dict:
    """`over` on top of `base`: tables merge key by key, anything else replaces."""
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_toml(path: Path) -> dict:
    """A site config, with its `base` applied. A variant of a vault's config (a
    second tree from the same vault, say some branches only) sets `base = "site_config.toml"`
    and only what differs; relative paths in either file resolve against the variant,
    so keep it in the same folder as its base."""
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    base = raw.pop("base", None)
    if base:
        bp = Path(base).expanduser()
        bp = bp if bp.is_absolute() else (path.parent / bp).resolve()
        if bp == path.resolve():
            raise ValueError(f"{path}: base points at itself")
        raw = _merge(load_toml(bp), raw)
    return raw


_CONFIG_PATH = _config_path()
_raw = load_toml(_CONFIG_PATH)

import regions  # noqa: E402  (the vault's own [regions] aliases and places)
regions.extend(_raw.get("regions"))


def _resolve_path(value: str) -> Path:
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = (_CONFIG_PATH.parent / p).resolve()
    return p


# --- vault location -------------------------------------------------------
_vault_path = _raw.get("vault", {}).get("path")
if not _vault_path:
    raise KeyError(f"{_CONFIG_PATH}: missing required [vault].path")
VAULT_DIR = _resolve_path(_vault_path)

# --- extensions -----------------------------------------------------------
# Folders that add to the site without forking it, named in [site].extensions
# (relative to this config). Each may hold:
#   extension.toml  a [site] table of defaults under this config's own (a `theme`
#                   in it is relative to the extension folder);
#   static/         files served at /ext/<name>/, <name> being the folder's name;
#   templates/      partials for the slots the pages offer (README.md, Extensions).
# The research ring is one built in, after the vault's own: each person's
# research_status (guidance/research.md) on tree rows, in the marker key and in the
# person header. [site].research_ring = false leaves it out.
RESEARCH_RING_DIR = Path(__file__).resolve().parent / "research-ring"
RESEARCH_RING = _raw.get("site", {}).get("research_ring", True) is not False


def _load_extensions() -> list[tuple[str, Path]]:
    found = []
    for value in _raw.get("site", {}).get("extensions", []) or []:
        folder = _resolve_path(value)
        if not folder.is_dir():
            raise FileNotFoundError(f"{_CONFIG_PATH}: [site].extensions names {value}, which isn't a folder")
        found.append((folder.name, folder))
    if RESEARCH_RING:
        found.append((RESEARCH_RING_DIR.name, RESEARCH_RING_DIR))
    return found


EXTENSIONS = _load_extensions()
for _name, _folder in reversed(EXTENSIONS):
    _ext_toml = _folder / "extension.toml"
    if _ext_toml.is_file():
        with _ext_toml.open("rb") as _fh:
            _defaults = dict(tomllib.load(_fh).get("site", {}))
        if _defaults.get("theme"):
            _defaults["theme"] = str((_folder / Path(_defaults["theme"]).expanduser()).resolve())
        _raw["site"] = {**_defaults, **_raw.get("site", {})}

# --- site identity / branding ---------------------------------------------
_site = _raw.get("site", {})
# The family's name ("Smith-Jones") is the one thing a vault normally sets; the
# title, brand and app name are built from it. A vault may still set any of those
# whole, and an older config that sets only a title "<name> Family History" yields
# its family name from that.
TITLE_SUFFIX = " Family History"


def family_name(site: dict) -> str | None:
    """[site].family, or the name before a title's " Family History"."""
    if site.get("family"):
        return str(site["family"]).strip()
    title = str(site.get("title", ""))
    if title.endswith(TITLE_SUFFIX) and len(title) > len(TITLE_SUFFIX):
        return title[:-len(TITLE_SUFFIX)]
    return None


SITE_FAMILY = family_name(_site)
_family_title = f"{SITE_FAMILY}{TITLE_SUFFIX}" if SITE_FAMILY else None
SITE_TITLE = _site.get("title") or _family_title or "Family History"
# Whether the title and brand are the family's name in its usual setting. They are
# marked in the page (base.html), so whatever serves it can swap in a name the
# family has since chosen.
TITLE_FROM_FAMILY = bool(SITE_FAMILY) and SITE_TITLE == _family_title
SITE_BRAND = _site.get("brand") or (f"{SITE_FAMILY} Family" if SITE_FAMILY else SITE_TITLE)
BRAND_FROM_FAMILY = bool(SITE_FAMILY) and SITE_BRAND == f"{SITE_FAMILY} Family"
MANIFEST_NAME = _site.get("manifest_name") or (f"{SITE_FAMILY} Genealogy" if SITE_FAMILY else SITE_TITLE)
MANIFEST_SHORT_NAME = _site.get("manifest_short_name", "Genealogy")
# Frontmatter fields a person's pages carry for the extensions to show (Person.fields):
# a field of your own, say, marked on each tree row by a tree_row_end partial.
PERSON_FIELDS = [str(f) for f in _site.get("person_fields", []) or []]
if RESEARCH_RING and "research_status" not in PERSON_FIELDS:
    PERSON_FIELDS.append("research_status")
# The site's color: the icon's square (icons.py) and the browser and phone chrome.
# Unset, both follow the theme: its accent, and its paper for the splash screen.
SITE_COLOR = _site.get("theme_color") or None
BACKGROUND_COLOR = _site.get("background_color") or None
# The home page's optional intro, in the family's own words: a note relative to the
# vault (a variant config can point at its own). Without one the home page has none.
INTRO_PAGE = _site.get("intro", "About/Intro.md")

# Optional per-vault image branding, beside the config: branding/logo.png heads the
# topbar, branding/crest.* stands beside the name on the home page, and
# branding/favicon/<name> replaces that icon of the drawn monogram set (icons.py).
BRANDING_DIR = _CONFIG_PATH.parent / "branding"


# Theme: the folder whose theme.toml gives the site its colors (and whose mark.svg,
# else logo.svg or logo.png, if any, heads the topbar); the design itself is the
# toolkit's. [site].theme names one, relative to this config (an extension may
# supply it); otherwise the toolkit's default, site/theme.
_DEFAULT_THEME = Path(__file__).resolve().parent / "theme"


def _theme_dir() -> Path:
    if _site.get("theme"):
        return _resolve_path(_site["theme"])
    return _DEFAULT_THEME


THEME_DIR = _theme_dir()

# The footer's credits. "Researched by" names whoever researched the tree (a person
# or a firm), linked when a URL is given; GEDCOM exports name them too. CREDIT is
# the small "Made with Tracery's free toolkit" link to where this toolkit comes from: set
# [site].credit = false to leave it out.
RESEARCHED_BY = _site.get("researched_by") or None
RESEARCHED_BY_URL = _site.get("researched_by_url") or None
CREDIT = bool(_site.get("credit", True))

# --- people ---------------------------------------------------------------
_people = _raw.get("people", {})
FOCAL_SLUGS = list(_people.get("focal", []))
EXCLUDED_SLUGS = set(_people.get("excluded", []))
TREE_START_GENERATION = _people.get("tree_start_generation", 2)
if type(TREE_START_GENERATION) is not int or TREE_START_GENERATION < 0:
    raise ValueError(f"{_CONFIG_PATH}: [people].tree_start_generation must be a non-negative integer")
PRIVACY_BIRTH_CUTOFF = int(_raw.get("privacy", {}).get("birth_year_cutoff", 1940))

# --- structure: sides + branches ------------------------------------------
_structure = _raw.get("structure", {})
SIDE_ORDER = list(_structure.get("side_order", []))
SIDE_BLURB = dict(_structure.get("side_blurb", {}))
BRANCH_ORDER = list(_structure.get("branch_order", []))
BRANCH_BLURB = dict(_structure.get("branch_blurb", {}))
BRANCH_TO_SIDE = dict(_structure.get("branch_to_side", {}))

# A tree limited to some branches ([people].branches): everyone on another branch
# is left out like an excluded person (vault.py), along with the notes filed under
# those branches, and the structure keeps only the chosen branches and their sides.
# Several trees from one vault (a cousins' tree sharing some branches) each list theirs.
ONLY_BRANCHES = list(_people.get("branches", []))
ALL_BRANCHES = list(BRANCH_ORDER)
if ONLY_BRANCHES:
    unknown = [b for b in ONLY_BRANCHES if b not in BRANCH_ORDER]
    if unknown:
        raise KeyError(f"{_CONFIG_PATH}: [people].branches names unknown branches: {', '.join(unknown)}")
    BRANCH_ORDER = [b for b in BRANCH_ORDER if b in ONLY_BRANCHES]
    BRANCH_BLURB = {b: t for b, t in BRANCH_BLURB.items() if b in BRANCH_ORDER}
    BRANCH_TO_SIDE = {b: s for b, s in BRANCH_TO_SIDE.items() if b in BRANCH_ORDER}
    _kept_sides = set(BRANCH_TO_SIDE.values())
    SIDE_ORDER = [s for s in SIDE_ORDER if s in _kept_sides]
    SIDE_BLURB = {s: b for s, b in SIDE_BLURB.items() if s in _kept_sides}
SCOPE_BRANCHES = set(BRANCH_ORDER)

_branch_hues = _structure.get("branch_hues", {})
if _branch_hues:
    BRANCH_HUES = {b: int(h) for b, h in _branch_hues.items() if b in BRANCH_ORDER}
else:
    # No hues configured: spread them evenly around the color wheel so every
    # branch still gets a distinct, balanced bar color.
    _n = max(len(BRANCH_ORDER), 1)
    BRANCH_HUES = {b: int(360 * i / _n) for i, b in enumerate(BRANCH_ORDER)}

# --- attributes tags ---------------------------------------------------------
# Curated at-a-glance badges for a person (the `attributes:` frontmatter list):
# war service, public office, clergy, gentry. Each catalog entry is
# {slug, label, title, hue, group}: `slug` is the value written in a person's
# frontmatter, `label` the short badge text, `title` the hover tooltip, `hue` an
# OKLCH hue (0-360) — wars warm (red reserved for the Revolution), non-war cool —
# and `group` the heading it files under on the /attributes page (default "Other").
# The catalog order is also the render order. Override the whole set with a
# `[[tags]]` array of tables in the site config; omit it to use this built-in default.
DEFAULT_TAGS = [
    {"slug": "rev_war", "label": "Rev. War", "title": "American Revolutionary War", "hue": 25, "group": "Wars"},
    {"slug": "war_1812", "label": "War of 1812", "title": "War of 1812", "hue": 40, "group": "Wars"},
    {"slug": "civil_war", "label": "Civil War", "title": "American Civil War", "hue": 55, "group": "Wars"},
    {"slug": "spanish_american_war", "label": "Span-Am War", "title": "Spanish-American War", "hue": 72, "group": "Wars"},
    {"slug": "wwi", "label": "WWI", "title": "World War I", "hue": 88, "group": "Wars"},
    {"slug": "wwii", "label": "WWII", "title": "World War II", "hue": 100, "group": "Wars"},
    {"slug": "military", "label": "Military", "title": "Military service (other conflict)", "hue": 130, "group": "Wars"},
    {"slug": "died_in_service", "label": "Died in Service", "title": "Died during military service", "hue": 145, "group": "Wars"},
    {"slug": "political", "label": "Political", "title": "Major political or public office", "hue": 210, "group": "Other"},
    {"slug": "local_office", "label": "Local Office", "title": "Local or minor public office (selectman, postmaster, etc.)", "hue": 225, "group": "Other"},
    {"slug": "clergy", "label": "Clergy", "title": "Religious leader or ordained clergy", "hue": 240, "group": "Other"},
    {"slug": "founder", "label": "Founder", "title": "Founding settler or proprietor of a town or colony", "hue": 295, "group": "Other"},
    {"slug": "gentry", "label": "Gentry", "title": "Titled nobility or landed gentry", "hue": 270, "group": "Other"},
    {"slug": "physician", "label": "Physician", "title": "Physician or surgeon", "hue": 190, "group": "Other"},
    {"slug": "centenarian", "label": "Centenarian", "title": "Lived to age 100 or older", "hue": 345, "group": "Other"},
]

_tags = _raw.get("tags", [])
if _tags:
    TAGS = [
        {
            "slug": str(t["slug"]),
            "label": str(t.get("label", t["slug"])),
            "title": str(t.get("title", t.get("label", t["slug"]))),
            "hue": int(t.get("hue", 0)),
            "group": str(t.get("group", "Other")),
        }
        for t in _tags
    ]
else:
    TAGS = [dict(t) for t in DEFAULT_TAGS]
