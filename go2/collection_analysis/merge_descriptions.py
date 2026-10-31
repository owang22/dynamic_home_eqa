"""Fill the live index's missing descriptions from a redescribe.py output file (2026-10-28).

    python3 merge_descriptions.py                       # dry run: counts per day
    python3 merge_descriptions.py --write               # back up index.jsonl, then append the filled records

Only pictures whose current record has no description (seen null, e.g. the vision model was down) get one; records
that already have a description keep it. Each filled record is the old one plus "seen" and "describer", appended to
index.jsonl (the last line per id wins: memory.load()).
"""
import argparse
import collections
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lab_agent"))
import memory as M  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--source", default="qwen3.6-35b-a3b-h100")
ap.add_argument("--write", action="store_true")
a = ap.parse_args()

desc = {}
for l in (M.DATA / f"descriptions_{a.source}.jsonl").read_text().splitlines():
    r = json.loads(l)
    if r.get("seen"):
        desc[r["id"]] = r["seen"]
recs = M.load()
fill, n = [], collections.Counter()
for r in recs:
    if r.get("seen") is None:
        ok = r["id"] in desc
        n[(r["time"][:14], ok)] += 1
        if ok:
            new = {k: v for k, v in r.items() if k != "describe_error"}
            fill.append(dict(new, seen=desc[r["id"]], describer=a.source))
for k in sorted(n):
    print(k[0], "filled" if k[1] else "still missing", n[k])
if a.write and fill:
    bak = M.INDEX.with_name(f"index.jsonl.bak_{time.strftime('%Y-%m-%d_%H%M')}_pre_merge")
    shutil.copy2(M.INDEX, bak)
    for r in fill:
        M.append(r)
    print(f"appended {len(fill)} records; backup {bak}")
