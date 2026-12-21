"""The place taxonomy behind `region:` frontmatter: which place names are keys, which
old or variant names stand for them, and the geographic order that sorts them and
sets their badge colors everywhere on the site.

The keys themselves are in places.tsv beside this file: every continent and country,
plus the states and provinces of the USA and Canada. A tag names where the place is
on today's map.

Deliberately dependency-free: the website (vault.py), the vault guards
(scripts/validate_regions.py) and the GEDCOM importer all import it, and the guards
must not drag in the Flask stack.

A vault adds its own aliases in its site config ([regions], see extend()): a town,
variant spelling or old name that lies inside one key. The badge keeps the text as
written; color, filtering and grouping use the key. A place missing from places.tsv
is a toolkit change, so every tree keeps the same keys.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Place:
    key: str
    kind: str          # continent | country | subdivision | area
    continent: str
    country: str       # the key's own country ("" for a continent)
    lat: float
    lon: float


# Continents in display order. The New World ones come first and hold the places
# an Old World → New World crossing ends in (is_immigrant_chain).
CONTINENTS = ["North America", "South America", "Oceania", "Europe", "Africa", "Asia"]
NEW_WORLD = {"North America", "South America", "Oceania"}
# Sort axis per continent: north → south where a continent runs that way, else
# west → east.
_NORTH_SOUTH = {"North America", "South America", "Africa"}


def _load() -> dict[str, Place]:
    rows = []
    for line in (Path(__file__).with_name("places.tsv")).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            rows.append(line.split("\t"))
    parent = {r[0]: (r[1], r[2] if len(r) > 2 else "") for r in rows}
    places: dict[str, Place] = {}
    for r in rows:
        key, kind = r[0], r[1]
        if kind == "continent":
            places[key] = Place(key, kind, key, "", 0.0, 0.0)
            continue
        country = key if kind == "country" else r[2]
        continent = parent[country][1]
        if continent not in CONTINENTS:
            raise ValueError(f"places.tsv: {key!r} has no known continent")
        places[key] = Place(key, kind, continent, country, float(r[3]), float(r[4]))
    return places


PLACES: dict[str, Place] = _load()
# Countries whose states or provinces are keys: their places group under the
# country (the USA, Canada) rather than the continent.
SUBDIVIDED = {p.country for p in PLACES.values() if p.kind in ("subdivision", "area")}

# Old names and other spellings, each mapped to the one key it lies inside. Only a
# name that sits wholly inside one of today's places belongs here: Prussia, Pomerania,
# Galicia, Silesia and the empires were split between countries, so they have no
# alias and a tag must name the modern place.
REGION_ALIASES = {
    # North America
    "New Netherland (NY)": "NY",
    "New Amsterdam": "NY",
    "Plymouth Colony": "MA",
    "District of Maine": "ME",
    "Indian Territory": "OK",
    "Oklahoma Territory": "OK",
    "Lower Canada": "QC",
    "Canada East": "QC",
    "Upper Canada": "ON",
    "Canada West": "ON",
    "Newfoundland": "NL",
    "United States": "USA",
    # Europe: regions and old states inside one of today's countries
    "Great Britain": "United Kingdom",
    "Bohemia": "Czech Republic",
    "Moravia": "Czech Republic",
    "Alsace": "France",
    "Alsace-Lorraine": "France",
    "Alsace/Baden": "France",   # either-or, resolved to the better-documented side
    "Lorraine": "France",
    "Brittany": "France",
    "Normandy": "France",
    "Picardy": "France",
    "Baden": "Germany",
    "Bavaria": "Germany",
    "Franconia": "Germany",
    "Hanover": "Germany",
    "Hesse": "Germany",
    "Holstein": "Germany",
    "Mecklenburg": "Germany",
    "Palatinate": "Germany",
    "Rhineland": "Germany",
    "Saxony": "Germany",
    "Westphalia": "Germany",
    "Württemberg": "Germany",
    "Posen": "Poland",
    "West Prussia": "Poland",
    "Farther Pomerania": "Poland",
    "Congress Poland": "Poland",
    "Russian Poland": "Poland",
    "Courland": "Latvia",
    "Transylvania": "Romania",
    "Holland": "Netherlands",
    # Country names in their own (or a neighbour's) language, as French- and
    # German-language GEDCOM exports write them, and former names.
    "Czechia": "Czech Republic",
    "Allemagne": "Germany",
    "Deutschland": "Germany",
    "Frankreich": "France",
    "Suisse": "Switzerland",
    "Schweiz": "Switzerland",
    "Svizzera": "Switzerland",
    "Italia": "Italy",
    "España": "Spain",
    "Nederland": "Netherlands",
    "Pays-Bas": "Netherlands",
    "Belgique": "Belgium",
    "België": "Belgium",
    "Österreich": "Austria",
    "Autriche": "Austria",
    "Polska": "Poland",
    "Pologne": "Poland",
    "Danmark": "Denmark",
    "Norge": "Norway",
    "Sverige": "Sweden",
    "Angleterre": "England",
    "Irlande": "Ireland",
    "Éire": "Ireland",
    "Écosse": "Scotland",
    "Côte d'Ivoire": "Ivory Coast",
    "Timor-Leste": "East Timor",
    "Swaziland": "Eswatini",
    "Burma": "Myanmar",
    "Ceylon": "Sri Lanka",
    "Persia": "Iran",
    "Siam": "Thailand",
    "Formosa": "Taiwan",
}


def _check_aliases(aliases: dict[str, str], where: str) -> None:
    for name, key in aliases.items():
        if key not in PLACES:
            raise ValueError(f"{where}: alias {name!r} points at {key!r}, which is not a key in places.tsv")
        if name in PLACES:
            raise ValueError(f"{where}: alias {name!r} is already a key in places.tsv")


_check_aliases(REGION_ALIASES, "regions.py")


def extend(table: dict | None) -> None:
    """Add a site config's [regions] table (its `aliases`) to the aliases above."""
    table = table or {}
    if "places" in table:
        raise ValueError(
            "site config [regions]: `places` is gone; every country is a key now "
            "(site/places.tsv). Tag the modern place, or map a name to one with `aliases`.")
    aliases = {str(k): str(v) for k, v in (table.get("aliases") or {}).items()}
    _check_aliases(aliases, "site config [regions] aliases")
    REGION_ALIASES.update(aliases)


def resolve(name: str) -> str:
    """A tag segment's key: the alias target, or the name itself."""
    name = name.strip()
    return REGION_ALIASES.get(name, name)


def is_known(name: str) -> bool:
    """True when a tag segment is a key or an alias of one."""
    return resolve(name) in PLACES


def is_new_world(key: str) -> bool:
    p = PLACES.get(key)
    return bool(p and p.continent in NEW_WORLD)


def group_label(key: str) -> str:
    """The heading a key files under: its country where states or provinces are keys
    (USA, Canada), else its continent; "Other" for an unknown name."""
    p = PLACES.get(key)
    if not p:
        return "Other"
    return p.country if p.country in SUBDIVIDED else p.continent


def homeland(key: str) -> str:
    """A key's country, for grouping by homeland: a state or province gives its
    country, anything else (a country, a continent) itself."""
    p = PLACES.get(key)
    return p.country if p and p.kind in ("subdivision", "area") else key


def _axis(p: Place) -> float:
    return -p.lat if p.continent in _NORTH_SOUTH else p.lon


def sort_key(key: str) -> tuple:
    """Geographic order: continent, then within it the countries with states or
    provinces (each followed by its own), then the other countries, the continent
    itself last. Unknown names sort after everything, alphabetically."""
    p = PLACES.get(key)
    if not p:
        return (len(CONTINENTS), 0, 0.0, 0, 0.0, key)
    rank = CONTINENTS.index(p.continent)
    if p.kind == "continent":
        return (rank, 2, 0.0, 0, 0.0, key)
    country = PLACES[p.country]
    return (rank, 0 if p.country in SUBDIVIDED else 1, _axis(country),
            0 if p.kind == "country" else 1, _axis(p), key)


def ordered(keys) -> list[str]:
    return sorted(set(keys), key=sort_key)


# Named groups of keys, for things that concern a whole area rather than one place:
# the world-history context (history.toml) tags an event with a group or a key, and
# an event shows for anyone whose region chain touches it. "World" is implicit: it
# matches everyone. Every continent, and every country with states or provinces, is
# a group of its places (itself included); a few historical areas are added by hand.
REGION_GROUPS: dict[str, list[str]] = {}
for _p in PLACES.values():
    REGION_GROUPS.setdefault(_p.continent, []).append(_p.key)
    if _p.country in SUBDIVIDED:
        REGION_GROUPS.setdefault(_p.country, []).append(_p.key)
REGION_GROUPS.update({
    "New England": ["New England", "ME", "VT", "NH", "MA", "RI", "CT"],
    "Scandinavia": ["Iceland", "Denmark", "Norway", "Sweden", "Finland", "Faroe Islands"],
    "British Isles": ["Ireland", "Northern Ireland", "Wales", "Scotland", "England",
                      "United Kingdom", "Isle of Man", "Jersey", "Guernsey"],
})
for _name, _keys in REGION_GROUPS.items():
    for _k in _keys:
        if _k not in PLACES:
            raise ValueError(f"regions.py: group {_name!r} names {_k!r}, which is not a key")
