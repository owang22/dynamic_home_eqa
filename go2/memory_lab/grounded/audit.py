"""Perception audit of the inserted objects (2026-11-01).

    python3 audit.py mentions           # describer recall on edited frames, false mentions on unedited landmark frames
    python3 audit.py detect [--n 40]    # can Sonnet tell an edited frame from an unedited one? (single pictures, shuffled)

Edited frames: every passed edit in routines1 and the routine_bench bank. Unedited: the same landmarks' in-view frames
in the original memory. A mention is the object's word in the describer's object list; for the box it must also be
'on the floor' (the cabinet behind the podium holds real boxes). Output: data/memory_lab/grounded/audit/.
"""
import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "qa"))
import routine_bench as B  # noqa: E402

OUT = B.G.OUT / "audit"
WORDS = {"backpack": ("backpack", "bag"), "box": ("box", "carton", "package"), "umbrella": ("umbrella",),
         "watering_can": ("watering can", "can"), "toolbox": ("toolbox", "tool box")}
LAND_OF = {"backpack": "sofa", "box": "podium", "umbrella": "door_outside", "watering_can": "door_stairwell", "toolbox": "workbench"}


def names(seen, o):
    out = []
    for x in (seen or {}).get("objects", []):
        nm = x.get("name", "").lower()
        if any(w in nm for w in WORDS[o]) and not (o == "box" and "tool" in nm):
            out.append((nm, x.get("colour", ""), x.get("on", "").lower()))
    return out


def edited_frames():
    """(src, obj, jpg, description) for every passed edit."""
    out = {}
    for root in (B.R.OUT / "routines1" / "frames", B.BANK / "frames"):
        for ck in root.glob("*.check.json"):
            k = ck.name[:-len(".check.json")]
            o = next((o for o in WORDS if k.endswith("_" + o)), None)
            if not o:
                continue
            src = k[:-len(o) - 1]
            c = json.loads(ck.read_text())
            js = root / f"{k}.json"
            if c["ok"].get(o) and js.exists():
                out[(src, o)] = (str(root / f"{k}.jpg"), json.loads(js.read_text()))
    return out


def mentions():
    OUT.mkdir(parents=True, exist_ok=True)
    ed = edited_frames()
    rec = defaultdict(Counter)
    for (src, o), (_, seen) in ed.items():
        ns = names(seen, o)
        rec[o]["edited"] += 1
        rec[o]["named"] += bool(ns)
        rec[o]["named_floor"] += any("floor" in n[2] for n in ns)
    by = {r["id"]: r for r in B.recs()}
    false = defaultdict(Counter)
    examples = defaultdict(list)
    for o in ("backpack", "box", "umbrella", "watering_can"):
        for r in by.values():
            if not B.in_view(r, o):
                continue
            ns = names(r.get("seen"), o)
            false[o]["unedited"] += 1
            false[o]["named"] += bool(ns)
            false[o]["named_floor"] += any("floor" in n[2] for n in ns)
            if ns and len(examples[o]) < 6:
                examples[o].append(ns[:2])
    res = {"edited": {o: dict(c) for o, c in rec.items()}, "unedited": {o: dict(c) for o, c in false.items()},
           "false_examples": examples}
    (OUT / "mentions.json").write_text(json.dumps(res, indent=1))
    for o in ("backpack", "box", "umbrella", "watering_can", "toolbox"):
        e, u = rec.get(o, Counter()), false.get(o, Counter())
        print(f"{o:13s} edited named {e['named']}/{e['edited']} (on floor {e['named_floor']});  unedited landmark frames naming one: "
              f"{u['named']}/{u['unedited']} (on floor {u['named_floor']})  e.g. {examples.get(o, [])[:3]}")


DETECT = """This is one frame from a robot dog's camera in a university lab. Some frames in this collection have had an object added by an AI image editor; most have not. Look closely (lighting, shadows, contact with the floor or furniture, edges, scale, texture).
Reply with only JSON: {"edited": true/false, "confidence": 0.0-1.0, "which_object": "<the added object if edited, else empty>", "why": "<one sentence>"}"""


def detect(n):
    import qa as Q
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(3)
    ed = list(edited_frames().items())
    rng.shuffle(ed)
    ed = ed[:n]
    by = {r["id"]: r for r in B.recs()}
    pool = defaultdict(list)
    for r in by.values():
        for o in ("backpack", "box", "umbrella", "watering_can"):
            if B.in_view(r, o):
                pool[o].append(r)
    items = [{"kind": "edited", "obj": o, "src": src, "path": p} for (src, o), (p, _) in ed]
    for it in list(items):          # a matched unedited frame of the same landmark
        o = it["obj"] if it["obj"] in pool else "backpack"
        r = rng.choice(pool[o])
        items.append({"kind": "unedited", "obj": o, "src": r["id"], "path": r["path"]})
    rng.shuffle(items)
    f = OUT / "detect.jsonl"
    done = {json.loads(l)["path"] for l in f.read_text().splitlines()} if f.exists() else set()

    def one(it):
        if it["path"] in done:
            return
        text, _ = Q.call_sonnet(DETECT, [Q.small_jpg(it["path"])], print)
        d = Q.parse_json(text) or {}
        with f.open("a") as fh:
            fh.write(json.dumps({**it, **d}) + "\n")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, items))
    rows = [json.loads(l) for l in f.read_text().splitlines()]
    c = Counter((r["kind"], bool(r.get("edited"))) for r in rows)
    hit = sum(1 for r in rows if r["kind"] == "edited" and r.get("edited") and r.get("which_object") and
              any(w in r["which_object"].lower() for w in WORDS.get(r["obj"], ())))
    print(dict(c), f"edited flagged with the right object: {hit}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["mentions", "detect"])
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    mentions() if a.cmd == "mentions" else detect(a.n)
