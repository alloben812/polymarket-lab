"""Addendum 2 tables. usage: python3 -I add2_analyze.py <data_dir> <study_dir>
Reads data/.../add2/rows/*.orders.parquet and *.events.parquet (add2_compute.py), out/addendum_orders.csv (addendum 1, for the after-part of the table
"how much of the prize is left"), writes out/addendum2_orders.csv, out/addendum2_events.csv, out/add2_tables.md, out/add2_summary.json.
Weekly scaling, match universe and bootstrap as in add1_analyze.py (matches without events count 0, 2,000 resamples, fixed seed, 95%), with the
processed hours = hours of the first 79 of planned_hours.json whose download did not fail."""
import sys, os, glob, json
import numpy as np
import pandas as pd

D, S = sys.argv[1], sys.argv[2]
A = f"{D}/add2"
OUT = f"{S}/out"; os.makedirs(OUT, exist_ok=True)
NBOOT = 2000
rng = np.random.default_rng(20261130)
LEADS = (120000, 60000, 30000, 10000, 3000, 1000, 1)
AFTER = (5, 15, 30, 60, 120)
BS = (50, 500, 5000)
CAPS = (0.02, 0.10)
FAMS = ("pooled", "soccer-top-ml", "soccer-other-ml")
MK = pd.read_parquet(f"{D}/markets.parquet")
PH = json.load(open(f"{D}/planned_hours.json"))
ORDER = PH["order"][:79]
cand = PH["candidates"]
WEEKS = (pd.Timestamp(cand[-1].replace("T", " ") + ":00") - pd.Timestamp(cand[0].replace("T", " ") + ":00")).total_seconds() / (7 * 86400)
fd = {}
for l in open(f"{A}/fetch_done.jsonl"):
    r = json.loads(l)
    if not r.get("skipped"):
        fd[r["tag"]] = r
cd = {}
if os.path.exists(f"{A}/compute_done.jsonl"):
    for l in open(f"{A}/compute_done.jsonl"):
        r = json.loads(l)
        if not r.get("skipped"):
            cd[r["tag"]] = r
has_ev = {t for t in ORDER if os.path.exists(f"{D}/add1/events/{t}.parquet")}
failed_hours = [t for t in ORDER if t in fd and fd[t].get("failed")]
not_done = [t for t in ORDER if t in has_ev and t not in failed_hours and not (t in cd and all(c == 0 for c in cd[t]["rc"]))]
proc = [t for t in ORDER if t not in failed_hours and t not in not_done]
SCALE = len(cand) / len(proc)
partial = bool(not_done)

R = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{A}/rows/*.orders.parquet"))], ignore_index=True)
E = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{A}/rows/*.events.parquet"))], ignore_index=True)
for df in (R, E):
    for c in ("fam", "oos", "start", "slug"):
        df[c] = df.m.map(MK[c].to_dict())
    df["sample"] = np.where(df.oos, "out", "in")
    df["start"] = pd.to_datetime(df.start, utc=True)
    df["since_start_min"] = (pd.to_datetime(df.t0_ms, unit="ms", utc=True) - df.start).dt.total_seconds() / 60
    df["phase"] = np.where(df.since_start_min < 45, "a: first 45 min", np.where(df.since_start_min < 75, "b: 45-75 min", "c: 75 min and later"))


def utc(ms):
    return pd.to_datetime(ms, unit="ms", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3]


E["t0_utc"] = utc(E.t0_ms); E["tq_utc"] = utc(E.tq_ms)
E["key"] = E.event + "|" + E.t0_utc
exp_events = int(sum(len(pd.read_parquet(f"{D}/add1/events/{t}.parquet")) for t in has_ev))
ecsv = pd.DataFrame({"sample": E["sample"], "family": E.fam, "match": E.event, "market": E.slug, "t0_utc": E.t0_utc, "tq_utc": E.tq_utc,
                     "t0_minus_tq_s": E.t0_minus_tq_ms / 1000, "ask_at_t0_minus_120s": E.ask0, "ask_before_t0": E.ask_before_t0, "direction_of_move": E["dir"],
                     "L": E.L, "real_move": E.real_move, "minutes_since_scheduled_start": E.since_start_min, "phase": E.phase})
ecsv.to_csv(f"{OUT}/addendum2_events.csv", index=False)

P = R[R.placed].copy()
P["t0_utc"] = utc(P.t0_ms); P["matched_utc"] = utc(P.q_ms); P["sent_utc"] = utc(P.sent_ms)
csv = pd.DataFrame({"buyer": P.buyer, "lead_s": P.lead_ms / 1000, "size_usd": P["size"], "cap_over_best_ask": P.cap, "sample": P["sample"], "family": P.fam,
                    "match": P.event, "market": P.slug, "t0_utc": P.t0_utc, "order_sent_utc": P.sent_utc, "order_matched_utc": P.matched_utc,
                    "t0_minus_tq_s": P.t0_minus_tq_ms / 1000, "direction_of_move": P["dir"], "real_move": P.real_move,
                    "bought_side": np.where(P.side > 0, "outcome0", "outcome1"), "stable_level_of_bought_side": P.L_side, "best_ask": P.best_ask,
                    "dollars_sent": P.sent, "dollars_filled": P.filled, "shares": P.shares, "mean_price": P.mean_price, "fee": P.fee, "exit_value": P.exit_value,
                    "hold_value": P.hold_value, "result_exit": P.res_exit, "result_hold": P.res_hold, "exit_resolved_before_600s": P.exit_resolved})
csv.to_csv(f"{OUT}/addendum2_orders.csv", index=False)

# addendum 1 after-part (B0 = E0, cap 0.02), restricted to the events of this run
A1 = pd.read_csv(f"{OUT}/addendum_orders.csv")
A1 = A1[A1.buyer == "B0"].copy()
A1["key"] = A1.match + "|" + A1.t0_utc
A1 = A1[A1.key.isin(set(E.key))]
R1 = pd.DataFrame({"event": A1.match, "sample": A1["sample"], "fam": A1.family, "buyer": "E0", "lead_ms": -A1.delay_s * 1000, "size": A1.size_usd, "cap": 0.02,
                   "placed": True, "sent": A1.dollars_sent, "filled": A1.dollars_filled, "shares": A1.shares, "best_ask": A1.best_ask,
                   "res_exit": A1.result_exit, "res_hold": A1.result_hold, "real_move": A1.real_move, "L_side": np.nan})

# universe of matches (as add1_analyze)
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
M1["processed"] = (M1.n_done > 0) | M1.event.isin(set(E.event))
UNI = {}
for smp in ("out", "in"):
    base = M1[M1.processed & (M1.oos if smp == "out" else M1.in_sample)]
    for fam in FAMS:
        b = base if fam == "pooled" else base[base.fam == fam]
        ev_ = sorted(b.event)
        UNI[(smp, fam)] = (ev_, {e: i for i, e in enumerate(ev_)})
IDX = {k: rng.integers(0, max(len(v[0]), 1), size=(NBOOT, max(len(v[0]), 1))) for k, v in UNI.items()}


def vec(df, col, k):
    ev_, mp = UNI[k]
    v = np.zeros(max(len(ev_), 1))
    if len(df):
        for e, x in df.groupby("event")[col].sum().items():
            if e in mp:
                v[mp[e]] += x
    return v


def ci(v, k, scale):
    s = v[IDX[k]].sum(axis=1) * scale
    return float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))


def ci_ratio(vn, vd, k):
    n = vn[IDX[k]].sum(axis=1); d = vd[IDX[k]].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(d > 0, n / d, np.nan)
    return float(np.nanpercentile(r, 2.5)), float(np.nanpercentile(r, 97.5))


def sub(df, smp, fam, buyer, lead, B, cap):
    x = df[(df["sample"] == smp) & (df.buyer == buyer) & (df.lead_ms == lead) & (df["size"] == B) & (df.cap == cap)]
    return x if fam == "pooled" else x[x.fam == fam]


def stats(x, smp, fam, vals, want_ci=True):
    k = (smp, fam)
    tried = int(x.placed.sum()); f = x[x.shares > 0]
    r = {"tried": tried, "filled": int(len(f)), "sent": float(x.sent.sum()), "filled_usd": float(x.filled.sum()), "shares": float(f.shares.sum())}
    r["paid"] = r["filled_usd"] / r["shares"] if r["shares"] > 0 else np.nan
    r["ask"] = float((f.best_ask * f.shares).sum() / r["shares"]) if r["shares"] > 0 else np.nan
    r["L_side"] = float((f.L_side * f.shares).sum() / r["shares"]) if (r["shares"] > 0 and f.L_side.notna().all()) else np.nan
    vd = vec(x, "filled", k)
    for v, col in vals:
        vn = vec(x, col, k)
        tot = float(x[col].sum())
        r[f"{v}_tot"] = tot
        r[f"{v}_per_event"] = tot / tried if tried else np.nan
        r[f"{v}_per_dollar"] = tot / r["filled_usd"] if r["filled_usd"] > 0 else np.nan
        r[f"{v}_week"] = tot * SCALE / WEEKS
        top = np.argsort(-vn)[:5]
        t5 = tot - float(vn[top].sum()); d5 = r["filled_usd"] - float(vd[top].sum())
        r[f"{v}_week_wo5"] = t5 * SCALE / WEEKS
        r[f"{v}_per_dollar_wo5"] = t5 / d5 if d5 > 0 else np.nan
        r[f"{v}_top5_share"] = float(vn[top].sum() / tot) if tot > 0 else np.nan
        if want_ci:
            lo, hi = ci(vn, k, SCALE / WEEKS)
            r[f"{v}_week_lo"], r[f"{v}_week_hi"] = lo, hi
            r[f"{v}_dollar_lo"], r[f"{v}_dollar_hi"] = ci_ratio(vn, vd, k)
    return r


def f2(x, n=2):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.{n}f}"


def fi(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.0f}"


def lead_s(ms):
    return f"{ms / 1000:g}"


md = []
summary = {}
VB = (("exit", "res_exit"), ("hold", "res_hold"))
VH = (("hold", "res_hold"),)

# ---------- 1. tq distribution
md.append("\n## 1. The market's own first reaction: t0 - tq (seconds)\n")
md.append("tq = earliest moment in [t0 - 120 s, t0) from which the best ask of the side of the move stays at least 0.02 above its value at t0 - 120 s up to 1 ms before t0 "
          "(or the ask side is empty up to then); none = t0. t0 - tq = 0 means that no quote reaction came before the first print. n = events.\n")
md.append("| sample | group | n | share with no reaction (t0 - tq = 0) | median | Q1 | Q3 | share > 1 s | share > 3 s | share > 10 s | share > 60 s |")
md.append("|---|---|---|---|---|---|---|---|---|---|---|")


def tq_row(name, x, smp):
    d = x.t0_minus_tq_ms.to_numpy() / 1000
    if len(d) == 0:
        return
    row = {"n": int(len(d)), "zero": float((d <= 0).mean()), "median": float(np.median(d)), "q1": float(np.percentile(d, 25)), "q3": float(np.percentile(d, 75)),
           "gt1": float((d > 1).mean()), "gt3": float((d > 3).mean()), "gt10": float((d > 10).mean()), "gt60": float((d > 60).mean())}
    summary[f"tq|{smp}|{name}"] = row
    md.append(f"| {smp} | {name} | {row['n']} | {f2(row['zero'], 3)} | {f2(row['median'], 3)} | {f2(row['q1'], 3)} | {f2(row['q3'], 3)} | {f2(row['gt1'], 3)} | "
              f"{f2(row['gt3'], 3)} | {f2(row['gt10'], 3)} | {f2(row['gt60'], 3)} |")


for smp in ("out", "in"):
    xs = E[E["sample"] == smp]
    tq_row("pooled", xs, smp)
    for fam in FAMS[1:]:
        tq_row(fam, xs[xs.fam == fam], smp)
    for ph in sorted(xs.phase.unique()):
        tq_row("phase " + ph, xs[xs.phase == ph], smp)
    for fam in FAMS[1:]:
        for ph in sorted(xs.phase.unique()):
            tq_row(f"{fam} / phase {ph}", xs[(xs.fam == fam) & (xs.phase == ph)], smp)

# ---------- 2. prize table
md.append("\n## 2. How much of the prize is left: E0 (knows what happened), cap best ask + 0.02, by lead (negative = before the first print, positive = after; "
          "the after-part is the buyer B0 of addendum 1 on the same events)\n")
RA = pd.concat([R[(R.buyer == "E0") & (R.cap == 0.02)], R1], ignore_index=True)
ALLL = [-l for l in LEADS[::-1]]
leadcols = [l for l in LEADS] + [-a * 1000 for a in AFTER]
hdr_leads = [f"{lead_s(l)} s before" for l in LEADS] + [f"{a} s after" for a in AFTER]
for smp in ("out",):
    for fam in FAMS:
        for val, col, vname in (("exit", "res_exit", "by exit at t0 + 600 s"), ("hold", "res_hold", "by hold")):
            md.append(f"\n### prize {vname}, {smp}, {fam} (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]\n")
            md.append("| size USD | " + " | ".join(hdr_leads) + " |")
            md.append("|---|" + "---|" * len(hdr_leads))
            for B in BS:
                cells = []
                for l in leadcols:
                    x = RA[(RA["sample"] == smp) & (RA.lead_ms == l) & (RA["size"] == B)]
                    if fam != "pooled":
                        x = x[x.fam == fam]
                    s = stats(x, smp, fam, ((val, col),))
                    summary[f"prize|{val}|{smp}|{fam}|{B}|{l}"] = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in s.items()}
                    cells.append(f"{f2(s[val + '_per_dollar'] * 100, 1)} c | {s[val + '_week'] / 1000:+.1f} [{s[val + '_week_lo'] / 1000:+.1f}, {s[val + '_week_hi'] / 1000:+.1f}] k")
                md.append(f"| {B} | " + " | ".join(c.replace(" | ", " ; ") for c in cells) + " |")
md.append("\n(cell = cents per USD filled ; thousand USD per week [interval over matches].)\n")

# ---------- 3. main tables: buyers x lead x size x cap
md.append("\n## 3. Buyers E0 / E1 / E2: capacity, price paid, result, by lead, size and cap (out-of-sample unless marked)\n")
md.append("tried = orders sent; filled = orders with at least one share; sent / filled USD = capacity; paid = mean price per share, ask = mean best ask of the bought side "
          "at the matched moment, L = mean stable level of the bought side (both weighted by shares); per event = result / tried; per USD = result / USD filled [95% interval "
          "over matches]; week = USD per week [interval]; w/o5 = per week without the five best matches, and per USD without them. Results after entry and exit fees.\n")
for smp in ("out", "in"):
    for buyer, vals in (("E0", VB), ("E1", VB), ("E2", VH)):
        md.append(f"\n### {smp}: buyer {buyer}" + (" (valued by hold)" if buyer == "E2" else " (exit at t0 + 600 s and hold)") + "\n")
        h = "| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L |"
        sp = "|---|---|---|---|---|---|---|---|---|---|---|"
        for v, _ in vals:
            h += f" {v}: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |"
            sp += "---|---|---|---|---|"
        md.append(h); md.append(sp)
        for fam in FAMS:
            for cap in CAPS:
                for B in BS:
                    for l in LEADS:
                        x = sub(R, smp, fam, buyer, l, B, cap)
                        s = stats(x, smp, fam, vals, want_ci=(smp == "out"))
                        summary[f"{smp}|{buyer}|{fam}|{l}|{B}|{cap}"] = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in s.items()}
                        line = (f"| {fam} | {lead_s(l)} | {B} | +{cap:.2f} | {s['tried']} | {s['filled']} | {fi(s['sent'])} | {fi(s['filled_usd'])} | {f2(s['paid'], 3)} | "
                                f"{f2(s['ask'], 3)} | {f2(s['L_side'], 3)} |")
                        for v, _ in vals:
                            if smp == "out":
                                line += (f" {f2(s[v + '_per_event'])} | {f2(s[v + '_per_dollar'], 3)} [{f2(s[v + '_dollar_lo'], 3)}, {f2(s[v + '_dollar_hi'], 3)}] | "
                                         f"{fi(s[v + '_week'])} [{fi(s[v + '_week_lo'])}, {fi(s[v + '_week_hi'])}] | {fi(s[v + '_week_wo5'])} | {f2(s[v + '_per_dollar_wo5'], 3)} |")
                            else:
                                line += f" {f2(s[v + '_per_event'])} | {f2(s[v + '_per_dollar'], 3)} | {fi(s[v + '_week'])} | {fi(s[v + '_week_wo5'])} | {f2(s[v + '_per_dollar_wo5'], 3)} |"
                        md.append(line)

# ---------- 4. precision for E0
md.append("\n## 4. E0: the share of events where the move is real, and the precision a real signal needs to break even\n")
md.append("real move = mid 600 s after t0 at least 0.10 beyond L in the direction of the move, or the market resolved that way by then (as in addendum 1). share real = real events / "
          "events with an order sent. gain = result per USD filled of E0 on real moves; loss = minus the result per USD filled of E0 on the other moves; "
          "break-even precision = loss / (gain + loss) (at or below 0: E0 does not lose on the other moves; above 1 or gain below 0: no precision is enough). n = filled orders on real / other moves.\n")
for val, col in (("exit", "res_exit"), ("hold", "res_hold")):
    for smp in ("out", "in"):
        md.append(f"\n### value by {val}, {smp}\n")
        md.append("| family | cap | lead s | size | E0 tried | share real | n real / n other | gain per USD (real) | loss per USD (other) | break-even precision |")
        md.append("|---|---|---|---|---|---|---|---|---|---|")
        for fam in FAMS:
            for cap in CAPS:
                for l in LEADS:
                    for B in BS:
                        x = sub(R, smp, fam, "E0", l, B, cap)
                        xp = x[x.placed]
                        share = float(xp.real_move.mean()) if len(xp) else np.nan
                        f = xp[xp.shares > 0]; fr = f[f.real_move]; fo = f[~f.real_move]
                        gain = fr[col].sum() / fr.filled.sum() if fr.filled.sum() > 0 else np.nan
                        loss = -fo[col].sum() / fo.filled.sum() if fo.filled.sum() > 0 else np.nan
                        bep = loss / (gain + loss) if not (np.isnan(gain) or np.isnan(loss)) and (gain + loss) != 0 else np.nan
                        md.append(f"| {fam} | +{cap:.2f} | {lead_s(l)} | {B} | {len(xp)} | {f2(share, 3)} | {len(fr)} / {len(fo)} | {f2(gain, 3)} | {f2(loss, 3)} | {f2(bep, 3)} |")
                        summary[f"bep|{val}|{smp}|{fam}|{cap}|{l}|{B}"] = {"tried": len(xp), "share_real": None if np.isnan(share) else share, "n_real": len(fr), "n_other": len(fo),
                                                                          "gain": None if np.isnan(gain) else float(gain), "loss": None if np.isnan(loss) else float(loss),
                                                                          "bep": None if np.isnan(bep) else float(bep)}

# ---------- counts and checks
chk = R[R.chk_ok.notna()].drop_duplicates(["m", "t0_ms", "lead_ms"])
ev1 = E.drop_duplicates(["m", "t0_ms"])
cn = {"events_expected_from_addendum1_hours": exp_events, "events_computed": int(len(ev1)), "events_out": int((ev1["sample"] == "out").sum()), "events_in": int((ev1["sample"] == "in").sum()),
      "hours_processed": len(proc), "hours_failed": failed_hours, "hours_not_done": not_done, "partial": partial, "scale": SCALE, "weeks": WEEKS,
      "events_dropped_for_failed_hours": int(sum(fd[t]["events"] for t in failed_hours)),
      "replay_check_orders": int(len(chk)), "replay_check_equal": int(chk.chk_ok.sum()),
      "replay_check_by_lead_ms": {int(d): [int(g.chk_ok.sum()), int(len(g))] for d, g in chk.groupby("lead_ms")},
      "unplaced_E0_50_by_lead_reason": {f"{k[0]}|{k[1]}": int(v) for k, v in R[(R.buyer == "E0") & (R["size"] == 50) & (R.cap == 0.02)].groupby(["lead_ms", "reason"]).size().items()},
      "mid_missing_events": int(ev1.mid_src.eq("none").sum()), "real_share_all_events": float(ev1.real_move.mean()),
      "events_with_alive120_false": int((~ev1.alive120).sum()),
      "universe": {f"{k[0]}|{k[1]}": len(v[0]) for k, v in UNI.items()}}
summary["counts"] = cn
json.dump(summary, open(f"{OUT}/add2_summary.json", "w"), indent=1, default=str)
open(f"{OUT}/add2_tables.md", "w").write("\n".join(md) + "\n")
print(json.dumps(cn, default=str))
