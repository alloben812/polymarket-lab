"""Auditor's cell totals from the executor's per-order records (data only): placement filter, outcome join via
markets.jsonl `op` (gamma outcomePrices), totals, D1, top-market share, bootstrap over the 468 windows."""
import json, glob, collections, random
import numpy as np
D = '/home/user/polymarket-lab/data/r01_btc5m_late_bid/dec/'
mk = {}
for l in open('/home/user/polymarket-lab/data/leads_archive_replay/lead1/markets.jsonl'):
    r = json.loads(l)
    if r.get('slug'): mk[r['slug']] = r
placed = collections.Counter(); filled = collections.Counter(); lose = collections.Counter(); per = collections.defaultdict(dict)
windows = []
for f in sorted(glob.glob(D + '*.json')):
    d = json.load(open(f)); wst = {w['t0']: w for w in d['windows']}
    windows += [w['slug'] for w in d['windows']]
    for o in d['orders']:
        if o.get('margin') != 5.0: continue
        if wst[o['t0']]['stat'][o['Tlab']] != 'pass_1_4': continue
        if o['price'] != 0.99 and not o.get('tick_ok'): continue
        if o.get('crossed') or o.get('edge'): continue
        c = (o['Tlab'], o['price'], o['usd']); placed[c] += 1
        sh = sum(x[1] for x in o.get('fills', []))
        if sh > 0:
            r = mk[o['slug']]; op = [float(x) for x in r['op']]
            assert sorted(op) == [0.0, 1.0]
            win = r['outcomes'][op.index(1.0)]
            res = sh * (1 - o['price']) if win == o['side'] else -sh * o['price']
            filled[c] += 1; lose[c] += win != o['side']; per[c][o['slug']] = res
print('windows', len(windows), len(set(windows)))
rng = np.random.default_rng(7)
for c in sorted(placed):
    tot = sum(per[c].values()); D1 = tot / (39 / 24)
    vals = np.array([per[c].get(s, 0.0) for s in windows])
    idx = rng.integers(0, len(vals), size=(2000, len(vals)))
    bs = vals[idx].sum(1) / (39 / 24)
    killed = D1 < 1.0 or tot <= 0 or (c[0] == 'c' and lose[c] > 0)
    top1 = max(abs(v) for v in per[c].values()) / sum(abs(v) for v in per[c].values()) if per[c] else None
    print(c, 'placed', placed[c], 'filled', filled[c], 'losing', lose[c], 'total', round(tot, 4), 'D1', round(D1, 4),
          'p5/p95 %.4f/%.4f' % (np.percentile(bs, 5), np.percentile(bs, 95)), 'killed', killed, 'top1', top1)
