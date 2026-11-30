"""Step 7: eight variants (placements k0, k1, k2, half x fill models P, O), marks, nets per market-day, the choice on
26-27 November, the 200-dollar account on 28-29 November (and 26-27 for reference), the map and the checks.
usage: python3 -I s5_sim.py            (uses the complete days found under data/rewards_yield_map/build/)
Writes studies/gaps/rewards_yield_map/out/*.csv / *.json and data/rewards_yield_map/sim/*.parquet."""
import collections, datetime as dt, glob, json, math, os, sys, time
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
from multiprocessing import Pool

LAB = "/home/user/polymarket-lab"
sys.path.insert(0, LAB); sys.path.insert(0, LAB + "/studies/gaps/exchange_sweep_tapes")
from pmlab.stats import mean_se, ratio_cluster, wilson
from pmlab import gamma as pg
from families import raw_family

ROOT = LAB + "/data/rewards_yield_map"; BLD = ROOT + "/build"
RES = LAB + "/studies/gaps/rewards_yield_map/out"; SIM = ROOT + "/sim"
os.makedirs(RES, exist_ok=True); os.makedirs(SIM, exist_ok=True)
UTC = dt.timezone.utc
ALLDAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
CHOICE = ("2026-11-26", "2026-11-27"); REPORT = ("2026-11-28", "2026-11-29")
if os.environ.get("RYM_CODE_TEST"):           # code test only: account on 26 November alone
    CHOICE = ("2026-11-26", "2026-11-26")
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
BUDGET = 200.0
PLS = ("0", "1", "2", "h")
NSH = 3
t_start = time.time()

params = json.load(open(ROOT + "/params.json"))
cands = json.load(open(ROOT + "/candidates.json"))
gam = json.load(open(ROOT + "/gamma.json"))
CIDS = sorted(cands)


def complete(day):
    if not all(os.path.exists(f"{BLD}/qc_{day}.s{j}.json") for j in range(NSH)):
        return False
    if day == "2026-11-26" and not all(os.path.exists(f"{BLD}/full26.s{j}") for j in range(NSH)):
        return False
    return all(json.load(open(f"{BLD}/qc_{day}.s{j}.json"))["hours"] == 24 for j in range(NSH))


DAYS = []
for d in ALLDAYS:                      # complete days in order 26, 27, 28, 29
    if complete(d):
        DAYS.append(d)
    else:
        break
MISSING = [d for d in ALLDAYS if d not in DAYS]
print("complete days", DAYS, "missing", MISSING, flush=True)

# ---------------------------------------------------------------- load
parts = []
for d in DAYS:
    for j in range(NSH):
        f = f"{BLD}/min_{d}.s{j}.parquet"
        if os.path.exists(f):
            parts.append(pq.read_table(f).to_pandas())
D = pd.concat(parts, ignore_index=True).sort_values(["ci", "minute"]).reset_index(drop=True)
del parts
D["day"] = ((D.minute.values - M0) // 1440).astype(np.int16)
D["date"] = np.array(ALLDAYS + ["2026-11-30"])[D.day.values]
NMIN = 5 * 1440
MID = np.full((len(CIDS), NMIN), np.nan, np.float32)
for di, d in enumerate(ALLDAYS + ["2026-11-30"]):
    for j in range(NSH):
        f = f"{BLD}/mid_{d}.s{j}.npy"
        if os.path.exists(f) and (d in DAYS or (d == "2026-11-30" and len(DAYS) == 4)):
            cis = np.load(f"{BLD}/cis.s{j}.npy")
            MID[cis, di * 1440:(di + 1) * 1440] = np.load(f)
last_ts = {}
lastday = (DAYS + ["2026-11-30"])[-1] if len(DAYS) == 4 and all(os.path.exists(f"{BLD}/last_ts_2026-11-30.s{j}.json") for j in range(NSH)) else DAYS[-1]
for j in range(NSH):
    f = f"{BLD}/last_ts_{lastday}.s{j}.json"
    if os.path.exists(f):
        last_ts.update({int(k): v / 1000.0 for k, v in json.load(open(f)).items()})
MD_ALL = pd.concat([pd.read_parquet(f"{BLD}/md_{d}.s{j}.parquet") for d in DAYS for j in range(NSH)], ignore_index=True)
print("in-universe market-minutes", len(D), "markets", D.ci.nunique(), flush=True)


# ---------------------------------------------------------------- market facts
def ep(s):
    if not s:
        return None
    s = s.replace(" ", "T")
    if s.endswith("+00"):
        s += ":00"
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


END_IDX = 4 * 1440 + 300              # 2026-11-30 05:00 UTC
M = {}
fam_count = collections.Counter()
for ci, c in enumerate(CIDS):
    g = gam.get(c) or {}
    cd = cands[c]
    tags = g.get("tags") or []
    q = cd["question"] or g.get("question") or ""
    if "Ornn" in q:
        fam = "ornn-gpu"
    elif g:
        fam = raw_family({"slug": g.get("slug"), "tags": tags, "family": pg.family({"slug": g.get("slug"), "tags": [{"slug": t} for t in tags]}),
                          "sportsMarketType": g.get("sportsMarketType")})
    else:
        fam = "unknown"
    final = None
    if g.get("closed"):
        op = pg.jfield(g.get("outcomePrices"))
        tk = pg.jfield(g.get("clobTokenIds")) or []
        if isinstance(op, list) and len(op) == 2 and sorted(op) == ["0", "1"]:
            f0 = float(op[0])
            if tk and tk[0] != cd["tokens"][0]:
                f0 = 1.0 - f0
            final = f0
    seg = MID[ci, :END_IDX + 1]
    okk = np.flatnonzero(~np.isnan(seg))
    endmark = float(seg[okk[-1]]) if len(okk) else None
    vf = final if final is not None else endmark
    p0 = None
    M[ci] = dict(event=str(g.get("event_id") or cd.get("event_id") or c), fam=fam, final=final, endmark=endmark, vf=vf,
                 closed=ep(g.get("closedTime")), last=last_ts.get(ci, 0.0), q=q, slug=g.get("slug") or cd["slug"],
                 vol24=(cd["vol24_new"] if cd["vol24_new"] is not None else cd["vol24_old"]))
D["event"] = D.ci.map(lambda i: M[i]["event"]).values
D["fam"] = D.ci.map(lambda i: M[i]["fam"]).values
GROUPS = {ci: idx for ci, idx in D.groupby("ci").indices.items()}
COLS = {c: D[c].values for c in D.columns if D[c].dtype != object}


# ---------------------------------------------------------------- one-minute transition (weather s4_sim.step, prices in 0.001 units)
def step(state, model_o, size, qb, qa, in_both, in_bid, in_ask, sh_both, sh_bid, sh_ask, mb0, mb1, ma0, ma1, R):
    net = state[0] - state[1]
    if net == 0:
        if not in_both:
            return 0.0, 0.0, ()
        bl = al = True
    elif net > 0:
        if not in_ask:
            return 0.0, 0.0, ()
        bl, al = False, True
    else:
        if not in_bid:
            return 0.0, 0.0, ()
        bl, al = True, False
    pb = qb / 1000.0; pn = (1000.0 - qa) / 1000.0
    cap = size * ((pb if bl else 0.0) + (pn if al else 0.0)) + state[4]
    if model_o:
        fb0 = bl and mb0 <= qb; fa0 = al and ma0 >= qa
    else:
        fb0 = bl and mb0 < qb; fa0 = al and ma0 > qa
    lb = bl and not fb0; la = al and not fa0
    sh = sh_both if (lb and la) else sh_bid if lb else sh_ask if la else 0.0
    state[6] = 1 if (lb and la) else 2 if lb else 3 if la else 0
    inc = R / 1440.0 * sh
    if model_o:
        fb1 = lb and mb1 <= qb; fa1 = la and ma1 >= qa
    else:
        fb1 = lb and mb1 < qb; fa1 = la and ma1 > qa
    fills = []
    if fb0: fills.append((0, pb, size, 0))
    if fa0: fills.append((1, pn, size, 0))
    if fb1: fills.append((0, pb, size, 1))
    if fa1: fills.append((1, pn, size, 1))
    for side, p, z, _ in fills:
        state[side] += z
        if state[3] == 0 or state[2] == side:
            state[2] = side; state[3] += z; state[4] += z * p
        else:
            m = min(z, state[3]); state[5] += m
            state[4] -= state[4] * m / state[3]; state[3] -= m
            if z > m:
                state[2] = side; state[3] = z - m; state[4] = (z - m) * p
            elif state[3] <= 1e-9:
                state[3] = 0.0; state[4] = 0.0
    return inc, cap, fills


def run_variant(arg):
    k, model_o = arg
    c = COLS
    n = len(D)
    inc = np.zeros(n); cap = np.zeros(n); quoted = np.zeros(n, bool); incS = np.zeros(n)
    fills = []; pairs = 0.0
    qb_, qa_ = c[f"qb{k}"], c[f"qa{k}"]
    ib, ibd, ia = c[f"in_both{k}"], c[f"in_bid{k}"], c[f"in_ask{k}"]
    s2, sb, sa = c[f"sh_both{k}"], c[f"sh_bid{k}"], c[f"sh_ask{k}"]
    t2, tb, ta = c[f"sh1_both{k}"], c[f"sh1_bid{k}"], c[f"sh1_ask{k}"]
    cand = c["valid_q"] & (ib | ibd | ia)
    msz, mb0, mb1, ma0, ma1, R, mn = c["msz"], c["minbid0"], c["minbid1"], c["maxask0"], c["maxask1"], c["R"], c["minute"]
    for ci, idx in GROUPS.items():
        st = [0.0, 0.0, 0, 0.0, 0.0, 0.0, 0]
        for i in idx[cand[idx]]:
            a, cp, fl = step(st, model_o, float(msz[i]), float(qb_[i]), float(qa_[i]), ib[i], ibd[i], ia[i], float(s2[i]), float(sb[i]),
                             float(sa[i]), mb0[i], mb1[i], ma0[i], ma1[i], float(R[i]))
            if cp > 0:
                quoted[i] = True; cap[i] = cp; inc[i] = a
                if st[6]:
                    incS[i] = R[i] / 1440.0 * (t2[i] if st[6] == 1 else tb[i] if st[6] == 2 else ta[i])
                for side, p, z, half in fl:
                    fills.append((ci, int(mn[i]), side, p, z, half, i))
        pairs += st[5]
    F = pd.DataFrame(fills, columns=["ci", "minute", "side", "price", "size", "half", "row"])
    return inc, incS, cap, quoted, F, pairs


def mark_fills(F):
    cols = ["pnl", "ps", "m5", "m30", "m120", "date", "event", "final", "vf_src"]
    if len(F) == 0:
        for col in cols:
            F[col] = []
        return F
    F["date"] = np.array(ALLDAYS + ["2026-11-30"])[((F.minute.values - M0) // 1440).astype(int)]
    F["event"] = F.ci.map(lambda i: M[i]["event"]).values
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
    F["final"] = [M[i]["final"] if M[i]["final"] is not None else np.nan for i in F.ci.values]
    return F


# ---------------------------------------------------------------- variants
VARS = [(k, mo) for k in PLS for mo in (False, True)]
NAMES = {(k, mo): f"{'k' + k if k != 'h' else 'half'}{'O' if mo else 'P'}" for k, mo in VARS}
with Pool(4) as pool:
    outs = pool.map(run_variant, VARS)
VAR = {}
for (k, mo), (inc, incS, cap, quoted, F, pairs) in zip(VARS, outs):
    VAR[NAMES[(k, mo)]] = dict(k=k, mo=mo, inc=inc, incS=incS, cap=cap, quoted=quoted, F=mark_fills(F), pairs=pairs)
    print(NAMES[(k, mo)], "fills", len(F), round(time.time() - t_start), "s", flush=True)
del outs

UMD = D.groupby(["ci", "date"]).agg(event=("event", "first"), fam=("fam", "first"), R=("R", "first"), msz=("msz", "first"),
                                    v=("v", "first")).reset_index()     # every universe market-day


def market_days(v):
    d = pd.DataFrame({"ci": D.ci.values, "date": D.date.values, "inc": v["inc"], "incS": v["incS"], "q": v["quoted"], "cap": v["cap"]})
    g = d.groupby(["ci", "date"]).agg(raw=("inc", "sum"), rawS=("incS", "sum"), qmin=("q", "sum"), capmin=("cap", "sum")).reset_index()
    g = UMD.merge(g, on=["ci", "date"], how="left")
    F = v["F"]
    if len(F):
        pf = F.groupby(["ci", "date"]).agg(pnl=("pnl", "sum"), fills=("pnl", "size")).reset_index()
        g = g.merge(pf, on=["ci", "date"], how="left")
    else:
        g["pnl"] = 0.0; g["fills"] = 0
    g = g.fillna({"raw": 0.0, "rawS": 0.0, "qmin": 0, "capmin": 0.0, "pnl": 0.0, "fills": 0})
    g["reward"] = np.where(g.raw >= 1.0, g.raw, 0.0)
    g["rewardS"] = np.where(g.rawS >= 1.0, g.rawS, 0.0)
    g["net"] = g.reward + g.pnl
    g["capday"] = g.capmin / 1440.0
    return g


def cl(g, col, den=None):
    if not len(g):
        return float("nan"), float("nan"), float("nan")
    e = g.groupby("event").agg(num=(col, "sum"), n=(col, "size"), den=(den or col, "sum"))
    return ratio_cluster(e.num.tolist(), (e.den if den else e.n).tolist())


def fill_stats(Fx):
    out = {}
    if not len(Fx):
        return out
    e = Fx.groupby("event").agg(pnl=("pnl", "sum"), sh=("size", "sum"))
    r, _, t = ratio_cluster(e.pnl.tolist(), e.sh.tolist())
    out.update(settle_or_end_ps=r, settle_or_end_t=t)
    for X in (5, 30, 120):
        ok = Fx[~Fx[f"m{X}"].isna()]
        if len(ok):
            ee = ok.assign(vv=ok[f"m{X}"] * ok["size"]).groupby("event").agg(vv=("vv", "sum"), sh=("size", "sum"))
            r, _, t = ratio_cluster(ee.vv.tolist(), ee.sh.tolist())
        else:
            r = t = float("nan")
        out[f"m{X}_ps"] = r; out[f"m{X}_t"] = t; out[f"m{X}_missing"] = int(len(Fx) - len(ok))
    return out


def summarize(name, v, g, lo, hi):
    gg = g[(g.date >= lo) & (g.date <= hi)]
    F = v["F"]; Fx = F[(F.date >= lo) & (F.date <= hi)] if len(F) else F
    msk = (D.date.values >= lo) & (D.date.values <= hi)
    mean, se, t = cl(gg, "net")
    out = dict(variant=name, period=f"{lo}..{hi}", market_days=int(len(gg)), markets=int(gg.ci.nunique()), events=int(gg.event.nunique()),
               quoted_market_days=int((gg.qmin > 0).sum()), reward_per_md=cl(gg, "reward")[0], fill_result_per_md=cl(gg, "pnl")[0],
               net_per_md=mean, se=se, t_event=t, reward_total=float(gg.reward.sum()), reward_raw_total=float(gg.raw.sum()),
               reward_removed_1usd=float((gg.raw - gg.reward).sum()), reward_one_maker_total=float(gg.rewardS.sum()),
               fill_result_total=float(gg.pnl.sum()), net_total=float(gg.net.sum()), capital_days=float(gg.capday.sum()),
               net_per_capday=cl(gg[gg.capday > 0], "net", "capday")[0] if (gg.capday > 0).any() else float("nan"),
               fills=int(len(Fx)), fill_shares=float(Fx["size"].sum()) if len(Fx) else 0.0,
               md_under_1usd_share=float((gg.raw < 1.0).mean()) if len(gg) else float("nan"))
    out.update(fill_stats(Fx))
    return out


G = {name: market_days(v) for name, v in VAR.items()}
rows = []
for name, v in VAR.items():
    for lo, hi in (CHOICE, REPORT, (ALLDAYS[0], ALLDAYS[-1])):
        if lo in DAYS:
            s = summarize(name, v, G[name], lo, hi); s["pairs_shares_all"] = v["pairs"]; rows.append(s)
S = pd.DataFrame(rows)
S.to_csv(f"{RES}/variants.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
print(S[["variant", "period", "market_days", "quoted_market_days", "reward_per_md", "fill_result_per_md", "net_per_md", "t_event", "fills"]].to_string(index=False), flush=True)
for name, g in G.items():
    pq.write_table(pa.Table.from_pandas(g.astype({"ci": np.int32, "qmin": np.int64, "fills": np.int64}), preserve_index=False), f"{SIM}/md_{name}.parquet")

# ---------------------------------------------------------------- choice on 26-27 November (model P)
choice = {}
for k in PLS:
    nm = NAMES[(k, False)]
    gg = G[nm][(G[nm].date >= CHOICE[0]) & (G[nm].date <= CHOICE[1])]
    choice[nm] = float(gg.net.mean()) if len(gg) else float("nan")
chosen = max(choice, key=lambda x: choice[x] if choice[x] == choice[x] else -1e18)
ck = VAR[chosen]["k"]
gch = G[chosen][(G[chosen].date >= CHOICE[0]) & (G[chosen].date <= CHOICE[1])]
famnet = gch.groupby("fam").net.sum()
excluded = sorted(f for f, x in famnet.items() if x < 0)
print("choice-period net per md (P):", {k: round(x, 4) for k, x in choice.items()}, "-> chosen", chosen, "excluded families", excluded, flush=True)

# ---------------------------------------------------------------- universe test (reporting period, chosen placement, model P)
ut = {}
if REPORT[0] in DAYS:
    gr = G[chosen][(G[chosen].date >= REPORT[0]) & (G[chosen].date <= REPORT[1])]
    m_, se_, t_ = cl(gr, "net")
    ut = dict(placement=chosen, mean_net_per_md=m_, se=se_, t_event=t_, market_days=int(len(gr)), events=int(gr.event.nunique()),
              reward_per_md=float(gr.reward.mean()), fill_result_per_md=float(gr.pnl.mean()))
print("universe test", ut, flush=True)

# ---------------------------------------------------------------- the 200-dollar account
by_minute = collections.defaultdict(list)
for i, m in enumerate(COLS["minute"]):
    by_minute[int(m)].append(i)
FAMV = D.fam.values


def account(model_o, lo, hi):
    c = COLS; k = ck
    m_lo = M0 + ALLDAYS.index(lo) * 1440; m_hi = M0 + (ALLDAYS.index(hi) + 1) * 1440
    held = {}; stash = {}; locked = {}
    inc_md = collections.defaultdict(float); fills = []; quoted_md = set(); pairs = 0.0; used_hist = []
    excl = set(excluded)
    for m in range(m_lo, m_hi):
        now = m * 60.0
        rows = {int(c["ci"][i]): i for i in by_minute.get(m, ()) if FAMV[i] not in excl}
        for ci in [x for x, (cost, rel) in locked.items() if rel is not None and rel <= now]:
            del locked[ci]; st = stash.pop(ci, None)
            if st is not None:
                pairs += st[5]
        for ci in list(held):
            if ci not in rows:
                st = held.pop(ci)
                if st[3] > 0:
                    stash[ci] = st; locked[ci] = (st[4], M[ci]["closed"])
                else:
                    pairs += st[5]
        used = sum(c["msz"][rows[ci]] * 1.0 for ci in held) + sum(x[0] for x in locked.values())
        free = BUDGET - used
        cand = []
        for ci, i in rows.items():
            if ci in held:
                continue
            if ci in stash:
                cand.append((1e18, ci, i))
            elif c["valid_q"][i] and c[f"in_both{k}"][i]:
                est = c["R"][i] * c[f"sh0_{k}"][i] / max(float(c["msz"][i]), 1.0)
                if est > 0:
                    cand.append((est, ci, i))
        cand.sort(key=lambda x: (-x[0], x[1]))
        for score, ci, i in cand:
            need = float(c["msz"][i])
            if ci in stash:
                lock = locked.get(ci, (0.0, None))[0]
                if need <= free + lock + 1e-9:
                    locked.pop(ci, None); held[ci] = stash.pop(ci); free += lock - need
            elif need <= free + 1e-9:
                held[ci] = [0.0, 0.0, 0, 0.0, 0.0, 0.0, 0]; free -= need
        used_hist.append(BUDGET - free)
        for ci, st in held.items():
            i = rows[ci]
            if not c["valid_q"][i]:
                continue
            a, cp, fl = step(st, model_o, float(c["msz"][i]), float(c[f"qb{k}"][i]), float(c[f"qa{k}"][i]), c[f"in_both{k}"][i], c[f"in_bid{k}"][i],
                             c[f"in_ask{k}"][i], float(c[f"sh_both{k}"][i]), float(c[f"sh_bid{k}"][i]), float(c[f"sh_ask{k}"][i]),
                             c["minbid0"][i], c["minbid1"][i], c["maxask0"][i], c["maxask1"][i], float(c["R"][i]))
            if cp > 0:
                day = ALLDAYS[(m - M0) // 1440]
                inc_md[(ci, day)] += a; quoted_md.add((ci, day))
                for side, p, z, half in fl:
                    fills.append((ci, m, side, p, z, half, i))
    for st in list(held.values()) + list(stash.values()):
        pairs += st[5]
    F = mark_fills(pd.DataFrame(fills, columns=["ci", "minute", "side", "price", "size", "half", "row"]))
    rw = pd.DataFrame([(ci, d, x) for (ci, d), x in inc_md.items()], columns=["ci", "date", "raw"])
    rw["reward"] = np.where(rw.raw >= 1.0, rw.raw, 0.0)
    days = [d for d in ALLDAYS if lo <= d <= hi]
    daily = pd.DataFrame({"date": days}).set_index("date")
    daily["reward"] = rw.groupby("date").reward.sum().reindex(days).fillna(0.0) if len(rw) else 0.0
    daily["reward_before_1usd_rule"] = rw.groupby("date").raw.sum().reindex(days).fillna(0.0) if len(rw) else 0.0
    daily["fill_result"] = (F.groupby("date").pnl.sum() if len(F) else pd.Series(dtype=float)).reindex(days).fillna(0.0)
    daily["fills"] = (F.groupby("date").size() if len(F) else pd.Series(dtype=float)).reindex(days).fillna(0).astype(int)
    daily["net"] = daily.reward + daily.fill_result
    return dict(fill_model="O" if model_o else "P", placement=chosen, period=f"{lo}..{hi}", days=len(days),
                usd_per_day=float(daily.net.mean()), pct_per_day=float(daily.net.mean() / BUDGET * 100),
                reward_per_day=float(daily.reward.mean()), fill_result_per_day=float(daily.fill_result.mean()),
                markets=len({ci for ci, _ in quoted_md}), market_days=len(quoted_md), fills=int(len(F)), pairs_completed_shares=float(pairs),
                worst_day=float(daily.net.min()), mean_capital_used=float(np.mean(used_hist)) if used_hist else 0.0,
                reward_removed_1usd=float((rw.raw - rw.reward).sum()) if len(rw) else 0.0,
                fill_value_sources=dict(collections.Counter(F.vf_src)) if len(F) else {},
                daily=daily.reset_index().to_dict("records")), F, rw


ACC = {}
for lo, hi, lab in ((CHOICE[0], CHOICE[1], "choice"), (REPORT[0], REPORT[1], "report")):
    if hi not in DAYS:
        continue
    for mo in (False, True):
        r, F, rw = account(mo, lo, hi)
        ACC[f"{lab}_{'O' if mo else 'P'}"] = r
        F.to_csv(f"{RES}/account_fills_{lab}_{'O' if mo else 'P'}.csv", index=False)
        rw.to_csv(f"{RES}/account_reward_{lab}_{'O' if mo else 'P'}.csv", index=False)
        print("ACCOUNT", lab, r["fill_model"], {k2: r[k2] for k2 in ("usd_per_day", "pct_per_day", "reward_per_day", "fill_result_per_day", "markets",
                                                                     "market_days", "fills", "pairs_completed_shares", "worst_day")}, flush=True)
json.dump(ACC, open(f"{RES}/account.json", "w"), indent=1, default=float)

# ---------------------------------------------------------------- verdict
verdict, why = "INCONCLUSIVE", []
if MISSING:
    why.append(f"reporting period incomplete: missing days {MISSING}")
elif "report_P" in ACC:
    aP, aO = ACC["report_P"], ACC["report_O"]
    rew = min(aP["reward_per_day"], aO["reward_per_day"])
    cond = dict(net_P_positive=aP["usd_per_day"] > 0, net_O_positive=aO["usd_per_day"] > 0,
                reward_at_least_1usd_day=(aP["reward_per_day"] >= 1.0 and aO["reward_per_day"] >= 1.0),
                universe_net_positive=ut["mean_net_per_md"] > 0, universe_t_above_2=ut["t_event"] > 2, universe_md_at_least_100=ut["market_days"] >= 100)
    why.append(cond)
    if all(cond.values()):
        verdict = "CANDIDATE"
    elif (aP["usd_per_day"] < 0 and aO["usd_per_day"] < 0) or (aP["reward_per_day"] < 1.0 and aO["reward_per_day"] < 1.0):
        verdict = "NO EDGE"
json.dump(dict(verdict_before_checks=verdict, why=why, chosen=chosen, choice_net_per_md=choice, excluded_families=excluded,
               universe_test=ut, days=DAYS, missing=MISSING), open(f"{RES}/verdict.json", "w"), indent=1, default=str)
print("VERDICT (before the print check)", verdict, why, flush=True)

# ---------------------------------------------------------------- the map
md_all = MD_ALL.copy()
uni_md = UMD.copy()
uni_md["rate_class"] = pd.cut(uni_md.R, [20 - 1e-9, 50, 200, 1e12], labels=["20-50", "50-200", ">200"], right=False).astype(str)
vol = uni_md.ci.map(lambda i: M[i]["vol24"] if M[i]["vol24"] is not None else np.nan)
uni_md["vol_class"] = pd.cut(vol, [-1, 1e3, 1e4, 1e5, 1e15], labels=["<1k", "1k-10k", "10k-100k", ">=100k"], right=False).astype(str)
uni_md["quiet_pool"] = (uni_md.R >= 100) & (vol < 5000)
uni_md["msz_class"] = uni_md.msz.astype(int).astype(str)
compS = pd.DataFrame({"ci": D.ci.values, "date": D.date.values, "comp": D["comp0"].values, "vs": D.valid_s.values})
compS = compS[compS.vs & ~np.isnan(compS.comp)]
comp_mkt = compS.groupby("ci").comp.median()
comp_md = compS.groupby(["ci", "date"]).comp.median().rename("comp_med").reset_index()
uni_md = uni_md.merge(comp_md, on=["ci", "date"], how="left")
shS = pd.DataFrame({"ci": D.ci.values, "date": D.date.values, "sh": D[f"sh_both{ck}"].values, "sh1": D[f"sh1_both{ck}"].values,
                    "ok": D.valid_s.values & D[f"in_both{ck}"].values})
shS = shS[shS.ok].groupby(["ci", "date"]).agg(share_med=("sh", "median"), share1_med=("sh1", "median")).reset_index()
uni_md = uni_md.merge(shS, on=["ci", "date"], how="left")
for name in VAR:
    g = G[name][["ci", "date", "reward", "rewardS", "raw", "pnl", "net", "capday", "fills", "qmin"]].rename(columns=lambda x: x if x in ("ci", "date") else f"{x}__{name}")
    uni_md = uni_md.merge(g, on=["ci", "date"], how="left")
uni_md.to_csv(f"{RES}/universe_market_days.csv", index=False)


def group_table(col, lo=ALLDAYS[0], hi=ALLDAYS[-1]):
    u = uni_md[(uni_md.date >= lo) & (uni_md.date <= hi)]
    out = []
    for key, gg in u.groupby(col):
        row = {col: key, "market_days": len(gg), "markets": gg.ci.nunique(), "events": gg.event.nunique(),
               "pool_per_day_usd": float(gg.R.sum() / max(gg.date.nunique(), 1)), "comp_score_median": float(gg.comp_med.median()),
               "share_C_median": float(gg.share_med.median()), "share_Cprime_median": float(gg.share1_med.median()),
               "msz_median": float(gg.msz.median())}
        for nm in (chosen, chosen[:-1] + "O"):
            row[f"reward_C_per_md__{nm}"] = float(gg[f"reward__{nm}"].mean()); row[f"reward_Cprime_per_md__{nm}"] = float(gg[f"rewardS__{nm}"].mean())
            row[f"share_md_under_1usd__{nm}"] = float((gg[f"raw__{nm}"] < 1).mean())
            row[f"fills_per_md__{nm}"] = float(gg[f"fills__{nm}"].mean())
        for nm in VAR:
            e = gg.groupby("event").agg(n=(f"net__{nm}", "sum"), c=("ci", "size"))
            r, se_, t_ = ratio_cluster(e.n.tolist(), e.c.tolist())
            row[f"net_per_md__{nm}"] = r; row[f"t__{nm}"] = t_
            cd = gg[f"capday__{nm}"].sum()
            row[f"net_per_capday__{nm}"] = float(gg[f"net__{nm}"].sum() / cd) if cd > 0 else float("nan")
        Fx = VAR[chosen]["F"]
        Fx = Fx[(Fx.date >= lo) & (Fx.date <= hi)]
        keys = set(zip(gg.ci, gg.date))
        Fx = Fx[[(a, b) in keys for a, b in zip(Fx.ci, Fx.date)]] if len(Fx) else Fx
        fs = fill_stats(Fx)
        for X in ("m5", "m30", "m120"):
            row[f"{X}_ps__{chosen}"] = fs.get(f"{X}_ps"); row[f"{X}_t__{chosen}"] = fs.get(f"{X}_t")
        row[f"settle_or_end_ps__{chosen}"] = fs.get("settle_or_end_ps"); row[f"settle_or_end_t__{chosen}"] = fs.get("settle_or_end_t")
        out.append(row)
    return pd.DataFrame(out)


for col in ("fam", "rate_class", "vol_class", "msz_class", "quiet_pool"):
    for lab, lo, hi in (("all", ALLDAYS[0], ALLDAYS[-1]), ("choice", *CHOICE), ("report", *REPORT)):
        tb_ = group_table(col, lo, hi)
        tb_.to_csv(f"{RES}/map_{col}_{lab}.csv", index=False)
# per market
pm = []
for ci, gg in uni_md.groupby("ci"):
    row = {"ci": ci, "cid": CIDS[ci], "question": M[ci]["q"][:90], "fam": M[ci]["fam"], "event": M[ci]["event"], "market_days": len(gg),
           "pool_per_day": float(gg.R.mean()), "msz": float(gg.msz.iloc[0]), "comp_median": float(comp_mkt.get(ci, np.nan)),
           "resolved": M[ci]["final"] is not None}
    for nm in VAR:
        row[f"net__{nm}"] = float(gg[f"net__{nm}"].sum()); row[f"reward__{nm}"] = float(gg[f"reward__{nm}"].sum())
        row[f"rewardS__{nm}"] = float(gg[f"rewardS__{nm}"].sum()); row[f"pnl__{nm}"] = float(gg[f"pnl__{nm}"].sum())
        row[f"capday__{nm}"] = float(gg[f"capday__{nm}"].sum()); row[f"fills__{nm}"] = float(gg[f"fills__{nm}"].sum())
    pm.append(row)
PM = pd.DataFrame(pm)
PM.to_csv(f"{RES}/map_market.csv", index=False)
# top 20 by net per dollar of capital-day in the choice period (chosen placement, P) and their reporting period
uc = uni_md[(uni_md.date >= CHOICE[0]) & (uni_md.date <= CHOICE[1])].groupby("ci").agg(net=(f"net__{chosen}", "sum"), cd=(f"capday__{chosen}", "sum"))
uc = uc[uc.cd > 0]; uc["npd"] = uc.net / uc.cd
top = uc.sort_values("npd", ascending=False).head(20)
ur = uni_md[(uni_md.date >= REPORT[0]) & (uni_md.date <= REPORT[1])].groupby("ci").agg(net_r=(f"net__{chosen}", "sum"), cd_r=(f"capday__{chosen}", "sum"),
                                                                                       rew_r=(f"reward__{chosen}", "sum"), pnl_r=(f"pnl__{chosen}", "sum"),
                                                                                       md_r=("R", "size"))
top = top.join(ur, how="left")
top["question"] = [M[i]["q"][:70] for i in top.index]; top["fam"] = [M[i]["fam"] for i in top.index]
top.to_csv(f"{RES}/top20_choice.csv")

# ---------------------------------------------------------------- checks
chk = {}
allsh = [D[f"sh_both{k}"].values for k in PLS] + [D[f"sh_bid{k}"].values for k in PLS] + [D[f"sh_ask{k}"].values for k in PLS]
chk["share_range"] = [float(min(np.nanmin(x) for x in allsh)), float(max(np.nanmax(x) for x in allsh))]
mx = 0.0
for name, g in G.items():
    mx = max(mx, float((g.raw / g.R).max()))
chk["max_reward_over_rate_market_day"] = mx
qcs = [json.load(open(f"{BLD}/qc_{d}.s{j}.json")) for d in DAYS for j in range(NSH)]
chk["book_gate"] = dict(instants=sum(q["instants"] for q in qcs), valid_pct_all_known=sum(q["valid_pct"] * q["instants"] for q in qcs) / max(sum(q["instants"] for q in qcs), 1),
                        mismatch_pct=sum(q["qc_mismatch_pct"] * q["instants"] for q in qcs) / max(sum(q["instants"] for q in qcs), 1),
                        unknown_pct=sum(q["unknown_pct"] * q["instants"] for q in qcs) / max(sum(q["instants"] for q in qcs), 1),
                        invalid_quote_minutes_in_universe_pct=float(100 * (1 - D.valid_q.mean())),
                        invalid_sample_instants_in_universe_pct=float(100 * (1 - D.valid_s.mean())))
ps = collections.Counter()
for q in qcs:
    ps.update(q["print_side"])
chk["print_side"] = dict(ps)
Fw = VAR[NAMES[(ck, True)]]["F"]
Fw = Fw[~Fw.final.isna()] if len(Fw) else Fw
if len(Fw):
    yb = Fw[(Fw.side == 0) & (Fw.price >= 0.40) & (Fw.price <= 0.60)]
    nb = Fw[(Fw.side == 1) & (Fw.price >= 0.40) & (Fw.price <= 0.60)]
    won = np.concatenate([yb.final.values, 1 - nb.final.values])
    chk["win_rate_fills_040_060_resolved"] = dict(placement_model=NAMES[(ck, True)], yes_fills=int(len(yb)), no_fills=int(len(nb)),
                                                  win_rate=float(won.mean()) if len(won) else None,
                                                  wilson=wilson(int(won.sum()), int(len(won))) if len(won) else None,
                                                  mean_price=float(np.concatenate([yb.price.values, nb.price.values]).mean()) if len(won) else None,
                                                  events=int(pd.concat([yb.event, nb.event]).nunique()))
else:
    chk["win_rate_fills_040_060_resolved"] = "no resolved fills"
src = collections.Counter()
for v in VAR.values():
    if len(v["F"]):
        src.update(v["F"].vf_src)
chk["fill_value_sources_all_variants"] = dict(src)
chk["markets_resolved_in_universe"] = int(sum(1 for ci in UMD.ci.unique() if M[ci]["final"] is not None))
chk["markets_in_universe"] = int(UMD.ci.nunique())
chk["look_ahead"] = "quotes at t_m use the book visible at t_m (receive time); sample at t_m+30 s; params of day D from snapshots with start_date <= D"
pool_old = UMD.merge(pd.DataFrame([(CIDS.index(c), d, p["src"]) for c, per in params.items() for d, p in per.items()], columns=["ci", "date", "src"]),
                     on=["ci", "date"], how="left")
chk["universe"] = dict(market_days=int(len(UMD)), markets=int(UMD.ci.nunique()), events=int(UMD.event.nunique()),
                       pool_per_day={d: float(UMD[UMD.date == d].R.sum()) for d in DAYS},
                       share_pool_on_old_snapshot={d: float(pool_old[(pool_old.date == d) & (pool_old.src == "old")].R.sum() / max(pool_old[pool_old.date == d].R.sum(), 1e-9)) for d in DAYS},
                       market_days_by_day={d: int((UMD.date == d).sum()) for d in DAYS},
                       rate20_market_days_failing_cost=int(((MD_ALL.cost > 200) | MD_ALL.cost.isna()).sum()),
                       rate20_market_days_seen=int(len(MD_ALL)))
json.dump(chk, open(f"{RES}/checks.json", "w"), indent=1, default=float)
print("CHECKS", json.dumps(chk, indent=1, default=float), flush=True)
json.dump({ci: {"fam": M[ci]["fam"], "event": M[ci]["event"], "final": M[ci]["final"]} for ci in UMD.ci.unique().tolist()},
          open(f"{RES}/universe_markets.json", "w"))
print("seconds", round(time.time() - t_start), flush=True)
