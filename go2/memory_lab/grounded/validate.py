"""Fit and check the visibility model on fixed landmarks (experiment 1, 2026-10-28).

For each landmark with a pinned map position, and each indexed picture: predicted visible (visibility.visible) vs
mentioned by the 35B description (object names or summary contain one of the landmark's words). Sweeps HFOV, range and
occlusion; writes visibility/validation.json and prints the table.

Positions: "ray" pins are the median of where description bearings (object `across`) first hit an occupied map cell,
on current-map pictures (pins.py logic, kept inline below); "place" pins are places.json targets, set by hand on the
console, so independent of the descriptions. Both are reported.

    python3 validate.py
"""
import itertools
import json

import numpy as np

import grid as G
import visibility as V

OUT = G.OUT / "visibility"

# name: (words, [(x, y), ...] instances, pin source, movable?)
LANDMARKS = {
    "fire extinguisher": (["fire extinguisher"], [(-6.25, 1.65), (0.09, -3.85)], "ray", False),
    "vacuum cleaner": (["vacuum"], [(-6.23, 1.84)], "ray", True),
    "mop bucket": (["mop", "bucket"], [(1.33, 0.54)], "ray", True),
    "water cooler": (["water cooler", "water dispenser"], [(1.4, 0.29)], "ray", False),
    "printer": (["printer"], [(0.71, 1.06)], "ray", False),
    "couch": (["couch", "sofa"], [(-1.46, 2.96)], "ray", False),
    "podium": (["podium", "lectern"], [(-3.56, 0.02)], "ray", False),
    "microwave/fridge": (["microwave", "fridge", "refrigerator"], [(-2.1, 5.66)], "ray", False),
    "server rack": (["server rack"], [(-0.35, 4.85)], "ray", False),
}
# Independent pins from places.json targets (hand-set on the console) for the same things, where one exists.
PLACE_PINS = {
    "couch": [(-1.09, 2.95)],          # sofa target
    "podium": [(-3.59, 0.57)],         # podium target
    "water cooler": [(1.78, 0.46)],    # water_cooler target
    "door": [(-0.82, -3.99), (-5.93, 1.62)],   # door_outside, door_stairwell targets
}
PLACE_WORDS = {"door": ["door"]}


def mentions(r, words):
    s = r.get("seen") or {}
    names = " | ".join(o.get("name", "").lower() for o in s.get("objects", []))
    text = names + " | " + (s.get("summary") or "").lower()
    return any(w in text for w in words)


def predict(recs, pts, **p):
    vis = np.zeros(len(recs), bool)
    for (x, y) in pts:
        vis |= V.visible(x, y, recs, **p)[0]
    return vis


def prf(pred, truth):
    tp = int((pred & truth).sum()); fp = int((pred & ~truth).sum()); fn = int((~pred & truth).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3)}


def score(recs, marks, **p):
    per, P, T = {}, [], []
    for name, (words, pts) in marks.items():
        truth = np.array([mentions(r, words) for r in recs])
        pred = predict(recs, pts, **p)
        per[name] = prf(pred, truth)
        P.append(pred); T.append(truth)
    micro = prf(np.concatenate(P), np.concatenate(T))
    macro = round(float(np.mean([v["f1"] for v in per.values()])), 3)
    return {"per": per, "micro": micro, "macro_f1": macro}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    recs = G.records("current_map")
    marks = {k: (v[0], v[1]) for k, v in LANDMARKS.items()}
    grid = []
    for hfov, rng, occ, margin, sr in itertools.product([73, 79, 90], [1.5, 2, 2.5, 3, 4, 5, 6, 8],
                                                         [False, True], [0.2, 0.4, 0.6], [0.0, 1.0, 1.5]):
        if not occ and (margin != 0.4 or sr != 0.0):
            continue
        s = score(recs, marks, hfov=hfov, max_range=rng, occlusion=occ, margin=margin, self_radius=sr)
        grid.append({"hfov": hfov, "max_range": rng, "occlusion": occ, "margin": margin, "self_radius": sr,
                     "micro": s["micro"], "macro_f1": s["macro_f1"]})
        print(f"hfov {hfov} range {rng} occ {occ!s:5} margin {margin} self {sr}: micro F1 {s['micro']['f1']:.3f} "
              f"(P {s['micro']['precision']:.2f} R {s['micro']['recall']:.2f}) macro {s['macro_f1']:.3f}")
    best = max(grid, key=lambda g: (g["macro_f1"], g["micro"]["f1"]))
    bp = dict(hfov=best["hfov"], max_range=best["max_range"], occlusion=best["occlusion"], margin=best["margin"],
              self_radius=best["self_radius"])
    best_occ = max((g for g in grid if g["occlusion"]), key=lambda g: g["macro_f1"])
    best_noocc = max((g for g in grid if not g["occlusion"]), key=lambda g: g["macro_f1"])
    detail = score(recs, marks, **bp)

    # Where the misses come from at the best setting: outside the FOV, beyond range, or occluded.
    why = {}
    for name, (words, pts) in marks.items():
        truth = np.array([mentions(r, words) for r in recs])
        pred = predict(recs, pts, **bp)
        miss = np.flatnonzero(truth & ~pred)
        c = {"outside_fov": 0, "beyond_range": 0, "occluded": 0}
        for i in miss:
            r = [recs[i]]
            best_case = None
            for (x, y) in pts:
                _, d, off, _ = V.visible(x, y, r, **bp)
                if abs(off[0]) > bp["hfov"] / 2:
                    k = "outside_fov"
                elif d[0] > bp["max_range"]:
                    k = "beyond_range"
                else:
                    k = "occluded"
                order = ["occluded", "beyond_range", "outside_fov"]
                best_case = k if best_case is None or order.index(k) < order.index(best_case) else best_case
            c[best_case] += 1
        why[name] = c

    # Independent place pins (hand-set targets) at the best setting.
    pmarks = {k: (PLACE_WORDS.get(k, LANDMARKS[k][0] if k in LANDMARKS else [k]), pts) for k, pts in PLACE_PINS.items()}
    place = score(recs, pmarks, **bp)

    # Pose quality: pictures from the old map epoch scored against current-map pins (FOV/range only: wrong frame).
    old = G.records("old_map")
    old_s = score(old, marks, **dict(bp, occlusion=False))
    cur_noocc = score(recs, marks, **dict(bp, occlusion=False))

    # Across check: described `across` vs predicted across for true positives.
    da = []
    for name, (words, pts) in marks.items():
        for r in recs:
            objs = [o for o in (r.get("seen") or {}).get("objects", [])
                    if any(w in o.get("name", "").lower() for w in words) and o.get("across") is not None]
            if not objs:
                continue
            for (x, y) in pts:
                v, d, off, ac = V.visible(x, y, [r], **bp)
                if v[0]:
                    da.append(min(abs(o["across"] - ac[0]) for o in objs))
    res = {"best": best, "best_with_occlusion": best_occ, "best_without_occlusion": best_noocc,
           "best_detail": detail, "misses_by_cause": why, "place_pins": place,
           "old_epoch_vs_current_pins_no_occlusion": {"old": old_s["micro"], "current": cur_noocc["micro"],
                                                     "old_n": len(old), "current_n": len(recs)},
           "across_error": {"n": len(da), "median": round(float(np.median(da)), 3) if da else None,
                            "p90": round(float(np.percentile(da, 90)), 3) if da else None},
           "grid": grid, "landmarks": {k: {"words": v[0], "pins": v[1], "pin": v[2], "movable": v[3]}
                                       for k, v in LANDMARKS.items()}}
    (OUT / "validation.json").write_text(json.dumps(res, indent=1))
    print("\nbest", best)
    print("best with occlusion", best_occ["hfov"], best_occ["max_range"], best_occ["margin"], best_occ["self_radius"],
          best_occ["macro_f1"])
    print("best without occlusion", best_noocc["hfov"], best_noocc["max_range"], best_noocc["macro_f1"])
    for k, v in detail["per"].items():
        print(f"  {k:18} P {v['precision']:.2f} R {v['recall']:.2f} F1 {v['f1']:.2f}  (tp {v['tp']}, fp {v['fp']}, "
              f"fn {v['fn']}) misses {why[k]}")
    print("place pins", {k: v["f1"] for k, v in place["per"].items()})
    print("old epoch", old_s["micro"], "current (no occl.)", cur_noocc["micro"])
    print("across error", res["across_error"])


if __name__ == "__main__":
    main()
