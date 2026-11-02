"""Data for the routine_bench sections of the routine page (2026-11-01).

    python3 bench_page.py OUT_DIR       # writes OUT_DIR/bench.json

Reads the bench grades (qa/bench/<set>/grades.jsonl, regraded here), the audit files, and the literature list.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "qa"))
import bench_qa as BQ  # noqa: E402
import routine_bench as B  # noqa: E402

SETS = {"text1": "8 worlds, two weeks", "text2": "8 worlds, schedule changes in week 2", "text3": "8 worlds, four weeks",
        "text1p": "every prediction in the two-week worlds", "text3p": "every prediction in the four-week worlds",
        "text2b": "24 worlds with a schedule change"}
COND = {"majority": "Most common answer", "recency": "Last state seen", "frequency": "Seen more often than not",
        "sonnet_blind": "Sonnet, no memory", "sonnet_agent": "Sonnet agent, own tools",
        "sonnet_agent_hint": "Sonnet agent + routine hint", "sonnet_agent_table": "Sonnet agent + patrol table tool",
        "sonnet_agent_full": "Sonnet agent, full-history tools",
        "sonnet_desc": "Sonnet, describer's lists for the spot", "sonnet_oracle": "Sonnet, perfect patrol log",
        "sonnet_oracle_table": "Sonnet, log + weekday tally", "sonnet_oracle_hint": "Sonnet, log + routine hint",
        "sonnet_oracle_careful": "Sonnet, log + 'weigh every entry'",
        "sonnet_oracle_hint2": "Sonnet, log + 'routines change' hint", "opus_oracle_hint2": "Opus, log + 'routines change' hint",
        "opus_oracle": "Opus, perfect patrol log", "opus_oracle_hint": "Opus, log + routine hint",
        "bayes": "Ideal observer (weekday x time rules)",
        "haiku_oracle": "Haiku, perfect patrol log", "haiku_oracle_hint": "Haiku, log + routine hint", "qwen27b_oracle": "Qwen3.8-27B, perfect patrol log",
        "qwen27b_oracle_table": "Qwen3.8-27B, log + tally", "qwen27b_oracle_hint": "Qwen3.8-27B, log + hint"}


def predict_split(qset, cond, qs, rows):
    out = defaultdict(Counter)
    for r in rows:
        if r["cond"] != cond or r["kind"] not in ("predict", "predict_shift"):
            continue
        q = qs[r["id"]]
        v = BQ.norm(r["value"])
        if q["kind"] == "predict":
            grp = "conflict" if q.get("conflict") else "agree"
            lab = ("right" if v == q["gold"] else "recency" if v == q.get("recency") else "other") if v in ("yes", "no") else "unsure"
        else:
            grp = "old_broken" if q["gold"] == "no" else "old_intact"
            lab = ("right" if v == q["gold"] else "old schedule" if v == "yes" else "other") if v in ("yes", "no") else "unsure"
        out[f"{q['kind']}:{grp}"][lab] += 1
    return {k: dict(v) for k, v in out.items()}


LADDER = ["majority", "recency", "sonnet_blind", "sonnet_agent", "sonnet_agent_full", "sonnet_agent_table", "sonnet_agent_hint", "sonnet_desc",
          "sonnet_oracle", "sonnet_oracle_table", "sonnet_oracle_hint", "qwen27b_oracle"]


def ladder(qset="text1", base="sonnet_agent"):
    """Every condition scored on the same questions: the ones the base condition (the slowest, the agent) answered."""
    import random
    qs = {q["id"]: q for q in json.loads((B.OUT / qset / "questions.json").read_text())["questions"]}
    rows = [json.loads(l) for l in (BQ.OUTQ / qset / "grades.jsonl").read_text().splitlines()]
    by = defaultdict(dict)
    for r in rows:
        by[r["cond"]][r["id"]] = r["score"]
    common = set(by.get(base, {}))
    out = []
    for c in LADDER:
        if c not in by or not common or not common <= set(by[c]):
            continue
        ids = sorted(common)
        byw = defaultdict(list)
        for i in ids:
            byw[qs[i]["world"]].append(by[c][i])
        ws, rng, boots = list(byw), random.Random(0), []
        for _ in range(1000):
            v = [x for w in (rng.choice(ws) for _ in ws) for x in byw[w]]
            boots.append(sum(v) / len(v))
        boots.sort()
        kinds = defaultdict(list)
        for i in ids:
            kinds[qs[i]["kind"]].append(by[c][i])
        out.append({"cond": c, "label": COND.get(c, c), "n": len(ids), "mean": round(sum(by[c][i] for i in ids) / len(ids), 3),
                    "lo": round(boots[25], 3), "hi": round(boots[975], 3),
                    "kinds": {k: round(sum(v) / len(v), 3) for k, v in kinds.items()},
                    "kind_n": {k: len(v) for k, v in kinds.items()}})
    return {"set": qset, "worlds": sorted({qs[i]["world"] for i in common}), "n": len(common), "rows": out}


def shift_truth(qset="text2b"):
    """Shift predictions scored against what really happened (the memory can't settle most of them): per condition,
    committed and right, committed and wrong, unsure."""
    f = B.OUT / qset / "questions.json"
    if not f.exists():
        return {}
    qs = {q["id"]: q for q in json.loads(f.read_text())["questions"] if q["kind"] == "predict_shift"}
    out = {"n": len(qs), "truth_yes": sum(q["truth"] == "yes" for q in qs.values()), "conds": {}}
    for c in ("sonnet_oracle", "sonnet_oracle_hint", "sonnet_oracle_hint2", "opus_oracle", "opus_oracle_hint2", "qwen27b_oracle", "qwen27b_oracle_hint"):
        cnt = Counter()
        for i, q in qs.items():
            a = BQ.OUTQ / qset / c / f"{i}.json"
            if a.exists():
                v = BQ.norm(json.loads(a.read_text()).get("value"))
                cnt["unsure" if v not in ("yes", "no") else "right" if v == q["truth"] else
                    "old schedule" if v == "yes" else "other"] += 1
        if cnt:
            out["conds"][c] = {"label": COND.get(c, c), "c": dict(cnt)}
    return out


def examples():
    """A few answers worth reading, picked by id."""
    pick = [("text1", "w02_backpack_predict", ["sonnet_oracle", "sonnet_oracle_hint"]),
            ("text2", "w03_backpack_predict_shift_Fri", ["sonnet_oracle", "sonnet_oracle_hint"]),
            ("text1", "w02_box_count_days", ["sonnet_oracle", "sonnet_desc"])]
    out = []
    for qset, qid, conds in pick:
        qs = {q["id"]: q for q in json.loads((B.OUT / qset / "questions.json").read_text())["questions"]}
        if qid not in qs:
            continue
        q = qs[qid]
        ans = {}
        for c in conds:
            f = BQ.OUTQ / qset / c / f"{qid}.json"
            if f.exists():
                a = json.loads(f.read_text())
                ans[c] = {"value": a.get("value"), "answer": a.get("answer"), "score": BQ.score(q, a.get("value"))}
        w = BQ.world(qset, q["world"])
        import datetime as dt
        now = dt.datetime.strptime(q["now"], "%Y-%m-%d %H:%M").timestamp()
        out.append({"set": qset, "id": qid, "now": q["now"], "q": q["q"].split(" In your answer JSON")[0], "gold": q["gold"],
                    "routine": w["spec"][q["obj"]], "log": [l for l in B.oracle_log(w, q["obj"], now) if "not in view" not in l],
                    "answers": ans})
    return out


def build(out):
    for s in SETS:
        if (B.OUT / s / "questions.json").exists():
            BQ.grade(s)
    summ = BQ.summary(tuple(SETS))
    sets = {}
    for s, label in SETS.items():
        qf = B.OUT / s / "questions.json"
        if not qf.exists() or s not in summ:
            continue
        qs = {q["id"]: q for q in json.loads(qf.read_text())["questions"]}
        rows = [json.loads(l) for l in (BQ.OUTQ / s / "grades.jsonl").read_text().splitlines()]
        sets[s] = {"label": label, "n_questions": len(qs), "kinds": dict(Counter(q["kind"] for q in qs.values())),
                   "conds": {c: {**v, "label": COND.get(c, c), "predict_split": predict_split(s, c, qs, rows)}
                             for c, v in summ[s].items()}}
    au = B.G.OUT / "audit"
    mentions = json.loads((au / "mentions.json").read_text()) if (au / "mentions.json").exists() else {}
    det = [json.loads(l) for l in (au / "detect.jsonl").read_text().splitlines()] if (au / "detect.jsonl").exists() else []
    detect = {"edited": sum(r["kind"] == "edited" for r in det), "unedited": sum(r["kind"] == "unedited" for r in det),
              "edited_flagged": sum(r["kind"] == "edited" and bool(r.get("edited")) for r in det),
              "unedited_flagged": sum(r["kind"] == "unedited" and bool(r.get("edited")) for r in det)}
    lit = json.loads((Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "lit_papers.json").read_text())
    bank = Counter(B.bank_state().values()) if (B.BANK / "jobs.json").exists() else {}
    cal = []
    for qset, kinds, label in (("text1p", ("predict",), "stable routines, two weeks"), ("text2b", ("predict_shift",), "after a schedule change")):
        for c, lab in (("bayes", "Ideal observer"), ("sonnet_oracle_prob", "Sonnet, perfect log"), ("sonnet_oracle_hint_prob", "Sonnet, log + routine hint")):
            if (B.OUT / qset / "questions.json").exists():
                r = BQ.brier(qset, c, kinds)
                if r:
                    cal.append({"set": label, "cond": lab, **r})
    data = {"ladder": ladder(), "shift_truth": shift_truth(), "calibration": cal, "sets": sets, "audit": {"mentions": mentions, "detect": detect}, "lit": lit, "examples": examples(),
            "bank": dict(bank)}
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "bench.json").write_text(json.dumps(data, indent=1))
    print("bench.json written", {s: len(v["conds"]) for s, v in sets.items()})


if __name__ == "__main__":
    build(sys.argv[1])
