#!/usr/bin/env python3
"""Distill's exit check: the cleanup warnings that still touch a person.

Usage:
    cleanup_check.py <slug> [<slug> ...]   each person's warnings, or "clear"
    cleanup_check.py --distilled           every `distilled` person who still has one
    cleanup_check.py --sweep               the `/sweep` work left, counted by class
    cleanup_check.py --publish [branch] [--list]
                                           the publish level (below), as a report
    cleanup_check.py --publish <slug> [<slug> ...]
                                           a page's publish-level items, or "clear"
    cleanup_check.py --publish --branches  one line per branch: clear, or how much is left
    cleanup_check.py --tree-cited [branch] the person pages that link an online tree

A person can be `distilled` only when this prints "clear" for them. It covers the
cleanup an agent can always finish without going back to the records:

  children     R10 from validate_children_storage.py on the person's own `## Children`
               list: an item out of the list's shape, or a linked child's dates that
               disagree with the child's page (settle them on the child's page first).
  hypothesis   a Hypotheses note whose `people:` names the person and whose status is
               resolved (validate_topics.py): fold its conclusion into the pages it is
               about and delete it, per Evidence in guidance/conventions.md.

Other `/sweep` classes stay out on purpose: a duplicate-source or no-avatar advisory is
a possible match an agent cannot always dismiss (once settled, `distinct_from:` or
`avatar_checked:` silences it at the guard, so `sweep_units()` stops offering it), and a gravestone photo means going
back to the memorial, which is research.

`sweep_units()` lists that wider `/sweep` work as units, in `/sweep`'s order, for the
router (`pipeline.py --lane`) to hand out; `publish_units()` adds the publish level's,
one `sweep:publish` unit per page, for `pipeline.py --cleanup`.

The publish level (`--publish`) is what a page must clear to be finished, beyond
distill (Finished in guidance/research.md). A branch is finished when it reports clear.
`--publish <Branch>` reports a branch, `--publish <slug> …` lists a page's items. Classes:

  uncited      a source's `people:` names the person, whose page never links it
  orphan       a source note no person or topic links (note-level)
  dangling     a wikilink in published prose whose target doesn't exist
  jammed       an aliased or web link where a citation sits (after a period or
               another citation), which the site runs into the text
  link-list    a run of links joined by " · " in Evidence, a list where the
               links belong inside the sentences they support
  tree-parent  a Father/Mother row whose Source cell cites only compiled online trees
  search-log   a page links a search-log note (`*_search_*`, `*_searches_*`)
  process      process or revision wording in published prose
  drift        a Negative Findings line not opening with its date (`YYYY-MM-DD:`),
               a template's guidance comment left in the page, a British spelling
               (only when the site config sets [writing].spelling = "american")
  avatar       `avatar:` points at a note the site can't show (missing, no image,
               or `file_private`)
  unfinished   a person the router works (on the direct line, not above a
               generation target) who is not `distilled`
  stale        a distilled person the router works whose `distilled_on:` is missing,
               or older than the page's last change or a cited note's (commits whose
               subject starts "Migration:" don't count): cleanup distills it again
  placeholder  an `Unknown_…` file whose `name:` now names the person
  living       a line naming a living person beside an exact date

Exits 1 when any named person (or, with --distilled, anyone) has a warning. Read-only.
"""
import re
import subprocess
import sys
from pathlib import Path

if sys.version_info < (3, 11):  # the site config needs tomllib
    sys.exit(f"{Path(sys.argv[0]).name} needs Python 3.11+: run it with $GENEALOGY_PY "
             "or ~/.venvs/genealogy-site/bin/python (SETUP.md)")

import _vault  # noqa: E402
from _vault import field_links, read_md, scalar, split_frontmatter  # noqa: E402

GUARDS = Path(__file__).resolve().parent
R10 = re.compile(r"^- \[R10\] (?P<rel>[^:]+\.md): (?P<msg>.*)$")
RESOLVED = re.compile(r"^\s*~ (?P<rel>Hypotheses/[^:]+\.md): (?P<msg>`status: \w+` is resolved.*)$")
ADVISORY = re.compile(r"^\s*~ (?P<rel>[^:]+\.md): (?P<msg>.*)$")
MD_PATH = re.compile(r"[^\s|:()]+\.md")
BACKLOG_ITEM = re.compile(r"^\s*(?:[-*]|\d+\.)\s+\S", re.M)

# /sweep's classes in its order, and the kind of lane each needs.
SWEEP_LANES = {"backlog": "browser", "hypothesis": "offline", "duplicate": "offline",
               "gravestone": "browser", "avatar": "offline", "children": "offline"}


def _guard(name):
    out = subprocess.run([sys.executable, str(GUARDS / name)], capture_output=True, text=True)
    return (out.stdout + out.stderr).splitlines()


def people_status():
    """stem -> research_status for every person file."""
    status = {}
    for f in _vault.PEOPLE.rglob("*.md"):
        fm, _ = split_frontmatter(read_md(f))
        if fm is not None:
            status[f.stem] = (scalar(fm, "research_status") or "").strip()
    return status


def warnings():
    """slug -> list of warning lines that slug's page must clear before distill."""
    found = {}
    for line in _guard("validate_children_storage.py"):
        m = R10.match(line)
        if m:
            found.setdefault(Path(m["rel"]).stem, []).append(f"children: {m['msg']}")
    for line in _guard("validate_topics.py"):
        m = RESOLVED.match(line)
        if not m:
            continue
        note = _vault.VAULT / m["rel"]
        fm, _ = split_frontmatter(read_md(note)) if note.exists() else (None, "")
        for slug in field_links(fm, "people") if fm else []:
            found.setdefault(slug, []).append(f"hypothesis: [[{note.stem}]] {m['msg']}")
    for slug in found:  # one line per distinct warning
        found[slug] = list(dict.fromkeys(found[slug]))
    return found


def _note_people(path):
    fm, _ = split_frontmatter(read_md(path)) if path.exists() else (None, "")
    return set(field_links(fm, "people")) if fm else set()


def sweep_units():
    """The `/sweep` work left, one unit per item, in /sweep's order: dicts with
    `cls`, `target` (a stem, or a backlog index's vault-relative path), `others`
    (further stems in a duplicate group), `people` (person slugs it touches),
    `branch` (a backlog index's branch, else None) and `lane`."""
    units = {cls: [] for cls in SWEEP_LANES}

    def add(cls, target, others=(), people=(), branch=None):
        units[cls].append({"cls": cls, "target": target, "others": list(others),
                           "people": set(people), "branch": branch, "lane": SWEEP_LANES[cls]})

    backlog = _vault.VAULT / "02_Backlog"
    for index in sorted(backlog.glob("_*.md")) + sorted(backlog.glob("*/_*.md")):
        if BACKLOG_ITEM.search(read_md(index)):
            branch = None if index.parent == backlog else index.parent.name
            add("backlog", str(index.relative_to(_vault.VAULT)), branch=branch)

    seen = set()
    for line in _guard("validate_topics.py"):
        m = RESOLVED.match(line)
        if m and m["rel"] not in seen:
            seen.add(m["rel"])
            note = _vault.VAULT / m["rel"]
            add("hypothesis", note.stem, people=_note_people(note))

    for line in _guard("validate_sources.py"):
        m = ADVISORY.match(line)
        if not m or line in seen:
            continue
        seen.add(line)
        msg = m["msg"]
        if msg.startswith("possible "):
            rels = list(dict.fromkeys([m["rel"], *MD_PATH.findall(msg)]))
            stems = [Path(r).stem for r in rels]
            people = set().union(*(_note_people(_vault.SOURCE_NOTES / r) for r in rels))
            add("duplicate", stems[0], stems[1:], people)
        elif msg.startswith("gravestone note"):
            add("gravestone", Path(m["rel"]).stem,
                people=_note_people(_vault.SOURCE_NOTES / m["rel"]))

    for line in _guard("validate_citations.py"):
        m = ADVISORY.match(line)
        if m and m["msg"].startswith("no avatar") and line not in seen:
            seen.add(line)
            slug = Path(m["rel"]).stem
            add("avatar", slug, people={slug})

    pages = []
    for line in _guard("validate_children_storage.py"):
        m = R10.match(line)
        if m and Path(m["rel"]).stem not in pages:
            pages.append(Path(m["rel"]).stem)
    for slug in pages:
        add("children", slug, people={slug})

    return [unit for cls in SWEEP_LANES for unit in units[cls]]


# ---------------------------------------------------------------- publish level

PUBLISH_CLASSES = ("uncited", "orphan", "dangling", "jammed", "link-list", "tree-parent", "search-log", "process",
                   "drift", "avatar", "unfinished", "stale", "placeholder", "living")
# Classes the router answers with a stage rather than a `sweep:publish` unit.
ROUTED_CLASSES = {"unfinished", "stale"}
STAMP = "distilled_on"
MIGRATION_SUBJECT = "Migration:"
# Guidance comments the templates used to leave in pages (and the shapes agents copied
# from them). A comment opening with one of these and linking nothing is a template's,
# not an editor's note about this page.
TEMPLATE_COMMENT_OPENINGS = (
    "Narrative biography", "The narrative of the person", "Follow the style",
    "The person's identity and skeleton", "Children are stored ONCE",
    "Father's file carries a pointer", "The shape of a ", "A Context note",
    "The evidence layer", "Why this person is who", "Only when sources actually disagree",
    "Searched and found nothing", "The gaps: every entry", "PLACEHOLDER SPOUSES",
    "verbatim copy of the `name:` field", "For a text record:", "Interpretation and linkage",
    "OPTIONAL, and only when the record", "Closed schema, guarded by", "Body images:",
    "Optional. Link additional source notes", "The full case:",
)
# The made-up stems template comments use as examples; a real link marks an editor's note.
TEMPLATE_STEMS = ("Source_Note", "Child_", "Mother_", "Father_", "Spouse_", "Partner_",
                  "Person_", "Other_", "Same_Base", "Main_Subject", "Image_Source")
UNCITED = re.compile(r"~ (?:\[validate-citations\] )?(?P<note>[^:]+): people: names (?P<slug>\S+), "
                     r"who never links it")
ORPHAN = re.compile(r"^\s*- (?:Source_Notes/)?(?P<rel>[^:]+\.md): people: has no \[\[wikilink\]\] and no topic")
SEARCH_LOG = re.compile(r"_search(?:es)?(?:_|$)", re.I)
TREE_URL = re.compile(r"wikitree\.com|geni\.com|myheritage\.|werelate|familysearch\.org/tree"
                      r"|ancestry\.[a-z.]+/(?:family-tree|genealogy/records)|rootsweb", re.I)
TREE_STEM = re.compile(r"wikitree|_geni_|myheritage|_tree(?:_|$)|tree_claims|pedigree", re.I)
PROCESS = re.compile(
    r"\b(?:this|that|the (?:next|last|previous|earlier)|a later|an earlier) (?:pass|run)\b"
    r"|\bqueued\b|\bbacklog\b|records[- ]to[- ]order|\bresearch[- ]log\b|\bsearch[- ]log\b"
    r"|\bformerly (?:taken|read|filed|carried|attributed|given)\b"
    r"|\bpreviously (?:taken|read|filed|carried|attributed)\b|\bearlier reading\b"
    r"|\b(?:is|was|now) withdrawn\b|\bsince (?:read|checked|verified) on\b|\bTODO\b", re.I)
JAMMED = re.compile(r"(?:[.!?)]|\]\])(\[\[[^\]|\\]+\\?\|[^\]]+\]\]|\[[^\[\]]+\]\(https?://[^)\s]+\))")
LINK_RUN = re.compile(r"(?:\]\]|\]\([^)\s]*\))\s*·\s*\[")
# A Negative Findings line opens with when it was searched: `YYYY-MM-DD:`, `YYYY-MM:`,
# several dates joined by "and", or an old line's "YYYY-MM-DD or earlier:".
NEG_OK = re.compile(r"^- \d{4}-\d{2}(?:-\d{2})?(?: and \d{4}-\d{2}(?:-\d{2})?)*(?: or earlier)?: \S")
# British spellings in prose, for a vault whose house style is American spelling
# ([writing].spelling = "american" in its site config). Lower case only, so a
# place or a title (Harbour Grace, Centre County) is never caught; quoted text is skipped.
BRITISH = re.compile(
    r"\b(?:neighbour\w*|labour\w*|colour\w*|honour\w*|favour\w*|catalogu(?:e|ed|es|ing)"
    r"|travell(?:ed|ing|er|ers)|organis\w*|recognis\w*|realis(?:e|ed|es|ing)|behaviour\w*"
    r"|whilst|amongst|licence|defence|parlour|plough\w*|mould\w*|storey|metre|litre)\b")
QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”")
EXACT_DATE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2} (?:January|February|March|April|May|June|July|August"
    r"|September|October|November|December) \d{4}\b")
COMMENT = re.compile(r"<!--.*?-->", re.S)
CELL_SPLIT = re.compile(r"(?<!\\)\|")  # a table cell border, not an aliased link's \|
NOT_YET_NAMED = re.compile(r"unknown|unnamed|unidentified|\b(?:wife|mother|husband|father|"
                           r"daughter|son|widow) of\b", re.I)


def _body(path):
    fm, body = split_frontmatter(read_md(path))
    return fm or "", body or ""


def _section(body, heading):
    m = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{2,3}} |\Z)", body, re.S | re.M)
    return m.group(1) if m else ""


def template_comment(comment):
    """Whether an HTML comment (with or without its <!-- -->) is a template's guidance."""
    text = " ".join(comment.removeprefix("<!--").removesuffix("-->").split())
    links = re.findall(r"\[\[([^\]|\\]+)", text)
    return text.startswith(TEMPLATE_COMMENT_OPENINGS) and all(
        "Example" in link or link.startswith(TEMPLATE_STEMS) or link.endswith(("_Name", "_Stem"))
        for link in links)


def _last_changes(since):
    """vault-relative path -> (date, sha) of its newest commit since `since` whose
    subject doesn't start with MIGRATION_SUBJECT, plus the set of paths with
    uncommitted changes."""
    out = subprocess.run(
        ["git", "log", f"--since={since} 00:00:00", "--format=%x00%cs %H %s", "--name-only", "--",
         "People", "Source_Notes", "Context", "Hypotheses"],
        cwd=_vault.VAULT, capture_output=True, text=True).stdout
    last = {}
    for chunk in out.split("\0")[1:]:
        head, _, files = chunk.partition("\n")
        day, sha, subject = (head.split(" ", 2) + ["", ""])[:3]
        if subject.startswith(MIGRATION_SUBJECT):
            continue
        for rel in filter(None, files.splitlines()):
            last.setdefault(rel, (day, sha))
    status = subprocess.run(["git", "status", "--porcelain", "-uno"], cwd=_vault.VAULT,
                            capture_output=True, text=True).stdout
    dirty = {line[3:].strip().strip('"') for line in status.splitlines()}
    return last, dirty


def _stamped_in(rel, sha=None):
    """Whether this commit (or, with no sha, the uncommitted edit) set the page's stamp."""
    cmd = ["git", "show", "--format=", sha, "--", rel] if sha else ["git", "diff", "HEAD", "--", rel]
    diff = subprocess.run(cmd, cwd=_vault.VAULT, capture_output=True, text=True).stdout
    return re.search(rf"^\+{STAMP}:", diff, re.M) is not None


def stale_pages(persons, index, scope):
    """slug -> reason, for each distilled person in `scope` whose stamp has lapsed."""
    stamps, found = {}, {}
    for slug, (path, fm, body) in persons.items():
        if slug not in scope or (scalar(fm, "research_status") or "").strip() != "distilled":
            continue
        stamp = (scalar(fm, STAMP) or "").strip().strip("'\"")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
            stamps[slug] = stamp
        else:
            found[slug] = "never distilled under the current guidance"
    if not stamps:
        return found
    last, dirty = _last_changes(min(stamps.values()))
    for slug, stamp in stamps.items():
        path, fm, body = persons[slug]
        rel = str(path.relative_to(_vault.VAULT))
        if rel in dirty:
            if not _stamped_in(rel):
                found[slug] = "edited since it was stamped (uncommitted)"
            continue
        if rel in last:
            day, sha = last[rel]
            if day > stamp or (day == stamp and not _stamped_in(rel, sha)):
                found[slug] = f"edited {day}, after {STAMP} {stamp}"
                continue
        for target in dict.fromkeys(_vault.WIKILINK.findall(COMMENT.sub("", body))):
            note = index.get(target.split("#")[0].strip())
            if note is None or note.suffix != ".md" or _vault.PEOPLE in note.parents:
                continue
            day = last.get(str(note.relative_to(_vault.VAULT)), ("", ""))[0]
            if day > stamp:
                found[slug] = f"[[{note.stem}]] changed {day}, after {STAMP} {stamp}"
                break
    return found


def _note_index():
    """stem -> path for every published note, plus every Source_Files name."""
    index = {}
    for top in ("People", "Source_Notes", "Context", "Hypotheses"):
        for f in (_vault.VAULT / top).rglob("*.md"):
            index.setdefault(f.stem, f)
    for f in _vault.SOURCE_FILES.rglob("*"):
        if f.is_file():
            index.setdefault(f.name, f)
            index.setdefault(f.stem, f)
    return index


def _is_tree(stem, index):
    path = index.get(stem)
    if path is None or path.suffix != ".md":
        return False
    fm, _ = _body(path)
    if (scalar(fm, "originality") or "").strip() != "derivative":
        return False
    return bool(TREE_STEM.search(stem) or TREE_URL.search(scalar(fm, "url") or ""))


def _router_scope():
    """Slugs the router works: the direct line, past a generation target too, since
    those pages are published."""
    import pipeline  # imports this module only inside a function, so no cycle
    return {r.slug for r in pipeline.people(_vault.parent_map()) if r.direct}


def publish_warnings(branch=None):
    """(people, notes): slug -> [(class, detail)] for each person in scope, and
    vault-relative path -> [(class, detail)] for note-level items."""
    index = _note_index()
    american = str((_vault._config_data()[0].get("writing") or {}).get("spelling", "")).lower() == "american"
    people, notes = {}, {}
    persons = {}  # slug -> (path, fm, body)
    living = set()
    for f in _vault.PEOPLE.rglob("*.md"):
        fm, body = _body(f)
        if _vault.is_private(fm):
            living.add(f.stem)
        if branch is None or f.relative_to(_vault.PEOPLE).parts[0] == branch:
            persons[f.stem] = (f, fm, body)

    def flag(slug, cls, detail):
        people.setdefault(slug, []).append((cls, detail))

    def flag_note(path, cls, detail):
        notes.setdefault(str(path.relative_to(_vault.VAULT)), []).append((cls, detail))

    for line in _guard("validate_citations.py"):
        m = UNCITED.search(line)
        if m and m["slug"] in persons:
            flag(m["slug"], "uncited", f"[[{Path(m['note']).stem}]]")

    for line in _guard("validate_sources.py"):
        m = ORPHAN.match(line)
        if m:
            path = _vault.SOURCE_NOTES / m["rel"]
            if branch is None or branch in path.parts:
                flag_note(path, "orphan", "no person or topic links it")

    routed = _router_scope()
    for slug, reason in stale_pages(persons, index, routed).items():
        flag(slug, "stale", reason)
    for slug, (path, fm, body) in persons.items():
        status = (scalar(fm, "research_status") or "").strip()
        if status != "distilled" and slug in routed:
            flag(slug, "unfinished", status or "no research_status")

        prose = COMMENT.sub("", body)
        for target in dict.fromkeys(_vault.WIKILINK.findall(prose)):
            target = target.split("#")[0].strip()
            if target and target not in index:
                flag(slug, "dangling", f"[[{target}]]")
            elif SEARCH_LOG.search(target) and target in index:
                flag(slug, "search-log", f"[[{target}]]")

        for line in body.splitlines():
            if re.match(r"^\| (Father|Mother) \|", line):
                cells = CELL_SPLIT.split(line)  # not the escaped pipe in [[stem\|label]]
                src = _vault.WIKILINK.findall(cells[3]) if len(cells) > 3 else []
                if src and all(_is_tree(s, index) for s in src):
                    flag(slug, "tree-parent", cells[1].strip() + " row")

        if "## Evidence" in prose:
            for line in prose[prose.index("## Evidence"):].splitlines():
                if LINK_RUN.search(line):
                    flag(slug, "link-list", line.strip()[:80])

        for m in JAMMED.finditer(prose):
            flag(slug, "jammed", m.group(1)[:80])

        for m in PROCESS.finditer(prose):
            start = prose.rfind("\n", 0, m.start()) + 1
            flag(slug, "process", f"…{prose[max(start, m.start() - 40):m.end() + 30].strip()}…")

        bad = [line for line in _section(body, "### Negative Findings").splitlines()
               if line.startswith("- ") and not NEG_OK.match(line)]
        if bad:
            flag(slug, "drift", f"{len(bad)} Negative Findings line(s) not opening with "
                                f"their date, `YYYY-MM-DD:`")
        words = sorted({w for w in BRITISH.findall(QUOTED.sub("", prose))}) if american else []
        if words:
            flag(slug, "drift", "British spelling: " + ", ".join(words))
        left = sum(template_comment(c) for c in COMMENT.findall(body))
        if left:
            flag(slug, "drift", f"{left} template guidance comment(s) left in the page")

        avatar = field_links(fm, "avatar")
        if avatar:
            target = index.get(avatar[0])
            if target is None:
                flag(slug, "avatar", f"[[{avatar[0]}]] doesn't exist")
            else:
                afm, abody = _body(target)
                if (scalar(afm, "file_private") or "").strip().lower() == "true":
                    flag(slug, "avatar", f"[[{avatar[0]}]] is file_private")
                elif not scalar(afm, "file") and "![[" not in abody:
                    flag(slug, "avatar", f"[[{avatar[0]}]] has no image")

        if slug.startswith("Unknown"):
            name = (scalar(fm, "name") or "").strip()
            if name and not NOT_YET_NAMED.search(name):
                flag(slug, "placeholder", f"named {name!r} but filed as {slug}")

    # Living people's exact dates beside their names, on any page the site publishes
    # (it already withholds a living person's own page, and a source note whose primary
    # subject, or for a photo any subject, is living: site/vault.py _source_note_hidden).
    def published(f):
        fm, _ = _body(f)
        if f.stem in persons:
            return f.stem not in living
        if (scalar(fm, "hidden") or "").strip().lower() in ("true", "yes", "1"):
            return False
        named = field_links(fm, "people")
        if (scalar(fm, "document_type") or "").strip().strip('"') in ("photo", "portrait"):
            return not set(named) & living
        return not (named and named[0] in living)

    if living:
        scope = [p for p, _, _ in persons.values()]
        scope += [f for f in _vault.SOURCE_NOTES.rglob("*.md")
                  if branch is None or branch in f.parts]
        for f in (f for f in scope if published(f)):
            prose = COMMENT.sub("", _body(f)[1])
            for line in prose.splitlines():
                names = {t.split("|")[0] for t in _vault.WIKILINK.findall(line)} & living
                if names and EXACT_DATE.search(line):
                    detail = f"{', '.join(sorted(names))} beside {EXACT_DATE.search(line).group(0)}"
                    if f.stem in persons:
                        flag(f.stem, "living", detail)
                    else:
                        flag_note(f, "living", detail)

    # Search-log notes themselves, and pages outside People that link them.
    for stem, path in index.items():
        if path.suffix == ".md" and SEARCH_LOG.search(stem) and "Source_Notes" in path.parts \
                and (branch is None or branch in path.parts):
            flag_note(path, "search-log", "search-log note")

    for d in (people, notes):
        for k in d:
            d[k] = list(dict.fromkeys(d[k]))
    return people, notes


def publish_units(branch=None):
    """The publish level's work as `/sweep` units (the shape `sweep_units()` gives):
    one per person page, and one per note with a note-level item. A page that is
    `unfinished` or `stale` gets none: the router sends it to distill, which clears
    its items in the same pass. A page with a
    tree-only parent row needs the original record, so it goes to a browser lane."""
    people, notes = publish_warnings(branch)
    units = []
    for slug, items in people.items():
        classes = {c for c, _ in items}
        if classes and not classes & ROUTED_CLASSES:
            units.append({"cls": "publish", "target": slug, "others": [], "people": {slug},
                          "branch": None,
                          "lane": "browser" if "tree-parent" in classes else "offline"})
    for rel in notes:
        path = _vault.VAULT / rel
        units.append({"cls": "publish", "target": path.stem, "others": [],
                      "people": _note_people(path), "branch": None, "lane": "offline"})
    return units


def publish_page(slugs):
    people, _ = publish_warnings()
    dirty = False
    for slug in slugs:
        items = [i for i in people.get(slug, []) if i[0] not in ROUTED_CLASSES]
        if not items:
            print(f"{slug}: clear")
            continue
        dirty = True
        print(f"{slug}:")
        for cls, detail in items:
            print(f"  - {cls}: {detail}")
    return 1 if dirty else 0


def publish_branches():
    """One line per branch: clear, or how many pages and notes are left."""
    people, notes = publish_warnings()
    left = {}
    branch_of = {f.stem: f.relative_to(_vault.PEOPLE).parts[0] for f in _vault.PEOPLE.rglob("*.md")}
    for slug in people:
        if slug in branch_of:
            left.setdefault(branch_of[slug], [0, 0])[0] += 1
    for rel in notes:
        parts = Path(rel).parts
        branch = next((b for b in _vault.branches() if b in parts), None)
        if branch:
            left.setdefault(branch, [0, 0])[1] += 1
    for branch in _vault.branches():
        p, n = left.get(branch, (0, 0))
        print(f"{branch}: clear" if not (p or n) else f"{branch}: {p} page(s) and {n} note(s) not clear")
    return 1 if left else 0


def stale_slugs(branch=None):
    """Distilled people in the router's scope whose stamp has lapsed, for the router."""
    people, _ = publish_warnings(branch)
    return {slug for slug, items in people.items() if any(c == "stale" for c, _ in items)}


def tree_cited(branch=None):
    """Person pages that link an online tree anywhere, for sending back to research."""
    index = _note_index()
    hits = []
    for f in sorted(_vault.PEOPLE.rglob("*.md")):
        if branch and f.relative_to(_vault.PEOPLE).parts[0] != branch:
            continue
        links = {t.split("|")[0].split("#")[0].strip()
                 for t in _vault.WIKILINK.findall(COMMENT.sub("", _body(f)[1]))}
        if any(_is_tree(t, index) for t in links):
            hits.append(f.stem)
    return hits


def publish_report(branch=None, listing=False):
    people, notes = publish_warnings(branch)
    print(f"publish level{' for ' + branch if branch else ''}\n")
    print(f"{'class':<12} {'people':>6} {'notes':>6} {'items':>6}")
    for cls in PUBLISH_CLASSES:
        p = sum(any(c == cls for c, _ in w) for w in people.values())
        n = sum(any(c == cls for c, _ in w) for w in notes.values())
        items = sum(c == cls for w in (*people.values(), *notes.values()) for c, _ in w)
        if items:
            print(f"{cls:<12} {p:>6} {n:>6} {items:>6}")
    print(f"\n{len(people)} person page(s) and {len(notes)} note(s) not clear")
    if not (people or notes):
        print("Finished: every page in scope is clear.")
    if listing:
        for label, d in (("people", people), ("notes", notes)):
            for key in sorted(d):
                print(f"\n{key}:")
                for cls, detail in d[key]:
                    print(f"  - {cls}: {detail}")
    return 1 if people or notes else 0


def main():
    args = sys.argv[1:]
    if args[:1] == ["--tree-cited"]:
        for slug in tree_cited(args[1] if len(args) > 1 else None):
            print(slug)
        return 0
    if args[:1] == ["--publish"]:
        if args[1:] == ["--branches"]:
            return publish_branches()
        rest = [a for a in args[1:] if a != "--list"]
        if len(rest) <= 1 and (not rest or rest[0] in _vault.branches()):
            return publish_report(rest[0] if rest else None, "--list" in args)
        return publish_page(rest)
    if args == ["--sweep"]:
        units = sweep_units()
        for cls, lane in SWEEP_LANES.items():
            n = sum(u["cls"] == cls for u in units)
            print(f"{cls:<11} {n:>5}  ({lane})")
        print(f"cleanup-check: {len(units)} sweep unit(s) left")
        return 0
    if not args:
        sys.stderr.write(__doc__.split("\n\n")[1] + "\n")
        return 2
    status = people_status()
    found = warnings()
    if args == ["--distilled"]:
        hits = sorted(s for s in found if status.get(s) == "distilled")
        for slug in hits:
            print(f"{slug}: {len(found[slug])} warning(s)")
        print(f"cleanup-check: {len(hits)} distilled person(s) with cleanup left")
        return 1 if hits else 0
    unknown = [s for s in args if s not in status]
    if unknown:
        sys.stderr.write(f"cleanup_check: no person file for {', '.join(unknown)}\n")
        return 2
    dirty = False
    for slug in args:
        if found.get(slug):
            dirty = True
            print(f"{slug}:")
            for w in found[slug]:
                print(f"  - {w}")
        else:
            print(f"{slug}: clear")
    return 1 if dirty else 0


if __name__ == "__main__":
    sys.exit(main())
