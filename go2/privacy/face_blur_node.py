#!/usr/bin/env python3
"""Live face blur for the Go2 recorder (12-07 draft, NOT deployed). Runs inside the go2_test container (ROS 2 Humble,
python 3.10, onnxruntime + OpenCV already installed there).

Subscribes the raw camera topics, blurs faces, publishes JPEG-compressed blurred copies:
  /camera/image_raw                          (sensor_msgs/Image)          -> /camera/image_blurred/compressed
  /go2/l515/color/image_raw/compressed       (sensor_msgs/CompressedImage) -> /go2/l515/color/image_blurred/compressed
The recorder then records the *_blurred topics INSTEAD of the raw ones, so no unblurred face is ever written to disk.

Detectors: SCRFD-10G (insightface; non-commercial research licence) + YOLO11n-pose head boxes (--pose; AGPL), both at
640, threshold 0.2 (default), CPU onnxruntime (Z690 i7-12700K, 12-07: ~32 ms + ~20-30 ms per 1280x720 frame on 4-8 cores).
12-07 eval of THIS code on 480 labelled robot frames: threshold 0.2 -> 99% of recognizable faces blurred, 1% of frames
with one leak it, 29 false blurs per 100 frames; 0.3 -> 96% / 6% / 12 (SCRFD alone at 0.3: 94% / 8% / 3.8). Each box is grown 1.3x and pixelated (8 blocks
across) + smoothed. HOLD: boxes from the last 3 frames stay blurred too, so a face the detector drops for a frame
(motion blur) is still covered. If the detector falls behind, the node drops frames rather than publish unblurred ones.

Standalone SCRFD decoder below = the same maths as uniface.detection.scrfd (MIT), so no extra package is needed.
Usage:  python3 face_blur_node.py --model /path/scrfd_10g.onnx --pose /path/yolo11n-pose.onnx [--thr 0.3] [--threads 4] [--hold 3]
Offline check (no ROS):  python3 face_blur_node.py --model ... --test in.jpg out.jpg
"""
import argparse, collections, math, time
import numpy as np, cv2, onnxruntime as ort


class SCRFD:
    def __init__(self, path, size=640, threads=4):
        so = ort.SessionOptions(); so.intra_op_num_threads = threads; so.inter_op_num_threads = 1
        self.s = ort.InferenceSession(path, so, providers=['CPUExecutionProvider'])
        self.inp = self.s.get_inputs()[0].name; self.size = size; self.cache = {}

    def __call__(self, img, thr=0.3, nms=0.4):
        h, w = img.shape[:2]; r = self.size / max(h, w)
        nh, nw = int(round(h * r)), int(round(w * r))
        canvas = np.zeros((self.size, self.size, 3), np.uint8); canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
        blob = cv2.dnn.blobFromImage(canvas, 1 / 128.0, (self.size, self.size), (127.5, 127.5, 127.5), swapRB=True)
        out = self.s.run(None, {self.inp: blob})
        boxes, scores = [], []
        for i, st in enumerate((8, 16, 32)):
            sc = out[i].reshape(-1); bb = out[3 + i].reshape(-1, 4) * st
            fh = fw = math.ceil(self.size / st)
            key = (fh, st)
            if key not in self.cache:
                c = np.stack(np.mgrid[:fh, :fw][::-1], axis=-1).astype(np.float32).reshape(-1, 2) * st
                self.cache[key] = np.repeat(c, 2, axis=0)
            ac = self.cache[key]; k = sc >= thr
            b = np.stack([ac[k, 0] - bb[k, 0], ac[k, 1] - bb[k, 1], ac[k, 0] + bb[k, 2], ac[k, 1] + bb[k, 3]], 1) / r
            boxes.append(b); scores.append(sc[k])
        b = np.concatenate(boxes); s = np.concatenate(scores)
        if not len(b): return []
        keep = cv2.dnn.NMSBoxes([[float(x1), float(y1), float(x2 - x1), float(y2 - y1)] for x1, y1, x2, y2 in b], s.tolist(), thr, nms)
        return [(*b[i], float(s[i])) for i in np.array(keep).reshape(-1)]


class PoseHeads:
    """YOLO11n-pose (ONNX export, 640) -> one head box per person from nose/eyes/ears keypoints, sized by the shoulders
    and person width (same rule as days/faceblur_1207/dets.py head_boxes). Catches faces seen from below, in profile or
    motion-blurred that face detectors drop (12-07 eval: SCRFD-10G alone 94% of recognizable faces at 0.3, +pose 96%)."""
    def __init__(self, path, threads=4):
        so = ort.SessionOptions(); so.intra_op_num_threads = threads; so.inter_op_num_threads = 1
        self.s = ort.InferenceSession(path, so, providers=['CPUExecutionProvider']); self.inp = self.s.get_inputs()[0].name

    def __call__(self, img, thr=0.3, kthr=0.3):
        h, w = img.shape[:2]; r = 640 / max(h, w); nh, nw = int(round(h * r)), int(round(w * r))
        canvas = np.full((640, 640, 3), 114, np.uint8); canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
        blob = cv2.dnn.blobFromImage(canvas, 1 / 255.0, (640, 640), swapRB=True)
        o = self.s.run(None, {self.inp: blob})[0][0].T          # (8400, 56): cx cy w h conf + 17 x (x, y, v)
        o = o[o[:, 4] >= thr]
        if not len(o): return []
        bx = np.stack([o[:, 0] - o[:, 2] / 2, o[:, 1] - o[:, 3] / 2, o[:, 2], o[:, 3]], 1)
        keep = np.array(cv2.dnn.NMSBoxes(bx.tolist(), o[:, 4].tolist(), thr, 0.7)).reshape(-1)
        out = []
        for i in keep:
            kp = o[i, 5:].reshape(17, 3); kp[:, :2] /= r
            pb = bx[i] / r; pw = pb[2]
            idx = [j for j in range(5) if kp[j, 2] >= kthr]
            if not idx: continue
            pts = kp[idx, :2]; cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
            sw = float(np.linalg.norm(kp[5, :2] - kp[6, :2])) if kp[5, 2] >= kthr and kp[6, 2] >= kthr else 0
            spread = max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1])) if len(pts) > 1 else 0
            size = max(spread * 2.2, sw * 0.6, pw * 0.35, 16)
            out.append((cx - size / 2, cy - size * 0.6, cx + size / 2, cy + size * 0.5, float(o[i, 4])))
        return out


def pixelate(img, box, expand=1.3):
    x1, y1, x2, y2 = box[:4]; cx, cy, bw, bh = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) * expand, (y2 - y1) * expand
    X1, Y1, X2, Y2 = int(max(0, cx - bw / 2)), int(max(0, cy - bh / 2)), int(min(img.shape[1], cx + bw / 2)), int(min(img.shape[0], cy + bh / 2))
    if X2 - X1 < 2 or Y2 - Y1 < 2: return
    roi = img[Y1:Y2, X1:X2]
    small = cv2.resize(roi, (8, max(1, round(8 * roi.shape[0] / roi.shape[1]))), interpolation=cv2.INTER_AREA)
    img[Y1:Y2, X1:X2] = cv2.GaussianBlur(cv2.resize(small, (roi.shape[1], roi.shape[0]), interpolation=cv2.INTER_NEAREST), (0, 0), max(1.0, roi.shape[1] / 16))


class Blurrer:
    def __init__(self, model, thr=0.3, threads=4, hold=3, pose=None):
        self.det = SCRFD(model, threads=threads); self.thr = thr; self.hist = collections.deque(maxlen=hold)
        self.pose = PoseHeads(pose, threads) if pose else None

    def __call__(self, img):
        b = self.det(img, self.thr) + (self.pose(img, self.thr) if self.pose else [])
        for x in b + [y for old in self.hist for y in old]: pixelate(img, x)
        self.hist.append(b)
        return img, b


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--model', required=True); ap.add_argument('--thr', type=float, default=0.2)
    ap.add_argument('--threads', type=int, default=4); ap.add_argument('--hold', type=int, default=3); ap.add_argument('--test', nargs=2)
    ap.add_argument('--pose', default=None, help='yolo11n-pose.onnx: add head boxes (recommended)')
    ap.add_argument('--bench', default=None)
    a = ap.parse_args()
    if a.bench: bench(a.model, a.pose, a.bench, a.threads); return
    if a.test:
        bl = Blurrer(a.model, a.thr, a.threads, 0, a.pose); img = cv2.imread(a.test[0]); t = time.perf_counter()
        out, b = bl(img); print(f'{len(b)} faces, {1000 * (time.perf_counter() - t):.1f} ms'); cv2.imwrite(a.test[1], out); return
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image, CompressedImage

    class FaceBlurNode(Node):
        def __init__(self):
            super().__init__('face_blur')
            self.b = {'dog': Blurrer(a.model, a.thr, a.threads, a.hold, a.pose), 'l515': Blurrer(a.model, a.thr, a.threads, a.hold, a.pose)}
            self.pub = {'dog': self.create_publisher(CompressedImage, '/camera/image_blurred/compressed', 10),
                        'l515': self.create_publisher(CompressedImage, '/go2/l515/color/image_blurred/compressed', 10)}
            self.create_subscription(Image, '/camera/image_raw', self.on_raw, qos_profile_sensor_data)
            self.create_subscription(CompressedImage, '/go2/l515/color/image_raw/compressed', self.on_l515, qos_profile_sensor_data)
            self.stats = collections.Counter(); self.create_timer(30.0, lambda: self.get_logger().info(str(dict(self.stats))))

        def publish(self, cam, header, img):
            t = time.perf_counter(); img, b = self.b[cam](img)
            ok, jpg = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 90])
            m = CompressedImage(); m.header = header; m.format = 'jpeg'; m.data = jpg.tobytes(); self.pub[cam].publish(m)
            self.stats[cam + '_frames'] += 1; self.stats[cam + '_faces'] += len(b); self.stats[cam + '_ms_sum'] += int(1000 * (time.perf_counter() - t))

        def on_raw(self, msg):
            img = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.width, -1)
            if msg.encoding.lower().startswith('rgb'): img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            self.publish('dog', msg.header, np.ascontiguousarray(img[:, :, :3]))

        def on_l515(self, msg):
            self.publish('l515', msg.header, cv2.imdecode(np.frombuffer(msg.data, np.uint8), cv2.IMREAD_COLOR))

    rclpy.init(); n = FaceBlurNode()
    try: rclpy.spin(n)
    finally: n.destroy_node(); rclpy.shutdown()


def bench(model, pose, frames, threads):
    """python3 face_blur_node.py --model .. --pose .. --bench 'dir/*.jpg' : ms per frame (detect + blur)"""
    import glob
    bl = Blurrer(model, 0.2, threads, 0, pose); imgs = [cv2.imread(p) for p in sorted(glob.glob(frames))[:40]]
    for im in imgs[:3]: bl(im.copy())
    ts = []
    for im in imgs:
        t = time.perf_counter(); bl(im.copy()); ts.append(1000 * (time.perf_counter() - t))
    print(f'{len(ts)} frames, median {np.median(ts):.1f} ms, p90 {np.percentile(ts, 90):.1f} ms, threads {threads}')


if __name__ == '__main__':
    main()

