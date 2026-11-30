"""Verdict and tables of lead 3 per protocol.md ("Decision rule", "Reported for every lead").

usage: python3 -I analyze.py <replay_out_dir> <markets.parquet> <hours.txt> <study_out_dir> <data_dir>
"""
import sys, os, json, math, datetime as dt
import numpy as np
import pandas as pd
import pyarrow as pa, pyarrow.parquet as pq

sys.path.insert(0, "/home/user/polymarket-lab")
from pmlab.stats import ratio_cluster  # noqa: E402

RO, MKP, HP, SO, DD = sys.argv[1:6]
A0 = dt.date(2026, 8, 18)
DISC0 = pd.Timestamp("2026-10-20", tz="UTC"); DISC1 = pd.Timestamp("2026-11-25", tz="UTC")
VOL_N, VOL_AD, VOL_DAYS, MAX_LOSS, MIN_MEAN = 270, 120, 42, 3, 0.135
ORD = ("filled", "missed", "below_min")

M = pq.read_table(MKP).to_pandas()
MA = M[M.in_archive]
planned = [h.strip() for h in open(HP) if h.strip()]
HD = json.load(open(os.path.join(RO, "hours_done.json")))
done = HD["done"]
missing = [h["tag"] for h in HD["hours"] if h.get("status") == "missing"]


def load(off):
    p = os.path.join(RO, f"tickets_off{off}.parquet")
    if not os.path.exists(p):
        return None
    t = pq.read_table(p).to_pandas()
    t = t.sort_values(["t_d", "cid"]).reset_index(drop=True)
    t["day"] = pd.to_datetime(t.t_d, unit="ms", utc=True).dt.date
    t["calday"] = t.day.map(lambda d: (d - A0).days + 1)
    return t


def stats(f):
    """ratio_cluster over asset-days: mean USD per ticket, se, t, lower 90%"""
    if len(f) == 0:
        return dict(n=0, clusters=0, total=0.0, mean=None, se=None, t=None, lower90=None, losing=0)
    g = f.groupby(["asset", "asset_day"]).result.agg(["sum", "count"])
    r, se, t = ratio_cluster(list(g["sum"]), list(g["count"]))
    return dict(n=int(len(f)), clusters=int(len(g)), total=float(f.result.sum()), mean=float(r),
                se=None if math.isnan(se) else float(se), t=None if math.isnan(t) else float(t),
                lower90=None if math.isnan(se) else float(r - 1.2816 * se), losing=int((f.won == 0).sum()),
                calendar_days=int(f.calday.max() - f.calday.min() + 1) if len(f) else 0)


def rule_check(r):
    """the verdict script's checks of the rules file on a filled decision (trigger poll record)"""
    bad = []
    if not (0.95 - 1e-9 <= r.ask < 0.98 - 1e-9):
        bad.append("ask out of range")
    if r.ask * r.ask_size < 10 - 1e-9:
        bad.append("< 10 USD at ask")
    if r.bid is None or (isinstance(r.bid, float) and np.isnan(r.bid)) or round(r.bid, 4) < round(r.ask - 0.03, 4):
        bad.append("wide book")
    mid = (r.stored_bb + r.stored_ba) / 2
    if (mid > 0.5) != bool(r.fav_is_stored):
        bad.append("favourite not by mid")
    if r.limit != r.ask:
        bad.append("limit != ask")
    if r.avg_price is not None and r.avg_price > r.limit + 1e-9:
        bad.append("fill above limit")
    return ";".join(bad)


def verdict(t):
    """walk the filled tickets with known outcome in t_d order; return decision dict"""
    f = t[(t.status == "filled") & t.won.notna()].copy()
    f["viol"] = [rule_check(r) for r in f.itertuples(index=False)]
    viol = f[f.viol != ""]
    fv = f[f.viol == ""].reset_index(drop=True)      # violations are not in the sample (verdict script)
    losses = 0; ads = set(); end_i = None; why = None
    for i, r in enumerate(fv.itertuples(index=False)):
        ads.add((r.asset, r.asset_day))
        if r.won == 0:
            losses += 1
            if losses == MAX_LOSS + 1:
                end_i, why = i, "4th losing ticket"
                break
        if i + 1 >= VOL_N and len(ads) >= VOL_AD and r.calday >= VOL_DAYS:
            end_i, why = i, "volume conditions hold"
            break
    orders = t[t.status.isin(ORD)]
    mr_orders = orders[orders.match >= 0].match.mean() if (orders.match >= 0).any() else float("nan")
    gate = (mr_orders >= 0.97) if not math.isnan(mr_orders) else False
    if end_i is None:
        samp = fv
        dec = "INCONCLUSIVE"
        why = "archive (processed part) ends before the volume conditions hold and no stop fired"
    else:
        samp = fv.iloc[: end_i + 1]
        if why == "4th losing ticket":
            dec = "ARCHIVE-FAIL"
        else:
            st = stats(samp)
            ok = st["losing"] <= MAX_LOSS and st["mean"] >= MIN_MEAN and len(viol) == 0
            dec = "ARCHIVE-PASS" if ok else "ARCHIVE-FAIL"
    if not gate:
        dec_final = "INCONCLUSIVE"
    else:
        dec_final = dec
    st = stats(samp)
    lastday = samp.calday.max() if len(samp) else 0
    cond = {
        "replay_match_rate_orders": None if math.isnan(mr_orders) else float(mr_orders),
        "gate_match_ge_0.97": bool(gate),
        "vol_filled_ge_270": {"value": int(len(samp)), "holds": bool(len(samp) >= VOL_N)},
        "vol_asset_days_ge_120": {"value": int(samp.groupby(["asset", "asset_day"]).ngroups) if len(samp) else 0,
                                  "holds": bool(len(samp) and samp.groupby(["asset", "asset_day"]).ngroups >= VOL_AD)},
        "vol_calendar_days_ge_42": {"value": int(lastday), "holds": bool(lastday >= VOL_DAYS)},
        "stop_4th_losing_ticket": {"value": int(st["losing"]), "fired": why == "4th losing ticket"},
        "pass_losing_le_3": {"value": int(st["losing"]), "holds": bool(st["losing"] <= MAX_LOSS)},
        "pass_mean_ge_0.135": {"value": st["mean"], "holds": bool(st["mean"] is not None and st["mean"] >= MIN_MEAN)},
        "pass_no_rule_violation": {"value": int(len(viol)), "holds": bool(len(viol) == 0)},
        "checkpoint_50th_ticket": "removed in rules file 1.3 (not applied)",
    }
    return dict(decision=dec_final, decision_before_gate=dec, why=why, sample=samp, stats=st, cond=cond,
                violations=viol, filled_known=f)


t0 = load(0)
V = verdict(t0)
samp = V["sample"]
allf = V["filled_known"]
allf = allf[allf.viol == ""]
S_all = stats(allf)
orders = t0[t0.status.isin(ORD)]
counts = t0.status.value_counts().to_dict()

# replay match
mrow = t0[t0.match >= 0]
match_all = float(mrow.match.mean()) if len(mrow) else None
match_orders = V["cond"]["replay_match_rate_orders"]
n_open_only = int((t0.match < 0).sum())

# markets without a 0/1 result
nores = MA[MA.result0.isna()]

# fills
first = orders.drop_duplicates("cid")
mk_filled = set(t0[t0.status == "filled"].cid)
fill_rate_dec = float((orders.status == "filled").mean()) if len(orders) else None
fill_rate_mk = float(first.cid.isin(mk_filled).mean()) if len(first) else None
never = first[~first.cid.isin(mk_filled) & first.won.notna()]
assumed_never = dict(n=int(len(never)), total=float(never.assumed_result.sum()),
                     mean=float(never.assumed_result.mean()) if len(never) else None, losing=int((never.won == 0).sum()))
miss_rows = orders[orders.status != "filled"]
assumed_rows = dict(n=int(len(miss_rows)), total=float(miss_rows.assumed_result.sum()),
                    mean=float(miss_rows.assumed_result.mean()) if len(miss_rows) else None)
# fill rate by outcome (attack: fill rate that depends on the outcome)
fr_by_won = first[first.won.notna()].assign(f=lambda x: x.cid.isin(mk_filled)).groupby("won").f.agg(["mean", "count"])

fl = t0[(t0.status == "filled")]
entry = dict(mean_avg_price=float(fl.avg_price.mean()) if len(fl) else None,
             mean_ask_at_trigger=float(fl.ask.mean()) if len(fl) else None,
             mean_diff=float((fl.avg_price - fl.ask).mean()) if len(fl) else None,
             mean_fill_best_ask_minus_trigger=float((fl.fill_ask - fl.ask).mean()) if len(fl) else None)

span_days = (pd.Timestamp(done[-1][:10]).date() - A0).days + 1 if done else 0
tickets_day = dict(filled=int(len(fl)), span_days=span_days, per_day=float(len(fl) / span_days) if span_days else None,
                   sample_per_day=float(len(samp) / max(1, samp.calday.max())) if len(samp) else None)


def table(f, key):
    out = []
    for k, g in f.groupby(key):
        s = stats(g)
        out.append(dict(key=str(k), n=s["n"], clusters=s["clusters"], losing=s["losing"], total=round(s["total"], 3),
                        mean=None if s["mean"] is None else round(s["mean"], 4),
                        se=None if s["se"] is None else round(s["se"], 4)))
    return out


def addcols(f):
    f = f.copy()
    f["month"] = pd.to_datetime(f.t_d, unit="ms", utc=True).dt.strftime("%Y-%m")
    wd = pd.to_datetime(f.asset_day).dt.weekday
    f["weekpart"] = np.where(wd >= 5, "weekend", "weekday")
    ct = pd.to_datetime(f.close_ms, unit="ms", utc=True)
    f["disc"] = np.where(ct < DISC0, "before", np.where(ct < DISC1, "inside", "after"))
    return f


A = addcols(allf)
SA = addcols(samp) if len(samp) else samp
tables = {}
for name, f in (("verdict_sample", SA), ("all", A)):
    if len(f) == 0:
        continue
    tables[name] = {k: table(f, k) for k in ("month", "weekpart", "disc", "type", "asset")}
# status counts by discovery period (all rows)
TA = addcols(t0)
status_by_disc = TA.groupby(["disc", "status"]).size().unstack(fill_value=0).to_dict(orient="index")

# variants
variants = {}
for off in (1, 2, 3, 4):
    tv = load(off)
    if tv is None:
        continue
    Vv = verdict(tv)
    fv = Vv["filled_known"]; fv = fv[fv.viol == ""]
    sv = stats(fv)
    variants[f"grid+{off}s"] = dict(decision=Vv["decision"], why=Vv["why"], sample=Vv["stats"],
                                   whole=sv, counts=tv.status.value_counts().to_dict())
# fee variant (gamma rate differs from 0.01)
alt = allf[allf.result_alt_rate.notna()]
fee_variant = dict(n=int(len(alt)), total_alt=float(alt.result_alt_rate.sum()) if len(alt) else 0.0)

# attacks
ad = allf.groupby(["asset", "asset_day"]).result.sum().sort_values()
att = dict(
    max_asset_day_share_of_total=float(ad.abs().max() / abs(allf.result.sum())) if len(ad) and allf.result.sum() != 0 else None,
    top_asset_day=str(ad.index[-1]) if len(ad) else None, top_asset_day_usd=float(ad.iloc[-1]) if len(ad) else None,
    total_without_top_asset_day=float(allf.result.sum() - ad.iloc[-1]) if len(ad) else None,
    after_enddate_filled=int((allf.t_d >= allf.end_ms).sum()),
    after_enddate_result=float(allf[allf.t_d >= allf.end_ms].result.sum()),
    fill_rate_by_outcome={str(k): dict(rate=float(v["mean"]), n=int(v["count"])) for k, v in fr_by_won.iterrows()},
    retry_filled=int(allf.retry.sum()),
    opening_state_only_rows=n_open_only,
)
losers = allf[allf.won == 0][["slug", "type", "asset", "asset_day", "t_d", "end_ms", "close_ms", "ask", "ask_size", "bid",
                                "limit", "fill_ask", "shares", "avg_price", "cost", "result", "tag"]].copy()
losers["t_d_utc"] = pd.to_datetime(losers.t_d, unit="ms", utc=True).astype(str)
losers["in_verdict_sample"] = losers.t_d <= (samp.t_d.max() if len(samp) else -1)

hours_planned = len(planned); hours_done = len(done)
not_done = [h for h in planned if h not in set(done)]
summary = dict(
    lead=3, decision=V["decision"], decision_before_gate=V["decision_before_gate"], why=V["why"], conditions=V["cond"],
    verdict_sample=dict(V["stats"], first_t=str(pd.to_datetime(samp.t_d.min(), unit="ms", utc=True)) if len(samp) else None,
                        last_t=str(pd.to_datetime(samp.t_d.max(), unit="ms", utc=True)) if len(samp) else None),
    whole_archive=S_all, counts_by_status=counts, hours=dict(planned=hours_planned, processed=hours_done,
                                                              missing=missing, not_processed=not_done[:50],
                                                              n_not_processed=len(not_done)),
    markets=dict(in_archive=int(len(MA)), by_type=MA.type.value_counts().to_dict(), without_01_result=int(len(nores)),
                 traded_hours_markets=int(t0.cid.nunique())),
    replay_match=dict(orders=match_orders, all_rows=match_all, rows_opening_state_only=n_open_only),
    fills=dict(fill_rate_decisions=fill_rate_dec, fill_rate_markets=fill_rate_mk, n_order_decisions=int(len(orders)),
               n_markets_with_order=int(len(first)), assumed_fill_never_filled_markets=assumed_never,
               assumed_fill_all_missed_rows=assumed_rows),
    entry=entry, tickets_day=tickets_day, variants=variants, fee_variant=fee_variant, attacks=att,
    status_by_discovery=status_by_disc, tables=tables, violations=V["violations"][["slug", "t_d", "viol"]].to_dict("records"),
    losers=losers.drop(columns=["t_d"]).to_dict("records"),
)
os.makedirs(SO, exist_ok=True)
json.dump(summary, open(os.path.join(SO, "summary.json"), "w"), indent=1, default=str)
# tickets table
cols = ["t_d", "tag", "cid", "slug", "type", "asset", "asset_day", "status", "retry", "fav_token", "fav_is_stored", "ask",
        "ask_size", "bid", "limit", "fill_ask", "fill_ask_size", "shares", "avg_price", "fee", "cost", "won", "result",
        "assumed_result", "match", "end_ms", "close_ms"]
t0[cols + ["top_asks", "rec_bb", "rec_ba", "stored_bb", "stored_ba"]].to_parquet(os.path.join(DD, "tickets_all_off0.parquet"))
csv = os.path.join(SO, "tickets.csv")
t0[cols].to_csv(csv, index=False)
if os.path.getsize(csv) > 1_000_000:
    t0[t0.status.isin(ORD)][cols].to_csv(csv, index=False)
    t0[cols].to_csv(os.path.join(DD, "tickets_all_off0.csv"), index=False)
print(json.dumps({k: summary[k] for k in ("decision", "decision_before_gate", "why", "conditions", "verdict_sample",
                                          "whole_archive", "counts_by_status", "replay_match", "fills", "entry",
                                          "tickets_day", "attacks", "fee_variant")}, indent=1, default=str))
print("variants", json.dumps(variants, indent=1, default=str))
print("hours", hours_planned, hours_done, "missing", missing)
print(losers.to_string())
print("violations", V["violations"][["slug", "t_d", "viol"]].to_string())
