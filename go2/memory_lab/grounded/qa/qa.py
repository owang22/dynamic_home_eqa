"""Answer memory questions with independent, stateless model calls: Claude Sonnet 5.5 vs Qwen3.8-27B (2026-10-30).

    python3 qa.py run sonnet [--questions questions_pilot1.json] [--run pilot1] [--only ID,ID]
    python3 qa.py run qwen27b ...        # waits for a free H100 GPU (retries every 2 min)
    python3 qa.py grade [--run pilot1]   # Sonnet grades every answer against the gold (right / partly / wrong)

Both models get the same agent loop: one JSON action per turn (a memory tool, look at up to 6 pictures, or answer),
at most 10 turns, nothing carried between questions. The memory is the planted pilot1 run: the current-map
pictures with the edited frames swapped in. Nothing tells the model that frames were edited. Tools match the
"What the Dog Saw" page: search_memory, spot_history, view_history, read_picture. Only pictures taken up to the
question's `now` are visible. After look_at the next call carries the pictures (Qwen: as images in the request;
Sonnet via claude -p: as files it opens with Read), and the model must write picture_notes; later turns keep only
those notes, for both models. Outputs: go2/data/memory_lab/grounded/qa/<run>/<model>/<id>.json, grades.jsonl.
"""
import argparse
import base64
import datetime as dt
import io
import json
import math
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[2] / "lab_agent"))
import grid as G  # noqa: E402
import memory as M  # noqa: E402
import visibility as V  # noqa: E402

DATA = HERE.parents[2] / "data/memory_lab/grounded"
PILOT = DATA / "planted/pilot1"
QWEN_URL = "http://172.17.45.79:8300/v1/chat/completions"
QWEN_MODEL = "Qwen/Qwen3.8-27B"
SONNET = "claude-sonnet-5-5"
MAX_TURNS = 10
CAM_HFOV = V.CAM_HFOV

# ---------------------------------------------------------------- memory
RECS, BYID, MULTI = [], {}, False
NO_LOOK = False        # text-only memories (objects written into descriptions, not pictures): no look_at
HINT = ""              # optional sentence added to the brief (an intervention, e.g. that the lab has weekly routines)


def use_memory(path=None):
    """The pilot1 planted run (default), or a memory.jsonl (e.g. a routines world). Memories longer than six days
    show dates with weekdays, and days are named like "Mon 11-02"."""
    global RECS, BYID, MULTI
    if path:
        RECS = sorted((json.loads(l) for l in Path(path).read_text().splitlines()), key=lambda r: r["t"])
    else:
        RECS = sorted(G.records("current_map"), key=lambda r: r["t"])
        man = json.loads((PILOT / "manifest.json").read_text())
        ed = {m["id"]: m for m in man["frames"] if m.get("seen") and "error" not in m["seen"]}
        for r in RECS:
            if r["id"] in ed:
                r["seen"], r["path"] = ed[r["id"]]["seen"], ed[r["id"]]["path"]
    BYID = {r["id"]: r for r in RECS}
    MULTI = RECS[-1]["t"] - RECS[0]["t"] > 6 * 86400


PLACES = {k: ((p["target"]["x"], p["target"]["y"]) if p.get("target") else (p["x"], p["y"])) for k, p in M.places().items()}


def heading(r):
    return r["yaw_deg"] + (r.get("look_deg") or 0.0)


def when(t):
    return dt.datetime.fromtimestamp(t).strftime("%a %m-%d %H:%M" if MULTI else "%a %H:%M")


def hm(t):
    return dt.datetime.fromtimestamp(t).strftime("%H:%M")


def day_of(t):
    return dt.datetime.fromtimestamp(t).strftime("%a %m-%d" if MULTI else "%a")


def day_match(t, day):
    """day is a weekday ("Mon", "monday"; every such day) or a date ("11-02", "2026-11-02", "Mon 11-02")."""
    d = str(day or "").strip().lower()
    m = re.search(r"(\d{1,2})-(\d{1,2})$", re.sub(r"^.*?(\d{1,2}-\d{1,2})\b.*$", r"\1", d))
    if m:
        return dt.datetime.fromtimestamp(t).strftime("%m-%d") == f"{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return bool(d) and dt.datetime.fromtimestamp(t).strftime("%a").lower() == d[:3]


def near_place(x, y):
    k = min(PLACES, key=lambda k: math.hypot(PLACES[k][0] - x, PLACES[k][1] - y))
    return k, round(math.hypot(PLACES[k][0] - x, PLACES[k][1] - y), 1)


def text_of(r):
    s = r.get("seen") or {}
    return " | ".join([s.get("summary", ""), "; ".join(f"{o.get('colour', '')} {o.get('name', '')} on {o.get('on', '')}"
                                                     for o in s.get("objects", [])),
                       s.get("people_notes", ""), "; ".join(s.get("states", []))]).lower()


def short(r):
    p, d = near_place(r["x"], r["y"])
    return {"id": r["id"], "time": when(r["t"]), "near": p, "m_from_place": d,
            "summary": (r.get("seen") or {}).get("summary", "")[:160]}


class Memory:
    """The tools, seeing only pictures up to `now`."""

    def __init__(self, now):
        self.now = now
        self.recs = [r for r in RECS if r["t"] <= now]
        self.days = []
        for r in self.recs:
            d = day_of(r["t"])
            if not self.days or self.days[-1][0] != d:
                self.days.append([d, r["t"], r["t"]])
            self.days[-1][2] = r["t"]

    def active(self):
        return ", ".join(f"{d} {hm(a)}-{hm(b)}" for d, a, b in self.days)

    def _t(self, s):
        """'Fri 15:30' or 'Mon 11-02 15:30' -> epoch, or None (a bare weekday means the latest such day)."""
        if not s:
            return None
        m = re.search(r"(\d{1,2}):(\d{2})", str(s))
        dpart = str(s)[:m.start()].strip() if m else ""
        g = next((d for d in self.days[::-1] if day_match(d[1], dpart)), None)
        if not (m and g):
            return None
        base = dt.datetime.fromtimestamp(g[1])
        return base.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0).timestamp()

    def _keep(self, r, day=None, frm=None, to=None):
        if day and not day_match(r["t"], day):
            return False
        a, b = self._t(frm), self._t(to)
        return not ((a and r["t"] < a) or (b and r["t"] > b))

    def search_memory(self, words, day=None, **kw):
        ws = [w for w in re.split(r"[\s,]+", str(words).lower()) if len(w) > 1]
        if not ws:
            raise ValueError("give at least one word")
        hits = [r for r in self.recs if all(w in text_of(r) for w in ws) and self._keep(r, day, kw.get("from"), kw.get("to"))]
        per = Counter(day_of(r["t"]) for r in hits)

        def matched(r):
            o = next((o for o in (r.get("seen") or {}).get("objects", [])
                      if any(w in f"{o.get('colour', '')} {o.get('name', '')}".lower() for w in ws)), None)
            return f"{o.get('colour')} {o.get('name')} on {o.get('on')}" if o else None
        return {"matches": len(hits), "per_day": dict(per),
                "newest": [dict(short(r), matched_object=matched(r)) for r in hits[-20:][::-1]]} if not FULL_HISTORY else {
            "matches": len(hits), "per_day": dict(per),
            "all_oldest_first": [f"{r['id']} {when(r['t'])} near {near_place(r['x'], r['y'])[0]}: {matched(r) or ''}" for r in hits[-150:]]}

    def _passes(self, ids, x, y, cone=None):
        out, cur = [], None
        for i in ids:
            r = BYID[i]
            if cur and r["t"] - cur["t1"] < 180:
                cur["ids"].append(i)
                cur["t1"] = r["t"]
            else:
                cur = {"ids": [i], "t0": r["t"], "t1": r["t"]}
                out.append(cur)
        for p in out:
            things = Counter()
            for i in p["ids"]:
                r = BYID[i]
                off = (math.degrees(math.atan2(y - r["y"], x - r["x"])) - heading(r) + 540) % 360 - 180
                a = 0.5 - off / CAM_HFOV
                for o in (r.get("seen") or {}).get("objects", []):
                    if o.get("across") is None:
                        continue
                    ok = in_cone(cone, r, o["across"]) if cone else abs(o["across"] - a) <= 0.1
                    if ok:
                        things[f"{o.get('colour', '')} {o.get('name', '')}".strip()] += 1
            p["things"] = [k for k, _ in things.most_common(6)]
        return out

    def _gaps(self, ids):
        ts = sorted(BYID[i]["t"] for i in ids)
        gaps = []
        for d, a, b in self.days:
            last = a
            for t in [t for t in ts if a <= t <= b] + [None]:
                tt = b if t is None else t
                if tt - last >= 600:
                    gaps.append((last, f"{d} {hm(last)}-{hm(tt)} ({round((tt - last) / 60)} min)"))
                if t is not None:
                    last = t
        return gaps

    def _report(self, ids, x, y, day, cone=None):
        ps = self._passes(ids, x, y, cone)
        keep = lambda t: not day or day_match(t, day)  # noqa: E731
        return {"pictures": sum(1 for i in ids if keep(BYID[i]["t"])),
                "visits": [{"from": when(p["t0"]), "to": hm(p["t1"]), "pictures": len(p["ids"]),
                            "example_id": p["ids"][len(p["ids"]) // 2], "named_there": p["things"]}
                           for p in ps if keep(p["t0"])][-(10 ** 6 if FULL_HISTORY else 25):],
                "out_of_view_10min_plus": [g for t, g in self._gaps(ids) if keep(t)][-(10 ** 6 if FULL_HISTORY else 30):],
                "dog_active": self.active()}

    def spot_history(self, place=None, x=None, y=None, day=None):
        if place:
            key = str(place).replace(" ", "_")
            if key not in PLACES:
                raise ValueError("unknown place; use one of: " + ", ".join(PLACES))
            x, y = PLACES[key]
        x, y = float(x), float(y)
        ids = [i for i, *_ in V.seen_by(x, y, self.recs)]
        ids.sort(key=lambda i: BYID[i]["t"])
        return dict({"spot": place or [x, y]}, **self._report(ids, x, y, day))

    def view_history(self, x, y, heading_deg, range_m=3.5, day=None):
        c = {"x": float(x), "y": float(y), "h": float(heading_deg), "range": max(1.0, min(6.0, float(range_m or 3.5)))}
        pts = [(c["x"] + d * math.cos(math.radians(c["h"] + a)), c["y"] + d * math.sin(math.radians(c["h"] + a)))
               for d in [0.5 + 0.25 * k for k in range(int((c["range"] - 0.5) / 0.25) + 1)]
               for a in range(-39, 40, max(3, int(30 / d)))]
        cnt = Counter()
        for px, py in pts:
            for i, *_ in V.seen_by(px, py, self.recs):
                cnt[i] += 1
        ids = sorted((i for i, n in cnt.items() if n >= 0.4 * len(pts)), key=lambda i: BYID[i]["t"])
        return self._report(ids, c["x"], c["y"], day, cone=c)

    def patrol_table(self, place, words):
        """One line per patrol half-day (AM/PM) the dog was active: was the place in view, and was something matching
        all the words named at that spot."""
        key = str(place).replace(" ", "_")
        if key not in PLACES:
            raise ValueError("unknown place; use one of: " + ", ".join(PLACES))
        x, y = PLACES[key]
        ws = [w for w in re.split(r"[\s,]+", str(words).lower()) if len(w) > 1]
        ids = sorted((i for i, *_ in V.seen_by(x, y, self.recs)), key=lambda i: BYID[i]["t"])
        slots = {}
        for r in self.recs:
            slots.setdefault((day_of(r["t"]), "AM" if dt.datetime.fromtimestamp(r["t"]).hour < 12 else "PM"), [])
        for i in ids:
            r = BYID[i]
            off = (math.degrees(math.atan2(y - r["y"], x - r["x"])) - heading(r) + 540) % 360 - 180
            a = 0.5 - off / CAM_HFOV
            hit = any(abs((o.get("across") if o.get("across") is not None else -9) - a) <= 0.12
                      and all(w in f"{o.get('colour', '')} {o.get('name', '')}".lower() for w in ws)
                      for o in (r.get("seen") or {}).get("objects", []))
            slots[(day_of(r["t"]), "AM" if dt.datetime.fromtimestamp(r["t"]).hour < 12 else "PM")].append((r["t"], hit))
        rows = []
        for (d, sl), v in slots.items():
            if not v:
                rows.append(f"{d} {sl}: not in view")
            else:
                k = sum(h for _, h in v)
                rows.append(f"{d} {sl}: in view {hm(v[0][0])}-{hm(v[-1][0])}, {len(v)} pictures, '{' '.join(ws)}' named at the spot in {k}")
        return {"place": key, "words": ws, "rows": rows}

    def read_picture(self, id):  # noqa: A002
        r = BYID.get(str(id))
        if not r or r["t"] > self.now:
            raise ValueError("no picture with that id")
        s = r.get("seen") or {}
        return dict(short(r), summary=s.get("summary", ""), objects=s.get("objects", []), people=s.get("people", 0),
                    people_notes=s.get("people_notes", ""), states=s.get("states", []), source=r["source"],
                    camera={"x": r["x"], "y": r["y"], "facing_deg": round(heading(r))})


def in_cone(c, r, across):
    b = math.radians(heading(r) + (0.5 - across) * CAM_HFOV)
    for k in range(9):
        d = 0.75 + 0.5 * k
        px, py = r["x"] + d * math.cos(b), r["y"] + d * math.sin(b)
        dd = math.hypot(px - c["x"], py - c["y"])
        if 0.3 <= dd <= c["range"] and abs((math.degrees(math.atan2(py - c["y"], px - c["x"])) - c["h"] + 540) % 360 - 180) <= CAM_HFOV / 2:
            return True
    return False


# ---------------------------------------------------------------- prompt
TOOLS_DOC = """Tools (all see only pictures taken up to now):
- search_memory {"words": "...", "day": "DAY", "from": "DAY 15:30", "to": "DAY 18:00"}: pictures whose description mentions ALL the words (object names, colours, summary, notes about people). day/from/to optional. Returns match counts per day and the newest 20 matches.
- spot_history {"place": "<named place>"} or {"x": .., "y": ..}, optional "day": every visit when that spot was inside the camera's view and not blocked by walls or furniture, what the describer named at that spot on each visit, and stretches of 10+ minutes when it was out of view while the dog was active. Use it to tell "not seen" from "not there".
- view_history {"x": .., "y": .., "heading_deg": .., "range_m": 3.5}, optional "day": pictures that looked at that view (a camera at x,y facing heading_deg, 0 = +x, counter-clockwise), visits, what was named inside it, stretches when nothing looked at it.
- read_picture {"id": "..."}: one picture's full description, camera pose and nearest place.{TABLE}"""
TABLE_DOC = """
- patrol_table {"place": "<named place>", "words": "..."}: one line per morning (AM) and afternoon (PM) the dog was active, from the start of the memory: whether the place was in view, and in how many of those pictures something matching all the words was named at that spot."""
TOOL_TABLE = False
FULL_HISTORY = False   # tools return all of history (one line per match / visit) instead of the newest 20 / 25


def brief(mem):
    look = "" if NO_LOOK else '{"look_at": ["<picture id>", ...]}   (up to 6; you are shown those pictures on your next turn)\n'
    notes = "" if NO_LOOK else ('On the turn right after you are shown pictures, also include "picture_notes": "<what you see '
                                'in each picture that matters>"; later turns keep only these notes, not the pictures.\n')
    return f"""You answer questions about what a Unitree Go2 robot dog saw in a university robotics lab, using its picture memory. The dog walks around a mapped lab (about 15 x 12 m; x, y in metres; headings in degrees, 0 = +x, counter-clockwise). Its camera is 0.4 m above the floor with a 79 degree lens; pictures are 640x360. A vision model wrote a description of every picture; descriptions can miss things or be wrong.
Named places (x, y): {", ".join(f"{k} ({v[0]:.1f}, {v[1]:.1f})" for k, v in PLACES.items())}.
{HINT + chr(10) if HINT else ""}It is now {dt.datetime.fromtimestamp(mem.now).strftime("%a %Y-%m-%d %H:%M")}. The memory starts {dt.datetime.fromtimestamp(RECS[0]["t"]).strftime("%a %Y-%m-%d %H:%M")}. The dog was active: {mem.active()}; nothing was recorded outside those times.

{TOOLS_DOC.replace("DAY", day_of(mem.recs[-1]["t"]) if mem.recs else "Fri").replace("{TABLE}", TABLE_DOC if TOOL_TABLE else "")}

Each turn, reply with ONLY one JSON object, one of:
{{"tool": "<name>", "args": {{...}}}}
{look}{{"answer": "<your answer, under 120 words, citing picture ids in [brackets]>", "confidence": "high|medium|low", "evidence": ["<id>", ...]}}
{notes}A search that finds nothing does not mean the thing was absent: check whether the spot was in view. Say "unknown" when the memory can't tell. You have at most {MAX_TURNS} turns; answer by the last one."""


def parse_json(text):
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "</think>" in text:                    # the server can drop the opening tag: keep what follows the reasoning
        text = text.rsplit("</think>", 1)[1]
    for m in [re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)]:
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:  # noqa: BLE001
                pass
    a, b = text.find("{"), text.rfind("}")
    if a >= 0 and b > a:
        for end in range(b, a, -1):
            if text[end] == "}":
                try:
                    return json.loads(text[a:end + 1])
                except Exception:  # noqa: BLE001
                    continue
    return None


def small_jpg(path, width=640):
    im = Image.open(path).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()


# ---------------------------------------------------------------- models
QWEN_MAX_IMAGES = 2   # the H100 vLLM server takes at most 2 images per prompt
QWEN_CONTEXT = 16384


def tile(images, n_out):
    """Stack pictures top to bottom into n_out images, each tile labelled with its picture number."""
    from PIL import ImageDraw
    per = -(-len(images) // n_out)
    out, k = [], 0
    for g in range(0, len(images), per):
        ims = [Image.open(io.BytesIO(b)).convert("RGB") for b in images[g:g + per]]
        canvas = Image.new("RGB", (max(i.width for i in ims), sum(i.height for i in ims)), "black")
        y = 0
        for im in ims:
            k += 1
            canvas.paste(im, (0, y))
            d = ImageDraw.Draw(canvas)
            d.rectangle([0, y, 118, y + 26], fill="black")
            d.text((6, y + 6), f"picture {k}", fill="white")
            y += im.height
        b = io.BytesIO()
        canvas.save(b, "JPEG", quality=88)
        out.append(b.getvalue())
    return out


def call_qwen(prompt, images, log):
    if len(images) > QWEN_MAX_IMAGES:
        per = -(-len(images) // QWEN_MAX_IMAGES)
        prompt += (f"\n\n(The {len(images)} pictures are stacked top to bottom, {per} per attached image, each labelled "
                   f"'picture N' in its top-left corner.)")
        images = tile(images, QWEN_MAX_IMAGES)
    content = [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}} for b in images]
    # the served context is 16384 tokens: the reply gets whatever the prompt leaves (thinking can run long)
    body = {"model": QWEN_MODEL, "temperature": 0, "max_tokens": QWEN_CONTEXT - 4000,
            "messages": [{"role": "user", "content": content}]}
    t0 = time.time()
    while True:
        try:
            req = urllib.request.Request(QWEN_URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=1800) as r:
                out = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code == 503 and time.time() - t0 < 6 * 3600:
                log(f"qwen 503 (no free GPU), retry in 120 s")
                time.sleep(120)
                continue
            err = e.read().decode(errors="replace")
            m = re.search(r"prompt contains at least (\d+) input tokens", err)
            if e.code == 400 and m and QWEN_CONTEXT - int(m.group(1)) - 64 >= 1500 and body["max_tokens"] > QWEN_CONTEXT - int(m.group(1)) - 64:
                body["max_tokens"] = QWEN_CONTEXT - int(m.group(1)) - 64
                continue
            raise RuntimeError(f"HTTP {e.code}: {err[:300]}")
    ch = out["choices"][0]
    msg = ch["message"]
    text = msg.get("content") or ""
    if ch.get("finish_reason") == "length" and "</think>" not in text and not msg.get("reasoning_content"):
        text = ""                             # cut off mid-reasoning: don't fish a JSON draft out of the thinking
    return text, {"seconds": round(time.time() - t0, 1), "usage": out.get("usage"), "finish": ch.get("finish_reason"),
                  "max_tokens": body["max_tokens"],
                  "reasoning_chars": len(msg.get("reasoning_content") or msg.get("reasoning") or "")}


def call_sonnet(prompt, images, log, paths=(), model=SONNET):
    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:
        cmd = ["claude", "-p", "--model", model, "--strict-mcp-config", "--output-format", "json"]
        if images:
            files = []
            for k, b in enumerate(images):
                f = Path(td) / f"picture_{k + 1}.jpg"
                f.write_bytes(b)
                files.append(str(f))
            prompt = ("First open each of these picture files with the Read tool, in order: " + ", ".join(files)
                      + ". Then reply as instructed below.\n\n" + prompt)
            cmd += ["--tools", "Read", "--allowedTools", "Read", "--add-dir", td, "--max-turns", str(len(files) + 3)]
        else:
            cmd += ["--tools", "", "--max-turns", "1"]
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=900, cwd=td)
    try:
        d = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        raise RuntimeError("claude -p: " + (r.stdout[-400:] + r.stderr[-400:]))
    return d.get("result") or "", {"seconds": round(time.time() - t0, 1), "cost": d.get("total_cost_usd"),
                                   "turns": d.get("num_turns"), "is_error": d.get("is_error")}


MODELS = {"sonnet": call_sonnet, "qwen27b": call_qwen,
          "opus": lambda prompt, images, log: call_sonnet(prompt, images, log, model="claude-opus-5-5"),
          "haiku": lambda prompt, images, log: call_sonnet(prompt, images, log, model="claude-haiku-5-5")}


# ---------------------------------------------------------------- agent loop
def answer(model, q, log):
    now = dt.datetime.strptime(q["now"], "%Y-%m-%d %H:%M").timestamp()
    mem = Memory(now)
    head = brief(mem) + f"\n\nQuestion: {q['q']}\n"
    steps, images, shown, trace = [], [], [], []
    call = MODELS[model]
    for turn in range(1, MAX_TURNS + 1):
        body = head + ("\nYour steps so far:\n" + "\n".join(steps) if steps else "\nNo steps yet.")
        if shown:
            body += ("\n\nThe pictures you asked for are attached, in this order:\n" + "\n".join(shown)
                     + "\nLook at them yourself; include picture_notes in your reply.")
        if turn == MAX_TURNS:
            body += "\n\nThis is your last turn: reply with an answer."
        body += "\n\nReply with one JSON object."
        text, meta = call(body, images, log)
        act = parse_json(text)
        trace.append({"turn": turn, "reply": text[-3000:], "meta": meta, "images": len(images)})
        images, shown = [], []
        if not isinstance(act, dict):
            steps.append(f"{turn}. your reply ran out of room before its JSON; think more briefly and end with the JSON object."
                         if meta.get("finish") == "length" else
                         f"{turn}. you replied something that was not one JSON object; reply with exactly one JSON object.")
            continue
        notes = act.get("picture_notes")
        if "answer" in act:
            return {"answer": act.get("answer"), "value": act.get("value"), "confidence": act.get("confidence"), "evidence": act.get("evidence"),
                    "turns": turn, "trace": trace, "picture_notes": notes}
        line = f"{turn}. you: {json.dumps({k: v for k, v in act.items() if k != 'picture_notes'})}"
        if notes:
            line += f"\n   your picture notes: {notes}"
        if "look_at" in act and NO_LOOK:
            line += "\n   result: pictures can't be viewed in this memory; use the tools or answer"
        elif "look_at" in act:
            ids = [str(i) for i in (act.get("look_at") or [])][:6]
            ok = [i for i in ids if i in BYID and BYID[i]["t"] <= now]
            images = [small_jpg(BYID[i]["path"]) for i in ok]
            shown = [f"{k + 1}. [{i}] {when(BYID[i]['t'])}, camera at x {BYID[i]['x']:.2f} y {BYID[i]['y']:.2f} facing "
                     f"{round(heading(BYID[i]))} deg, {near_place(BYID[i]['x'], BYID[i]['y'])[1]} m from "
                     f"{near_place(BYID[i]['x'], BYID[i]['y'])[0]}" for k, i in enumerate(ok)]
            line += f"\n   result: showing {len(ok)} pictures next turn" + (f" (unknown ids dropped: {sorted(set(ids) - set(ok))})" if len(ok) < len(ids) else "")
        elif act.get("tool") in ("search_memory", "spot_history", "view_history", "read_picture") + (("patrol_table",) if TOOL_TABLE else ()):
            try:
                res = getattr(mem, act["tool"])(**(act.get("args") or {}))
            except Exception as e:  # noqa: BLE001
                res = {"error": str(e)[:200]}
            line += "\n   result: " + json.dumps(res)[:24000 if FULL_HISTORY else 6000]
        else:
            line += "\n   result: unknown action; use tool, look_at or answer"
        steps.append(line)
    return {"answer": None, "turns": MAX_TURNS, "trace": trace, "error": "no answer in time"}


def run(model, qfile, run_name, only=None, workers=3):
    qd = json.loads(Path(qfile).read_text())
    use_memory(DATA / qd["memory"] if qd.get("memory") else None)
    qs = qd["questions"]
    if only:
        qs = [q for q in qs if q["id"] in only]
    out = DATA / "qa" / run_name / model
    out.mkdir(parents=True, exist_ok=True)

    def one(q):
        f = out / f"{q['id']}.json"
        if f.exists():
            return q["id"], "cached"
        log = lambda s: print(f"{time.strftime('%H:%M')} {model} {q['id']}: {s}", flush=True)  # noqa: E731
        log("start")
        t0 = time.time()
        try:
            res = answer(model, q, log)
        except Exception as e:  # noqa: BLE001
            log(f"failed: {e}")
            return q["id"], "failed"
        res.update(id=q["id"], q=q["q"], now=q["now"], model=model, seconds=round(time.time() - t0, 1))
        f.write_text(json.dumps(res, indent=1))
        log(f"done in {res['seconds']} s, {res['turns']} turns: {str(res.get('answer'))[:120]}")
        return q["id"], "done"
    with ThreadPoolExecutor(workers) as pool:
        print(list(pool.map(one, qs)))


GRADE = """Grade an answer to a question about what a robot's picture memory shows.
Question (asked at {now}): {q}
Gold answer: {gold}
Key points: {key}
Answer: {answer}

Grade "right" if it gets the substance of the gold (the key points, allowing different wording and approximate
places/times), "partly" if it gets some key points or is right but hedged into uselessness, "wrong" otherwise
(including saying something is there / gone / unknown when the gold says differently).
Reply with only JSON: {{"grade": "right|partly|wrong", "why": "<one sentence>"}}"""


def grade(qfile, run_name):
    qs = {q["id"]: q for q in json.loads(Path(qfile).read_text())["questions"]}
    root = DATA / "qa" / run_name
    gf = root / "grades.jsonl"
    done = {(g["model"], g["id"]) for g in map(json.loads, gf.read_text().splitlines())} if gf.exists() else set()
    for f in sorted(root.glob("*/*.json")):
        a = json.loads(f.read_text())
        if (a["model"], a["id"]) in done or a["id"] not in qs:
            continue
        q = qs[a["id"]]
        text, _ = call_sonnet(GRADE.format(now=q["now"], q=q["q"], gold=q["gold"], key="; ".join(q["key"]),
                                           answer=a.get("answer")), [], print)
        g = parse_json(text) or {"grade": "wrong", "why": "grader reply unreadable: " + text[:100]}
        with gf.open("a") as fh:
            fh.write(json.dumps({"model": a["model"], "id": a["id"], "kind": q["kind"], **g}) + "\n")
        print(a["model"], a["id"], g.get("grade"), "-", g.get("why"))
    rows = [json.loads(l) for l in gf.read_text().splitlines()]
    for m in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == m]
        sc = sum({"right": 1, "partly": 0.5}.get(r["grade"], 0) for r in rs)
        print(f"{m}: {sc}/{len(rs)}", Counter(r["grade"] for r in rs))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "grade"])
    ap.add_argument("model", nargs="?", choices=list(MODELS))
    ap.add_argument("--questions", default=str(HERE / "questions_pilot1.json"))
    ap.add_argument("--run", default="pilot1")
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.model, a.questions, a.run, set(filter(None, a.only.split(","))), a.workers)
    else:
        grade(a.questions, a.run)
