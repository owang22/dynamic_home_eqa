"""Offline test of the 12-01 nav changes in go2_agent.py, with a simulated dog (no ROS, no dog):
  - obstacle(): ahead/behind boxes count under_obs and tall cells, not desk tops over open floor
  - the odom trail, trail_back / trail_covers
  - move(m<0) along the trail skips the saved-map raycast; off the trail it does not
  - back_out: retraces a curved trail, stops on a new cell in the lane, refuses with no trail / heading off
Run where cv2 + numpy exist (the go2_test container):  python3 navigation/tools/test_trail_backout.py
"""
import math
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import go2_agent as ga  # noqa: E402


class SimNode:
    """Integrates commanded body velocities into an odom pose at 50 Hz, like the console's latest[] would see."""

    def __init__(self, latest, lock, x=0.0, y=0.0, yaw=0.0):
        self.latest, self.lock = latest, lock
        self.x, self.y, self.yaw = x, y, yaw
        self.v = (0.0, 0.0, 0.0)
        self.avoid, self.moving, self.head = False, False, 0.0
        self.ag = None
        self.run = True
        self.publish()
        threading.Thread(target=self.loop, daemon=True).start()

    def move(self, x, y, z):
        self.v = (x, y, z)

    def stop(self):
        self.v = (0.0, 0.0, 0.0)

    def publish(self):
        now = time.time()
        with self.lock:
            self.latest["odom"] = {"pos": [self.x, self.y, 0.0], "yaw": self.yaw, "vel": list(self.v), "frame": "odom"}
            for k in ("odom", "imu", "state", "cloud"):
                self.latest["stamps"][k] = now
        if self.ag:
            self.ag.note_odom(self.latest["odom"])

    def loop(self):
        dt = 0.02
        while self.run:
            vx, vy, wz = self.v
            c, s = math.cos(self.yaw), math.sin(self.yaw)
            self.x += (c * vx - s * vy) * dt
            self.y += (s * vx + c * vy) * dt
            self.yaw = ga.wrap(self.yaw + wz * dt)
            self.publish()
            time.sleep(dt)


def make(cloud_obs=(), under_obs=()):
    lock = threading.Lock()
    latest = {"stamps": {}, "odom": None, "imu": {"rpy": [0.0, 0.0, 0.0]}, "state": {"body_height": 0.30},
              "cloud": {"frame": "odom", "obs": [list(c) for c in cloud_obs], "under_obs": [list(c) for c in under_obs],
                        "flat": [], "under": []},
              "map_pose": None}
    node = SimNode(latest, lock)
    ag = ga.Agents(node, latest, lock, {"img": None, "t": 0})
    node.ag = ag
    ag._held_loaded = True       # no held cloud file
    return ag, node, latest


def set_cloud(latest, lock_owner, obs=(), under_obs=()):
    with lock_owner.lock:
        latest["cloud"] = {"frame": "odom", "obs": [list(c) for c in obs], "under_obs": [list(c) for c in under_obs],
                           "flat": [], "under": []}


def drive(node, v, w, secs):
    node.move(v, 0.0, w)
    time.sleep(secs)
    node.stop()
    time.sleep(0.1)


fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  ({info})" if info else ""))
    if not cond:
        fails.append(name)


# 1. obstacle(): which cells count
ag, node, latest = make(cloud_obs=[(0.6, 0.0, 0.70)], under_obs=[])           # a desk top over open floor, ahead
check("desk top over open floor ahead is not an obstacle", ag.obstacle(1, force=True) is None)
set_cloud(latest, node, obs=[(0.6, 0.0, 0.70)], under_obs=[(0.6, 0.0)])     # a pedestal under that top
r = ag.obstacle(1, force=True)
check("under_obs (pedestal under a desk) ahead counts", r is not None and abs(r - 0.6) < 1e-6, r)
set_cloud(latest, node, obs=[(0.7, 0.05, 1.25)])                             # a cabinet / wall (cell top 1.25 m)
r = ag.obstacle(1, force=True)
check("tall cell (cabinet) ahead counts", r is not None and abs(r - 0.7) < 1e-6, r)
set_cloud(latest, node, obs=[(0.6, 0.3, 0.40)])                              # beside the box (half width 0.25)
check("cell outside the box width ignored", ag.obstacle(1, force=True) is None)
set_cloud(latest, node, obs=[(-0.6, 0.0, 1.25)])
r = ag.obstacle(-1)
check("tall cell behind counts", r is not None and abs(r - 0.6) < 1e-6, r)
node.run = False

# 2. trail + move(m<0): saved map says blocked behind, trail says the dog just walked there
ag, node, latest = make()
check("no trail before walking", "error" in ag.trail_back(0.5))
drive(node, 0.4, 0.0, 3.0)                                                   # ~1.2 m forward
tb = ag.trail_back(0.8)
check("trail_back finds the way it came", "error" not in tb and tb["length_m"] >= 0.79 and abs(tb["yaw_off_deg"]) < 5, tb.get("length_m"))
check("trail_covers 0.6 m straight back", ag.trail_covers(0.6))
ag._map_behind = lambda: 0.40                                                # the stale saved map: "obstacle 0.40 m behind"
x0 = node.x
code, out = ag.tool("move", "t", {"m": -0.5, "timeout_s": 15})
check("move -0.5 on the trail ignores the stale map", out["result"] == "done" and out.get("on_trail") is True,
      f"{out['result']} {out.get('reason')} moved {out.get('moved_m')}")
check("  ... and moved ~0.5 m back", abs((x0 - node.x) - 0.5) < 0.08, round(x0 - node.x, 3))
# a new thing in the lane behind: live box still stops it
set_cloud(latest, node, obs=[(node.x - 0.55, node.y, 0.4)])
code, out = ag.tool("move", "t", {"m": -0.4, "timeout_s": 15})
check("move back on the trail still stops for a live cell in the lane",
      out["result"] == "blocked" and out.get("on_trail") is True and abs(out["obstacle_m"] - 0.55) < 0.06, out.get("reason"))
set_cloud(latest, node)
code, out = ag.tool("move", "t", {"m": -0.3, "timeout_s": 15})
check("a second reverse still follows the trail (reversing consumed it, not reversed it)",
      out["result"] == "done" and out.get("on_trail") is True, f"{out['result']} {out.get('reason')}")
set_cloud(latest, node)
node.run = False

ag, node, latest = make()
ag._map_behind = lambda: 0.40
code, out = ag.tool("move", "t", {"m": -0.5, "timeout_s": 15})
check("move -0.5 with no trail still asks the map (blocked)", out["result"] == "blocked" and "back_out" in out.get("reason", ""),
      out.get("reason"))
node.run = False

# 3. back_out along a curved trail
ag, node, latest = make()
drive(node, 0.4, 0.0, 1.5)                    # straight 0.6 m
drive(node, 0.4, 0.5, 2.0)                    # curve left 0.8 m, 57 deg
p_mid = (node.x, node.y)
pts_before = [(x, y) for _, x, y, _ in list(ag._otrail)]
code, out = ag.tool("back_out", "t", {"m": 0.9, "timeout_s": 20})
import numpy as np  # noqa: E402
d, _ = ga.poly_dist(np.array(pts_before), np.array([[node.x, node.y]]))
check("back_out retraces a curved trail", out["result"] == "done" and out["stop_reason"] == "arrived",
      f"{out['result']} {out.get('reason')} moved {out.get('moved_m')}")
check("  ... ending on the trail", d[0] < 0.10, round(float(d[0]), 3))
check("  ... about 0.9 m back", abs(out["moved_m"] + 0.9) < 0.08, out.get("moved_m"))
node.run = False

ag, node, latest = make()
drive(node, 0.4, 0.0, 3.0)
set_cloud(latest, node, obs=[(node.x - 0.75, node.y + 0.02, 0.4)])           # someone stepped into the lane
code, out = ag.tool("back_out", "t", {"m": 1.0, "timeout_s": 20})
check("back_out stops for something new in the lane", out["result"] == "blocked" and out["stop_reason"] == "obstacle",
      f"{out['result']} {out.get('reason')} moved {out.get('moved_m')}")
set_cloud(latest, node, obs=[(node.x - 0.75, node.y + 0.30, 0.4)])           # beside the lane (passed it walking in)
code, out = ag.tool("back_out", "t", {"m": 0.6, "timeout_s": 20})
check("back_out ignores a cell beside the lane", out["result"] == "done", f"{out['result']} {out.get('reason')}")
node.run = False

ag, node, latest = make()
code, out = ag.tool("back_out", "t", {"m": 0.5})
check("back_out refuses with no trail", out["result"] == "refused" and out["why"]["code"] == "no_trail", out.get("reason"))
node.run = False

ag, node, latest = make()
drive(node, 0.4, 0.0, 2.0)
drive(node, 0.0, 0.6, 1.6)                    # turn ~55 deg in place
code, out = ag.tool("back_out", "t", {"m": 0.5})
check("back_out refuses when facing off the trail, with the turn to fix it",
      out["result"] == "refused" and out["why"]["code"] == "trail_heading" and abs(out["why"]["turn_deg"] + 55) < 10,
      out.get("reason"))
node.run = False



# 4. go_to (stub map = odom frame, stub planner = a straight line to the goal)
class StubMapper:
    T = (0.0, 0.0, 0.0)
    lost_since = None

    def to_map(self, x, y, yaw=0.0):
        return x, y, yaw

    def loc_info(self, track_n=0):
        return {"track_fit": 0.9, "lost": False, "suspect": False}


class StubPlanner:
    def __init__(self):
        self.blocks = []

    def set_trail(self, t):
        pass

    def set_live(self, *a, **k):
        pass

    def block(self, x, y, r=0.15):
        self.blocks.append((x, y))

    def plan(self, sx, sy, gx, gy):
        return {"path": [[sx, sy], [gx, gy]], "goal": [gx, gy], "length_m": math.hypot(gx - sx, gy - sy)}

    def raycast(self, *a, **k):
        return None


def make_nav(**kw):
    ag, node, latest = make(**kw)
    ag.mapper, ag.planner = StubMapper(), StubPlanner()
    return ag, node, latest


# a leg 30 deg left with a cabinet straight ahead: before 12-01 "obstacle ahead", moved 0.0
ag, node, latest = make_nav(cloud_obs=[(0.7, 0.0, 1.25)])
code, out = ag.tool("go_to", "t", {"x": 1.73, "y": 1.0, "timeout_s": 30})
check("go_to faces a 30 deg leg before looking ahead (cabinet straight ahead)",
      out["result"] == "done" and math.hypot(node.x - 1.73, node.y - 1.0) < 0.25,
      f"{out['result']} {out.get('reason')} at {node.x:.2f},{node.y:.2f}")
node.run = False

# nose 0.10 m from a pedestal after walking in: go_to backs out 0.4 m along the trail, re-plans (the stub planner
# goes straight again), is blocked further off (room to turn now), and reports
ag, node, latest = make_nav()
drive(node, 0.4, 0.0, 3.0)                                       # walked 1.2 m in along +x
set_cloud(latest, node, under_obs=[(node.x + 0.45, node.y)])     # pedestal 0.10 m past the nose
x_in = node.x
code, out = ag.tool("go_to", "t", {"x": node.x + 2.0, "y": node.y, "timeout_s": 40})
check("go_to nose-in: backs out along the trail, then reports", out.get("backouts") == 1 and out["result"] == "blocked",
      f"{out['result']} backouts {out.get('backouts')} backed {out.get('backed_out_m')} reason {out.get('reason')}")
check("  ... the dog ended about 0.4 m back the way it came", 0.3 < x_in - node.x < 0.55 and abs(node.y) < 0.1,
      f"{x_in - node.x:.2f} back, y {node.y:.2f}")
node.run = False

print("\n%d failed" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)
