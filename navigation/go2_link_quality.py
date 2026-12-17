#!/usr/bin/env python3
import collections
import json
import os
import select
import socket
import struct
import threading
import time

import cv2
import numpy as np

TOPIC = "/go2/link_quality"
WINDOW_S = 3.0
DAMAGED_ABOVE = 100
PING_EVERY_S = 0.25
PING_LOST_AFTER_S = 1.0


def _edge_steps(a, offset):
    xs = np.arange(16 + offset, a.shape[1] - 16, 16)
    blocks = lambda v: v.reshape(-1, 8, len(xs))
    step = blocks(a[:, xs] - a[:, xs - 1])
    height = np.abs(step.mean(1))
    left = np.abs(blocks(a[:, xs - 1] - a[:, xs - 3])).mean(1)
    right = np.abs(blocks(a[:, xs + 2] - a[:, xs])).mean(1)
    flat = np.maximum(left, right) < height * .35
    return int(((height > 7) & (step.std(1) < height * .5) & flat).sum())


def damage_score(bgr):
    luma = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)[..., 0].astype(np.float32)
    score = 0.0
    for a in (luma, np.ascontiguousarray(luma.T)):
        a = a[:a.shape[0] // 8 * 8]
        score += _edge_steps(a, 0) - np.mean([_edge_steps(a, k) for k in (3, 5, 11, 13)])
    return float(score)


def largest_gap(times, end):
    times = [t for t in times if t <= end]
    gaps = [b - a for a, b in zip(times, times[1:]) if b >= end - WINDOW_S]
    return max(gaps, default=None)


def checksum(data):
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    total = (total >> 16) + (total & 0xffff)
    return ~(total + (total >> 16)) & 0xffff


class Pinger(threading.Thread):
    def __init__(self, host):
        super().__init__(daemon=True)
        self.host, self.ping_id = host, os.getpid() & 0xffff
        self.sent = collections.OrderedDict()
        self.lock = threading.Lock()

    def run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        seq, due = 0, time.time()
        while True:
            if time.time() >= due:
                due = time.time() + PING_EVERY_S
                seq = (seq + 1) & 0xffff
                body = struct.pack("!HH", self.ping_id, seq)
                packet = struct.pack("!BBH", 8, 0, checksum(b"\x08\x00" + body)) + body
                with self.lock:
                    self.sent[seq] = [time.time(), None]
                    while len(self.sent) > 100:
                        self.sent.popitem(last=False)
                try:
                    sock.sendto(packet, (self.host, 0))
                except OSError:
                    pass
            if select.select([sock], [], [], max(0.0, due - time.time()))[0]:
                data, (source, _) = sock.recvfrom(2048)
                reply = data[(data[0] & 15) * 4:]
                if source != self.host or len(reply) < 8 or reply[0] != 0:
                    continue
                ident, got = struct.unpack("!HH", reply[4:8])
                with self.lock:
                    if ident == self.ping_id and got in self.sent:
                        self.sent[got][1] = time.time() - self.sent[got][0]

    def summary(self, end):
        with self.lock:
            rows = [r for r in self.sent.values() if end - WINDOW_S <= r[0] <= end]
        rtts = [rtt for _, rtt in rows if rtt is not None]
        settled = [r for r in rows if r[1] is not None or time.time() - r[0] > PING_LOST_AFTER_S]
        return {"ping_ms": round(1000 * float(np.median(rtts)), 1) if rtts else None,
                "ping_sent": len(settled), "ping_lost": sum(r[1] is None for r in settled)}


def rtp_summary(samples, end):
    rows = [s for t, s in samples if t <= end]
    before = [s for t, s in samples if t < end - WINDOW_S]
    if not rows:
        return {"rtp_received": None, "rtp_lost": None, "rtp_jitter_ms": None}
    start = before[-1] if before else rows[0]
    received = lost = 0
    for ssrc, (r, l, _) in rows[-1].items():
        r0, l0, _ = start.get(ssrc, (0, 0, 0))
        received, lost = received + r - r0, lost + l - l0
    return {"rtp_received": received, "rtp_lost": lost,
            "rtp_jitter_ms": round(max(rows[-1].values())[2], 1)}


def main():
    import rclpy
    from go2_interfaces.msg import IMU
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import CameraInfo, CompressedImage
    from std_msgs.msg import String

    class LinkQuality(Node):
        def __init__(self):
            super().__init__("go2_link_quality")
            self.video = collections.OrderedDict()
            self.imu = collections.deque(maxlen=400)
            self.rtp = collections.deque(maxlen=100)
            self.frames = self.damaged = 0
            self.pinger = Pinger(os.environ["GO2_DOG_IP"])
            self.pinger.start()
            self.pub = self.create_publisher(String, TOPIC, 50)
            self.create_subscription(CameraInfo, "/camera/camera_info", self.on_info, qos_profile_sensor_data)
            self.create_subscription(IMU, "/imu", lambda m: self.imu.append(time.time()), qos_profile_sensor_data)
            self.create_subscription(String, "/go2/rtp_stats", self.on_rtp, 10)
            self.create_subscription(CompressedImage, "/camera/image_blurred/compressed", self.on_frame, 10)
            self.create_timer(30.0, lambda: self.get_logger().info(f"{self.frames} frames, {self.damaged} damaged"))

        def on_info(self, m):
            self.video[m.header.stamp.sec + m.header.stamp.nanosec * 1e-9] = time.time()
            while len(self.video) > 200:
                self.video.popitem(last=False)

        def on_rtp(self, m):
            self.rtp.append((time.time(), json.loads(m.data)))

        def on_frame(self, m):
            stamp = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
            arrived = self.video.get(stamp, time.time())
            score = damage_score(cv2.imdecode(np.frombuffer(m.data, np.uint8), cv2.IMREAD_COLOR))
            gaps = {"video_gap_s": largest_gap(list(self.video), stamp), "imu_gap_s": largest_gap(self.imu, arrived)}
            row = {"sec": m.header.stamp.sec, "nanosec": m.header.stamp.nanosec,
                   "damage": round(score, 1), "damaged": score > DAMAGED_ABOVE, "window_s": WINDOW_S,
                   **{k: v if v is None else round(v, 3) for k, v in gaps.items()},
                   **rtp_summary(self.rtp, arrived), **self.pinger.summary(arrived)}
            self.pub.publish(String(data=json.dumps(row)))
            self.frames += 1
            self.damaged += row["damaged"]

    rclpy.init()
    rclpy.spin(LinkQuality())


if __name__ == "__main__":
    main()
