#!/usr/bin/env python3
"""Freeze the family-history site to a static folder for a static host.

Run it from the vault, with the venv's Python:
    ~/.venvs/genealogy-site/bin/python .toolkit/site/freeze.py

It writes to <vault>/.build/site/ (a variant tree's to .build/<variant>/), or to
$GENEALOGY_FREEZE_DIR. The output is plain HTML and images. Links are root-relative
and extensionless (/person/Jane_Smith is person/Jane_Smith.html), so serve it at the
root of a domain or subdomain, on a host that serves a page's .html for its clean
address: Netlify, Cloudflare Pages, GitHub Pages and most web servers do. The local
site (view_tree.py) shows the same pages, so preview there.

The freeze only emits pages and binaries that the PUBLIC site references:
  - person/panel pages come from vault._people_data(), which has EXCLUDED_SLUGS removed;
  - source pages and `/src/` image binaries come from vault._notes_by_stem, which
    _build_sources_index() has already stripped of living/private notes
    (vault._source_note_hidden).
So the deployable artifact physically cannot contain the excluded living people, redacted
detail, or private image binaries — nothing private is generated to begin with.
"""
import os
from pathlib import Path

from flask import render_template
from flask_frozen import Freezer

from app import app
import config
import vault

# $GENEALOGY_FREEZE_DIR sends the output elsewhere; the default is the vault's
# .build/<tree>/, so trees sharing one toolkit never write over each other.
_TREE = Path(config._CONFIG_PATH).stem.removeprefix("site_config").lstrip(".") or "site"
BUILD_DIR = Path(os.environ.get("GENEALOGY_FREEZE_DIR")
                 or Path(config.VAULT_DIR) / ".build" / _TREE).expanduser().resolve()

# Frozen-Flask warns about every extensionless page and every route nothing links
# to; both are expected here (pages get their .html after the freeze).
import warnings  # noqa: E402
import flask_frozen  # noqa: E402
for _w in ("MimetypeMismatchWarning", "MissingURLGeneratorWarning"):
    if hasattr(flask_frozen, _w):
        warnings.filterwarnings("ignore", category=getattr(flask_frozen, _w))

# FROZEN hides server-only UI (the /reload button) in the templates.
app.config["FROZEN"] = True
app.config["FREEZER_DESTINATION"] = str(BUILD_DIR)
app.config["FREEZER_REMOVE_EXTRA_FILES"] = True
# The legacy /person/<side>/<surname>/<slug> route is a 301 to the slug form and is not
# linked anywhere; skip it rather than freezing a redirect.
app.config["FREEZER_REDIRECT_POLICY"] = "ignore"

freezer = Freezer(app)


def _public_slugs():
    # Public map: EXCLUDED_SLUGS already dropped (vault.py:375).
    return vault._people_data().keys()


def _public_notes():
    # _notes_by_stem is built with _source_note_hidden() filtering applied,
    # so private/living notes never appear here.
    vault._ensure_sources_index()
    return (vault._notes_by_stem or {}).values()


def _public_topics():
    # _topics_by_stem is built with _topic_note_hidden() filtering applied, so
    # private/living topic notes never appear here. A topic note's referenced
    # source images already ship via serve_source (every public source note),
    # so no extra binary generator is needed.
    vault._ensure_topic_index()
    return (vault._topics_by_stem or {}).values()


@freezer.register_generator
def person_page():
    for slug in _public_slugs():
        yield {"slug": slug}


@freezer.register_generator
def person_panel():
    # JS-fetched (`fetch('/panel/'+slug)`), so the HTML crawler never finds these.
    for slug in _public_slugs():
        yield {"slug": slug}


@freezer.register_generator
def source_page():
    for note in _public_notes():
        # note_url is "/source/" + relpath (no .md suffix); strip the prefix.
        yield {"relpath": note["note_url"][len("/source/"):]}


@freezer.register_generator
def explore_hub():
    # Landing page for the Explore nav group (Names / Days / Timeline).
    yield {}


@freezer.register_generator
def library():
    # Landing page for the Library nav group; the sub-pages are top-level URLs.
    yield {}


@freezer.register_generator
def help_page():
    yield {}


@freezer.register_generator
def download_page():
    yield {}


@freezer.register_generator
def sources_index():
    yield {}


@freezer.register_generator
def context_index():
    yield {}


@freezer.register_generator
def questions_index():
    yield {}


@freezer.register_generator
def generations_page():
    yield {}


@freezer.register_generator
def attributes_page():
    # Only freeze the page when someone is tagged (matches the hidden nav link).
    if vault.attributes_count():
        yield {}


@freezer.register_generator
def regions_page():
    # Only freeze the page when someone carries a region (matches the hidden nav link).
    if vault.region_count():
        yield {}


@freezer.register_generator
def note_page():
    for note in _public_topics():
        # note_url is "/note/" + relpath (no .md suffix); strip the prefix.
        yield {"relpath": note["note_url"][len("/note/"):]}


@freezer.register_generator
def search_index():
    # The client-side full-text index. Its real `.json` suffix is preserved by
    # _add_html_extension() (which only renames extensionless files), so it lands at
    # build/search-index.json and fetches with the right content-type. The index is
    # built off the same public maps used here, so no private body text ships.
    yield {}


@freezer.register_generator
def lineage_index():
    # The focal-person filter's slug -> parents map (static/focal-filter.js). Like
    # search-index.json, its real `.json` suffix survives _add_html_extension(), and
    # it is built off the public map only, so excluded people never ship.
    yield {}


@freezer.register_generator
def family_tree_md():
    # The text exports for AI assistants (export.py). Real `.md` suffixes, so
    # _add_html_extension() leaves them alone; built off the public maps only.
    yield {}


@freezer.register_generator
def family_history_md():
    yield {}


@freezer.register_generator
def family_tree_ged():
    # The GEDCOM export (gedcom.py); its real `.ged` suffix survives the build too.
    yield {}


@freezer.register_generator
def serve_favicon():
    # Every icon at /favicon/<name>: the drawn monogram set plus any of the vault's
    # own (branding/favicon/), or, with a theme icon, only the theme's files, which
    # are all base.html links then. Real extensions, so _add_html_extension() leaves
    # them alone.
    from app import BRANDING_FAVICON_ROOT, theme_icons
    import icons
    if theme_icons():
        names = set(theme_icons())
    else:
        names = set(icons.NAMES)
        if BRANDING_FAVICON_ROOT.is_dir():
            names |= {f.name for f in BRANDING_FAVICON_ROOT.iterdir() if f.is_file()}
    for name in sorted(names):
        yield {"filename": name}


@freezer.register_generator
def serve_branding():
    # Vault-supplied branding images, emitted only when the vault actually ships some.
    from app import BRANDING_ROOT
    if not BRANDING_ROOT.is_dir():
        return
    for f in BRANDING_ROOT.iterdir():
        if f.is_file():
            yield {"filename": f.name}


@freezer.register_generator
def serve_extension():
    # Each extension's static files, at /ext/<name>/<file> (config.EXTENSIONS).
    for name, folder in config.EXTENSIONS:
        root = folder / "static"
        if root.is_dir():
            for f in sorted(root.rglob("*")):
                if f.is_file() and not f.name.startswith("."):
                    yield {"name": name, "filename": f.relative_to(root).as_posix()}


@freezer.register_generator
def serve_theme():
    # The theme's logo, when it has one.
    from app import theme_logo
    if theme_logo():
        yield {"filename": theme_logo()}
    # And its web fonts, when it has them.
    from app import theme_fonts
    for name in theme_fonts():
        yield {"filename": name}


@freezer.register_generator
def site_webmanifest():
    # The manifest is rendered from config (not a static file), so emit it explicitly.
    # Its .webmanifest suffix keeps _add_html_extension() from touching it.
    yield {}


@freezer.register_generator
def serve_source():
    # Only emit binaries actually referenced by a non-hidden source note — the
    # `file:` hero plus supplementary body embeds (both blank for file_private
    # notes). Walking Source_Files/ on disk instead would leak private images
    # that no public page links.
    seen = set()
    for note in _public_notes():
        urls = [note.get("src_url", "")]
        urls += ["/src/" + p[len("Source_Files/"):]
                 for p in note.get("embed_files", [])]
        for url in urls:
            if url.startswith("/src/"):
                filename = url[len("/src/"):]
                if filename not in seen:
                    seen.add(filename)
                    yield {"filename": filename}


@freezer.register_generator
def serve_thumb():
    # Tree-row avatars: one small square per public person who has an image.
    for name in vault.avatar_thumb_names():
        yield {"name": name}


def _add_html_extension():
    """Rename extensionless HTML pages to `*.html`.

    Our routes are extensionless (`/person/<slug>`, `/panel/<slug>`, `/source/...`,
    `/names`), so Frozen-Flask writes extensionless files. Most static hosts would serve
    those as application/octet-stream (a download), not rendered HTML. They serve
    `foo.html` at the clean URL `/foo` with a 200, so the bare `<a href>` links and the
    `fetch('/panel/'+slug)` call resolve correctly once the pages carry `.html`.
    Binaries under src/ and assets under static/ already have real extensions and are
    skipped by the suffix check.
    """
    # Everything outside src/ (image binaries) and static/ (css/js, real extensions) is
    # an HTML page or panel fragment. Panel fragments don't start with <!doctype>, so
    # rename by location rather than by sniffing content.
    skip_roots = {BUILD_DIR / "src", BUILD_DIR / "static"}
    renamed = 0
    for f in BUILD_DIR.rglob("*"):
        if not f.is_file() or f.suffix:
            continue
        if any(root in f.parents for root in skip_roots):
            continue
        f.rename(f.with_suffix(".html"))
        renamed += 1
    return renamed


def _write_noindex():
    """Keep the public site out of search engines.

    The site is intentionally unlisted: family-history detail of (deceased) relatives
    that we don't want surfaced by Google. `X-Robots-Tag: noindex` on every response is
    the reliable de-indexing signal; robots.txt also asks crawlers not to fetch at all.
    Written after freeze() because FREEZER_REMOVE_EXTRA_FILES would otherwise delete
    files the freezer didn't generate.
    """
    (BUILD_DIR / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (BUILD_DIR / "_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow\n", encoding="utf-8")


def _write_404():
    """Answer missing paths with a real 404 instead of the home page.

    A static host with no 404 page falls back to index.html *with a 200*, so a URL the
    build doesn't contain renders the home page at the address you asked for — and a
    mistyped link, an unpublished person, and a stale deploy all look identical to
    "the site ignored my click". Asset paths are case-sensitive too, so
    /person/jordan_example misses /person/Jordan_Example.html and lands on the home
    page rather than saying so.

    Shipping a 404.html makes the host return an honest 404, which also restores the
    `r.ok` check in the panel fetch (static/panel.js) — under the fallback that check
    could never fail, and a missing panel injected the whole home page into the side
    panel. Written after freeze() for the same reason as robots.txt above.
    """
    with app.test_request_context("/404"):
        html = render_template("404.html")
    (BUILD_DIR / "404.html").write_text(html, encoding="utf-8")


def _write_redirects():
    """Let a topic note's bare stem resolve to its real, folder-qualified URL.

    Topic notes are addressed by vault path (/note/Hypotheses/<Stem>), but the vault
    references them as Obsidian wikilinks — [[<Stem>]], no folder — so a URL built by
    hand from a note's own text lands one segment short. Stems are globally unique
    across People/Source_Notes/Context/Hypotheses (scripts/validate_stems.py), so the
    bare form is unambiguous and safe to redirect rather than 404.

    Source notes are deliberately excluded: a vault can hold thousands, past the
    redirect caps static hosts set, and nothing addresses them by bare stem the way
    wikilinks do.
    Written after freeze() for the same reason as robots.txt above.
    """
    lines = []
    for note in _public_topics():
        relpath = note["note_url"][len("/note/"):]
        stem = relpath.rsplit("/", 1)[-1]
        if stem == relpath:  # already unqualified — the bare URL *is* the real one
            continue
        lines.append(f"/note/{stem} {note['note_url']} 301")
    (BUILD_DIR / "_redirects").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


if __name__ == "__main__":
    freezer.freeze()
    renamed = _add_html_extension()
    _write_noindex()
    _write_404()
    redirects = _write_redirects()
    n = sum(1 for _ in BUILD_DIR.rglob("*") if _.is_file())
    print(f"Froze {n} files to {BUILD_DIR} ({renamed} pages given .html extension, "
          f"{redirects} note-stem redirects)")
