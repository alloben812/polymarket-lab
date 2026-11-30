"""Analysis of the out-of-sample run exactly as protocol.md says (30 cells, decision rule, secondary tables, checks).
usage: python3 -I analyze.py <data_dir> <out_dir> [ev_subdir=ev] [tag=oos]
Writes <out_dir>/summary.json (oos) or <out_dir>/summary_<tag>.json, and <data_dir>/analysis_<tag>/ tables.
"""
import sys, os, glob, json
import numpy as np
import pandas as pd

D, OUT = sys.argv[1], sys.argv[2]
EVD = sys.argv[3] if len(sys.argv) > 3 else "ev"
TAG = sys.argv[4] if len(sys.argv) > 4 else "oos"
DS = (1, 2, 5, 10, 30); BS = (20, 50); VS = ("exit", "mid", "hold")
VNAME = {"exit": "V_exit10", "mid": "V_mid10", "hold": "V_hold"}
NBOOT = 2000
rng = np.random.default_rng(20261130)

G = pd.read_parquet(f"{D}/games.parquet")
PH = json.load(open(f"{D}/planned_hours.json"))
files = sorted(glob.glob(f"{D}/{EVD}/*.json"))
hours_done = sorted(os.path.basename(f)[:13] for f in files)
JS = [json.load(open(f)) for f in files]
EV = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{D}/{EVD}/*.parquet"))], ignore_index=True)
planned = set(PH["hours"])
EV = EV[EV.game_key.notna()].copy()
EV = EV[EV.game_key.isin(set(G.game_key))].copy()
# drop exact duplicates (an extra hour computed twice is impossible by construction; keep the guard)
EV = EV.drop_duplicates(["kind", "token", "tdet_ms"]).copy()
# processed games: games with at least one planned hour processed
G["hours_l"] = G.hours.str.split(",") if "hours" in G else None
done_set = set(hours_done)
G["n_hours"] = G.hours_l.map(len); G["n_done"] = G.hours_l.map(lambda h: sum(x in done_set for x in h))
GP = G[(G.n_done > 0) | G.game_key.isin(set(EV.game_key))].copy()
GP = GP.sort_values("start").reset_index(drop=True)
games_list = list(GP.game_key)
half_n = (len(games_list) + 1) // 2
FIRST_HALF = set(games_list[:half_n])
span_days = (G.start.max() - G.start.min()).total_seconds() / 86400
WEEKS = span_days / 7
EV["start"] = EV.game_key.map(dict(zip(G.game_key, G.start)))
EV["preseason"] = EV.game_key.map(dict(zip(G.game_key, G.preseason))) if "preseason" in G else False
EV["day"] = pd.to_datetime(EV.start).dt.strftime("%Y-%m-%d")
EV["bought_px"] = np.where(EV.dir > 0, EV.bk_det, 1 - EV.bb_det)


def pnl_cols(df, pre, D_, B, v):
    k = f"{pre}d{D_}_b{B}"
    if v == "exit":
        return df[f"{k}_vexit"] - df[f"{k}_cost"] - df[f"{k}_fee"] - df[f"{k}_xfee"]
    if v == "mid":
        return df[f"{k}_vmid"] - df[f"{k}_cost"] - df[f"{k}_fee"]
    return df[f"{k}_vhold"] - df[f"{k}_cost"] - df[f"{k}_fee"]


def boot(game_tot, games):
    """bootstrap over games (all processed games; games without events count 0)"""
    arr = np.array([game_tot.get(g, 0.0) for g in games])
    if len(arr) == 0:
        return (np.nan, np.nan)
    idx = rng.integers(0, len(arr), size=(NBOOT, len(arr)))
    s = arr[idx].sum(axis=1)
    return (float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5)))


def cell(df, pre, D_, B, v, games=None, do_boot=True):
    games = games_list if games is None else games
    e = df[df[f"ok_d{D_}"]].copy()
    k = f"{pre}d{D_}_b{B}"
    e["pnl"] = pnl_cols(e, pre, D_, B, v)
    n_missing = int(e.pnl.isna().sum())
    e = e[e.pnl.notna()]
    filled = e[e[f"{k}_sh"] > 0]
    gt = e.groupby("game_key").pnl.sum()
    tot = float(e.pnl.sum())
    top = gt.sort_values(ascending=False)
    r = {"D": D_, "B": B, "valuation": VNAME[v], "events": int(len(e)), "filled": int(len(filled)),
         "filled_games": int(filled.game_key.nunique()), "games_with_events": int(e.game_key.nunique()),
         "total_usd": round(tot, 2), "usd_per_week": round(tot / WEEKS, 2) if WEEKS else None,
         "events_missing_value": n_missing,
         "top_game": top.index[0] if len(top) else None, "top_game_usd": round(float(top.iloc[0]), 2) if len(top) else None,
         "top_game_share": round(float(top.iloc[0]) / tot, 3) if len(top) and tot > 0 else None,
         "without_top3_usd": round(tot - float(top.iloc[:3].sum()), 2) if len(top) else None,
         "top_fill_usd": round(float(filled.pnl.max()), 2) if len(filled) else None,
         "first_half_usd": round(float(e[e.game_key.isin(FIRST_HALF)].pnl.sum()), 2),
         "second_half_usd": round(float(e[~e.game_key.isin(FIRST_HALF)].pnl.sum()), 2)}
    if do_boot:
        lo, hi = boot(gt.to_dict(), games)
        r["ci_low"] = round(lo, 2); r["ci_high"] = round(hi, 2)
        r["ci_low_week"] = round(lo / WEEKS, 2); r["ci_high_week"] = round(hi / WEEKS, 2)
    return r


P = EV[EV.kind == "primary"].copy()
A = EV[EV.kind == "alltimes"].copy()
cells = [cell(P, "", D_, B, v) for D_ in DS for B in BS for v in VS]
dec = [c for c in cells if c["D"] == 5 and c["B"] == 50 and c["valuation"] == "V_exit10"][0]
cond = {"a": dec["filled"] >= 150 and dec["filled_games"] >= 40,
        "b": dec["total_usd"] > 0 and dec["ci_low"] > 0,
        "c": dec["first_half_usd"] > 0 and dec["second_half_usd"] > 0,
        "d": dec["top_game_share"] is not None and dec["top_game_share"] <= 0.25,
        "e": dec["without_top3_usd"] is not None and dec["without_top3_usd"] > 0}
if all(cond.values()):
    verdict = "PASS"
elif cond["a"] and dec["total_usd"] <= 0:
    verdict = "FAIL"
else:
    verdict = "INCONCLUSIVE"

# ---------- secondary tables ----------
sec = {}
sec["alltimes"] = [cell(A, "", D_, B, v) for D_ in DS for B in BS for v in VS]
sec["fade"] = [cell(P, "f_", D_, B, v) for D_ in DS for B in BS for v in VS]
for nm, mask in (("bought_le_050", P.bought_px <= 0.50), ("bought_gt_050", P.bought_px > 0.50),
                 ("dir_up", P.dir > 0), ("dir_down", P.dir < 0), ("regular_season", ~P.preseason.astype(bool)),
                 ("preseason", P.preseason.astype(bool))):
    sec[nm] = [cell(P[mask], "", 5, B, v) for B in BS for v in VS]
# assumed full fill at the limit price, and filled vs unfilled
ff = {}
for B in BS:
    for v in VS:
        e = P[P.ok_d5].copy()
        if v == "exit":
            e["ffp"] = e[f"ff_b{B}_vexit"] - e[f"ff_b{B}_cost"] - e[f"ff_b{B}_fee"] - e[f"ff_b{B}_xfee"]
        else:
            e["ffp"] = e[f"ff_b{B}_v{v}"] - e[f"ff_b{B}_cost"] - e[f"ff_b{B}_fee"]
        e = e[e.ffp.notna()]
        fl = e[f"d5_b{B}_sh"] > 0
        ff[f"B{B}_{VNAME[v]}"] = {"events": int(len(e)), "fill_rate": round(float(fl.mean()), 3) if len(e) else None,
                                  "full_fill_total": round(float(e.ffp.sum()), 2),
                                  "full_fill_total_filled_events": round(float(e[fl].ffp.sum()), 2),
                                  "full_fill_total_unfilled_events": round(float(e[~fl].ffp.sum()), 2),
                                  "per_event_filled": round(float(e[fl].ffp.mean()), 3) if fl.any() else None,
                                  "per_event_unfilled": round(float(e[~fl].ffp.mean()), 3) if (~fl).any() else None}
sec["full_fill"] = ff
# per-day and per-game (decision cell)
e = P[P.ok_d5].copy(); e["pnl"] = pnl_cols(e, "", 5, 50, "exit"); e["filled"] = e.d5_b50_sh > 0
perday = e.groupby("day").agg(events=("pnl", "size"), filled=("filled", "sum"), games=("game_key", "nunique"), usd=("pnl", "sum")).round(2)
pergame = e.groupby("game_key").agg(start=("start", "first"), events=("pnl", "size"), filled=("filled", "sum"), usd=("pnl", "sum"),
                                    pre=("preseason", "first")).sort_values("usd")
# thin games: gamma volume of the market
vol = {}
try:
    for ev_ in json.load(open(f"{D}/raw/gamma/gamma_nhl_events.json")):
        for m in ev_.get("markets", []):
            if m.get("sportsMarketType") == "moneyline":
                vol[ev_["slug"]] = float(m.get("volumeNum") or 0)
except Exception:
    pass
pergame["volume"] = pergame.index.map(lambda g: vol.get(g, np.nan))
if pergame.volume.notna().any():
    med = float(GP.game_key.map(lambda g: vol.get(g, np.nan)).median())
    thin = set(pergame.index[pergame.volume < med])
    sec["thin_games_below_median_volume"] = {"median_volume": med, "usd": round(float(pergame.loc[list(thin)].usd.sum()), 2),
                                             "games": len(thin), "usd_other": round(float(pergame.drop(list(thin)).usd.sum()), 2)}

# ---------- checks ----------
chk = {"n": 0, "full": 0, "recv_n": 0, "recv_full": 0}
look = {"det_recv_after_order_d1": 0, "det_recv_after_order_d5": 0}
for j in JS:
    for k in chk:
        chk[k] += j["chk"].get(k, 0)
    for k in look:
        look[k] += j["look"].get(k, 0)
checks = {"replay_match_receive_clock": round(chk["recv_full"] / chk["recv_n"], 4) if chk["recv_n"] else None,
          "replay_checks": chk["recv_n"], "replay_match_venue_clock": round(chk["full"] / chk["n"], 4) if chk["n"] else None,
          "lookahead_detection_row_received_after_order": look,
          "exit_where": e[e.filled].exit_where.value_counts().to_dict(),
          "exit_partly_unabsorbed": int((e[e.filled].d5_b50_unabs > 1e-9).sum()),
          "exit_unabsorbed_shares_share": round(float(e[e.filled].d5_b50_unabs.sum() / max(e[e.filled].d5_b50_sh.sum(), 1e-9)), 4),
          "orders_not_placed_resolved_d5": int((~P.ok_d5).sum()),
          "vmid_missing_d5_b50": int(P[P.ok_d5].d5_b50_vmid.isna().sum())}
fl = e[e.filled].sort_values("pnl", ascending=False)
checks["top_fill"] = fl.head(1)[["game_key", "tdet_ms", "pnl"]].to_dict("records")
checks["top5_fills_usd"] = [round(x, 2) for x in fl.pnl.head(5)]
checks["total_without_top_fill"] = round(float(e.pnl.sum() - (fl.pnl.iloc[0] if len(fl) else 0)), 2)

# ---------- live program ----------
live = {}
nights = e.assign(night=(pd.to_datetime(e.tdet_ms, unit="ms", utc=True) - pd.Timedelta(hours=12)).dt.strftime("%Y-%m-%d"))
pn = nights.groupby("night").agg(ev=("pnl", "size"), fl=("filled", "sum"))
live["nights"] = int(len(pn)); live["events_per_night_median"] = float(pn.ev.median()); live["events_per_night_max"] = int(pn.ev.max())
live["filled_per_night_median"] = float(pn.fl.median()); live["filled_per_night_max"] = int(pn.fl.max())
iv = []
for r in e[e.filled].itertuples():
    t_in = r.tdet_ms + int((5 + r.L) * 1000)
    t_out = r.tdet_ms + 600000 + int(r.L * 1000)
    if not np.isnan(r.res_ms):
        t_out = min(t_out, r.res_ms)
    iv.append((t_in, 1)); iv.append((t_out, -1))
iv.sort(); cur = mx = 0
for _, s in iv:
    cur += s; mx = max(mx, cur)
live["max_open_positions"] = mx; live["capital_at_50usd"] = mx * 50
live["exit_not_fully_filled_share"] = round(checks["exit_partly_unabsorbed"] / max(int(e.filled.sum()), 1), 3)

S = {"tag": TAG, "verdict": verdict, "conditions": cond, "decision_cell": dec, "cells": cells, "weeks": round(WEEKS, 3),
     "games_planned": int(len(G)), "games_processed": len(games_list),
     "games_fully_processed": int((GP.n_done == GP.n_hours).sum()),
     "hours_planned": len(planned), "hours_processed": len(set(hours_done) & planned), "hours_extra": len(set(hours_done) - planned),
     "events_primary": int(len(P)), "events_alltimes": int(len(A)), "preseason_games_processed": int(GP.preseason.sum()) if "preseason" in GP else None,
     "secondary": sec, "checks": checks, "live": live, "n_cells_run": len(cells) + len(sec["alltimes"]) + len(sec["fade"])}
os.makedirs(OUT, exist_ok=True)
json.dump(S, open(f"{OUT}/summary.json" if TAG == "oos" else f"{OUT}/summary_{TAG}.json", "w"), indent=1, default=str)
AD = f"{D}/analysis_{TAG}"; os.makedirs(AD, exist_ok=True)
perday.to_csv(f"{AD}/perday.csv"); pergame.to_csv(f"{AD}/pergame.csv")
pd.DataFrame(cells).to_csv(f"{AD}/cells.csv", index=False)
for k in ("alltimes", "fade"):
    pd.DataFrame(sec[k]).to_csv(f"{AD}/cells_{k}.csv", index=False)
print("verdict", verdict, cond)
print("decision", json.dumps(dec))
print("games processed", len(games_list), "hours", S["hours_processed"], "/", len(planned), "events", len(P))
