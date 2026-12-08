#!/usr/bin/env bash
# Make the Go2 driver (container go2_test) record the dog's FULL-RATE state, for collision detection (12-07).
# The driver only listens to the low-rate state streams: rt/lf/lowstate (~1 Hz; motor angle/temperature only, no
# torque) and rt/lf/sportmodestate (foot_force and range_obstacle arrive as zeros). This patch:
#   * subscribes to rt/lowstate (full rate; the place where motor torque tau_est / dq / foot_force should be), and
#   * uses rt/sportmodestate (full rate; the driver already subscribes but throws it away),
# and republishes each, at most 100 Hz, as std_msgs/String JSON:
#   /go2/lowstate_fast   the whole rt/lowstate data dict, except motor_state, which becomes per-field arrays in the
#                        /joint_states order (FL, FR, RL, RR x hip, thigh, calf): {"motor": {"q": [12], "dq": [12],
#                        "tau_est": [12], ...}}, plus "t" (host time) and "rx_hz" (messages per second arriving)
#   /go2/sport_fast      the whole rt/sportmodestate data dict, plus "t" and "rx_hz"
# The first message of each stream and the arrival rates are written to /tmp/go2_fast_fields.json (to see which
# fields the dog actually fills). Kill switch without a restart: `docker exec go2_test touch /tmp/go2_fast_off`
# stops the republishing (the dog still sends rt/lowstate until the driver restarts with the patch undone).
# Same conventions as ~/oliver/patch_driver_motor_temps.sh: edits the installed driver inside the container,
# survives `docker restart`, not a recreate.
#   ./patch_driver_fast_state.sh          apply (safe to run twice; keeps originals as *.fast.orig)
#   ./patch_driver_fast_state.sh --undo   restore both files from *.fast.orig
# Apply only while the dog is off or idle, then restart the driver.
set -euo pipefail
C=${GO2_CONTAINER:-go2_test}
P=/ros2_ws/install/go2_robot_sdk/lib/python3.10/site-packages/go2_robot_sdk
F=$P/application/services/robot_data_service.py
K=$P/domain/constants/webrtc_topics.py
if [ "${1:-}" = "--undo" ]; then
    for f in $F $K; do docker exec $C bash -c "test -f $f.fast.orig && cp $f.fast.orig $f && rm $f.fast.orig && echo restored $f || echo 'not patched:' $f"; done
    echo "restart the driver to take effect"; exit 0
fi
for f in $F $K; do docker exec $C bash -c "test -f $f.fast.orig || cp $f $f.fast.orig"; done
docker exec -i $C python3 - "$F" "$K" <<'EOF'
import sys
f, k = sys.argv[1], sys.argv[2]
s = open(k).read()
if '"LOW_STATE_HF"' not in s:
    a = '    "LOW_STATE": "rt/lf/lowstate",\n'
    assert s.count(a) == 1, "webrtc_topics.py changed; patch not applied"
    s = s.replace(a, a + '    "LOW_STATE_HF": "rt/lowstate",   # go2 console patch: full-rate low state (motor torque)\n')
    open(k, "w").write(s); print("subscribed rt/lowstate")
s = open(f).read()
if "_fast_state" in s:
    print("already patched"); sys.exit()
a = "            topic = msg.get('topic')\n"
assert s.count(a) == 1, "robot_data_service.py changed; patch not applied"
s = s.replace(a, a + "            _fast_state(topic, msg)   # go2 console patch: full-rate state to /go2/*_fast\n")
s += '''

# go2 console patch (fast state): full-rate rt/lowstate and rt/sportmodestate as JSON strings, at most 100 Hz.
import json as _fjson, os as _fos, time as _ftime
_FAST = {"pub": {}, "last": {}, "n": {}, "rate_t": 0.0, "rx": {}, "first": {}}
_FAST_TOPICS = {"rt/lowstate": "/go2/lowstate_fast", "rt/sportmodestate": "/go2/sport_fast"}
_FAST_ORDER = [3, 4, 5, 0, 1, 2, 9, 10, 11, 6, 7, 8]      # dog order FR, FL, RR, RL -> FL, FR, RL, RR


def _fast_state(topic, msg):
    out_topic = _FAST_TOPICS.get(topic)
    if out_topic is None:
        return
    try:
        now = _ftime.time()
        _FAST["n"][topic] = _FAST["n"].get(topic, 0) + 1
        if now - _FAST["rate_t"] >= 5.0:              # arrival rates, every 5 s
            dt = now - _FAST["rate_t"] if _FAST["rate_t"] else 0
            if dt:
                _FAST["rx"] = {t: round(c / dt, 1) for t, c in _FAST["n"].items()}
            _FAST["n"] = {}
            _FAST["rate_t"] = now
            with open("/tmp/go2_fast_fields.json", "w") as fh:
                _fjson.dump({"t": round(now, 2), "rx_hz": _FAST["rx"], "first": _FAST["first"]}, fh, default=str)
        if now - _FAST["last"].get(topic, 0.0) < 0.0095 or _fos.path.exists("/tmp/go2_fast_off"):
            return
        _FAST["last"][topic] = now
        d = msg.get("data")
        if not isinstance(d, dict):
            return
        if topic not in _FAST["first"]:
            fd = dict(d)
            if isinstance(fd.get("motor_state"), list):
                fd["motor_state"] = fd["motor_state"][:1]
            _FAST["first"][topic] = fd
        o = {k: v for k, v in d.items() if k != "motor_state"}
        ms = d.get("motor_state")
        if isinstance(ms, list) and len(ms) >= 12:
            m = [ms[i] for i in _FAST_ORDER]
            o["motor"] = {key: [x.get(key) for x in m] for key in m[0] if not isinstance(m[0].get(key), (list, dict))}
        o["t"] = round(now, 4)
        o["rx_hz"] = _FAST["rx"].get(topic)
        if out_topic not in _FAST["pub"]:
            import rclpy
            from std_msgs.msg import String
            if not rclpy.ok():
                return
            if "node" not in _FAST:
                _FAST["node"] = rclpy.create_node("go2_fast_state")
                _FAST["String"] = String
            _FAST["pub"][out_topic] = _FAST["node"].create_publisher(String, out_topic, 50)
        sm = _FAST["String"]()
        sm.data = _fjson.dumps(o, separators=(",", ":"))
        _FAST["pub"][out_topic].publish(sm)
    except Exception:
        pass
# end go2 console patch (fast state)
'''
open(f, "w").write(s)
print("patched")
EOF
docker exec $C python3 -m py_compile "$F" "$K" && echo "compiles; now restart the driver (only while the dog is off or idle)"
