"""Simulated routines in the dog's real pictures (2026-10-31).

    python3 routines.py plan  [--world routines1]     # truth timeline, patrol schedule, which frames need which edits; prints the budget
    python3 routines.py edit  [--world routines1]     # image edits on the H100 :8310 (resumable; waits when no GPU is free)
    python3 routines.py describe [--world routines1]  # the 35B describes every edited frame, blind, like the live describer
    python3 routines.py memory [--world routines1]    # memory.jsonl for qa.py: every patrol frame at its simulated time

A world is a few objects that come and go at fixed landmarks on a weekly routine, with breaks and changes written in
(a missed day, a schedule shift, a one-off). The backgrounds are the dog's real current-map pictures: its recorded
sessions are cut into ~13 minute patrols and replayed at simulated patrol times over two weeks, so the lab looks the
same as it really did and only the planted objects follow the simulated calendar. An object goes into a frame when it
is present at that simulated time and its landmark is in the frame: the describer named the landmark there and the
visibility model has the landmark's map spot in view. The edit is placed by the landmark (anchored_edit.py), not by
the dog's pose. People and chairs in the replayed backgrounds keep their real days; questions are only about the
planted objects. The answering model is never told any of this.
Output: data/memory_lab/grounded/routines/<world>/{truth.json, patrols.json, jobs.json, frames/<id>.jpg, memory.jsonl}.
"""
import argparse
import datetime as dt
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
import anchored_edit as AE  # noqa: E402
import grid as G  # noqa: E402
import memory as M  # noqa: E402
import visibility as V  # noqa: E402

OUT = G.OUT / "routines"
START = dt.date(2026, 11, 2)                  # a Monday; two simulated weeks
DAYS = 14
PATROLS = {0: ["10:00", "16:00"], 1: ["10:00", "16:00"], 2: ["10:00", "16:00"], 3: ["10:00", "16:00"],
           4: ["10:00", "16:00"], 5: ["14:00"], 6: []}   # weekday -> patrol start times
CHUNK_MIN = 13
MAX_ANCHOR_M = 4.0                            # landmarks farther than this are too small to put things by

# landmark -> words the describer uses for it (the map spot comes from the named places)
ANCHORS = {"sofa": ("couch", "sofa"), "podium": ("podium",), "workbench": ("workbench", "tool chest", "toolbox", "work bench"),
           "water_cooler": ("water cooler", "water dispenser"), "door_outside": ("door",), "door_stairwell": ("door",)}

# object -> landmark and how to draw it there
OBJECTS = {
    "backpack": ("sofa", "a red and black backpack sitting on the seat of the grey couch"),
    "box": ("podium", "a small closed brown cardboard shipping box, about 40 cm wide, sitting on the floor touching the base "
                      "of the dark red wooden podium (lectern), at the same distance from the camera as the podium and "
                      "scaled to match it"),
    "toolbox": ("workbench", "a red metal toolbox sitting on top of the workbench surface, scaled to match the workbench"),
    "umbrella": ("door_outside", "a closed dark blue umbrella leaning against the wall right beside the door"),
}


def at(day, hm, jitter_min=0, rng=None):
    h, m = map(int, hm.split(":"))
    t = dt.datetime.combine(START + dt.timedelta(days=day), dt.time(h, m))
    if jitter_min and rng:
        t += dt.timedelta(minutes=rng.gauss(0, jitter_min))
    return t.timestamp()


def world_routines1(seed=1):
    """Truth: a list of {obj, since, until, why}. The routines and their breaks are spelled out in `why`."""
    rng = random.Random(seed)
    ev = []
    for d in range(DAYS):
        wd = (START + dt.timedelta(days=d)).weekday()
        wk = d // 7
        # backpack: on the couch Mon/Wed/Fri ~9:15-17:45; week 2 Wednesday it never comes
        if wd in (0, 2, 4) and not (wk == 1 and wd == 2):
            ev.append({"obj": "backpack", "since": at(d, "09:15", 20, rng), "until": at(d, "17:45", 30, rng),
                       "why": "Mon/Wed/Fri routine"})
        # box: delivered Tue/Thu ~11:00, taken away next weekday ~10:30; week 2 Thursday's box sits until the next Monday
        if wd in (1, 3):
            nxt = d + (4 if (wk == 1 and wd == 3) else 1)
            ev.append({"obj": "box", "since": at(d, "11:00", 40, rng), "until": at(nxt, "10:30", 25, rng),
                       "why": "Tue/Thu delivery" + (", left over the weekend" if nxt - d > 1 else "")})
    # toolbox: arrives week 1 Wednesday afternoon and stays (a new fixture)
    ev.append({"obj": "toolbox", "since": at(2, "14:00", 10, rng), "until": at(DAYS, "00:00"), "why": "new, stays"})
    # umbrella: rainy days only, no weekly pattern
    for d in (0, 3, 8):
        ev.append({"obj": "umbrella", "since": at(d, "09:00", 30, rng), "until": at(d, "17:30", 40, rng), "why": "rainy day"})
    return ev


WORLDS = {"routines1": world_routines1}


def present(ev, t):
    return sorted({e["obj"] for e in ev if e["since"] <= t < e["until"]})


def chunks(recs):
    """The recorded sessions cut into patrols of about CHUNK_MIN minutes (sessions under 10 pictures dropped)."""
    sess = [[recs[0]]]
    for r in recs[1:]:
        (sess[-1].append(r) if r["t"] - sess[-1][-1]["t"] < 600 else sess.append([r]))
    out = []
    for s in sess:
        if len(s) < 10:
            continue
        span = s[-1]["t"] - s[0]["t"]
        n = max(1, round(span / 60 / CHUNK_MIN))
        for k in range(n):
            a, b = s[0]["t"] + span * k / n, s[0]["t"] + span * (k + 1) / n
            c = [r for r in s if a <= r["t"] < b or (k == n - 1 and r["t"] == b)]
            if c:
                out.append(c)
    return out


def in_view(r, anchor, places, cache):
    """The landmark is in the frame: the describer named it and its map spot is in the camera's view."""
    if not any(any(k in o.get("name", "").lower() for k in ANCHORS[anchor]) for o in AE.objects(r)):
        return False
    if anchor not in cache:
        x, y = places[anchor]
        cache[anchor] = {i for i, d, *_ in V.seen_by(x, y, G.records("current_map")) if d <= MAX_ANCHOR_M}
    return r["id"] in cache[anchor]


def plan(world, seed=1):
    root = OUT / world
    root.mkdir(parents=True, exist_ok=True)
    ev = WORLDS[world](seed)
    recs = sorted(G.records("current_map"), key=lambda r: r["t"])
    cs = chunks(recs)
    slots = [at(d, hm) for d in range(DAYS) for hm in PATROLS[(START + dt.timedelta(days=d)).weekday()]]
    rng = random.Random(seed)
    order = list(range(len(cs)))
    rng.shuffle(order)
    while len(order) < len(slots):                    # more patrols than recorded chunks: reuse, never back to back
        extra = list(range(len(cs)))
        rng.shuffle(extra)
        order += extra
    places = {k: ((p["target"]["x"], p["target"]["y"]) if p.get("target") else (p["x"], p["y"])) for k, p in M.places().items()}
    cache, patrols, jobs = {}, [], {}
    for n, s in enumerate(slots):
        c = cs[order[n]]
        frames = []
        for r in c:
            st = s + (r["t"] - c[0]["t"])
            seen = sorted({OBJECTS[o][0] for o in OBJECTS if in_view(r, OBJECTS[o][0], places, cache)})
            objs = [o for o in present(ev, st) if OBJECTS[o][0] in seen]
            fid = f"{r['id']}_{'-'.join(objs)}" if objs else r["id"]
            if objs:
                jobs[fid] = {"src": r["id"], "path": r["path"], "objects": objs,
                             "prompt": "Add " + "; and add ".join(OBJECTS[o][1] for o in objs)
                                       + ". Keep everything else in the picture exactly the same, same lighting and camera."}
            frames.append({"fid": fid, "src": r["id"], "t": round(st, 2), "objects": objs, "in_view": seen})
        patrols.append({"start": s, "chunk": order[n], "real_start": c[0]["t"], "frames": frames})
    truth = {"world": world, "seed": seed, "start": str(START), "days": DAYS, "objects": OBJECTS, "events": ev}
    (root / "truth.json").write_text(json.dumps(truth, indent=1))
    (root / "patrols.json").write_text(json.dumps(patrols))
    (root / "jobs.json").write_text(json.dumps(jobs, indent=1))
    from collections import Counter
    per = Counter(o for j in jobs.values() for o in j["objects"])
    nfr = sum(len(p["frames"]) for p in patrols)
    print(f"{len(cs)} recorded chunks -> {len(slots)} patrols, {nfr} frames; {len(jobs)} edits ({dict(per)}); "
          f"~{len(jobs) * 44 / 3600:.1f} h at 44 s/edit")
    for o in OBJECTS:
        seen = [(p["start"], sum(1 for f in p["frames"] if o in f["objects"])) for p in patrols]
        print(f"  {o:9s} in view+present on {sum(1 for _, k in seen if k)} of {len(patrols)} patrols")


CHECK = """Picture 1 is the original camera frame, picture 2 is the same frame after an image edit that was asked to add: {want}.
For each requested object answer:
- added_count: how many copies of it were added (count every new one, anywhere in the picture);
- visible: is it clearly visible in picture 2;
- at_place: is it on / touching that piece of furniture, not on some other object and not out in the open floor;
- same_depth: is it at the same distance from the camera as that furniture? Compare where each meets the floor: an
  object in the foreground with the furniture far behind it is NOT at the same depth, even if it overlaps in the image;
- size_ok: is its size right for a real object of that kind at that distance (compare with the furniture)?
Be strict; this is a quality gate. Also: did the edit change anything else noticeably?
Reply with only JSON: {{"objects": {{{keys}}}, "other_changes": "<none, or what>"}}"""


def check(orig, edited, objs, objects=None):
    """Sonnet compares original and edit: each object present and at its landmark? -> {obj: bool}, raw reply."""
    sys.path.insert(0, str(HERE / "qa"))
    import qa as Q
    objects = objects or OBJECTS
    want = "; ".join(f"{o}: {objects[o][1]}" for o in objs)
    keys = ", ".join(f'"{o}": {{"added_count": n, "visible": true/false, "at_place": true/false, "same_depth": true/false, "size_ok": true/false}}' for o in objs)
    text, meta = Q.call_sonnet(CHECK.format(want=want, keys=keys), [Q.small_jpg(orig), Q.small_jpg(edited)], print)
    d = Q.parse_json(text) or {}
    ob = d.get("objects") or {}
    ok = {o: bool(all(ob.get(o, {}).get(k) for k in ("visible", "at_place", "same_depth", "size_ok"))
                  and ob.get(o, {}).get("added_count") == 1) for o in objs}
    return ok, d, meta.get("cost")


def edit(world, steps=40, tries=3):
    """Edit, have Sonnet check each placement, retry a failed one with another seed. frames/<fid>.check.json keeps the
    verdict; objects that never land right are dropped from that frame (memory() then treats the landmark as not seen
    there for that object, so the answer key stays honest)."""
    root = OUT / world
    jobs = json.loads((root / "jobs.json").read_text())
    (root / "frames").mkdir(exist_ok=True)
    todo = [(k, j) for k, j in jobs.items() if not (root / "frames" / f"{k}.check.json").exists()]
    print(f"{len(todo)} of {len(jobs)} edits to do", flush=True)

    def one(kj):
        k, j = kj
        t0 = time.time()
        jpg = root / "frames" / f"{k}.jpg"
        best = None
        for seed in range(1, tries + 1):
            try:
                img, _ = AE.edit(j["path"], j["prompt"], steps, seed=seed)
                cand = root / "frames" / f"{k}.s{seed}.jpg"
                cand.write_bytes(img)
                ok, raw, cost = check(j["path"], cand, j["objects"])
            except Exception as e:  # noqa: BLE001
                print(f"{time.strftime('%H:%M:%S')} {k} seed {seed} failed: {str(e)[:120]}", flush=True)
                continue
            if best is None or sum(ok.values()) > sum(best[1].values()):
                best = (cand, ok, raw, seed)
            if all(ok.values()):
                break
        if best is None:
            return
        cand, ok, raw, seed = best
        jpg.write_bytes(cand.read_bytes())
        (root / "frames" / f"{k}.check.json").write_text(json.dumps({"seed": seed, "ok": ok, "reply": raw}))
        print(f"{time.strftime('%H:%M:%S')} {k} {time.time() - t0:.0f} s seed {seed} {ok}", flush=True)

    with ThreadPoolExecutor(2) as ex:
        list(ex.map(one, todo))


def describe(world, workers=6):
    """The 35B describes each edited frame exactly as the live describer would (same prompt and schema), blind."""
    import plant as P
    root = OUT / world
    todo = sorted(f for f in (root / "frames").glob("*.jpg") if ".s" not in f.stem and not f.with_suffix(".json").exists())
    print(f"{len(todo)} to describe", flush=True)

    def one(f):
        for k in range(90):
            try:
                f.with_suffix(".json").write_text(json.dumps(P.describe_jpg(f.read_bytes())))
                return
            except Exception as e:  # noqa: BLE001
                if k == 0 or k % 10 == 0:
                    print(f"{time.strftime('%H:%M')} {f.stem}: {str(e)[:80]}, retrying", flush=True)
                time.sleep(120 if "503" in str(e) else 20)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    print("done", flush=True)


def memory(world):
    """memory.jsonl: patrol frames at their simulated times, with ids made from those times (as live ids are), the
    edited picture and its description where an object was put in, the original otherwise.
    Left out, so that no picture contradicts the truth: (a) every frame where the visibility model has a landmark in
    view but the frame doesn't count as showing it (describer didn't name it, or farther than MAX_ANCHOR_M), whether
    or not an object was there, so the gaps carry no hint; (b) frames whose edit never passed the check."""
    root = OUT / world
    by = {r["id"]: r for r in G.records("current_map")}
    places = {k: ((p["target"]["x"], p["target"]["y"]) if p.get("target") else (p["x"], p["y"])) for k, p in M.places().items()}
    anchors = {a for a, _ in OBJECTS.values()}
    geo = {a: {i for i, *_ in V.seen_by(*places[a], G.records("current_map"))} for a in anchors}
    n_ed = n_amb = n_rej = 0
    with (root / "memory.jsonl").open("w") as f:
        for p in json.loads((root / "patrols.json").read_text()):
            for fr in p["frames"]:
                if any(fr["src"] in geo[a] and a not in fr["in_view"] for a in anchors):
                    n_amb += 1
                    continue
                if fr["objects"] and not all(landed(root, fr, o) for o in fr["objects"]):
                    n_rej += 1
                    continue
                r = dict(by[fr["src"]])
                if fr["objects"]:
                    jp, js = root / "frames" / f"{fr['fid']}.jpg", root / "frames" / f"{fr['fid']}.json"
                    if not js.exists():
                        sys.exit(f"{fr['fid']} not described yet")
                    r["path"], r["seen"] = str(jp), json.loads(js.read_text())
                    n_ed += 1
                t = fr["t"]
                r.update(id=f"t{int(t * 1000)}", t=t, time=dt.datetime.fromtimestamp(t).strftime("%a %Y-%m-%d %H:%M"))
                f.write(json.dumps({k: r[k] for k in ("id", "t", "time", "source", "path", "x", "y", "yaw_deg",
                                                      "look_deg", "seen") if k in r}) + "\n")
    print(f"memory.jsonl written: {n_ed} edited frames; left out {n_amb} ambiguous-landmark and {n_rej} rejected-edit frames")


def landed(root, f, o):
    """False when an object meant for this frame didn't land right (check failed, or not checked yet): the memory then
    shows this landmark without it although it was there, so the frame can't count as seeing the landmark for o."""
    if o not in f["objects"]:
        return True
    ck = root / "frames" / f"{f['fid']}.check.json"
    return ck.exists() and json.loads(ck.read_text())["ok"].get(o, False)


def observations(world):
    """What the memory can support, per object and patrol: landmark in view (pictures), object there or not, and the truth."""
    root = OUT / world
    truth = json.loads((root / "truth.json").read_text())
    kept = {json.loads(l)["t"] for l in (root / "memory.jsonl").read_text().splitlines()}
    for o, (anchor, _) in OBJECTS.items():
        print(f"== {o} at {anchor}")
        for p in json.loads((root / "patrols.json").read_text()):
            fr = [f for f in p["frames"] if anchor in f["in_view"] and f["t"] in kept]
            when_ = dt.datetime.fromtimestamp(p["start"]).strftime("%a %m-%d %H:%M")
            there = present(truth["events"], p["start"]) + present(truth["events"], p["start"] + 780)
            tag = "THERE" if o in there else "-"
            if fr:
                t0, t1 = (dt.datetime.fromtimestamp(f["t"]).strftime("%H:%M") for f in (fr[0], fr[-1]))
                print(f"  {when_}  in view {len(fr):3d} pics {t0}-{t1}  shown with it: {sum(o in f['objects'] for f in fr):3d}   truth {tag}")
            else:
                print(f"  {when_}  not in view                                   truth {tag}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "edit", "describe", "memory", "obs"])
    ap.add_argument("--world", default="routines1")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--steps", type=int, default=40)
    a = ap.parse_args()
    {"plan": lambda: plan(a.world, a.seed), "edit": lambda: edit(a.world, a.steps), "describe": lambda: describe(a.world),
     "memory": lambda: memory(a.world), "obs": lambda: observations(a.world)}[a.cmd]()
