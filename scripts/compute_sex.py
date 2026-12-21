#!/usr/bin/env python3
"""Compute and maintain `sex: M | F | unknown` in every person's frontmatter.

The field powers the website's Names page (male vs female given-name tabs).
Three passes, most reliable first:

  1. Parent links (definitive): a person referenced as anyone's `father:` is M;
     as anyone's `mother:` is F. Covers everyone who has a child in the tree.
  2. Heuristics, for people pass 1 missed — female evidence deliberately outranks
     the -sson rule, because a frozen (non-patronymic) -sson surname on a woman
     ("Avery Example", "Unknown Wife of Jordan Example") is common while a man with
     female phrase/name evidence is not:
       a. Phrases in the name or description: "wife of", "widow", "nee" -> F;
          "husband of", "widower" -> M (skipped if both sides match).
       b. Patronymic last name-token ending -dotter -> F.
       c. A built-in dictionary of common given names.
       d. Patronymic last name-token ending -sson -> M (never bare -son, which
          would catch surnames like "Person").
  3. Everything else -> `sex: unknown`, printed as a review list for a human.

A hand-corrected value is sticky: a stored M/F is kept even where this script
can only say "unknown" or guesses differently; only a stored value contradicting
a *parent link* (pass 1) is an error. Re-runnable.
  --write   apply changes to frontmatter
  --check   verify stored values (missing field, malformed value, or a pass-1
            contradiction fails; preserved hand corrections pass)."""
import os, re, glob, sys, yaml, unicodedata
import _vault

ROOT = str(_vault.PEOPLE)
WRITE = "--write" in sys.argv
CHECK = "--check" in sys.argv

# People no parent link or heuristic can resolve, asserted by hand. A stored sex in
# frontmatter is already sticky, so this is only for the rare rootless person (e.g. a
# focal root with no in-tree parents). Map "Person_Slug" -> "M"|"F" as needed.
OVERRIDES = {}

# Leading title tokens stripped before dictionary lookup (kept in sync by eye
# with _NAME_TITLES in site/vault.py). Tokens are compared after stripping
# punctuation, so no dotted variants are needed here.
TITLES = {"bishop", "deacon", "lady", "sir", "gen", "capt", "col", "rev", "dr",
          "bergsman"}

FEMALE_NAMES = {
    "abigail", "ada", "adelheid", "agnes", "alice", "amelia", "ann", "anna",
    "anne", "annie", "annika", "antoinette", "barbara", "barbel", "barbro",
    "beatrice", "bertie", "beth", "betsy", "brenda", "brita",
    "cara", "caren", "carin", "catharina", "catherine", "charlotte",     "christina", "deborah", "dorothea", "dorothy", "edna",
    "eleanor", "elin", "elisabeth", "elizabeth", "ella", "ellen", "elna",
    "elsa", "elsbeth", "emma", "erika", "esther", "ethel", "eva", "fern",
    "frances", "gertrude", "gunilla", "hanna", "hannah",
    "harriett", "hedvig", "helen", "helena", "henrietta", "henriette",
    "hilda", "ingeborg", "ingrid", "isabella", "jane", "jean",
    "jeanne", "jennie", "joan", "johanna", "judith", "judy", "karin",     "katherine",
    "kerstin", "laura", "leah", "lena", "lillian",     "lucina", "lucinda", "lydia", "magdalena", "maggie", "maja", "margaret",
    "margareta", "margaretha", "margery", "maria", "marie", "marit", "marta",
    "martha", "mary", "mathilda", "mattie", "maxine", "melissa", "mercy",
    "mollie", "nancy", "pauline", "phebe", "phoebe", "pernilla", "rachel",
    "rebecca", "ruth", "sadie", "sara", "sarah", "signe", "sigrid",     "stina", "susan", "susanna", "susannah", "suzanne", "theresia", "tora",
    "ulrika", "veronica", "vida", "wilhelmina", }
MALE_NAMES = {
    "abraham", "adam", "albert", "anders", "andreas", "andrew", "arvid", "august",
    "benjamin", "carl", "charles", "christian", "christopher", "clayton",
    "clem", "cyrus", "daniel", "david", "edward", "elias", "ephraim", "erik", "francis",
    "frank", "frederick", "friedrich", "george", "gustaf", "hans", "harold", "harvey",
    "heinrich", "henry", "isaac", "israel", "jacob", "jakob", "james", "jan",
    "johan", "johann", "johannes", "john", "jonas", "jons", "joseph", "keith",
    "lars", "larry", "lewis", "magnus", "mans", "marcus", "martin", "mats",
    "matthew", "michael", "moses", "nathaniel", "nicholas", "nils",
    "olof", "ola", "ove", "paul", "pehr", "per", "peter", "petter", "philip",
    "richard", "robert", "samuel", "simon", "stephen", "steven", "sven",
    "theodore", "thomas", "ulrich", "walter", "wilhelm", "william",
}

files = glob.glob(os.path.join(ROOT, "**", "*.md"), recursive=True)
stem2path = {}
_dupes = []
for f in sorted(files):
    stem = os.path.basename(f)[:-3]
    if stem in stem2path:
        _dupes.append(stem)
    stem2path[stem] = f
if _dupes:
    print("ERROR: duplicate person-file basenames (wikilinks are ambiguous):")
    for s in sorted(set(_dupes)):
        print(f"   {s}")
    sys.exit(2)


def norm(s):
    """Diacritic-stripped, underscore/space-insensitive, lowercased key for matching."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[ _]+", "_", s.strip().lower())


def split_fm(text):
    m = re.match(r'^---\n(.*?)\n---\n?(.*)$', text, re.S)
    if not m:
        return None, None, text
    try:
        fm = yaml.safe_load(m.group(1))
    except Exception:
        fm = None
    return m.group(1), fm, m.group(2)


def parent_stem(value):
    """EXACT stem match only — same resolution rule as the site and Obsidian
    (validate_relationships reports near-miss links)."""
    while isinstance(value, list) and value:  # unquoted [[..]] parses as a list
        value = value[0]
    if not value or isinstance(value, list):
        return None
    m = re.search(r'\[\[([^\]|]+)', str(value))
    cand = m.group(1).strip() if m else str(value).strip()
    return cand if cand and cand in stem2path else None


data = {}
parse_failures = []
for stem, f in stem2path.items():
    raw = open(f, encoding="utf-8", errors="replace").read()
    fmtext, fm, body = split_fm(raw)
    if fmtext is not None and not isinstance(fm, dict):
        parse_failures.append(stem)
        continue
    if not fm or fm.get("type") != "person":
        continue
    data[stem] = {
        "path": f, "fmtext": fmtext, "fm": fm, "body": body,
        "father": parent_stem(fm.get("father")),
        "mother": parent_stem(fm.get("mother")),
    }

# pass 1: parent links (definitive)
definitive = {}
conflicts = []
for stem, d in data.items():
    for key, sex in (("father", "M"), ("mother", "F")):
        p = d[key]
        if not p or p not in data:
            continue
        if definitive.get(p, sex) != sex:
            conflicts.append(p)
        definitive[p] = sex
for stem, sex in OVERRIDES.items():
    if stem in data:
        definitive.setdefault(stem, sex)
for p in set(conflicts):
    print(f"CONFLICT: {p} appears as both a father and a mother; left unknown")
    definitive.pop(p, None)


def heuristic_sex(d):
    name = str(d["fm"].get("name", "") or "")
    tokens = [t.strip(".,") for t in name.split() if t.strip(".,")]
    # a. phrases in the name or description — checked FIRST so female evidence
    # outranks a frozen -sson surname (the name check also covers the
    # "Unknown Wife of <Husband>" placeholder naming convention).
    text = (name + " | " + str(d["fm"].get("description", "") or "")).lower()
    f_hit = re.search(r"\b(wife of|widow\b|n[ée]e\b|midwife)", text)
    m_hit = re.search(r"\b(husband of|widower)", text)
    if f_hit and not m_hit:
        return "F"
    if m_hit and not f_hit:
        return "M"
    # b. patronymic -dotter (no male counterpart yet: -sson waits until last)
    last = norm(tokens[-1]) if tokens else ""
    if last.endswith("dotter"):
        return "F"
    # c. given-name dictionary on the first non-title token
    given = [t for t in tokens if norm(t) not in TITLES]
    if given:
        first = norm(given[0])
        if first in FEMALE_NAMES:
            return "F"
        if first in MALE_NAMES:
            return "M"
    # d. patronymic -sson, weakest because frozen surnames sit on women too
    if last.endswith("sson"):
        return "M"
    return None


computed = {}   # stem -> ("M"/"F"/"unknown", pass label)
for stem, d in data.items():
    if stem in definitive:
        computed[stem] = (definitive[stem], "parent-link")
    else:
        h = heuristic_sex(d)
        computed[stem] = (h, "heuristic") if h else ("unknown", "unresolved")


def stored_sex(fm):
    v = fm.get("sex")
    if v is None or str(v).strip() == "":
        return None
    return str(v).strip()


# decide the value each file should hold (stickiness: keep a stored M/F unless
# it contradicts a parent link)
final = {}
pass1_errors = []
for stem, d in data.items():
    want, how = computed[stem]
    have = stored_sex(d["fm"])
    if have in ("M", "F"):
        if how == "parent-link" and have != want:
            pass1_errors.append((stem, have, want))
            final[stem] = want
        else:
            final[stem] = have
    else:
        final[stem] = want

n_p1 = sum(1 for s in computed.values() if s[1] == "parent-link")
n_h = sum(1 for s in computed.values() if s[1] == "heuristic")
unresolved = sorted(s for s, v in final.items() if v == "unknown")
print(f"person files: {len(data)}")
print(f"pass 1 parent-link: {n_p1}   pass 2 heuristic: {n_h}   unknown: {len(unresolved)}")

if pass1_errors:
    print(f"\nstored sex CONTRADICTS a parent link ({len(pass1_errors)}):")
    for stem, have, want in sorted(pass1_errors):
        print(f"   {stem}: stored {have} but is someone's {'father' if want == 'M' else 'mother'}")

if unresolved:
    print(f"\nunknown, needs human review ({len(unresolved)}):")
    for s in unresolved:
        desc = str(data[s]["fm"].get("description", "") or "")[:70]
        print(f"   {s}: {desc}")


def upsert(lines, key, value):
    for i, ln in enumerate(lines):
        if re.match(r'^' + key + r'\s*:', ln):
            lines[i] = f"{key}: {value}".rstrip()
            return lines
    anchor = next((i for i, ln in enumerate(lines) if re.match(r'^life_status\s*:', ln)), None)
    if anchor is None:
        anchor = next((i for i, ln in enumerate(lines) if re.match(r'^born\s*:', ln)), None)
    if anchor is None:
        anchor = next((i for i, ln in enumerate(lines) if re.match(r'^type\s*:', ln)), 0)
    lines.insert(anchor + 1, f"{key}: {value}".rstrip())
    return lines


if CHECK:
    bad = []
    for p in sorted(set(conflicts)):
        # listed as both a father and a mother somewhere — a data error, not
        # something --write can settle, so check must surface it
        bad.append((p, "linked as both father and mother", "resolve the links"))
    for s in parse_failures:
        bad.append((s, "unparseable frontmatter", "fix the YAML"))
    for stem, d in data.items():
        have = stored_sex(d["fm"])
        if have is None:
            bad.append((stem, "missing", final[stem]))
        elif have not in ("M", "F", "unknown"):
            bad.append((stem, f"malformed {have!r}", final[stem]))
        elif have != final[stem]:
            bad.append((stem, f"stored {have}", final[stem]))
    if bad:
        print(f"\n[check] FAIL ({len(bad)}): run --write to fix")
        for stem, problem, want in sorted(bad):
            print(f"   {stem}: {problem} -> {want}")
        sys.exit(1)
    print(f"\n[check] ok: all {len(data)} files carry a consistent sex value")
    sys.exit(0)

if not WRITE:
    print("\n[dry-run] re-run with --write to apply frontmatter changes")
    sys.exit(0)

changed = 0
for stem, d in data.items():
    lines = d["fmtext"].split("\n")
    lines = upsert(lines, "sex", final[stem])
    new_fm = "\n".join(lines)
    if new_fm != d["fmtext"]:
        open(d["path"], "w", encoding="utf-8").write(f"---\n{new_fm}\n---\n{d['body']}")
        changed += 1
print(f"\nfiles updated: {changed}")
