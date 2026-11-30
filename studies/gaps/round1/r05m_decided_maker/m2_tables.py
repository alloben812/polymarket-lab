"""RND1-05M step 2: deciding numbers D1-D4 and the tables of the protocol. usage: python3 -I m2_tables.py
Reads data/r05m_decided_maker/{minutes,windows,rel}.csv, the parent's mdays.csv, labels.json, label_vs_settlement.csv.
Writes out/*.csv, out/tables.txt, out/summary.json."""
import json, os
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../.."))
DAT = ROOT + "/data/r05m_decided_maker"; PAR = ROOT + "/data/r05_decided_rewarded"
PARR = ROOT + "/studies/gaps/round1/r05_decided_rewarded/out"
HERE = ROOT + "/studies/gaps/round1/r05m_decided_maker"; OUT = HERE + "/out"
os.makedirs(OUT, exist_ok=True)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 50); pd.set_option("display.max_rows", 200)

m = pd.read_csv(DAT + "/minutes.csv"); w = pd.read_csv(DAT + "/windows.csv"); rel = pd.read_csv(DAT + "/rel.csv")
md = pd.read_csv(PAR + "/mdays.csv"); labels = json.load(open(PAR + "/labels.json"))
lvs = pd.read_csv(PARR + "/label_vs_settlement.csv")
LAB = {v["ci"]: v for v in labels.values()}
sett = {int(r.ci): (None if pd.isna(r.settle_yes) else float(r.settle_yes)) for r in lvs.itertuples(index=False)}
EV = {(r.ci, r.date): str(r.event_id) for r in md.itertuples(index=False)}
LOG = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s); LOG.append(s)


def prep(m, w):
    m = m.copy()
    m["pool"] = m.merge(w[["ci", "date", "tag", "R"]], on=["ci", "date", "tag"], how="left").R.values / 1440.0
    m["station"] = m.ci.map(lambda c: LAB[c]["icao"]); m["bucket"] = np.where(m.label_yes == 1, "certain", "dead")
    m["event"] = [EV[(c, d)] for c, d in zip(m.ci, m.date)]
    m["settle"] = m.ci.map(lambda c: sett[c])
    # fills at our price
    pb = m.qb / 1000.0; pa = m.qa / 1000.0
    m["val_lab_b"] = (m.label_yes - pb) * m.fill_b; m["val_lab_a"] = (pa - m.label_yes) * m.fill_a
    m["val_set_b"] = (m.settle - pb) * m.fill_b; m["val_set_a"] = (pa - m.settle) * m.fill_a
    return m


m = prep(m, w)


def numbers(m, w, tag, live_only=False, usd_rule=True):
    x = m[m.tag == tag].copy()
    ww = w[w.tag == tag]
    if live_only:
        for c in ("reward_raw", "fill_b", "fill_a", "val_lab_b", "val_lab_a", "val_set_b", "val_set_a"):
            x[c] = np.where(x.live == 1, x[c], 0.0)
    g = x.groupby(["ci", "date"]).agg(raw=("reward_raw", "sum"), minutes=("k", "size"), pool=("pool", "sum"), fb=("fill_b", "sum"), fa=("fill_a", "sum"),
                                      vls=("val_set_b", "sum"), vls2=("val_set_a", "sum"), vll=("val_lab_b", "sum"), vll2=("val_lab_a", "sum"),
                                      pl2=("placed_b", lambda s: 0)).reset_index()
    g["reward"] = np.where(g.raw >= 1.0, g.raw, 0.0) if usd_rule else g.raw
    g["val_set"] = g.vls + g.vls2; g["val_lab"] = g.vll + g.vll2
    ndays = 3.0
    d = {}
    d["D1_usd_day"] = g.reward.sum() / ndays
    d["D1_raw_usd_day"] = g.raw.sum() / ndays
    d["D4_usd_day"] = g.val_set.sum() / ndays
    d["D4_label_usd_day"] = g.val_lab.sum() / ndays
    d["D1_plus_D4"] = d["D1_usd_day"] + d["D4_usd_day"]
    xs = x.groupby(["ci", "date"]).agg(rw=("reward_raw", "sum"), n=("k", "size"), pool=("pool", "sum")).reset_index()
    xs["share"] = xs.rw / xs.pool
    d["D2a_median_share"] = float(xs.share.median())
    d["D2a_mean_share"] = float(xs.share.mean())
    both = x[(x.placed_b == 1) & (x.placed_a == 1)]
    bs = both.groupby(["ci", "date"]).agg(rw=("reward_raw", "sum"), pool=("pool", "sum")).reset_index()
    d["D2a_median_share_both_placed_minutes"] = float((bs.rw / bs.pool).median()) if len(bs) else float("nan")
    d["windows_with_both_placed_minute"] = int(len(bs))
    cused = np.where(x.c_adj.notna(), x.c_adj, x.c_raw)
    d["D2b_others_zero_share_cused"] = float((cused == 0).mean())
    d["D2b_others_zero_share_craw"] = float((x.c_raw == 0).mean())
    d["others_onesided_zero_share"] = float((x.csum_raw == 0).mean())
    d["windows"] = int(len(xs)); d["minutes"] = int(len(x)); d["market_days"] = int(len(g))
    d["fills_b"] = int((x.fill_b > 0).sum()); d["fills_a"] = int((x.fill_a > 0).sum())
    d["fill_shares"] = float(x.fill_b.sum() + x.fill_a.sum())
    # collateral: msz per market while its window is open, merged by market
    wl = ww.copy()
    ev = []
    for ci, gg in wl.groupby("ci"):
        iv = sorted(zip(gg.lo, gg.hi)); cur = None
        for lo, hi in iv:
            if cur and lo <= cur[1]:
                cur[1] = max(cur[1], hi)
            else:
                if cur: ev += [(cur[0], gg.msz.iloc[0]), (cur[1], -gg.msz.iloc[0])]
                cur = [lo, hi]
        ev += [(cur[0], gg.msz.iloc[0]), (cur[1], -gg.msz.iloc[0])]
    ev.sort(key=lambda t: (t[0], t[1]))                  # closes (negative) before opens at the same time
    lvl = 0.0; peak = 0.0
    for t, dlt in ev:
        lvl += dlt; peak = max(peak, lvl)
    d["peak_collateral_usd"] = peak
    d["sum_collateral_all_markets_usd"] = float(wl.drop_duplicates("ci").msz.sum())
    d["mean_collateral_usd"] = float((wl.msz * (wl.hi - wl.lo)).sum() / 86400000.0 / ndays)
    d["D3_peak"] = d["D1_usd_day"] / peak if peak else float("nan")
    d["D3_sum"] = d["D1_usd_day"] / d["sum_collateral_all_markets_usd"]
    # strict peak with bid cash reserve msz x bid price (information)
    wp = x.groupby(["ci", "date"]).qb.median().reset_index().rename(columns={"qb": "qbm"})
    wl2 = wl.merge(wp, on=["ci", "date"], how="left")
    wl2["coll_strict"] = wl2.msz * (1 + wl2.qbm.fillna(0) / 1000.0)
    ev2 = []
    for r in wl2.itertuples(index=False):
        ev2 += [(r.lo, r.coll_strict), (r.hi, -r.coll_strict)]
    ev2.sort(key=lambda t: (t[0], t[1])); lv = 0; pk = 0
    for t, dd in ev2:
        lv += dd; pk = max(pk, lv)
    d["peak_collateral_strict_usd"] = pk
    d["D3_strict"] = d["D1_usd_day"] / pk
    d["pool_left_share_of_day_rate"] = float((x.pool.sum()) / ww.R.sum()) if len(ww) else float("nan")
    # book-data counts
    d["md_with_rows_in_window"] = int((ww.rows_in_window > 0).sum()); d["md_with_known_book"] = int(ww.known_at_start.sum())
    d["scored_md_in_windows"] = int(len(ww))
    return d, g, x, xs


res = {}
for tag in ("T60", "T600"):
    for live in (False, True):
        for rule in (True, False):
            d, g, x, xs = numbers(m, w, tag, live, rule)
            res[(tag, live, rule)] = d
dec, g60, x60, xs60 = numbers(m, w, "T60", False, True)
P("== deciding numbers, window start T + 60 s, all minutes, 1-USD rule ==")
P(json.dumps({k: (round(v, 6) if isinstance(v, float) else v) for k, v in dec.items()}, indent=1))
rows = []
for (tag, live, rule), d in res.items():
    rows.append(dict(start=tag, live_only=live, usd_rule=rule, **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items()}))
R = pd.DataFrame(rows)
R.to_csv(OUT + "/deciding_numbers.csv", index=False)
P(R[["start", "live_only", "usd_rule", "D1_usd_day", "D1_raw_usd_day", "D2a_median_share", "D2a_mean_share", "D3_peak", "D3_sum", "D3_strict", "D4_usd_day", "D1_plus_D4", "D2b_others_zero_share_cused",
     "fills_b", "fills_a"]].to_string(index=False))

# ------------------------------------------------------------------ verdict logic (frozen thresholds)
def verdict(d):
    kills = {"D1<5": d["D1_usd_day"] < 5, "D2a<5%": d["D2a_median_share"] < 0.05, "D3<0.02": d["D3_peak"] < 0.02, "D1+D4<=0": d["D1_plus_D4"] <= 0}
    inc = d["md_with_rows_in_window"] < 30
    return ("INCONCLUSIVE" if inc else "KILL" if any(kills.values()) else "CANDIDATE"), kills, inc
v, kills, inc = verdict(dec)
P("verdict", v, kills, "inconclusive-sample", inc)
for (tag, live, rule), d in res.items():
    vv, kk, ii = verdict(d)
    P("  ", tag, "live" if live else "all", "usd_rule" if rule else "raw", vv, {a: bool(b) for a, b in kk.items()})

# ------------------------------------------------------------------ counts
x = m[m.tag == "T60"]
wc = w[w.tag == "T60"]
cnt = wc.groupby("date").agg(market_days=("ci", "size"), markets=("ci", "nunique"), pool_usd_day=("R", "sum"),
                              hours=("lo", lambda s: 0.0)).reset_index()
cnt["hours"] = wc.groupby("date").apply(lambda d: ((d.hi - d.lo) / 3.6e6).sum()).values
cnt["minutes"] = x.groupby("date").size().values
P("\n== sample by UTC day ==\n" + cnt.to_string(index=False)); cnt.to_csv(OUT + "/sample_by_day.csv", index=False)
wh = (wc.hi - wc.lo) / 3.6e6
P("window hours: min %.2f median %.2f mean %.2f max %.2f; minutes counted %d" % (wh.min(), wh.median(), wh.mean(), wh.max(), len(x)))
P("calendar days 3; markets", wc.ci.nunique(), "events", wc.apply(lambda r: EV[(r.ci, r.date)], axis=1).nunique())

# ------------------------------------------------------------------ halves
def part(mask_dates):
    gg = g60[g60.date.isin(mask_dates)]
    xx = x60[x60.date.isin(mask_dates)]
    nd = len(mask_dates)
    return dict(days=",".join(mask_dates), market_days=len(gg), D1_usd_day=gg.reward.sum() / nd, D1_raw_usd_day=gg.raw.sum() / nd, D4_usd_day=gg.val_set.sum() / nd,
                fills=int((xx.fill_b > 0).sum() + (xx.fill_a > 0).sum()))
H = pd.DataFrame([part(["2026-11-27"]), part(["2026-11-28", "2026-11-29"])])
P("\n== chronological halves (27 Nov | 28-29 Nov) ==\n" + H.to_string(index=False)); H.to_csv(OUT + "/halves.csv", index=False)

# ------------------------------------------------------------------ clusters
gg = g60.copy(); gg["event"] = [EV[(c, d)] for c, d in zip(gg.ci, gg.date)]
def topshare(df, col):
    e = df.groupby("event")[col].sum().sort_values(ascending=False)
    t = e.sum()
    return [float(e.head(k).sum() / t) if t else float("nan") for k in (1, 3, 10)], len(e)
cl = []
for col, lab in (("reward", "reward after 1-USD rule"), ("raw", "raw reward")):
    s, n = topshare(gg, col); cl.append(dict(quantity=lab, events=n, top1=s[0], top3=s[1], top10=s[2]))
fl = x60.assign(fsh=x60.fill_b + x60.fill_a).groupby("event").fsh.sum().sort_values(ascending=False)
cl.append(dict(quantity="fill shares", events=int((fl > 0).sum()), top1=float(fl.head(1).sum() / fl.sum()) if fl.sum() else float("nan"),
               top3=float(fl.head(3).sum() / fl.sum()) if fl.sum() else float("nan"), top10=float(fl.head(10).sum() / fl.sum()) if fl.sum() else float("nan")))
CL = pd.DataFrame(cl); P("\n== top clusters (event) ==\n" + CL.to_string(index=False)); CL.to_csv(OUT + "/clusters.csv", index=False)

# ------------------------------------------------------------------ by station and bucket
def grp(keys):
    t = x60.groupby(keys).agg(markets=("ci", "nunique"), minutes=("k", "size"), reward_raw=("reward_raw", "sum"), pool=("pool", "sum"),
                              placed_b=("placed_b", "mean"), placed_a=("placed_a", "mean"), both=("placed_b", lambda s: 0),
                              others_zero=("c_raw", lambda s: float((s == 0).mean())), fills_b=("fill_b", lambda s: int((s > 0).sum())),
                              fills_a=("fill_a", lambda s: int((s > 0).sum())), val_set=("val_set_b", "sum")).reset_index()
    t["val_set"] = t.val_set + x60.groupby(keys).val_set_a.sum().values
    bp = x60.assign(bp=((x60.placed_b == 1) & (x60.placed_a == 1)).astype(int)).groupby(keys).bp.mean().values
    t["both_placed_share"] = bp; t = t.drop(columns=["both"])
    t["share_of_pool"] = t.reward_raw / t.pool
    t["reward_usd_day"] = t.reward_raw / 3.0
    return t
BS = grp(["station", "bucket"]); BB = grp(["bucket"]); BT = grp(["station"])
P("\n== by bucket type ==\n" + BB.to_string(index=False)); P("\n== by station ==\n" + BT.to_string(index=False))
BS.to_csv(OUT + "/by_station_bucket.csv", index=False); BB.to_csv(OUT + "/by_bucket.csv", index=False); BT.to_csv(OUT + "/by_station.csv", index=False)

# ------------------------------------------------------------------ crossing and placement
cr = x60.groupby("bucket").agg(minutes=("k", "size"), bid_placed=("placed_b", "mean"), ask_placed=("placed_a", "mean"),
                              bid_crosses=("cross_b", "mean"), ask_crosses=("cross_a", "mean"), live=("live", "mean"), valid=("valid_s", "mean")).reset_index()
cr["both_placed"] = x60.assign(bp=((x60.placed_b == 1) & (x60.placed_a == 1)).astype(int)).groupby("bucket").bp.mean().values
cr["tick_0.001_share"] = x60.groupby("bucket").tick.apply(lambda s: float((s == 1).mean())).values
cr["median_best_bid"] = x60.groupby("bucket").bb.median().values; cr["median_best_ask"] = x60.groupby("bucket").ba.median().values
P("\n== placement and crossing, minutes (bb = -1: no bid; ba = 1001: no ask; thousandths) ==\n" + cr.to_string(index=False)); cr.to_csv(OUT + "/crossing.csv", index=False)
# what the crossing orders would have hit (information): best opposite price at the quote time
cx = x60[(x60.cross_b == 1) | (x60.cross_a == 1)]
P("crossing minutes", len(cx), "bid side:", int(x60.cross_b.sum()), "ask side:", int(x60.cross_a.sum()),
  "| dead markets with best ask at 1 thousandth in crossing-bid minutes:", float((x60[x60.cross_b == 1].ba == 1).mean()) if x60.cross_b.sum() else None,
  "| certain markets best bid 999 in crossing-ask minutes:", float((x60[x60.cross_a == 1].bb == 999).mean()) if x60.cross_a.sum() else None)

# ------------------------------------------------------------------ market-day table
mdt = g60.copy()
mdt["event"] = [EV[(c, d)] for c, d in zip(mdt.ci, mdt.date)]
mdt["station"] = mdt.ci.map(lambda c: LAB[c]["icao"]); mdt["bucket"] = mdt.ci.map(lambda c: "certain" if LAB[c]["label_yes"] == 1 else "dead")
mdt = mdt.merge(wc[["ci", "date", "lo", "hi", "R", "rows_in_window"]], on=["ci", "date"])
mdt["hours"] = (mdt.hi - mdt.lo) / 3.6e6
mdt[["ci", "date", "station", "bucket", "event", "R", "hours", "minutes", "raw", "reward", "fb", "fa", "val_set", "rows_in_window"]].to_csv(OUT + "/marketdays.csv", index=False)
P("\nmarket-days with raw reward > 0:", int((mdt.raw > 0).sum()), "of", len(mdt), "; with reward after 1-USD rule > 0:", int((mdt.reward > 0).sum()),
  "; max raw reward of a market-day:", round(float(mdt.raw.max()), 4))

# ------------------------------------------------------------------ others' score before and after T
rel["bucket"] = pd.cut(rel.rel_min, [-31, -6, 0, 10, 60, 120], labels=["-30..-5 min", "-5..0 min", "+1..+10 min", "+11..+60 min", "+61..+120 min"])
rel["bucket"] = pd.cut(rel.rel_min, [-31, -6, -1, 10, 60, 121], labels=["-30..-5 min", "-5..-1 min", "0..+10 min", "+11..+60 min", "+61..+120 min"])
rel["bucket_type"] = rel.ci.map(lambda c: "certain" if LAB[c]["label_yes"] == 1 else "dead")
def relt(df):
    return df.groupby("bucket", observed=True).agg(market_minutes=("ci", "size"), markets=("ci", "nunique"), median_c_cons=("c_cons", "median"), mean_c_cons=("c_cons", "mean"),
                                                    zero_c_cons=("c_cons", lambda s: float((s == 0).mean())), zero_c_sum=("c_sum", lambda s: float((s == 0).mean())),
                                                    has_mid=("has_mid", "mean")).reset_index()
RA = relt(rel); RA["bucket_type"] = "all"
RB = pd.concat([RA] + [relt(rel[rel.bucket_type == b]).assign(bucket_type=b) for b in ("dead", "certain")])
P("\n== others' in-band score before and after T (raw midpoint, no orders of ours; before T is hindsight) ==\n" + RB.to_string(index=False))
RB.to_csv(OUT + "/others_score_vs_T.csv", index=False)
# per minute relative to T+600 s: same table for minutes 10..60 and 60..120 minutes already covered; explicit comparison of the two window starts
cmp_ = []
for tag in ("T60", "T600"):
    d, gq, xq, xsq = numbers(m, w, tag, False, True)
    cmp_.append(dict(start=tag, windows=d["windows"], minutes=d["minutes"], D1_usd_day=d["D1_usd_day"], D1_raw_usd_day=d["D1_raw_usd_day"], D2a_median=d["D2a_median_share"],
                     D2b_zero=d["D2b_others_zero_share_cused"], D3_peak=d["D3_peak"], D4_usd_day=d["D4_usd_day"], pool_left=d["pool_left_share_of_day_rate"]))
CP = pd.DataFrame(cmp_); P("\n== start T+60 s against T+600 s ==\n" + CP.to_string(index=False)); CP.to_csv(OUT + "/start_60_vs_600.csv", index=False)

# ------------------------------------------------------------------ fills
F = x60[(x60.fill_b > 0) | (x60.fill_a > 0)].copy()
fsum = []
for side, fc, vl, vs in (("bid", "fill_b", "val_lab_b", "val_set_b"), ("ask", "fill_a", "val_lab_a", "val_set_a")):
    for b in ("dead", "certain"):
        z = x60[(x60.bucket == b) & (x60[fc] > 0)]
        fsum.append(dict(side=side, bucket=b, fills=len(z), shares=float(z[fc].sum()), value_label_usd=float(z[vl].sum()), value_settlement_usd=float(z[vs].sum())))
FS = pd.DataFrame(fsum); P("\n== fills ==\n" + FS.to_string(index=False)); FS.to_csv(OUT + "/fills.csv", index=False)
F[["ci", "date", "tq", "bucket", "qb", "qa", "fill_b", "fill_a", "placed_b", "placed_a", "share", "reward_raw", "val_set_b", "val_set_a"]].to_csv(OUT + "/fill_minutes.csv", index=False)

# label check and wrong-label cost
wc2 = wc.drop_duplicates("ci")
wrong = [c for c in wc2.ci if sett[c] is not None and int(sett[c]) != int(LAB[c]["label_yes"])]
P("\nscored markets", wc2.ci.nunique(), "wrong labels", len(wrong), "; cost of one wrong label = collateral of that market =", float(wc2.msz.iloc[0]), "USD (20 shares x 1 USD split set)")
P("old polyv2 markets (no settlement) not run:", int(md[(md.labelled == 1) & (md.open_on_day == 1) & (md.post_decision_in_day == 1)].ci.nunique() - wc2.ci.nunique()), "markets")
json.dump({"deciding_T60_all_rule": dec, "verdict": v, "kills": {k: bool(b) for k, b in kills.items()}}, open(OUT + "/summary.json", "w"), indent=1, default=float)
open(OUT + "/tables.txt", "w").write("\n".join(LOG))
