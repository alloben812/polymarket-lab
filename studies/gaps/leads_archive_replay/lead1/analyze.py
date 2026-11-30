"""Analysis of the lead-1 archive replay (protocol.md: decision rule, "Reported for every lead").
usage: python3 -I analyze.py <data_dir> <study_dir>
Writes <study_dir>/out/summary.json, out/tickets.csv (main-variant decisions), out/report.txt, and under <data_dir>:
decisions_all.csv (all variants), windows.csv.
"""
import sys, os, json, glob, math, datetime as dt, hashlib
import numpy as np
import pandas as pd

sys.path.insert(0, "/home/user/polymarket-lab")
from pmlab.stats import ratio_cluster
from pmlab.px import Px

D, S = sys.argv[1:3]
sys.path.insert(0, S)
from hours import ordered_tags, tag_ts

OUT = os.path.join(S, "out")
os.makedirs(OUT, exist_ok=True)
RATE = 0.05
DISC0, DISC1 = "2026-11-21", "2026-11-26"
rep = []


def P(*a):
    s = " ".join(str(x) for x in a)
    rep.append(s)
    print(s)


# ---------- status and files
st = {}
for l in open(os.path.join(D, "logs", "status.jsonl")):
    r = json.loads(l)
    if r["tag"] not in st or r.get("ok"):
        st[r["tag"]] = r
order = ordered_tags()
rank = {t: i for i, t in enumerate(order)}
W, DEC, MATCH, LAGQ, MFILL = [], [], [], [], []
for t, r in st.items():
    if not r.get("ok"):
        continue
    x = json.load(open(os.path.join(D, "dec", f"{t}.json")))
    W += x["windows"]; DEC += x["decisions"]; MATCH += x["match"]; MFILL += x.get("match_fill", [])
    if x.get("lag_q"):
        LAGQ.append(x["lag_q"])
wcols = ["tag", "t0", "slug", "cid", "status", "up_res", "fee_gamma", "stored", "model_nan", "K", "n_c123",
         "main_filled", "main_ndec", "main_nby", "fd0.5_filled", "fd0.5_ndec", "fd2.0_filled", "fd2.0_ndec",
         "dl0.05_filled", "dl0.05_ndec", "dl0.30_filled", "dl0.30_ndec", "not_by_price"]
Wd = pd.DataFrame({c: [w.get(c) for w in W] for c in wcols})
dcols = ["variant", "tag", "t0", "slug", "cid", "s", "sec_to_end", "t_d_ms", "fav", "fav_stored", "f_s", "f_s2",
         "f_up_s", "f_up_s2", "ea_s", "ea_s2", "K", "ask_td", "limit", "status", "shares", "avg", "fee", "notional",
         "cost", "levels", "won", "result", "minsize", "fee_gamma"]
Dd = pd.DataFrame({c: [d.get(c) for d in DEC] for c in dcols})
if len(Dd):
    Dd["t_abs"] = Dd.tag.map(tag_ts) + Dd.t_d_ms / 1000.0
    Dd["day"] = pd.to_datetime(Dd.t_abs, unit="s", utc=True).dt.strftime("%Y-%m-%d")
Wd["day"] = pd.to_datetime(Wd.t0, unit="s", utc=True).dt.strftime("%Y-%m-%d")

# processed hours: decision file written and Binance present for the hour
hours_ok = sorted(t for t, r in st.items() if r.get("ok"))
nan_hours = sorted(set(Wd[(Wd.status == "ok") & (Wd.model_nan >= 59)].tag) - set(Wd[(Wd.status == "ok") & (Wd.model_nan < 59)].tag))
hours_proc = [t for t in hours_ok if t not in nan_hours]
not_in_archive = sorted(t for t, r in st.items() if not r.get("ok") and r.get("why") == "not_in_archive")
failed = sorted(t for t, r in st.items() if not r.get("ok") and r.get("why") != "not_in_archive")
# sha1 prefix check: processed hours must be a prefix of the order (allowing in-flight gaps at the end)
last_rank = max(rank[t] for t in st) if st else -1
gaps = [t for t in order[:last_rank + 1] if t not in st]
H = len(hours_proc)
Wp = Wd[Wd.tag.isin(hours_proc)].copy()
Dp = Dd[Dd.tag.isin(hours_proc)].copy() if len(Dd) else Dd
days_proc = sorted(set(t[:10] for t in hours_proc))
P("== data")
P("hours planned 2520; status lines", len(st), "ok", len(hours_ok), "processed (with Binance)", H,
  "hours without Binance", len(nan_hours), nan_hours[:10], "not in archive", len(not_in_archive), "failed", len(failed), failed[:20])
P("sha1-order position of the last hour touched", last_rank + 1, "; hours before it without a status line", len(gaps), gaps[:10])
P("calendar days touched by processed hours", len(days_proc), days_proc[:1], days_proc[-1:])
P("windows in processed hours", len(Wp), "by status", Wp.status.value_counts().to_dict())
nores = Wp[(Wp.status == "ok") & (~Wp.up_res.isin([0.0, 1.0]))]
P("markets without a 0/1 result", len(nores), list(nores.slug)[:20])
P("stored token in the archive", Wp.stored.value_counts().to_dict())
P("windows with some model NaN seconds", int((Wp.model_nan.fillna(0) > 0).sum()))
mm = np.array(MATCH)
mrate = float((mm == 1).sum() / max(1, (mm >= 0).sum())) if len(mm) else float("nan")
P("replay match at decision moments", int((mm == 1).sum()), "/", int((mm >= 0).sum()), f"= {mrate:.4f}", "; no record yet", int((mm < 0).sum()))
P("diagnostic: replay match at fill moments (hours after 19:16 UTC only)", sum(MFILL), "/", len(MFILL))
if LAGQ:
    L = np.array(LAGQ)
    P("recv_lag_ms of price changes, per-hour quantiles (median over hours): p50", np.median(L[:, 0]), "p90", np.median(L[:, 1]),
      "p99", np.median(L[:, 2]), "max over hours", L[:, 3].max())

M = Dp[Dp.variant == "main"].sort_values("t_abs") if len(Dp) else Dp
P("\n== decisions (main variant)")
P("decisions by status", M.status.value_counts().to_dict() if len(M) else {})
P("windows with conditions 1-3 on some second", int((Wp.n_c123.fillna(0) > 0).sum()), "; of them not by price (condition 4 never)",
  int(Wp.not_by_price.fillna(False).sum()), "; with >= 1 decision", int((Wp.main_ndec.fillna(0) > 0).sum()))


def poisson_upper(n, conf=0.90):
    def cdf(lam):
        s, term = 0.0, math.exp(-lam)
        for k in range(n + 1):
            s += term
            term *= lam / (k + 1)
        return s
    lo, hi = 0.0, max(10.0, 5.0 * (n + 5))
    for _ in range(200):
        mid = (lo + hi) / 2
        if cdf(mid) > 1 - conf:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def stats(T, label):
    """T: filled tickets with outcome (one per market)."""
    n = len(T)
    if n == 0:
        return {"label": label, "filled": 0}
    g = T.groupby("cid").agg(num=("result", "sum"), den=("result", "size"))
    r, se, t = ratio_cluster(list(g.num), list(g.den))
    los = T[T.won == 0.0]
    return {"label": label, "filled": n, "clusters": int(len(g)), "calendar_days": int(T.day.nunique()),
            "losing": int(len(los)), "total_usd": float(T.result.sum()), "mean_usd_per_ticket": r, "se": se,
            "lower90": (r - 1.2816 * se) if se == se else float("nan"), "t": t,
            "losing_tickets": [f"{a} {b}" for a, b in zip(los.slug, los.day)],
            "mean_avg_price": float(T.avg.mean()), "max_share_one_market": float(T.result.max() / T.result.sum()) if T.result.sum() > 0 else None}


F = M[(M.status == "filled")] if len(M) else M
F_known = F[F.won.isin([0.0, 1.0])] if len(F) else F
P("filled tickets", len(F), "with 0/1 outcome", len(F_known))
# stop 1: 3rd losing ticket in time order
stop_loss = None
if len(F_known):
    cl = (F_known.won == 0.0).cumsum().to_numpy()
    idx = np.nonzero(cl >= 3)[0]
    if len(idx):
        stop_loss = int(idx[0])
lam = poisson_upper(len(F))
ub_day = lam * 24.0 / H if H else float("nan")
cond_loss = stop_loss is not None
cond_rare = (H >= 150) and (ub_day < 1.0)
gate = mrate >= 0.97
if not gate:
    decision = "INCONCLUSIVE"
elif cond_loss or cond_rare:
    decision = "ARCHIVE-FAIL"
else:
    decision = "INCONCLUSIVE"
P("\n== decision")
P("stop A, 3rd losing ticket in time order:", cond_loss, "(at ticket", (stop_loss + 1) if cond_loss else None, "of", len(F_known), ")")
P("stop B, hours >= 150:", H >= 150, f"({H}); upper 90% Poisson bound of filled tickets a day < 1.0:", ub_day < 1.0,
  f"(n={len(F)}, L90={lam:.3f} in {H} h -> {ub_day:.4f} a day)")
P("replay gate >= 97%:", gate, f"({mrate:.4f})")
P("DECISION", decision)
V = F_known.iloc[:stop_loss + 1] if cond_loss else F_known
sv = stats(V, "verdict sample")
sa = stats(F_known, "all processed tickets")
P("\n== verdict sample", json.dumps(sv, default=str))
P("== all processed tickets", json.dumps(sa, default=str))
P("tickets a day", len(F) / (H / 24.0) if H else None, f"(filled {len(F)} in {H} processed hours = {H/24:.2f} days)")
# fill rate and missed at an assumed fill
dw = Wp[Wp.main_ndec.fillna(0) > 0]
fr = float(dw.main_filled.mean()) if len(dw) else float("nan")
P("\n== fills")
P("markets with >= 1 decision", len(dw), "filled", int(dw.main_filled.sum()), f"fill rate {fr:.3f}")
P("decisions per filled market (mean)", float(M[M.cid.isin(F.cid)].groupby("cid").size().mean()) if len(F) else None)
miss = M[~M.cid.isin(F.cid)].sort_values("t_abs").drop_duplicates("cid") if len(M) else M
if len(miss):
    lim = miss.limit
    sh = 10.0 / lim
    res = sh * miss.won - 10.0 - RATE * lim * (1 - lim) * sh
    ok = miss.won.isin([0.0, 1.0])
    P("missed markets at an assumed fill at the first limit:", int(ok.sum()), "markets, total", round(float(res[ok].sum()), 3),
      "mean", round(float(res[ok].mean()), 4), "losing", int((miss.won[ok] == 0).sum()))
    P("fill dependence on outcome: decisions whose favourite won", int((M.won == 1).sum()), "filled share",
      round(float((M[M.won == 1].status == "filled").mean()), 4) if (M.won == 1).any() else None,
      "; favourite lost", int((M.won == 0).sum()), "filled share",
      round(float((M[M.won == 0].status == "filled").mean()), 4) if (M.won == 0).any() else None)
else:
    P("missed markets: none")
if len(F):
    P("mean entry price", round(float(F.avg.mean()), 5), "vs best ask at the trigger", round(float(F.ask_td.mean()), 5),
      "difference", round(float((F.avg - F.ask_td).mean()), 5), "; mean limit", round(float(F.limit.mean()), 5),
      "; mean shares", round(float(F.shares.mean()), 3), "; levels walked mean", round(float(F.levels.mean()), 3))
    g = F_known.copy()
    g["res_g"] = g.shares * g.won - g.notional - g.fee_gamma.fillna(RATE) * g.avg * (1 - g.avg) * g.shares
    P("for information, fee at gamma's rate of each market (", g.fee_gamma.value_counts().to_dict(), "): total",
      round(float(g.res_g.sum()), 3), "mean", round(float(g.res_g.mean()), 4) if len(g) else None)
# concentration by calendar day and by market
if len(F_known):
    byd = F_known.groupby("day").result.agg(["sum", "size"]).sort_values("sum", ascending=False)
    P("\n== concentration: days with tickets", len(byd), "; top 5 days by total", byd.head(5).round(3).to_dict("index"))
    P("total without the best day", round(float(F_known.result.sum() - byd["sum"].iloc[0]), 3),
      "; without the best 3 days", round(float(F_known.result.sum() - byd["sum"].iloc[:3].sum()), 3),
      "; largest single ticket", round(float(F_known.result.max()), 3))
    for lo, hi in [(0.5, 0.80), (0.80, 0.90), (0.90, 0.95), (0.95, 1.0)]:
        x = F_known[(F_known.avg >= lo) & (F_known.avg < hi)]
        P(f"entry price [{lo:.2f},{hi:.2f}): tickets {len(x)}, losing {int((x.won == 0).sum())}, total {round(float(x.result.sum()), 3)}")
# variants
P("\n== information variants of the mapping (each a full re-run)")
VAR = {}
for vn in ["main", "fd0.5", "fd2.0", "dl0.05", "dl0.30"]:
    X = Dp[Dp.variant == vn].sort_values("t_abs") if len(Dp) else Dp
    Fx = X[(X.status == "filled") & (X.won.isin([0.0, 1.0]))] if len(X) else X
    s_ = stats(Fx, vn)
    s_["decisions"] = int(len(X)); s_["by_status"] = X.status.value_counts().to_dict() if len(X) else {}
    s_["markets_with_decision"] = int(Wp[f"{vn}_ndec"].fillna(0).gt(0).sum())
    VAR[vn] = s_
    P(vn, json.dumps({k: v for k, v in s_.items() if k != "losing_tickets"}, default=str))


# tables
def table(key_w, key_d, name):
    P(f"\n== table by {name}")
    rows = []
    for k in sorted(set(key_w.dropna())):
        ww = Wp[key_w == k]
        dd = M[key_d == k] if len(M) else M
        ff = dd[(dd.status == "filled") & dd.won.isin([0.0, 1.0])] if len(dd) else dd
        rows.append({name: k, "hours": int(ww.tag.nunique()), "windows": len(ww), "c123_windows": int((ww.n_c123.fillna(0) > 0).sum()),
                     "not_by_price": int(ww.not_by_price.fillna(False).sum()), "decisions": len(dd),
                     "missed": int((dd.status == "missed").sum()) if len(dd) else 0,
                     "below_min": int((dd.status == "below_min").sum()) if len(dd) else 0,
                     "filled": len(ff), "losing": int((ff.won == 0).sum()) if len(ff) else 0,
                     "total_usd": round(float(ff.result.sum()), 3) if len(ff) else 0.0,
                     "mean_usd": round(float(ff.result.mean()), 4) if len(ff) else None,
                     "tickets_per_day": round(len(ff) / (ww.tag.nunique() / 24.0), 3) if len(ww) else None})
    T = pd.DataFrame(rows)
    P(T.to_string(index=False))
    return rows


def period(day):
    return "1 before" if day < DISC0 else ("2 inside" if day <= DISC1 else "3 after")


Wp["month"] = Wp.day.str[:7]
Wp["wk"] = pd.to_datetime(Wp.day).dt.dayofweek.map(lambda x: "weekend" if x >= 5 else "weekday")
Wp["period"] = Wp.day.map(period)
if len(M):
    M = M.copy()
    M["month"] = M.day.str[:7]
    M["wk"] = pd.to_datetime(M.day).dt.dayofweek.map(lambda x: "weekend" if x >= 5 else "weekday")
    M["period"] = M.day.map(period)
else:
    M = pd.DataFrame(columns=list(Dd.columns) + ["month", "wk", "period", "t_abs", "day"])
T_month = table(Wp.month, M.month, "month")
T_wk = table(Wp.wk, M.wk, "weekday/weekend")
T_per = table(Wp.period, M.period, "discovery period")

# losing tickets one by one
MK = {}
for l in open(os.path.join(D, "markets.jsonl")):
    try:
        r = json.loads(l)
    except ValueError:
        continue
    MK[r["slug_asked"]] = r
P("\n== losing tickets")
LOS = F_known[F_known.won == 0.0]
lost_detail = []
if len(LOS):
    Z = np.load(os.path.join(D, "btc1s.npz"))
    tt, pp = Z["t"], Z["p"]
    try:
        Z2 = np.load(os.path.join(D, "btc1s_1130.npz")); tt = np.r_[tt, Z2["t"]]; pp = np.r_[pp, Z2["p"]]
    except FileNotFoundError:
        pass
    px = Px(tt, pp)
    for r in LOS.itertuples(index=False):
        t1 = r.t0 + 300
        em = (MK.get(r.slug) or {}).get("eventMetadata") or {}
        path = [round(px.price(x), 2) for x in range(r.s - 2, t1 + 1, 5)]
        dct = {"slug": r.slug, "day": r.day, "s_to_end": r.sec_to_end, "fav": r.fav, "f_s": r.f_s, "f_s2": r.f_s2,
               "K_binance": r.K, "EA_s": r.ea_s, "EA_s2": r.ea_s2, "ask_td": r.ask_td, "limit": r.limit, "avg": r.avg,
               "shares": r.shares, "result": r.result, "binance_twap_end": px.twap(t1, 60),
               "priceToBeat": em.get("priceToBeat"), "finalPrice": em.get("finalPrice"), "binance_path_5s": path}
        lost_detail.append(dct)
        P(json.dumps(dct, default=str))

# files
Dd.to_csv(os.path.join(D, "decisions_all.csv"), index=False)
Wd.to_csv(os.path.join(D, "windows.csv"), index=False)
M.drop(columns=[c for c in ["month", "wk", "period"] if c in M.columns]).to_csv(os.path.join(OUT, "tickets.csv"), index=False)
summary = {"lead": 1, "decision": decision,
           "conditions": {"stopA_third_losing_ticket": cond_loss, "stopA_at_ticket": (stop_loss + 1) if cond_loss else None,
                          "stopB_hours_ge_150": H >= 150, "hours_processed": H,
                          "stopB_poisson_upper90_per_day": ub_day, "stopB_upper_below_1": ub_day < 1.0,
                          "replay_gate_match_rate": mrate, "replay_gate_ok": gate},
           "hours_planned": 2520, "hours_processed": H, "hours_status_lines": len(st), "hours_without_binance": nan_hours,
           "hours_not_in_archive": not_in_archive, "hours_failed": failed, "windows": int(len(Wp)),
           "window_status": Wp.status.value_counts().to_dict(), "markets_no_01_result": int(len(nores)),
           "decisions_by_status": M.status.value_counts().to_dict() if len(M) else {},
           "windows_c123": int((Wp.n_c123.fillna(0) > 0).sum()), "windows_not_by_price": int(Wp.not_by_price.fillna(False).sum()),
           "fill_rate_markets": fr, "verdict_sample": sv, "whole_archive": sa, "variants": VAR,
           "tables": {"month": T_month, "weekday": T_wk, "period": T_per}, "losing_detail": lost_detail,
           "first_day": days_proc[0] if days_proc else None, "last_day": days_proc[-1] if days_proc else None}
json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1, default=str)
open(os.path.join(OUT, "report.txt"), "w").write("\n".join(rep) + "\n")
