"""R4-01 step A: rebuild halfP / halfO per-minute reward, collateral and fills with the yield map's own state machine
(step / run_variant copied from s5_sim.py), plus market facts. Writes data/round4_r01_new_market_hours/{rows_P,rows_O,fills_P,fills_O}.parquet,
facts.json. usage: python3 -I r1_fills.py"""
import collections, datetime as dt, json, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
sys.path.insert(0, LAB); sys.path.insert(0, LAB + "/studies/gaps/exchange_sweep_tapes")
from pmlab import gamma as pg
from families import raw_family
R0 = LAB + "/data/rewards_yield_map"; BLD = R0 + "/build"; OUT = LAB + "/data/round4_r01_new_market_hours"
UTC = dt.timezone.utc
ALLDAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
NMIN = 5 * 1440
t0 = time.time()
cands = json.load(open(R0 + "/candidates.json")); gam = json.load(open(R0 + "/gamma.json")); CIDS = sorted(cands)
cols = ["ci", "minute", "R", "msz", "v", "bb", "ba", "valid_q", "valid_s", "minbid0", "minbid1", "maxask0", "maxask1", "nprint",
        "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh", "sh1_bothh", "sh1_bidh", "sh1_askh", "comp0", "comph"]
parts = []
for d in ALLDAYS:
    for j in range(3):
        parts.append(pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=cols).to_pandas())
D = pd.concat(parts, ignore_index=True).sort_values(["ci", "minute"]).reset_index(drop=True); del parts
print("rows", len(D), D.ci.nunique(), round(time.time() - t0), flush=True)
MID = np.full((len(CIDS), NMIN), np.nan, np.float32)
for di, d in enumerate(ALLDAYS + ["2026-11-30"]):
    for j in range(3):
        cis = np.load(f"{BLD}/cis.s{j}.npy"); MID[cis, di * 1440:(di + 1) * 1440] = np.load(f"{BLD}/mid_{d}.s{j}.npy")
last_ts = {}
for j in range(3):
    last_ts.update({int(k): v / 1000.0 for k, v in json.load(open(f"{BLD}/last_ts_2026-11-30.s{j}.json")).items()})


def ep(s):
    if not s:
        return None
    s = s.replace(" ", "T")
    if s.endswith("+00"):
        s += ":00"
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


END_IDX = 4 * 1440 + 300
M = {}
for ci, c in enumerate(CIDS):
    g = gam.get(c) or {}; cd = cands[c]
    final = None
    if g.get("closed"):
        op = pg.jfield(g.get("outcomePrices")); tk = pg.jfield(g.get("clobTokenIds")) or []
        if isinstance(op, list) and len(op) == 2 and sorted(op) == ["0", "1"]:
            f0 = float(op[0])
            if tk and tk[0] != cd["tokens"][0]:
                f0 = 1.0 - f0
            final = f0
    seg = MID[ci, :END_IDX + 1]; okk = np.flatnonzero(~np.isnan(seg))
    endmark = float(seg[okk[-1]]) if len(okk) else None
    M[ci] = dict(event=str(g.get("event_id") or cd.get("event_id") or c), final=final, endmark=endmark,
                 vf=final if final is not None else endmark, last=last_ts.get(ci, 0.0), created=ep(g.get("createdAt")), cid=c)
json.dump({str(k): v for k, v in M.items()}, open(OUT + "/facts.json", "w"))
GROUPS = {ci: idx for ci, idx in D.groupby("ci").indices.items()}
COLS = {c: D[c].values for c in D.columns if D[c].dtype != object}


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


def run_variant(model_o):
    c = COLS; n = len(D)
    inc = np.zeros(n); cap = np.zeros(n); quoted = np.zeros(n, bool); incS = np.zeros(n)
    fills = []; pairs = 0.0
    qb_, qa_ = c["qbh"], c["qah"]; ib, ibd, ia = c["in_bothh"], c["in_bidh"], c["in_askh"]
    s2, sb, sa = c["sh_bothh"], c["sh_bidh"], c["sh_askh"]; t2, tb, ta = c["sh1_bothh"], c["sh1_bidh"], c["sh1_askh"]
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


for name, mo in (("P", False), ("O", True)):
    inc, incS, cap, quoted, F, pairs = run_variant(mo)
    # mark (a) = the study's own mark (settlement or end mark; 120-minute mark fallback not available here -> 0 and counted)
    vf = np.array([M[i]["vf"] if M[i]["vf"] is not None else np.nan for i in F.ci.values], float)
    src = np.array(["settle" if M[i]["final"] is not None else ("end_mark" if M[i]["endmark"] is not None else "none") for i in F.ci.values])
    ps = np.where(F.side.values == 0, vf - F.price.values, (1.0 - vf) - F.price.values)
    F["ps_a"] = ps; F["src_a"] = src
    F["pnl_a"] = np.nan_to_num(ps) * F["size"].values
    F["event"] = F.ci.map(lambda i: M[i]["event"]).values
    F["minute_idx"] = F.minute - M0
    F.to_parquet(f"{OUT}/fills_{name}.parquet", index=False)
    R_ = pd.DataFrame({"ci": D.ci.values, "minute": D.minute.values, "R": D.R.values, "msz": D.msz.values, "v": D.v.values, "valid_q": D.valid_q.values,
                       "valid_s": D.valid_s.values, "nprint": D.nprint.values, "comp0": D.comp0.values, "comph": D.comph.values,
                       "qbh": D.qbh.values, "qah": D.qah.values, "inc": inc.astype(np.float32), "incS": incS.astype(np.float32),
                       "cap": cap.astype(np.float32), "quoted": quoted})
    R_.to_parquet(f"{OUT}/rows_{name}.parquet", index=False)
    print(name, "fills", len(F), "pairs", pairs, "inc", inc.sum(), "none-mark", int((src == "none").sum()), round(time.time() - t0), "s", flush=True)
