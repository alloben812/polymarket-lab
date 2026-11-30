"""Addendum 1 tables: buyers B0 / S1 / S2 by delay and size, per family and pooled, out-of-sample and in-sample separately.
usage: python3 -I add1_analyze.py <data_dir> <study_dir>
Reads data/.../add1/rows/*.parquet (add1_compute.py), writes out/addendum_orders.csv, out/add1_tables.md, out/add1_summary.json.
Weekly scaling and the match universe as in analyze.py of the main run (79 processed hours, 1218 candidate hours, matches with an in-play
hour processed or with an event; bootstrap over matches, 2000 resamples, 95%, fixed seed).
"""
import sys, os, glob, json
import numpy as np
import pandas as pd

D, S = sys.argv[1], sys.argv[2]
A = f"{D}/add1"
OUT = f"{S}/out"; os.makedirs(OUT, exist_ok=True)
NBOOT = 2000
rng = np.random.default_rng(20261130)
SIG = (5, 15, 30, 60, 120); BS = (50, 500, 5000)
FAMS = ("pooled", "soccer-top-ml", "soccer-other-ml")

MK = pd.read_parquet(f"{D}/markets.parquet")
PH = json.load(open(f"{D}/planned_hours.json"))
proc = PH["order"][:79]
cand = PH["candidates"]
WEEKS = (pd.Timestamp(cand[-1].replace("T", " ") + ":00") - pd.Timestamp(cand[0].replace("T", " ") + ":00")).total_seconds() / (7 * 86400)
SCALE = len(cand) / len(proc)
files = sorted(glob.glob(f"{A}/rows/*.parquet"))
R = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
done = [json.loads(l) for l in open(f"{A}/hours_done.jsonl")]
failed_hours = sorted(set(r["tag"] for r in done if r.get("failed")) - set(r["tag"] for r in done if not r.get("failed")))
ok_hours = sorted(set(r["tag"] for r in done if not r.get("failed")))
for c in ("fam", "in_sample", "oos", "start", "slug"):
    R[c] = R.m.map(MK[c].to_dict())
R["sample"] = np.where(R.oos, "out", "in")
R["start"] = pd.to_datetime(R.start, utc=True)

# last event of a market in the processed hours (by t0) and events that end in the official resolution within the exit horizon
ev = R.drop_duplicates(["m", "t0_ms"])[["m", "t0_ms"]].sort_values(["m", "t0_ms"])
ev["last_event"] = ~ev.duplicated("m", keep="last") | False
last_set = set(zip(ev[ev.last_event].m, ev[ev.last_event].t0_ms))
R["last_event"] = [(m, t) in last_set for m, t in zip(R.m, R.t0_ms)]
R["kind"] = np.where(R.last_event, "last event of the market in the sample", "earlier event")
R["since_start_min"] = (pd.to_datetime(R.t0_ms, unit="ms", utc=True) - R.start).dt.total_seconds() / 60
R["phase"] = np.where(R.since_start_min < 45, "a: first 45 min after the scheduled start", np.where(R.since_start_min < 75, "b: 45-75 min", "c: 75 min and later (end of the match)"))
R["t0"] = pd.to_datetime(R.t0_ms, unit="ms", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3]

# ---- orders csv (sent orders only)
P = R[R.placed].copy()
csv = pd.DataFrame({"buyer": P.buyer, "delay_s": P.delay, "size_usd": P["size"], "sample": P["sample"], "family": P.fam, "match": P.event,
                    "market": P.slug, "t0_utc": P.t0, "direction_of_move": P["dir"], "real_move": P.real_move,
                    "bought_side": np.where(P.side > 0, "outcome0", "outcome1"), "best_ask": P.best_ask, "dollars_sent": P.sent,
                    "dollars_filled": P.filled, "shares": P.shares, "mean_price": P.mean_price, "fee": P.fee, "exit_value": P.exit_value,
                    "hold_value": P.hold_value, "result_exit": P.res_exit, "result_hold": P.res_hold, "last_event": P.last_event,
                    "exit_resolved_before_600s": P.exit_resolved})
csv.to_csv(f"{OUT}/addendum_orders.csv", index=False)

# ---- universe of processed matches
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
evm = set(R.event)
M1["processed"] = (M1.n_done > 0) | M1.event.isin(evm)
UNI = {}
for smp in ("out", "in"):
    base = M1[M1.processed & (M1.oos if smp == "out" else M1.in_sample)]
    for fam in FAMS:
        b = base if fam == "pooled" else base[base.fam == fam]
        ev_ = sorted(b.event)
        UNI[(smp, fam)] = (ev_, {e: i for i, e in enumerate(ev_)}, None)
IDX = {}
for k, (ev_, mp, _) in UNI.items():
    IDX[k] = rng.integers(0, max(len(ev_), 1), size=(NBOOT, max(len(ev_), 1)))


def vec(df, col, k):
    ev_, mp, _ = UNI[k]
    v = np.zeros(max(len(ev_), 1))
    if len(df):
        g = df.groupby("event")[col].sum()
        for e, x in g.items():
            if e in mp:
                v[mp[e]] += x
    return v


def ci(v, k, scale=1.0):
    s = v[IDX[k]].sum(axis=1) * scale
    return float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))


def ci_ratio(vn, vd, k):
    n = vn[IDX[k]].sum(axis=1); d = vd[IDX[k]].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(d > 0, n / d, np.nan)
    return float(np.nanpercentile(r, 2.5)), float(np.nanpercentile(r, 97.5))


def sub(df, smp, fam, buyer, d, B):
    x = df[(df["sample"] == smp) & (df.buyer == buyer) & (df.delay == d) & (df["size"] == B)]
    if fam != "pooled":
        x = x[x.fam == fam]
    return x


def stats(x, smp, fam, vals, want_ci=True):
    k = (smp, fam)
    tried = int(x.placed.sum()); f = x[x.shares > 0]
    r = {"tried": tried, "filled": int(len(f)), "sent": float(x.sent.sum()), "filled_usd": float(x.filled.sum()), "shares": float(f.shares.sum())}
    r["paid"] = r["filled_usd"] / r["shares"] if r["shares"] > 0 else np.nan
    r["ask"] = float((f.best_ask * f.shares).sum() / r["shares"]) if r["shares"] > 0 else np.nan
    vd = vec(x, "filled", k)
    for v, col in vals:
        vn = vec(x, col, k)
        tot = float(x[col].sum())
        r[f"{v}_tot"] = tot
        r[f"{v}_per_event"] = tot / tried if tried else np.nan
        r[f"{v}_per_dollar"] = tot / r["filled_usd"] if r["filled_usd"] > 0 else np.nan
        r[f"{v}_week"] = tot * SCALE / WEEKS
        if want_ci:
            lo, hi = ci(vn, k, SCALE / WEEKS)
            r[f"{v}_week_lo"], r[f"{v}_week_hi"] = lo, hi
            r[f"{v}_dollar_lo"], r[f"{v}_dollar_hi"] = ci_ratio(vn, vd, k)
            r[f"{v}_event_lo"], r[f"{v}_event_hi"] = (lo * WEEKS / SCALE / tried, hi * WEEKS / SCALE / tried) if tried else (np.nan, np.nan)
    return r


def f2(x, n=2):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.{n}f}"


def fi(x):
    return f"{x:,.0f}"


md = []
summary = {}
VALS_BOTH = (("exit", "res_exit"), ("hold", "res_hold"))
VALS_HOLD = (("hold", "res_hold"),)
for smp, smpname in (("out", "OUT-OF-SAMPLE (the verdict sample of the main run)"), ("in", "IN-SAMPLE (no role in any verdict)")):
    md.append(f"\n## Tables, {smpname}\n")
    md.append("Columns: tried = orders sent (events where the buyer acts); filled = orders with at least one share; sent / filled USD = dollars sent / dollars "
              "filled (capacity); paid = mean price paid per share, ask = mean best ask of the bought side at the order moment, both weighted by shares "
              "(slippage = paid - ask); per event = result / tried; per USD = result / USD filled; per week = result x 15.418 / 13.506; [lo, hi] = 95% "
              "bootstrap interval over matches, 2,000 resamples, of the weekly result. Results in USD after entry and exit fees.\n")
    for buyer, vals in (("B0", VALS_BOTH), ("S1", VALS_BOTH), ("S2", VALS_HOLD)):
        md.append(f"\n### {smp}: buyer {buyer}" + (" (valued by V_hold only)" if buyer == "S2" else " (V_exit10 and V_hold)") + "\n")
        hdr = "| family | delay s | size USD | tried | filled | sent USD | filled USD | paid | ask |"
        sep = "|---|---|---|---|---|---|---|---|---|"
        for v, _ in vals:
            hdr += f" {v}: per event | per USD | per week [lo, hi] |"
            sep += "---|---|---|"
        md.append(hdr); md.append(sep)
        for fam in FAMS:
            for d in SIG:
                for B in BS:
                    x = sub(R, smp, fam, buyer, d, B)
                    s = stats(x, smp, fam, vals)
                    summary[f"{smp}|{buyer}|{fam}|{d}|{B}"] = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in s.items()}
                    line = f"| {fam} | {d} | {B} | {s['tried']} | {s['filled']} | {fi(s['sent'])} | {fi(s['filled_usd'])} | {f2(s['paid'], 3)} | {f2(s['ask'], 3)} |"
                    for v, _ in vals:
                        line += f" {f2(s[v + '_per_event'])} | {f2(s[v + '_per_dollar'], 3)} | {fi(s[v + '_week'])} [{fi(s[v + '_week_lo'])}, {fi(s[v + '_week_hi'])}] |"
                    md.append(line)

# ---- S1 section: share real, gain, loss, break-even precision (from B0, same delay and size)
md.append("\n## S1: how good the signal has to be (out-of-sample and in-sample, from B0 at the same delay and size)\n")
md.append("real move = the mid 600 s after t0 is at least 0.10 beyond L in the direction of the move, or the market resolved in that direction by then. "
          "share real = real events / all events of the sample that reached an order moment (B0 orders sent). gain = mean result per USD filled of B0 on real "
          "moves; loss = minus the mean result per USD filled of B0 on the other moves (positive = B0 loses there). Break-even precision = loss / (gain + loss): "
          "the share of real moves among the events a real-world signal marks that makes S1 break even. A value at or below 0 means B0 does not lose on the "
          "other events at all; above 1 means no precision is enough (gain is negative). n = events with a filled B0 order on real / other moves.\n")
for val, col in (("V_exit10", "res_exit"), ("V_hold", "res_hold")):
    for smp in ("out", "in"):
        md.append(f"\n### {val}, {smp}\n")
        md.append("| family | delay s | size USD | B0 tried | share real | n real / n other (filled) | gain per USD (real) | loss per USD (other) | break-even precision | S1 per USD |")
        md.append("|---|---|---|---|---|---|---|---|---|---|")
        for fam in FAMS:
            for d in SIG:
                for B in BS:
                    x = sub(R, smp, fam, "B0", d, B)
                    xp = x[x.placed]
                    share = float(xp.real_move.mean()) if len(xp) else np.nan
                    f = xp[xp.shares > 0]
                    fr = f[f.real_move]; fo = f[~f.real_move]
                    gain = fr[col].sum() / fr.filled.sum() if fr.filled.sum() > 0 else np.nan
                    lossv = -fo[col].sum() / fo.filled.sum() if fo.filled.sum() > 0 else np.nan
                    bep = lossv / (gain + lossv) if not (np.isnan(gain) or np.isnan(lossv)) and (gain + lossv) != 0 else np.nan
                    s1 = f[f.real_move][col].sum() / f[f.real_move].filled.sum() if fr.filled.sum() > 0 else np.nan
                    md.append(f"| {fam} | {d} | {B} | {len(xp)} | {f2(share, 3)} | {len(fr)} / {len(fo)} | {f2(gain, 3)} | {f2(lossv, 3)} | {f2(bep, 3)} | {f2(s1, 3)} |")
                    summary[f"s1|{val}|{smp}|{fam}|{d}|{B}"] = {"tried": len(xp), "share_real": None if np.isnan(share) else share, "n_real": len(fr), "n_other": len(fo),
                                                                 "gain": None if np.isnan(gain) else float(gain), "loss": None if np.isnan(lossv) else float(lossv),
                                                                 "bep": None if np.isnan(bep) else float(bep)}

# ---- last event split (pooled, out-of-sample)
md.append("\n## Split: last event of the market in the processed sample against earlier events (pooled, out-of-sample)\n")
md.append("The sample holds 79 random hours, so a market's last event here is the last one in those hours, not necessarily the last before resolution; "
          "the second split uses what the recording shows: events whose market was officially resolved within 600 s of t0 (exit_resolved; empty, no event of the sample is that close to an official resolution); the third split is by minutes since the scheduled start of the match (the S2 exit columns are shown for information only).\n")
for splitcol, labels, title in (("last_event", {True: "last event of the market in the sample", False: "earlier events"}, "by last event"),
                                ("exit_resolved", {True: "market resolved within 600 s after t0", False: "not resolved within 600 s"}, "by resolution within 600 s"),
                                ("phase", {"a: first 45 min after the scheduled start": "a: first 45 min after the scheduled start", "b: 45-75 min": "b: 45-75 min",
                                           "c: 75 min and later (end of the match)": "c: 75 min and later (end of the match)"}, "by minutes since the scheduled start (t0 - start)")):
    md.append(f"\n### {title}\n")
    md.append("| buyer | group | delay s | size USD | tried | filled | filled USD | per event exit | per USD exit | per event hold | per USD hold | n matches |")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for buyer in ("B0", "S1", "S2"):
        for flag in labels:
            for d in SIG:
                for B in BS:
                    x = sub(R, "out", "pooled", buyer, d, B)
                    x = x[x[splitcol] == flag]
                    s = stats(x, "out", "pooled", VALS_BOTH, want_ci=False)
                    md.append(f"| {buyer} | {labels[flag]} | {d} | {B} | {s['tried']} | {s['filled']} | {fi(s['filled_usd'])} | {f2(s['exit_per_event'])} | {f2(s['exit_per_dollar'], 3)} | {f2(s['hold_per_event'])} | {f2(s['hold_per_dollar'], 3)} | {x[x.placed].event.nunique()} |")
                    summary[f"split|{splitcol}|{flag}|{buyer}|{d}|{B}"] = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in s.items()}

# ---- counts and checks
chk = R[R.chk_ok.notna()].drop_duplicates(["m", "t0_ms", "delay"])
cn = {"events_total": int(R.drop_duplicates(["m", "t0_ms"]).shape[0]),
      "events_out": int(R[R["sample"] == "out"].drop_duplicates(["m", "t0_ms"]).shape[0]),
      "events_in": int(R[R["sample"] == "in"].drop_duplicates(["m", "t0_ms"]).shape[0]),
      "hours_ok": len(ok_hours), "hours_failed": failed_hours, "scale": SCALE, "weeks": WEEKS,
      "replay_check_orders": int(len(chk)), "replay_check_equal": int(chk.chk_ok.sum()),
      "replay_check_by_delay": {int(d): [int(g.chk_ok.sum()), int(len(g))] for d, g in chk.groupby("delay")},
      "unplaced_by_reason": R[(R.buyer == "B0") & (R["size"] == 50)].groupby(["delay", "reason"]).size().to_dict().__repr__(),
      "mid_missing_events": int(R.drop_duplicates(["m", "t0_ms"]).mid_src.eq("none").sum()),
      "real_move_share_all_events": float(R.drop_duplicates(["m", "t0_ms"]).real_move.mean()),
      "universe": {f"{k[0]}|{k[1]}": len(v[0]) for k, v in UNI.items()}}
summary["counts"] = cn
json.dump(summary, open(f"{OUT}/add1_summary.json", "w"), indent=1, default=str)
open(f"{OUT}/add1_tables.md", "w").write("\n".join(md) + "\n")
print(json.dumps({k: v for k, v in cn.items() if k != "unplaced_by_reason"}, default=str))
