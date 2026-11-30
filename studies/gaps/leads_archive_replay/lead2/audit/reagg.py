# Re-aggregate the author's tickets table with own code and re-apply the protocol's lead-2 decision rule.
import csv, sys, math, random, datetime as dt, collections, json
R = list(csv.DictReader(open(sys.argv[1])))
def ratio_cluster(rows):  # own implementation: ratio of sums, linearised cluster se, n/(n-1)
    C = collections.defaultdict(lambda: [0.0, 0])
    for r in rows: C[r['event_id']][0] += r['res']; C[r['event_id']][1] += 1
    n = len(C); N = sum(v[1] for v in C.values()); S = sum(v[0] for v in C.values())
    est = S / N
    v = sum((a - est * b) ** 2 for a, b in C.values()) * n / (n - 1) / N ** 2
    se = math.sqrt(v); return est, se, est - 1.2816 * se, est / se, n
print("rows", len(R), collections.Counter((r['grid'], r['status']) for r in R))
T = [r for r in R if r['grid'] == '0' and r['status'] == 'filled']
bad = 0; feebad = 0
for r in T:
    sh, cost, fee, avg = float(r['shares']), float(r['cost']), float(r['fee']), float(r['avg'])
    if r['no_won'] == '': r['res'] = None; continue
    r['res'] = sh * float(r['no_won']) - cost
    if abs(r['res'] - float(r['result'])) > 1e-3: bad += 1
    if abs(sh * avg - 10) > 0.02 and sh * avg < 9.98: pass
    # fee check valid for single-level fills
    if abs(0.01 * avg * (1 - avg) * sh - fee) > 0.002: feebad += 1
    if abs(sh * avg + fee - cost) > 0.002: bad += 1
print("filled", len(T), "result/cost mismatches", bad, "fee mismatches (single-level approx)", feebad)
T = [r for r in T if r['res'] is not None]
T.sort(key=lambda r: (int(r['t_d']), r['cid']))
print("filled with 0/1 outcome", len(T))
d0 = dt.date(2026, 8, 18)
def day(r): return (dt.datetime.fromtimestamp(int(r['t_d']) / 1000, dt.timezone.utc).date() - d0).days + 1
cp = T[:210]
print("checkpoint 210: mean %.4f last t_d %s events %d days %d losing %d total %.2f" % (
    sum(r['res'] for r in cp) / 210, cp[-1]['poll_time'], len({r['event_id'] for r in cp}), day(cp[-1]),
    sum(r['res'] < 0 for r in cp), sum(r['res'] for r in cp)))
print("verdict sample ratio_cluster est se lo90 t nclus:", ["%.4f" % x for x in ratio_cluster(cp)])
# tie sensitivity: ties at the 210 boundary
tb = int(cp[-1]['t_d']); tied = [r for r in T if int(r['t_d']) == tb]; before = [r for r in T if int(r['t_d']) < tb]
print("tickets before boundary poll", len(before), "tied at boundary poll", len(tied))
ms = []
for s in range(2000):
    random.seed(s); tt = tied[:]; random.shuffle(tt); x = (before + tt)[:210]; ms.append(sum(r['res'] for r in x) / 210)
print("checkpoint mean over random tie orders: min %.3f max %.3f" % (min(ms), max(ms)))
# volume conditions reached when (whole archive, no stop)
ev = set(); hit = None
for i, r in enumerate(T):
    ev.add(r['event_id'])
    if i + 1 >= 420 and len(ev) >= 100 and day(r) >= 42: hit = i; break
if hit is not None:
    vs = T[:hit + 1]
    print("volume reached at ticket", hit + 1, vs[-1]['poll_time'], "events", len(ev), "day", day(vs[-1]),
          "rc", ["%.4f" % x for x in ratio_cluster(vs)])
print("whole archive", len(T), "rc", ["%.4f" % x for x in ratio_cluster(T)], "total %.2f" % sum(r['res'] for r in T),
      "losing", sum(r['res'] < 0 for r in T), "days", day(T[-1]))
print("first 60 days tickets", sum(day(r) <= 60 for r in T))
# spread split, first-poll split
def grp(name, f):
    G = collections.defaultdict(list)
    for r in T: G[f(r)].append(r)
    for k in sorted(G):
        g = G[k]; print(name, k, len(g), "mean %.3f" % (sum(r['res'] for r in g) / len(g)), "Nowon %.3f" % (sum(float(r['no_won']) for r in g) / len(g)))
def spr(r):
    if r['rep_bk'] == '' or r['rep_bb'] == '': return 'd_onesided'
    s = float(r['rep_bk']) - float(r['rep_bb']); return 'a<=0.05' if s <= 0.05 + 1e-9 else ('b<=0.20' if s <= 0.20 + 1e-9 else 'c>0.20')
grp('spread', spr)
grp('firstpoll', lambda r: float(r['mins_before_start']) >= 359.99)
grp('month', lambda r: r['poll_time'][:7])
# fill rate vs outcome
D = [r for r in R if r['grid'] == '0' and r['status'] in ('filled', 'missed', 'below_min')]
print("decisions grid0", len(D), collections.Counter((r['status'], r['no_won']) for r in D))
# best/worst event leave-out
E = collections.defaultdict(float)
for r in cp: E[r['event_id']] += r['res']
top = sorted(E, key=lambda k: -E[k])[:3]
x = [r for r in cp if r['event_id'] not in top]; print("cp without 3 best events", len(x), "%.3f" % (sum(r['res'] for r in x) / len(x)))
