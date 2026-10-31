"""Plant objects into the dog's past camera frames at known map positions, so memory questions have an answer key (2026-10-28).

    python3 plant.py cutouts                    # make the cutouts (procedural cone and ball, the mop bucket cut from a photo)
    python3 plant.py demo                       # plant each cutout in a few frames, write a contact sheet to look at
    python3 plant.py run SPEC.json              # plant per spec, describe planted frames with the 35B, write a shadow index

Camera (checked 10-28 on the water cooler at 1.45 m: floor contact at row 285/360): pinhole, 0.40 m above the floor,
level, HFOV 79 deg, so f = (W/2) / tan(39.5 deg) (388 px at 640 wide). A floor object at distance d and bearing offset
off (left of centre positive, as in memory.bearing) sits with its base at row H/2 + f*0.40/d, its centre at column
W/2 - f*tan(off), and is f*height/d pixels tall. The lens is wide-angle with some barrel distortion, ignored here.

Which frames see a spot comes from visibility.seen_by (field of view, range, occlusion on the lidar map). Until that
exists the fallback is field of view + range only.

A spec is {"name": ..., "plants": [{"id", "cutout", "height_m", "x", "y", "since", "until"}]}. Times are
"YYYY-MM-DD HH:MM" local. Output in data/memory_lab/grounded/planted/<name>/: frames/<plant>/<record id>.jpg,
manifest.json (which frames got which plant, where in the image, distance) and index.jsonl, a copy of the live index
where planted frames point at the planted jpg and carry the 35B's description of it. The live index is never touched.
"""
import base64
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "lab_agent"))
sys.path.insert(0, str(HERE))
import memory as M  # noqa: E402

OUT = M.ROOT / "data" / "memory_lab" / "grounded"
CUT = OUT / "cutouts"
CAM_H, HFOV = 0.40, 79.0
H100_35B = ("http://172.17.45.79:8300/v1/chat/completions", "Qwen/Qwen3.6-35B-A3B-FP8")


# ---- cutouts ----

def make_cone(px=600):
    """An orange traffic cone with two white bands, shaded left to right, on a square black base. RGBA."""
    w, h = int(px * 0.62), px
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    base_h, top_w = int(h * 0.07), int(w * 0.12)
    d.rectangle([0, h - base_h, w - 1, h - 1], fill=(30, 30, 30, 255))
    bw = int(w * 0.82)
    x0, x1 = (w - bw) // 2, (w + bw) // 2
    d.polygon([(x0, h - base_h), (x1, h - base_h), (w // 2 + top_w // 2, 0), (w // 2 - top_w // 2, 0)],
              fill=(240, 100, 20, 255))
    a = np.array(im).astype(float)
    shade = np.linspace(1.15, 0.7, w)[None, :, None]             # light from the left
    a[..., :3] = np.clip(a[..., :3] * shade, 0, 255)
    im = Image.fromarray(a.astype(np.uint8))
    d = ImageDraw.Draw(im)
    for f0, f1 in ((0.30, 0.40), (0.55, 0.64)):                 # white bands, following the taper
        ya, yb = int(h * f0), int(h * f1)
        def half(y):
            t = y / (h - base_h)
            return top_w / 2 + t * (bw - top_w) / 2
        d.polygon([(w / 2 - half(ya), ya), (w / 2 + half(ya), ya), (w / 2 + half(yb), yb), (w / 2 - half(yb), yb)],
                  fill=(235, 235, 235, 255))
    return im


def make_ball(px=500, rgb=(225, 105, 35), seams=True):
    """A basketball (orange, black seams) or a plain exercise ball, radial shading. RGBA."""
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    yy, xx = np.mgrid[0:px, 0:px]
    c = (px - 1) / 2
    r = np.hypot(xx - c, yy - c) / c
    inside = r <= 1
    lx, ly = (xx - c * 0.6) / c, (yy - c * 0.55) / c              # highlight up-left
    shade = np.clip(1.25 - 0.55 * np.hypot(lx, ly), 0.45, 1.25)
    a = np.zeros((px, px, 4))
    a[..., 0], a[..., 1], a[..., 2] = rgb[0] * shade, rgb[1] * shade, rgb[2] * shade
    a[..., 3] = inside * 255
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    lw = max(2, px // 80) if seams else 0
    if lw:
        d.line([(c, 0), (c, px)], fill=(20, 20, 20, 255), width=lw)
        d.line([(0, c), (px, c)], fill=(20, 20, 20, 255), width=lw)
        d.arc([-px * 0.55, 0, px * 0.45, px], -60, 60, fill=(20, 20, 20, 255), width=lw)
        d.arc([px * 0.55, 0, px * 1.55, px], 120, 240, fill=(20, 20, 20, 255), width=lw)
    im.putalpha(Image.fromarray((inside * 255).astype(np.uint8)))
    return im


def cut_from_photo(path, box, iters=6):
    """GrabCut the object inside box (x0, y0, x1, y1) of a real picture, so colour, blur and light match the camera."""
    import cv2
    img = cv2.imread(str(path))
    mask = np.zeros(img.shape[:2], np.uint8)
    bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    x0, y0, x1, y1 = box
    cv2.grabCut(img, mask, (x0, y0, x1 - x0, y1 - y0), bg, fg, iters, cv2.GC_INIT_WITH_RECT)
    alpha = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    rgba = np.dstack([img[..., ::-1], alpha])[y0:y1, x0:x1]
    return Image.fromarray(rgba)


# Real height of each cutout's full image height (m), used to scale it.
CUTOUTS = {"cone": 0.45, "ball": 0.24, "exercise_ball": 0.55}


def make_cutouts():
    CUT.mkdir(parents=True, exist_ok=True)
    make_cone().save(CUT / "cone.png")
    make_ball().save(CUT / "ball.png")
    make_ball(rgb=(150, 70, 200), seams=False).save(CUT / "exercise_ball.png")
    # (a GrabCut of the blue mop bucket, cut_from_photo, came out ragged, and that bucket is really in the lab)
    print("cutouts in", CUT)


# ---- geometry ----

def focal(width):
    return (width / 2) / math.tan(math.radians(HFOV / 2))


def view_of(r, px, py):
    """Distance and bearing offset (deg, left positive) of map point (px, py) from picture r."""
    d = math.hypot(px - r["x"], py - r["y"])
    yaw = r["yaw_deg"] + r.get("look_deg", 0.0)
    off = (math.degrees(math.atan2(py - r["y"], px - r["x"])) - yaw + 180) % 360 - 180
    return d, off


def frames_seeing(px, py, recs, max_range=5.0):
    """Records that see the floor point. visibility.seen_by when it exists, else field of view and range only."""
    try:
        import visibility
        ids = {s[0] for s in visibility.seen_by(px, py, recs)}
        return [r for r in recs if r["id"] in ids]
    except (ImportError, AttributeError):
        out = []
        for r in recs:
            d, off = view_of(r, px, py)
            if 0.5 < d <= max_range and abs(off) < HFOV / 2 - 3:
                out.append(r)
        return out


# ---- compositing ----

def composite(img, cut, height_m, d, off, rng):
    """Paste the cutout as a floor object at distance d and offset off. Returns (image, box) or (None, None) when it
    would fall off the picture."""
    W, H = img.size
    f = focal(W)
    h_px = f * height_m / d
    if h_px < 6:
        return None, None
    w_px = h_px * cut.width / cut.height
    u = W / 2 - f * math.tan(math.radians(off))
    v_base = H / 2 + f * CAM_H / d
    x0, y0 = int(round(u - w_px / 2)), int(round(v_base - h_px))
    if x0 < -w_px * 0.3 or x0 + w_px > W + w_px * 0.3 or v_base > H + h_px * 0.2:
        return None, None
    c = cut.resize((max(1, int(w_px)), max(1, int(h_px))), Image.LANCZOS)
    if h_px < 80:                                     # the camera blurs small far things; match it
        c = c.filter(ImageFilter.GaussianBlur(0.6))
    out = img.convert("RGB").copy()
    # match brightness to the floor patch under the object
    patch = np.array(out.crop((max(0, x0), max(0, int(v_base - h_px * 0.3)), min(W, x0 + c.width),
                               min(H, int(v_base) + 2))), float)
    gain = np.clip((patch.mean() / 200.0) if patch.size else 1.0, 0.6, 1.15)
    ca = np.array(c, float)
    ca[..., :3] = np.clip(ca[..., :3] * gain + rng.normal(0, 3, ca[..., :3].shape), 0, 255)
    c = Image.fromarray(ca.astype(np.uint8))
    # a soft contact shadow
    sh = Image.new("L", out.size, 0)
    ImageDraw.Draw(sh).ellipse([x0 - w_px * 0.05, v_base - h_px * 0.05, x0 + w_px * 1.05, v_base + h_px * 0.04],
                               fill=90)
    sh = sh.filter(ImageFilter.GaussianBlur(max(1, h_px * 0.05)))
    out = Image.composite(Image.new("RGB", out.size, (40, 40, 40)), out, sh)
    out.paste(c, (x0, y0), c)
    return out, [x0, y0, x0 + c.width, y0 + c.height]


# ---- describing ----

def describe_jpg(jpg_bytes):
    import urllib.request
    schema = {k: v for k, v in M.DESCRIBE_SCHEMA.items()}
    body = {"model": H100_35B[1], "temperature": 0, "max_tokens": M.DESCRIBE_MAX_TOKENS,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpg_bytes).decode()}},
                {"type": "text", "text": M.DESCRIBE_ASK}]}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "a", "schema": schema}},
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(H100_35B[0], json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])


# ---- runs ----

def when(s):
    return time.mktime(time.strptime(s, "%Y-%m-%d %H:%M"))


def plant_spec(spec, describe=True, workers=8, seed=0):
    rng = np.random.default_rng(seed)
    root = OUT / "planted" / spec["name"]
    recs = [r for r in M.load() if r.get("path")]
    by_id = {r["id"]: r for r in recs}
    edits = {}                                       # record id -> list of plants applied (several can share a frame)
    manifest = []
    for p in spec["plants"]:
        t0, t1 = when(p["since"]), when(p["until"])
        window = [r for r in recs if t0 <= r["t"] <= t1]
        for r in frames_seeing(p["x"], p["y"], window):
            d, off = view_of(r, p["x"], p["y"])
            edits.setdefault(r["id"], []).append((p, d, off))
    cuts = {n: Image.open(CUT / f"{n}.png").convert("RGBA") for n in CUTOUTS}
    for rid, plist in edits.items():
        r = by_id[rid]
        img = Image.open(r["path"])
        placed = []
        for p, d, off in sorted(plist, key=lambda e: -e[1]):          # far first, so near objects cover far ones
            new, box = composite(img, cuts[p["cutout"]], p.get("height_m", CUTOUTS[p["cutout"]]), d, off, rng)
            if new is None:
                continue
            img = new
            placed.append({"plant": p["id"], "distance": round(d, 2), "offset_deg": round(off, 1), "box": box,
                           "across": round((box[0] + box[2]) / 2 / img.size[0], 3)})
        if not placed:
            continue
        dst = root / "frames" / f"{rid}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").save(dst, quality=88)
        manifest.append({"id": rid, "time": r["time"], "path": str(dst), "placed": placed})
    print(f"{spec['name']}: {len(manifest)} planted frames")
    seen = {}
    if describe and manifest:
        def go(m):
            try:
                return m["id"], describe_jpg(Path(m["path"]).read_bytes())
            except Exception as e:  # noqa: BLE001
                return m["id"], {"error": str(e)[:200]}
        with ThreadPoolExecutor(workers) as ex:
            for i, (rid, s) in enumerate(ex.map(go, manifest)):
                seen[rid] = s
                if (i + 1) % 25 == 0:
                    print(f"  described {i + 1}/{len(manifest)}")
    root.mkdir(parents=True, exist_ok=True)
    for m in manifest:
        m["seen"] = seen.get(m["id"])
    (root / "manifest.json").write_text(json.dumps({"spec": spec, "frames": manifest}, indent=1))
    with (root / "index.jsonl").open("w") as f:
        mids = {m["id"]: m for m in manifest}
        for r in recs:
            m = mids.get(r["id"])
            if m and m["seen"] and "error" not in m["seen"]:
                r = dict(r, path=m["path"], seen=m["seen"], planted=[p["plant"] for p in m["placed"]])
            f.write(json.dumps(r) + "\n")
    return root


def redescribe(name, workers=8, wait_s=7200):
    """Describe the planted frames whose description failed (e.g. 503: the H100 had no free GPU), waiting up to wait_s
    for the 35B to come back, then rewrite manifest.json and index.jsonl."""
    root = OUT / "planted" / name
    man = json.loads((root / "manifest.json").read_text())
    todo = [m for m in man["frames"] if not m["seen"] or "error" in m["seen"]]
    t_end = time.time() + wait_s
    while True:
        try:
            describe_jpg(Path(todo[0]["path"]).read_bytes())
            break
        except Exception as e:  # noqa: BLE001
            if time.time() > t_end:
                sys.exit(f"35B still unavailable: {e}")
            print(time.strftime("%H:%M"), "waiting for the 35B:", str(e)[:80], flush=True)
            time.sleep(120)
    print(f"describing {len(todo)}", flush=True)

    def go(m):
        for _ in range(3):
            try:
                return describe_jpg(Path(m["path"]).read_bytes())
            except Exception as e:  # noqa: BLE001
                err = {"error": str(e)[:200]}
                time.sleep(20)
        return err
    with ThreadPoolExecutor(workers) as ex:
        for i, (m, s) in enumerate(zip(todo, ex.map(go, todo))):
            m["seen"] = s
            if (i + 1) % 25 == 0:
                print(f"  described {i + 1}/{len(todo)}", flush=True)
    (root / "manifest.json").write_text(json.dumps(man, indent=1))
    mids = {m["id"]: m for m in man["frames"]}
    with (root / "index.jsonl").open("w") as f:
        for r in M.load():
            m = mids.get(r["id"])
            if m and m["seen"] and "error" not in m["seen"]:
                r = dict(r, path=m["path"], seen=m["seen"], planted=[p["plant"] for p in m["placed"]])
            f.write(json.dumps(r) + "\n")
    print("done")


def demo():
    """Each cutout at three distances in one real frame, as a contact sheet to check scale and placement by eye."""
    recs = [r for r in M.load() if r.get("path") and r["id"] == "t1793067983741"]
    r = recs[0]
    rng = np.random.default_rng(0)
    tiles = []
    for name in CUTOUTS:
        cut = Image.open(CUT / f"{name}.png").convert("RGBA")
        for d, off in ((1.2, 25), (2.0, -15), (3.5, 5)):
            img, _ = composite(Image.open(r["path"]), cut, CUTOUTS[name], d, off, rng)
            tiles.append(img)
    W, H = tiles[0].size
    sheet = Image.new("RGB", (W * 3, H * len(CUTOUTS)))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % 3) * W, (i // 3) * H))
    dst = OUT / "demo_sheet.jpg"
    sheet.save(dst, quality=85)
    print(dst)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "cutouts":
        make_cutouts()
    elif cmd == "demo":
        demo()
    elif cmd == "run":
        plant_spec(json.loads(Path(sys.argv[2]).read_text()))
    elif cmd == "redescribe":
        redescribe(sys.argv[2])
