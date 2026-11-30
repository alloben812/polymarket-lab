"""RND1-01 account engine: the account part of rewards_yield_map/s5_sim.py (functions step, mark_fills, account, market facts M)
with a quote mask (gate), stress (a) `no_thin` and stress (b) `adverse` of the audit (audit/a8_account.py), and logs.
Import-only module; c4_run.py drives it. Placement half band, families excluded as in the main run."""
import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import collections, datetime as dt, json, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq

ROOT = LAB + "/data/rewards_yield_map"; BLD = ROOT + "/build"
MAIN_OUT = LAB + "/studies/gaps/rewards_yield_map/out"
UTC = dt.timezone.utc
ALLDAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
T0S = M0 * 60
BUDGET = 200.0
NSH = 3
NMIN = 5 * 1440
END_IDX = 4 * 1440 + 300

cands = json.load(open(ROOT + "/candidates.json"))
gam = json.load(open(ROOT + "/gamma.json"))
CIDS = sorted(cands)
UM = json.load(open(MAIN_OUT + "/universe_markets.json"))
VERD = json.load(open(MAIN_OUT + "/verdict.json"))
EXCLUDED = set(VERD["excluded_families"])
COLS_NEEDED = ["ci", "minute", "R", "msz", "valid_q", "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh",
               "sh0_h", "minbid0", "minbid1", "maxask0", "maxask1", "nprint"]


def ep(s):
    if not s:
        return None
    s = s.replace(" ", "T")
    if s.endswith("+00"):
        s += ":00"
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ---------------------------------------------------------------- market facts (as s5_sim.py)
MID = np.full((len(CIDS), NMIN), np.nan, np.float32)
for di, d in enumerate(ALLDAYS + ["2026-11-30"]):
    for j in range(NSH):
        cis = np.load(f"{BLD}/cis.s{j}.npy")
        MID[cis, di * 1440:(di + 1) * 1440] = np.load(f"{BLD}/mid_{d}.s{j}.npy")
LAST = {}
for j in range(NSH):
    LAST.update({int(k): v / 1000.0 for k, v in json.load(open(f"{BLD}/last_ts_2026-11-30.s{j}.json")).items()})
M = {}
for ci_s, info in UM.items():
    ci = int(ci_s); c = CIDS[ci]; g = gam.get(c) or {}; cd = cands[c]
    final = info["final"]
    final = None if final is None or (isinstance(final, float) and np.isnan(final)) else float(final)
    seg = MID[ci, :END_IDX + 1]
    okk = np.flatnonzero(~np.isnan(seg))
    endmark = float(seg[okk[-1]]) if len(okk) else None
    vf = final if final is not None else endmark
    M[ci] = dict(event=str(info["event"]), fam=info["fam"], final=final, endmark=endmark, vf=vf, closed=ep(g.get("closedTime")),
                 last=LAST.get(ci, 0.0))


# ---------------------------------------------------------------- one-minute transition (s5_sim.step, verbatim)
def apply_fill(state, side, p, z):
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
        apply_fill(state, side, p, z)
    return inc, cap, fills


def mark_fills(F):
    """s5_sim.mark_fills: value of each fill (pnl, in USD) at settlement, else the end mark, else the 120-minute mark."""
    if len(F) == 0:
        for col in ["pnl", "ps", "m120", "date", "event", "final", "vf_src"]:
            F[col] = []
        return F
    F["date"] = np.array(ALLDAYS + ["2026-11-30"])[((F.minute.values - M0) // 1440).astype(int)]
    F["event"] = F.ci.map(lambda i: M[i]["event"]).values
    out = np.full(len(F), np.nan)
    for n, (ci, mnt, side, p) in enumerate(zip(F.ci.values, F.minute.values, F.side.values, F.price.values)):
        j = int(mnt - M0) + 1 + 120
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
    F["m120"] = out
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


# ---------------------------------------------------------------- data of a period
class Period:
    def __init__(self, lo, hi, comp_med):
        self.lo, self.hi = lo, hi
        self.days = [d for d in ALLDAYS if lo <= d <= hi]
        parts = [pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=COLS_NEEDED).to_pandas() for d in self.days for j in range(NSH)]
        D = pd.concat(parts, ignore_index=True); del parts
        self.n = len(D)
        self.ci = D.ci.values.astype(np.int32)
        self.minute = D.minute.values.astype(np.int64)
        self.c = {k: D[k].values for k in COLS_NEEDED if k not in ("ci", "minute")}
        self.c["ci"] = self.ci; self.c["minute"] = self.minute
        self.day = ((self.minute - M0) // 1440).astype(np.int16)
        famcache = {ci: M[ci]["fam"] for ci in np.unique(self.ci)}
        self.famv = np.array([famcache[c] for c in self.ci], dtype=object)
        self.excl_fam = np.isin(self.famv, list(EXCLUDED))
        date = np.array(ALLDAYS)[self.day]
        self.date = date
        df = pd.DataFrame({"ci": self.ci, "date": date})
        cmf = pd.DataFrame([(k[0], k[1], v) for k, v in comp_med.items()], columns=["ci", "date", "cm"])
        cm = df.merge(cmf, on=["ci", "date"], how="left").cm.values
        self.thin = ~(cm >= 10.0)          # NaN -> thin (audit: float comparison with NaN is False)
        order = np.argsort(self.minute, kind="stable")
        sm = self.minute[order]
        cuts = np.flatnonzero(np.diff(sm)) + 1
        starts = np.concatenate([[0], cuts]); ends = np.concatenate([cuts, [len(sm)]])
        self.by_minute = {int(sm[a]): order[a:b] for a, b in zip(starts, ends)}
        self.groups = pd.Series(np.arange(self.n)).groupby(self.ci).indices


def load_comp_med():
    u = pd.read_csv(MAIN_OUT + "/universe_market_days.csv", usecols=["ci", "date", "comp_med"])
    return {(int(a), b): c for a, b, c in zip(u.ci, u.date, u.comp_med)}


def account(P, model_o, gate=None, thin=False, adverse=False, log=False, hold=False):
    """gate: bool array [len(CIDS), 4*1440] (True = gated minute) or None. Returns result dict, fills F, reward frame, log."""
    c = P.c
    keep = ~P.excl_fam
    gm = None
    if gate is not None:
        gm = gate[P.ci, (P.minute - M0).astype(np.int64)]
        if not hold:                  # primary reading (NOTES_IMPL): the gated market-minute leaves the universe, a held market is dropped
            keep = keep & ~gm
        # hold=True (post-hoc sensitivity): the gated minute is like an invalid book minute, the slot is kept, no quote
    if thin:
        keep = keep & ~P.thin
    m_lo = M0 + ALLDAYS.index(P.lo) * 1440; m_hi = M0 + (ALLDAYS.index(P.hi) + 1) * 1440
    held = {}; stash = {}; locked = {}
    inc_md = collections.defaultdict(float); fills = []; used_hist = []
    adv_used = set(); quoted_rows = []; inc_rows = []
    for m in range(m_lo, m_hi):
        now = m * 60.0
        idx = P.by_minute.get(m)
        if idx is None:
            rows = {}
        else:
            idx = idx[keep[idx]]
            rows = {int(c["ci"][i]): int(i) for i in idx}
        for ci in [x for x, (cost, rel) in locked.items() if rel is not None and rel <= now]:
            del locked[ci]; stash.pop(ci, None)
        for ci in list(held):
            if ci not in rows:
                st = held.pop(ci)
                if st[3] > 0:
                    stash[ci] = st; locked[ci] = (st[4], M[ci]["closed"])
        used = sum(c["msz"][rows[ci]] * 1.0 for ci in held) + sum(x[0] for x in locked.values())
        free = BUDGET - used
        cand = []
        for ci, i in rows.items():
            if ci in held:
                continue
            if ci in stash:
                cand.append((1e18, ci, i))
            elif c["valid_q"][i] and c["in_bothh"][i] and not (hold and gm is not None and gm[i]):
                est = c["R"][i] * c["sh0_h"][i] / max(float(c["msz"][i]), 1.0)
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
            if not c["valid_q"][i] or (hold and gm is not None and gm[i]):
                continue
            day = ALLDAYS[(m - M0) // 1440]
            if adverse and st[0] - st[1] == 0 and c["in_bothh"][i] and (ci, day) not in adv_used and M[ci]["vf"] is not None:
                fyes = M[ci]["vf"]
                pb = float(c["qbh"][i]) / 1000.0; pn = (1000.0 - float(c["qah"][i])) / 1000.0
                side = 0 if (pb - fyes) >= (pn - (1 - fyes)) else 1
                z = float(c["msz"][i])
                apply_fill(st, side, pb if side == 0 else pn, z)
                fills.append((ci, m, side, pb if side == 0 else pn, z, 0, i))
                adv_used.add((ci, day))
                if log:
                    quoted_rows.append(i); inc_rows.append(0.0)
                inc_md.setdefault((ci, day), 0.0)
                continue
            a, cp, fl = step(st, model_o, float(c["msz"][i]), float(c["qbh"][i]), float(c["qah"][i]), c["in_bothh"][i], c["in_bidh"][i],
                             c["in_askh"][i], float(c["sh_bothh"][i]), float(c["sh_bidh"][i]), float(c["sh_askh"][i]),
                             c["minbid0"][i], c["minbid1"][i], c["maxask0"][i], c["maxask1"][i], float(c["R"][i]))
            if cp > 0:
                inc_md[(ci, day)] += a
                if log:
                    quoted_rows.append(i); inc_rows.append(a)
                for side, p, z, half in fl:
                    fills.append((ci, m, side, p, z, half, i))
    F = mark_fills(pd.DataFrame(fills, columns=["ci", "minute", "side", "price", "size", "half", "row"]))
    rw = pd.DataFrame([(ci, d, x) for (ci, d), x in inc_md.items()], columns=["ci", "date", "raw"])
    rw["reward"] = np.where(rw.raw >= 1.0, rw.raw, 0.0)
    days = P.days
    daily = pd.DataFrame({"date": days}).set_index("date")
    daily["reward"] = rw.groupby("date").reward.sum().reindex(days).fillna(0.0) if len(rw) else 0.0
    daily["reward_before_1usd"] = rw.groupby("date").raw.sum().reindex(days).fillna(0.0) if len(rw) else 0.0
    daily["fill_result"] = (F.groupby("date").pnl.sum() if len(F) else pd.Series(dtype=float)).reindex(days).fillna(0.0)
    daily["fills"] = (F.groupby("date").size() if len(F) else pd.Series(dtype=float)).reindex(days).fillna(0).astype(int)
    daily["net"] = daily.reward + daily.fill_result
    res = dict(fill_model="O" if model_o else "P", period=f"{P.lo}..{P.hi}", usd_per_day=float(daily.net.mean()),
               reward_per_day=float(daily.reward.mean()), fill_result_per_day=float(daily.fill_result.mean()),
               markets=int(len({ci for ci, _ in inc_md})), market_days=len(inc_md), fills=int(len(F)),
               worst_day=float(daily.net.min()), daily=daily.reset_index().to_dict("records"))
    lg = None
    if log:
        qr = np.array(quoted_rows, dtype=np.int64)
        lg = dict(rows=qr, inc=np.array(inc_rows))
    return res, F, rw, lg


# ---------------------------------------------------------------- gates
def minute_range(lo_s, hi_s):
    """half-open window [lo_s, hi_s) in seconds since T0S -> inclusive minute index range of gated minutes."""
    a = int(np.floor(lo_s / 60.0)); b = int(np.ceil(hi_s / 60.0)) - 1
    return a, b


def build_gate(cal, pre, post, start_pre=0, start_shift=0, groups=("T", "E", "C", "S")):
    """pre/post in minutes for groups T, E, C; start_pre = extra minutes before the start for group S (0 or 10);
    start_shift in minutes added to gamma start times. Returns bool [len(CIDS), 4*1440]."""
    G = np.zeros((len(CIDS), 4 * 1440), bool)
    for ci_s, rec in cal.items():
        if rec["status"] != "built":
            continue
        ci = int(ci_s); grp = rec["group"]
        if grp not in groups:
            continue
        if grp == "T":
            for h in range(4 * 24):
                for k in rec["obs"]:
                    t = h * 3600 + k * 60
                    a, b = minute_range(t - pre * 60, t + post * 60)
                    G[ci, max(a, 0):min(b + 1, 4 * 1440)] = True
        elif grp in ("E", "C"):
            for t_abs in rec["events"]:
                t = t_abs - T0S
                a, b = minute_range(t - pre * 60, t + post * 60)
                if b < 0 or a >= 4 * 1440:
                    continue
                G[ci, max(a, 0):min(b + 1, 4 * 1440)] = True
        elif grp == "S":
            t = rec["start"] + start_shift * 60 - start_pre * 60 - T0S
            a = int(np.floor(t / 60.0))
            G[ci, min(max(a, 0), 4 * 1440):] = True
    return G
