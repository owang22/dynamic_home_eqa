"""Coverage of the lab by the memory pictures under the fitted visibility model (experiment 1, 2026-10-28).

Current-map pictures only. A "session" is a run of pictures with no gap over 10 min (the dog was out and indexing).
For each place's target point: pictures that saw it per day and per active hour, and the unseen gaps inside sessions.
Gaps of at least UNKNOWN_MIN minutes become "should answer unknown" windows for the experiment questions.
A coverage map: for each 0.25 m cell, the fraction of active hours in which some picture saw it.

    python3 coverage.py
Writes visibility/coverage.json, unknown_windows.json, coverage_map.png, place_timeline.png.
"""
import datetime as dt
import json
from collections import defaultdict

import numpy as np

import grid as G
import visibility as V

OUT = G.OUT / "visibility"
SESSION_GAP = 600        # s
UNKNOWN_MIN = 10         # min


def clock(t):
    return dt.datetime.fromtimestamp(t).strftime("%a %Y-%m-%d %H:%M")


def sessions(recs):
    ts = sorted(r["t"] for r in recs)
    out, s0, prev = [], ts[0], ts[0]
    for t in ts[1:]:
        if t - prev > SESSION_GAP:
            out.append((s0, prev)); s0 = t
        prev = t
    out.append((s0, prev))
    return out


def hour_key(t):
    return dt.datetime.fromtimestamp(t).strftime("%a %m-%d %H:00")


def main():
    recs = sorted(G.records("current_map"), key=lambda r: r["t"])
    T = np.array([r["t"] for r in recs])
    P = G.M.places()
    S = sessions(recs)
    active = sorted({hour_key(t) for t in T})
    res = {"params": {"hfov": V.HFOV, "max_range": V.MAX_RANGE, "occlusion": V.OCCLUSION, "margin": V.MARGIN},
           "pictures": len(recs), "sessions": [(clock(a), clock(b), int((b - a) / 60)) for a, b in S],
           "active_hours": len(active), "places": {}}
    unknown = []
    for pid, p in sorted(P.items()):
        tx, ty = (p["target"]["x"], p["target"]["y"]) if p.get("target") else (p["x"], p["y"])
        vis = V.visible(tx, ty, recs)[0]
        seen_t = T[vis]
        per_day = defaultdict(int)
        per_hour = defaultdict(int)
        for t in seen_t:
            per_day[dt.datetime.fromtimestamp(t).strftime("%a %m-%d")] += 1
            per_hour[hour_key(t)] += 1
        gaps = []
        for a, b in S:
            st = seen_t[(seen_t >= a) & (seen_t <= b)]
            edges = np.concatenate([[a], st, [b]])
            for g0, g1 in zip(edges[:-1], edges[1:]):
                if g1 - g0 >= UNKNOWN_MIN * 60:
                    gaps.append((float(g0), float(g1)))
        gaps.sort(key=lambda g: g[0] - g[1])
        res["places"][pid] = {
            "point": [tx, ty], "pictures_seen": int(vis.sum()),
            "share_of_pictures": round(float(vis.mean()), 3),
            "active_hours_seen": sum(1 for h in active if per_hour.get(h)), "per_day": dict(per_day),
            "longest_unseen_min": round((gaps[0][1] - gaps[0][0]) / 60, 1) if gaps else 0.0,
            "unseen_min_in_sessions": round(sum(b - a for a, b in gaps) / 60, 1),
        }
        for a, b in gaps:
            unknown.append({"place": pid, "from": clock(a), "to": clock(b), "t0": a, "t1": b,
                            "minutes": round((b - a) / 60, 1)})
    total_session_min = sum(b - a for a, b in S) / 60
    res["session_minutes"] = round(total_session_min, 1)
    (OUT / "coverage.json").write_text(json.dumps(res, indent=1))
    (OUT / "unknown_windows.json").write_text(json.dumps(sorted(unknown, key=lambda u: u["t0"]), indent=1))

    # Coverage map at 0.25 m: fraction of active hours a cell was seen.
    g = V.grid()
    hours = np.array([active.index(hour_key(t)) for t in T])
    step = 0.25
    xs = np.arange(g.ox + step / 2, g.ox + g.W * g.res, step)
    ys = np.arange(g.oy + step / 2, g.oy + g.H * g.res, step)
    cov = np.full((len(ys), len(xs)), np.nan)
    mapped = ~g.unknown
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            if not g.at(x, y, "free") and not g.at(x, y, "occ"):
                continue
            v = V.visible(x, y, recs, g=g)[0]
            cov[j, i] = len(set(hours[v])) / len(active)
    np.save(OUT / "coverage_map.npy", cov)
    plot(g, xs, ys, cov, P, mapped)
    timeline(recs, T, P, S)
    print(json.dumps({k: v for k, v in res.items() if k != "places"}, indent=1)[:1500])
    for pid, v in sorted(res["places"].items(), key=lambda kv: kv[1]["share_of_pictures"]):
        print(f"{pid:18} seen in {v['pictures_seen']:4} pictures ({v['share_of_pictures']:.1%}), "
              f"{v['active_hours_seen']}/{len(active)} active hours, longest unseen {v['longest_unseen_min']} min, "
              f"unseen {v['unseen_min_in_sessions']:.0f} of {total_session_min:.0f} session min")
    print(len(unknown), "unknown windows")


def plot(g, xs, ys, cov, P, mapped):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 8.5))
    ext = [g.ox, g.ox + g.W * g.res, g.oy, g.oy + g.H * g.res]
    ax.imshow(np.where(g.occ, 0.0, np.where(g.free, 1.0, 0.85)), cmap="gray", extent=ext, vmin=0, vmax=1)
    m = ax.imshow(cov[::-1], extent=[xs[0] - 0.125, xs[-1] + 0.125, ys[0] - 0.125, ys[-1] + 0.125], cmap="viridis",
                  alpha=0.75, vmin=0, vmax=1)
    for pid, p in P.items():
        t = p.get("target") or p
        ax.plot(t["x"], t["y"], "r+", ms=8)
        ax.text(t["x"] + 0.1, t["y"] + 0.1, pid, fontsize=7, color="red")
    ax.set_xlim(-7.5, 6.5); ax.set_ylim(-5, 7)
    ax.set_title("Share of active hours each 0.25 m cell was in view\n(current map, gate 90 deg, 6 m, occlusion)", fontsize=10)
    fig.colorbar(m, ax=ax, shrink=0.7)
    fig.tight_layout(); fig.savefig(OUT / "coverage_map.png", dpi=110); plt.close(fig)


def timeline(recs, T, P, S):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = sorted(P)
    fig, axes = plt.subplots(1, len(S), figsize=(3 + 1.6 * len(S), 6), sharey=True, squeeze=False)
    for k, (a, b) in enumerate(S):
        ax = axes[0][k]
        for j, pid in enumerate(names):
            p = P[pid]; t = p.get("target") or p
            v = V.visible(t["x"], t["y"], recs)[0]
            st = T[v & (T >= a) & (T <= b)]
            ax.axhspan(j - 0.4, j + 0.4, color="#eee")
            ax.plot((st - a) / 60, [j] * len(st), "|", color="C0", ms=8)
        ax.set_xlim(0, max(1, (b - a) / 60))
        ax.set_title(dt.datetime.fromtimestamp(a).strftime("%a %H:%M"), fontsize=8)
        ax.set_xlabel("min")
    axes[0][0].set_yticks(range(len(names))); axes[0][0].set_yticklabels(names, fontsize=7)
    fig.suptitle("When each place was in view, per session (ticks = pictures that saw its target)")
    fig.tight_layout(); fig.savefig(OUT / "place_timeline.png", dpi=110); plt.close(fig)


if __name__ == "__main__":
    main()
