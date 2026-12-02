#!/usr/bin/env python3
"""Rank sudden sounds in a Go2 recording's mic audio (/go2/audio) by TIMBRE, to find candidate hits.

Oliver's review (12-01/12-02): loudness does not separate hits from footsteps and stuck-foot lunges (lunges are
often the loudest sounds). The chair-leg hit 12-02 12:03:26.205 was a bright click: over the 40 ms after its onset
13.8% of the energy was in 3-12 kHz (rank 8 of 1780 onsets in both runs), while every lunge was <= 5.7% (rank >= 66).
But the 12-01 desk brush was dull (0.9%, rank 926): brightness finds clicks/knocks, not every kind of contact.
So this lists candidates to LISTEN to, ranked by brightness; it is not a collision detector yet.

Onset: 5 ms RMS >= --ratio x the median of the previous 1 s and >= 600 (int16), onsets >= 0.2 s apart.
Features over 40 ms from the onset: share of energy in 3-12 kHz, spectral centroid.
Reads the bag's sqlite directly (zstd per-message or none); skips bags still being recorded (no metadata.yaml).
Usage: audio_hits.py <session dir or bag dir>... [--top 20] [--min-share 0.12] [--json out.json]
"""
import argparse, glob, json, os, sqlite3, struct, time
import numpy as np, zstandard

SR = 48000

def load_audio(bag):
    """(t0 unix s, float32 mono 48 kHz) laid out on the driver's time_frame clock, gaps zero-filled."""
    Z = zstandard.ZstdDecompressor(); chunks = []
    for db in sorted(glob.glob(os.path.join(bag, '*.db3'))):
        c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
        tid = c.execute("select id from topics where name='/go2/audio'").fetchone()
        if tid:
            for (b,) in c.execute('select data from messages where topic_id=? order by timestamp', tid):
                try: b = Z.decompress(b, max_output_size=1 << 22)
                except zstandard.ZstdError: b = bytes(b)
                n = struct.unpack_from('<I', b, 12)[0]
                chunks.append((struct.unpack_from('<Q', b, 4)[0] / 1e9, np.frombuffer(b, np.int16, n // 2, 16)))
        c.close()
    if not chunks: return None, None
    t0 = chunks[0][0]; x = np.zeros(int((chunks[-1][0] - t0) * SR) + len(chunks[-1][1]), np.float32)
    for t, a in chunks:
        i = int(round((t - t0) * SR)); x[i:i + len(a)] = a[:max(0, len(x) - i)]
    return t0, x

def onsets(t0, x, ratio=2.5, floor=600.0):
    w = 240; n = len(x) // w
    r = np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(1)) + 1
    base = np.array([np.median(r[max(0, i - 200):i]) if i > 20 else r[i] for i in range(n)])
    keep = []
    for i in np.where((r / base >= ratio) & (r > floor))[0]:
        if not keep or i - keep[-1] > 40: keep.append(i)
    f = np.fft.rfftfreq(1920, 1 / SR); out = []
    for i in keep:
        k = i * w; seg = x[k:k + 1920]
        if len(seg) < 1920: continue
        P = np.abs(np.fft.rfft(seg * np.hanning(1920))) ** 2; tot = P.sum() + 1
        t = t0 + k / SR
        out.append({'t': round(t, 3), 'clock': time.strftime('%H:%M:%S', time.localtime(t)) + f'{t % 1:.2f}'[1:],
                    'share_3_12k': round(float(P[(f >= 3000) & (f < 12000)].sum() / tot), 3),
                    'centroid_hz': int((P * f).sum() / tot), 'rms': int(r[i]), 'loud_x': round(float(r[i] / base[i]), 1)})
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('paths', nargs='+')
    ap.add_argument('--top', type=int, default=20); ap.add_argument('--min-share', type=float, default=0.12)
    ap.add_argument('--json'); a = ap.parse_args(); allo = []
    for p in a.paths:
        bag = os.path.join(p, 'bag') if os.path.isdir(os.path.join(p, 'bag')) else p
        name = os.path.basename(os.path.normpath(p if p != bag else os.path.dirname(bag)))
        if not os.path.exists(os.path.join(bag, 'metadata.yaml')):
            print(f'{name}: skipped (no metadata.yaml: still recording, or crashed; repair with ros2 bag reindex)'); continue
        t0, x = load_audio(bag)
        if x is None: print(f'{name}: no /go2/audio'); continue
        o = onsets(t0, x)
        for e in o: e['session'] = name
        allo += o; print(f'{name}: {len(x) / SR:.0f} s audio, {len(o)} onsets, '
                         f'{sum(e["share_3_12k"] >= a.min_share for e in o)} bright (>= {a.min_share:.0%} in 3-12 kHz)')
    allo.sort(key=lambda e: -e['share_3_12k'])
    print(f'\nbrightest {min(a.top, len(allo))} of {len(allo)} onsets:')
    for j, e in enumerate(allo[:a.top]):
        print(f"{j + 1:3d}  {e['session']}  {e['clock']}  3-12 kHz {e['share_3_12k']:5.1%}  centroid {e['centroid_hz']:5d} Hz  rms {e['rms']}")
    if a.json: json.dump(allo, open(a.json, 'w'), indent=1)

if __name__ == '__main__':
    main()
