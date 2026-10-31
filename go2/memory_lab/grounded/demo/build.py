"""Data for the interactive memory demo page (2026-10-30).

    python3 build.py OUT_DIR

Writes OUT_DIR/data.json (current-map pictures with their descriptions and poses, places, map metadata, the planted
pilot1 run), OUT_DIR/map.png, OUT_DIR/s/<n>.jpg (thumbnail sheets, 8x8 per sheet; F* sheets 640x360, 3x3) and OUT_DIR/vis.bin (and vis.txt, the same in base64, which artifacts serve): for every
point of a 0.25 m grid over the mapped area, a bitset of the pictures that could have seen it (visibility.seen_by,
the model fitted in experiment 1).
"""
import base64
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[2] / "lab_agent"))
import grid as G  # noqa: E402
import memory as M  # noqa: E402
import visibility as V  # noqa: E402

TW, TH, COLS = 240, 135, 8
FW, FH, FCOLS = 640, 360, 3     # the trail frames' own size (photos are 1280x720, shrunk to this)
STEP = 0.25
PILOT = HERE.parents[2] / "data/memory_lab/grounded/planted/pilot1"


def sheets(paths, out, tag, tw=TW, th=TH, cols=COLS, quality=72):
    (out / "s").mkdir(parents=True, exist_ok=True)
    per = cols * cols
    for s in range(0, len(paths), per):
        sheet = Image.new("RGB", (tw * cols, th * cols), (40, 40, 40))
        for k, p in enumerate(paths[s:s + per]):
            im = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
            sheet.paste(im, ((k % cols) * tw, (k // cols) * th))
        sheet.save(out / "s" / f"{tag}{s // per}.jpg", quality=quality, optimize=True)


def slim(seen):
    seen = seen or {}
    return {"s": seen.get("summary", ""),
            "o": [[o.get("name", ""), o.get("colour", ""), o.get("on", ""), o.get("across")] for o in seen.get("objects", [])],
            "p": seen.get("people", 0), "pn": seen.get("people_notes", ""), "st": seen.get("states", [])}


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    recs = sorted(G.records("current_map"), key=lambda r: r["t"])
    pics = [{"id": r["id"], "t": r["t"], "x": r["x"], "y": r["y"],
             "h": round(r["yaw_deg"] + (r.get("look_deg") or 0.0), 1), "src": r["source"], **slim(r.get("seen"))}
            for r in recs]
    sheets([r["path"] for r in recs], out, "m")
    sheets([r["path"] for r in recs], out, "F", FW, FH, FCOLS, 80)      # full-size copies: the picture card, and what Ask shows Claude
    # planted run: the same pictures with an object composited in, and what the 35B said about them
    man = json.loads((PILOT / "manifest.json").read_text())
    idx = {r["id"]: i for i, r in enumerate(recs)}
    pf = [m for m in man["frames"] if m["id"] in idx and m.get("seen") and "error" not in m["seen"]]
    sheets([m["path"] for m in pf], out, "p")
    sheets([m["path"] for m in pf], out, "Fp", FW, FH, FCOLS, 80)
    planted = {"spec": man["spec"], "frames": [{"i": idx[m["id"]], "k": k, "placed": [p["plant"] for p in m["placed"]],
                                                 **slim(m["seen"])} for k, m in enumerate(pf)]}
    # visibility bitsets on a grid over the mapped area
    g = G.Grid()
    known = ~g.unknown
    xs = np.arange(-8.0, 7.2, STEP)
    ys = np.arange(-5.6, 9.0, STEP)
    pts, bits = [], []
    nbytes = (len(recs) + 7) // 8
    for y in ys:
        for x in xs:
            r, c = g.cell(x, y)
            r0, r1, c0, c1 = max(r - 3, 0), min(r + 4, g.H), max(c - 3, 0), min(c + 4, g.W)
            if r0 >= r1 or c0 >= c1 or not known[r0:r1, c0:c1].mean() > 0.5:
                continue
            seen = V.seen_by(float(x), float(y), recs)
            b = np.zeros(len(recs), bool)
            for pid, *_ in seen:
                b[idx[pid]] = True
            pts.append([round(float(x), 2), round(float(y), 2)])
            bits.append(np.packbits(b, bitorder="little").tobytes().ljust(nbytes, b"\0"))
    (out / "vis.bin").write_bytes(b"".join(bits))
    (out / "vis.txt").write_text(base64.b64encode(b"".join(bits)).decode())
    places = {}
    for pid, p in M.places().items():
        tx, ty = (p["target"]["x"], p["target"]["y"]) if p.get("target") else (p["x"], p["y"])
        b = np.zeros(len(recs), bool)
        for q, *_ in V.seen_by(tx, ty, recs):
            b[idx[q]] = True
        places[pid] = {"x": tx, "y": ty, "vis": base64.b64encode(np.packbits(b, bitorder="little").tobytes()).decode()}
    meta = json.loads((HERE.parents[2] / "data/lab_agent/instances/map_meta.json").read_text())
    shutil.copy(HERE.parents[2] / "data/lab_agent/instances/map.png", out / "map.png")
    data = {"built": M.clock(__import__("time").time()), "tw": TW, "th": TH, "cols": COLS, "fw": FW, "fh": FH, "fcols": FCOLS,
            "map": {"res": meta["resolution"], "origin": meta["origin"], "w": meta["width"], "h": meta["height"]},
            "grid": {"step": STEP, "pts": pts, "nbytes": nbytes},
            "pics": pics, "places": places, "planted": planted,
            "model": {"hfov": V.HFOV, "cam_hfov": V.CAM_HFOV, "range": V.MAX_RANGE}}
    (out / "data.json").write_text(json.dumps(data, separators=(",", ":")))
    print(len(pics), "pictures,", len(pf), "planted,", len(pts), "grid points,", len(places), "places")


if __name__ == "__main__":
    main(sys.argv[1])
