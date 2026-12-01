"""Auditor's own leader count (no executor code, no pmlab import). Recomputes the 40 tags (ranks 434-473 of the
sha1 order), and for every BTC 5m window of those hours the leading side at T=(a),(b),(c) per protocol.md."""
import datetime as dt, hashlib, math, json, sys
import numpy as np

ROOT = '/home/user/polymarket-lab/'
d0 = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc)
tags = [(d0 + dt.timedelta(hours=i)).strftime('%Y-%m-%dT%H') for i in range(105 * 24)]
order = sorted(tags, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
sample = order[433:473]
assert len(sample) == 40

a = np.load(ROOT + 'data/leads_archive_replay/lead1/btc1s.npz'); b = np.load(ROOT + 'data/leads_archive_replay/lead1/btc1s_1130.npz')
ts = np.concatenate([a['t'], b['t']]); px = np.concatenate([a['p'], b['p']])
o = np.argsort(ts); ts, px = ts[o], px[o]
tmin = int(ts[0]); n = int(ts[-1]) - tmin + 1
dense = np.full(n, np.nan); dense[ts - tmin] = px
# forward fill up to 120 s (px.py semantics)
idx = np.where(~np.isnan(dense), np.arange(n), 0); np.maximum.accumulate(idx, out=idx)
gap = np.arange(n) - idx; P = dense[idx]; P[gap > 120] = np.nan

def close(s):
    i = int(s) - tmin
    return P[i] if 0 <= i < n else np.nan

def mean_closes(lo, hi):  # seconds (lo, hi]
    i, j = int(lo) - tmin + 1, int(hi) - tmin + 1
    if i < 0 or j > n or j <= i: return np.nan
    seg = P[i:j]; ok = ~np.isnan(seg)
    return np.nan if ok.sum() == 0 else seg[ok].mean()

def twap(t_end, L=60):
    i, j = int(t_end) - L - tmin + 1, int(t_end) - tmin + 1
    if i < 0 or j > n: return np.nan
    seg = P[i:j]; ok = ~np.isnan(seg)
    return np.nan if ok.sum() < 0.8 * L else seg[ok].mean()

def sigma(t, L=900):
    j = int(t) - tmin
    if j - L < 0 or j >= n: return np.nan
    seg = P[j - L:j + 1]
    lr = np.diff(np.log(seg)); lr[~np.isfinite(lr)] = 0.0
    return math.sqrt(max((lr * lr).sum() / L, 1e-18))

def leader(t0, T, margin=5.0, zmin=3.0):
    t1 = t0 + 300
    s_star = math.floor(T - 1.15)
    K = twap(t0)
    S = close(s_star)
    if s_star >= t1:
        E = twap(t1); z = 8.0 if E >= K else -8.0
    else:
        sig = sigma(s_star)
        if not (K == K and S == S and sig == sig): return 'nan', np.nan, np.nan
        sig *= 1.3; ta = t1 - 60
        if s_star <= ta:
            E = S; var = (sig * S) ** 2 * ((ta - s_star) + 20.0)
        else:
            e, r = s_star - ta, t1 - s_star
            sf = mean_closes(ta, s_star)
            if sf != sf: sf = S
            E = (e / 60) * sf + (r / 60) * S
            var = ((r / 60) * sig * S) ** 2 * (r / 3.0)
        z = (E - K) / math.sqrt(max(var, 1e-12))
    if not (E == E and K == K): return 'nan', np.nan, np.nan
    G = (E - K) / K * 1e4
    if G >= margin and z >= zmin: return 'Up', G, z
    if G <= -margin and z <= -zmin: return 'Down', G, z
    return 'close', G, z

if __name__ == '__main__':
    rows = []
    for tag in sample:
        h = int(dt.datetime.strptime(tag, '%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc).timestamp())
        for k in range(12):
            t0 = h + 300 * k
            for lab, off in (('a', -30.0), ('b', -10.0), ('c', 2.0)):
                L, G, z = leader(t0, t0 + 300 + off)
                rows.append(dict(tag=tag, t0=t0, T=lab, lead=L, G=G, z=z))
    json.dump(rows, open(sys.argv[1], 'w'))
    import collections
    c = collections.Counter((r['T'], r['lead'] in ('Up', 'Down')) for r in rows if r['tag'] != '2026-11-30T20')
    print('sample', sample[0], sample[-1]); print(c)
    c2 = collections.Counter((r['T'], r['lead']) for r in rows if r['tag'] == '2026-11-30T20'); print('11-30T20', c2)
