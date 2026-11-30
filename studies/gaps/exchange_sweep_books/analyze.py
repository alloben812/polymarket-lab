"""Analysis (protocol sections 3-9): families table, upper bound, real-time rule, clusters, decision flags.

usage: python3 -I analyze.py <hours dir> <out dir>
Needs data/exchange_sweep_books/meta/markets.parquet (meta.py). Writes <out>/families.json, <out>/summary.json,
<out>/deepdive.json, <out>/quality.json, and data/exchange_sweep_books/analysis/events_all.parquet (large).
"""
import glob, json, os, sys, datetime as dt, collections
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meta import rate_at

D = "/home/user/polymarket-lab/data/exchange_sweep_books"
COV = 2960.0
WEEK = 604800.0
DELAYS = [0.0, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300]
UBD = [0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300]
RTD = [1, 2, 5, 10, 30]
LCAT = lambda cat: 1.0 if (cat.startswith("sports") or cat == "esports") else (0.25 if cat.startswith("crypto") else 0.0)
rng = np.random.default_rng(20261130)


def h0_of(tag):
    return int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) * 1000


def load(hdir, kind):
    parts = []
    for f in sorted(glob.glob(f"{hdir}/*.{kind}.parquet")):
        b = os.path.basename(f)
        tag = b[:13]; cat = b[14:-len(f".{kind}.parquet")]
        x = pd.read_parquet(f)
        x["tag"] = tag; x["cat"] = cat
        parts.append(x)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def clusters(df, tcol):
    """union-find: same event_key within 60 s chain; same category within 1 s chain"""
    n = len(df)
    par = np.arange(n)
    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]; i = par[i]
        return i
    def uni(i, j):
        a, b = find(i), find(j)
        if a != b:
            par[b] = a
    t = df[tcol].to_numpy(); ek = df["event_key"].astype(str).to_numpy(); cat = df["cat0"].to_numpy()
    o = np.lexsort((t, ek))
    for k in range(1, n):
        i, j = o[k - 1], o[k]
        if ek[i] == ek[j] and t[j] - t[i] <= 60000:
            uni(i, j)
    o = np.lexsort((t, cat))
    for k in range(1, n):
        i, j = o[k - 1], o[k]
        if cat[i] == cat[j] and t[j] - t[i] <= 1000:
            uni(i, j)
    return np.array([find(i) for i in range(n)])


def boot_ci(vals, cl, scale, B=2000):
    """95% interval of scale * sum(vals), resampling clusters"""
    if len(vals) == 0:
        return [0.0, 0.0]
    s = pd.Series(vals).groupby(cl).sum().to_numpy()
    k = len(s)
    idx = rng.integers(0, k, size=(B, k))
    bs = s[idx].sum(1) * scale
    return [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]


def main():
    hdir, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True); os.makedirs(f"{D}/analysis", exist_ok=True)
    done = sorted(glob.glob(f"{hdir}/*.done.json"))
    tags = [os.path.basename(f)[:13] for f in done]
    part_of = lambda tag: "early" if tag[:10] <= "2026-11-24" else "late"
    nh = collections.Counter(part_of(t) for t in tags)
    print("hours", nh, flush=True)
    M = pd.read_parquet(f"{D}/meta/markets.parquet")
    M = M.drop_duplicates("cid").set_index("cid")
    # ---------- quality ----------
    qual = {"hours_done": len(tags), "hours_by_part": dict(nh), "files": 0, "failed_files": [], "lag_p50_median": None}
    lags50, lags99, g10, g60, rows_total = [], [], 0, 0, 0
    per_cat_files = collections.Counter()
    for f in done:
        s = json.load(open(f))
        for r in s["files"]:
            if r.get("failed") or r.get("error"):
                qual["failed_files"].append([s["tag"], r.get("file"), r.get("error", "download")]); continue
            qual["files"] += 1; per_cat_files[r["cat"]] += 1
            rows_total += r.get("rows", 0)
            if "lag_p50" in r:
                lags50.append(r["lag_p50"]); lags99.append(r["lag_p99"])
            if r["cat"] in ("sports", "crypto", "crypto.bitcoin", "esports", "weather", "elections"):
                g10 += r.get("gaps_over_10s", 0); g60 += r.get("gaps_over_60s", 0)
    qual.update({"rows_total": rows_total, "lag_p50_median": float(np.median(lags50)) if lags50 else None,
                 "lag_p99_median": float(np.median(lags99)) if lags99 else None, "lag_p99_max": float(max(lags99)) if lags99 else None,
                 "gaps_over_10s_big_categories": g10, "gaps_over_60s_big_categories": g60, "files_per_category": dict(per_cat_files)})
    # ---------- markets ----------
    mk = load(hdir, "mk")
    mk["family"] = mk["cid"].map(M["family"]).fillna("unmapped")
    mk["part"] = mk["tag"].map(part_of)
    fam_mk = mk.groupby("family").agg(markets=("cid", "nunique")).join(
        mk[mk.ntr > 0].groupby("family").agg(markets_traded=("cid", "nunique"), trades=("ntr", "sum"), usd=("usd", "sum")))
    tot_mk = mk["cid"].nunique(); tot_usd = float(mk["usd"].sum()); tot_traded = mk[mk.ntr > 0]["cid"].nunique()
    # ---------- events ----------
    ev = load(hdir, "ev")
    ev["family"] = ev["cid"].map(M["family"]).fillna("unmapped")
    ev["event_key"] = ev["cid"].map(M["event_key"]).fillna(ev["cid"])
    ev["slug"] = ev["cid"].map(M["slug"]); ev["question"] = ev["cid"].map(M["question"])
    ev["Lm"] = ev["cid"].map(M["L"]).fillna(ev["cat"].map(LCAT))
    lr = ev["cid"].map(M["listing_rate"])
    ev["tabs"] = ev["tag"].map(h0_of) + ev["t0"]
    ev["part"] = ev["tag"].map(part_of)
    ev["cat0"] = ev["cat"].str.split(".").str[0]
    ev["rate"] = [rate_at(f, (None if (r is None or r != r) else r), t) for f, r, t in zip(ev["family"], lr, ev["tabs"])]
    ev["cl"] = clusters(ev, "tabs")
    ev["status"] = np.where(ev["conf"].isna(), "noref", np.where(ev["conf"] == True, "confirmed", "reverted"))
    for d in DELAYS:
        k = f"{d:g}"
        ev[f"P_{k}"] = (ev.get(f"pg_{k}", 0) - ev["rate"] * ev.get(f"pf_{k}", 0)).fillna(0.0)
    for S in (20, 50, 200):
        for d in UBD:
            k = f"{d:g}"
            g0 = ev.get(f"ubg{S}_{k}_L0"); f0 = ev.get(f"ubf{S}_{k}_L0")
            out_ = (g0 - ev["rate"] * f0).fillna(0.0)
            for Lx in (1.0, 0.25):
                gc = f"ubg{S}_{k}_L{Lx:g}"
                if gc in ev:
                    use = (ev["Lm"] == Lx) & ev[gc].notna()
                    out_ = np.where(use, (ev[gc] - ev["rate"] * ev[f"ubf{S}_{k}_L{Lx:g}"]).fillna(0.0), out_)
            ev[f"UB{S}_{k}"] = out_
    # exploratory (addendum): reference at t0 + 60 s
    for d in (0, 1, 2, 5, 10, 30):
        if f"xg_{d}" in ev:
            ev[f"X_{d}"] = (ev[f"xg_{d}"] - ev["rate"] * ev[f"xf_{d}"]).fillna(0.0)
        else:
            ev[f"X_{d}"] = 0.0
    for d in (1, 2, 5, 10, 30):
        g0 = ev.get(f"xubg50_{d}_L0")
        if g0 is None:
            ev[f"XUB50_{d}"] = 0.0; continue
        o_ = (g0 - ev["rate"] * ev[f"xubf50_{d}_L0"]).fillna(0.0)
        for Lx in (1.0, 0.25):
            gc = f"xubg50_{d}_L{Lx:g}"
            if gc in ev:
                use = (ev["Lm"] == Lx) & ev[gc].notna()
                o_ = np.where(use, (ev[gc] - ev["rate"] * ev[f"xubf50_{d}_L{Lx:g}"]).fillna(0.0), o_)
        ev[f"XUB50_{d}"] = o_
    keep = [c for c in ev.columns if not (c.startswith("ubg") or c.startswith("ubf") or c.startswith("xubg") or c.startswith("xubf"))]
    ev[keep].to_parquet(f"{D}/analysis/events_all.parquet")
    # ---------- real-time triggers ----------
    rt = load(hdir, "rt")
    if len(rt):
        rt["family"] = rt["cid"].map(M["family"]).fillna("unmapped")
        rt["event_key"] = rt["cid"].map(M["event_key"]).fillna(rt["cid"])
        rt["Lm"] = rt["cid"].map(M["L"]).fillna(rt["cat"].map(LCAT))
        lr = rt["cid"].map(M["listing_rate"])
        rt["tabs"] = rt["tag"].map(h0_of) + rt["tau"]
        rt["part"] = rt["tag"].map(part_of); rt["cat0"] = rt["cat"].str.split(".").str[0]
        rt["rate"] = [rate_at(f, (None if (r is None or r != r) else r), t) for f, r, t in zip(rt["family"], lr, rt["tabs"])]
        rt["cl"] = clusters(rt, "tabs")
        up = rt["sgn"] > 0
        val = np.where(up, rt["mark"], 1 - rt["mark"])
        valr = np.where(up, rt["res"], 1 - rt["res"])
        for S in (20, 50):
            for d in RTD:
                def col(prefix):
                    base = rt[f"{prefix}{S}_{d}_L0"].copy()
                    for Lx in (1.0, 0.25):
                        c = f"{prefix}{S}_{d}_L{Lx:g}"
                        if c in rt:
                            base = np.where((rt["Lm"] == Lx) & rt[c].notna(), rt[c], base)
                    return pd.Series(base, index=rt.index).astype(float)
                sh, cost, ff = col("sh"), col("cost"), col("ff")
                rt[f"RTcost{S}_{d}"] = cost
                rt[f"RT{S}_{d}"] = np.where(rt["mark"].notna(), sh * val - cost - rt["rate"] * ff, np.nan)
                rt[f"RTres{S}_{d}"] = np.where(rt["res"].notna(), sh * valr - cost - rt["rate"] * ff, np.nan)
        rt[[c for c in rt.columns if not (c.startswith("sh") or c.startswith("cost") or c.startswith("ff"))]].to_parquet(
            f"{D}/analysis/rt_all.parquet")
    # ---------- family table ----------
    PROTO = ["mentions", "crypto_updown_5m_btc", "crypto_updown_5m_alt", "crypto_updown_15m_btc", "crypto_updown_15m_alt",
             "crypto_updown_1h", "crypto_updown_4h", "commodity_updown", "crypto_updown_daily", "crypto_above", "crypto_hit",
             "crypto_range", "crypto_launch", "crypto_other", "esports_cs2", "esports_dota2", "esports_lol", "esports_valorant",
             "esports_other"] + [f"sports_{lg}_{t}" for lg in ("nba", "nfl", "cfb", "cbb", "nhl", "mlb", "tennis", "soccer_other")
                                 for t in ("moneyline", "spread", "total", "prop")] + \
            ["sports_combat", "sports_cricket", "sports_golf_motor", "sports_futures", "weather_temp_high", "weather_temp_low",
             "weather_other", "economy_fed", "economy_macro", "finance_updown", "finance_levels", "finance_other",
             "elections_us_midterms", "elections_global", "elections_other", "culture_post_counts", "culture_movies",
             "culture_music", "culture_awards", "culture_gaming", "culture_other", "politics", "geopolitics", "world", "tech",
             "ai", "science", "business", "earnings", "other"]
    fams = sorted(set(PROTO) | set(fam_mk.index) | set(ev["family"]) | (set(rt["family"]) if len(rt) else set()))
    rows = []
    for fam in fams:
        r = {"family": fam, "markets": 0, "markets_traded": 0, "trade_usd_sample": 0.0}
        if fam in fam_mk.index:
            x = fam_mk.loc[fam]
            r.update({"markets": int(x["markets"]), "markets_traded": int(0 if x["markets_traded"] != x["markets_traded"] else x["markets_traded"]),
                      "trade_usd_sample": float(0 if x["usd"] != x["usd"] else x["usd"])})
        e = ev[ev.family == fam]
        c = e[e.status == "confirmed"]
        r["events"] = int(len(e)); r["confirmed"] = int(len(c)); r["reverted"] = int((e.status == "reverted").sum())
        r["noref"] = int((e.status == "noref").sum())
        hours_all = nh["early"] + nh["late"]
        sc_all = WEEK / (hours_all * COV) if hours_all else 0
        r["events_per_week"] = round(len(e) * sc_all, 1); r["confirmed_per_week"] = round(len(c) * sc_all, 1)
        r["clusters_confirmed"] = int(c["cl"].nunique())
        r["stale_profit_standing"] = {f"{d:g}": round(float(c[f"P_{d:g}"].sum()), 2) for d in DELAYS}
        r["stale_profit_standing_per_week"] = {f"{d:g}": round(float(c[f"P_{d:g}"].sum()) * sc_all, 2) for d in DELAYS}
        r["stale_usd_standing_per_week"] = {f"{d:g}": round(float(c.get(f"usd_{d:g}", pd.Series(dtype=float)).sum()) * sc_all, 2) for d in DELAYS}
        p0 = float(c["P_0"].sum())
        r["share_gone_1s"] = round(1 - float(c["P_1"].sum()) / p0, 3) if p0 > 0 else None
        r["share_gone_2s"] = round(1 - float(c["P_2"].sum()) / p0, 3) if p0 > 0 else None
        r["share_gone_5s"] = round(1 - float(c["P_5"].sum()) / p0, 3) if p0 > 0 else None
        for d in (1, 5, 60):
            rm = float(c.get(f"rm_{d}", pd.Series(dtype=float)).sum()); tk = float(c.get(f"tk_{d}", pd.Series(dtype=float)).sum())
            sh0 = float(c.get("sh_0", pd.Series(dtype=float)).sum())
            r[f"t0_shares"] = round(sh0, 1)
            r[f"removed_by_{d}s_shares"] = round(rm, 1); r[f"taken_by_{d}s_shares"] = round(tk, 1)
        r["ub_per_week"] = {}; r["rt_per_week"] = {}; r["parts"] = {}
        for S in (20, 50, 200):
            for d in (1, 2, 5, 10, 30):
                r["ub_per_week"][f"{S}usd_{d}s"] = round(float(c[f"UB{S}_{d:g}"].sum()) * sc_all, 2)
        for part in ("early", "late"):
            sc = WEEK / (nh[part] * COV) if nh[part] else 0
            ep = e[e.part == part]; cp = c[c.part == part]
            pr = {"events": int(len(ep)), "confirmed": int(len(cp)), "clusters": int(cp["cl"].nunique()),
                  "stale_profit_5s_per_week": round(float(cp["P_5"].sum()) * sc, 2),
                  "ub_per_week": {f"{S}usd_{d}s": round(float(cp[f"UB{S}_{d:g}"].sum()) * sc, 2) for S in (20, 50) for d in (1, 2, 5, 10, 30)}}
            ub5 = cp.groupby("cl")["UB50_5"].sum()
            pr["ub50_5s_top_cluster_share"] = round(float(ub5.max() / ub5.sum()), 3) if len(ub5) and ub5.sum() > 0 else None
            pr["ub50_5s_clusters_positive"] = int((ub5 > 0.005).sum())
            if len(rt):
                tp = rt[(rt.family == fam) & (rt.part == part)]
                pr["triggers"] = int(len(tp)); pr["trigger_clusters"] = int(tp["cl"].nunique())
                pr["rt"] = {}
                for S in (20, 50):
                    for d in RTD:
                        v = tp[f"RT{S}_{d}"]; ok = v.notna()
                        filled = (tp[f"RTcost{S}_{d}"] > 0) & ok
                        tot = float(v[ok].sum()) * sc
                        ci = boot_ci(v[ok].to_numpy(), tp.loc[ok, "cl"].to_numpy(), sc) if ok.sum() else [0.0, 0.0]
                        pr["rt"][f"{S}usd_{d}s"] = {"per_week": round(tot, 2), "ci95": [round(ci[0], 2), round(ci[1], 2)],
                                                   "n_marked": int(ok.sum()), "n_filled": int(filled.sum()),
                                                   "cost_per_week": round(float(tp.loc[ok, f"RTcost{S}_{d}"].sum()) * sc, 2),
                                                   "pnl_per_filled": round(float(v[filled].mean()), 3) if filled.sum() else None}
            r["parts"][part] = pr
        if len(rt):
            tf = rt[rt.family == fam]
            r["triggers"] = int(len(tf))
            for S in (20, 50):
                for d in RTD:
                    v = tf[f"RT{S}_{d}"]
                    r["rt_per_week"][f"{S}usd_{d}s"] = round(float(v.sum(skipna=True)) * sc_all, 2)
        # decision flags
        E, Lt = r["parts"].get("early", {}), r["parts"].get("late", {})
        slow = all(p and p.get("ub_per_week", {}).get("50usd_5s", 0) >= 20 and p.get("ub50_5s_clusters_positive", 0) >= 10
                   and (p.get("ub50_5s_top_cluster_share") or 1) <= 0.5 for p in (E, Lt))
        r["slow_stale_money"] = bool(slow)
        trad = False
        if slow and Lt.get("rt"):
            for d in (2, 5, 10, 30):
                x = Lt["rt"][f"50usd_{d}s"]
                if x["per_week"] > 0 and x["ci95"][0] > 0 and Lt.get("triggers", 0) >= 30:
                    trad = True
        r["tradable"] = trad
        r["sort_key_stale_5s_per_week"] = r["stale_profit_standing_per_week"]["5"]
        c60 = e[e.get("conf60", pd.Series(False, index=e.index)) == True] if "conf60" in e else e.iloc[0:0]
        r["exploratory_ref60"] = {"confirmed60": int(len(c60)),
                                  "stale_profit_per_week": {f"{d}": round(float(c60[f"X_{d}"].sum()) * sc_all, 2) for d in (0, 1, 2, 5, 10, 30)},
                                  "ub50_per_week": {f"{d}s": round(float(c60[f"XUB50_{d}"].sum()) * sc_all, 2) for d in (1, 2, 5, 10, 30)},
                                  "ub50_5s_per_week_early": round(float(c60[c60.part == "early"]["XUB50_5"].sum()) * (WEEK / (nh["early"] * COV) if nh["early"] else 0), 2),
                                  "ub50_5s_per_week_late": round(float(c60[c60.part == "late"]["XUB50_5"].sum()) * (WEEK / (nh["late"] * COV) if nh["late"] else 0), 2)}
        x5 = c60.groupby("cl")["XUB50_5"].sum() if len(c60) else pd.Series(dtype=float)
        r["exploratory_ref60"]["ub50_5s_top_cluster_share"] = round(float(x5.max() / x5.sum()), 3) if len(x5) and x5.sum() > 0 else None
        r["exploratory_ref60"]["ub50_5s_clusters_positive"] = int((x5 > 0.005).sum())
        rows.append(r)
    rows.sort(key=lambda r: -r["sort_key_stale_5s_per_week"])
    json.dump(rows, open(f"{out}/families.json", "w"), indent=1)
    # ---------- deep dive for top families ----------
    deep = {}
    for r in rows[:12]:
        fam = r["family"]
        c = ev[(ev.family == fam) & (ev.status == "confirmed")]
        if not len(c):
            continue
        g = c.groupby("cl").agg(P5=("P_5", "sum"), UB50_5=("UB50_5", "sum"), n=("cid", "size"), t=("tabs", "min"),
                                slug=("slug", "first"), q=("question", "first"), ek=("event_key", "first")).sort_values("P5", ascending=False)
        tot = float(g["P5"].sum())
        deep[fam] = {"clusters": int(len(g)), "P5_total": round(tot, 2),
                     "top1_share": round(float(g["P5"].iloc[0] / tot), 3) if tot > 0 else None,
                     "top2_share": round(float(g["P5"].iloc[:2].sum() / tot), 3) if tot > 0 else None,
                     "top_clusters": [{"t": dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "P5": round(p, 2),
                                       "UB50_5": round(u, 2), "events": int(n), "slug": s, "question": q, "event_key": k}
                                      for t, p, u, n, s, q, k in zip(g["t"].head(10), g["P5"].head(10), g["UB50_5"].head(10), g["n"].head(10),
                                                                     g["slug"].head(10), g["q"].head(10), g["ek"].head(10))],
                     "median_move": round(float(c["dmove"].abs().median()), 3),
                     "ref_res_share": round(float((c["ref_src"] == "res").mean()), 3),
                     "random_slugs": c.sample(min(12, len(c)), random_state=1)["slug"].tolist()}
    json.dump(deep, open(f"{out}/deepdive.json", "w"), indent=1, default=str)
    # ---------- summary ----------
    allc = ev[ev.status == "confirmed"]
    hours_all = nh["early"] + nh["late"]; sc_all = WEEK / (hours_all * COV)
    summ = {"hours_processed": hours_all, "hours_by_part": dict(nh), "markets_in_recording": int(tot_mk), "markets_traded": int(tot_traded),
            "trade_usd_sample": round(tot_usd, 0), "rows_total": rows_total,
            "events": int(len(ev)), "confirmed": int(len(allc)), "reverted": int((ev.status == "reverted").sum()), "noref": int((ev.status == "noref").sum()),
            "clusters_confirmed": int(allc["cl"].nunique()), "triggers": int(len(rt)), "families": len(rows),
            "families_slow": [r["family"] for r in rows if r["slow_stale_money"]], "families_tradable": [r["family"] for r in rows if r["tradable"]],
            "stale_profit_per_week_all": {f"{d:g}": round(float(allc[f"P_{d:g}"].sum()) * sc_all, 2) for d in DELAYS},
            "ub_per_week_all": {f"{S}usd_{d}s": round(float(allc[f"UB{S}_{d:g}"].sum()) * sc_all, 2) for S in (20, 50, 200) for d in (1, 2, 5, 10, 30)},
            "variants_run": 5, "quality": qual,
            "replay_check_full_match_share": round(float((ev["chk"].dropna() == 2).mean()), 4) if "chk" in ev else None, "replay_checked_events": int(ev["chk"].notna().sum()) if "chk" in ev else 0,
            "exploratory_ref60_ub50_per_week_all": {f"{d}s": round(float(ev.loc[ev.get("conf60", False) == True, f"XUB50_{d}"].sum()) * sc_all, 2) for d in (1, 2, 5, 10, 30)} if "conf60" in ev else None,
            "metadata_sources": M["src"].value_counts().to_dict()}
    if len(rt):
        summ["rt_per_week_all"] = {f"{S}usd_{d}s": round(float(rt[f"RT{S}_{d}"].sum(skipna=True)) * sc_all, 2) for S in (20, 50) for d in RTD}
    json.dump(summ, open(f"{out}/summary.json", "w"), indent=1)
    json.dump(qual, open(f"{out}/quality.json", "w"), indent=1)
    print(json.dumps(summ, indent=1)[:3000])


if __name__ == "__main__":
    main()
