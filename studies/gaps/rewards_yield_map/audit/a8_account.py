"""Audit: my own 200-USD account over the author's per-minute tables (half band), reporting period 28-29 Nov (and choice 26-27).
usage: python3 -I a8_account.py <P|O> <mode> <period>   mode: base | no_thin (market-days with comp_med < 10 not eligible)
       | adverse (on entering a market flat, the losing side is filled at once, at most once per market-day) | nofam (no family exclusion)"""
import sys, json, csv, collections, datetime as dt
import numpy as np, pandas as pd, pyarrow.parquet as pq
A = "/home/user/polymarket-lab/data/rewards_yield_map"; O = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
MODEL, MODE, PER = sys.argv[1], sys.argv[2], sys.argv[3]
DAYS = ["2026-11-28", "2026-11-29"] if PER == "report" else ["2026-11-26", "2026-11-27"]
cands = json.load(open(A + "/candidates.json")); C = sorted(cands); gam = json.load(open(A + "/gamma.json"))
U = {(int(r["ci"]), r["date"]): r for r in csv.DictReader(open(O + "/universe_market_days.csv"))}
FAM = {int(r["ci"]): r["fam"] for r in U.values()}
# exclusion from the choice period only (my own computation)
fs = collections.defaultdict(float)
for (ci, d), r in U.items():
    if d in ("2026-11-26", "2026-11-27"):
        fs[r["fam"]] += float(r["net__halfP"])
EXCL = set() if MODE == "nofam" else {f for f, x in fs.items() if x < 0}
cols = ["ci", "minute", "R", "msz", "valid_q", "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh", "sh0_h",
        "minbid0", "minbid1", "maxask0", "maxask1"]
T = pd.concat([pq.read_table(f"{A}/build/min_{d}.s{j}.parquet", columns=cols).to_pandas() for d in DAYS for j in range(3)], ignore_index=True)
T = T[~T.ci.map(lambda c: FAM.get(c, "unknown")).isin(EXCL)]
M0 = int(dt.datetime.strptime(DAYS[0], "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() // 60)
T["date"] = [DAYS[(m - M0) // 1440] for m in T.minute.values]
if "no_thin" in MODE:
    T = T[[float(U[(c, d)]["comp_med"]) >= 10 for c, d in zip(T.ci.values, T.date.values)]]
if "stop_end" in MODE or "in_new" in MODE:
    def _load(f):
        o = {}
        for x in json.load(open(f)):
            o.setdefault(x["condition_id"], x)
        return o
    _old = _load("/home/user/polymarket-lab/data/r3/reward_markets_all.json"); _new = _load(A + "/reward_markets_2026-11-30T204919Z.json")
    if "in_new" in MODE:
        T = T[[C[c] in _new for c in T.ci.values]]
    if "stop_end" in MODE:
        END = {}
        for ci in T.ci.unique():
            x = _new.get(C[ci]) or _old.get(C[ci])
            e = x.get("end_date") if x else None
            END[ci] = pd.Timestamp(e).timestamp() / 60 if e else 1e18
        T = T[[m < END[c] for c, m in zip(T.ci.values, T.minute.values)]]
T = T.sort_values(["minute", "ci"]).reset_index(drop=True)


# final YES value per market: settlement (gamma closed, 0/1) else end mark (last valid mid <= 2026-11-30 05:00) from build mids
def final_values():
    fv = {}
    for j in range(3):
        cis = np.load(f"{A}/build/cis.s{j}.npy")
        mid = np.load(f"{A}/build/mid_2026-11-30.s{j}.npy")
        prev = np.load(f"{A}/build/mid_2026-11-29.s{j}.npy")
        for li, ci in enumerate(cis):
            row = np.concatenate([prev[li], mid[li][:300]])
            ok = np.flatnonzero(~np.isnan(row))
            if len(ok):
                fv[int(ci)] = (float(row[ok[-1]]), "end_mark")
    for ci, cid in enumerate(C):
        g = gam.get(cid)
        if g and g.get("closed"):
            try:
                op = json.loads(g["outcomePrices"])
            except Exception:
                op = None
            if op in (["1", "0"], ["0", "1"]):
                fv[ci] = (float(op[0]), "settle")
    return fv


FV = final_values()
MID = {}
if "adv120" in MODE:
    for j in range(3):
        cis = np.load(f"{A}/build/cis.s{j}.npy")
        arr = np.concatenate([np.load(f"{A}/build/mid_{d}.s{j}.npy") for d in ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]], axis=1)
        for li, ci in enumerate(cis):
            MID[int(ci)] = arr[li]
    MB = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp() // 60)


def mark120(ci, m):
    a = MID.get(ci)
    if a is None:
        return None
    k = min(m - MB + 120, len(a) - 1)
    seg = a[max(0, k - 10):k + 1]
    ok = np.flatnonzero(~np.isnan(seg))
    return float(seg[ok[-1]]) if len(ok) else None
closed = {}
for ci, cid in enumerate(C):
    g = gam.get(cid) or {}
    ct = g.get("closedTime")
    if ct:
        try:
            closed[ci] = pd.Timestamp(ct).timestamp() / 60
        except Exception:
            pass
P = MODEL == "P"
held, stash, locked = {}, {}, {}
inc = collections.defaultdict(float); fills = []; adv_used = set(); quoted = set()


def do_fill(st, side, price, size, ci, m):
    # st = [yes, no, cost_yes, cost_no]
    st[side] += size; st[2 + side] += size * price
    fills.append((ci, m, side, price, size))


for m, g in T.groupby("minute", sort=True):
    rows = {int(r.ci): r for r in g.itertuples(index=False)}
    for ci in [c for c, (cost, rel) in locked.items() if rel is not None and rel <= m]:
        locked.pop(ci); stash.pop(ci, None)
    for ci in list(held):
        if ci not in rows:
            st = held.pop(ci)
            if st[0] != st[1]:
                stash[ci] = st; ucost = st[2] if st[0] > st[1] else st[3]
                locked[ci] = (ucost, closed.get(ci))
    used = sum(rows[c].msz for c in held) + sum(x[0] for x in locked.values())
    free = 200.0 - used
    cand = []
    for ci, r in rows.items():
        if ci in held:
            continue
        if ci in stash:
            cand.append((1e18, ci))
        elif r.valid_q and r.in_bothh:
            est = r.R * r.sh0_h / max(r.msz, 1.0)
            if est > 0:
                cand.append((est, ci))
    cand.sort(key=lambda x: (-x[0], x[1]))
    for sc, ci in cand:
        need = float(rows[ci].msz)
        if ci in stash:
            lk = locked.get(ci, (0.0, None))[0]
            if need <= free + lk + 1e-9:
                locked.pop(ci, None); held[ci] = stash.pop(ci); free += lk - need
        elif need <= free + 1e-9:
            held[ci] = [0.0, 0.0, 0.0, 0.0]; free -= need
    for ci, st in held.items():
        r = rows[ci]
        if not r.valid_q:
            continue
        d = r.date
        net = st[0] - st[1]
        if net == 0:
            if not r.in_bothh:
                continue
            bl = al = True
        elif net > 0:
            if not r.in_askh:
                continue
            bl, al = False, True
        else:
            if not r.in_bidh:
                continue
            bl, al = True, False
        qb, qa = float(r.qbh), float(r.qah)
        pb, pn = qb / 1000, (1000 - qa) / 1000
        quoted.add((ci, d))
        if ("adverse" in MODE or "adv120" in MODE) and net == 0 and (ci, d) not in adv_used and ci in FV:
            fyes = FV[ci][0] if "adverse" in MODE else mark120(ci, m)
            if fyes is None:
                fyes = FV[ci][0]
            lb_loss = pb - fyes; la_loss = pn - (1 - fyes)
            side = 0 if lb_loss >= la_loss else 1
            do_fill(st, side, pb if side == 0 else pn, float(r.msz), ci, m)
            adv_used.add((ci, d))
            continue
        fb0 = bl and (r.minbid0 <= qb if not P else r.minbid0 < qb); fa0 = al and (r.maxask0 >= qa if not P else r.maxask0 > qa)
        lb, la = bl and not fb0, al and not fa0
        sh = r.sh_bothh if (lb and la) else r.sh_bidh if lb else r.sh_askh if la else 0.0
        inc[(ci, d)] += r.R / 1440 * sh
        fb1 = lb and (r.minbid1 <= qb if not P else r.minbid1 < qb); fa1 = la and (r.maxask1 >= qa if not P else r.maxask1 > qa)
        for side, f in ((0, fb0), (1, fa0), (0, fb1), (1, fa1)):
            if f:
                do_fill(st, side, pb if side == 0 else pn, float(r.msz), ci, m)
        pr = min(st[0], st[1])
        if pr > 0:
            # completed pairs: remove pr shares from both sides at average cost
            for s in (0, 1):
                st[2 + s] -= st[2 + s] * pr / st[s]; st[s] -= pr
reward = {k: (v if v >= 1 else 0.0) for k, v in inc.items()}
pnl = collections.defaultdict(float); miss = 0; src = collections.Counter()
for ci, m, side, price, size in fills:
    d = DAYS[(m - M0) // 1440]
    if ci not in FV:
        miss += 1; continue
    f, s = FV[ci]; src[s] += 1
    val = f if side == 0 else 1 - f
    pnl[d] += (val - price) * size
rd = collections.defaultdict(float)
for (ci, d), v in reward.items():
    rd[d] += v
daily = {d: dict(reward=round(rd[d], 2), fills=round(pnl[d], 2), net=round(rd[d] + pnl[d], 2)) for d in DAYS}
permkt = collections.defaultdict(float)
for (ci, d), v in reward.items():
    permkt[ci] += v
for ci, m, side, price, size in fills:
    if ci in FV:
        f = FV[ci][0]; permkt[ci] += ((f if side == 0 else 1 - f) - price) * size
out = dict(model=MODEL, mode=MODE, period=PER, excluded=sorted(EXCL), usd_day=round(sum(v["net"] for v in daily.values()) / 2, 2),
           reward_day=round(sum(rd.values()) / 2, 2), fills_day=round(sum(pnl.values()) / 2, 2), n_fills=len(fills), md_quoted=len(quoted),
           markets=len({c for c, _ in quoted}), worst_day=min(v["net"] for v in daily.values()), daily=daily, missing_value=miss, sources=dict(src),
           top=[(ci, cands[C[ci]]["question"][:50], round(v, 2)) for ci, v in sorted(permkt.items(), key=lambda x: -x[1])[:5]])
json.dump(out, open(f"{A}/audit/acc_{PER}_{MODEL}_{MODE}.json", "w"), indent=1)
print(json.dumps(out))
