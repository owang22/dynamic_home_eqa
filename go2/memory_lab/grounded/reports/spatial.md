# Spatial accuracy of memory on real landmarks (2026-10-28, Fork B)

Numbers in results.json; code go2/memory_lab/grounded/spatial.py (ray_of, triangulate, robust_cross, true_bearing_err).

- Single sight lines (35B, new map, landmarks with hand-set positions, truth in view): median 8.7 deg (p90 24). HFOV 73
  vs 79 barely matters (8.3); least-squares fit gives 81.5 (35B) / 78.5 (27B). Old map (before 10-23 15:15): median 14 deg,
  only 67% of mentions have the landmark in view.
- Main error source: trail-frame poses (median 9.4 deg) vs still photos (3.6). Sofa (+14.6) and podium (+9.4) carry a
  counter-clockwise bias in trail frames; water cooler doesn't (+0.3). Bias grows during a walk (+6 at start to +19 after
  2 min): looks like yaw drift between pose corrections (hypothesis, few points).
- Crossed lines (median m, N=2/5/all): water cooler 0.34/0.27/0.24 (new map), ~1.2 (old map). Sofa ~1.5 and podium
  1.2-2.4 regardless of N: bias plus object size, not noise.
- where_is (first answer): water cooler 0.45 m, sofa 0.26, podium 3.47 (misnamed instance); printer 2.5 and whiteboard
  4.3 vs line-derived positions. Duplicate instances: water cooler 3, sofa 5, fire extinguisher 6, printer 11, fridge 2,
  whiteboard 2.
- where_is knows nothing after 10-22: instances built 10-23 01:19; the first live call would start ~2,700 background VLM
  calls and rewrite instances.json (not triggered).
- locate not measured: every H100 call returned 503 (no free GPU).
