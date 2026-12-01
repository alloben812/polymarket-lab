"""R4-02 step 1: stays (entry at first valid minute + d, exit on the competitor rule or the age limit) on the 91 young markets of R4-01.
Reuses R4-01's state machine (`step`, copied unchanged) and marks (`mark_a`, `mark_bc`, `eff`, copied unchanged), its young set, facts, minute
tables and replayed books. Writes data/round4_r02_short_entry/{stays.parquet, fills.parquet, rowsq.parquet}; prints the gate.
usage: python3 -I r1_stays.py"""
import datetime as dt, glob, json, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq

LAB = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../.."))
R0 = LAB + "/data/rewards_yield_map"; BLD = R0 + "/build"
IN = LAB + "/data/round4_r01_new_market_hours"; OUT = LAB + "/data/round4_r02_short_entry"
os.makedirs(OUT, exist_ok=True)
UTC = dt.timezone.utc
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
END = 4 * 1440 + 299
NM = 5 * 1440
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]
ALLDAYS = DAYS[:4]
t0 = time.time()
facts = {int(k): v for k, v in json.load(open(IN + "/facts.json")).items()}
params = json.load(open(R0 + "/params.json")); cands = json.load(open(R0 + "/candidates.json")); CIDS = sorted(cands)
young = sorted(json.load(open(IN + "/young_ci.json"))); YS = set(young)
assert len(young) == 91


def eff(ci, di):
    p = params[CIDS[ci]]; di = min(di, 4)
    if di < 4 and DAYS[di] in p:
        return p[DAYS[di]]["msz"], p[DAYS[di]]["v"]
    ks = sorted(p); k = min(ks, key=lambda d: abs(DAYS.index(d) - di))
    return p[k]["msz"], p[k]["v"]


# ---------------------------------------------------------------- replay lookup (young markets only)
REP = {}
for f in sorted(glob.glob(IN + "/replay/*.parquet")):
    d = pd.read_parquet(f)
    d = d[d.ci.isin(YS)]
    for ci, g in d.groupby("ci"):
        ci = int(ci)
        if ci not in REP:
            REP[ci] = dict(have=np.zeros(NM, bool), valid=np.zeros(NM, bool), abb=np.full(NM, -1, np.int16), aba=np.full(NM, 1001, np.int16))
        ix = g.minute_idx.values
        REP[ci]["have"][ix] = True; REP[ci]["valid"][ix] = g.valid.values; REP[ci]["abb"][ix] = g.abb.values; REP[ci]["aba"][ix] = g.aba.values
for r in REP.values():
    r["valid"][END + 1:] = False
print("replayed young markets", len(REP), round(time.time() - t0), flush=True)


def mark_bc(F):
    """copied unchanged from R4-01 r3_analyze.py"""
    n = len(F)
    ps_b = np.zeros(n); ps_c = np.zeros(n); fl = {k: np.zeros(n, bool) for k in ("short", "nobook_b", "norep_b", "missing_c", "norep_c", "wide")}
    for n_, (ci, m0, side, price) in enumerate(zip(F.ci.values.tolist(), F.minute_idx.values.tolist(), F.side.values.tolist(), F.price.values.tolist())):
        r = REP.get(ci)
        jb = m0 + 1 + 1440; mk = None
        if jb > END:
            jb = END; fl["short"][n_] = True
        if r is None or not r["have"][max(jb, 0)]:
            fl["norep_b"][n_] = True; ps_b[n_] = 0.0
        else:
            ok = r["valid"] & (r["abb"] >= 0) & (r["aba"] <= 1000)
            lo = max(jb - 10, m0 + 1)
            idx = np.flatnonzero(ok[lo:jb + 1])
            if len(idx) == 0 and fl["short"][n_]:
                idx = np.flatnonzero(ok[m0 + 1:jb + 1]); base = m0 + 1
            else:
                base = lo
            if len(idx) == 0:
                idx = np.flatnonzero(ok[m0 + 1:jb + 1]); base = m0 + 1
            if len(idx) == 0:
                fl["nobook_b"][n_] = True; ps_b[n_] = 0.0
            else:
                j = base + int(idx[-1])
                mk = (int(r["abb"][j]) + int(r["aba"][j])) / 2000.0
                ps_b[n_] = (mk - price) if side == 0 else ((1.0 - mk) - price)
                if int(r["aba"][j]) - int(r["abb"][j]) > 20.0 * eff(ci, j // 1440)[1]:
                    fl["wide"][n_] = True
        jc = m0 + 1 + 120
        if r is None or jc > END or not r["have"][jc]:
            fl["norep_c"][n_] = True; fl["missing_c"][n_] = True; ps_c[n_] = -price
        else:
            lo = max(jc - 10, m0 + 1)
            okv = r["valid"] & ((r["abb"] >= 0) if side == 0 else (r["aba"] <= 1000))
            idx = np.flatnonzero(okv[lo:jc + 1])
            if len(idx) == 0:
                fl["missing_c"][n_] = True; ps_c[n_] = -price
            else:
                j = lo + int(idx[-1])
                ex = r["abb"][j] / 1000.0 if side == 0 else 1.0 - r["aba"][j] / 1000.0
                ps_c[n_] = ex - price
    F = F.copy(); F["ps_b"] = ps_b; F["ps_c"] = ps_c
    for k, v in fl.items():
        F["f_" + k] = v
    sz = F["size"].values
    F["pnl_b"] = ps_b * sz; F["pnl_c"] = ps_c * sz
    return F


def mark_a(F):
    vf = np.array([facts[i]["vf"] if facts[i]["vf"] is not None else np.nan for i in F.ci.values], float)
    ps = np.where(F.side.values == 0, vf - F.price.values, (1.0 - vf) - F.price.values)
    return np.nan_to_num(ps) * F["size"].values


def step(state, model_o, size, qb, qa, in_both, in_bid, in_ask, sh_both, sh_bid, sh_ask, mb0, mb1, ma0, ma1, R):
    """copied unchanged from R4-01 r1_fills.py"""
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


# ---------------------------------------------------------------- minute tables of the young markets
cols = ["ci", "minute", "R", "msz", "v", "valid_q", "valid_s", "minbid0", "minbid1", "maxask0", "maxask1", "nprint",
        "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh", "comp0", "comph"]
parts = []
for d in ALLDAYS:
    for j in range(3):
        parts.append(pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=cols, filters=[("ci", "in", young)]).to_pandas())
D = pd.concat(parts, ignore_index=True).sort_values(["ci", "minute"]).reset_index(drop=True); del parts
print("young rows", len(D), D.ci.nunique(), round(time.time() - t0), flush=True)
created_min = {c: facts[c]["created"] / 60.0 for c in young}
D["age"] = D.minute.values - np.array([created_min[c] for c in D.ci.values])
G = {ci: idx for ci, idx in D.groupby("ci").indices.items()}
C = {c: D[c].values for c in D.columns}
CAND = C["valid_q"] & (C["in_bothh"] | C["in_bidh"] | C["in_askh"])
SCORED = C["valid_s"] & ~np.isnan(C["comp0"])
# per market: first valid minute, dense comp0 (NaN when not scored)
FIRST = {}; DENSE = {}
for ci, idx in G.items():
    mn = C["minute"][idx]
    vq = idx[C["valid_q"][idx]]
    FIRST[ci] = int(C["minute"][vq[0]]) if len(vq) else None
    dn = np.full(NM + 2, np.nan)
    sc = idx[SCORED[idx]]
    dn[C["minute"][sc] - M0] = C["comp0"][sc]
    DENSE[ci] = dn


def stay(ci, model_o, d, theta, L):
    """returns (rows list, fills list, info). minutes are absolute (minutes since epoch)."""
    idx = G[ci]
    f = FIRST[ci]
    cm = created_min[ci]
    info = dict(ci=ci, first_valid=f, entry=None, exit_x=None, reason="empty")
    if f is None:
        return [], [], info
    e = f + d
    info["entry"] = e
    # age rule: a_L = first minute with age >= L (minute m has age m - cm)
    aL = int(np.ceil(cm + L - 1e-9))        # first integer minute with m - cm >= L
    # competitor rule: first t >= e with comp(t-1) >= theta
    dn = DENSE[ci]
    tt = np.arange(e - M0, NM)              # minute indices t
    prev = dn[tt - 1]
    hit = np.flatnonzero(prev >= theta)     # NaN compares false
    x = int(e + hit[0]) if len(hit) else None
    info["exit_x"] = x
    last = None
    if x is not None and x < aL:
        last = x; info["reason"] = "competitor"
    else:
        last = aL - 1; info["reason"] = "age"
    if last < e:
        info["reason"] = "empty"
        return [], [], info
    st = [0.0, 0.0, 0, 0.0, 0.0, 0.0, 0]
    rows = []; fills = []
    mn = C["minute"]
    for i in idx:
        m = mn[i]
        if m < e:
            continue
        if m > last:
            break
        if not CAND[i]:
            continue
        a, cp, fl = step(st, model_o, float(C["msz"][i]), float(C["qbh"][i]), float(C["qah"][i]), C["in_bothh"][i], C["in_bidh"][i], C["in_askh"][i],
                         float(C["sh_bothh"][i]), float(C["sh_bidh"][i]), float(C["sh_askh"][i]), C["minbid0"][i], C["minbid1"][i], C["maxask0"][i],
                         C["maxask1"][i], float(C["R"][i]))
        if cp > 0:
            rows.append((int(m), a, cp, float(C["age"][i])))
            for side, p, z, half in fl:
                fills.append((int(m), side, p, z, half, float(C["age"][i])))
    info["data_end_before_exit"] = bool(mn[idx[-1]] < last)
    return rows, fills, info


CONFIGS = []
for model in ("P", "O"):
    for d in (0, 1, 2, 5, 15):
        CONFIGS.append(dict(name="base", model=model, d=d, theta=10, L=120))
for d in (0, 1, 2, 5, 15):
    CONFIGS += [dict(name="theta1", model="P", d=d, theta=1, L=120), dict(name="theta100", model="P", d=d, theta=100, L=120),
                dict(name="age60", model="P", d=d, theta=10, L=60), dict(name="age180", model="P", d=d, theta=10, L=180)]
CONFIGS += [dict(name="six", model="P", d=0, theta=1e18, L=360), dict(name="six", model="O", d=0, theta=1e18, L=360)]
srows = []; frows = []; rrows = []
for ki, cf in enumerate(CONFIGS):
    mo = cf["model"] == "O"
    for ci in young:
        rows, fills, info = stay(ci, mo, cf["d"], cf["theta"], cf["L"])
        inc = sum(r[1] for r in rows); ch = sum(r[2] for r in rows) / 60.0
        rrows += [(ki, ci, r[0], r[1], r[2], r[3]) for r in rows]
        srows.append(dict(cfg=ki, name=cf["name"], model=cf["model"], d=cf["d"], theta=cf["theta"], L=cf["L"], ci=ci, event=facts[ci]["event"],
                          first_valid=info["first_valid"], entry=info["entry"], exit_x=info["exit_x"], reason=info["reason"],
                          stand_min=len(rows), span_min=(rows[-1][0] - rows[0][0] + 1) if rows else 0,
                          first_quote_age=rows[0][3] if rows else np.nan, data_end=info.get("data_end_before_exit", False), reward=inc, ch=ch, nfills=len(fills)))
        for (m, side, p, z, half, age) in fills:
            frows.append(dict(cfg=ki, ci=ci, minute=m, side=side, price=p, size=z, half=half, age=age))
print("stays done", len(srows), len(frows), round(time.time() - t0), flush=True)
S = pd.DataFrame(srows)
F = pd.DataFrame(frows)
F["minute_idx"] = F.minute - M0
F["event"] = F.ci.map(lambda i: facts[i]["event"])
F = mark_bc(F)
F["pnl_a"] = mark_a(F)
F["pnl_b"] = F.pnl_b; F["pnl_c"] = F.pnl_c
pd.DataFrame(rrows, columns=["cfg", "ci", "minute", "inc", "cap", "age"]).to_parquet(OUT + "/rowsq.parquet", index=False)
S.to_parquet(OUT + "/stays.parquet", index=False); F.to_parquet(OUT + "/fills.parquet", index=False)
pd.DataFrame(CONFIGS).to_csv(OUT + "/configs.csv", index_label="cfg")
# ---------------------------------------------------------------- gate
for model in ("P", "O"):
    k = [i for i, c in enumerate(CONFIGS) if c["name"] == "six" and c["model"] == model][0]
    s = S[S.cfg == k]; f = F[F.cfg == k]
    print("GATE", model, "R6", round(float(s.reward.sum()), 2), "fills", len(f), "F6_a", round(float(f.pnl_a.sum()), 2), "F6_b", round(float(f.pnl_b.sum()), 2),
          "F6_c", round(float(f.pnl_c.sum()), 2), "NET6_c", round(float(s.reward.sum() + f.pnl_c.sum()), 2), "NET6_b", round(float(s.reward.sum() + f.pnl_b.sum()), 2),
          "ch", round(float(s.ch.sum()), 1), flush=True)
print("done", round(time.time() - t0), flush=True)
