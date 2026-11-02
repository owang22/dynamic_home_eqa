"""The routine_bench questions under a ladder of conditions, graded by code (2026-11-01).

    python3 bench_qa.py run MODEL COND [--set text1] [--workers 4] [--only KIND,KIND]
    python3 bench_qa.py grade [--set text1]           # prints a table; writes grades.jsonl

Conditions, from most help to least:
  oracle  the patrol log for the asked object's landmark with perfect perception: when it was in view, and in how
          many of those pictures the object was there. Isolates reasoning over the observations.
  desc    the same patrols, but each in-view picture given as the describer's object list (real perception, the
          right pictures handed over). Needs the edit bank (img worlds only).
  agent   qa.py's full tool loop over the rendered memory (real perception, the model finds its own pictures).
Baselines computed from the oracle log, no model: majority (most common gold per question kind) and recency
(the last observed state answers state_now / predict / expected).
Outputs: data/memory_lab/grounded/qa/bench/<set>/<model>_<cond>/<qid>.json
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import qa as Q  # noqa: E402
import routine_bench as B  # noqa: E402

OUTQ = Q.DATA / "qa" / "bench"
LAND = {"backpack": "the couch", "box": "the podium", "umbrella": "the outside door",
        "watering_can": "the fire extinguisher by the stairwell door"}

ROUTINE_HINT = ("Things in this lab often follow weekly routines (the same weekdays, the same time of day), and routines "
                "sometimes break. When the log supports a routine, use it.")

ROUTINE_HINT2 = ("Things in this lab often follow weekly routines (the same weekdays, the same time of day), and routines "
                 "change: when the most recent week contradicts an older pattern, go with the recent one. When the log "
                 "supports a routine, use it.")

CAREFUL = ("Read the whole log before answering. Weigh every entry, not only the most recent ones, and check your answer "
           "against the log once more before you reply.")

ORACLE = """You answer questions about what a Unitree Go2 robot dog saw in a university robotics lab. The dog patrols the lab at set times (weekdays about 10:00 and 16:00, Saturdays 14:00; nothing is recorded outside patrols). Below is a log of every patrol up to now for one spot, {land}: whether that spot was in the camera's view during the patrol, and if so in how many of those pictures {obj} was there. Treat the log as exactly right; when the spot was not in view the log doesn't know what was there.
It is now {now}.

Log:
{log}

Question: {q}
Think it through, then reply with only one JSON object: {{"answer": "<your answer, under 80 words>", "value": ...}}"""

BLIND = """You answer questions about what a Unitree Go2 robot dog saw in a university robotics lab. The dog patrols the lab at set times (weekdays about 10:00 and 16:00, Saturdays 14:00) and has done so since Mon 2026-11-02. You don't have its memory for this question; give your best guess.
It is now {now}.

Question: {q}
Reply with only one JSON object: {{"answer": "<your answer, under 60 words>", "value": ...}}"""

DESC = """You answer questions about what a Unitree Go2 robot dog saw in a university robotics lab. The dog patrols the lab at set times (weekdays about 10:00 and 16:00, Saturdays 14:00; nothing is recorded outside patrols). A vision model wrote a list of the objects in every picture; descriptions can miss things or be wrong. Below, for every patrol up to now, are the pictures in which {land} was in the camera's view, each with the objects the vision model named in it (colour, name, what it is on). Patrols where it was not in view are marked.
It is now {now}.

{log}

Question: {q}
Think it through, then reply with only one JSON object: {{"answer": "<your answer, under 80 words>", "value": ...}}"""


def world(qset, wname):
    return json.loads((B.OUT / qset / f"{wname}.json").read_text())


def desc_log(w, o, now, by):
    """C2: the describer's objects for each kept frame with o's landmark in view (edited frames from the bank)."""
    lines = []
    for p in w["patrols"]:
        if p["start"] > now:
            break
        fr = [f for f in p["frames"] if f["kept"] and o in f["in_view"] and f["t"] <= now]
        lines.append(f"{B.fmt(p['start'])} patrol:" + ("" if fr else f" {LAND[o]} not in view."))
        for f in fr:
            seen = B.seen_for(f, by, w.get("use_bank", False))
            objs = "; ".join(f"{x.get('colour', '')} {x.get('name', '')} on {x.get('on', '')}".strip() for x in seen.get("objects", []))
            lines.append(f"  {B.fmt(f['t'], False)}: {objs}")
    return "\n".join(lines)


def tally(w, o, now):
    c = defaultdict(lambda: [0, 0])
    for v in B.visits(w, o, now):
        c[(v["wd"], v["slot"])][0 if v["state"] else 1] += 1
    return "\n".join(f"  {B.WD[d]} {s}: " + (f"there {c[(d, s)][0]}, not there {c[(d, s)][1]}" if (d, s) in c else "never in view")
                     for d in range(6) for s in (("AM", "PM") if d < 5 else ("PM",)))


PROB = 'In your answer JSON include "value": your probability, from 0 to 1, that it will be there.'


def ask(model, cond, q, w, by):
    now = dt.datetime.strptime(q["now"], "%Y-%m-%d %H:%M").timestamp()
    if cond.endswith("_prob"):                 # same question, a probability instead of yes / no / unsure
        q = dict(q, q=q["q"].split(" In your answer JSON")[0] + " " + PROB)
        cond = cond[:-len("_prob")]
    o = q["obj"]
    name = o.replace("_", " ")
    if cond == "blind":
        prompt = BLIND.format(now=dt.datetime.fromtimestamp(now).strftime("%a %Y-%m-%d %H:%M"), q=q["q"])
    elif cond.startswith("oracle"):
        log = "\n".join(B.oracle_log(w, o, now))
        if cond == "oracle_table":
            log += "\n\nThe same log tallied by weekday and patrol (patrols with the spot in view: object there / not there):\n" + tally(w, o, now)
        prompt = ORACLE.format(land=LAND[o], obj=f"the {name}", now=dt.datetime.fromtimestamp(now).strftime("%a %Y-%m-%d %H:%M"),
                               log=log, q=q["q"])
        if cond == "oracle_hint":
            prompt = prompt.replace("\nIt is now", "\n" + ROUTINE_HINT + "\nIt is now")
        if cond == "oracle_hint2":         # the routine hint plus: routines change, recent weeks win
            prompt = prompt.replace("\nIt is now", "\n" + ROUTINE_HINT2 + "\nIt is now")
        if cond == "oracle_careful":       # control for the hint: as long, says nothing about routines
            prompt = prompt.replace("\nIt is now", "\n" + CAREFUL + "\nIt is now")
    else:
        prompt = DESC.format(land=LAND[o], now=dt.datetime.fromtimestamp(now).strftime("%a %Y-%m-%d %H:%M"),
                             log=desc_log(w, o, now, by), q=q["q"])
    text, meta = Q.MODELS[model](prompt, [], print)
    act = Q.parse_json(text) or {}
    return {"answer": act.get("answer"), "value": act.get("value"), "raw": text[-2000:], "meta": meta}


def run(model, cond, qset, workers, kinds=None, worlds=None):
    qs = json.loads((B.OUT / qset / "questions.json").read_text())["questions"]
    if kinds:
        qs = [q for q in qs if q["kind"] in kinds]
    if worlds:
        qs = [q for q in qs if q["world"] in worlds]
    out = OUTQ / qset / f"{model}_{cond}"
    out.mkdir(parents=True, exist_ok=True)
    ws, by = {}, {r["id"]: r for r in B.recs()}
    if cond in ("agent", "agent_hint", "agent_table", "agent_full"):
        Q.HINT = ROUTINE_HINT if cond == "agent_hint" else ""
        Q.TOOL_TABLE = cond == "agent_table"
        Q.FULL_HISTORY = cond == "agent_full"
        return run_agent(model, qset, qs, out, workers)

    def one(q):
        f = out / f"{q['id']}.json"
        if f.exists():
            return
        if q["world"] not in ws:
            ws[q["world"]] = world(qset, q["world"])
        t0 = time.time()
        for k in range(3):
            try:
                res = ask(model, cond, q, ws[q["world"]], by)
                break
            except Exception as e:  # noqa: BLE001
                print(f"{q['id']}: {str(e)[:160]}", flush=True)
                time.sleep(30)
        else:
            return
        res.update(id=q["id"], seconds=round(time.time() - t0, 1))
        f.write_text(json.dumps(res, indent=1))
        print(f"{time.strftime('%H:%M')} {model} {cond} {q['id']}: {res['value']!r} (gold {q['gold']!r})", flush=True)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, qs))


def run_agent(model, qset, qs, out, workers):
    """qa.py's loop: one memory per world (memory.jsonl rendered by routine_bench memory)."""
    byw = defaultdict(list)
    for q in qs:
        byw[q["world"]].append(q)
    for wname, wq in sorted(byw.items()):
        mem = B.OUT / qset / f"{wname}.memory.jsonl"
        if not mem.exists():
            print(f"{wname}: no memory.jsonl, skipped")
            continue
        Q.use_memory(mem)
        Q.NO_LOOK = not B.json.loads((B.OUT / qset / f"{wname}.json").read_text()).get("use_bank", False)

        def one(q):
            f = out / f"{q['id']}.json"
            if f.exists():
                return
            log = lambda s: print(f"{time.strftime('%H:%M')} {model} {q['id']}: {s}", flush=True)  # noqa: E731
            t0 = time.time()
            try:
                res = Q.answer(model, q, log)
            except Exception as e:  # noqa: BLE001
                log(f"failed: {e}")
                return
            res.update(id=q["id"], seconds=round(time.time() - t0, 1))
            f.write_text(json.dumps(res, indent=1))
            log(f"{res['turns']} turns: {res.get('value')!r} (gold {q['gold']!r})")
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(one, wq))


# ---------------------------------------------------------------- grading
def norm(v):
    return re.sub(r"[^a-z0-9 :\-]", "", str(v).lower().replace("_", " ").replace("can't", "cant")).strip()


def parse_when(v, year=2026):
    m = re.search(r"(\d{1,2})-(\d{1,2})(?:\D+(\d{1,2}):(\d{2}))?", str(v))
    if not m:
        return None
    return dt.datetime(year, int(m.group(1)), int(m.group(2)), int(m.group(3) or 12), int(m.group(4) or 0)).timestamp(), bool(m.group(3))


def score(q, v):
    """1, 0.5 or 0."""
    k, g = q["kind"], q["gold"]
    if v is None:
        return 0.0
    if k == "count_days":
        try:
            n = int(re.search(r"-?\d+", str(v)).group())
        except Exception:  # noqa: BLE001
            return 0.0
        return 1.0 if n == g else 0.5 if abs(n - g) == 1 else 0.0
    if k == "weekday_pattern":
        got = {norm(x)[:3] for x in (v if isinstance(v, list) else re.split(r"[,\s/]+", str(v))) if norm(x)}
        want = {x.lower() for x in g}
        opt = {x.lower() for x in q.get("optional", [])}      # seen on half their dates: either way is right
        if got == want or (want - opt <= got <= want):
            return 1.0
        return 0.5 if want and len(got & want) / len(got | want) >= 0.5 else 0.0
    if k in ("last_seen", "first_seen"):
        if g == "never":
            return 1.0 if "never" in norm(v) else 0.0
        p = parse_when(v)
        if not p:
            return 0.0
        if k == "first_seen":
            return 1.0 if dt.date.fromtimestamp(p[0]).strftime("%a %m-%d") == g else 0.0
        if dt.date.fromtimestamp(p[0]) != dt.date.fromtimestamp(q["gold_t"]):
            return 0.0
        return 1.0 if p[1] and abs(p[0] - q["gold_t"]) <= 30 * 60 else 0.5
    return 1.0 if norm(v) == norm(g) else 0.0


def baseline(q, w, kind_major):
    """Value a rule would give: (majority, recency)."""
    now = dt.datetime.strptime(q["now"], "%Y-%m-%d %H:%M").timestamp()
    vs = B.visits(w, q["obj"], now)
    last = vs[-1]["state"] if vs else None
    today = [v for v in vs if v["date"] == dt.date.fromtimestamp(now).isoformat()]
    rec = {"state_now": ("present" if today[-1]["state"] else "absent") if today else "unknown",
           "predict": "yes" if last else "no", "expected": "expected"}.get(q["kind"], kind_major[q["kind"]])
    freq = sum(v["state"] for v in vs) * 2 > len(vs) if vs else False
    fr = {"predict": "yes" if freq else "no"}.get(q["kind"], rec)
    return kind_major[q["kind"]], rec, fr


def bayes(q, w, eps=0.1, raw=False):
    """Ideal observer for predict / expected: posterior over routines 'there on weekday set S at times T' (S any subset
    of Mon-Sat, T in AM / PM / both), uniform prior, each observation off the routine with probability eps (breaks).
    -> P(there) at the asked weekday and patrol, from observations before `now` (before today for expected)."""
    import itertools
    now = dt.datetime.strptime(q["now"], "%Y-%m-%d %H:%M").timestamp()
    if q["kind"] == "expected":
        day0 = dt.datetime.fromtimestamp(now).replace(hour=0, minute=0).timestamp()
        obs = B.visits(w, q["obj"], day0)
        today = [v for v in B.visits(w, q["obj"], now) if v["t0"] >= day0]
        if not today:
            return None
        target = (today[-1]["wd"], today[-1]["slot"])
    else:
        obs = B.visits(w, q["obj"], now)
        nd = dt.date.fromtimestamp(now) + dt.timedelta(days=1)
        target = (nd.weekday(), "AM" if "10:00" in q["q"] else "PM")
    num = den = 0.0
    for k in range(1, 7):
        for S in itertools.combinations(range(6), k):
            for T in (("AM",), ("PM",), ("AM", "PM")):
                like = 1.0
                for v in obs:
                    pred = v["wd"] in S and v["slot"] in T
                    like *= (1 - eps) if pred == v["state"] else eps
                den += like
                num += like * (target[0] in S and target[1] in T)
    p = num / den if den else 0.5
    if raw:
        return p
    if q["kind"] == "expected":
        st = today[-1]["state"]
        pe = p if st else 1 - p                 # probability the routine predicted what was seen
        return "expected" if pe > 0.65 else "unexpected" if pe < 0.35 else "cant_tell"
    return "yes" if p > 0.65 else "no" if p < 0.35 else "unsure"


def grade(qset):
    qs = {q["id"]: q for q in json.loads((B.OUT / qset / "questions.json").read_text())["questions"]}
    major = {}
    for k in {q["kind"] for q in qs.values()}:
        major[k] = Counter(json.dumps(q["gold"]) for q in qs.values() if q["kind"] == k).most_common(1)[0][0]
        major[k] = json.loads(major[k])
    rows, ws = [], {}
    for q in qs.values():
        ws.setdefault(q["world"], world(qset, q["world"]))
        m, r, fr = baseline(q, ws[q["world"]], major)
        rows.append({"cond": "majority", "id": q["id"], "kind": q["kind"], "score": score(q, m), "value": m})
        rows.append({"cond": "recency", "id": q["id"], "kind": q["kind"], "score": score(q, r), "value": r})
        rows.append({"cond": "frequency", "id": q["id"], "kind": q["kind"], "score": score(q, fr), "value": fr})
        if q["kind"] in ("predict", "expected"):
            bv = bayes(q, ws[q["world"]])
            rows.append({"cond": "bayes", "id": q["id"], "kind": q["kind"], "score": score(q, bv), "value": bv})
    for d in sorted((OUTQ / qset).glob("*_*")):
        if d.name.endswith("_prob"):           # probabilities: scored by brier() instead
            continue
        for f in sorted(d.glob("*.json")):
            a = json.loads(f.read_text())
            if a["id"] in qs:
                q = qs[a["id"]]
                rows.append({"cond": d.name, "id": a["id"], "kind": q["kind"], "score": score(q, a.get("value")), "value": a.get("value")})
    (OUTQ / qset / "grades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    kinds = sorted({q["kind"] for q in qs.values()})
    conds = sorted({r["cond"] for r in rows}, key=lambda c: (c not in ("majority", "recency", "frequency", "bayes"), c))
    print(f"{'cond':22s} {'all':>9s} " + " ".join(f"{k[:9]:>9s}" for k in kinds))
    for c in conds:
        rs = [r for r in rows if r["cond"] == c]
        cell = lambda xs: f"{sum(x['score'] for x in xs) / len(xs):5.2f}/{len(xs):<3d}" if xs else " " * 9  # noqa: E731
        print(f"{c:22s} {cell(rs)} " + " ".join(cell([r for r in rs if r["kind"] == k]) for k in kinds))



def brier(qset, cond, kinds=("predict", "predict_shift")):
    """Mean squared error of the stated probability against what really happened (truth) and against the memory's
    gold; plus a reliability table in thirds."""
    qs = {q["id"]: q for q in json.loads((B.OUT / qset / "questions.json").read_text())["questions"]}
    rows = []
    if cond == "bayes":
        ws = {}
        for q in qs.values():
            if q["kind"] == "predict" and q["kind"] in kinds:
                ws.setdefault(q["world"], world(qset, q["world"]))
                rows.append((bayes(q, ws[q["world"]], raw=True), q.get("truth") == "yes", q["gold"] == "yes"))
    for f in sorted((OUTQ / qset / cond).glob("*.json")) if cond != "bayes" else []:
        a = json.loads(f.read_text())
        q = qs[a["id"]]
        if q["kind"] not in kinds:
            continue
        try:
            p = float(a.get("value"))
        except (TypeError, ValueError):
            continue
        rows.append((min(1, max(0, p)), q.get("truth") == "yes", q["gold"] == "yes"))
    if not rows:
        return None
    bins = []
    for lo, hi in ((0, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1.01)):
        b = [r for r in rows if lo <= r[0] < hi]
        bins.append({"range": f"{lo:.2f}-{min(hi, 1):.2f}", "n": len(b), "mean_p": round(sum(r[0] for r in b) / len(b), 2) if b else None,
                     "truth_rate": round(sum(r[1] for r in b) / len(b), 2) if b else None})
    return {"n": len(rows), "brier_truth": round(sum((p - t) ** 2 for p, t, _ in rows) / len(rows), 3),
            "brier_gold": round(sum((p - g) ** 2 for p, _, g in rows) / len(rows), 3),
            "middle_share": round(sum(1 for p, *_ in rows if 0.35 <= p <= 0.65) / len(rows), 2), "bins": bins}


def summary(sets=("text1", "text2", "text3", "text1p", "text3p", "text2b")):
    """summary.json for the page: per set x condition x kind, mean score with a world-clustered bootstrap 95% CI; for
    predict questions, which rule each committed answer agrees with."""
    import random as _r
    out = {}
    for qset in sets:
        if not (OUTQ / qset / "grades.jsonl").exists():
            continue
        qs = {q["id"]: q for q in json.loads((B.OUT / qset / "questions.json").read_text())["questions"]}
        rows = [json.loads(l) for l in (OUTQ / qset / "grades.jsonl").read_text().splitlines()]
        res = {}
        for c in sorted({r["cond"] for r in rows}):
            rs = [r for r in rows if r["cond"] == c]
            cell = {}
            for k in ["all"] + sorted({r["kind"] for r in rs}):
                xs = [r for r in rs if k == "all" or r["kind"] == k]
                byw = defaultdict(list)
                for r in xs:
                    byw[qs[r["id"]]["world"]].append(r["score"])
                ws = list(byw)
                rng = _r.Random(0)
                boots = []
                for _ in range(1000):
                    pick = [rng.choice(ws) for _ in ws]
                    v = [s for w in pick for s in byw[w]]
                    boots.append(sum(v) / len(v))
                boots.sort()
                cell[k] = {"n": len(xs), "mean": round(sum(r["score"] for r in xs) / len(xs), 3),
                           "lo": round(boots[25], 3), "hi": round(boots[975], 3)}
            pr = [r for r in rs if r["kind"] in ("predict", "predict_shift")]
            follow = Counter()
            for r in pr:
                q, v = qs[r["id"]], norm(r["value"])
                alt = q.get("recency") if q["kind"] == "predict" else q.get("old_schedule")
                if v not in ("yes", "no"):
                    follow["unsure"] += 1
                elif v == q["gold"] and v == alt:
                    follow["both"] += 1
                elif v == q["gold"]:
                    follow["pattern"] += 1
                elif v == alt:
                    follow["recency" if q["kind"] == "predict" else "old schedule"] += 1
                else:
                    follow["other"] += 1
            cell["predict_follows"] = dict(follow)
            res[c] = cell
        out[qset] = res
    (OUTQ / "summary.json").write_text(json.dumps(out, indent=1))
    for qset, res in out.items():
        print(qset)
        for c, cell in res.items():
            print(f"  {c:22s} all {cell['all']['mean']:.2f} [{cell['all']['lo']:.2f},{cell['all']['hi']:.2f}] n={cell['all']['n']}  predict: {cell['predict_follows']}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "grade", "summary"])
    ap.add_argument("model", nargs="?", choices=list(Q.MODELS))
    ap.add_argument("cond", nargs="?", choices=["blind", "oracle", "oracle_hint", "oracle_hint2", "oracle_careful", "oracle_table", "oracle_prob", "oracle_hint_prob", "desc", "agent", "agent_hint", "agent_table", "agent_full"])
    ap.add_argument("--set", default="text1")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="", help="question kinds")
    ap.add_argument("--worlds", default="", help="e.g. w01,w02")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.model, a.cond, a.set, a.workers, set(filter(None, a.only.split(","))), set(filter(None, a.worlds.split(","))))
    elif a.cmd == "grade":
        grade(a.set)
    else:
        summary()
