"""Independent auditor's account simulator for addendum 1 (does not import add1_sim.py).
usage: python3 -I b1_acc.py <budget> <P|O> <full|partial> <rule: main|add> <period> [flags]
flags (comma list): minsz (a side with less than the minimum size left earns nothing), ownC (share ignores our size:
s at min size, not rescaled by m), adv (audit pick-off at settlement, once per market-day, full quote size, no reward
that minute), thin (comp_med<10 not eligible)."""
import sys, json, csv, collections, datetime as dt
import numpy as np, pandas as pd, pyarrow.parquet as pq
A = "/home/user/polymarket-lab/data/rewards_yield_map"; O = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
BUD = float(sys.argv[1]); MODEL = sys.argv[2]; FILL = sys.argv[3]; RULE = sys.argv[4]; PER = sys.argv[5]
FL = set(sys.argv[6].split(",")) if len(sys.argv) > 6 and sys.argv[6] else set()
DAYS = ["2026-11-28", "2026-11-29"] if PER == "report" else ["2026-11-26", "2026-11-27"]
cands = json.load(open(A + "/candidates.json")); C = sorted(cands); gam = json.load(open(A + "/gamma.json"))
U = {(int(r["ci"]), r["date"]): r for r in csv.DictReader(open(O + "/universe_market_days.csv"))}
FAM = {int(r["ci"]): r["fam"] for r in U.values()}
fs = collections.defaultdict(float)
for (ci, d), r in U.items():
    if d in ("2026-11-26", "2026-11-27"):
        fs[r["fam"]] += float(r["net__halfP"])
EXCL = {f for f, x in fs.items() if x < 0}
cols = ["ci", "minute", "R", "msz", "valid_q", "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh", "sh0_h",
        "minbid0", "minbid1", "maxask0", "maxask1", "bb", "ba"]
parts = []
for d in DAYS:
    for j in range(3):
        t = pq.read_table(f"{A}/build/min_{d}.s{j}.parquet", columns=cols).to_pandas()
        t = t[~t.ci.map(lambda c: FAM.get(c, "unknown")).isin(EXCL)]
        parts.append(t)
T = pd.concat(parts, ignore_index=True); del parts
MB = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp() // 60)
M0 = int(dt.datetime.strptime(DAYS[0], "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() // 60)
T["di"] = (T.minute.values - M0) // 1440
if "thin" in FL:
    keep = np.array([float(U[(c, DAYS[k])]["comp_med"] or "nan") >= 10 for c, k in zip(T.ci.values, T.di.values)])
    T = T[keep]
T = T.sort_values(["minute", "ci"]).reset_index(drop=True)
a = {c: T[c].values for c in T.columns}
mins = a["minute"]; bounds = np.searchsorted(mins, np.arange(M0, M0 + 2 * 1440 + 1))
# prints -> (ci, half) where half k covers minute (k//2), half k%2, by ts in ((k)*30s, (k+1)*30s] relative to MB minute start
PR = collections.defaultdict(list)
for d in DAYS:
    for j in range(3):
        p = pq.read_table(f"{A}/build/prints_{d}.s{j}.parquet").to_pandas()
        h = np.ceil((p.ts.values - MB * 60000) / 30000.0).astype(np.int64) - 1
        for c, hh, px, sz, bs in zip(p.ci.values.tolist(), h.tolist(), p.ypx.values.tolist(), p["size"].values.tolist(), p.bidside.values.tolist()):
            PR[(c, hh)].append((px, sz, bs))
# final values (settlement else end mark), as audit a8
FV = {}
for j in range(3):
    cis = np.load(f"{A}/build/cis.s{j}.npy"); mid = np.load(f"{A}/build/mid_2026-11-30.s{j}.npy"); prev = np.load(f"{A}/build/mid_2026-11-29.s{j}.npy")
    for li, ci in enumerate(cis):
        row = np.concatenate([prev[li], mid[li][:300]]); ok = np.flatnonzero(~np.isnan(row))
        if len(ok):
            FV[int(ci)] = float(row[ok[-1]])
for ci, cid in enumerate(C):
    g = gam.get(cid)
    if g and g.get("closed"):
        try:
            op = json.loads(g["outcomePrices"])
        except Exception:
            op = None
        if op in (["1", "0"], ["0", "1"]):
            f0 = float(op[0])
            tk = g.get("clobTokenIds"); tk = json.loads(tk) if isinstance(tk, str) else tk
            if tk and tk[0] != cands[cid]["tokens"][0]:
                f0 = 1 - f0
            FV[ci] = f0
closed = {}
for ci, cid in enumerate(C):
    ct = (gam.get(cid) or {}).get("closedTime")
    if ct:
        try:
            closed[ci] = pd.Timestamp(ct.replace(" ", "T").replace("+00", "+00:00") if ct.endswith("+00") else ct).timestamp() / 60
        except Exception:
            pass


def shm(s, m):
    if s <= 0 or m <= 0:
        return 0.0
    if s >= 1 or "ownC" in FL:
        return min(s, 1.0)
    return m * s / (m * s + 1 - s)


def choose_m(R, s, msz):
    if RULE == "main":
        return 1
    mmax = int(np.floor(0.2 * BUD / msz + 1e-9))
    for m in range(1, mmax + 1):
        if R * shm(s, m) >= 2.0 - 1e-12:
            return m
    return 0


P = MODEL == "P"
held, stash, locked = {}, {}, {}   # held: ci -> [net_yes_minus_no(signed qty), cost_of_unpaired, m]
inc = collections.defaultdict(float); quoted = set(); fills = []; adv_used = set(); used_hist = []; mlog = {}
pairs = 0.0; overfill = 0; shares = []


def qual(px, thr, bid):
    return (px <= thr if not P else px < thr) if bid else (px >= thr if not P else px > thr)


def avail(ci, hh, thr, bid):
    return sum(sz for px, sz, bs in PR.get((ci, hh), ()) if bs == bid and qual(px, thr, bid))


def fill(st, side, price, z, ci, m):
    global pairs
    fills.append((ci, m, side, price, z))
    sgn = 1 if side == 0 else -1
    q = st[0]
    if q == 0 or (q > 0) == (sgn > 0):
        st[0] += sgn * z; st[1] += z * price
    else:
        k = min(z, abs(q)); pairs += k
        st[1] -= st[1] * k / abs(q); st[0] += sgn * k
        if z > k:
            st[0] = sgn * (z - k); st[1] = (z - k) * price
        if abs(st[0]) < 1e-9:
            st[0] = 0.0; st[1] = 0.0


for m in range(M0, M0 + 2 * 1440):
    lo, hi = bounds[m - M0], bounds[m - M0 + 1]
    rows = {int(a["ci"][i]): i for i in range(lo, hi)}
    for ci in [c for c, (cost, rel) in locked.items() if rel is not None and rel <= m]:
        locked.pop(ci); stash.pop(ci, None)
    for ci in list(held):
        if ci not in rows:
            st = held.pop(ci)
            if st[0] != 0:
                stash[ci] = st; locked[ci] = (st[1], closed.get(ci))
    used = sum(held[c][2] * a["msz"][rows[c]] for c in held) + sum(x[0] for x in locked.values())
    free = BUD - used
    cand = []
    for ci, i in rows.items():
        if ci in held:
            continue
        if ci in stash:
            cand.append((1e18, ci, stash[ci][2]))
        elif a["valid_q"][i] and a["in_bothh"][i]:
            mm = choose_m(a["R"][i], a["sh0_h"][i], a["msz"][i])
            if mm > 0:
                est = a["R"][i] * shm(a["sh0_h"][i], mm) / max(mm * a["msz"][i], 1.0)
                if est > 0:
                    cand.append((est, ci, mm))
    cand.sort(key=lambda x: (-x[0], x[1]))
    for sc, ci, mm in cand:
        need = mm * float(a["msz"][rows[ci]])
        if ci in stash:
            lk = locked.get(ci, (0.0, None))[0]
            if need <= free + lk + 1e-9:
                locked.pop(ci, None); held[ci] = stash.pop(ci); free += lk - need
        elif need <= free + 1e-9:
            held[ci] = [0.0, 0.0, mm]; free -= need; mlog.setdefault((ci, DAYS[(m - M0) // 1440]), mm)
    used_hist.append(BUD - free)
    hb = 2 * (m - MB)
    d = DAYS[(m - M0) // 1440]
    for ci, st in held.items():
        i = rows[ci]
        if not a["valid_q"][i]:
            continue
        msz = float(a["msz"][i]); S = st[2] * msz; q = st[0]
        if q == 0:
            if not a["in_bothh"][i]:
                continue
            rb, ra = S, S
        elif q > 0:
            if not a["in_askh"][i]:
                continue
            rb, ra = 0.0, min(S, q)
        else:
            if not a["in_bidh"][i]:
                continue
            rb, ra = min(S, -q), 0.0
        qb, qa = float(a["qbh"][i]), float(a["qah"][i]); pb, pn = qb / 1000, (1000 - qa) / 1000
        quoted.add((ci, d))
        if "adv" in FL and q == 0 and (ci, d) not in adv_used and ci in FV:
            fy = FV[ci]; side = 0 if (pb - fy) >= (pn - (1 - fy)) else 1
            fill(st, side, pb if side == 0 else pn, S, ci, m); adv_used.add((ci, d)); continue
        fl = []
        for half in (0, 1):
            if half == 1:
                # reward between halves, on what is left
                okb = rb > (msz - 1e-9 if "minsz" in FL else 1e-9); oka = ra > (msz - 1e-9 if "minsz" in FL else 1e-9)
                if okb and oka:
                    xb, xa = rb / msz, ra / msz; inner = 100 <= (float(a["bb"][i]) + float(a["ba"][i])) / 2 <= 900
                    eff = xb if xb == xa else (max(min(xb, xa), max(xb, xa) / 3) if inner else min(xb, xa))
                    sh = shm(a["sh_bothh"][i], eff)
                elif okb:
                    sh = shm(a["sh_bidh"][i], rb / msz)
                elif oka:
                    sh = shm(a["sh_askh"][i], ra / msz)
                else:
                    sh = 0.0
                inc[(ci, d)] += a["R"][i] / 1440 * sh
                if sh > 0:
                    shares.append(sh)
            for bid in (True, False):
                rem = rb if bid else ra
                if rem <= 1e-9:
                    continue
                if FILL == "full":
                    col = ("minbid" if bid else "maxask") + str(half)
                    hit = qual(float(a[col][i]), qb if bid else qa, bid)
                    z = rem if hit else 0.0
                else:
                    z = min(rem, avail(ci, hb + half, qb if bid else qa, bid))
                if z > 0:
                    fl.append((0 if bid else 1, pb if bid else pn, z))
                    if bid:
                        rb -= z
                    else:
                        ra -= z
        for side, p, z in fl:
            fill(st, side, p, z, ci, m)
rew = {k: (v if v >= 1 else 0.0) for k, v in inc.items()}
pnl = collections.defaultdict(float); pmd = collections.defaultdict(float); nf = collections.Counter()
for ci, m, side, price, z in fills:
    dd = DAYS[(m - M0) // 1440]
    f = FV.get(ci)
    if f is None:
        continue
    v = ((f if side == 0 else 1 - f) - price) * z
    pnl[dd] += v; pmd[(ci, dd)] += v; nf[(ci, dd)] += 1
rd = collections.defaultdict(float)
for (ci, dd), v in rew.items():
    rd[dd] += v
R_day = {}
for i in range(len(T)):
    pass
tag = f"{int(BUD)}_{MODEL}_{FILL}_{RULE}_{PER}_{'-'.join(sorted(FL)) or 'none'}"
md = [dict(ci=ci, cid=C[ci][:12], date=dd, m=mlog.get((ci, dd)), raw=round(inc.get((ci, dd), 0.0), 4), reward=round(rew.get((ci, dd), 0.0), 4),
           fills=nf[(ci, dd)], fill_pnl=round(pmd[(ci, dd)], 4)) for (ci, dd) in sorted(set(inc) | set(pmd))]
pd.DataFrame(md).to_csv(f"{A}/audit_add1/md_{tag}.csv", index=False)
permkt = collections.defaultdict(float)
for r in md:
    permkt[r["ci"]] += r["reward"] + r["fill_pnl"]
top = sorted(permkt.items(), key=lambda x: -x[1])[:3]
out = dict(tag=tag, usd_day=round((sum(rd.values()) + sum(pnl.values())) / 2, 3), reward_day=round(sum(rd.values()) / 2, 3), fills_day=round(sum(pnl.values()) / 2, 3),
           n_fills=len(fills), md_quoted=len(quoted), markets=len({c for c, _ in quoted}), cap_mean=round(float(np.mean(used_hist)), 1), cap_peak=round(float(np.max(used_hist)), 2),
           daily={dd: round(rd[dd] + pnl[dd], 2) for dd in DAYS}, m_mean=round(float(np.mean(list(mlog.values()))), 3) if mlog else None,
           share_median=float(np.median(shares)) if shares else None, share_full_frac=float(np.mean(np.array(shares) >= 0.9999)) if shares else None,
           top=[(C[c][:10], round(v, 2), cands[C[c]]["question"][:40]) for c, v in top], top1_share=round(top[0][1] / max(sum(permkt.values()), 1e-9), 3) if top else None)
json.dump(out, open(f"{A}/audit_add1/acc_{tag}.json", "w"), indent=1, default=float)
print(json.dumps(out, default=float))
