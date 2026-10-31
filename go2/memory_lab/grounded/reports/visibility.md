# What could the robot have seen: visibility model and coverage (2026-10-28, Fork A)

Code go2/memory_lab/grounded/{grid,visibility,validate,truth,score_truth,coverage}.py. Numbers in validation.json,
truth_scores.json, coverage.json; unknown_windows.json lists (place, window) the dog never saw.

Defaults (visibility.seen_by): gate 90 deg (79 deg lens + ~5 deg each side for heading error; across uses 79), range 6 m,
occlusion on the saved-map cells (flipped convention as nav_proto.Grid); cells within 0.2 m of camera or P ignored, and
P's own obstacle within 1 m ignored (else desk targets are hidden from everywhere). Only the 2,230 pictures after the
map save (10-23 15:15:52); earlier poses are in older map frames.

Validation, 9 landmarks:
- vs the 35B's direct yes/no per picture (1,575): F1 0.65 (P 0.63, R 0.67); 0.53 without occlusion. Controls outside
  the candidate set: 7/135 "yes".
- vs descriptions: F1 0.51; descriptions name only 45% of landmarks the yes/no says are visible.
- yes rate when in view falls with distance: 56% at 1-2 m, 31% at 3-4 m, 16% at 5-6 m, 0% beyond 7 m.
- ~10% of described landmarks fall where the map says blocked (a 0.4 m camera sees over obstacles in the lidar's
  0.15-0.5 m band).
- predicted across vs described across: median 0.057 (~4.5 deg).

Coverage (289 session minutes, 13 active hours): the average place was out of view 68% of active time; the sofa was out
of view 84 minutes; desk_yuyang never seen. 130 "should answer unknown" windows of 10 min or more (3,157 place-minutes).
