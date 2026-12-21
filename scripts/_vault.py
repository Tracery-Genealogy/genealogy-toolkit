"""Locate the genealogy vault, and shared parsing helpers for the kit's scripts.

The vault is found, not assumed, so the website and these scripts can live in a
separate repo from the data.

Resolution order for the vault directory:
  1. $GENEALOGY_VAULT_DIR                     explicit path to the vault folder
  2. [vault].path from a site config          ($GENEALOGY_SITE_CONFIG, or a
     `genealogy.toml` / `site/instance/site_config.toml` /
     `.private/local-config/site_config.toml` found by walking up
     from $CLAUDE_PROJECT_DIR, then the working directory, then this file)

When $GENEALOGY_VAULT_DIR is set, config discovery is re-anchored INTO that vault
(its .private/local-config/, local-config/ beside or above it, or a genealogy.toml
at its root) instead of walking up from this file — so a fixture vault is validated
against its own config (or none), never against this workspace's real config.

Vault resolution works without a TOML parser: on a bare Python 3.9 (no tomllib/
tomli) the [vault].path line is recovered with a small regex fallback, so
`import _vault` succeeds anywhere the venv would find a vault. Everything else
read from the config (focal list, structure, tags) degrades to defaults without a
parser — run the guards under the project venv (run-guards.sh enforces this) for
authoritative results.

Usage:
    from _vault import VAULT, PEOPLE, SOURCE_NOTES, SOURCE_FILES, find_vault, focal_slugs
    from _vault import read_md, split_frontmatter, scalar, wikilinks
"""
from __future__ import annotations

import os
import re
from pathlib import Path

_CONFIG_NAMES = (
    "genealogy.toml",
    "site/instance/site_config.toml",
    ".private/local-config/site_config.toml",
)
# Config locations tried relative to an explicitly-given vault dir.
_VAULT_LOCAL_CONFIG_NAMES = (
    ".private/local-config/site_config.toml",
    "local-config/site_config.toml",
    "../local-config/site_config.toml",
    "genealogy.toml",
)


def _toml_loader():
    try:
        import tomllib  # Python 3.11+
        return tomllib
    except ModuleNotFoundError:
        try:
            import tomli  # type: ignore
            return tomli
        except ModuleNotFoundError:
            return None


def _config_path():
    env = os.environ.get("GENEALOGY_SITE_CONFIG")
    if env:
        p = Path(env).expanduser()
        if not p.is_file():
            raise FileNotFoundError("GENEALOGY_SITE_CONFIG does not exist: %s" % p)
        return p
    vault_env = os.environ.get("GENEALOGY_VAULT_DIR")
    if vault_env:
        # Explicit vault: only that vault's own config may apply, never a config
        # found by walking up from this checkout (which would validate a fixture
        # vault against the real workspace's focal list, branches, and tags).
        vault = Path(vault_env).expanduser()
        for rel in _VAULT_LOCAL_CONFIG_NAMES:
            cand = (vault / rel).resolve()
            if cand.is_file():
                return cand
        return None
    callers, own = _search_starts()
    # `site/instance/` is this checkout's own local default, so it only counts when
    # walking up from this file: reached from a caller's directory (through its
    # `.toolkit` link) it would hand every vault the same config.
    workspace_names = [n for n in _CONFIG_NAMES if not n.startswith("site/instance/")]
    for starts, names in ((callers, workspace_names), (own, _CONFIG_NAMES)):
        for start in starts:
            for parent in (start, *start.parents):
                for rel in names:
                    cand = parent / rel
                    if cand.is_file():
                        return cand
    return None


def _search_starts():
    """Where to walk up from when looking for a workspace's config, as (the
    caller's directories, this file's): the agent's project directory and the
    working directory, then this file. The caller comes first so that one toolkit
    checkout can serve several vaults (each linking it in as
    `.toolkit`) and still land on the vault it was run from; walking
    up from this file alone would follow the link to the one real checkout and
    find the same vault for all of them."""
    callers = []
    proj = os.environ.get("CLAUDE_PROJECT_DIR")
    if proj:
        callers.append(Path(proj).expanduser())
    cwd = Path.cwd()
    # The shell's $PWD keeps a symlink that `cd` came in through; getcwd() doesn't.
    pwd = os.environ.get("PWD")
    try:
        if pwd and os.path.samefile(pwd, cwd):
            cwd = Path(pwd)
    except OSError:
        pass
    callers.append(cwd)
    here = Path(__file__)
    return callers, [here.absolute().parent, here.resolve().parent]


def _read_vault_path_no_parser(p):
    """Minimal [vault].path extraction for Pythons without a TOML parser."""
    section = None
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        m = re.match(r"^\[([^\]]+)\]$", line)
        if m:
            section = m.group(1).strip()
            continue
        if section == "vault":
            m = re.match(r"""^path\s*=\s*(['"])(.*?)\1""", line)
            if m:
                return m.group(2)
    return None


_CONFIG_CACHE = None  # (path, data) once loaded


def _config_data():
    """Parsed config dict + its path, or ({}, path-or-None) when unparseable-by-choice.

    Cached. Without a TOML parser the dict is {} except for [vault].path, which is
    recovered by regex so vault resolution still works on a bare Python 3.9."""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE
    loader = _toml_loader()
    p = _config_path()
    if p is None:
        _CONFIG_CACHE = ({}, None)
        return _CONFIG_CACHE
    if loader is None:
        raw = _read_vault_path_no_parser(p)
        _CONFIG_CACHE = ({"vault": {"path": raw}} if raw else {}, p)
        return _CONFIG_CACHE
    try:
        with p.open("rb") as fh:
            _CONFIG_CACHE = (loader.load(fh), p)
    except Exception as e:
        raise SystemExit("site config parse error in %s: %s" % (p, e))
    return _CONFIG_CACHE


def _vault_from_config():
    data, p = _config_data()
    raw = (data.get("vault") or {}).get("path")
    if not raw:
        return None
    vp = Path(raw).expanduser()
    if not vp.is_absolute():
        vp = (p.parent / vp).resolve()
    return vp


def _structure():
    return _config_data()[0].get("structure") or {}


def sides():
    """Allowed side names, in order (from [structure].side_order)."""
    return list(_structure().get("side_order", []))


def branches():
    """Allowed branch names, in order (from [structure].branch_order)."""
    return list(_structure().get("branch_order", []))


def branch_to_side():
    """Mapping of branch -> side (from [structure].branch_to_side)."""
    return dict(_structure().get("branch_to_side", {}))


# Built-in default catalog — mirrors site/config.py DEFAULT_TAGS. Only used as a
# fallback for config-free fixture vaults / bare Python 3.9; the real vault config
# defines the authoritative [[tags]] array that both the site and this read.
_DEFAULT_TAG_SLUGS = [
    "rev_war", "war_1812", "civil_war", "spanish_american_war", "wwi", "wwii",
    "military", "died_in_service", "political", "local_office", "clergy", "founder",
    "gentry", "physician", "centenarian",
]


def attributes_tag_slugs():
    """Allowed `attributes:` tag slugs, from the site config's [[tags]] array.

    Falls back to the built-in default catalog when no [[tags]] is configured or no
    TOML parser is available."""
    tags = _config_data()[0].get("tags") or []
    slugs = [str(t.get("slug")) for t in tags if isinstance(t, dict) and t.get("slug")]
    return slugs or list(_DEFAULT_TAG_SLUGS)


# Built-in default catalog for source notes' `ids:` keys (guidance/conventions.md,
# vault-templates/source.md). Only used as a fallback for config-free fixture
# vaults / bare Python 3.9; a real vault config can extend this via a `[source]`
# id_keys list, the same override pattern as `attributes_tag_slugs()`.
_DEFAULT_ID_KEYS = [
    "fs_ark", "fs_pid", "findagrave", "newspapers_com", "arkivdigital", "geni",
    "ancestry", "gameo", "billiongraves", "wikitree",
]
# fs_ark vs fs_pid: an ark (`1:1:XXXX-XXX`) identifies a RECORD in a FamilySearch
# historical collection; a pid (`XXXX-XXX`) identifies a PERSON in the community
# Family Tree. Different namespaces, so a note citing a tree profile gets fs_pid.


def source_id_keys():
    """Allowed keys under a source note's `ids:` mapping, from the site config's
    id-key catalog ([source].id_keys). Falls back to the built-in default catalog
    when none is configured or no TOML parser is available."""
    keys = (_config_data()[0].get("source") or {}).get("id_keys") or []
    slugs = [str(k) for k in keys]
    return slugs or list(_DEFAULT_ID_KEYS)


def extra_guards():
    """Absolute paths of the vault's own guards, from the site config's
    [guards].extra (paths relative to the config). [] when there are none."""
    data, p = _config_data()
    extra = (data.get("guards") or {}).get("extra") or []
    if p is None:
        return []
    out = []
    for g in extra:
        gp = Path(str(g)).expanduser()
        gp = gp if gp.is_absolute() else (p.parent / gp)
        out.append(str(gp.resolve()) if gp.exists() else str(gp))
    return out


def find_vault():
    """Return the vault directory, or raise FileNotFoundError if it can't be found."""
    env = os.environ.get("GENEALOGY_VAULT_DIR")
    if env:
        p = Path(env).expanduser()
        if not p.is_dir():
            raise FileNotFoundError("GENEALOGY_VAULT_DIR does not exist: %s" % p)
        return p

    p = _vault_from_config()
    if p is not None:
        if not p.is_dir():
            raise FileNotFoundError("[vault].path in the site config does not exist: %s" % p)
        return p

    raise FileNotFoundError(
        "Could not locate the vault. Set $GENEALOGY_VAULT_DIR or $GENEALOGY_SITE_CONFIG, "
        "or run from inside a vault with a .private/local-config/site_config.toml."
    )


def focal_config():
    """[people].focal from the site config; [] when absent or no TOML parser."""
    return [str(s) for s in ((_config_data()[0].get("people") or {}).get("focal") or [])]


def excluded_config():
    """[people].excluded from the site config; [] when absent or no TOML parser.

    These slugs get no public page at all (the living focal family). Guards that
    reason about what the public site shows use this to treat an excluded person as
    legitimately absent — e.g. a deceased parent's prose ## Children list omits an
    excluded child on purpose, because the web render would otherwise print the name."""
    return [str(s) for s in ((_config_data()[0].get("people") or {}).get("excluded") or [])]


def birth_year_cutoff():
    """[privacy].birth_year_cutoff from the site config (default 1940).

    Mirrors site/config.py PRIVACY_BIRTH_CUTOFF so guards that reason about what the
    public site redacts use the same threshold the render path does."""
    try:
        return int((_config_data()[0].get("privacy") or {}).get("birth_year_cutoff", 1940))
    except (TypeError, ValueError):
        return 1940


def is_private(fm):
    """True when the site would REDACT this person: `life_status: living`, or born after
    the configured cutoff with no recorded death. Mirrors site/vault.py `_is_private`.

    Accepts either raw frontmatter TEXT or an already-parsed MAPPING, since guards
    differ in how they read a file. Note this is redaction (name shown, detail withheld),
    not the removal that `excluded_config()` slugs get — separate privacy levels."""
    get = (lambda k: fm.get(k)) if hasattr(fm, "get") else (lambda k: scalar(fm, k))
    if str(get("life_status") or "").lower() == "living":
        return True
    if not get("died"):
        m = re.search(r"\b(\d{4})\b", str(get("born") or ""))
        if m and int(m.group(1)) > birth_year_cutoff():
            return True
    return False


def _merge(base, over):
    """`over` on top of `base`: tables merge key by key, anything else replaces
    (the same rule as site/config.py)."""
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def trees():
    """Every tree this vault publishes, as (name, config): the main site config, then
    each variant beside it (`site_config.<name>.toml`), with its `base` applied. A
    tree's name is the variant's file suffix, else "main".
    [] without a config or a TOML parser."""
    data, p = _config_data()
    loader = _toml_loader()
    if p is None or loader is None:
        return []
    out = [("main", data)]
    for v in sorted(p.parent.glob("site_config.*.toml")):
        if v.resolve() == p.resolve():
            continue
        with v.open("rb") as fh:
            raw = loader.load(fh)
        base = raw.pop("base", None)
        if base:
            bp = (v.parent / base).resolve()
            with bp.open("rb") as fh:
                raw = _merge(loader.load(fh), raw)
        out.append((v.name[len("site_config."):-len(".toml")], raw))
    return out


def tree_configs():
    """Every tree's config in this vault, as trees() orders them."""
    return [cfg for _, cfg in trees()]


def focal_slugs():
    """Focal people of every tree the vault publishes, the roots that research
    ordering counts generations from. Each tree's own [people].focal is what its
    site counts from (site/lineage.py)."""
    seen = []
    for cfg in tree_configs():
        for s in (cfg.get("people") or {}).get("focal") or []:
            if str(s) not in seen:
                seen.append(str(s))
    return seen


def parent_map():
    """slug -> (father, mother) for every person file, links resolved exactly (a
    link to no person file counts as missing). The input site/lineage.py takes."""
    files = {}
    for f in PEOPLE.rglob("*.md"):
        files[f.stem] = f
    out = {}
    for stem, f in files.items():
        fm, _ = split_frontmatter(read_md(f))
        if fm is None or scalar(fm, "type") != "person":
            continue
        pair = []
        for key in ("father", "mother"):
            links = wikilinks(scalar(fm, key) or "")
            pair.append(links[0] if links and links[0] in files else None)
        out[stem] = tuple(pair)
    return {s: (f if f in out else None, m if m in out else None) for s, (f, m) in out.items()}


def branch_map():
    """slug -> `branch:` for every person file ("" when unset), for telling which
    people a tree limited to some branches ([people].branches) includes."""
    out = {}
    for f in PEOPLE.rglob("*.md"):
        fm, _ = split_frontmatter(read_md(f))
        if fm is not None and scalar(fm, "type") == "person":
            out[f.stem] = (scalar(fm, "branch") or "").strip()
    return out


# --------------------------------------------------------------------------
# Shared parsing helpers. The guards historically each carried private copies
# of these; the copies drifted (comment handling, escaped pipes, error modes)
# and the drift caused real false results. One definition each, matching how
# the site parses the same constructs (site/vault.py), lives here instead.
# --------------------------------------------------------------------------

# Matches the site's _WIKILINK: aliased ([[Stem|Display]]) and escaped-pipe
# ([[Stem\|Display]]) forms both yield the bare stem.
WIKILINK = re.compile(r"\[\[([^\]|\\]+?)(?:\\?\|[^\]]+)?\]\]")

_FM_SPLIT = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.S)


def read_md(path):
    """Read a vault markdown file as UTF-8, replacing (not raising on) bad bytes,
    so one stray pasted byte can't crash a guard mid-sweep."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def split_frontmatter(text):
    """(frontmatter_text, body) — or (None, full_text) when there is no
    leading `---` frontmatter block."""
    m = _FM_SPLIT.match(text)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def scalar(fm, key):
    """Value of a top-level `key:` line in raw frontmatter text.

    Surrounding quotes are stripped; on unquoted values an inline ` # comment`
    is removed (the person template itself uses inline comments). Returns None
    when the key is absent, "" when it is blank."""
    m = re.search(r"^%s:[ \t]*(.*)$" % re.escape(key), fm or "", re.MULTILINE)
    if not m:
        return None
    v = m.group(1).strip()
    if "#" in v and not (len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]):
        v = v.split("#", 1)[0].strip()   # `"person" # note` and `person # note`
    if len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]:
        v = v[1:-1]
    return v


def wikilinks(text):
    """All wikilink target stems in text, in order."""
    return [w.strip() for w in WIKILINK.findall(text or "")]


# Regions a guard reading PROSE must not look inside. Shared because the
# citation-placement guards (parens, spacing, narrative) must agree exactly on
# what counts as prose: three private copies of this drifting apart is how one
# guard quietly stops masking code fences and starts failing on an example.
_MASKED_BLOCKS = (r"```.*?```", r"`[^`\n]*`", r"<!--.*?-->")


def prose_masked_spans(text):
    """Character ranges in `text` that are not prose, as (start, end) pairs.

    Frontmatter, fenced blocks, code spans, HTML comments, and any line starting
    with `|`. Table rows are excluded because their cells reach the reader by a
    different path (site/vault.py folds the Source column into the value), and
    comments because they carry editor guidance that cites by way of example."""
    spans = []
    if text.startswith("---\n"):
        end = text.find("\n---", 3)
        if end != -1:
            spans.append((0, end + 4))
    for rx in _MASKED_BLOCKS:
        for m in re.finditer(rx, text, re.S):
            spans.append((m.start(), m.end()))
    pos = 0
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("|"):
            spans.append((pos, pos + len(line)))
        pos += len(line)
    return spans


def in_masked_span(spans, pos):
    """True when `pos` falls inside any masked span."""
    return any(a <= pos < b for a, b in spans)


# A whole `[[...]]` (any inner text, including a raw `|` alias). Used to shield
# wikilinks from pipe-splitting a markdown table row: an aliased link written the
# Obsidian way, `[[stem|label]]`, carries a `|` that is NOT a cell boundary.
_ANY_WIKILINK = re.compile(r"\[\[[^\]]*\]\]")


def split_table_row(line):
    """Cells of a markdown table row, with wikilinks kept whole.

    A markdown table splits on `|`, but an aliased wikilink `[[stem|label]]`
    contains a `|` that is not a column boundary. The published site never sees
    this (``_wikify`` rewrites wikilinks to markdown links before the table is
    parsed), but Obsidian's editor and any raw-text guard do, so both must agree
    on where the real boundaries are. This shields `[[...]]` spans, splits on the
    remaining unescaped `|`, then unescapes `\\|`. Returns the inner cells with
    outer pipes stripped; a line that is not a table row yields a single cell."""
    shielded = []

    def _stash(m):
        shielded.append(m.group(0))
        return "\0%d\0" % (len(shielded) - 1)

    masked = _ANY_WIKILINK.sub(_stash, line.strip())
    parts = re.split(r"(?<!\\)\|", masked.strip("|"))
    out = []
    for p in parts:
        p = re.sub(r"\0(\d+)\0", lambda m: shielded[int(m.group(1))], p)
        out.append(p.replace("\\|", "|").strip())
    return out


def unescaped_table_pipes(line):
    """True when a markdown table row carries a wikilink with an UNescaped `|`
    inside it (`[[stem|label]]` rather than `[[stem\\|label]]`). Such a pipe
    silently splits the cell in Obsidian's table view. Returns False for lines
    that are not table rows and for links already written `[[stem\\|label]]`."""
    if not line.lstrip().startswith("|"):
        return False
    return any("|" in m and "\\|" not in m
               for m in _ANY_WIKILINK.findall(line))


_TOP_KEY = re.compile(r"^([A-Za-z0-9_]+):", re.MULTILINE)


def top_level_keys(fm):
    """Every top-level (non-indented) frontmatter key, in file order — the keys a
    closed-schema guard (e.g. validate_sources.py) checks against its allowed set.
    Indented keys under a block mapping/list (`ids:`'s sub-keys, `people:`'s `-`
    items) never match, since `^` anchors immediately before the key name."""
    return _TOP_KEY.findall(fm or "")


def block_mapping(fm, key):
    """Nested key: value pairs under a block-mapping frontmatter field, Obsidian
    Properties style:
        ids:
          fs_ark: "1:1:XXXX-XXX"
          findagrave: "12345678"
    {} when the field is absent or not written as a block mapping. Values are
    unquoted/comment-stripped like scalar()."""
    m = re.search(
        r"^%s:[ \t]*\n((?:[ \t]+[A-Za-z0-9_]+:[ \t]*.*\n?)+)" % re.escape(key),
        fm or "", re.MULTILINE,
    )
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^[ \t]+([A-Za-z0-9_]+):[ \t]*(.*)$", line)
        if not mm:
            continue
        k, v = mm.group(1), mm.group(2).strip()
        if "#" in v and not (len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]):
            v = v.split("#", 1)[0].strip()
        if len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]:
            v = v[1:-1]
        out[k] = v
    return out


_GRADE_BODY_HEADING = re.compile(r"^##\s*(Transcription|Description)\b", re.MULTILINE)


def source_grade(fm, body):
    """A source note's derived grade (never stored — a stored grade would drift):
      A - kept binary (`file:` present)
      B - no binary, but a `## Transcription` / `## Description` body section
      C - stub: frontmatter only
    Mirrors the site's derivation and vault-templates/source.md."""
    if (scalar(fm, "file") or "").strip():
        return "A"
    if _GRADE_BODY_HEADING.search(body or ""):
        return "B"
    return "C"


def field_links(fm, key):
    """Wikilink stems in a frontmatter field, whether the field is written on one
    line (`person: "[[A]], [[B]]"`) or as the `- item` block list Obsidian's
    Properties editor produces:
        person:
          - "[[A]]"
          - "[[B]]"
    """
    v = scalar(fm, key)
    if v:
        return wikilinks(v)
    m = re.search(
        r"^%s:[ \t]*\n((?:[ \t]+-[ \t]*.*\n?)+)" % re.escape(key),
        fm or "", re.MULTILINE,
    )
    if m:
        return wikilinks(m.group(1))
    return []


VAULT = find_vault()
PEOPLE = VAULT / "People"
SOURCE_NOTES = VAULT / "Source_Notes"
SOURCE_FILES = VAULT / "Source_Files"
