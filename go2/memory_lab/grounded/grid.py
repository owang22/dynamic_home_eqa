"""The saved occupancy map (go2/data/lab_agent/instances/map.png, saved 2026-10-23 15:15:52) and the pose epochs.

Cell convention as the console's nav_proto.Grid: row = H - 1 - (y - oy) / res, col = (x - ox) / res.
Pixel values: 0 occupied (lidar obstacle 0.15-0.5 m high), 254 free, 205 unknown.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

GO2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GO2 / "lab_agent"))
import memory as M  # noqa: E402

INST = GO2 / "data" / "lab_agent" / "instances"
OUT = GO2 / "data" / "memory_lab" / "grounded"
# The map in use from 2026-10-23 15:15:52 PT on. Earlier poses are in older map frames (good to about 1.5 m at best).
MAP_SAVED_T = 1792793752.0


class Grid:
    def __init__(self):
        self.im = np.array(Image.open(INST / "map.png").convert("L"))
        meta = json.loads((INST / "map_meta.json").read_text())
        self.res = meta["resolution"]
        self.ox, self.oy = meta["origin"]
        self.H, self.W = self.im.shape
        self.occ = self.im == 0
        self.free = self.im == 254
        self.unknown = self.im == 205

    def cell(self, x, y):
        """Row and column arrays (floats are floored) for map xy (scalars or arrays)."""
        r = np.floor(self.H - 1 - (np.asarray(y) - self.oy) / self.res + 0.5).astype(int)
        c = np.floor((np.asarray(x) - self.ox) / self.res + 0.5).astype(int)
        return r, c

    def xy(self, r, c):
        return self.ox + np.asarray(c) * self.res, self.oy + (self.H - 1 - np.asarray(r)) * self.res

    def at(self, x, y, what="occ"):
        r, c = self.cell(x, y)
        inside = (r >= 0) & (r < self.H) & (c >= 0) & (c < self.W)
        out = np.zeros(np.shape(r), bool)
        m = getattr(self, what)
        out[inside] = m[r[inside], c[inside]]
        return out


def epoch(r):
    return "current_map" if r["t"] >= MAP_SAVED_T else "old_map"


def records(which="current_map"):
    """Indexed pictures with a pose, in one epoch ('current_map', 'old_map' or 'all')."""
    out = [r for r in M.load() if r.get("x") is not None]
    return out if which == "all" else [r for r in out if epoch(r) == which]


def wrap(deg):
    return (np.asarray(deg) + 180.0) % 360.0 - 180.0


def first_hit(g, x, y, bearing_deg, max_m=8.0, skip_m=0.2):
    """The first occupied cell along a ray from (x, y), or None."""
    s = np.arange(skip_m, max_m, g.res / 2)
    b = math.radians(bearing_deg)
    px, py = x + s * math.cos(b), y + s * math.sin(b)
    hit = g.at(px, py)
    i = np.argmax(hit)
    return (float(px[i]), float(py[i]), float(s[i])) if hit.any() else None
