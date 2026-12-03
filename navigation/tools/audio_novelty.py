#!/usr/bin/env python3
"""Collision finder for the Go2 mic: learn what NORMAL sounds are for each kind of motion; flag what does not fit.

Why not a "hit" classifier: collisions sound very different from each other (material, speed, angle, which part of
the dog), and we have few confirmed ones (Oliver's 12-02 18:28 tour: 14 hand-marked hits). Normal sounds (footsteps,
turns, stuck-foot lunges, lie/stand) are plentiful and come with free labels from the dog's own motion data. So:

1. Onsets: audio_hits.onsets (5 ms RMS >= 2.5x the previous 1 s median, >= 600), on all recordings with audio.
2. Sound features per onset (high-passed at 150 Hz by using mel bands 150 Hz-20 kHz):
   log-mel of 0-40 ms minus the 100 ms before (what is new), log-mel 40-120 ms minus 0-40 ms (how it decays),
   loudness jump, spectral flatness, centroid, 3-12 kHz share.
3. Motion context at the onset, from /go2_states, /imu, /go2/cmd_log: still, walk, turn, lunge (sharp speed change),
   lie/stand (body height moving).
4. Per context: PCA + Gaussian mixture over the sound features of the training recordings. Score = how unlikely
   the sound is for what the dog was doing (negative log-likelihood, as a percentile within that context).
Training recordings may contain a few unknown collisions; with thousands of steps they barely move the model.

Usage:
  audio_novelty.py train  --ds DIR --out model.pkl [--exclude auto_20261202_182832]
  audio_novelty.py score  --ds DIR --model model.pkl --session NAME [--labels collision_labels.json] [--top 30]
  audio_novelty.py cv     --ds DIR --session NAME --labels collision_labels.json [--cache DIR]   (honest test)
DIR holds <session>.npz (t0, x int16 48 kHz, imu, state) and <session>_cmd.json, as made by extract_audio_ds.py.
"""
import argparse, glob, json, os, pickle, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_hits import onsets, SR

NF = 1024; NMEL = 32
CTX = ['still', 'walk', 'turn', 'lunge', 'liestand']


def mel_fb():
    f = np.fft.rfftfreq(NF, 1 / SR); m = lambda h: 2595 * np.log10(1 + h / 700); im = lambda v: 700 * (10 ** (v / 2595) - 1)
    edges = im(np.linspace(m(150), m(20000), NMEL + 2)); fb = np.zeros((NMEL, len(f)))
    for i in range(NMEL):
        a, c, b = edges[i:i + 3]
        fb[i] = np.clip(np.minimum((f - a) / (c - a), (b - f) / (b - c)), 0, None)
        if fb[i].sum() == 0: fb[i, np.argmin(abs(f - c))] = 1
    return fb / fb.sum(1, keepdims=True), f
FB, FREQ = mel_fb()


def spec(seg):
    """mean power spectrum over 1024-sample hann frames hopping 256 (a short segment is zero-padded)."""
    if len(seg) < NF: seg = np.pad(seg, (0, NF - len(seg)))
    fr = np.lib.stride_tricks.sliding_window_view(seg, NF)[::256]
    return (np.abs(np.fft.rfft(fr * np.hanning(NF), axis=1)) ** 2).mean(0) + 1e-6


def sound_features(x, k):
    pre = spec(x[max(0, k - 4800):k]); a = spec(x[k:k + 1920]); b = spec(x[k + 1920:k + 5760])
    mp, ma, mb = (np.log(FB @ s) for s in (pre, a, b))
    hp = FREQ >= 150
    flat = np.exp(np.mean(np.log(a[hp]))) / np.mean(a[hp])
    cen = (a[hp] * FREQ[hp]).sum() / a[hp].sum()
    share = a[(FREQ >= 3000) & (FREQ < 12000)].sum() / a[hp].sum()
    jump = np.log(a[hp].sum() / pre[hp].sum())
    return np.concatenate([ma - mp, mb - ma, [jump, np.log(flat), np.log(cen), share]])


def load(ds, name):
    d = np.load(f'{ds}/{name}.npz'); cmd = json.load(open(f'{ds}/{name}_cmd.json'))
    return float(d['t0']), d['x'].astype(np.float32), d['imu'], d['state'], cmd


def context(t, st, imu, cmd, acts):
    """motion context at time t. state cols: t, body_height, vx, vy, wz, mode, gait, foot_pos(12), foot_speed(12)."""
    T = st[:, 0]
    if not len(T) or t < T[0] - 1 or t > T[-1] + 1: return None
    i = np.clip(np.searchsorted(T, t), 1, len(T) - 1)
    h = st[(T >= t - 0.35) & (T <= t + 0.35), 1]
    dh = float(h.max() - h.min()) if len(h) else 0.0
    sp = float(np.hypot(*st[i, 2:4]))
    G = imu[:, 0]; g = imu[(G >= t - 0.15) & (G <= t + 0.15), 6]          # yaw rate from the IMU gyro
    wz = float(np.abs(g).max()) if len(g) else 0.0
    def vmean(a, b):
        m = (T >= a) & (T < b); return st[m, 2:4].mean(0) if m.any() else np.zeros(2)
    dv = float(np.hypot(*(vmean(t, t + 0.25) - vmean(t - 0.3, t - 0.05))) / 0.3)  # speed change, m/s^2, smoothed
    near_act = any(0 <= t - a < 3.5 for a in acts)
    rec = [c for c in cmd if c.get('kind') == 'move' and t - 0.6 <= c['t'] <= t]
    cv = (rec[-1].get('sent') or [0, 0, 0]) if rec else [0, 0, 0]
    # lie/stand = within 3.5 s after a lie/stand action, or body low. NOT body-height wobble alone: a collision
    # itself shakes the body, and calling that 'liestand' hid real hits among lie/stand thumps.
    if st[i, 1] < 0.25 or near_act: c = 'liestand'
    elif dv > 0.9: c = 'lunge'
    elif sp < 0.06 and wz < 0.15 and not rec: c = 'still'
    elif wz > 0.35 and sp < 0.25: c = 'turn'
    else: c = 'walk'
    fs = 0.0
    return c, [sp, wz, dv, dh, fs, *cv]


def session_rows(ds, name):
    t0, x, imu, st, cmd = load(ds, name)
    acts = [c['t'] for c in cmd if c.get('kind') == 'action']
    out = []
    for o in onsets(t0, x):
        k = int(round((o['t'] - t0) * SR))
        if k < 4800 or k + 5760 > len(x): continue
        cx = context(o['t'], st, imu, cmd, acts)
        if cx is None: continue
        out.append({'t': o['t'], 'clock': o['clock'], 'rms': o['rms'], 'share': o['share_3_12k'], 'ctx': cx[0],
                    'mot': cx[1], 'f': sound_features(x, k)})
    return out


def fit(rows, npca=16, k=6, verbose=True):
    from sklearn.decomposition import PCA
    from sklearn.mixture import GaussianMixture
    from sklearn.preprocessing import StandardScaler
    F = np.array([r['f'] for r in rows]); C = np.array([r['ctx'] for r in rows])
    sc = StandardScaler().fit(F); Z = sc.transform(F)
    pca = PCA(n_components=npca, random_state=0).fit(Z); P = pca.transform(Z)
    M = {}
    for c in CTX + ['all']:
        sel = P if c == 'all' else P[C == c]
        if len(sel) < 40: verbose and print('context', c, 'too few', len(sel)); continue
        g = GaussianMixture(n_components=min(k, max(1, len(sel) // 60)), covariance_type='full', reg_covar=1e-3,
                            random_state=0, n_init=3).fit(sel)
        nll = -g.score_samples(sel); M[c] = {'gmm': g, 'ref': np.sort(nll), 'n': len(sel)}
        verbose and print('context', c, 'n', len(sel), 'components', g.n_components)
    return {'scaler': sc, 'pca': pca, 'models': M, 'trained_on': len(rows)}


def train(a):
    rows = []
    for p in sorted(glob.glob(f'{a.ds}/*.npz')):
        name = os.path.basename(p)[:-4]
        if name in a.exclude: continue
        r = session_rows(a.ds, name); rows += r; print(name, len(r), flush=True)
    model = fit(rows, a.pca, a.k)
    model.update(excluded=a.exclude, built=time.strftime('%Y-%m-%d %H:%M')); pickle.dump(model, open(a.out, 'wb'))
    print('saved', a.out, len(rows), 'onsets')


def score_rows(model, rows):
    P = model['pca'].transform(model['scaler'].transform(np.array([r['f'] for r in rows])))
    for r, p in zip(rows, P):
        m = model['models'].get(r['ctx']) or model['models']['all']; g = model['models']['all']
        nll = -m['gmm'].score_samples(p[None])[0]; nlg = -g['gmm'].score_samples(p[None])[0]
        r['pct_ctx'] = float(np.searchsorted(m['ref'], nll) / len(m['ref']))
        r['pct_all'] = float(np.searchsorted(g['ref'], nlg) / len(g['ref']))
        z = lambda v, ref: (v - ref[len(ref) // 2]) / max(1e-6, ref[int(len(ref) * 0.99)] - ref[len(ref) // 2])
        r['z_ctx'] = float(z(nll, m['ref'])); r['z_all'] = float(z(nlg, g['ref']))   # 0 = typical, 1 = 99th pct
        r['nll'] = float(nll); r['score'] = max(r['z_ctx'], r['z_all'])
    return rows


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    return float(((pos[:, None] > neg[None]).sum() + 0.5 * (pos[:, None] == neg[None]).sum()) / (len(pos) * len(neg)))


def score(a):
    model = pickle.load(open(a.model, 'rb'))
    rows = score_rows(model, session_rows(a.ds, a.session))
    if a.labels:
        L = json.load(open(a.labels)); hits = [(h['t'], h['kind']) for v in L.values() for h in (v.get('hits') or [])]
        T = np.array([r['t'] for r in rows])
        for t, kind in hits:
            j = int(np.argmin(abs(T - t)))
            if abs(T[j] - t) < 0.15: rows[j]['label'] = kind
        pos = [r for r in rows if r.get('label') == 'hit']; neg = [r for r in rows if not r.get('label')]
        print(f'{a.session}: {len(rows)} onsets, {len(pos)} marked hits matched, {len(neg)} other')
        for key, nm in (('rms', 'loudness'), ('share', '3-12 kHz share'), ('pct_all', 'novelty (one model)'),
                        ('pct_ctx', 'novelty given motion'), ('score', 'novelty (max of both)')):
            ps = [r[key] for r in pos]; ns = [r[key] for r in neg]
            rk = sorted(ps + ns, reverse=True); ranks = sorted(rk.index(p) + 1 for p in ps)
            print(f'  {nm:24s} AUC {auc(ps, ns):.3f}  hit ranks {ranks}')
    rows.sort(key=lambda r: -r['score'])
    print(f'\ntop {a.top} by novelty:')
    for r in rows[:a.top]:
        print(f"  {r['clock']}  score {r['score']:5.2f} (ctx {r['ctx']:8s} {r['z_ctx']:5.2f}, all {r['z_all']:5.2f})  rms {r['rms']:5d}  share {r['share']:.3f}  {r.get('label', '')}")
    if a.json:
        json.dump([{k: v for k, v in r.items() if k != 'f'} for r in rows], open(a.json, 'w'), indent=0, default=float)


def cached_rows(ds, name, cache):
    if not cache: return session_rows(ds, name)
    os.makedirs(cache, exist_ok=True); f = f'{cache}/{name}.pkl'
    if os.path.exists(f) and os.path.getmtime(f) > max(os.path.getmtime(__file__), os.path.getmtime(f'{ds}/{name}.npz')):
        return pickle.load(open(f, 'rb'))
    r = session_rows(ds, name); pickle.dump(r, open(f, 'wb')); return r


def label_rows(rows, labels):
    L = json.load(open(labels)); T = np.array([r['t'] for r in rows])
    for v in L.values():
        for h in v.get('hits') or []:
            j = int(np.argmin(abs(T - h['t'])))
            if abs(T[j] - h['t']) < 0.15: rows[j]['label'] = h['kind']
    marks = [h['t'] for v in L.values() for h in (v.get('hits') or [])]
    for r in rows: r['near_mark'] = any(abs(r['t'] - m) < 1.0 for m in marks)
    return rows


def report(rows, title):
    pos = [r for r in rows if r.get('label') == 'hit']; neg = [r for r in rows if not r.get('label')]
    print(f'{title}: {len(rows)} onsets, {len(pos)} marked hits, {len(neg)} other')
    for key, nm in (('rms', 'loudness'), ('share', '3-12 kHz share'), ('z_all', 'novelty (one model)'),
                    ('z_ctx', 'novelty given motion'), ('score', 'novelty (max of both)')):
        ps = [r[key] for r in pos]; ns = [r[key] for r in neg]
        rk = sorted(ps + ns, reverse=True); ranks = sorted(rk.index(p) + 1 for p in ps)
        print(f'  {nm:24s} AUC {auc(ps, ns):.3f}  hit ranks {ranks}')


def cv(a):
    """Train on all other sessions + the labelled session minus one time block (marked moments +-1 s left out);
    score that block. Repeat for every block, so no sound is scored by a model that saw it."""
    others = [os.path.basename(p)[:-4] for p in sorted(glob.glob(f'{a.ds}/*.npz')) if a.session not in p]
    base = [r for n in others for r in cached_rows(a.ds, n, a.cache)]
    rows = label_rows(cached_rows(a.ds, a.session, a.cache), a.labels)
    T = np.array([r['t'] for r in rows]); edges = np.linspace(T.min(), T.max() + 1e-3, a.folds + 1)
    out = []
    for i in range(a.folds):
        test = [r for r in rows if edges[i] <= r['t'] < edges[i + 1]]
        tr = base + [r for r in rows if not (edges[i] <= r['t'] < edges[i + 1]) and not r['near_mark']]
        out += score_rows(fit(tr, a.pca, a.k, verbose=False), test)
    report(out, f'{a.session} {a.folds}-fold by time (+{len(base)} onsets from {len(others)} other sessions)')
    base_only = score_rows(fit(base, a.pca, a.k, verbose=False), [dict(r) for r in rows])
    report(base_only, f'{a.session} scored by a model of the other sessions only')
    if a.json:
        json.dump([{k: v for k, v in r.items() if k != 'f'} for r in sorted(out, key=lambda r: -r['score'])],
                  open(a.json, 'w'), indent=0, default=float)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    t = sp.add_parser('train'); t.add_argument('--ds', required=True); t.add_argument('--out', required=True)
    t.add_argument('--exclude', nargs='*', default=[]); t.add_argument('--pca', type=int, default=16); t.add_argument('--k', type=int, default=6)
    s = sp.add_parser('score'); s.add_argument('--ds', required=True); s.add_argument('--model', required=True)
    s.add_argument('--session', required=True); s.add_argument('--labels'); s.add_argument('--top', type=int, default=30); s.add_argument('--json')
    c = sp.add_parser('cv'); c.add_argument('--ds', required=True); c.add_argument('--session', required=True)
    c.add_argument('--labels', required=True); c.add_argument('--folds', type=int, default=5); c.add_argument('--cache')
    c.add_argument('--pca', type=int, default=16); c.add_argument('--k', type=int, default=6); c.add_argument('--json')
    a = ap.parse_args(); {'train': train, 'score': score, 'cv': cv}[a.cmd](a)
