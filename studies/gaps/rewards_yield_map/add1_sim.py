"""Addendum 1: larger accounts (200 / 1,000 / 5,000 / 20,000 USD) on the per-minute tables of the main run.
usage: python3 -I add1_sim.py <proc> <nproc> <jobset>        (jobset: repro | main | stress | extra)
Each job = one account simulation; result in data/rewards_yield_map/add1/job_<name>.json.  Jobs are dealt out
by index modulo nproc.  Reads the main run's build/ tables (never changes them).  Choices: NOTES_ADDENDUM_1.md.

Account rule 'main'  : m = 1 everywhere, no 2-USD rule, no 20% cap (the frozen main account, any budget).
Account rule 'add'   : addendum 1: smallest integer m >= 1 with  R x share(m) >= 2 USD,  m x msz x 1 USD <= 20% of budget.
share(m) = m x s / (m x s + 1 - s) with s = the stored share at the minimum size (Q_us / (Q_us + C): C is
independent of our size, Q_us is linear in it, so the odds scale by m exactly).
Fills: 'full' = a qualifying print fills the whole remaining quote (the main run); 'partial' = min(remaining, print size)."""
import collections, datetime as dt, json, math, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq

LAB = "/home/user/polymarket-lab"
ROOT = LAB + "/data/rewards_yield_map"; BLD = ROOT + "/build"; ADD = ROOT + "/add1"
RES = LAB + "/studies/gaps/rewards_yield_map/out"
os.makedirs(ADD, exist_ok=True)
UTC = dt.timezone.utc
ALLDAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
PERIODS = {"choice": ALLDAYS[:2], "report": ALLDAYS[2:]}
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
T0MS = M0 * 60000
NMIN = 5 * 1440
END_IDX = 4 * 1440 + 300
NSH = 3
t_start = time.time()

cands = json.load(open(ROOT + "/candidates.json")); CIDS = sorted(cands)
gam = json.load(open(ROOT + "/gamma.json"))
verdict = json.load(open(RES + "/verdict.json"))
EXCLUDED = set(verdict["excluded_families"])
assert verdict["chosen"] == "halfP", verdict["chosen"]


def jfield(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except Exception:
            return None
    return x


def ep(s):
    if not s:
        return None
    s = s.replace(" ", "T")
    if s.endswith("+00"):
        s += ":00"
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ------------------------------------------------------------------ mids, market facts (as in s5_sim.py)
MID = np.full((len(CIDS), NMIN), np.nan, np.float32)
for di, d in enumerate(ALLDAYS + ["2026-11-30"]):
    for j in range(NSH):
        cis = np.load(f"{BLD}/cis.s{j}.npy")
        MID[cis, di * 1440:(di + 1) * 1440] = np.load(f"{BLD}/mid_{d}.s{j}.npy")
last_ts = {}
for j in range(NSH):
    last_ts.update({int(k): v / 1000.0 for k, v in json.load(open(f"{BLD}/last_ts_2026-11-30.s{j}.json")).items()})
M = {}
for ci, c in enumerate(CIDS):
    g = gam.get(c) or {}; cd = cands[c]
    final = None
    if g.get("closed"):
        op = jfield(g.get("outcomePrices")); tk = jfield(g.get("clobTokenIds")) or []
        if isinstance(op, list) and len(op) == 2 and sorted(op) == ["0", "1"]:
            f0 = float(op[0])
            if tk and tk[0] != cd["tokens"][0]:
                f0 = 1.0 - f0
            final = f0
    seg = MID[ci, :END_IDX + 1]; okk = np.flatnonzero(~np.isnan(seg))
    endmark = float(seg[okk[-1]]) if len(okk) else None
    M[ci] = dict(final=final, endmark=endmark, vf=final if final is not None else endmark, closed=ep(g.get("closedTime")), last=last_ts.get(ci, 0.0))


def mark_fills(F):
    cols = ["pnl", "ps", "m5", "m30", "m120", "date", "vf_src"]
    if len(F) == 0:
        for col in cols:
            F[col] = []
        return F
    F["date"] = np.array(ALLDAYS + ["2026-11-30"])[((F.minute.values - M0) // 1440).astype(int)]
    for X in (5, 30, 120):
        out = np.full(len(F), np.nan)
        for n, (ci, mnt, side, p) in enumerate(zip(F.ci.values, F.minute.values, F.side.values, F.price.values)):
            j = int(mnt - M0) + 1 + X
            mk = np.nan
            if j < NMIN:
                seg = MID[ci, max(j - 10, 0):j + 1]
                okk = np.flatnonzero(~np.isnan(seg))
                if len(okk):
                    mk = float(seg[okk[-1]])
            if np.isnan(mk) and (M0 + j) * 60 > M[ci]["last"] > 0 and M[ci]["final"] is not None:
                mk = M[ci]["final"]
            if not np.isnan(mk):
                out[n] = (mk - p) if side == 0 else ((1.0 - mk) - p)
        F[f"m{X}"] = out
    vf = np.array([M[i]["vf"] if M[i]["vf"] is not None else np.nan for i in F.ci.values], float)
    src = np.array(["settle" if M[i]["final"] is not None else ("end_mark" if M[i]["endmark"] is not None else "none") for i in F.ci.values])
    ps = np.where(F.side.values == 0, vf - F.price.values, (1.0 - vf) - F.price.values)
    miss = np.isnan(ps)
    ps = np.where(miss, F.m120.values, ps)
    src = np.where(miss & ~np.isnan(F.m120.values), "m120", src)
    ps = np.where(np.isnan(ps), 0.0, ps)
    F["ps"] = ps; F["pnl"] = ps * F["size"].values; F["vf_src"] = src
    return F


# ------------------------------------------------------------------ universe facts of the main run (family, competitors' median)
UM = pd.read_csv(RES + "/universe_market_days.csv", usecols=["ci", "date", "fam", "comp_med"])
UM["dayi"] = UM.date.map({d: i for i, d in enumerate(ALLDAYS)})
UM["key"] = UM.ci.astype(np.int64) * 8 + UM.dayi
UM = UM.sort_values("key").reset_index(drop=True)
UM_KEY = UM.key.values; UM_EXCL = UM.fam.isin(EXCLUDED).values
UM_THIN = ~(UM.comp_med.values >= 10)          # NaN counts as thin (as in the audit)


def load_listed():
    o = set()
    for x in json.load(open(ROOT + "/reward_markets_2026-11-30T204919Z.json")):
        o.add(x["condition_id"])
    return np.array([c in o for c in CIDS], bool)


LISTED = load_listed()

COLS = ["ci", "minute", "R", "msz", "bb", "ba", "valid_q", "qbh", "qah", "in_bothh", "in_bidh", "in_askh",
        "sh_bothh", "sh_bidh", "sh_askh", "sh0_h", "minbid0", "minbid1", "maxask0", "maxask1"]


class Data:
    def __init__(self, period):
        days = PERIODS[period]; self.days = days; self.period = period
        T = pd.concat([pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=COLS).to_pandas() for d in days for j in range(NSH)], ignore_index=True)
        order = np.lexsort((T.ci.values, T.minute.values))
        T = T.iloc[order].reset_index(drop=True)
        self.m_lo = M0 + ALLDAYS.index(days[0]) * 1440; self.m_hi = M0 + (ALLDAYS.index(days[-1]) + 1) * 1440
        self.mstart = np.searchsorted(T.minute.values, np.arange(self.m_lo, self.m_hi + 1))
        self.a = {c: T[c].values for c in T.columns}
        for c in ("R", "msz", "qbh", "qah", "sh_bothh", "sh_bidh", "sh_askh", "sh0_h"):
            self.a[c] = self.a[c].astype(np.float64)
        dayi = (self.a["minute"] - M0) // 1440
        key = self.a["ci"].astype(np.int64) * 8 + dayi
        pos = np.searchsorted(UM_KEY, key)
        assert (UM_KEY[np.clip(pos, 0, len(UM_KEY) - 1)] == key).all()
        self.excl = UM_EXCL[pos]; self.thin = UM_THIN[pos]
        self.listed = LISTED[self.a["ci"]]
        self.inner = (self.a["bb"].astype(np.float64) + self.a["ba"]) / 2.0
        self.inner = (self.inner >= 100) & (self.inner <= 900)
        self.dayidx = dayi.astype(np.int64)
        # prints by (ci, half-minute index since M0)
        pr = pd.concat([pq.read_table(f"{BLD}/prints_{d}.s{j}.parquet").to_pandas() for d in days for j in range(NSH)], ignore_index=True)
        hg = -((-(pr.ts.values - T0MS)) // 30000) - 1
        self.PR = collections.defaultdict(lambda: ([], []))
        ci_, h_, px_, sz_, bs_ = pr.ci.values.tolist(), hg.tolist(), pr.ypx.values.tolist(), pr["size"].values.tolist(), pr.bidside.values.tolist()
        for c, h, px, sz, bs in zip(ci_, h_, px_, sz_, bs_):
            self.PR[(c, h)][0 if bs else 1].append((px, sz))
        # consistency of the print reconstruction with the main run's per-half extremes
        chk = pd.DataFrame({"ci": pr.ci.values, "h": hg, "px": pr.ypx.values, "bs": pr.bidside.values})
        mb = chk[chk.bs].groupby(["ci", "h"]).px.min()
        got = []; bad = 0; n = 0
        for half, col in ((0, "minbid0"), (1, "minbid1")):
            hh = 2 * (self.a["minute"] - M0) + half
            k = pd.MultiIndex.from_arrays([self.a["ci"], hh])
            mine = mb.reindex(k).values
            ref = self.a[col].astype(np.float64)
            ok = np.isinf(ref)
            bad += int((np.isnan(mine) != ok).sum() + (~ok & ~np.isnan(mine) & (mine != ref)).sum()); n += len(ref)
        self.print_check = dict(rows=n, mismatches=bad)


DATA = {}


def get_data(period):
    if period not in DATA:
        DATA[period] = Data(period)
        print("loaded", period, DATA[period].print_check, round(time.time() - t_start), "s", flush=True)
    return DATA[period]


# ------------------------------------------------------------------ one minute of one market
def apply_fill(st, side, p, z):
    """st = [yes_total, no_total, inv_side, inv_qty, inv_cost, pairs, -, m]; returns shares paired."""
    paired = 0.0
    st[side] += z
    if st[3] <= 1e-9 or st[2] == side:
        st[2] = side; st[3] += z; st[4] += z * p
    else:
        mm = min(z, st[3]); paired = mm
        st[4] -= st[4] * mm / st[3]; st[3] -= mm
        if z > mm + 1e-12:
            st[2] = side; st[3] = z - mm; st[4] = (z - mm) * p
        elif st[3] <= 1e-9:
            st[3] = 0.0; st[4] = 0.0
    st[5] += paired
    return paired


def scale(s0, eff):
    if s0 <= 0.0 or eff <= 0.0:
        return 0.0
    if eff == 1.0 or s0 >= 1.0:
        return s0
    return eff * s0 / (eff * s0 + 1.0 - s0)


def avail(prs, thr, bid_side, model_o):
    if not prs:
        return 0.0
    if bid_side:
        return sum(sz for px, sz in prs if (px <= thr if model_o else px < thr))
    return sum(sz for px, sz in prs if (px >= thr if model_o else px > thr))


def step(st, model_o, partial, S, msz, qb, qa, in_both, in_bid, in_ask, s_both, s_bid, s_ask, inner, R, pb0, pa0, pb1, pa1, pick=None):
    qty = st[3]
    if qty <= 1e-9:
        if not in_both:
            return 0.0, 0.0, (), 0.0, 0.0
        bl = al = True; Sb = Sa = S
    elif st[2] == 0:
        if not in_ask:
            return 0.0, 0.0, (), 0.0, 0.0
        bl, al = False, True; Sb = 0.0; Sa = min(S, qty)
    else:
        if not in_bid:
            return 0.0, 0.0, (), 0.0, 0.0
        bl, al = True, False; Sb = min(S, qty); Sa = 0.0
    pb = qb / 1000.0; pn = (1000.0 - qa) / 1000.0
    cap = Sb * pb + Sa * pn + st[4]
    fills = []; paired = 0.0
    if pick is not None and qty <= 1e-9:                 # stress: the losing side is taken once (audit finding 11)
        side = pick(pb, pn)
        if side is not None:
            z = S
            paired += apply_fill(st, side, pb if side == 0 else pn, z)
            return 0.0, cap, [(side, pb if side == 0 else pn, z, 0)], 0.0, paired
    rb, ra = Sb, Sa
    if bl:
        av = avail(pb0, qb, True, model_o)
        z = (min(rb, av) if partial else (rb if av > 0 else 0.0))
        if z > 0:
            fills.append((0, pb, z, 0)); rb -= z
    if al:
        av = avail(pa0, qa, False, model_o)
        z = (min(ra, av) if partial else (ra if av > 0 else 0.0))
        if z > 0:
            fills.append((1, pn, z, 0)); ra -= z
    lb = bl and rb > 1e-9; la = al and ra > 1e-9
    if lb and la:
        xb, xa = rb / msz, ra / msz
        if abs(xb - xa) < 1e-12:
            eff = xb
        else:
            hi, lo = max(xb, xa), min(xb, xa)
            eff = max(lo, hi / 3.0) if inner else lo
        share = scale(s_both, eff)
    elif lb:
        share = scale(s_bid, rb / msz)
    elif la:
        share = scale(s_ask, ra / msz)
    else:
        share = 0.0
    inc = R / 1440.0 * share
    if lb:
        av = avail(pb1, qb, True, model_o)
        z = (min(rb, av) if partial else (rb if av > 0 else 0.0))
        if z > 0:
            fills.append((0, pb, z, 1)); rb -= z
    if la:
        av = avail(pa1, qa, False, model_o)
        z = (min(ra, av) if partial else (ra if av > 0 else 0.0))
        if z > 0:
            fills.append((1, pn, z, 1)); ra -= z
    for side, p, z, _ in fills:
        paired += apply_fill(st, side, p, z)
    return inc, cap, fills, share, paired


# ------------------------------------------------------------------ the account
def mreq_for(R, s, msz, budget):
    """smallest integer m >= 1 with R x share(m) >= 2 and m x msz <= 0.2 x budget; 0 = skip."""
    mmax = np.floor(0.2 * budget / msz + 1e-9)
    out = np.zeros(len(R), np.int64)
    ok = (s > 0) & (mmax >= 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        m0 = np.where(s >= 1, 1.0, np.ceil(2.0 * (1.0 - s) / (s * (R - 2.0))))
    m0 = np.where(ok, np.maximum(m0, 1.0), 1.0)
    for _ in range(3):                                   # guard against rounding at the boundary
        sh = np.where(s >= 1, 1.0, m0 * s / np.maximum(m0 * s + 1.0 - s, 1e-300))
        m0 = np.where(ok & (R * sh < 2.0 - 1e-9), m0 + 1.0, m0)
    sh = np.where(s >= 1, 1.0, m0 * s / np.maximum(m0 * s + 1.0 - s, 1e-300))
    ok &= (R * sh >= 2.0 - 1e-9) & (m0 <= mmax)
    out[ok] = m0[ok].astype(np.int64)
    return out, mmax


def run_account(cfg):
    P = get_data(cfg["period"]); a = P.a
    budget = float(cfg["budget"]); model_o = cfg["model"] == "O"; partial = cfg["fills"] == "partial"
    rule = cfg["rule"]; stress = cfg.get("stress", "")
    pick_mode = "settle" if "adv" in stress and "120" not in stress else ("m120" if "adv120" in stress else None)
    elig = ~P.excl
    if "thin" in stress:
        elig &= ~P.thin
    if "inlist" in stress:
        elig &= P.listed
    R, msz, s0 = a["R"], a["msz"], a["sh0_h"]
    if rule == "main":
        mreq = np.ones(len(R), np.int64); mmax_arr = np.full(len(R), 1e18)
    else:
        mreq, mmax_arr = mreq_for(R, s0, msz, budget)
    m_f = np.maximum(mreq, 1).astype(np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        shm = np.where(s0 >= 1, 1.0, m_f * s0 / np.maximum(m_f * s0 + 1.0 - s0, 1e-300))
    est = R * shm / np.maximum(m_f * msz, 1.0)
    cand_ok = a["valid_q"] & a["in_bothh"] & elig & (mreq > 0) & (est > 0)
    ci_a, vq = a["ci"], a["valid_q"]
    held = {}; stash = {}; locked = {}
    inc_md = collections.defaultdict(float); rate_md = {}; quoted_md = set(); fills = []; pairs = 0.0; used_hist = []; shares = []
    entry_m = []; adv_used = set(); minute_hold = []
    PR = P.PR

    def mk_pick(ci, m, d):
        if pick_mode is None or (ci, d) in adv_used:
            return None
        if pick_mode == "settle":
            fy = M[ci]["vf"]
        else:
            kk = min(m - M0 + 120, NMIN - 1); seg = MID[ci, max(0, kk - 10):kk + 1]; okk = np.flatnonzero(~np.isnan(seg))
            fy = float(seg[okk[-1]]) if len(okk) else M[ci]["vf"]
        if fy is None:
            return None

        def pick(pb, pn):
            adv_used.add((ci, d))
            return 0 if (pb - fy) >= (pn - (1.0 - fy)) else 1
        return pick

    for m in range(P.m_lo, P.m_hi):
        now = m * 60.0
        lo, hi = P.mstart[m - P.m_lo], P.mstart[m - P.m_lo + 1]
        idx = np.flatnonzero(elig[lo:hi]) + lo
        rows = dict(zip(ci_a[idx].tolist(), idx.tolist()))
        for ci in [x for x, (cost, rel) in locked.items() if rel is not None and rel <= now]:
            del locked[ci]; st = stash.pop(ci, None)
            if st is not None:
                pairs += st[5]
        for ci in list(held):
            if ci not in rows:
                st = held.pop(ci)
                if st[3] > 1e-9:
                    stash[ci] = st; locked[ci] = (st[4], M[ci]["closed"])
                else:
                    pairs += st[5]
        used = sum(held[ci][7] * msz[rows[ci]] for ci in held) + sum(x[0] for x in locked.values())
        free = budget - used
        cl = [(1e18, ci, rows[ci]) for ci in stash if ci in rows]
        cl += [(est[i], int(ci_a[i]), int(i)) for i in (np.flatnonzero(cand_ok[lo:hi]) + lo) if int(ci_a[i]) not in held and int(ci_a[i]) not in stash]
        cl.sort(key=lambda x: (-x[0], x[1]))
        for score, ci, i in cl:
            if ci in stash:
                need = stash[ci][7] * msz[i]
                lock = locked.get(ci, (0.0, None))[0]
                if need <= free + lock + 1e-9:
                    locked.pop(ci, None); held[ci] = stash.pop(ci); free += lock - need
            else:
                need = float(mreq[i]) * msz[i]
                if need <= free + 1e-9:
                    held[ci] = [0.0, 0.0, 0, 0.0, 0.0, 0.0, 0, float(mreq[i])]; free -= need; entry_m.append((float(mreq[i]), float(mmax_arr[i])))
        used_hist.append(budget - free)
        hb = 2 * (m - M0)
        for ci, st in held.items():
            i = rows[ci]
            if not vq[i]:
                continue
            d = ALLDAYS[(m - M0) // 1440]
            p0 = PR.get((ci, hb)); p1 = PR.get((ci, hb + 1))
            pb0, pa0 = (p0 if p0 else (None, None)); pb1, pa1 = (p1 if p1 else (None, None))
            S = st[7] * msz[i]
            pick = mk_pick(ci, m, d) if (pick_mode and st[3] <= 1e-9 and a["in_bothh"][i]) else None
            inc, cp, fl, sh, paired = step(st, model_o, partial, S, msz[i], a["qbh"][i], a["qah"][i], a["in_bothh"][i], a["in_bidh"][i], a["in_askh"][i],
                                           a["sh_bothh"][i], a["sh_bidh"][i], a["sh_askh"][i], P.inner[i], R[i], pb0, pa0, pb1, pa1, pick)
            pairs += 0.0
            if cp > 0:
                inc_md[(ci, d)] += inc; quoted_md.add((ci, d)); rate_md[(ci, d)] = R[i]
                if sh > 0:
                    shares.append(sh)
                for side, p, z, half in fl:
                    fills.append((ci, m, side, p, z, half, i))
    for st in list(held.values()) + list(stash.values()):
        pairs += st[5]
    F = mark_fills(pd.DataFrame(fills, columns=["ci", "minute", "side", "price", "size", "half", "row"]))
    days = P.days
    rwk = list(inc_md.items())
    rw = pd.DataFrame([(ci, d, x) for (ci, d), x in rwk], columns=["ci", "date", "raw"])
    rw["reward"] = np.where(rw.raw >= 1.0, rw.raw, 0.0)
    daily = pd.DataFrame({"date": days}).set_index("date")
    daily["reward"] = rw.groupby("date").reward.sum().reindex(days).fillna(0.0) if len(rw) else 0.0
    daily["reward_before_1usd_rule"] = rw.groupby("date").raw.sum().reindex(days).fillna(0.0) if len(rw) else 0.0
    daily["fill_result"] = (F.groupby("date").pnl.sum() if len(F) else pd.Series(dtype=float)).reindex(days).fillna(0.0)
    daily["fills"] = (F.groupby("date").size() if len(F) else pd.Series(dtype=float)).reindex(days).fillna(0).astype(int)
    daily["net"] = daily.reward + daily.fill_result
    sh_arr = np.array(shares) if shares else np.zeros(1)
    nqmd = len(quoted_md)
    em = np.array([x[0] for x in entry_m]) if entry_m else np.zeros(1)
    emax = np.array([x[1] for x in entry_m]) if entry_m else np.zeros(1)
    ph = np.array(used_hist)
    permkt = collections.defaultdict(float)
    for _, r in rw.iterrows():
        permkt[int(r.ci)] += r.reward
    if len(F):
        for ci, pn_ in F.groupby("ci").pnl.sum().items():
            permkt[int(ci)] += pn_
    top = sorted(permkt.items(), key=lambda x: -x[1])[:3]
    res = dict(cfg=cfg, days=len(days), usd_per_day=float(daily.net.mean()), pct_per_day=float(daily.net.mean() / budget * 100),
               reward_per_day=float(daily.reward.mean()), fill_result_per_day=float(daily.fill_result.mean()),
               capital_mean=float(ph.mean()), capital_peak=float(ph.max()),
               markets=len({c for c, _ in quoted_md}), market_days=nqmd,
               md_under_1usd_share=float(np.mean([inc_md[k] < 1.0 for k in quoted_md])) if nqmd else float("nan"),
               fills=int(len(F)), fill_shares=float(F["size"].sum()) if len(F) else 0.0, pairs_shares=float(pairs),
               worst_day=float(daily.net.min()), share_max=float(sh_arr.max()), share_median=float(np.median(sh_arr)),
               share_p90=float(np.quantile(sh_arr, 0.9)),
               share_full_frac=float((sh_arr >= 0.9999).mean()),
               share_max_competed=float(sh_arr[sh_arr < 0.9999].max()) if (sh_arr < 0.9999).any() else 0.0,
               share_median_competed=float(np.median(sh_arr[sh_arr < 0.9999])) if (sh_arr < 0.9999).any() else 0.0,
               max_raw_over_rate=float(max([inc_md[k] / rate_md[k] for k in inc_md] or [0.0])), scored_market_minutes=int(len(shares)),
               reward_removed_1usd=float((rw.raw - rw.reward).sum()) if len(rw) else 0.0,
               m_median=float(np.median(em)), m_mean=float(em.mean()), entries=int(len(entry_m)), entries_at_cap_share=float((em >= emax - 1e-9).mean()),
               fill_value_sources=dict(collections.Counter(F.vf_src)) if len(F) else {},
               top_markets=[(CIDS[c][:10], round(v, 2), cands[CIDS[c]]["question"][:50]) for c, v in top],
               daily=daily.reset_index().to_dict("records"), seconds=round(time.time() - t_start))
    return res


def name_of(c):
    return f"{c['rule']}_{c['budget']}_{c['model']}_{c['period']}_{c['fills']}_{c.get('stress') or 'none'}"


def jobs(jobset):
    J = []
    if jobset == "repro":
        for per in ("report", "choice"):
            for fills in ("full", "partial"):
                for mo in ("P", "O"):
                    J.append(dict(rule="main", budget=200, model=mo, period=per, fills=fills, stress=""))
    elif jobset == "main":
        for per in ("report", "choice"):
            for b in (200, 1000, 5000, 20000):
                for mo in ("P", "O"):
                    J.append(dict(rule="add", budget=b, model=mo, period=per, fills="partial", stress=""))
    elif jobset == "stress":
        for b in (200, 1000, 5000, 20000):
            for mo in ("P", "O"):
                for st in ("thin", "adv", "thin_adv", "inlist"):
                    J.append(dict(rule="add", budget=b, model=mo, period="report", fills="partial", stress=st))
    elif jobset == "stress_check":      # audit numbers of the 200-USD main account (full fills, m = 1), to test my pick-off code
        for mo in ("P", "O"):
            for st in ("thin", "adv", "thin_adv", "inlist"):
                J.append(dict(rule="main", budget=200, model=mo, period="report", fills="full", stress=st))
    elif jobset == "stress120":
        for b in (200, 1000, 5000, 20000):
            for mo in ("P", "O"):
                for st in ("adv120", "thin_adv120"):
                    J.append(dict(rule="add", budget=b, model=mo, period="report", fills="partial", stress=st))
    elif jobset == "extra":             # exploratory sizes beyond the addendum (not part of the frozen set)
        for b in (50000, 100000, 250000):
            for mo in ("P", "O"):
                J.append(dict(rule="add", budget=b, model=mo, period="report", fills="partial", stress=""))
    elif jobset == "grid":              # exploratory grid for the "percent a day halves" sentence (not in the frozen set)
        for b in (300, 500, 750, 1500, 2000, 3000, 4000, 7500, 10000):
            for mo in ("P", "O"):
                J.append(dict(rule="add", budget=b, model=mo, period="report", fills="partial", stress=""))
    return J


if __name__ == "__main__":
    proc, nproc, jobset = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    allj = jobs(jobset)
    for n, c in enumerate(allj):
        if n % nproc != proc:
            continue
        nm = name_of(c); out = f"{ADD}/job_{nm}.json"
        if os.path.exists(out):
            continue
        r = run_account(c)
        json.dump(r, open(out, "w"), indent=1, default=float)
        print(nm, {k: (round(r[k], 3) if isinstance(r[k], float) else r[k]) for k in ("usd_per_day", "pct_per_day", "reward_per_day", "fill_result_per_day", "markets", "market_days", "fills", "capital_mean", "capital_peak", "seconds")}, flush=True)
