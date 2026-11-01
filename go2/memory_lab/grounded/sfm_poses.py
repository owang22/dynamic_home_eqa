"""Camera poses from the pictures themselves (2026-10-30): structure from motion over the dog's own frames.

    <venv with pycolmap 4.2>/bin/python sfm_poses.py [--work DIR] [--day Fri,Sat]

The lidar pose stored with each picture is off by ~9 deg (median) on trail frames, so anything placed with it, a
planted object or a described object's sight line, slides against the scene from frame to frame. Here every picture
is registered against the static structure the frames share (ceiling lights, cabinets, desks, walls) with COLMAP:
SIFT on the 640x360 frames, one shared camera (SIMPLE_RADIAL, f about 388 px), pairs proposed from the lidar poses
(within 3.5 m and 100 deg, plus time neighbours), global mapping, then one similarity transform onto the lidar map
fitted robustly to the camera centres (so the lidar sets scale and frame, but each picture's heading and position
come from vision). Moved chairs and people fall out as outliers.
Writes data/memory_lab/grounded/sfm/poses.json ({id: x, y, yaw_deg, lidar_x, lidar_y, lidar_yaw_deg}) and
summary.json (how many registered, position and heading differences to lidar, by source).

Result 10-30 (all 2230 current-map frames): 2169 registered, 1.0 px reprojection error, but the model is folded (camera
centres are not planar: principal spreads 104/81/35) and only 14% of frames fit any 2D similarity to the lidar map,
so the poses are unusable. Next to try: incremental mapping one day at a time with the lidar poses as priors.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pycolmap
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
import grid as G  # noqa: E402

OUT = HERE.parents[1] / "data/memory_lab/grounded/sfm"


def heading(r):
    return r["yaw_deg"] + (r.get("look_deg") or 0.0)


def log(s):
    print(time.strftime("%H:%M:%S"), s, flush=True)


def main(work, days):
    work = Path(work)
    (work / "images").mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    recs = sorted(G.records("current_map"), key=lambda r: r["t"])
    if days:
        recs = [r for r in recs if time.strftime("%a", time.localtime(r["t"])) in days]
    for r in recs:
        f = work / "images" / f"{r['id']}.jpg"
        if not f.exists():
            im = Image.open(r["path"]).convert("RGB")
            if im.width != 640:
                im = im.resize((640, 360), Image.LANCZOS)
            im.save(f, quality=92)
    names = [f"{r['id']}.jpg" for r in recs]
    log(f"{len(recs)} pictures")
    db = work / "db.db"
    if not db.exists():
        ro = pycolmap.ImageReaderOptions()
        ro.camera_model = "SIMPLE_RADIAL"
        ro.camera_params = "388,320,180,0"
        eo = pycolmap.FeatureExtractionOptions()
        eo.num_threads = 20
        eo.sift.max_num_features = 4096
        pycolmap.extract_features(db, work / "images", image_names=names, camera_mode=pycolmap.CameraMode.SINGLE,
                                  reader_options=ro, extraction_options=eo)
        log("features done")
        # pairs from the lidar poses: near in space and roughly facing the same way, plus neighbours in time
        P = np.array([[r["x"], r["y"]] for r in recs])
        H = np.array([heading(r) for r in recs])
        pairs = set()
        for i in range(len(recs)):
            d = np.hypot(*(P - P[i]).T)
            dh = np.abs((H - H[i] + 540) % 360 - 180)
            score = d + dh / 45
            ok = np.flatnonzero((d < 3.5) & (dh < 100))
            for j in ok[np.argsort(score[ok])][:30]:
                if j != i:
                    pairs.add((min(i, j), max(i, j)))
            for j in range(i + 1, min(len(recs), i + 4)):
                pairs.add((i, j))
        (work / "pairs.txt").write_text("\n".join(f"{names[a]} {names[b]}" for a, b in sorted(pairs)))
        log(f"{len(pairs)} pairs")
        po = pycolmap.ImportedPairingOptions()
        po.match_list_path = str(work / "pairs.txt")
        mo = pycolmap.FeatureMatchingOptions()
        mo.num_threads = 20
        pycolmap.match_image_pairs(db, matching_options=mo, pairing_options=po)
        log("matching done")
    recon_dir = work / "sparse"
    recon_dir.mkdir(exist_ok=True)
    recs_by = {f"{r['id']}.jpg": r for r in recs}
    models = pycolmap.global_mapping(db, work / "images", recon_dir)
    log(f"mapping done: {[(k, m.num_reg_images()) for k, m in models.items()]}")
    rec = max(models.values(), key=lambda m: m.num_reg_images())
    reg = list(rec.images.values())
    src = np.array([im.projection_center() for im in reg])
    tgt = np.array([[recs_by[im.name]["x"], recs_by[im.name]["y"], 0.4] for im in reg])
    ro = pycolmap.RANSACOptions()
    ro.max_error = 0.6
    sim = pycolmap.estimate_sim3d_robust(src, tgt, ro)
    sim = sim["tgt_from_src"] if isinstance(sim, dict) else sim
    R = sim.rotation.matrix()
    out, dpos, dyaw = {}, [], []
    for im in reg:
        c = sim * im.projection_center()
        view = R @ (im.cam_from_world().rotation.inverse() * np.array([0.0, 0.0, 1.0]))
        yaw = math.degrees(math.atan2(view[1], view[0]))
        r = recs_by[im.name]
        dp = math.hypot(c[0] - r["x"], c[1] - r["y"])
        dy = (yaw - heading(r) + 540) % 360 - 180
        out[r["id"]] = {"x": round(float(c[0]), 3), "y": round(float(c[1]), 3), "z": round(float(c[2]), 3),
                        "yaw_deg": round(yaw, 1), "lidar_x": r["x"], "lidar_y": r["y"],
                        "lidar_yaw_deg": round(heading(r), 1), "d_pos": round(dp, 3), "d_yaw": round(dy, 1),
                        "source": r["source"], "t": r["t"]}
        dpos.append(dp)
        dyaw.append(dy)
    dpos, dyaw = np.array(dpos), np.array(dyaw)

    def stats(sel):
        return {"n": int(sel.sum()), "pos_median_m": round(float(np.median(dpos[sel])), 3),
                "pos_p90_m": round(float(np.percentile(dpos[sel], 90)), 3),
                "yaw_abs_median_deg": round(float(np.median(np.abs(dyaw[sel]))), 1),
                "yaw_abs_p90_deg": round(float(np.percentile(np.abs(dyaw[sel]), 90)), 1),
                "yaw_bias_deg": round(float(np.median(dyaw[sel])), 1)}
    srcs = np.array([out[recs_by[im.name]["id"]]["source"] for im in reg])
    summary = {"pictures": len(recs), "registered": len(reg), "models": {k: m.num_reg_images() for k, m in models.items()},
               "scale": round(float(sim.scale), 4), "z_spread_m": round(float(np.std([o["z"] for o in out.values()])), 3),
               "all": stats(np.ones(len(reg), bool)), "by_source": {s: stats(srcs == s) for s in set(srcs)}}
    (OUT / "poses.json").write_text(json.dumps(out))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    log(json.dumps(summary, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/claude-1027/-home-oliver/1cf2324c-6ed4-4f33-8742-5b7ec1df02cc/scratchpad/sfm")
    ap.add_argument("--day", default="")
    a = ap.parse_args()
    main(a.work, set(filter(None, a.day.split(","))))
