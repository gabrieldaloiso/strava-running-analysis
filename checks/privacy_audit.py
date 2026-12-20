"""Search the repo, its history and data/exports for Strava names and descriptions.

Run it with: make privacy
It prints only paths, commits and counts. It never prints a value.
A match is a whole title: it starts and ends on a word boundary, whatever the case and the spacing.
Titles under MIN_LENGTH characters are common words, so they are not searched. Their number is printed.
Ordinary phrases that are also titles go in ALLOWED.
It fails when a title is in a tracked file or in an export. History matches are only reported,
because a new commit cannot remove them.
Text inside compressed files (PDF, images) is not searched.
It also fails when a tracked file or an export holds a private key or a service account key,
and when a public tab breaks the rules of publish.public_problems (run, day, week, session type,
resting or max heart rate, zone limit, VDOT on a dashboard tab).
"""
import io
import json
import re
import subprocess
import sys
import unicodedata
import warnings
from collections import Counter, defaultdict
from pathlib import Path
import duckdb
import openpyxl

from running import athlete, publish

# openpyxl warns about Excel features it cannot read. They do not matter here.
warnings.filterwarnings("ignore", module="openpyxl")

repo = Path(__file__).resolve().parents[1]
MIN_LENGTH = 5
ALLOWED = {"pas assez"}
GENERIC = re.compile(
    r"^((morning|afternoon|evening|night|lunch) run"
    r"|course à pied( (le matin|dans l'après-midi|en soirée|le midi|de nuit|la nuit|nocturne|en matinée))?)$",
    re.I)


def normal(text: str) -> str:
    """Same form for accents, case and spaces, so a title is found however it is written."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().lower()


def title_pattern(title: str) -> re.Pattern:
    """Whole title only: no letter or digit right before or right after it."""
    return re.compile(rf"(?<!\w){re.escape(normal(title))}(?!\w)")


# Self check with invented titles.
assert title_pattern("Sortie  Test").search(normal("une SORTIE\ntest."))
assert not title_pattern("Sortie test").search(normal("sortie testée"))

# The names are read from the raw export only. They never reach the database.
con = duckdb.connect()
con.execute("CREATE TABLE raw_activities AS SELECT * FROM read_csv(?, all_varchar = true, header = true)",
            [str(repo / "data/raw/strava_export/activities.csv")])
values = {}
for col, kind in (("Nom de l'activité", "name"), ("Description de l'activité", "description")):
    rows = con.execute(f'SELECT DISTINCT trim("{col}") FROM raw_activities WHERE trim(coalesce("{col}", \'\')) <> \'\'').fetchall()
    total = len(rows)
    own = [r[0] for r in rows if not GENERIC.match(r[0]) and normal(r[0]) not in ALLOWED]
    kept = [v for v in own if len(normal(v)) >= MIN_LENGTH]
    print(f"{kind}: {total} distinct non empty values, {total - len(own)} generic or allowed ignored, "
          f"{len(own) - len(kept)} under {MIN_LENGTH} characters ignored, {len(kept)} searched")
    for v in kept:
        values[v] = (kind, title_pattern(v))

def texts(path: str, data: bytes):
    """Yield the searchable text of a file version."""
    if path.endswith(".xlsx"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        except Exception:
            yield data.decode("utf-8", "ignore")
            return
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for c in row:
                    if isinstance(c, str):
                        yield c
        return
    text = data.decode("utf-8", "ignore")
    yield text
    if path.endswith((".ipynb", ".json")):
        # JSON can escape accents as \\u00e9, so the decoded strings are searched too.
        try:
            def walk(o):
                if isinstance(o, str):
                    yield o
                elif isinstance(o, dict):
                    for x in o.values():
                        yield from walk(x)
                elif isinstance(o, list):
                    for x in o:
                        yield from walk(x)
            yield "\n".join(walk(json.loads(text)))
        except Exception:
            pass

def count(path, data):
    """Distinct values found in the file, split by kind."""
    found = set()
    for t in texts(path, data):
        text = normal(t)
        found |= {v for v, (_, pattern) in values.items() if pattern.search(text)}
    return Counter(values[v][0] for v in found)

KEY = re.compile(rb'-----BEGIN [A-Z ]*PRIVATE KEY-----|"type"\s*:\s*"service_account"')

def git(*a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, check=True).stdout

print("\n== Part 2.2: tracked files (working tree)")
hits = 0
for path in git("ls-files", "-z").decode().split("\0"):
    if not path:
        continue
    data = (repo / path).read_bytes()
    if KEY.search(data):
        hits += 1
        print(f"  {path}: holds a private key")
    c = count(path, data)
    if c:
        hits += 1
        print(f"  {path}: {sum(c.values())} distinct values ({dict(c)})")
print(f"  files with matches: {hits}")
leaks = hits

print("\n== Part 2.3: git history (every commit, every file version)")
seen = {}
per_commit = defaultdict(list)
commits = git("rev-list", "--all").decode().split()
for sha in commits:
    for line in git("ls-tree", "-r", "-z", sha).decode().split("\0"):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        blob = meta.split()[2]
        if blob not in seen:
            data = git("cat-file", "blob", blob)
            seen[blob] = count(path, data) + (Counter(key=1) if KEY.search(data) else Counter())
        if seen[blob]:
            per_commit[sha].append((path, sum(seen[blob].values())))
for sha in commits:
    if sha in per_commit:
        msg = git("log", "-1", "--format=%h %s", sha).decode().strip()
        print(f"  {msg}")
        for path, n in per_commit[sha]:
            print(f"      {path}: {n} distinct values")
print(f"  commits scanned: {len(commits)}, commits with matches: {len(per_commit)}, blobs scanned: {len(seen)}")

print("\n== Part 2.4: data/exports/")
for p in sorted((repo / "data/exports").rglob("*")):
    if p.is_file():
        c = count(p.name, p.read_bytes()) + (Counter(key=1) if KEY.search(p.read_bytes()) else Counter())
        leaks += bool(c)
        print(f"  {p.relative_to(repo)}: {sum(c.values())} distinct values" + (f" ({dict(c)})" if c else ""))

print("\n== Public tabs: data/exports/public/")
body = athlete.load()
public = {p.name: p.read_text(encoding="utf-8") for p in sorted(publish.PUBLIC.glob("*.csv"))}
broken = {name: publish.public_problems(name, text, body) for name, text in public.items()}
for name in sorted(set(public) ^ set(publish.PUBLIC_FILES)):
    broken[name] = ["missing file" if name in publish.PUBLIC_FILES else "unexpected file"]
broken = {name: problems for name, problems in broken.items() if problems}
for name, problems in broken.items():
    print(f"  {name}: {', '.join(problems)}")
print(f"  tabs checked: {len(public)}, tabs with problems: {len(broken)}")

if leaks or broken:
    sys.exit(f"\nFAIL: {leaks} files contain an activity title or a key, {len(broken)} public tabs break a rule")
print("\nOK: no activity title and no key in the tracked files or in the exports, public tabs clean")
