"""RND1-01 driver: reproduction check, choice of widths (26-27 Nov), deciding numbers and tables (28-29 Nov).
usage: python3 -I c4_run.py   (writes out/*.csv, out/all_results.json; prints the log)"""
import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import collections, itertools, json, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, HERE)
import c3_account as A

OUT = HERE + "/out"
DATA = LAB + "/data/r01_rewards_calendar"
t0 = time.time()
cal = json.load(open(DATA + "/calendar.json"))
STATUS = {int(k): v["status"] for k, v in cal.items()}
GROUP = {int(k): v["group"] for k, v in cal.items()}
CM = A.load_comp_med()
PC = A.Period("2026-11-26", "2026-11-27", CM)
PR = A.Period("2026-11-28", "2026-11-29", CM)
print("loaded", PC.n, PR.n, round(time.time() - t0), "s", flush=True)

SYM = {"narrow": (2, 5), "default": (5, 10), "wide": (10, 20)}
STARTW = {"start": 0, "start-10": 10}
COMBOS = [(s, w) for s in SYM for w in STARTW]
RES = {}


def lab(c):
    return f"{c[0]}|{c[1]}"


# ------------------------------------------------------------ 1. reproduction of the main run (ungated, no stress)
main = json.load(open(A.MAIN_OUT + "/account.json"))
rep = []
LOGS = {}
for per, P in (("choice", PC), ("report", PR)):
    for mo in (False, True):
        r, F, rw, lg = A.account(P, mo, log=True)
        LOGS[(per, mo)] = (r, F, rw, lg)
        m = main[f"{per}_{'O' if mo else 'P'}"]
        rep.append(dict(period=per, model="O" if mo else "P", usd_day=r["usd_per_day"], main_usd_day=m["usd_per_day"],
                        reward_day=r["reward_per_day"], main_reward_day=m["reward_per_day"], fill_day=r["fill_result_per_day"],
                        main_fill_day=m["fill_result_per_day"], fills=r["fills"], main_fills=m["fills"],
                        markets=r["markets"], main_markets=m["markets"], market_days=r["market_days"], main_market_days=m["market_days"]))
REP = pd.DataFrame(rep); REP.to_csv(OUT + "/repro_check.csv", index=False)
print(REP.round(3).to_string(index=False), flush=True)
ok = all(abs(a - b) < 0.01 for a, b in zip(REP.usd_day, REP.main_usd_day)) and all(REP.fills == REP.main_fills) and all(REP.market_days == REP.main_market_days)
print("REPRODUCTION", "OK" if ok else "FAILED", flush=True)
RES["reproduction_ok"] = bool(ok)
if not ok:
    json.dump(RES, open(OUT + "/all_results.json", "w"), indent=1, default=float)
    sys.exit(3)

# ------------------------------------------------------------ 2. gates
GATES = {}
for c in COMBOS:
    GATES[c] = A.build_gate(cal, *SYM[c[0]], start_pre=STARTW[c[1]])
print("gates built", {lab(c): int(g.sum()) for c, g in GATES.items()}, flush=True)

# ------------------------------------------------------------ 3. choice on 26-27 November (model P, stress (a)+(b))
ch = []
for c in COMBOS:
    r, F, rw, lg = A.account(PC, False, gate=GATES[c], thin=True, adverse=True)
    ch.append(dict(widths=lab(c), sym=c[0], start=c[1], net_per_day_ab_P=r["usd_per_day"], reward_day=r["reward_per_day"],
                   fill_day=r["fill_result_per_day"], fills=r["fills"], market_days=r["market_days"]))
r0, _, _, _ = A.account(PC, False, gate=None, thin=True, adverse=True)
CH = pd.DataFrame(ch); CH.to_csv(OUT + "/choice_26_27.csv", index=False)
print("ungated (a)+(b) choice period P:", round(r0["usd_per_day"], 3), flush=True)
print(CH.round(3).to_string(index=False), flush=True)
# highest net; ties -> default
best = CH.net_per_day_ab_P.max()
tied = CH[np.isclose(CH.net_per_day_ab_P, best, atol=1e-9)]
if len(tied) > 1:
    pick = tied[(tied.sym == "default") & (tied.start == "start")]
    if not len(pick):
        pick = tied[tied.sym == "default"]
    if not len(pick):
        pick = tied[tied.start == "start"]
    if not len(pick):
        pick = tied.iloc[[0]]
else:
    pick = tied
CHOSEN = (pick.iloc[0].sym, pick.iloc[0].start)
print("CHOSEN widths", lab(CHOSEN), "ties", len(tied), flush=True)
RES["chosen"] = lab(CHOSEN); RES["ungated_ab_choice_P"] = r0["usd_per_day"]; RES["choice_ties"] = int(len(tied))


# ------------------------------------------------------------ 4. metrics on 28-29 November
def neg_fills(F):
    return F[F.pnl < 0] if len(F) else F


def in_gate(G, ci, minute):
    return G[np.asarray(ci, dtype=np.int64), np.asarray(minute, dtype=np.int64) - A.M0]


# liveness: market had >= 1 archive print in the preceding 360 minutes (row level, on the report period)
def live_flag(P):
    ci, mn, npn = P.ci, P.minute, P.c["nprint"].astype(np.int64)
    order = np.lexsort((mn, ci))
    live = np.zeros(P.n, bool)
    cs_ci = ci[order]; cs_mn = mn[order]; cs_np = npn[order]
    bounds = np.flatnonzero(np.diff(cs_ci)) + 1
    for a, b in zip(np.concatenate([[0], bounds]), np.concatenate([bounds, [len(cs_ci)]])):
        m_ = cs_mn[a:b]; cs = np.concatenate([[0], np.cumsum(cs_np[a:b])])
        j = np.searchsorted(m_, m_ - 360, side="left")
        live[order[a:b]] = (cs[np.arange(b - a)] - cs[j]) > 0
    return live


LIVE_R = live_flag(PR)


def metrics(G, P, mo, per_key, live=None):
    """D1, D2 from the ungated account log (no stress); gated no-stress and (a)+(b) accounts; pieces for tables."""
    r0, F0, rw0, lg0 = LOGS[(per_key, mo)]
    out = {}
    nf = neg_fills(F0)
    gnf = in_gate(G, nf.ci, nf.minute) if len(nf) else np.array([], bool)
    loss = -nf.pnl.sum() if len(nf) else 0.0
    loss_in = -nf.pnl[gnf].sum() if len(nf) else 0.0
    out["fill_loss_total"] = float(loss); out["fill_loss_in_windows"] = float(loss_in)
    out["D1"] = float(loss_in / loss) if loss > 0 else float("nan")
    rows = lg0["rows"]
    gq = in_gate(G, P.ci[rows], P.minute[rows])
    out["quoted_minutes"] = int(len(rows)); out["quoted_minutes_in_windows"] = int(gq.sum())
    out["D2"] = float(gq.mean()) if len(rows) else float("nan")
    days = len(P.days)
    out["reward_in_windows_per_day"] = float(lg0["inc"][gq].sum() / days)          # raw reward earned in gated minutes (before 1-USD rule)
    out["fill_loss_avoided_per_day"] = float(loss_in / days)
    if live is not None:
        lv = live[rows]
        out["D2_live"] = float(gq[lv].mean()) if lv.any() else float("nan")
        if len(nf):
            lvf = live[nf.row.values.astype(np.int64)]
            l2 = -nf.pnl[lvf].sum(); l2in = -nf.pnl[lvf & gnf].sum()
            out["D1_live"] = float(l2in / l2) if l2 > 0 else float("nan")
    # universe-level D2: quotable half-band minutes (valid_q & in_both, non-excluded family) inside windows
    qm = P.c["valid_q"] & P.c["in_bothh"] & ~P.excl_fam
    out["D2_universe"] = float(in_gate(G, P.ci[qm], P.minute[qm]).mean())
    return out


ALL = {}
for c in COMBOS:
    G = GATES[c]; row = dict(widths=lab(c))
    for mo in (False, True):
        k = "O" if mo else "P"
        m = metrics(G, PR, mo, "report", LIVE_R)
        for kk, v in m.items():
            row[f"{kk}_{k}"] = v
        r_ab, F_ab, rw_ab, _ = A.account(PR, mo, gate=G, thin=True, adverse=True)
        r_ns, F_ns, rw_ns, _ = A.account(PR, mo, gate=G)
        row[f"D3_{k}"] = r_ab["usd_per_day"]; row[f"D3_reward_{k}"] = r_ab["reward_per_day"]; row[f"D3_fill_{k}"] = r_ab["fill_result_per_day"]
        row[f"D3_fills_{k}"] = r_ab["fills"]; row[f"D3_markets_{k}"] = r_ab["markets"]
        row[f"gated_nostress_{k}"] = r_ns["usd_per_day"]; row[f"gated_nostress_reward_{k}"] = r_ns["reward_per_day"]
        row[f"gated_nostress_fill_{k}"] = r_ns["fill_result_per_day"]
        row[f"gated_nostress_markets_{k}"] = r_ns["markets"]
        row[f"daily_net_ab_{k}"] = [d["net"] for d in r_ab["daily"]]
        ALL[(lab(c), k, "ab")] = (r_ab, F_ab, rw_ab); ALL[(lab(c), k, "ns")] = (r_ns, F_ns, rw_ns)
    ALL[(lab(c), "row")] = row
    print(lab(c), {k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items() if k in ("D1_P", "D2_P", "D3_P", "D1_O", "D2_O", "D3_O")}, round(time.time() - t0), flush=True)

# ungated references on 28-29 (stresses without gate)
REF = {}
for mo in (False, True):
    k = "O" if mo else "P"
    REF[f"ungated_nostress_{k}"] = LOGS[("report", mo)][0]["usd_per_day"]
    r, F, rw, _ = A.account(PR, mo, gate=None, thin=True, adverse=True); REF[f"ungated_ab_{k}"] = r["usd_per_day"]
    r, F, rw, _ = A.account(PR, mo, gate=None, thin=True); REF[f"ungated_a_only_{k}"] = r["usd_per_day"]
    r, F, rw, _ = A.account(PR, mo, gate=None, adverse=True); REF[f"ungated_b_only_{k}"] = r["usd_per_day"]
    G = GATES[CHOSEN]
    r, F, rw, _ = A.account(PR, mo, gate=G, adverse=True); REF[f"gated_b_only_{k}"] = r["usd_per_day"]
    r, F, rw, _ = A.account(PR, mo, gate=G, thin=True); REF[f"gated_a_only_{k}"] = r["usd_per_day"]
    # sensitivity only (decides nothing): none
print("REF", {k: round(v, 3) for k, v in REF.items()}, flush=True)
RES["ref"] = REF

W = pd.DataFrame([ALL[(lab(c), "row")] for c in COMBOS])
W["chosen"] = [lab(c) == lab(CHOSEN) for c in COMBOS]
W.drop(columns=[c for c in W.columns if c.startswith("daily_net")]).to_csv(OUT + "/widths_28_29.csv", index=False)
CHO = ALL[(lab(CHOSEN), "row")]
print("CHOSEN row", {k: v for k, v in CHO.items() if not k.startswith("daily")}, flush=True)

# ------------------------------------------------------------ 5. chosen widths: by family, halves, clusters, shifts, V group
G = GATES[CHOSEN]
fam_of = {ci: A.M[ci]["fam"] for ci in A.M}
ev_of = {ci: A.M[ci]["event"] for ci in A.M}
r_P, F_P, rw_P, lg_P = LOGS[("report", False)][0], LOGS[("report", False)][1], LOGS[("report", False)][2], LOGS[("report", False)][3]
r_O, F_O = LOGS[("report", True)][0], LOGS[("report", True)][1]
rows_ = lg_P["rows"]; gq_ = in_gate(G, PR.ci[rows_], PR.minute[rows_])
byfam = collections.defaultdict(lambda: collections.Counter())
for ci_, g_ in zip(PR.ci[rows_], gq_):
    f = fam_of[int(ci_)]; byfam[f]["q"] += 1; byfam[f]["qin"] += int(g_)
nfP = neg_fills(F_P); gnfP = in_gate(G, nfP.ci, nfP.minute)
for ci_, v, g_ in zip(nfP.ci, nfP.pnl, gnfP):
    f = fam_of[int(ci_)]; byfam[f]["loss"] += -v; byfam[f]["loss_in"] += -v * int(g_)
ab_P = ALL[(lab(CHOSEN), "P", "ab")]; ab_O = ALL[(lab(CHOSEN), "O", "ab")]


def net_by_fam(rw, F):
    d = collections.Counter()
    for ci_, v in zip(rw.ci, rw.reward):
        d[fam_of[int(ci_)]] += v
    for ci_, v in zip(F.ci, F.pnl):
        d[fam_of[int(ci_)]] += v
    return d


nb_P = net_by_fam(ab_P[2], ab_P[1]); nb_O = net_by_fam(ab_O[2], ab_O[1])
ung_P = net_by_fam(rw_P, F_P)
famrows = []
for f in sorted(set(byfam) | set(nb_P) | set(nb_O)):
    c_ = byfam[f]
    famrows.append(dict(family=f, quoted_minutes=c_["q"], D2=c_["qin"] / c_["q"] if c_["q"] else float("nan"), fill_loss=c_["loss"], fill_loss_in=c_["loss_in"],
                        D1=c_["loss_in"] / c_["loss"] if c_["loss"] > 0 else float("nan"),
                        ungated_net_P_per_day=ung_P[f] / 2, D3_P_per_day=nb_P[f] / 2, D3_O_per_day=nb_O[f] / 2))
FAM = pd.DataFrame(famrows); FAM.to_csv(OUT + "/by_family_chosen.csv", index=False)
print(FAM.round(3).to_string(index=False), flush=True)

# status categories (U / built / V) and fill-loss shares for the INCONCLUSIVE rule
cat_rows = []
for per_key, Ps in (("choice", PC), ("report", PR)):
    for mo in (False, True):
        Fx = LOGS[(per_key, mo)][1]
        nfx = neg_fills(Fx)
        tot = -nfx.pnl.sum() if len(nfx) else 0.0
        by = collections.Counter(); byg = collections.Counter()
        for ci_, v in zip(nfx.ci, nfx.pnl):
            by[STATUS.get(int(ci_), "V")] += -v; byg[(GROUP.get(int(ci_), "V"), STATUS.get(int(ci_), "V"))] += -v
        for k_, v in sorted(byg.items()):
            cat_rows.append(dict(period=per_key, model="O" if mo else "P", group=k_[0], status=k_[1], fill_loss=v, share=v / tot if tot else float("nan"), total_loss=tot))
CAT = pd.DataFrame(cat_rows); CAT.to_csv(OUT + "/fill_loss_by_calendar_status.csv", index=False)
print(CAT.round(3).to_string(index=False), flush=True)
U_share = {f"{p}_{m}": float(CAT[(CAT.period == p) & (CAT.model == m) & (CAT.status == "U")].share.sum()) for p in ("choice", "report") for m in ("P", "O")}
RES["U_share"] = U_share
print("U share of fill loss", U_share, flush=True)
# fill loss by family x status (report, P) for the list of unbuilt families
fl = collections.defaultdict(float)
for ci_, v in zip(nfP.ci, nfP.pnl):
    fl[(fam_of[int(ci_)], STATUS.get(int(ci_), "V"), cal[str(int(ci_))]["why"][:70] if str(int(ci_)) in cal else "")] += -v
pd.DataFrame([dict(family=k[0], status=k[1], why=k[2], fill_loss=v, share=v / (-nfP.pnl.sum())) for k, v in sorted(fl.items(), key=lambda x: -x[1])]).to_csv(OUT + "/fill_loss_by_family_status_report_P.csv", index=False)

# halves (28 and 29 Nov), model P and O
hal = []
for mo, k in ((False, "P"), (True, "O")):
    Fx = LOGS[("report", mo)][1]; nfx = neg_fills(Fx); gfx = in_gate(G, nfx.ci, nfx.minute)
    lgx = LOGS[("report", mo)][3]; gqx = in_gate(G, PR.ci[lgx["rows"]], PR.minute[lgx["rows"]]); qdays = PR.date[lgx["rows"]]
    rab = ALL[(lab(CHOSEN), k, "ab")][0]
    for di, d in enumerate(PR.days):
        m_ = (nfx.date == d).values
        loss = -nfx.pnl[m_].sum(); lin = -nfx.pnl[m_ & gfx].sum()
        hal.append(dict(day=d, model=k, D1=lin / loss if loss > 0 else float("nan"), fill_loss=loss, fill_loss_in=lin, D2=float(gqx[qdays == d].mean()),
                        quoted=int((qdays == d).sum()), D3=rab["daily"][di]["net"]))
HAL = pd.DataFrame(hal); HAL.to_csv(OUT + "/halves.csv", index=False); print(HAL.round(3).to_string(index=False), flush=True)

# cluster concentration of the fill loss (gamma event), and bootstrap of D1 over events
ev_loss = collections.defaultdict(lambda: [0.0, 0.0])
for ci_, v, g_ in zip(nfP.ci, nfP.pnl, gnfP):
    e = ev_of[int(ci_)]; ev_loss[e][0] += -v; ev_loss[e][1] += -v * int(g_)
tot_loss = sum(v[0] for v in ev_loss.values()); srt = sorted(ev_loss.values(), key=lambda x: -x[0])
top = {f"top{n}": float(sum(v[0] for v in srt[:n]) / tot_loss) for n in (1, 3, 10)}
srt_in = sorted(ev_loss.values(), key=lambda x: -x[1]); tot_in = sum(v[1] for v in ev_loss.values())
top_in = {f"top{n}_in_windows": float(sum(v[1] for v in srt_in[:n]) / tot_in) if tot_in > 0 else float("nan") for n in (1, 3, 10)}
rng = np.random.default_rng(7); arr = np.array(list(ev_loss.values())); bs = []
for _ in range(2000):
    s = arr[rng.integers(0, len(arr), len(arr))]; bs.append(s[:, 1].sum() / s[:, 0].sum() if s[:, 0].sum() > 0 else np.nan)
boot = [float(np.nanpercentile(bs, 5)), float(np.nanpercentile(bs, 95))]
RES["clusters"] = dict(events_with_fill_loss=len(ev_loss), **top, **top_in, boot_D1_p5_p95=boot)
print("clusters", RES["clusters"], flush=True)

# start-time shift +-15 min (group S only), chosen widths
sh = []
for shift in (-15, 0, 15):
    Gs = A.build_gate(cal, *SYM[CHOSEN[0]], start_pre=STARTW[CHOSEN[1]], start_shift=shift)
    row = dict(shift_min=shift)
    for mo, k in ((False, "P"), (True, "O")):
        m = metrics(Gs, PR, mo, "report")
        r_ab, _, _, _ = A.account(PR, mo, gate=Gs, thin=True, adverse=True)
        row.update({f"D1_{k}": m["D1"], f"D2_{k}": m["D2"], f"D3_{k}": r_ab["usd_per_day"]})
    sh.append(row)
SHF = pd.DataFrame(sh); SHF.to_csv(OUT + "/start_shift.csv", index=False); print(SHF.round(3).to_string(index=False), flush=True)

# group V ("no calendar") on its own and per built group: fill loss and quoted-minute shares, ungated account P/O, 28-29
gv = []
for mo, k in ((False, "P"), (True, "O")):
    Fx = LOGS[("report", mo)][1]; lgx = LOGS[("report", mo)][3]; nfx = neg_fills(Fx)
    qc = collections.Counter(GROUP.get(int(c_), "V") + ("/" + STATUS.get(int(c_), "V")) for c_ in PR.ci[lgx["rows"]])
    lc = collections.Counter(); lcin = collections.Counter()
    gfx = in_gate(G, nfx.ci, nfx.minute)
    for c_, v, g_ in zip(nfx.ci, nfx.pnl, gfx):
        key = GROUP.get(int(c_), "V") + "/" + STATUS.get(int(c_), "V"); lc[key] += -v; lcin[key] += -v * int(g_)
    rwx = LOGS[("report", mo)][2]
    rc = collections.Counter()
    for c_, v in zip(rwx.ci, rwx.reward):
        rc[GROUP.get(int(c_), "V") + "/" + STATUS.get(int(c_), "V")] += v
    for key in sorted(set(qc) | set(lc) | set(rc)):
        gv.append(dict(model=k, group_status=key, quoted_minutes=qc[key], fill_loss=lc[key], fill_loss_in_windows=lcin[key], reward_after_1usd=rc[key]))
GV = pd.DataFrame(gv); GV.to_csv(OUT + "/by_group_ungated.csv", index=False); print(GV.round(2).to_string(index=False), flush=True)

# net per day of the ungated and gated accounts, markets involved (names are not written: ci only)
RES["chosen_row"] = {k: v for k, v in CHO.items()}
RES["live_note"] = "D1_live/D2_live restrict to market-minutes with >=1 print in the preceding 360 min"
json.dump(RES, open(OUT + "/all_results.json", "w"), indent=1, default=float)
print("done", round(time.time() - t0), "s", flush=True)
