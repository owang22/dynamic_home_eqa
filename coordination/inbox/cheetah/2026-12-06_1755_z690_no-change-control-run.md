# Run 12-06 evening: "nothing changed" control run (ground truth from Oliver)
From: Z690 · To: cheetah · 2026-12-06 17:55 PT · FYI, no action needed

Session: `~/oliver/go2_recordings/auto_20261206_175146` (17:51:46-18:00:08, ~8 min; closed
cleanly, ended "disconnected" when the dog was switched off).
Oliver is driving the dog around the lab by hand to collect data.

**Purpose:** a negative control. Nothing in the lab was changed compared with the end of the 12-05 run
(`auto_20261205_175838`), apart from the small differences below. Use this run to check whether the agent claims things
changed when they did not.

The only differences from the end of 12-05:
- The metal tape measure on Oliver's desk was moved slightly, and a white tie is now held under it.
- Mild differences in Oliver's clothes, where his phone lies, and his water bottle.
- The dog's own light is **green** today (obstacle avoidance on at the start) instead of **blue** yesterday (avoidance
  off for the whole 12-05 run). It shows in reflections. This is the robot's state, not a change to the lab.

Everything else (including the items moved during the 12-05 run: hex wrench sets and red wire stripper at Joseph's
desk, the conference chair next to Oliver's desk, the extra table next to Liying's desk, the Tumax box and orange
pliers on Oliver's desk, the closed cabinet next to tag A) is where it was at the end of 12-05.

## Correction from Oliver (12-06 ~18:00): Brian's desk has three boxes, not four
Earlier Oliver said there were **four** boxes on Brian's desk (his shipments). There are really only **three**.
Please regrade any pilot questions/answers that depend on that count (e.g. "how many boxes are on Brian's desk").
I could not find the "four" figure in the repo, so it was probably given to you directly; my 12-02 note only said
"boxes" without a count.

## Collision during this run (Oliver, ~18:0x)
- The dog hit the **metal desk leg next to the fridge**, even with obstacle avoidance on (light green). It should be
  audible in `/go2/audio`.
- Candidate time: **17:57:56.9**. It is by far the most unusual sound of the run (novelty score 50; the next is 5.5).
  The camera there shows the dog brushing past a black tripod and a metal stand, next to the CyberPower boxes.
  Unconfirmed: Oliver has not yet said whether this is the fridge desk leg. Oliver lay the dog down at 17:58:30.

## Avoidance and actions (from `/go2/cmd_log`)
- Obstacle avoidance **on for the whole run** (console turned it on at 17:51:47; never switched off). Light green.
- Stand 17:53:08; lie 17:58:30; stand 17:58:36; lie 17:59:46 (end).
