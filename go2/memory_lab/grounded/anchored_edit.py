"""Realistic objects placed by what the picture shows, not by the dog's pose (2026-10-31).

    python3 anchored_edit.py pilot [--per 8] [--steps 40]     # a few anchors x frames that show them, plus a sheet to look at

The cutouts in plant.py are placed with the lidar pose, whose heading is off by ~9 deg on trail frames, so a planted
cone slides against the scene from frame to frame. Here the image-edit model on the H100 (:8310, Qwen-Image-Edit-2511)
puts the object relative to a static landmark it can see in the frame ("on the grey couch", "on the floor in front of
the podium"), so it lands in the same physical place whichever way the dog was facing. Frames are the ones whose
description names the landmark, spread over days and viewpoints. Placements that only make sense from one side
("left of") are avoided; on / in front of / leaning against hold from most viewpoints.
Output: data/memory_lab/grounded/anchored/<run>/<anchor>/<record id>.jpg, manifest.json and sheet_<anchor>.jpg
(original above, edited below).
"""
import argparse
import base64
import io
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
import grid as G  # noqa: E402

OUT = G.OUT / "anchored"
EDIT_URL = "http://172.17.45.79:8310/edit"

# landmark -> (names the describer uses for it, the object, the edit instruction)
PILOT = {
    "sofa": (("couch", "sofa"), "backpack",
             "Add a red and black backpack sitting on the seat of the grey couch. Keep everything else in the picture "
             "exactly the same, same lighting and camera."),
    "podium": (("podium",), "delivery box",
               "Add a closed brown cardboard shipping box with packing tape on the floor right in front of the podium. "
               "Keep everything else in the picture exactly the same, same lighting and camera."),
    "water_cooler": (("water cooler", "water dispenser"), "wet floor sign",
                     "Add a yellow folding 'wet floor' caution sign standing on the floor right next to the water "
                     "cooler. Keep everything else in the picture exactly the same, same lighting and camera."),
}


def objects(r):
    s = r.get("seen")
    return s.get("objects", []) if isinstance(s, dict) else []


def heading(r):
    return r["yaw_deg"] + (r.get("look_deg") or 0.0)


def pick(recs, names, n):
    """Frames whose description names the landmark, spread out: farthest-point over (x, y, heading/60, day)."""
    hits = [r for r in recs if any(any(k in o.get("name", "").lower() for k in names) for o in objects(r))]
    if not hits:
        return []
    F = np.array([[r["x"], r["y"], np.cos(np.radians(heading(r))) * 1.5, np.sin(np.radians(heading(r))) * 1.5,
                   (r["t"] - hits[0]["t"]) / 86400 * 2] for r in hits])
    sel = [0]
    d = np.linalg.norm(F - F[0], axis=1)
    while len(sel) < min(n, len(hits)):
        j = int(np.argmax(d))
        sel.append(j)
        d = np.minimum(d, np.linalg.norm(F - F[j], axis=1))
    return sorted((hits[j] for j in sel), key=lambda r: r["t"])


def edit(path, prompt, steps, seed=1):
    b = Path(path).read_bytes()
    body = json.dumps({"image": base64.b64encode(b).decode(), "prompt": prompt, "steps": steps, "seed": seed}).encode()
    for attempt in range(60):
        try:
            req = urllib.request.Request(EDIT_URL, body, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=900) as f:
                d = json.load(f)
            return base64.b64decode(d["image"]), d.get("seconds")
        except urllib.error.HTTPError as e:
            if e.code != 503:
                raise
            time.sleep(120)                       # no free GPU: wait, quietly
    raise RuntimeError("no GPU for 2 h")


def sheet(pairs, out, w=320):
    h = w * 9 // 16
    im = Image.new("RGB", (w * len(pairs), h * 2 + 18), "white")
    d = ImageDraw.Draw(im)
    for i, (r, a, b) in enumerate(pairs):
        im.paste(Image.open(a).convert("RGB").resize((w, h)), (i * w, 0))
        im.paste(Image.open(b).convert("RGB").resize((w, h)), (i * w, h))
        d.text((i * w + 4, 2 * h + 3), f"{r['time'][:3]} {r['time'][-5:]} ({r['x']:.1f},{r['y']:.1f}) {heading(r):.0f}",
               fill="black")
    im.save(out, quality=88)


def pilot(run, per, steps):
    recs = sorted(G.records("current_map"), key=lambda r: r["t"])
    root = OUT / run
    man = {}
    jobs = []
    for anchor, (names, obj, prompt) in PILOT.items():
        (root / anchor).mkdir(parents=True, exist_ok=True)
        for r in pick(recs, names, per):
            jobs.append((anchor, obj, prompt, r))
    print(f"{len(jobs)} edits", flush=True)

    def one(j):
        anchor, obj, prompt, r = j
        dst = root / anchor / f"{r['id']}.jpg"
        if not dst.exists():
            t0 = time.time()
            img, secs = edit(r["path"], prompt, steps)
            dst.write_bytes(img)
            print(f"{time.strftime('%H:%M:%S')} {anchor} {r['id']} {time.time() - t0:.0f} s (server {secs})", flush=True)
        a = np.asarray(Image.open(r["path"]).convert("RGB"), float)
        b = np.asarray(Image.open(dst).convert("RGB").resize((a.shape[1], a.shape[0])), float)
        changed = float((np.abs(a - b).max(-1) > 40).mean())
        return anchor, {"id": r["id"], "time": r["time"], "x": r["x"], "y": r["y"], "heading": round(heading(r), 1),
                        "source": r["source"], "object": obj, "prompt": prompt, "edited": str(dst),
                        "original": r["path"], "changed_frac": round(changed, 4)}

    with ThreadPoolExecutor(2) as ex:
        for anchor, m in ex.map(one, jobs):
            man.setdefault(anchor, []).append(m)
    (root / "manifest.json").write_text(json.dumps(man, indent=1))
    by = {r["id"]: r for r in recs}
    for anchor, ms in man.items():
        sheet([(by[m["id"]], m["original"], m["edited"]) for m in ms], root / f"sheet_{anchor}.jpg")
    print("done", {a: len(m) for a, m in man.items()}, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pilot"])
    ap.add_argument("--run", default="pilot_anchor1")
    ap.add_argument("--per", type=int, default=8)
    ap.add_argument("--steps", type=int, default=40)
    a = ap.parse_args()
    pilot(a.run, a.per, a.steps)
