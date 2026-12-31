from flask import Flask, render_template, abort, send_file, redirect, url_for, request, Response, jsonify
from jinja2 import ChoiceLoader, FileSystemLoader, PrefixLoader
from pathlib import Path
import datetime as _dt
import re
from markupsafe import Markup
import config
from config import tomllib
import vault
import thumbs
import icons
import export
import gedcom

app = Flask(__name__)

# Extensions (config.EXTENSIONS): each one's templates/ answers as "<name>/<file>",
# and slot(name) lists the partials the extensions offer for one place in a page,
# which the page includes in turn: {% for t in slot("footer") %}{% include t %}{% endfor %}.
EXTENSION_TEMPLATES = {name: folder / "templates" for name, folder in config.EXTENSIONS
                       if (folder / "templates").is_dir()}
if EXTENSION_TEMPLATES:
    app.jinja_loader = ChoiceLoader([app.jinja_loader, PrefixLoader(
        {name: FileSystemLoader(str(path)) for name, path in EXTENSION_TEMPLATES.items()})])


def slot(name: str) -> list[str]:
    return [f"{ext}/{name}.html" for ext, path in EXTENSION_TEMPLATES.items() if (path / f"{name}.html").is_file()]


app.jinja_env.globals["slot"] = slot
# The tree_row_end partials for one row of a person page's tree (vault.render_tree_html).
vault.ROW_END = lambda n: Markup("".join(render_template(t, n=n) for t in slot("tree_row_end")))
app.jinja_env.filters["region_badge_style"] = vault.region_badge_style
app.jinja_env.filters["region_badges"] = vault.region_badges
app.jinja_env.filters["region_keys"] = vault.region_keys
app.jinja_env.filters["tier_marker"] = vault.tier_marker
app.jinja_env.filters["edge_pair"] = vault.edge_pair_marker
app.jinja_env.filters["branch_tag"] = vault.branch_tag
app.jinja_env.filters["tag_badges"] = vault.tag_badges
app.jinja_env.filters["tag_keys"] = vault.tag_keys

SOURCES_ROOT = vault.SOURCES_DISK_ROOT.resolve()

# The icons live at /favicon/<name>: the family's monogram, drawn from the config
# (icons.py), unless the vault or its theme supplies its own (favicon_file).
# Per-vault icon overrides (see config.BRANDING_DIR). May not exist; a vault that
# overrides one icon still gets the rest of the drawn set.
BRANDING_ROOT = config.BRANDING_DIR.resolve()
BRANDING_FAVICON_ROOT = BRANDING_ROOT / "favicon"


STATIC_DIR = Path(__file__).parent / "static"

# The theme (config.THEME_DIR): its colors, and the logo it may ship, served at
# /theme/<file>. Nothing else in the folder is public (it may hold other files of its owner's).
THEME_ROOT = config.THEME_DIR.resolve()
THEME_LOGOS = ("logo.svg", "logo.png")
# A theme that draws its own icon ships it as these files. With a favicon.svg in the
# theme, every tree that uses the theme wears its icon: /favicon/<name> serves the
# theme's file, and base.html links only these, not the drawn monogram set.
THEME_ICONS = ("favicon.svg", "favicon-dark.svg", "favicon.ico", "apple-touch-icon.png")


def _theme_settings() -> dict:
    toml = THEME_ROOT / "theme.toml"
    return tomllib.loads(toml.read_text(encoding="utf-8")) if toml.is_file() else {}


def theme_fonts() -> list[str]:
    """The theme's web fonts: fonts.css and the files under fonts/ it loads, served
    at /theme/<file> beside the theme's logo. Empty without a fonts.css."""
    if not (THEME_ROOT / "fonts.css").is_file():
        return []
    files = sorted(p.relative_to(THEME_ROOT).as_posix() for p in (THEME_ROOT / "fonts").glob("*.woff*"))
    return ["fonts.css", *files]


def _theme_colors() -> dict:
    toml = THEME_ROOT / "theme.toml"
    colors = tomllib.loads(toml.read_text(encoding="utf-8")).get("colors", {}) if toml.is_file() else {}
    return colors or tomllib.loads((config._DEFAULT_THEME / "theme.toml").read_text(encoding="utf-8"))["colors"]


def theme_css() -> Markup:
    """The page tokens style.css reads, from the theme's light and dark palettes.
    Links and controls are ink: on these pages color is kept for meaning."""
    def tokens(c: dict) -> str:
        ornament = c.get("ornament") or c["accent"]
        return " ".join([
            f"--bg: {c['bg']};",
            f"--surface: color-mix(in srgb, {c['bg']} 95%, {c['ink']});",
            f"--highlight: color-mix(in srgb, {c['bg']} 90%, {c['ink']});",
            f"--border: {c['line']};",
            f"--text: {c['ink']};",
            f"--text-muted: {c['muted']}; --extlink: {c['muted']};",
            f"--accent: {c['ink']}; --link: {c['ink']}; --link-hover: {c['ink']};",
            f"--link-underline: color-mix(in srgb, {c['ink']} 32%, transparent);",
            f"--link-seen: color-mix(in srgb, {c['muted']} 88%, {c['bg']});",
            f"--link-seen-underline: color-mix(in srgb, {c['muted']} 30%, transparent);",
            f"--ornament: {ornament};",
        ])
    light = _theme_colors()
    dark = {**light, **light.get("dark", {})}
    f = _theme_settings().get("fonts", {})
    type_ = "".join(f" --font-{k}: {f[k]};" for k in ("serif", "sans") if f.get(k) and theme_fonts())
    return Markup(f":root {{ {tokens(light)}{type_} }}\n[data-theme=\"dark\"] {{ {tokens(dark)} }}")


def theme_logo() -> str | None:
    return next((f for f in THEME_LOGOS if (THEME_ROOT / f).is_file()), None)


def theme_mark() -> Markup | None:
    """The theme's one-colour mark (mark.svg, drawn in currentColor), inlined in the
    topbar so it takes the type's colour in light and dark. Preferred there over
    logo.svg/png, which stay for places that need a picture."""
    f = THEME_ROOT / "mark.svg"
    if not f.is_file():
        return None
    svg = re.sub(r"<\?xml[^>]*>\s*", "", f.read_text(encoding="utf-8")).strip()
    svg = re.sub(r'\s(role|aria-label)="[^"]*"', "", svg, count=2)
    return Markup(svg.replace("<svg ", '<svg class="topbar-mark" aria-hidden="true" focusable="false" ', 1))


def theme_icons() -> list[str]:
    """The theme's icon files, or none unless it has the SVG favicon."""
    if not (THEME_ROOT / "favicon.svg").is_file():
        return []
    return [f for f in THEME_ICONS if (THEME_ROOT / f).is_file()]


def favicon_file(filename: str) -> Path | None:
    """The file /favicon/<filename> serves, if it is one: the vault's own icon, else
    the theme's. Otherwise the route draws the monogram (icons.render)."""
    candidates = [(BRANDING_FAVICON_ROOT, filename)]
    if filename in theme_icons():
        candidates.append((THEME_ROOT, filename))
    for root, name in candidates:
        target = (root / name).resolve()
        if str(target).startswith(str(root.resolve())) and target.is_file():
            return target
    return None


# A family's own crest, coat of arms or emblem, set beside its name on the home
# page: branding/crest.<ext> beside the site config. Without one, the name's
# initials stand in as a monogram.
CREST_FILES = ("crest.svg", "crest.png", "crest.webp", "crest.jpg")


def home_crest() -> str | None:
    return next((f"/branding/{f}" for f in CREST_FILES if (BRANDING_ROOT / f).is_file()), None)


def home_title() -> dict:
    """The home page's title, set like a book's title page: the family's name
    large, with "Family History" under it in italic. A vault that sets
    some other title has it shown whole. Beside it, the family's crest, else
    a monogram: the initial of each part of a family name (Smith-Jones, SJ),
    or just the first letter of some other title."""
    if config.TITLE_FROM_FAMILY:
        name, suffix = config.SITE_FAMILY, config.TITLE_SUFFIX.strip()
    else:
        name, suffix = config.SITE_TITLE, ""
    return {"name": name, "suffix": suffix, "crest": home_crest(), "monogram": icons.initials()}


@app.context_processor
def inject_globals():
    # Cache-bust static assets on every edit so browsers never serve a stale copy: asset_v is the
    # newest mtime across all CSS/JS, appended as ?v= to every asset URL in base.html. Globbed (not a
    # hand-kept list) so any newly added stylesheet or script is covered automatically — otherwise a
    # change to an untracked file would ship without busting caches.
    # Branding images join the same clock: browsers cache a favicon far harder than a
    # stylesheet, so a changed icon has to arrive under a new ?v= or it stays stale. The
    # config is on the clock too: the drawn monogram changes with the family's name and color.
    logo = theme_logo()
    asset_v = 0
    for asset in (*STATIC_DIR.glob("*.css"), *STATIC_DIR.glob("*.js"),
                  *(f for _, folder in config.EXTENSIONS for f in (folder / "static").rglob("*") if f.is_file()),
                  config._CONFIG_PATH, *BRANDING_ROOT.glob("*.png"),
                  *(BRANDING_ROOT / f for f in CREST_FILES),
                  *BRANDING_FAVICON_ROOT.glob("*"), THEME_ROOT / "theme.toml",
                  *([THEME_ROOT / logo] if logo else []),
                  *(THEME_ROOT / f for f in theme_icons())):
        try:
            asset_v = max(asset_v, int(asset.stat().st_mtime))
        except OSError:
            pass
    return {
        # Topbar logo: the vault's own, else the theme's one-colour mark (inlined),
        # else its logo; with none, the site's name stands alone as the wordmark.
        "logo_url": "/branding/logo.png" if (BRANDING_ROOT / "logo.png").is_file()
                    else None if theme_mark() else f"/theme/{logo}" if logo else None,
        "logo_mark": None if (BRANDING_ROOT / "logo.png").is_file() else theme_mark(),
        # The theme's colors as the page tokens (base.html, after style.css).
        "theme_css": theme_css(),
        "theme_fonts": bool(theme_fonts()),
        # The theme's icons, when it has them (base.html links just these).
        "theme_icons": theme_icons(),
        "asset_v": asset_v,
        "region_groups": vault.get_region_options(),
        # Attributes + Generations filter dropdown options (shared filter partials).
        "tag_groups": vault.get_tag_options(),
        "gen_options": vault.get_generation_options(),
        # The top bar (branch filter) lives in base.html, so every page needs these.
        "branches": vault.BRANCH_ORDER,
        "branch_colors": vault.get_branch_colors(),
        "branch_sides": {b: vault._BRANCH_TO_SIDE.get(b, b) for b in vault.BRANCH_ORDER},
        # Site branding (base.html title + topbar brand).
        "site_title": config.SITE_TITLE,
        "site_brand": config.SITE_BRAND,
        # The footer: when this build was made (a frozen site's publish date), who
        # researched the tree, and the credit to the toolkit.
        "built_on": f"{(today := _dt.date.today()):%B} {today.day}, {today.year}",
        "researched_by": config.RESEARCHED_BY,
        "researched_by_url": config.RESEARCHED_BY_URL,
        "credit": config.CREDIT,
        # The family's name, marked on <html> when the title and brand are built from
        # it, so whatever serves the page can swap in a name chosen since.
        "site_family": config.SITE_FAMILY if config.TITLE_FROM_FAMILY else None,
        "brand_from_family": config.TITLE_FROM_FAMILY and config.BRAND_FROM_FAMILY,
        # Per-section topic counts so the nav can hide an empty Open questions link.
        "topic_counts": vault.topic_counts(),
        # Tagged-people count so the nav can hide an empty Attributes link.
        "attributes_count": vault.attributes_count(),
        # Region-carrying count so the nav can hide an empty Regions link.
        "region_count": vault.region_count(),
    }


@app.route("/search-index.json")
def search_index():
    # Precomputed full-text search index, fetched once and searched client-side
    # (static/search.js). freeze.py emits this as build/search-index.json so it
    # ships with the static export. Built privacy-safely in vault.build_search_index.
    return jsonify(vault.build_search_index())


@app.route("/lineage.json")
def lineage_index():
    # Compact slug -> {name, father, mother, generations_back} map for the
    # client-side focal-person filter (static/focal-filter.js), which BFS-climbs
    # it to compute "this person + all their ancestors". Public map only; see
    # vault.build_lineage_index. freeze.py ships it as build/lineage.json.
    return jsonify(vault.build_lineage_index())


@app.route(export.TREE_PATH)
def family_tree_md():
    # The whole public tree as one markdown table, for AI assistants (export.py).
    # freeze.py ships it at the same path; the real .md suffix survives the build.
    return Response(export.build_tree_md(), mimetype="text/markdown")


@app.route(export.HISTORY_PATH)
def family_history_md():
    # The tree plus each person's vital information and biography (export.py).
    return Response(export.build_history_md(), mimetype="text/markdown")


@app.route(gedcom.GEDCOM_PATH)
def family_tree_ged():
    # The public tree as GEDCOM, to import into other genealogy programs (gedcom.py).
    return Response(gedcom.build_gedcom(), mimetype="text/plain",
                    headers={"Content-Disposition": "attachment; filename=family-tree.ged"})


@app.route("/reload", methods=["POST"])
def reload_data():
    # Clear the in-memory vault caches so newly added/edited markdown files show up
    # without restarting the server. Return to the page the button was clicked from.
    vault.reload_data()
    return redirect(request.referrer or url_for("index"))


@app.route("/")
def index():
    forest = vault.get_pedigree_forest()
    return render_template(
        "index.html",
        forest=forest,
        stats=vault.forest_stats(forest),
        welcome=vault.welcome_picks(forest),
        home_title=home_title(),
        intro=vault.load_intro(),
    )


@app.route("/names")
def names():
    return render_template(
        "names.html",
        names=vault.build_name_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
    )


@app.route("/calendar")
def calendar():
    return render_template(
        "calendar.html",
        calendar=vault.build_calendar_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
    )


@app.route("/timeline")
def timeline():
    return render_template(
        "timeline.html",
        timeline=vault.build_timeline_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
    )


@app.route("/lifespans")
def lifespans_page():
    return render_template(
        "lifespans.html",
        life=vault.build_lifespan_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
    )


@app.route("/attributes")
def attributes_page():
    return render_template(
        "attributes.html",
        attributes=vault.build_attributes_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
    )


@app.route("/regions")
def regions_page():
    return render_template(
        "regions.html",
        regions=vault.build_region_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
    )


@app.route("/person/<slug>")
def person_page(slug):
    person = vault.load_person(slug)
    if person is None:
        abort(404)
    anc_html = vault.render_tree_html(vault.get_ancestors_tree(person), variant="anc")
    desc_html = vault.render_tree_html(vault.get_descendants_tree(person), variant="desc")
    # Citations number by first appearance, so the page's remaining renders run in
    # READING ORDER — Children, then the body below it — and only then are the numbers
    # snapshotted into the reference rows. Reorder these four lines and the superscripts
    # stop matching the Sources list. See vault.render_body_post.
    children_html = vault.build_person_children_html(person)
    body_post = vault.render_body_post(person)
    sources = vault.build_person_sources(person)
    # The media strip renders between Vitals and Biography, so the body ships split.
    body_pre, body_rest = vault.split_before_biography(person.body_html)
    return render_template(
        "person.html",
        person=person,
        lifetime=vault.build_lifetime(person.slug),
        body_pre=body_pre,
        body_rest=body_rest,
        body_post=body_post,
        anc_html=anc_html,
        desc_html=desc_html,
        ancestor_count=vault.count_ancestors(person.slug),
        children_html=children_html,
        sources=sources,
        topics=([] if person.private else vault.get_person_topics(person.slug)),
        avatar=sources["avatar"],
    )


@app.route("/person/<side>/<surname>/<slug>")
def person_page_legacy(side, surname, slug):
    # Old 3-segment URLs self-heal to the canonical slug-only form.
    return redirect(url_for("person_page", slug=slug), code=301)


@app.route("/panel/<slug>")
def person_panel(slug):
    person = vault.load_person(slug)
    if person is None:
        abort(404)
    anc_html = vault.render_tree_html(vault.get_ancestors_tree(person), variant="anc")
    desc_html = vault.render_tree_html(vault.get_descendants_tree(person), variant="desc")
    # Reading order, as in person_page above — children, then the body below it, then
    # the reference rows built from the numbers those two allocated.
    children_html = vault.build_person_children_html(person)
    body_post = vault.render_body_post(person)
    sources = vault.build_person_sources(person)
    body_pre, body_rest = vault.split_before_biography(person.body_html)
    return render_template(
        "person_panel.html",
        person=person,
        lifetime=vault.build_lifetime(person.slug),
        body_pre=body_pre,
        body_rest=body_rest,
        body_post=body_post,
        anc_html=anc_html,
        desc_html=desc_html,
        ancestor_count=vault.count_ancestors(person.slug),
        children_html=children_html,
        sources=sources,
        topics=([] if person.private else vault.get_person_topics(person.slug)),
        avatar=sources["avatar"],
    )


@app.route("/source/<path:relpath>")
def source_page(relpath):
    note = vault.load_source_note(relpath)
    if note is None:
        abort(404)
    return render_template("source.html", note=note)


def _render_research(section="sources"):
    # The Library is three separate pages (Sources / Context / Open questions) sharing one
    # template; `section` selects which pane renders. All three indexes are still
    # passed so research.js can group/filter within the active pane.
    return render_template(
        "research.html",
        sources=vault.build_sources_index(),
        context=vault.build_context_index(),
        hypotheses=vault.build_hypothesis_index(),
        branch_colors=vault.get_branch_colors(),
        branches=vault.BRANCH_ORDER,
        section=section,
        context_regions=vault.get_topic_region_options(),
        context_region_order=vault.get_topic_region_order(),
    )


@app.route("/explore")
def explore_hub():
    # Landing page for the Explore nav group. The stats lines on the cards reuse
    # the sub-pages' cached indexes, so this stays cheap after first load.
    names = vault.build_name_index()
    cal = vault.build_calendar_index()
    tl = vault.build_timeline_index()
    regions = vault.build_region_index()
    life = vault.build_lifespan_index()
    return render_template(
        "explore_hub.html",
        hub_stats={
            "generations": len(vault.generations_summary()["rows"]),
            "names": len(names["given"]) + len(names["surnames"]),
            "days": (cal["total"], cal["day_count"]),
            "timeline": tl["total"],
            "regions": (regions["place_count"], regions["immigrant_count"]),
            "lifespans": (life["stats"]["count"], life["stats"]["median"]),
        },
    )


@app.route("/library")
def library():
    # Landing page for the Library nav group (Sources / Context / Open questions).
    # The three sub-pages live at top-level URLs (/sources, /context, /questions)
    # rather than under /library/* so the extensionless static export doesn't need
    # `library` to be both a file (the hub page) and a directory.
    return render_template("library.html")


@app.route("/help")
def help_page():
    return render_template("help.html")


@app.route("/download")
def download_page():
    # Take a copy: the GEDCOM and the text files, dated as built (a frozen page
    # carries its publish date).
    today = _dt.date.today()
    return render_template("download.html", people=len(vault._people_data()),
                           built_on=f"{today:%B} {today.day}, {today.year}")


@app.route("/sources")
def sources_index():
    return _render_research("sources")


@app.route("/context")
def context_index():
    return _render_research("context")


@app.route("/questions")
def questions_index():
    return _render_research("hypotheses")


@app.route("/generations")
def generations_page():
    # Param-free: the branch filter is applied client-side (generations.js) so
    # the page still filters on the static export. `slot_model` lets the client
    # recompute documented + theoretical counts per generation for the active
    # branch selection.
    summary = vault.generations_summary()
    return render_template(
        "generations.html",
        generations=summary["rows"],
        slot_model=summary["slot_model"],
        branches=vault.BRANCH_ORDER,
    )


@app.route("/note/<path:relpath>")
def note_page(relpath):
    note = vault.load_topic_note(relpath)
    if note is None:
        abort(404)
    return render_template("topic.html", note=note)


@app.route("/favicon/site.webmanifest")
def site_webmanifest():
    # Rendered from config so the PWA name/colors aren't baked into the source tree.
    # This explicit rule outranks the /favicon/<path> catch-all below.
    body = render_template(
        "site.webmanifest",
        name=config.MANIFEST_NAME,
        short_name=config.MANIFEST_SHORT_NAME,
        theme_color=icons.colors()[0],
        background_color=config.BACKGROUND_COLOR or icons.colors()[1],
        theme_icons=theme_icons(),
    )
    return Response(body, mimetype="application/manifest+json")


@app.route("/favicon/<path:filename>")
def serve_favicon(filename):
    target = favicon_file(filename)
    if target is not None:
        return send_file(str(target))
    drawn = None if theme_icons() else icons.render(filename)
    if drawn is None:
        abort(404)
    body, mimetype = drawn
    return Response(body, mimetype=mimetype)


@app.route("/branding/<path:filename>")
def serve_branding(filename):
    # Vault-supplied branding images (currently just logo.png). Kept off /static/ so the
    # toolkit's own copy stays reachable and Frozen-Flask emits exactly one of each.
    target = (BRANDING_ROOT / filename).resolve()
    if not str(target).startswith(str(BRANDING_ROOT)):
        abort(403)
    if not target.is_file():
        abort(404)
    return send_file(str(target))


@app.route("/ext/<name>/<path:filename>")
def serve_extension(name, filename):
    # An extension's own static files (config.EXTENSIONS).
    root = dict(config.EXTENSIONS).get(name)
    if root is None:
        abort(404)
    root = (root / "static").resolve()
    target = (root / filename).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        abort(404)
    return send_file(str(target))


@app.route("/theme/<path:filename>")
def serve_theme(filename):
    if filename != theme_logo() and filename not in theme_fonts():
        abort(404)
    return send_file(str(THEME_ROOT / filename))


@app.route("/thumb/<name>")
def serve_thumb(name):
    # A tree row's avatar: a small square of a source image, by content hash
    # (thumbs.py). Only hashes a render registered resolve, so nothing private does.
    if not re.fullmatch(r"[0-9a-f]{20}\.webp", name):
        abort(404)
    target = thumbs.path_for(name)
    if target is None:
        vault.avatar_thumb_names()   # a fresh process: register every avatar, retry
        target = thumbs.path_for(name)
    if target is None:
        abort(404)
    return send_file(str(target), mimetype="image/webp")


@app.route("/src/<path:filename>")
def serve_source(filename):
    target = (SOURCES_ROOT / filename).resolve()
    if not str(target).startswith(str(SOURCES_ROOT)):
        abort(403)
    if not target.exists():
        abort(404)
    return send_file(str(target))
