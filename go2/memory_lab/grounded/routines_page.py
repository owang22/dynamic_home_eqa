"""Data for the routine-run results page (2026-11-01).

    python3 routines_page.py OUT_DIR [--world routines1] [--run routines1]

Writes OUT_DIR/data.json: the simulated truth, per patrol and object what the memory shows (landmark in view, object
shown, edits rejected), every edit with its check verdict and before/after thumbnails (rejected seeds too), and each
question with gold, both models' answers, their steps, the pictures they looked at, and grades. Works on partial
runs (missing answers or grades are left out).
"""
import argparse
import base64
import datetime as dt
import io
import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
import grid as G  # noqa: E402
import routines as R  # noqa: E402

QA = G.OUT / "qa"


def thumb(path, w=320, q=72):
    im = Image.open(path).convert("RGB")
    im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def hm(t):
    return dt.datetime.fromtimestamp(t).strftime("%H:%M")


def build(out, world, run):
    root = R.OUT / world
    truth = json.loads((root / "truth.json").read_text())
    patrols = json.loads((root / "patrols.json").read_text())
    jobs = json.loads((root / "jobs.json").read_text())
    by = {r["id"]: r for r in G.records("current_map")}
    fdir = root / "frames"

    def check(fid):
        f = fdir / f"{fid}.check.json"
        return json.loads(f.read_text()) if f.exists() else None

    # calendar: per object x patrol, over the frames the memory kept
    kept = set()
    if (root / "memory.jsonl").exists():
        kept = {json.loads(l)["t"] for l in (root / "memory.jsonl").read_text().splitlines()}
    cal = {}
    for o, (anchor, _) in R.OBJECTS.items():
        row = []
        for k, p in enumerate(patrols):
            t0, t1 = p["start"], p["frames"][-1]["t"]
            there = any(e["obj"] == o and e["since"] < t1 and e["until"] > t0 for e in truth["events"])
            allf = [f for f in p["frames"] if anchor in f["in_view"]]
            fr = [f for f in allf if f["t"] in kept]
            shown = [f for f in fr if o in f["objects"]]
            rejected = [f for f in allf if o in f["objects"] and not (check(f["fid"]) or {}).get("ok", {}).get(o)]
            row.append({"p": k, "there": there, "in_view": len(fr), "shown": len(shown), "rejected": len(rejected),
                        "fids": [f["fid"] for f in allf if o in f["objects"]]})
        cal[o] = row

    # edits
    edits = []
    pat_of = {f["fid"]: (k, f["t"]) for k, p in enumerate(patrols) for f in p["frames"]}
    for fid, j in jobs.items():
        ck = check(fid)
        k, t = pat_of[fid]
        e = {"fid": fid, "patrol": k, "t": t, "objects": j["objects"], "prompt": j["prompt"],
             "orig": thumb(j["path"]), "status": "pending"}
        if ck:
            e.update(ok=ck["ok"], seed=ck["seed"], other=(ck.get("reply") or {}).get("other_changes", ""),
                     verdict=(ck.get("reply") or {}).get("objects", {}),
                     status="pass" if all(ck["ok"].values()) else ("partial" if any(ck["ok"].values()) else "fail"))
            e["final"] = thumb(fdir / f"{fid}.jpg")
            e["tries"] = [thumb(s) for s in sorted(fdir.glob(f"{fid}.s*.jpg")) if s.name != f"{fid}.s{ck['seed']}.jpg"]
        edits.append(e)

    # questions and answers
    qd = json.loads((HERE / "qa" / f"questions_{world}.json").read_text())
    mem = {}
    if (root / "memory.jsonl").exists():
        mem = {r["id"]: r for r in map(json.loads, (root / "memory.jsonl").read_text().splitlines())}
    grades = {}
    gf = QA / run / "grades.jsonl"
    if gf.exists():
        for g in map(json.loads, gf.read_text().splitlines()):
            grades[(g["model"], g["id"])] = g
    hand = {}
    hf = QA / run / "hand_grades.jsonl"
    if hf.exists():
        for g in map(json.loads, hf.read_text().splitlines()):
            hand[(g["model"], g["id"])] = g
    pics = {}
    qs = []
    for q in qd["questions"]:
        ans = {}
        for model in ("sonnet", "qwen27b"):
            f = QA / run / model / f"{q['id']}.json"
            if not f.exists():
                continue
            a = json.loads(f.read_text())
            steps, looked = [], []
            for tr in a.get("trace", []):
                act = None
                try:
                    sys.path.insert(0, str(HERE / "qa"))
                    import qa as Q
                    act = Q.parse_json(tr["reply"])
                except Exception:  # noqa: BLE001
                    pass
                if isinstance(act, dict):
                    if "tool" in act:
                        steps.append(f"{act['tool']} {json.dumps(act.get('args') or {})}")
                    elif "look_at" in act:
                        ids = [str(i) for i in act["look_at"]][:6]
                        looked += [i for i in ids if i in mem]
                        steps.append(f"look at {len(ids)} pictures")
                    elif "answer" in act:
                        steps.append("answer")
            for i in looked:
                if i not in pics and i in mem:
                    r = mem[i]
                    pics[i] = {"src": thumb(r["path"], 240, 68), "time": dt.datetime.fromtimestamp(r["t"]).strftime("%a %m-%d %H:%M")}
            g = grades.get((model, q["id"]), {})
            ans[model] = {"answer": a.get("answer"), "confidence": a.get("confidence"), "turns": a.get("turns"),
                          "seconds": a.get("seconds"), "steps": steps, "looked": looked,
                          "grade": g.get("grade"), "why": g.get("why"),
                          "hand": hand.get((model, q["id"]), {}).get("grade"), "hand_why": hand.get((model, q["id"]), {}).get("why")}
        qs.append({**{k: q[k] for k in ("id", "now", "q", "gold", "key", "kind")}, "answers": ans})

    data = {"world": world, "built": dt.datetime.now().strftime("%a %Y-%m-%d %H:%M"),
            "objects": {o: {"anchor": a, "desc": d} for o, (a, d) in R.OBJECTS.items()},
            "events": [{"obj": e["obj"], "since": e["since"], "until": e["until"], "why": e["why"]} for e in truth["events"]],
            "patrols": [{"start": p["start"], "end": p["frames"][-1]["t"], "n": len(p["frames"]),
                         "real": by[p["frames"][0]["src"]]["time"]} for p in patrols],
            "cal": cal, "edits": edits, "questions": qs, "pics": pics,
            "memory": {"kept": len(kept), "replayed": sum(len(p["frames"]) for p in patrols)}}
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "data.json").write_text(json.dumps(data))
    n = {s: sum(e["status"] == s for e in edits) for s in ("pass", "partial", "fail", "pending")}
    print(f"data.json: {len(edits)} edits {n}, {len(qs)} questions, {len(pics)} pictures, "
          f"{(Path(out) / 'data.json').stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--world", default="routines1")
    ap.add_argument("--run", default="routines1")
    a = ap.parse_args()
    build(a.out, a.world, a.run)
