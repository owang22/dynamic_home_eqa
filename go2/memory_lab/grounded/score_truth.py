"""Score the visibility model against the 35B's direct yes/no answers (truth.jsonl from truth.py), 2026-10-28.

The sample is uniform within each landmark's loose set (HFOV 100, 8 m, no occlusion), so precision and recall over it
estimate those of the loose set; the controls (pictures outside it) check that "outside the loose set" means unseen.
Also reports the same metrics for the 35B descriptions (do they name what the yes/no answer says is there?).

    python3 score_truth.py
"""
import itertools
import json
from collections import defaultdict

import numpy as np

import grid as G
import validate as VA
import visibility as V

OUT = G.OUT / "visibility"


def main():
    rows = [json.loads(l) for l in (OUT / "truth.jsonl").read_text().splitlines()]
    rows = [r for r in rows if "visible" in r]
    by = {r["id"]: r for r in G.records("current_map")}
    ctrl = [r for r in rows if r["stratum"] == "control"]
    loose = [r for r in rows if r["stratum"] == "loose" and r["id"] in by]
    res = {"answers": len(rows), "controls": len(ctrl),
           "controls_yes": sum(r["visible"] for r in ctrl),
           "loose_yes_rate": round(float(np.mean([r["visible"] for r in loose])), 3)}
    groups = defaultdict(list)
    for r in loose:
        groups[r["landmark"]].append(r)

    def evaluate(**p):
        per, P, T = {}, [], []
        for name, rs in groups.items():
            recs = [by[r["id"]] for r in rs]
            truth = np.array([r["visible"] for r in rs])
            pred = VA.predict(recs, VA.LANDMARKS[name][1], **p)
            per[name] = VA.prf(pred, truth); P.append(pred); T.append(truth)
        micro = VA.prf(np.concatenate(P), np.concatenate(T))
        return per, micro, round(float(np.mean([v["f1"] for v in per.values()])), 3)

    sweep = []
    for hfov, rng, occ, sr in itertools.product([73, 79, 90], [2, 3, 4, 5, 6, 8], [False, True], [0.0, 1.0]):
        if not occ and sr:
            continue
        per, micro, macro = evaluate(hfov=hfov, max_range=rng, occlusion=occ, margin=0.2, self_radius=sr)
        sweep.append({"hfov": hfov, "max_range": rng, "occlusion": occ, "self_radius": sr, "micro": micro,
                      "macro_f1": macro})
    best = max(sweep, key=lambda s: (s["macro_f1"], s["micro"]["f1"]))
    default = dict(hfov=V.HFOV, max_range=V.MAX_RANGE, occlusion=True, margin=V.MARGIN, self_radius=V.SELF_RADIUS)
    per_d, micro_d, macro_d = evaluate(**default)
    noocc = max((s for s in sweep if not s["occlusion"]), key=lambda s: s["macro_f1"])

    # Descriptions vs yes/no truth: how often the description names a thing the yes/no answer says is there.
    dn = {}
    for name, rs in groups.items():
        truth = np.array([r["visible"] for r in rs])
        named = np.array([VA.mentions(by[r["id"]], VA.LANDMARKS[name][0]) for r in rs])
        dn[name] = VA.prf(named, truth)
    allT = np.concatenate([[r["visible"] for r in rs] for rs in groups.values()])
    allN = np.concatenate([[VA.mentions(by[r["id"]], VA.LANDMARKS[n][0]) for r in rs] for n, rs in groups.items()])
    # Distance profile: yes rate by distance band, for pictures with the landmark inside HFOV 79.
    bands = defaultdict(lambda: [0, 0])
    for name, rs in groups.items():
        recs = [by[r["id"]] for r in rs]
        best_d = np.full(len(rs), np.inf); inf = np.zeros(len(rs), bool)
        for (x, y) in VA.LANDMARKS[name][1]:
            v, d, off, _ = V.visible(x, y, recs, hfov=79, max_range=99, occlusion=False)
            best_d = np.where(v & (d < best_d), d, best_d); inf |= v
        for i, r in enumerate(rs):
            if inf[i]:
                b = f"{int(best_d[i])}-{int(best_d[i]) + 1} m"
                bands[b][0] += r["visible"]; bands[b][1] += 1
    res.update({"best": best, "best_without_occlusion": noocc,
                "default": {"params": default, "per": per_d, "micro": micro_d, "macro_f1": macro_d},
                "descriptions_vs_truth": {"per": dn, "micro": VA.prf(allN, allT)},
                "yes_rate_by_distance_in_fov": {k: [v[0], v[1], round(v[0] / v[1], 2)] for k, v in sorted(bands.items())},
                "sweep": sweep})
    (OUT / "truth_scores.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ["answers", "controls", "controls_yes", "loose_yes_rate"]}))
    print("best", best)
    print("best w/o occlusion", noocc["hfov"], noocc["max_range"], noocc["micro"], noocc["macro_f1"])
    print("default", default, micro_d, macro_d)
    for k, v in per_d.items():
        print(f"  {k:18} P {v['precision']:.2f} R {v['recall']:.2f} F1 {v['f1']:.2f}   description names it: "
              f"P {dn[k]['precision']:.2f} R {dn[k]['recall']:.2f}")
    print("descriptions overall", res["descriptions_vs_truth"]["micro"])
    print("yes rate by distance", res["yes_rate_by_distance_in_fov"])


if __name__ == "__main__":
    main()
