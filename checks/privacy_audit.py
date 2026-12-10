"""Search the repo, its history and data/exports for Strava names and descriptions.

Run it with: make privacy
It prints only paths, commits and counts. It never prints a value.
It is not part of make check: short names also match common words,
so every match needs a human look before it counts as a leak.
"""
import io, json, re, subprocess, warnings
from collections import Counter, defaultdict
from pathlib import Path
import duckdb, openpyxl

# openpyxl warns about Excel features it cannot read. They do not matter here.
warnings.filterwarnings("ignore", module="openpyxl")

repo = Path(__file__).resolve().parents[1]
GENERIC = re.compile(
    r"^((morning|afternoon|evening|night|lunch) run"
    r"|course à pied( (le matin|dans l'après-midi|en soirée|le midi|de nuit|la nuit|nocturne|en matinée))?)$",
    re.I)

# The names are read from the raw export only. They never reach the database.
con = duckdb.connect()
con.execute("CREATE TABLE raw_activities AS SELECT * FROM read_csv(?, all_varchar = true, header = true)",
            [str(repo / "data/raw/strava_export/activities.csv")])
values = {}
for col, kind in (("Nom de l'activité", "name"), ("Description de l'activité", "description")):
    rows = con.execute(f'SELECT DISTINCT trim("{col}") FROM raw_activities WHERE trim(coalesce("{col}", \'\')) <> \'\'').fetchall()
    total = len(rows)
    kept = [r[0] for r in rows if not GENERIC.match(r[0])]
    print(f"{kind}: {total} distinct non empty values, {total - len(kept)} generic ignored, {len(kept)} searched"
          f" (min length {min(map(len, kept)) if kept else 0})")
    for v in kept:
        values[v.lower()] = kind

def texts(path: str, data: bytes):
    """Yield the searchable text of a file version."""
    if path.endswith(".xlsx"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        except Exception:
            yield data.decode("utf-8", "ignore"); return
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
                if isinstance(o, str): yield o
                elif isinstance(o, dict):
                    for x in o.values(): yield from walk(x)
                elif isinstance(o, list):
                    for x in o: yield from walk(x)
            yield "\n".join(walk(json.loads(text)))
        except Exception:
            pass

def count(path, data):
    """Distinct values found in the file, split by kind."""
    found = set()
    for t in texts(path, data):
        low = t.lower()
        found |= {v for v in values if v in low}
    return Counter(values[v] for v in found)

def git(*a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, check=True).stdout

print("\n== Part 2.2: tracked files (working tree)")
hits = 0
for path in git("ls-files", "-z").decode().split("\0"):
    if not path: continue
    c = count(path, (repo / path).read_bytes())
    if c:
        hits += 1
        print(f"  {path}: {sum(c.values())} distinct values ({dict(c)})")
print(f"  files with matches: {hits}")

print("\n== Part 2.3: git history (every commit, every file version)")
seen = {}
per_commit = defaultdict(list)
commits = git("rev-list", "--all").decode().split()
for sha in commits:
    for line in git("ls-tree", "-r", "-z", sha).decode().split("\0"):
        if not line: continue
        meta, path = line.split("\t", 1)
        blob = meta.split()[2]
        if blob not in seen:
            seen[blob] = count(path, git("cat-file", "blob", blob))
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
for p in sorted((repo / "data/exports").iterdir()):
    if p.is_file():
        c = count(p.name, p.read_bytes())
        print(f"  data/exports/{p.name}: {sum(c.values())} distinct values" + (f" ({dict(c)})" if c else ""))
