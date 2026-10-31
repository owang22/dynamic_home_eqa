"""Direct yes/no visibility truth for landmark pictures, from the 35B on the H100 (experiment 1, 2026-10-28).

Descriptions name only part of what is in view, so they make a weak yardstick. Here the vision model is asked one
targeted question per (landmark, picture): is <thing> visible, even partly, and where across the image.
Sample per landmark: 160 pictures uniformly from the loose candidate set (HFOV 100, 8 m, no occlusion) plus 15 from
outside it as controls. Resumable: answers append to visibility/truth.jsonl.

    python3 truth.py --workers 6
"""
import argparse
import base64
import json
import random
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import grid as G
import validate as VA
import visibility as V

URL = "http://172.17.45.79:8300/v1/chat/completions"
MODEL = "Qwen/Qwen3.6-35B-A3B-FP8"
OUT = G.OUT / "visibility" / "truth.jsonl"
ASK = {
    "fire extinguisher": "a fire extinguisher",
    "vacuum cleaner": "a vacuum cleaner",
    "mop bucket": "a mop or a mop bucket",
    "water cooler": "a water cooler / water dispenser (with a large water bottle)",
    "printer": "a printer (an office printer or a 3D printer)",
    "couch": "a couch / sofa",
    "podium": "a podium / lectern",
    "microwave/fridge": "a microwave or a mini fridge",
    "server rack": "a server rack (a tall metal rack of computer equipment)",
}
SCHEMA = {"type": "object", "properties": {"visible": {"type": "boolean"},
                                           "across": {"type": ["number", "null"], "minimum": 0, "maximum": 1}},
          "required": ["visible", "across"]}


def ask(path, thing):
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    prompt = (f"A picture from a robot dog's camera, about 0.4 m above the floor, in a university robotics lab. "
              f"Is {thing} visible anywhere in this picture, even partly or far away? Answer JSON: visible (true/false) "
              f"and across = the horizontal position of its centre in the image from 0 (left edge) to 1 (right edge), "
              f"or null if not visible.")
    body = {"model": MODEL, "temperature": 0, "max_tokens": 60,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
                {"type": "text", "text": prompt}]}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "a", "schema": SCHEMA}},
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])


def sample(seed=0):
    rnd = random.Random(seed)
    recs = G.records("current_map")
    jobs = []
    for name, (words, pts, _, _) in VA.LANDMARKS.items():
        loose = set()
        for (x, y) in pts:
            v = V.visible(x, y, recs, hfov=100, max_range=8, occlusion=False)[0]
            loose |= {i for i in range(len(recs)) if v[i]}
        inside = sorted(loose)
        outside = [i for i in range(len(recs)) if i not in loose]
        for i in rnd.sample(inside, min(160, len(inside))):
            jobs.append((name, recs[i]["id"], recs[i]["path"], "loose"))
        for i in rnd.sample(outside, 15):
            jobs.append((name, recs[i]["id"], recs[i]["path"], "control"))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l)
            done.add((r["landmark"], r["id"]))
    jobs = [j for j in sample() if (j[0], j[1]) not in done]
    print(f"{len(done)} done, {len(jobs)} to go", flush=True)
    t0, n = time.time(), [0]

    def one(j):
        name, pid, path, stratum = j
        try:
            ans = ask(path, ASK[name])
            rec = {"landmark": name, "id": pid, "stratum": stratum, **ans}
        except Exception as e:  # noqa: BLE001
            rec = {"landmark": name, "id": pid, "stratum": stratum, "error": str(e)[:200]}
        with OUT.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        n[0] += 1
        if n[0] % 100 == 0:
            print(f"{n[0]}/{len(jobs)} in {time.time() - t0:.0f} s", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, jobs))
    print(f"finished {n[0]} in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
