"""How accurately does the memory locate things? (experiment 2, 2026-10-28)

    python3 spatial.py            # all analyses; writes data/memory_lab/grounded/spatial/{results.json, *.png}

A described picture gives, for each object it names, `across` (0 = left edge, 1 = right edge). With the camera pose
that is a sight line on the map (memory.bearing_line). This file measures, on landmarks whose map position is known:
  (a) single sight lines: angle between the line and the true direction, by across, distance, pose epoch, source;
  (b) crossing N lines (least squares): position error for N = 2, 3, 5, 10, all;
  (c) the memory's own answer (memory_instances, which where_is reads): position error and duplicate instances.

Reusable by the planted-object pipeline: ray_of(record, across), triangulate(rays), true_bearing_err(ray, xy).

Map epochs: the map was rebuilt and saved 2026-10-23 15:15:52 (places were moved onto it that afternoon). Poses
before that are in the older map frame and were found good to about 1.5 m (memory_instances.pose_quality).
"""
import collections
import json
import math
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "lab_agent"
sys.path.insert(0, str(LAB))
import memory as M  # noqa: E402

OUT = M.DATA.parent / "memory_lab" / "grounded" / "spatial"
MAP_SAVED = 1792793752.0                 # 2026-10-23 15:15:52 PT
HFOV_CODE, HFOV_MEASURED = 73.0, 79.0    # memory.HFOV; the 10-23 calibration found about 79
DESCRIBERS = {"35b": "qwen3.6-35b-a3b-h100", "27b": "qwen3.8-27b-h100", "8b": "qwen3-vl-8b"}

# Landmarks. "hand": position from a place's target that Oliver set on the thing itself (places.json, new map frame).
# "consensus": no hand position; the crossing of every new-map sight line, so errors are spread, not bias.
LANDMARKS = {
    "water cooler": {"names": ["water cooler", "water dispenser"], "truth": "place:water_cooler"},
    "sofa": {"names": ["sofa", "couch", "leather couch"], "truth": "place:sofa"},
    "podium": {"names": ["podium"], "truth": "place:podium"},
    "printer": {"names": ["printer"], "truth": "consensus"},
    "whiteboard": {"names": ["whiteboard"], "truth": "consensus"},
    # not used for errors: the lab has several (consensus inlier rms 1.3 m and lines to the door and the west wall),
    # but counted in the duplicate-instance check
    "fire extinguisher": {"names": ["fire extinguisher"], "truth": "skip"},
    "refrigerator": {"names": ["refrigerator", "mini-fridge", "fridge"], "truth": "skip"},
}


def wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def ray_of(r, across, hfov=HFOV_MEASURED):
    """Sight line from picture record r to a thing at `across`: {"id","t","x","y","deg"} (map degrees, CCW)."""
    return {"id": r["id"], "t": r["t"], "x": r["x"], "y": r["y"],
            "deg": r["yaw_deg"] + r.get("look_deg", 0.0) + (0.5 - across) * hfov, "across": across}


def triangulate(rays, strict=True):
    """Least-squares crossing of sight lines. Returns (x, y, residual): residual = rms distance from the point to the
    lines (m). (None, None, None) if the lines are near-parallel, or (strict) the point is behind a camera."""
    if len(rays) < 2:
        return None, None, None
    A, v = np.zeros((2, 2)), np.zeros(2)
    for s in rays:
        b = math.radians(s["deg"])
        u = np.array([math.cos(b), math.sin(b)])
        P = np.eye(2) - np.outer(u, u)
        A += P
        v += P @ np.array([s["x"], s["y"]])
    if abs(np.linalg.det(A)) < 1e-3 * len(rays) ** 2:
        return None, None, None
    p = np.linalg.solve(A, v)
    d = []
    for s in rays:
        b = math.radians(s["deg"])
        dx, dy = p[0] - s["x"], p[1] - s["y"]
        if strict and dx * math.cos(b) + dy * math.sin(b) < 0.2:      # behind (or on) this camera
            return None, None, None
        d.append(abs(-dx * math.sin(b) + dy * math.cos(b)))
    return float(p[0]), float(p[1]), float(np.sqrt(np.mean(np.square(d))))


def true_bearing_err(ray, xy):
    """Signed angle (deg) from the true direction to xy to the sight line; + = line points left of the truth."""
    return wrap(ray["deg"] - math.degrees(math.atan2(xy[1] - ray["y"], xy[0] - ray["x"])))


def epoch(r):
    return "new_map" if r["t"] >= MAP_SAVED else "old_map"


def load_descriptions(key):
    out = {}
    for l in (M.DATA / f"descriptions_{DESCRIBERS[key]}.jsonl").read_text().splitlines():
        d = json.loads(l)
        if d.get("seen"):
            out[d["id"]] = d["seen"]
    return out


def sightings(recs, desc, names):
    """(record, across) for every picture whose description names the landmark (one per picture: if it lists the
    name twice, every entry is kept, since the lab may have two)."""
    out = []
    for r in recs:
        s = desc.get(r["id"])
        if not s or r.get("x") is None:
            continue
        for o in s.get("objects", []):
            if o.get("name", "").lower() in names and o.get("across") is not None:
                out.append((r, float(o["across"])))
    return out


def stats(xs):
    xs = [abs(x) for x in xs]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "median": round(float(np.median(xs)), 2), "p75": round(float(np.percentile(xs, 75)), 2),
            "p90": round(float(np.percentile(xs, 90)), 2)}


def fit_hfov(rows):
    """Least squares (true - yaw) = c + h * (0.5 - across): the effective HFOV h and a constant yaw offset c."""
    if len(rows) < 10:
        return None
    X = np.array([[1.0, 0.5 - a] for a, _ in rows])
    y = np.array([d for _, d in rows])
    (c, h), *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ np.array([c, h])
    return {"hfov_deg": round(float(h), 1), "yaw_offset_deg": round(float(c), 1), "rms_after_fit_deg":
            round(float(np.sqrt(np.mean(res ** 2))), 1), "n": len(rows)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    random.seed(0)
    recs = M.load()
    P = M.places()
    descs = {k: load_descriptions(k) for k in DESCRIBERS}
    res = {"landmarks": {}, "notes": []}

    # 1. truth positions
    truth = {}
    for lm, spec in LANDMARKS.items():
        if spec["truth"].startswith("place:"):
            t = P[spec["truth"].split(":")[1]]["target"]
            truth[lm] = (t["x"], t["y"], "hand (place target)")
    for lm, spec in LANDMARKS.items():
        if spec["truth"] == "consensus":
            rays = [ray_of(r, a) for r, a in sightings(recs, descs["35b"], spec["names"]) if epoch(r) == "new_map"]
            x, y, rr = robust_cross(rays)
            if x is not None:
                truth[lm] = (x, y, f"consensus of {len(rays)} new-map lines (35B), inlier rms {rr:.2f} m")

    # 2. single sight lines, by describer / epoch / source / across / distance; fit effective HFOV
    single = {}
    rows_all = []
    for key, desc in descs.items():
        for lm, spec in LANDMARKS.items():
            if lm not in truth:
                continue
            tx, ty, _ = truth[lm]
            for r, a in sightings(recs, desc, spec["names"]):
                dist = math.hypot(tx - r["x"], ty - r["y"])
                rel = wrap(math.degrees(math.atan2(ty - r["y"], tx - r["x"])) - r["yaw_deg"])
                rows_all.append({"describer": key, "lm": lm, "id": r["id"], "epoch": epoch(r), "source": r["source"],
                                 "across": a, "dist": dist, "rel": rel, "hand": truth[lm][2].startswith("hand"),
                                 "err73": true_bearing_err(ray_of(r, a, HFOV_CODE), (tx, ty)),
                                 "err79": true_bearing_err(ray_of(r, a, HFOV_MEASURED), (tx, ty))})
    # in view: the true direction is inside the picture (+10 deg margin); else the picture shows another one of the
    # kind, or the name is wrong, or the pose is badly off
    for row in rows_all:
        row["in_view"] = abs(row["rel"]) <= HFOV_MEASURED / 2 + 10
    json.dump(rows_all, (OUT / "rays.json").open("w"))

    def sel(**kw):
        return [r for r in rows_all if all(r[k] == v for k, v in kw.items())]

    for key in DESCRIBERS:
        for ep in ("new_map", "old_map"):
            rows = sel(describer=key, epoch=ep, hand=True)
            iv = [r for r in rows if r["in_view"]]
            single[f"{key}/{ep}"] = {"mentions": len(rows), "in_view_frac": round(len(iv) / max(1, len(rows)), 2),
                                     "err_hfov73": stats([r["err73"] for r in iv]),
                                     "err_hfov79": stats([r["err79"] for r in iv]),
                                     "hfov_fit": fit_hfov([(r["across"], r["rel"]) for r in iv])}
    res["single_ray_hand_landmarks"] = single
    # by distance / across / source (35B, new map, hand landmarks, in view)
    base = [r for r in sel(describer="35b", epoch="new_map", hand=True) if r["in_view"]]
    res["by_distance"] = {f"{lo}-{hi} m": stats([r["err79"] for r in base if lo <= r["dist"] < hi])
                          for lo, hi in ((0, 1.5), (1.5, 3), (3, 5), (5, 99))}
    res["by_across"] = {f"{lo:.1f}-{hi:.1f}": stats([r["err79"] for r in base if lo <= r["across"] < hi + 1e-9])
                        for lo, hi in ((0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0))}
    res["by_source"] = {s: stats([r["err79"] for r in base if r["source"] == s]) for s in ("trail", "photo", "look_around")}
    res["across_values"] = collections.Counter(round(r["across"], 2) for r in sel(describer="35b")).most_common(12)
    # signed bias per landmark (35B new map): a consistent sign = truth or pose bias rather than noise
    res["signed_bias_deg"] = {lm: round(float(np.median([r["err79"] for r in base if r["lm"] == lm])), 1)
                              for lm in {r["lm"] for r in base}}

    # 3. crossing N lines (35B, rays in view of the truth), random subsets, per epoch
    tri = {}
    for lm in truth:
        tx, ty, src = truth[lm]
        out = {"truth": [round(tx, 2), round(ty, 2)], "truth_source": src}
        for ep in ("new_map", "old_map"):
            rays = [ray_of(rec, a) for rec, a in sightings(recs, descs["35b"], LANDMARKS[lm]["names"])
                    if epoch(rec) == ep]
            out[ep] = {"lines": len(rays)}
            # "all": every line naming it (what a memory without the truth has); "in_view": only lines whose picture
            # could show this one (drops other things of the kind, at the cost of using the truth to choose)
            for flt in ("all", "in_view"):
                use = rays if flt == "all" else [s for s in rays if in_view_of(s, (tx, ty))]
                out[ep][flt] = by_n(use, tx, ty)
        tri[lm] = out
    res["triangulation_35b"] = tri

    # 4. the memory's own answer: object instances (what where_is reads)
    res["instances"] = instances_check(truth)
    res["truth"] = {k: [round(v[0], 2), round(v[1], 2), v[2]] for k, v in truth.items()}
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str))
    plots(rows_all, truth, recs, descs["35b"])
    print(json.dumps({k: res[k] for k in ("single_ray_hand_landmarks", "by_distance", "by_source", "signed_bias_deg")},
                     indent=1)[:4000])


def in_view_of(ray, xy):
    """Is xy inside the picture this ray came from (+10 deg margin)?"""
    rel = wrap(math.degrees(math.atan2(xy[1] - ray["y"], xy[0] - ray["x"])) - (ray["deg"] - (0.5 - ray["across"]) * HFOV_MEASURED))
    return abs(rel) <= HFOV_MEASURED / 2 + 10


def by_n(rays, tx, ty):
    """Position error of crossing N random lines (200 draws), N = 2, 3, 5, 10; "all" = robust crossing of every line."""
    byN = {"lines": len(rays)}
    for N in (2, 3, 5, 10, "all"):
        errs = []
        for _ in range(200 if N != "all" else 1):
            sub = rays if N == "all" else (random.sample(rays, N) if len(rays) >= N else None)
            if not sub:
                break
            x, y, _ = robust_cross(sub) if N == "all" else triangulate(sub)
            if x is not None:
                errs.append(math.hypot(x - tx, y - ty))
        byN[str(N)] = {"n_ok": len(errs), **{k: v for k, v in stats(errs).items() if k != "n"}}
    return byN


def robust_cross(rays, iters=3, keep=0.6):
    """Cross all lines, then re-cross the `keep` fraction closest to the point (drops lines to other things of the
    same kind). Returns (x, y, rms of kept)."""
    x, y, rr = triangulate(rays, strict=False)
    sub = rays
    for _ in range(iters):
        if x is None:
            return None, None, None
        d = []
        for s in rays:
            b = math.radians(s["deg"])
            dx, dy = x - s["x"], y - s["y"]
            ahead = dx * math.cos(b) + dy * math.sin(b)
            d.append((abs(-dx * math.sin(b) + dy * math.cos(b)) if ahead > 0.2 else 1e9, s))
        d.sort(key=lambda t: t[0])
        sub = [s for _, s in d[:max(2, int(len(d) * keep))]]
        x, y, rr = triangulate(sub, strict=False)
    return x, y, rr


def instances_check(truth):
    import memory_instances as MI
    # Two states: the saved instances.json (what where_is answered from until today), and a rebuild from the current
    # index without saving (no VLM calls: fresh_instances() would also ask distances for ~2700 new pictures and
    # write instances.json, which this experiment must not do).
    out = {}
    for label, insts in (("saved", MI.load_instances()), ("rebuilt_now", MI.build(M.load(), save=False))):
        out[label] = one_instances_check(MI, insts, truth)
    return out


def one_instances_check(MI, insts, truth):
    out = {"n_instances": len(insts)}
    for lm, spec in LANDMARKS.items():
        hit = [i for i in insts if i["name"].lower() in spec["names"]]
        row = {"instances": len(hit)}
        if lm in truth and hit:
            tx, ty, _ = truth[lm]
            ds = sorted((math.hypot(i["x"] - tx, i["y"] - ty), i) for i in hit)
            row["nearest_m"] = round(ds[0][0], 2)
            row["within_1.5m"] = sum(d < 1.5 for d, _ in ds)
            row["top"] = [{"x": i["x"], "y": i["y"], "unc": i["uncertainty_m"], "n_pics": i["n_pictures"],
                           "how": i["how"], "err_m": round(d, 2)} for d, i in ds[:5]]
            # what where_is would answer first: MI.match order
            same, other = MI.match(lm, insts)
            first = (same or other or [None])[0]
            if first:
                row["where_is_first"] = {"x": first["x"], "y": first["y"], "err_m": round(math.hypot(first["x"] - tx,
                                         first["y"] - ty), 2), "n_pics": first["n_pictures"], "colour": first["colour"]}
        out[lm] = row
    return out


def plots(rows, truth, recs, desc):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    # error histograms by describer (new map, hand landmarks, in view)
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for key in DESCRIBERS:
        e = [r["err79"] for r in rows if r["describer"] == key and r["epoch"] == "new_map" and r["hand"] and r["in_view"]]
        ax[0].hist(e, bins=np.arange(-50, 51, 4), histtype="step", label=f"{key} (n={len(e)})")
    ax[0].set_xlabel("sight line minus true direction (deg), HFOV 79, new map"); ax[0].legend()
    b = [r for r in rows if r["describer"] == "35b" and r["epoch"] == "new_map" and r["hand"] and r["in_view"]]
    ax[1].scatter([r["across"] for r in b], [r["rel"] for r in b], s=8, alpha=.5)
    xs = np.linspace(0, 1, 5)
    ax[1].plot(xs, (0.5 - xs) * 79, "k-", label="HFOV 79")
    ax[1].plot(xs, (0.5 - xs) * 73, "k--", label="HFOV 73")
    ax[1].set_xlabel("across (35B)"); ax[1].set_ylabel("true direction minus camera yaw (deg)"); ax[1].legend()
    fig.tight_layout(); fig.savefig(OUT / "single_ray_errors.png", dpi=110); plt.close(fig)
    # map with truth, camera poses and lines for the hand landmarks
    meta = json.loads((M.DATA / "instances" / "map_meta.json").read_text())
    im = np.array(Image.open(M.DATA / "instances" / "map.png"))
    res_, (ox, oy) = meta["resolution"], meta["origin"]
    ext = [ox, ox + im.shape[1] * res_, oy, oy + im.shape[0] * res_]
    fig, ax = plt.subplots(figsize=(9, 9))
    ax.imshow(im, cmap="gray", extent=ext, origin="lower" if False else "upper")
    cols = {"water cooler": "tab:blue", "sofa": "tab:orange", "podium": "tab:green", "fire extinguisher": "tab:red",
            "printer": "tab:purple", "refrigerator": "tab:brown", "whiteboard": "tab:pink"}
    byid = {r["id"]: r for r in recs}
    for lm, (tx, ty, src) in truth.items():
        c = cols.get(lm, "k")
        sub = [r for r in rows if r["lm"] == lm and r["describer"] == "35b" and r["epoch"] == "new_map"]
        for r in sub[:60]:
            rec = byid[r["id"]]
            ray = ray_of(rec, r["across"])
            b = math.radians(ray["deg"])
            ax.plot([rec["x"], rec["x"] + 4 * math.cos(b)], [rec["y"], rec["y"] + 4 * math.sin(b)], color=c, lw=.4, alpha=.5)
        ax.plot(tx, ty, "*", ms=16, color=c, mec="k", label=f"{lm} ({src.split(' ')[0]})")
    ax.set_xlim(-7, 6); ax.set_ylim(-5, 6); ax.legend(loc="lower left", fontsize=8)
    ax.set_title("35B sight lines (new map, up to 60 per landmark, 4 m) and landmark positions")
    fig.tight_layout(); fig.savefig(OUT / "map_rays.png", dpi=110); plt.close(fig)


LOCATE_ASK = ("A robot dog's camera picture (camera 0.4 m above the floor, about 73 degrees wide). Is {thing} in it? If "
              "yes: where is its centre across the picture (0 = left edge, 1 = right edge), and about how many metres "
              "from the camera is it? If no, across 0.5 and metres 1. First give your reason in one short sentence.")
LOCATE_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {"why": {"type": "string"},
                 "present": {"type": "string", "enum": ["yes", "no"]},
                 "across": {"type": "number", "minimum": 0, "maximum": 1},
                 "metres_away": {"type": "number", "minimum": 0.2, "maximum": 8}},
                 "required": ["why", "present", "across", "metres_away"]}


def locate_eval(trials=5, per=4):
    """server.locate's method on pictures that name the landmark (as the agent would pass ids it has looked at):
    the vision model gives across + distance per picture, then lines cross if they are >= 15 deg and >= 0.5 m apart,
    else the newest line at the guessed distance. Same prompt/schema/gates as server.locate, without its console
    call for a standing spot. Vision model: the H100 35B only (fallback=False), trials * per calls per landmark."""
    random.seed(1)
    recs = M.load()
    P = M.places()
    d35 = load_descriptions("35b")
    out = {}
    for lm, spec in LANDMARKS.items():
        if not spec["truth"].startswith("place:"):
            continue
        t = P[spec["truth"].split(":")[1]]["target"]
        tx, ty = t["x"], t["y"]
        pool = [(r, a) for r, a in sightings(recs, d35, spec["names"]) if epoch(r) == "new_map"]
        res = []
        for k in range(trials):
            pick = random.sample(pool, min(per, len(pool)))
            sights = []
            for r, _ in pick:
                try:
                    a = M.ask_vlm(LOCATE_ASK.format(thing=f"the {lm}"), [Path(r["path"]).read_bytes()], LOCATE_SCHEMA, 400)
                except Exception as e:  # noqa: BLE001
                    sights.append({"id": r["id"], "error": str(e)[:100]})
                    continue
                if a["present"] == "yes":
                    ray = ray_of(r, a["across"], HFOV_CODE)          # server.locate uses memory.HFOV (73)
                    sights.append({**ray, "d": a["metres_away"], "true_d": round(math.hypot(tx - r["x"], ty - r["y"]), 2),
                                   "ang_err": round(true_bearing_err(ray, (tx, ty)), 1)})
            ok = [s for s in sights if "deg" in s]
            pos, how = None, "not found"
            if len(ok) >= 2:
                spread = max(abs(wrap(s["deg"] - u["deg"])) for s in ok for u in ok)
                base = max(math.hypot(s["x"] - u["x"], s["y"] - u["y"]) for s in ok for u in ok)
                if spread >= 15 and base >= 0.5:
                    x, y, _ = triangulate(ok)
                    if x is not None:
                        pos, how = (x, y), f"crossing of {len(ok)}"
            if pos is None and ok:
                s = max(ok, key=lambda s: s["t"])
                b = math.radians(s["deg"])
                pos, how = (s["x"] + s["d"] * math.cos(b), s["y"] + s["d"] * math.sin(b)), "one line + distance guess"
            res.append({"ids": [r["id"] for r, _ in pick], "found": len(ok), "how": how,
                        "err_m": None if pos is None else round(math.hypot(pos[0] - tx, pos[1] - ty), 2),
                        "sights": sights})
        errs = [r["err_m"] for r in res if r["err_m"] is not None]
        out[lm] = {"trials": res, "err_m": stats(errs),
                   "dist_ratio_median": round(float(np.median([s["d"] / s["true_d"] for r in res for s in r["sights"]
                                                               if "d" in s and s["true_d"] > 0])), 2)
                   if any("d" in s for r in res for s in r["sights"]) else None}
        print(lm, out[lm]["err_m"], [r["how"] for r in res])
    (OUT / "locate.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["locate"]:
        locate_eval()
    else:
        main()
