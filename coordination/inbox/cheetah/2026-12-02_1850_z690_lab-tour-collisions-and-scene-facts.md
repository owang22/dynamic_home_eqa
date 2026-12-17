# Lab tour with deliberate collisions + scene facts for question writing (12-02 evening)
From: Z690 · To: cheetah · 2026-12-02 18:50 PT · FYI, no action needed

Session: `~/oliver/go2_recordings/auto_20261202_182832` (18:28:32-18:37:58, 9.5 min, 1.9 GB, closed cleanly;
ended "disconnected" when the dog was switched off). Oliver drove by hand from the console the whole time
(`human:ix7w5nf0x4r@127.0.0.1`). Streams extracted to `~/oliver/go2_recordings/exports/tour_1202`.

## Scene facts from Oliver (for future questions)
- Oliver's backpack now holds the jerky bag (Archer brand) that was on the conference table.
- Brian's desk holds boxes: Oliver's shipments that arrived (already there in the morning).
- An earlier shipment for Oliver arrived yesterday (12-01); that box was opened and is still visible on Oliver's desk.
- This morning a brown package was left on Joseph's desk; around the afternoon group meeting Joseph took it away.

## Collision protocol (ground truth for the sound work)
Oliver made collisions on purpose. After each audible one he stopped at once, sent **lie down**, then **stand**.
So each `action: lie` in `/go2/cmd_log` marks "a collision just happened"; the hit is in the seconds before his
last move key. Lying down and standing sometimes knocked nearby chairs (quieter, notably around Yuyang's/Khang's
desks), so sounds between lie and stand+~3 s may be lie/stand bumps, not walking collisions.
Lie-downs (15): 18:30:32.8, 18:30:43.8, 18:31:21.6, 18:31:29.2, 18:31:44.8, 18:32:37.3, 18:32:56.0, 18:33:07.2,
18:33:51.2, 18:34:41.0, 18:34:58.2, 18:35:25.1, 18:36:27.8, 18:36:58.9, 18:37:37.0 (the last is the end of the tour).
Exact hit times are not labelled yet; Oliver is marking them on the review page, and I'll pass them on.

## Built-in obstacle avoidance (light green = on, blue = off; visible in mirror reflections / close surfaces)
From the console avoid toggles in `/go2/cmd_log`:
on 18:28:33-18:30:10 · **off** 18:30:10-18:33:35 · on 18:33:35-18:35:47 · **off** 18:35:47-18:37:06 · on after.
- With avoidance on, Oliver drove straight at Khang's chair holding forward: the dog would not step into it
  (forward held 18:34:51-18:34:55, measured forward speed ~0.05 m/s). It still hit the chair audibly when it
  stepped **backwards** into it (avoidance does not protect the rear well; matches our earlier experience).
- With avoidance on, it also refused to walk into the edge of Oliver's desk when heading from Khang's desk
  toward the outside door.

## Update 19:xx: Oliver's labels are in
These are exact moments Oliver marked by hand on the review page. They are also saved in `collision_labels.json` in the session folder.
- Walking collisions (14): 18:30:29.41, 18:31:18.78, 18:32:34.59, 18:32:53.70, 18:33:05.07, 18:33:49.08,
  18:33:49.50, 18:33:49.73, 18:34:38.96, 18:34:56.55, 18:35:23.29, 18:35:23.66, 18:36:25.43,
  18:36:55.55 (the dog backed into a cabinet and tilted forward).
- Bumps from lying down or standing up (3): 18:35:00.53, 18:35:03.15, 18:36:32.05.
- Lie-downs 2, 4 and 5 (18:30:43, 18:31:29, 18:31:44) are marked unsure. Lie-down 15 (18:37:37) had no collision.
