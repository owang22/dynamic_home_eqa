"""Which memory pictures could have seen a map point (experiment 1, "what could the robot know", 2026-10-28).

A picture sees point P when P is inside the camera's horizontal field of view, within MAX_RANGE of the camera, and no
occupied cell of the saved map lies on the line between them. P itself is often on an obstacle (a desk, the sofa), so
cells within MARGIN of P don't count, nor do cells of P's own obstacle: the occupied cells 8-connected to P's cell (or to
the nearest occupied cell within 0.3 m) and within SELF_RADIUS of P. Desk targets sit deep in big desk blobs, which
otherwise hide them from every viewpoint. Defaults are the setting fitted on fixed landmarks against the 35B's yes/no answers (score_truth.py; REPORT.md).

    from visibility import seen_by
    seen_by(1.33, 0.54)          # [(record id, distance m, bearing offset deg, across 0..1), ...]

across uses memory.py's bearing convention with the real camera FOV: bearing = yaw + look + (0.5 - across) * CAM_HFOV, so a thing left of the image
centre has a positive offset and across < 0.5. Pictures from before the map was saved (2026-10-23 15:15:52) are in an
older map frame; by default only current-map pictures are used (epoch="current_map").
"""
import math

import numpy as np

import grid as G

CAM_HFOV = 79.0      # deg, the camera's real field of view (overnight 10-23); used for `across`
HFOV = 90.0          # deg, the visibility gate: CAM_HFOV plus ~5 deg each side for heading error and partly-in-view
                     # things (best against the 35B's direct yes/no answers, score_truth.py)
MAX_RANGE = 6.0      # m (yes/no truth: seen up to ~6 m; the descriptions rarely name things past ~4 m)
MARGIN = 0.2         # m around P where obstacle cells never count as occluding
SKIP = 0.2           # m in front of the camera where obstacle cells are ignored (the dog's own cell, lidar smear)
OCCLUSION = True
SELF_RADIUS = 1.0    # m: P's own obstacle up to this far from P doesn't occlude it

_G = None


def grid():
    global _G
    if _G is None:
        _G = G.Grid()
    return _G


_SELF = {}


def self_mask(g, px, py, radius):
    """Occupied cells of P's own obstacle (connected to P, within radius): a boolean map, cached per point."""
    key = (round(px, 3), round(py, 3), radius)
    if key in _SELF:
        return _SELF[key]
    from scipy import ndimage
    m = np.zeros_like(g.occ)
    if radius > 0:
        r0, c0 = g.cell(px, py)
        k = int(np.ceil(radius / g.res))
        a0, a1, b0, b1 = max(r0 - k, 0), min(r0 + k + 1, g.H), max(c0 - k, 0), min(c0 + k + 1, g.W)
        rr, cc = np.mgrid[a0:a1, b0:b1]
        disc = np.hypot(rr - r0, cc - c0) * g.res <= radius
        occ = g.occ[a0:a1, b0:b1] & disc
        lab, _ = ndimage.label(occ, structure=np.ones((3, 3)))
        near = np.hypot(rr - r0, cc - c0) * g.res <= 0.3
        ids = set(np.unique(lab[near & occ])) - {0}
        if ids:
            m[a0:a1, b0:b1] = np.isin(lab, list(ids))
    _SELF[key] = m
    return m


def _clear(g, x0, y0, px, py, dist, margin, skip, self_radius=SELF_RADIUS):
    """Is the segment from the camera to P free of occupied cells (vectorised over pictures)?"""
    n = int(np.ceil(dist.max() / (g.res / 2))) + 1 if len(dist) else 1
    f = np.linspace(0.0, 1.0, n)[None, :]                         # fraction along each ray
    sx = x0[:, None] + (px - x0)[:, None] * f
    sy = y0[:, None] + (py - y0)[:, None] * f
    s = dist[:, None] * f                                         # metres from the camera
    use = (s > skip) & (s < dist[:, None] - margin)
    hit = g.at(sx, sy) & use
    if self_radius > 0 and hit.any():
        own = self_mask(g, px, py, self_radius)
        r, c = g.cell(sx, sy)
        inside = (r >= 0) & (r < g.H) & (c >= 0) & (c < g.W)
        mine = np.zeros_like(hit)
        mine[inside] = own[r[inside], c[inside]]
        hit &= ~mine
    return ~hit.any(axis=1)


def visible(px, py, recs, hfov=HFOV, max_range=MAX_RANGE, occlusion=OCCLUSION, margin=MARGIN, skip=SKIP,
            self_radius=SELF_RADIUS, g=None):
    """Arrays over recs: visible (bool), distance, bearing offset (deg), across."""
    g = g or grid()
    x0 = np.array([r["x"] for r in recs], float)
    y0 = np.array([r["y"] for r in recs], float)
    head = np.array([r["yaw_deg"] + (r.get("look_deg") or 0.0) for r in recs], float)
    dist = np.hypot(px - x0, py - y0)
    off = G.wrap(np.degrees(np.arctan2(py - y0, px - x0)) - head)
    across = 0.5 - off / CAM_HFOV
    vis = (np.abs(off) <= hfov / 2) & (dist <= max_range)
    if occlusion and vis.any():
        idx = np.flatnonzero(vis)
        ok = _clear(g, x0[idx], y0[idx], px, py, dist[idx], margin, skip, self_radius)
        vis[idx[~ok]] = False
    return vis, dist, off, across


def seen_by(px, py, recs=None, epoch="current_map", **params):
    """Pictures that could have seen map point (px, py): a list of (record id, distance m, bearing offset deg, across).
    params: hfov, max_range, occlusion, margin, skip, self_radius (defaults above). recs defaults to the indexed pictures of epoch."""
    recs = G.records(epoch) if recs is None else recs
    if not recs:
        return []
    vis, dist, off, across = visible(px, py, recs, **params)
    return [(recs[i]["id"], round(float(dist[i]), 2), round(float(off[i]), 1), round(float(across[i]), 3))
            for i in np.flatnonzero(vis)]


if __name__ == "__main__":
    import sys
    x, y = float(sys.argv[1]), float(sys.argv[2])
    out = seen_by(x, y)
    print(f"{len(out)} pictures could see ({x}, {y})")
    for o in out[:20]:
        print(o)
