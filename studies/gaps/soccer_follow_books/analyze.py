"""Analysis exactly as protocol.md says: 24 cells per family, decision rule, secondary tables, checks.
usage: python3 -I analyze.py <data_dir> <study_dir> [ev_subdir=ev] [tag=main]
Writes <study_dir>/out/summary_<tag>.json, out/events.csv (decision cell, one row per event), out/cells_*.csv, out/permatch/perday csv.
"""
import sys, os, glob, json, math
import numpy as np
import pandas as pd

D, S = sys.argv[1], sys.argv[2]
EVS = sys.argv[3] if len(sys.argv) > 3 else "ev"
TAG = sys.argv[4] if len(sys.argv) > 4 else "main"
OUT = f"{S}/out"; os.makedirs(OUT, exist_ok=True)
DS = (1, 2, 5, 10); BS = (20, 50); VS = ("exit", "mid", "hold")
VNAME = {"exit": "V_exit10", "mid": "V_mid10", "hold": "V_hold"}
NBOOT = 2000
rng = np.random.default_rng(20261130)

MK = pd.read_parquet(f"{D}/markets.parquet")
PH = json.load(open(f"{D}/planned_hours.json"))
cand = PH["candidates"]
done = {}
for l in open(f"{D}/{EVS}/hours_done.jsonl"):
    r = json.loads(l)
    if not r.get("failed") and not r.get("skipped"):
        done[r["tag"]] = r
failed = [r_ for r_ in (json.loads(l) for l in open(f"{D}/{EVS}/hours_done.jsonl")) if r_.get("failed") and r_["tag"] not in done]
proc = sorted(done)
files = sorted(glob.glob(f"{D}/{EVS}/*.parquet"))
JS = [json.load(open(f)) for f in sorted(glob.glob(f"{D}/{EVS}/*.json"))]
EV = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True) if files else pd.DataFrame()
EV = EV[EV.tag.isin(proc)].copy()
EV = EV.drop_duplicates(["m", "D", "t0_ms"]).copy()
for c in ("event", "fam", "start", "in_sample", "oos", "slug"):
    EV[c] = EV.m.map(MK[c].to_dict())
EV["start"] = pd.to_datetime(EV.start, utc=True)
EV["day"] = EV.start.dt.strftime("%Y-%m-%d")
EV["placed"] = (~EV.resolved_before_order) & EV.alive

# processed matches per family
M1 = MK.drop_duplicates("event")[["event", "fam", "start", "in_sample", "oos"]].copy()
M1["start"] = pd.to_datetime(M1.start, utc=True)
procset = set(proc)
def inplay_done(st):
    h = st.floor("h"); n = 0
    while h <= st + pd.Timedelta(minutes=135):
        if h + pd.Timedelta(hours=1) > st and h.strftime("%Y-%m-%dT%H") in procset:
            n += 1
        h += pd.Timedelta(hours=1)
    return n
M1["n_done"] = [inplay_done(s) for s in M1.start]
evm = set(EV.event)
M1["processed"] = (M1.n_done > 0) | M1.event.isin(evm)
cand_start, cand_end = pd.Timestamp(cand[0].replace("T", " ") + ":00"), pd.Timestamp(cand[-1].replace("T", " ") + ":00")
WEEKS = (cand_end - cand_start).total_seconds() / (7 * 86400)
SCALE = len(cand) / max(len(proc), 1)


def pnl(df, pre, B, v):
    k = f"{pre}b{B}"
    if v == "exit":
        return df[f"{k}_vexit"] - df[f"{k}_cost"] - df[f"{k}_fee"] - df[f"{k}_xfee"]
    if v == "mid":
        return df[f"{k}_vmid"] - df[f"{k}_cost"] - df[f"{k}_fee"]
    return df[f"{k}_vhold"] - df[f"{k}_cost"] - df[f"{k}_fee"]


def boot(tot, matches):
    arr = np.array([tot.get(g, 0.0) for g in matches])
    if len(arr) == 0:
        return (np.nan, np.nan)
    idx = rng.integers(0, len(arr), size=(NBOOT, len(arr)))
    s = arr[idx].sum(axis=1)
    return (float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5)))


def cell(df, pre, D_, B, v, matches, first_half, do_boot=True):
    e = df[(df.D == D_) & df.placed].copy()
    k = f"{pre}b{B}"
    e["pnl"] = pnl(e, pre, B, v)
    n_missing = int(e.pnl.isna().sum())
    e = e[e.pnl.notna()]
    fl = e[e[f"{k}_sh"] > 0]
    gt = e.groupby("event").pnl.sum()
    tot = float(e.pnl.sum())
    top = gt.sort_values(ascending=False)
    r = {"D": D_, "B": B, "valuation": VNAME[v], "events": int(len(e)), "filled": int(len(fl)),
         "filled_matches": int(fl.event.nunique()), "matches_with_events": int(e.event.nunique()),
         "total_usd": round(tot, 2), "usd_per_week": round(tot * SCALE / WEEKS, 2),
         "events_missing_value": n_missing,
         "top_match": top.index[0] if len(top) else None, "top_match_usd": round(float(top.iloc[0]), 2) if len(top) else None,
         "top_match_share": round(float(top.iloc[0]) / tot, 3) if len(top) and tot > 0 else None,
         "without_top3_usd": round(tot - float(top.iloc[:3].sum()), 2) if len(top) else None,
         "top_fill_usd": round(float(fl.pnl.max()), 2) if len(fl) else None,
         "first_half_usd": round(float(e[e.event.isin(first_half)].pnl.sum()), 2),
         "second_half_usd": round(float(e[~e.event.isin(first_half)].pnl.sum()), 2)}
    if do_boot:
        lo, hi = boot(gt.to_dict(), matches)
        r["ci_low"] = round(lo, 2); r["ci_high"] = round(hi, 2)
    return r


def decide(dec, gate_ok):
    cond = {"a": dec["filled"] >= 150 and dec["filled_matches"] >= 40,
            "b": dec["total_usd"] > 0 and dec.get("ci_low", -1) > 0,
            "c": dec["first_half_usd"] > 0 and dec["second_half_usd"] > 0,
            "d": dec["top_match_share"] is not None and dec["top_match_share"] <= 0.25,
            "e": dec["without_top3_usd"] is not None and dec["without_top3_usd"] > 0}
    if not gate_ok:
        v = "INCONCLUSIVE"
    elif all(cond.values()):
        v = "PASS"
    elif cond["a"] and dec["total_usd"] <= 0:
        v = "FAIL"
    else:
        v = "INCONCLUSIVE"
    return v, cond


# replay check
chk = {"n": 0, "full": 0, "bid": 0, "ask": 0}
cn = {}
for j in JS:
    if j.get("tag") not in procset:
        continue
    for k in chk:
        chk[k] += j["chk"].get(k, 0)
    for k, x in j["cnts"].items():
        cn[k] = cn.get(k, 0) + x
EVp = EV[EV.placed & EV.chk_ok.notna()] if "chk_ok" in EV else EV.iloc[0:0]
gate = {}
for D_ in DS:
    x = EVp[EVp.D == D_]
    gate[D_] = (round(float(x.chk_ok.mean()), 4) if len(x) else None, int(len(x)))
gate_ok = gate[5][0] is not None and gate[5][0] >= 0.97

# recording gaps: in-play out-of-sample matches whose markets have no row at all in an hour (hours with the mk_rows diagnostic)
EVIDX = MK.groupby("event").indices
oosM = M1[M1.oos]
gaps = {"hours_with_diagnostic": 0, "match_hours": 0, "match_hours_no_row_any_market": 0, "markets_in_play": 0, "markets_in_play_with_row": 0}
for j in JS:
    if j.get("tag") not in procset or "mk_rows" not in j:
        continue
    h = pd.Timestamp(j["tag"].replace("T", " ") + ":00", tz="UTC")
    rows_ = set(j["mk_rows"])
    gaps["hours_with_diagnostic"] += 1
    sub = oosM[(oosM.start < h + pd.Timedelta(hours=1)) & (oosM.start + pd.Timedelta(minutes=135) >= h)]
    for ev_ in sub.event:
        idx = EVIDX[ev_]
        have = [i in rows_ for i in idx]
        gaps["match_hours"] += 1; gaps["match_hours_no_row_any_market"] += int(not any(have))
        gaps["markets_in_play"] += len(idx); gaps["markets_in_play_with_row"] += int(sum(have))

S_out = {"tag": TAG, "recording_gaps": gaps, "protocol_sha256_note": "checked in results.md", "hours_candidate": len(cand), "hours_processed": len(proc),
         "hours_failed": [f["tag"] for f in failed], "weeks": round(WEEKS, 3), "scale": round(SCALE, 3),
         "replay_gate_D5": gate[5], "replay_by_D": gate, "counts": cn, "families": {}}
allcells = {}
FAMS = ("soccer-top-ml", "soccer-other-ml")
frames = {}
for fam in FAMS + ("pooled",):
    fm = M1[M1.fam.isin(FAMS if fam == "pooled" else [fam])]
    oos = fm[fm.oos & fm.processed].sort_values("start")
    ins = fm[fm.in_sample & fm.processed].sort_values("start")
    mlist = list(oos.event)
    half = set(mlist[:(len(mlist) + 1) // 2])
    Eo = EV[EV.event.isin(set(oos.event))]
    cells = [cell(Eo, "", D_, B, v, mlist, half) for D_ in DS for B in BS for v in VS]
    dec = [c for c in cells if c["D"] == 5 and c["B"] == 50 and c["valuation"] == "V_exit10"][0]
    verdict, cond = decide(dec, gate_ok)
    r = {"matches_planned": int(fm.oos.sum()) and int(fm[fm.oos].shape[0]), "matches_processed": len(mlist),
         "matches_in_sample_processed": int(len(ins)), "decision": dec, "conditions": cond, "verdict": verdict if fam != "pooled" else "n/a (no role)",
         "cells": cells}
    # secondary
    sec = {}
    sec["fade"] = [cell(Eo, "f_", D_, B, v, mlist, half) for D_ in DS for B in BS for v in VS]
    ilist = list(ins.event)
    ihalf = set(ilist[:(len(ilist) + 1) // 2])
    Ei = EV[EV.event.isin(set(ins.event))]
    sec["insample"] = [cell(Ei, "", D_, B, v, ilist, ihalf) for D_ in DS for B in BS for v in VS]
    # split by entry price (decision cell)
    d5 = Eo[(Eo.D == 5) & Eo.placed].copy()
    d5["px"] = np.where(d5.b50_sh > 0, d5.b50_cost / d5.b50_sh.where(d5.b50_sh > 0, 1), d5.c_lim)
    for nm, mask in (("entry_le_050", d5.px <= 0.50), ("entry_gt_050", d5.px > 0.50), ("dir_up", d5.dir > 0), ("dir_down", d5.dir < 0)):
        sec[nm] = [cell(Eo[Eo.index.isin(d5[mask].index)], "", 5, B, v, mlist, half) for B in BS for v in VS]
    # fill-rate dependence: assumed full fill
    ff = {}
    for B in BS:
        for v in VS:
            e = d5.copy()
            if v == "exit":
                e["ffp"] = e[f"ff_b{B}_vexit"] - e[f"ff_b{B}_cost"] - e[f"ff_b{B}_fee"] - e[f"ff_b{B}_xfee"]
            else:
                e["ffp"] = e[f"ff_b{B}_v{v}"] - e[f"ff_b{B}_cost"] - e[f"ff_b{B}_fee"]
            e = e[e.ffp.notna()]
            fl = e[f"b{B}_sh"] > 0
            e["real"] = pnl(e, "", B, v)
            ff[f"B{B}_{VNAME[v]}"] = {"events": int(len(e)), "fill_rate": round(float(fl.mean()), 3) if len(e) else None,
                                      "real_total": round(float(e.real.sum()), 2),
                                      "assumed_full_fill_total": round(float(e.ffp.sum()), 2),
                                      "assumed_total_filled_events": round(float(e[fl].ffp.sum()), 2),
                                      "assumed_total_unfilled_events": round(float(e[~fl].ffp.sum()), 2),
                                      "assumed_per_event_filled": round(float(e[fl].ffp.mean()), 3) if fl.any() else None,
                                      "assumed_per_event_unfilled": round(float(e[~fl].ffp.mean()), 3) if (~fl).any() else None}
    sec["full_fill"] = ff
    # per-match and per-day (decision cell)
    d5["pnl"] = pnl(d5, "", 5 and 50, "exit") if False else (d5.b50_vexit - d5.b50_cost - d5.b50_fee - d5.b50_xfee)
    d5["filled"] = d5.b50_sh > 0
    permatch = d5.groupby("event").agg(start=("start", "first"), events=("pnl", "size"), filled=("filled", "sum"), usd=("pnl", "sum")).sort_values("usd")
    perday = d5.groupby("day").agg(events=("pnl", "size"), filled=("filled", "sum"), matches=("event", "nunique"), usd=("pnl", "sum")).round(2)
    perhour = d5.groupby("tag").agg(events=("pnl", "size"), filled=("filled", "sum"), usd=("pnl", "sum")).round(2)
    permatch.to_csv(f"{OUT}/permatch_{fam}_{TAG}.csv"); perday.to_csv(f"{OUT}/perday_{fam}_{TAG}.csv"); perhour.to_csv(f"{OUT}/perhour_{fam}_{TAG}.csv")
    sec["per_day_summary"] = {"days": int(len(perday)), "positive_days": int((perday.usd > 0).sum()), "best_day_usd": float(perday.usd.max()) if len(perday) else None,
                              "worst_day_usd": float(perday.usd.min()) if len(perday) else None}
    sec["per_match_summary"] = {"matches_with_fills": int((permatch.filled > 0).sum()), "positive_matches": int((permatch.usd > 0).sum()),
                                "negative_matches": int((permatch.usd < 0).sum()), "best_3": [round(x, 2) for x in permatch.usd.tail(3)[::-1]],
                                "worst_3": [round(x, 2) for x in permatch.usd.head(3)]}
    fl = d5[d5.filled].sort_values("pnl", ascending=False)
    sec["checks"] = {"exit_partly_unabsorbed": int((fl.b50_unabs > 1e-9).sum()),
                     "exit_unabsorbed_share_of_shares": round(float(fl.b50_unabs.sum() / max(fl.b50_sh.sum(), 1e-9)), 4),
                     "exit_resolved_before_exit": int(fl.exit_resolved.sum()),
                     "vmid_missing_d5_b50": int(d5.b50_vmid.isna().sum()),
                     "top5_fills_usd": [round(x, 2) for x in fl.pnl.head(5)],
                     "total_without_top_fill": round(float(d5.pnl.sum() - (fl.pnl.iloc[0] if len(fl) else 0)), 2),
                     "median_fill_cost_usd": round(float(fl.b50_cost.median()), 2) if len(fl) else None,
                     "fills_below_B": int((fl.b50_cost < 49.99).sum()),
                     "events_all_D5": int(len(Eo[Eo.D == 5])),
                     "events_dropped_not_alive_D5": int(((Eo.D == 5) & ~Eo.alive).sum()),
                     "events_no_order_resolved_D5": int(((Eo.D == 5) & Eo.resolved_before_order).sum()),
                     "lookahead_rows_last_used_after_t0_plus_D": int((Eo.last_used_rt > Eo.t0_ms + Eo.D * 1000).sum()),
                     "replay_match_events_D5": gate[5]}
    r["secondary"] = sec
    S_out["families"][fam] = r
    frames[fam] = (d5, mlist)
    pd.DataFrame(cells).to_csv(f"{OUT}/cells_{fam}_{TAG}.csv", index=False)
    pd.DataFrame(sec["fade"]).to_csv(f"{OUT}/cells_fade_{fam}_{TAG}.csv", index=False)
    pd.DataFrame(sec["insample"]).to_csv(f"{OUT}/cells_insample_{fam}_{TAG}.csv", index=False)

# events.csv: decision cell, one row per event (out-of-sample and in-sample marked)
d5all = EV[(EV.D == 5) & EV.placed & EV.fam.isin(FAMS)].copy()
d5all["filled"] = d5all.b50_sh > 0
d5all["entry_px"] = np.where(d5all.filled, d5all.b50_cost / d5all.b50_sh.where(d5all.filled, 1), np.nan)
d5all["pnl_exit"] = d5all.b50_vexit - d5all.b50_cost - d5all.b50_fee - d5all.b50_xfee
d5all["pnl_assumed_full_fill_exit"] = d5all.ff_b50_vexit - d5all.ff_b50_cost - d5all.ff_b50_fee - d5all.ff_b50_xfee
d5all["t0_utc"] = pd.to_datetime(d5all.t0_ms, unit="ms", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3]
cols = ["fam", "in_sample", "event", "slug", "tag", "t0_utc", "dir", "L", "ext", "last_pr", "n_pre", "n_win", "c_lim", "filled", "entry_px",
        "b50_sh", "b50_cost", "b50_fee", "b50_vexit", "b50_xfee", "b50_unabs", "pnl_exit", "pnl_assumed_full_fill_exit", "hold0", "chk_ok"]
d5all[cols].to_csv(f"{OUT}/events.csv" if TAG == "main" else f"{OUT}/events_{TAG}.csv", index=False)
json.dump(S_out, open(f"{OUT}/summary_{TAG}.json", "w"), indent=1, default=str)
for fam in FAMS:
    d = S_out["families"][fam]
    print(fam, d["verdict"], d["conditions"], json.dumps(d["decision"]))
print("hours", len(proc), "/", len(cand), "gate", gate[5], "counts", cn)
