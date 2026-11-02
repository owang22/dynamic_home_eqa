"""Which tools the bench agent used, and whether it looked up the asked object's place (2026-11-01).

    python3 agent_traces.py [--set text1] [--cond sonnet_agent]
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "qa"))
import bench_qa as BQ  # noqa: E402
import qa as Q  # noqa: E402
import routine_bench as B  # noqa: E402

PLACE = {o: v[0] for o, v in B.OBJECTS.items()}


def analyse(qset, cond):
    qs = {q["id"]: q for q in json.loads((B.OUT / qset / "questions.json").read_text())["questions"]}
    rows = []
    for f in sorted((BQ.OUTQ / qset / cond).glob("*.json")):
        a = json.loads(f.read_text())
        q = qs[a["id"]]
        tools, place_hit = [], False
        for tr in a.get("trace", []):
            act = Q.parse_json(tr["reply"])
            if isinstance(act, dict) and "tool" in act:
                args = act.get("args") or {}
                tools.append(act["tool"])
                if str(args.get("place", "")).replace(" ", "_") == PLACE[q["obj"]]:
                    place_hit = True
        rows.append({"id": a["id"], "kind": q["kind"], "obj": q["obj"], "score": BQ.score(q, a.get("value")), "turns": a.get("turns"),
                     "tools": tools, "place": place_hit, "answered": a.get("answer") is not None})
    n = len(rows)
    print(f"{qset} {cond}: {n} answers, mean score {sum(r['score'] for r in rows) / max(1, n):.2f}, "
          f"no answer {sum(not r['answered'] for r in rows)}")
    print("  tool use:", dict(Counter(t for r in rows for t in r["tools"])))
    for hit in (True, False):
        rs = [r for r in rows if r["place"] == hit]
        if rs:
            print(f"  queried the object's place: {hit}: n={len(rs)} mean {sum(r['score'] for r in rs) / len(rs):.2f}")
    by = defaultdict(list)
    for r in rows:
        by[r["obj"]].append(r["score"])
    print("  by object:", {o: f"{sum(v) / len(v):.2f} (n={len(v)})" for o, v in by.items()})
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="text1")
    ap.add_argument("--cond", default="sonnet_agent")
    a = ap.parse_args()
    analyse(a.set, a.cond)
