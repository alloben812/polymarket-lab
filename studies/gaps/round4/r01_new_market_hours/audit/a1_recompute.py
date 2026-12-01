"""Auditor's independent recomputation of R4-01 deciding numbers.
Own code; reads only the yield map's minute tables / mid grids / gamma / candidates (inputs), never imports the executor's scripts.
Mark (b) is approximated by the PLAIN midpoint grid (mid_<day>.npy) at j = minute + 1 + 1440 (lookback 10), capped at the record end;
the executor's adjusted midpoint is compared fill by fill afterwards.
usage: python3 -I a1_recompute.py"""
import datetime as dt, glob, json, os
import numpy as np, pandas as pd, pyarrow.parquet as pq

LAB = "/home/user/polymarket-lab"; ROOT = LAB + "/data/rewards_yield_map"; BLD = ROOT + "/build"
OUT = LAB + "/studies/gaps/round4/r01_new_market_hours/audit"
UTC = dt.timezone.utc
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
END_IDX = 4 * 1440 + 300
W0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()); W1 = int(dt.datetime(2026, 11, 29, 18, tzinfo=UTC).timestamp())

cands = json.load(open(ROOT + "/candidates.json")); CIDS = sorted(cands)
gam = json.load(open(ROOT + "/gamma.json"))


def ts(s):
    if not s:
        return None
    s = s.replace(" ", "T").replace("Z", "+00:00")
    if s.endswith("+00"):
        s += ":00"
    d = dt.datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d.timestamp()


created = {}; event = {}
for i, c in enumerate(CIDS):
    g = gam.get(c) or {}
    created[i] = ts(g.get("createdAt"))
    event[i] = str(g.get("event_id") or cands[c].get("event_id") or c)

cols = ["ci", "minute", "R", "msz", "valid_q", "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh",
        "minbid0", "minbid1", "maxask0", "maxask1", "nprint"]
parts = [pq.read_table(f, columns=cols).to_pandas() for d in DAYS for f in sorted(glob.glob(f"{BLD}/min_{d}.s*.parquet"))]
D = pd.concat(parts, ignore_index=True).sort_values(["ci", "minute"]).reset_index(drop=True); del parts
print("rows", len(D), "markets", D.ci.nunique())

MID = np.full((len(CIDS), 5 * 1440), np.nan, np.float32)
for di, d in enumerate(DAYS + ["2026-11-30"]):
    for j in range(3):
        f = f"{BLD}/mid_{d}.s{j}.npy"
        if os.path.exists(f):
            MID[np.load(f"{BLD}/cis.s{j}.npy"), di * 1440:(di + 1) * 1440] = np.load(f)

univ = np.unique(D.ci.values)
miss_created = [c for c in univ if created[c] is None]
cr = np.array([created[c] if created[c] is not None else np.nan for c in D.ci.values])
D["age"] = (D.minute.values * 60 - cr) / 60.0          # minutes
fv = D[D.valid_q].groupby("ci").first()
young = [c for c in univ if created[c] is not None and W0 <= created[c] < W1 and c in fv.index and fv.loc[c, "R"] >= 50]
young_set = set(young)
print("N1", len(young), "events", len({event[c] for c in young}))
crd = pd.Series({c: dt.datetime.fromtimestamp(created[c], UTC).date().isoformat() for c in young}).value_counts().to_dict()


# ---- own state machine (written from the protocol / yield-map description: model P strict through-trade, half band quote, both sides,
# after a fill only the opposite side until inventory pairs)
def simulate(model_o):
    c = {k: D[k].values for k in cols}
    n = len(D)
    inc = np.zeros(n); cap = np.zeros(n); fills = []
    cand = c["valid_q"] & (c["in_bothh"] | c["in_bidh"] | c["in_askh"])
    starts = np.flatnonzero(np.r_[True, c["ci"][1:] != c["ci"][:-1]]); ends = np.r_[starts[1:], n]
    for s0, e0 in zip(starts, ends):
        yes = no = 0.0; inv_side = -1; inv_q = 0.0; inv_cost = 0.0
        for i in range(s0, e0):
            if not cand[i]:
                continue
            net = yes - no
            if net == 0:
                if not c["in_bothh"][i]:
                    continue
                bl, al = True, True
            elif net > 0:
                if not c["in_askh"][i]:
                    continue
                bl, al = False, True
            else:
                if not c["in_bidh"][i]:
                    continue
                bl, al = True, False
            qb = float(c["qbh"][i]); qa = float(c["qah"][i]); z = float(c["msz"][i])
            pb = qb / 1000.0; pn = 1.0 - qa / 1000.0
            cap[i] = z * ((pb if bl else 0) + (pn if al else 0)) + inv_cost
            through_b = (lambda m: m <= qb) if model_o else (lambda m: m < qb)
            through_a = (lambda m: m >= qa) if model_o else (lambda m: m > qa)
            fb0 = bl and through_b(c["minbid0"][i]); fa0 = al and through_a(c["maxask0"][i])
            lb = bl and not fb0; la = al and not fa0
            sh = c["sh_bothh"][i] if (lb and la) else c["sh_bidh"][i] if lb else c["sh_askh"][i] if la else 0.0
            inc[i] = float(c["R"][i]) / 1440.0 * float(sh)
            fb1 = lb and through_b(c["minbid1"][i]); fa1 = la and through_a(c["maxask1"][i])
            for f, side, p, half in ((fb0, 0, pb, 0), (fa0, 1, pn, 0), (fb1, 0, pb, 1), (fa1, 1, pn, 1)):
                if not f:
                    continue
                fills.append((int(c["ci"][i]), int(c["minute"][i]) - M0, side, p, z, half, i))
                if side == 0:
                    yes += z
                else:
                    no += z
                if inv_q == 0 or inv_side == side:
                    inv_side = side; inv_q += z; inv_cost += z * p
                else:
                    m = min(z, inv_q); inv_cost -= inv_cost * m / inv_q; inv_q -= m
                    if z > m:
                        inv_side = side; inv_q = z - m; inv_cost = (z - m) * p
                    elif inv_q <= 1e-9:
                        inv_q = 0.0; inv_cost = 0.0
    F = pd.DataFrame(fills, columns=["ci", "midx", "side", "price", "size", "half", "row"])
    return inc, cap, F


def mark_plain(F, X=1440):
    out = np.full(len(F), np.nan); short = np.zeros(len(F), bool)
    for k, (ci, m, side, p) in enumerate(zip(F.ci.values, F.midx.values, F.side.values, F.price.values)):
        j = m + 1 + X
        mk = np.nan
        if j <= END_IDX:
            seg = MID[ci, max(j - 10, 0):j + 1]; ok = np.flatnonzero(~np.isnan(seg))
            if len(ok):
                mk = seg[ok[-1]]
        else:
            short[k] = True
        if np.isnan(mk):
            seg = MID[ci, :END_IDX + 1]; ok = np.flatnonzero(~np.isnan(seg))
            ok = ok[ok > m]
            if len(ok):
                mk = seg[ok[-1]]
        if not np.isnan(mk):
            out[k] = (mk - p) if side == 0 else ((1 - mk) - p)
    return out, short


res = {"N1": len(young), "events": len({event[c] for c in young}), "young_by_creation_day": crd,
       "universe": int(len(univ)), "createdAt_missing": len(miss_created), "createdAt_missing_share": len(miss_created) / len(univ)}
age = D.age.values; ci_arr = D.ci.values
isy = np.isin(ci_arr, young)
m06 = isy & (age >= 0) & (age < 360)
res["coverage_valid"] = int((m06 & D.valid_q.values).sum()); res["coverage_den"] = 360 * len(young)
res["coverage"] = res["coverage_valid"] / res["coverage_den"]
res["rows_in_tables_0_6h"] = int(m06.sum())
res["valid_before_createdAt_markets"] = int(D[(D.valid_q) & (D.age < 0)].ci.nunique())
for model_o in (False, True):
    tag = "O" if model_o else "P"
    inc, cap, F = simulate(model_o)
    F["age"] = age[F.row.values]
    F["pnl_bplain"], F["short"] = mark_plain(F)
    F["pnl_bplain"] = F.pnl_bplain * F["size"]
    F["young06"] = np.isin(F.ci.values, young) & (F.age >= 0) & (F.age < 360)
    F["old"] = F.age >= 3 * 1440
    F.to_csv(f"{OUT}/fills_{tag}.csv", index=False)
    R6 = inc[m06].sum(); CH6 = cap[m06].sum() / 60.0
    Fy = F[F.young06]
    F6 = Fy.pnl_bplain.sum(); NET6 = R6 + F6
    mold = (age >= 3 * 1440) & ~np.isnan(age)
    Rold = inc[mold].sum(); CHold = cap[mold].sum() / 60.0; Fold = F[F.old].pnl_bplain.sum()
    OLD = (Rold + Fold) / CHold
    r = dict(total_fills=len(F), R6=R6, F6_bplain=F6, fills6=len(Fy), fills6_nanmark=int(Fy.pnl_bplain.isna().sum()), NET6=NET6, CH6=CH6,
             NET6_per_ch=NET6 / CH6, OLD_reward=Rold, OLD_fills_bplain=Fold, OLD_nfills=int(F.old.sum()), OLD_ch=CHold, OLD=OLD,
             ratio=(NET6 / CH6) / OLD, short_young06=int(Fy.short.sum()), short_all=int(F.short.sum()), total_reward=inc.sum())
    # per event, per day
    ev_r = pd.Series(inc[m06]).groupby([event[c] for c in ci_arr[m06]]).sum()
    ev_f = Fy.groupby(Fy.ci.map(event)).pnl_bplain.sum()
    allev = sorted({event[c] for c in young})
    evn = pd.Series(0.0, index=allev).add(ev_r, fill_value=0).add(ev_f, fill_value=0)
    pos = evn[evn > 0].sum()
    r["largest_event_share"] = evn.max() / pos
    srt = evn.sort_values(ascending=False)
    r["top1_3_10"] = [srt.iloc[:k][srt.iloc[:k] > 0].sum() / pos for k in (1, 3, 10)]
    rng = np.random.default_rng(20261201); v = evn.values
    boots = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(2000)])
    r["boot_p5"], r["boot_p95"] = float(np.percentile(boots, 5)), float(np.percentile(boots, 95))
    r["n_events_boot"] = len(v)
    day = (D.minute.values - M0) // 1440
    r["R6_by_day"] = pd.Series(inc[m06]).groupby(day[m06]).sum().to_dict()
    r["F6_by_day"] = Fy.groupby(Fy.midx // 1440).pnl_bplain.sum().to_dict()
    r["R6_age_0_2h_share"] = inc[m06 & (age < 120)].sum() / R6
    evn.to_csv(f"{OUT}/event_net_{tag}.csv")
    res[tag] = r
json.dump(res, open(f"{OUT}/a1_numbers.json", "w"), indent=1, default=float)
print(json.dumps(res, indent=1, default=float))
