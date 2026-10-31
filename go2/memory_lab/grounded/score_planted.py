"""Score a planted run against its answer key (2026-10-28).

    python3 score_planted.py pilot1

For each planted frame: did the 35B description name the planted object (and where across the picture), as a function
of distance and size in the picture. For frames in the same hours that saw the spot while the object was NOT there:
did a description name it anyway (false sightings). Then the memory's own location of each object: rays from the
described `across` through the picture pose, intersected (spatial.triangulate when it exists), error vs the true spot.
Writes data/memory_lab/grounded/planted/<name>/score.json.
"""
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
sys.path.insert(0, str(HERE))
import memory as M  # noqa: E402
import plant as PL  # noqa: E402

WORDS = {"cone": ("cone", "pylon"),
         "ball": ("basketball", "ball"),
         "exercise_ball": ("exercise ball", "yoga ball", "gym ball", "stability ball", "ball", "balloon", "sphere", "orb")}
# the everyday name a person would search for; "found" also accepts what the describer chose (a "purple sphere")
NAME = {"cone": "cone", "ball": "basketball", "exercise_ball": "exercise ball"}
COLOUR = {"cone": ("orange",), "ball": ("orange", "brown"), "exercise_ball": ("purple", "violet", "lavender", "pink")}


def match(seen, cutout):
    """The described object that best fits the planted one, or None. A ball counts only with a fitting colour, so the
    basketball and the exercise ball aren't mixed up."""
    best = None
    for o in (seen or {}).get("objects", []):
        n, c = o.get("name", "").lower(), o.get("colour", "").lower()
        if any(w in n for w in WORDS[cutout]):
            if cutout != "cone" and not any(k in c for k in COLOUR[cutout]):
                continue
            best = o
            break
    return best


def bins(vals, edges):
    return [f"{a}-{b}" for a, b in zip(edges[:-1], edges[1:])], np.digitize(vals, edges[1:-1])


def triangulate(rays):
    try:
        import spatial
        return spatial.triangulate([{"x": x, "y": y, "deg": math.degrees(th)} for x, y, th in rays], strict=False)
    except (ImportError, AttributeError):
        A, b = np.zeros((2, 2)), np.zeros(2)
        for (x, y, th) in rays:
            n = np.array([-math.sin(th), math.cos(th)])
            A += np.outer(n, n)
            b += np.outer(n, n) @ np.array([x, y])
        p = np.linalg.lstsq(A, b, rcond=None)[0]
        res = np.sqrt(np.mean([((p - [x, y]) @ [-math.sin(th), math.cos(th)]) ** 2 for x, y, th in rays]))
        return float(p[0]), float(p[1]), float(res)


def main(name):
    root = PL.OUT / "planted" / name
    man = json.loads((root / "manifest.json").read_text())
    spec = {p["id"]: p for p in man["spec"]["plants"]}
    recs = {r["id"]: r for r in M.load()}
    out = {"name": name, "plants": {}}
    for pid, p in spec.items():
        rows = []
        for m in man["frames"]:
            for pl in m["placed"]:
                if pl["plant"] != pid or not m["seen"] or "error" in m["seen"]:
                    continue
                o = match(m["seen"], p["cutout"])
                r = recs[m["id"]]
                rows.append({"id": m["id"], "t": r["t"], "d": pl["distance"], "off": pl["offset_deg"],
                             "h_px": pl["box"][3] - pl["box"][1], "true_across": pl["across"],
                             "found": o is not None, "across": o.get("across") if o else None,
                             "by_name": NAME[p["cutout"]] in json.dumps(m["seen"]).lower(),
                             "x": r["x"], "y": r["y"], "yaw": r["yaw_deg"] + r.get("look_deg", 0.0)})
        if not rows:
            continue
        d = np.array([r["d"] for r in rows])
        found = np.array([r["found"] for r in rows])
        labels, which = bins(d, [0, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 9])
        by_d = {labels[i]: {"n": int((which == i).sum()), "found": float(found[which == i].mean())}
                for i in range(len(labels)) if (which == i).any()}
        ae = [abs(r["across"] - r["true_across"]) for r in rows if r["found"]]
        # where memory would put it: one ray per sighting, all sightings together and per hour
        rays = [(r["x"], r["y"], math.radians(r["yaw"] + (0.5 - r["across"]) * M.HFOV)) for r in rows if r["found"]]
        rays79 = [(r["x"], r["y"], math.radians(r["yaw"] + (0.5 - r["across"]) * 79.0)) for r in rows if r["found"]]
        loc = {}
        for tag, rr in (("hfov73", rays), ("hfov79", rays79)):
            if len(rr) >= 2:
                x, y, res = triangulate(rr)
                if x is None:
                    continue
                loc[tag] = {"x": round(x, 2), "y": round(y, 2), "err_m": round(math.hypot(x - p["x"], y - p["y"]), 2),
                            "rays": len(rr)}
        out["plants"][pid] = {"cutout": p["cutout"], "true": [p["x"], p["y"]], "frames": len(rows),
                              "found_rate": round(float(found.mean()), 3), "found_by_distance": by_d,
                              "searchable_by_name": round(float(np.mean([r["by_name"] for r in rows])), 3),
                              "across_abs_err_median": round(float(np.median(ae)), 3) if ae else None,
                              "located": loc}
    # false sightings: descriptions in the run's hours that name a planted kind of object where none was planted
    t0 = min(PL.when(p["since"]) for p in spec.values())
    t1 = max(PL.when(p["until"]) for p in spec.values())
    planted_ids = {m["id"]: {pl["plant"] for pl in m["placed"]} for m in man["frames"]}
    fs = defaultdict(lambda: [0, 0])
    for r in recs.values():
        if not (t0 <= r["t"] <= t1) or not r.get("seen"):
            continue
        for cut in WORDS:
            if any(spec[q]["cutout"] == cut for q in planted_ids.get(r["id"], ())):
                continue
            fs[cut][1] += 1
            fs[cut][0] += match(r["seen"], cut) is not None
    out["false_sightings"] = {k: {"frames": v[1], "named": v[0], "rate": round(v[0] / max(1, v[1]), 4)} for k, v in fs.items()}
    (root / "score.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "pilot1")
