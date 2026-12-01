"""Compare auditor's leaders (leaders.json) with the executor's per-window records (read as data only)."""
import json, glob, collections, sys, math
A = '/home/user/polymarket-lab/studies/gaps/round3/r01_btc5m_late_bid/audit/'
mine = {(r['t0'], r['T']): r for r in json.load(open(A + 'leaders.json'))}
c = collections.Counter(); bad = []; stat = collections.Counter(); maxdg = 0
for f in sorted(glob.glob('/home/user/polymarket-lab/data/r01_btc5m_late_bid/dec/*.json')):
    d = json.load(open(f))
    for w in d['windows']:
        for T in 'abc':
            m = mine[(w['t0'], T)]
            stat[(T, w['stat'][T])] += 1
            G, z = (w.get('G') or {}).get(T), (w.get('z') or {}).get(T)
            mylead = m['lead'] if m['lead'] in ('Up', 'Down') else None
            if G is None or z is None:
                c[(T, 'exec_noGz')] += 1; continue
            el = 'Up' if (G >= 5 and z >= 3) else ('Down' if (G <= -5 and z <= -3) else None)
            if m['G'] == m['G']: maxdg = max(maxdg, abs(m['G'] - G))
            if el == mylead: c[(T, 'same')] += 1
            else: c[(T, 'diff')] += 1; bad.append((w['slug'], T, G, z, m['G'], m['z']))
            if w['stat'][T] == 'pass_1_4' and mylead is None: bad.append(('PASS_BUT_MY_CLOSE', w['slug'], T))
print(c); print('max |dG| bp', maxdg); print(sorted(stat.items())); print(bad[:20])
n_b_pass = stat[('b', 'pass_1_4')]
print('exec pass_1_4 at b:', n_b_pass)
