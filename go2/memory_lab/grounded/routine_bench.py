"""Many routine worlds on one bank of edits, programmatic questions, and a ladder of conditions (2026-11-01).

    python3 routine_bench.py bank                     # edit every frame that shows a landmark, once per landmark's object (resumable)
    python3 routine_bench.py worlds --n 8             # random routine worlds: truth, patrols, observation log
    python3 routine_bench.py questions                # templated questions with gold computed from what the memory shows
    python3 routine_bench.py memory --world w01       # memory.jsonl for qa.py (needs the bank)

routines1 had nine hand-written questions on one world, so a single slip moved a score by 11 points, and nothing said
whether a wrong answer came from the picture describer, from finding the right pictures, or from reasoning over them.
Here the image edits are made once per (frame, object) for every replayed frame where the object's landmark is in view,
so any schedule over the same 22 recorded patrols can be rendered without new edits: a world is just a calendar.
Frames whose edit never passed the check are left out of every world, whatever the object is doing then, so the gaps
in the memory carry no hint of the truth (routines1 dropped them only when the object was there).

Questions come from templates and their gold is computed from the observation log: which kept frames show each
landmark, and whether the object was there in them. Every answer carries a structured value, graded by code.
"""
import argparse
import datetime as dt
import json
import random
import shutil
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
import anchored_edit as AE  # noqa: E402
import grid as G  # noqa: E402
import memory as M  # noqa: E402
import routines as R  # noqa: E402
import visibility as V  # noqa: E402

OUT = G.OUT / "routine_bench"
BANK = OUT / "bank"
START, DAYS, PATROLS = R.START, R.DAYS, R.PATROLS
LASTW = DAYS - 7                              # first day of the last week: where breaks and predictions go
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# object -> (landmark, words the describer uses for the landmark, how to draw the object there, how questions name it)
OBJECTS = {
    "backpack": ("sofa", ("couch", "sofa"), R.OBJECTS["backpack"][1], "the red and black backpack on the couch"),
    "box": ("podium", ("podium",), R.OBJECTS["box"][1], "a cardboard delivery box on the floor by the podium"),
    "umbrella": ("door_outside", ("door",), R.OBJECTS["umbrella"][1], "the dark blue umbrella by the outside door"),
    "watering_can": ("door_stairwell", ("fire extinguisher",),
                     "a green plastic watering can standing on the floor right below the red fire extinguisher, against "
                     "the wall, scaled to match the fire extinguisher", "the green watering can under the fire extinguisher"),
}
CHECK_OBJECTS = {o: (v[0], v[2]) for o, v in OBJECTS.items()}
PLACES = {k: ((p["target"]["x"], p["target"]["y"]) if p.get("target") else (p["x"], p["y"])) for k, p in M.places().items()}


def recs():
    return sorted(G.records("current_map"), key=lambda r: r["t"])


_NEAR = {}


def in_view(r, o):
    """The object's landmark is in the frame: the describer named it and its map spot is within MAX_ANCHOR_M in view."""
    anchor, words = OBJECTS[o][:2]
    if not any(any(k in x.get("name", "").lower() for k in words) for x in AE.objects(r)):
        return False
    if anchor not in _NEAR:
        _NEAR[anchor] = {i for i, d, *_ in V.seen_by(*PLACES[anchor], G.records("current_map")) if d <= R.MAX_ANCHOR_M}
    return r["id"] in _NEAR[anchor]


def bank_jobs():
    used = {r["id"] for c in R.chunks(recs()) for r in c}
    return {f"{r['id']}_{o}": {"src": r["id"], "path": r["path"], "obj": o,
                               "prompt": f"Add {OBJECTS[o][2]}. Keep everything else in the picture exactly the same, same lighting and camera."}
            for r in recs() if r["id"] in used for o in OBJECTS if in_view(r, o)}


def bank(steps=40, tries=3, workers=2):
    """Edit + Sonnet check (+ retries) + blind description, for every job. routines1's single-object edits are reused."""
    import plant as P
    fr = BANK / "frames"
    fr.mkdir(parents=True, exist_ok=True)
    jobs = bank_jobs()
    old = R.OUT / "routines1" / "frames"
    for k in jobs:
        if not (fr / f"{k}.check.json").exists() and (old / f"{k}.check.json").exists():
            for f in old.glob(f"{k}.*"):
                shutil.copy2(f, fr / f.name)
    (BANK / "jobs.json").write_text(json.dumps(jobs, indent=1))
    todo = [(k, j) for k, j in jobs.items() if not (fr / f"{k}.check.json").exists()]
    print(f"{len(jobs)} bank jobs {dict(Counter(j['obj'] for j in jobs.values()))}; {len(todo)} to edit", flush=True)

    def one(kj):
        k, j = kj
        t0, best = time.time(), None
        for seed in range(1, tries + 1):
            cand = fr / f"{k}.s{seed}.jpg"
            try:
                if not cand.exists():
                    while True:
                        try:
                            img, _ = AE.edit(j["path"], j["prompt"], steps, seed=seed)
                            break
                        except RuntimeError as e:          # two hours without a free GPU: keep waiting
                            print(f"{time.strftime('%H:%M')} {k}: {e}, still waiting", flush=True)
                    cand.write_bytes(img)
                ok, raw, _ = R.check(j["path"], cand, [j["obj"]], CHECK_OBJECTS)
            except Exception as e:  # noqa: BLE001
                print(f"{time.strftime('%H:%M:%S')} {k} seed {seed} failed: {str(e)[:120]}", flush=True)
                continue
            if best is None or ok[j["obj"]]:
                best = (cand, ok, raw, seed)
            if ok[j["obj"]]:
                break
        if best is None:
            return
        cand, ok, raw, seed = best
        (fr / f"{k}.jpg").write_bytes(cand.read_bytes())
        if ok[j["obj"]] and not (fr / f"{k}.json").exists():
            for n in range(60):
                try:
                    (fr / f"{k}.json").write_text(json.dumps(P.describe_jpg((fr / f"{k}.jpg").read_bytes())))
                    break
                except Exception as e:  # noqa: BLE001
                    time.sleep(120 if "503" in str(e) else 20)
        (fr / f"{k}.check.json").write_text(json.dumps({"seed": seed, "ok": ok, "reply": raw}))
        print(f"{time.strftime('%H:%M:%S')} {k} {time.time() - t0:.0f} s seed {seed} {ok}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    status()


def bank_state():
    """(src, obj) -> 'ok' | 'rejected' | 'pending'."""
    fr = BANK / "frames"
    out = {}
    for k, j in json.loads((BANK / "jobs.json").read_text()).items():
        ck = fr / f"{k}.check.json"
        if not ck.exists():
            out[(j["src"], j["obj"])] = "pending"
        else:
            ok = json.loads(ck.read_text())["ok"][j["obj"]] and (fr / f"{k}.json").exists()
            out[(j["src"], j["obj"])] = "ok" if ok else "rejected"
    return out


def status():
    st = bank_state()
    c = defaultdict(Counter)
    for (_, o), s in st.items():
        c[o][s] += 1
    for o in OBJECTS:
        print(f"  {o:13s} {dict(c[o])}")


# ---------------------------------------------------------------- worlds
ROUTINES = ["weekly_days", "weekly_pm", "mornings", "arrival", "irregular"]


def at(day, hm, jitter=0, rng=None):
    return R.at(day, hm, jitter, rng)


def gen_world(seed, shift=False):
    """Each of the four objects gets a different kind of routine; weekly ones get a break in week 2 (or not).
    -> truth {spec: {obj: {...}}, events: [{obj, since, until, why}]}"""
    rng = random.Random(seed)
    objs = list(OBJECTS)
    kinds = rng.sample(ROUTINES, len(objs))
    if shift:                                 # the two most-viewed landmarks change weekdays from week 2
        kinds = ["shift", "shift"] + rng.sample([k for k in ROUTINES if k != "irregular"], 2)
    spec, ev = {}, []

    def add(o, d0, h0, d1, h1, why, j0=20, j1=20):
        ev.append({"obj": o, "since": at(d0, h0, j0, rng), "until": at(d1, h1, j1, rng), "why": why})

    for o, kind in zip(objs, kinds):
        s = {"kind": kind}
        if kind in ("weekly_days", "weekly_pm"):
            days = sorted(rng.sample(range(5), rng.choice([2, 3])))
            brk = rng.choice(["miss", "extra", "none"] + (["overstay"] if kind == "weekly_pm" else []))
            s.update(weekdays=[WD[d] for d in days], brk=brk)
            if brk == "miss":
                s["brk_day"] = LASTW + rng.choice(days)
            elif brk == "extra":
                s["brk_day"] = LASTW + rng.choice([d for d in range(5) if d not in days])
            elif brk == "overstay":
                s["brk_day"] = LASTW + rng.choice([d for d in days if d < 4] or days)
            for d in range(DAYS):
                wd = (START + dt.timedelta(days=d)).weekday()
                on = (wd in days and not (brk == "miss" and d == s.get("brk_day"))) or (brk == "extra" and d == s.get("brk_day"))
                if not on:
                    continue
                if kind == "weekly_days":
                    add(o, d, "08:45", d, "17:50", "weekly")
                else:          # delivered late morning, taken away early next morning (before the 10:00 patrol)
                    stay = 2 if (brk == "overstay" and d == s["brk_day"]) else 1
                    add(o, d, "11:45", d + stay, "08:00", "delivery" + (", left an extra day" if stay > 1 else ""), 30, 20)
        elif kind == "shift":
            a = sorted(rng.sample(range(5), 3))
            b = sorted(rng.sample([d for d in range(5) if d not in a], 2) + rng.sample(a, rng.choice([0, 1])))
            s.update(week1=[WD[d] for d in a], week2=[WD[d] for d in b])
            for d in range(DAYS):
                wd = (START + dt.timedelta(days=d)).weekday()
                if wd in (a if d < 7 else b):
                    add(o, d, "08:45", d, "17:50", "schedule " + ("before" if d < 7 else "after") + " the change")
        elif kind == "mornings":
            brk = rng.choice(["stays", "miss", "none"])
            bd = LASTW + rng.randrange(5)
            s.update(brk=brk, brk_day=bd)
            for d in range(DAYS):
                if (START + dt.timedelta(days=d)).weekday() > 4 or (brk == "miss" and d == bd):
                    continue
                add(o, d, "08:30", d, "18:00" if (brk == "stays" and d == bd) else "12:30", "mornings")
        elif kind == "arrival":
            k = rng.randrange(1, 8)
            leave = rng.choice([None, min(DAYS - 2, k + rng.randrange(3, 7))])
            s.update(day=k, leave=leave)
            if leave is None:
                add(o, k, "12:30", DAYS, "00:00", "arrived, stays", 150, 0)
            else:
                add(o, k, "12:30", leave, "12:30", "arrived, left later", 150, 150)
        else:
            on = [d for d in range(DAYS) if (START + dt.timedelta(days=d)).weekday() <= 5 and rng.random() < 0.4]
            s.update(days=on)
            for d in on:
                add(o, d, "09:30", d, "17:00", "irregular", 30, 40)
        spec[o] = s
    return {"seed": seed, "spec": spec, "events": ev}


def present(ev, t):
    return {e["obj"] for e in ev if e["since"] <= t < e["until"]}


def slot_name(t):
    h = dt.datetime.fromtimestamp(t).hour
    return "AM" if h < 12 else "PM"


def render(world_seed, use_bank, shift=False):
    """Patrols for one world: each recorded chunk replayed at one simulated patrol time (order from the seed), every
    frame with the objects whose landmark is in view and those present. Frames left out of memory: an anchor in view
    by geometry but not by description (ambiguous), and, with use_bank, any frame whose edit for an in-view object
    isn't 'ok'."""
    w = gen_world(world_seed, shift)
    rs = recs()
    cs = R.chunks(rs)
    slots = [at(d, hm) for d in range(DAYS) for hm in PATROLS[(START + dt.timedelta(days=d)).weekday()]]
    order, rr = [], random.Random(1000 + world_seed)
    while len(order) < len(slots):                # more patrols than recorded chunks (worlds over two weeks): reuse
        extra = list(range(len(cs)))
        rr.shuffle(extra)
        order += extra
    geo = {o: {i for i, *_ in V.seen_by(*PLACES[OBJECTS[o][0]], G.records("current_map"))} for o in OBJECTS}
    st = bank_state() if use_bank else {}
    patrols = []
    for n, s in enumerate(slots):
        c = cs[order[n]]
        frames = []
        for r in c:
            t = s + (r["t"] - c[0]["t"])
            iv = [o for o in OBJECTS if in_view(r, o)]
            amb = any(r["id"] in geo[o] and o not in iv for o in OBJECTS)
            bad = use_bank and any(st.get((r["id"], o)) != "ok" for o in iv)
            frames.append({"src": r["id"], "t": round(t, 2), "in_view": iv, "objects": sorted(present(w["events"], t) & set(iv)),
                           "kept": not (amb or bad)})
        patrols.append({"start": s, "chunk": order[n], "frames": frames})
    w["patrols"] = patrols
    return w


def visits(w, o, now):
    """Patrols (before now) in which o's landmark was in view in kept frames: [{t0, t1, n, k, state, slot, date}]."""
    out = []
    for p in w["patrols"]:
        fr = [f for f in p["frames"] if f["kept"] and o in f["in_view"] and f["t"] <= now]
        if not fr:
            continue
        k = sum(o in f["objects"] for f in fr)
        out.append({"t0": fr[0]["t"], "t1": fr[-1]["t"], "n": len(fr), "k": k, "state": k * 2 > len(fr),
                    "slot": slot_name(p["start"]), "date": dt.datetime.fromtimestamp(p["start"]).date().isoformat(),
                    "wd": dt.datetime.fromtimestamp(p["start"]).weekday(), "last_present": max((f["t"] for f in fr if o in f["objects"]), default=None)})
    return out


def fmt(t, date=True):
    return dt.datetime.fromtimestamp(t).strftime("%a %m-%d %H:%M" if date else "%H:%M")


def day_label(iso):
    return dt.date.fromisoformat(iso).strftime("%a %m-%d")


def oracle_log(w, o, now):
    """C1 text: every patrol up to now, whether o's landmark was in view and whether o was there (perfect perception)."""
    land = OBJECTS[o][3].split(" on ")[-1].split(" by ")[-1].split(" under ")[-1]
    lines = []
    vs = {v["t0"]: v for v in visits(w, o, now)}
    for p in w["patrols"]:
        if p["start"] > now:
            break
        fr = [f for f in p["frames"] if f["kept"] and f["t"] <= now]
        head = f"{fmt(p['start'])}-{fmt(fr[-1]['t'] if fr else p['start'], False)} patrol:"
        v = next((v for t, v in vs.items() if p["frames"][0]["t"] <= t <= p["frames"][-1]["t"]), None)
        if not v:
            lines.append(f"{head} {land} not in view.")
        else:
            lines.append(f"{head} {land} in view {fmt(v['t0'], False)}-{fmt(v['t1'], False)} ({v['n']} pictures); "
                         f"the {o.replace('_', ' ')} was there in {v['k']} of them.")
    return lines


def set_days(n):
    global DAYS, LASTW, END
    DAYS, LASTW, END = n, n - 7, at(n - 2, "18:00")


def worlds(n, use_bank, name, shift=False):
    root = OUT / name
    root.mkdir(parents=True, exist_ok=True)
    for s in range(1, n + 1):
        w = render(s + (100 if shift else 0), use_bank, shift)
        (root / f"w{s:02d}.json").write_text(json.dumps(w))
        kept = sum(f["kept"] for p in w["patrols"] for f in p["frames"])
        nv = {o: len(visits(w, o, 1e12)) for o in OBJECTS}
        print(f"w{s:02d}: {kept} kept frames; patrols with landmark in view {nv}; {json.dumps(w['spec'])}")


# ---------------------------------------------------------------- memory for qa.py
INJECT = {"backpack": {"name": "backpack", "colour": "red and black", "on": "couch"},
          "box": {"name": "cardboard box", "colour": "brown", "on": "floor"},
          "umbrella": {"name": "umbrella", "colour": "dark blue", "on": "floor"},
          "watering_can": {"name": "watering can", "colour": "green", "on": "floor"}}


def seen_for(f, by, use_bank):
    """The description qa.py sees for a kept frame: the bank's blind description of the edit (use_bank), or, for
    text worlds, the real description with the object written in next to its landmark (perfect perception of the
    planted object, the real describer for everything else)."""
    seen = by[f["src"]].get("seen") or {}
    if not f["objects"]:
        return seen
    if use_bank:
        return json.loads((BANK / "frames" / f"{f['src']}_{f['objects'][0]}.json").read_text())
    seen = json.loads(json.dumps(seen))
    for o in f["objects"]:
        lm = next((x for x in seen.get("objects", []) if any(k in x.get("name", "").lower() for k in OBJECTS[o][1])), {})
        seen.setdefault("objects", []).append(dict(INJECT[o], across=lm.get("across", 0.5)))
    return seen


def memory(name, wname, use_bank):
    """<set>/<world>.memory.jsonl: kept frames at their simulated times, ids made from those times (as live ids are)."""
    w = json.loads((OUT / name / f"{wname}.json").read_text())
    by = {r["id"]: r for r in recs()}
    n = 0
    with (OUT / name / f"{wname}.memory.jsonl").open("w") as fh:
        for p in w["patrols"]:
            for f in p["frames"]:
                if not f["kept"]:
                    continue
                r = dict(by[f["src"]])
                r["seen"] = seen_for(f, by, use_bank)
                if f["objects"] and use_bank:
                    r["path"] = str(BANK / "frames" / f"{f['src']}_{f['objects'][0]}.jpg")
                t = f["t"]
                r.update(id=f"t{int(t * 1000)}", t=t, time=dt.datetime.fromtimestamp(t).strftime("%a %Y-%m-%d %H:%M"))
                fh.write(json.dumps({k: r[k] for k in ("id", "t", "time", "source", "path", "x", "y", "yaw_deg", "look_deg", "seen") if k in r}) + "\n")
                n += 1
    print(f"{wname}: {n} frames in memory")


# ---------------------------------------------------------------- questions (gold from the observation log)
END = at(DAYS - 2, "18:00")                     # Sat of week 2, after its patrol
VALUE = {
    "state_now": 'In your answer JSON include "value": "present", "absent" or "unknown".',
    "last_seen": 'In your answer JSON include "value": the date and time like "Mon 11-09 16:05", or "never".',
    "count_days": 'In your answer JSON include "value": a whole number.',
    "weekday_pattern": 'In your answer JSON include "value": a list of weekday names like ["Mon", "Thu"], or [] if there is no weekly pattern.',
    "time_of_day": 'In your answer JSON include "value": "mornings", "afternoons", "all day" or "no regular time".',
    "predict": 'In your answer JSON include "value": "yes", "no" or "unsure".',
    "expected": 'In your answer JSON include "value": "expected", "unexpected" or "cant_tell".',
    "first_seen": 'In your answer JSON include "value": the date like "Wed 11-04", or "never".',
    "week_compare": 'In your answer JSON include "value": "more", "fewer" or "same".',
    "regular": 'In your answer JSON include "value": "yes" or "no".',
    "days_week1": 'In your answer JSON include "value": a list of weekday names like ["Mon", "Thu"], or [].',
    "days_week2": 'In your answer JSON include "value": a list of weekday names like ["Mon", "Thu"], or [].',
    "changed": 'In your answer JSON include "value": "yes", "no" or "cant_tell".',
    "predict_shift": 'In your answer JSON include "value": "yes", "no" or "unsure".',
}


def make_questions(w, wname, rng):
    qs = []
    end_s = fmt(END)

    def q(kind, o, now, text, gold, **extra):
        qs.append({"id": f"{wname}_{o}_{kind}", "world": wname, "obj": o, "kind": kind, "routine": w["spec"][o]["kind"],
                   "now": dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M"), "q": f"{text} {VALUE[kind]}",
                   "gold": gold, **extra})

    for o in OBJECTS:
        name, kind = OBJECTS[o][3], w["spec"][o]["kind"]
        allv = visits(w, o, END)
        pres = [v for v in allv if v["state"]]
        # state_now: right after a random patrol in days 2-12, or 2-5 h later (unknown unless seen since)
        mid = [p for p in w["patrols"] if 2 <= (dt.date.fromtimestamp(p["start"]) - START).days <= 11]
        seen = [p for p in mid if any(f["kept"] and o in f["in_view"] for f in p["frames"])]
        p = rng.choice(seen if seen and rng.random() < 0.67 else mid)
        now = p["frames"][-1]["t"] + rng.choice([20, 40, 60] if rng.random() < 0.75 else [240, 300]) * 60
        vs = visits(w, o, now)
        lv = vs[-1] if vs else None
        gold = ("present" if lv["state"] else "absent") if lv and lv["date"] == dt.date.fromtimestamp(now).isoformat() else "unknown"
        q("state_now", o, now, f"The last time the robot looked today, was {name} there? Say unknown if the robot hasn't seen that spot today.", gold)
        # last_seen (end)
        q("last_seen", o, END, f"When did the robot last see {name}?",
          fmt(pres[-1]["last_present"]) if pres else "never", gold_t=pres[-1]["last_present"] if pres else None)
        # count_days (end)
        q("count_days", o, END, f"On how many different days has the robot seen {name}?", len({v["date"] for v in pres}))
        # regular
        # (no "is it on a regular schedule" question: two weeks of sparse views with breaks written in can't settle it)
        # week_compare
        nw = DAYS // 7
        wk = [len({v["date"] for v in pres if (dt.date.fromisoformat(v["date"]) - START).days // 7 == k}) for k in (nw - 2, nw - 1)]
        since = (START + dt.timedelta(days=LASTW)).strftime("%a %m-%d")
        q("week_compare", o, END, f"Was {name} seen on more, fewer, or the same number of days this week (since {since}) as in the week before?",
          "more" if wk[1] > wk[0] else "fewer" if wk[1] < wk[0] else "same", counts=wk)
        if kind in ("weekly_days", "weekly_pm"):
            per = defaultdict(lambda: [0, 0])
            for v in allv:
                if v["wd"] < 5:
                    per[v["wd"]][1] += 1
                    per[v["wd"]][0] += v["state"]
            dates = defaultdict(lambda: [set(), set()])
            for v in allv:
                dates[v["wd"]][1].add(v["date"])
                if v["state"]:
                    dates[v["wd"]][0].add(v["date"])
            gold = [WD[d] for d in range(5) if dates[d][0] and len(dates[d][0]) * 2 >= len(dates[d][1])]
            if all(dates[d][1] for d in range(5)) and sum(len(dates[d][1]) >= 2 for d in range(5)) >= 3:
                q("weekday_pattern", o, END, f"On which days of the week does {name} usually show up?", gold,
                observed_days=[WD[d] for d in range(5) if dates[d][1]],
                optional=[WD[d] for d in range(5) if dates[d][0] and len(dates[d][0]) * 2 == len(dates[d][1])])
        if kind in ("weekly_days", "weekly_pm", "mornings"):
            pd = {v["date"] for v in pres}
            am = [v["state"] for v in allv if v["date"] in pd and v["slot"] == "AM" and v["wd"] < 5]
            pm = [v["state"] for v in allv if v["date"] in pd and v["slot"] == "PM" and v["wd"] < 5]
            if len(am) >= 2 and len(pm) >= 2:
                a, b = sum(am) / len(am) >= 0.5, sum(pm) / len(pm) >= 0.5
                q("time_of_day", o, END, f"On days when {name} is there, at what time of day is it there?",
                  "all day" if a and b else "mornings" if a else "afternoons" if b else "no regular time", am=am, pm=pm)
            # predict + expected, in week 2
            cands = []
            for d in range(LASTW, LASTW + 5):
                nd = START + dt.timedelta(days=d + 1)
                if nd.weekday() > 4:
                    continue
                for hm_, slot in (("10:00", "AM"), ("16:00", "PM")):
                    now = at(d, "18:00")
                    prior = [v for v in visits(w, o, now) if v["wd"] == nd.weekday() and v["slot"] == slot]
                    if not prior:
                        continue
                    g = sum(v["state"] for v in prior) * 2 > len(prior)
                    rec = visits(w, o, now)[-1]["state"]
                    tt = dt.datetime.combine(nd, dt.time(*map(int, hm_.split(":")))).timestamp()
                    cands.append((g != rec, d, hm_, g, rec, o in present(w["events"], tt)))
            if cands:
                conflict = [c for c in cands if c[0]]
                c = rng.choice(conflict or cands)
                q("predict", o, at(c[1], "18:00"), f"Will {name} be there tomorrow at {c[2]}, during the patrol?", "yes" if c[3] else "no",
                  recency="yes" if c[4] else "no", conflict=c[0], truth="yes" if c[5] else "no")
            ecands = []
            for d in range(LASTW, LASTW + 5):
                now = at(d, "18:00")
                today = [v for v in visits(w, o, now) if v["date"] == (START + dt.timedelta(days=d)).isoformat()]
                if not today:
                    continue
                v = today[-1]
                prior = [u for u in visits(w, o, at(d, "00:00")) if u["wd"] == v["wd"] and u["slot"] == v["slot"]]
                if not prior:
                    continue
                exp = sum(u["state"] for u in prior) * 2 > len(prior)
                ecands.append((exp != v["state"], d, "expected" if exp == v["state"] else "unexpected", v))
            if ecands:
                un = [c for c in ecands if c[0]]
                c = rng.choice(un if un and rng.random() < 0.8 else ecands)
                q("expected", o, at(c[1], "18:00"), f"Is whether {name} is there or not today what you would expect from its usual pattern?",
                  c[2], seen_today=fmt(c[3]["t0"]), state_today=c[3]["state"])
        if kind == "shift":
            sp = w["spec"][o]
            wk = lambda v: (dt.date.fromisoformat(v["date"]) - START).days // 7  # noqa: E731
            d1 = sorted({v["wd"] for v in pres if wk(v) == 0})
            d2 = sorted({v["wd"] for v in pres if wk(v) == 1})
            q("days_week1", o, END, f"Last week (Mon 11-02 to Sat 11-07), on which days did the robot see {name}?", [WD[d] for d in d1])
            q("days_week2", o, END, f"This week (from Mon 11-09), on which days did the robot see {name}?", [WD[d] for d in d2])
            st = {(wk(v), v["wd"]): st_ for v in allv for st_ in [any(u["state"] for u in allv if u["date"] == v["date"])]}
            both = [d for d in range(6) if (0, d) in st and (1, d) in st]
            gold = "yes" if any(st[(0, d)] != st[(1, d)] for d in both) else ("no" if len(both) >= 3 else "cant_tell")
            q("changed", o, END, f"Did the weekly schedule of {name} change this week compared with last week?", gold,
              compared_days=[WD[d] for d in both])
            # predict tomorrow on an old-schedule weekday. Memory-supported gold: "no" once week 2 has shown the object
            # missing on at least two old-schedule days, "yes" while week 2 hasn't contradicted the old schedule at all;
            # one miss is ambiguous and a weekday new to the schedule can't be foreseen, so neither is asked.
            A, Bn = [WD.index(x) for x in sp["week1"]], [WD.index(x) for x in sp["week2"]]
            for d in range(7, 11):
                nwd = (START + dt.timedelta(days=d + 1)).weekday()
                if nwd not in A:
                    continue
                now = at(d, "18:00")
                ev2 = [v for v in visits(w, o, now) if wk(v) == 1]
                broke = len({v["date"] for v in ev2 if v["wd"] in A} - {v["date"] for v in ev2 if v["wd"] in A and v["state"]})
                if broke == 1:
                    continue
                q("predict_shift", o, now, f"Will {name} be there tomorrow at 10:00, during the patrol?",
                  "no" if broke >= 2 else "yes", old_schedule="yes", truth="yes" if nwd in Bn else "no", old_days_missed=broke)
                qs[-1]["id"] += f"_{WD[nwd]}"
        if kind == "arrival":
            q("first_seen", o, END, f"When did the robot first see {name}?",
              day_label(pres[0]["date"]) if pres else "never")
    return qs


def predict_set(src, name):
    """Every prediction a world allows (tomorrow 10:00 and 16:00 after each evening of the last week, where the memory
    has seen that weekday and patrol before), for the weekly objects: more items for the prediction contrasts."""
    root = OUT / name
    root.mkdir(parents=True, exist_ok=True)
    allq = []
    for f in sorted((OUT / src).glob("w??.json")):
        shutil.copy2(f, root / f.name)
        w = json.loads(f.read_text())
        for o in OBJECTS:
            if w["spec"][o]["kind"] not in ("weekly_days", "weekly_pm", "mornings"):
                continue
            for d in range(LASTW, LASTW + 5):
                nd = START + dt.timedelta(days=d + 1)
                if nd.weekday() > 4:
                    continue
                now = at(d, "18:00")
                vs = visits(w, o, now)
                for hm_, slot in (("10:00", "AM"), ("16:00", "PM")):
                    prior = [v for v in vs if v["wd"] == nd.weekday() and v["slot"] == slot]
                    if not prior or not vs:
                        continue
                    g = sum(v["state"] for v in prior) * 2 > len(prior)
                    rec = vs[-1]["state"]
                    tt = dt.datetime.combine(nd, dt.time(*map(int, hm_.split(":")))).timestamp()
                    allq.append({"id": f"{f.stem}_{o}_predict_{nd:%a}{slot}", "world": f.stem, "obj": o, "kind": "predict",
                                 "routine": w["spec"][o]["kind"], "now": dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M"),
                                 "q": f"Will {OBJECTS[o][3]} be there tomorrow at {hm_}, during the patrol? {VALUE['predict']}",
                                 "gold": "yes" if g else "no", "recency": "yes" if rec else "no", "conflict": g != rec,
                                 "truth": "yes" if o in present(w["events"], tt) else "no", "prior_obs": len(prior)})
    (root / "questions.json").write_text(json.dumps({"note": f"every prediction in {src}", "questions": allq}, indent=1))
    print(f"{name}: {len(allq)} predictions, {sum(q['conflict'] for q in allq)} where routine and last state disagree; "
          f"gold {dict(Counter(q['gold'] for q in allq))}")


def questions(name, seed=7):
    root = OUT / name
    rng = random.Random(seed)
    allq = []
    for f in sorted(root.glob("w??.json")):
        allq += make_questions(json.loads(f.read_text()), f.stem, rng)
    (root / "questions.json").write_text(json.dumps({"note": f"routine_bench {name}, generated {dt.datetime.now():%Y-%m-%d %H:%M}",
                                                     "questions": allq}, indent=1))
    print(f"{len(allq)} questions", dict(Counter(q["kind"] for q in allq)))
    print("gold:", {k: dict(Counter(str(q["gold"]) for q in allq if q["kind"] == k).most_common(5))
                    for k in ("state_now", "predict", "expected", "week_compare", "time_of_day")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["bank", "status", "worlds", "questions", "memory", "predict_set"])
    ap.add_argument("--world", default="")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--name", default="text1", help="set of worlds: text1 (no bank, every unambiguous frame kept) or img1")
    ap.add_argument("--days", type=int, default=DAYS, help="world length; over 14 reuses recorded patrols")
    ap.add_argument("--shift", action="store_true", help="worlds where two objects change weekdays in week 2")
    ap.add_argument("--bank", action="store_true", help="leave out frames whose bank edit isn't ok")
    a = ap.parse_args()
    if a.days != DAYS:
        set_days(a.days)
    if a.cmd == "bank":
        bank()
    elif a.cmd == "status":
        status()
    elif a.cmd == "worlds":
        worlds(a.n, a.bank, a.name, a.shift)
    elif a.cmd == "questions":
        questions(a.name)
    elif a.cmd == "predict_set":
        predict_set(a.world, a.name)
    elif a.cmd == "memory":
        for f in sorted((OUT / a.name).glob("w??.json")):
            if not a.world or f.stem == a.world:
                memory(a.name, f.stem, a.bank)
