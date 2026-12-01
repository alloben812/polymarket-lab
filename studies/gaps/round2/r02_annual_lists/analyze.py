"""RND2-02: every deciding number and table, following NOTES_IMPL.frozen.md D1-D6. No requests."""
import json, gzip, csv, math, statistics
from datetime import datetime, timezone
import os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "data", "r02_annual_lists")
rows = json.load(open(f"{D}/events_legs.json"))
U = {e["id"]: e for e in json.load(open(f"{D}/search_union.json"))}
C = json.load(open(f"{D}/C_by_pub.json"))
PUBS = ["GOOGLE_YIS_2025", "SPOTIFY_WRAPPED_2025", "TIME_POY_2025"]
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if t is not None else ""

def ts(s):
    s = s.replace(" ", "T")
    if s.endswith("+00"): s += ":00"
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())

def load(r):
    d = json.load(gzip.open(f"{D}/tape_{r['condition']}.json.gz", "rt"))
    return d, list(reversed(d["rows"]))  # ascending in time; ties keep the tape order reversed (older first)

def conv(raw, widx, wname):
    """-> list of (t, y, buyable) ascending. y = winner-token price. buyable: lifted ask of the winner token."""
    out = []
    for t, oi, oc, side, p, size in raw:
        win = (oc == wname) if oc is not None else (oi == widx)
        y = round(p if win else 1 - p, 6)
        buy = (win and side == "BUY") or ((not win) and side == "SELL")
        buy_narrow = win and side == "BUY"
        out.append((t, y, buy, buy_narrow, size))
    return out

def med(v):
    v = sorted(v)
    n = len(v)
    if n == 0: return None
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2 if not (math.isinf(v[n // 2 - 1]) or math.isinf(v[n // 2])) else (math.inf if math.isinf(v[n // 2]) else v[n // 2])

def fill(rows_, cap_usd=50.0):
    got = 0.0
    for t, y, size in rows_:
        if got >= cap_usd: break
        got += min(y * size, cap_usd - got)
    return got

head, side_res, notes = {}, [], []
# ---------- headlines
for pub in PUBS:
    r = next(x for x in rows if x["pub"] == pub and x["role"] == "headline")
    d, raw = load(r)
    S, Cc = C[pub] - 48 * 3600, C[pub]
    E = Cc + 6 * 3600
    tp = conv(raw, r["winner_idx"], r["winner_outcome"])
    oldest = tp[0][0] if tp else None
    ls = ts(r["leg_start"]) if r.get("leg_start") else None
    complete = bool(tp) and (oldest <= S or (d["status"] == "exhausted" and ls is not None and oldest - ls <= 6 * 3600))
    inwin = [x for x in tp if S <= x[0] <= Cc + 3600]
    A = next((x[0] for x in inwin if x[1] >= 0.90), None)
    before = [x for x in tp if x[0] < S]
    if before: pre = before[-1][1] >= 0.90
    elif inwin: pre = inwin[0][1] >= 0.90
    else: pre = None
    gaps = [b[0] - a[0] for a, b in zip([x for x in tp if S <= x[0] <= Cc], [x for x in tp if S <= x[0] <= Cc][1:])]
    notional = sum(x[1] * x[4] for x in tp)
    shares_sum = sum(x[4] for x in tp)
    head[pub] = dict(event_id=r["event_id"], winner=r["winner_leg"], C=Cc, S=S, E=E, A=A, pre_priced=pre, complete=complete, status=d["status"], rows=len(tp),
                     oldest=oldest, rows_in_window=len(inwin), max_gap_s=max(gaps) if gaps else None, notional_usd=round(notional), shares_sum=round(shares_sum), gamma_vol_shares=r["leg_volume"], complete_amended=bool(complete or (d["status"] == "exhausted" and r["leg_volume"] and abs(shares_sum / r["leg_volume"] - 1) <= 0.005)),
                     last_before_S=before[-1][1] if before else None, first_in_window_y=inwin[0][1] if inwin else None,
                     y_at_A_minus=next((x[1] for x in reversed(tp) if A and x[0] < A), None))
# ---------- side events
for r in [x for x in rows if x["role"] == "side"]:
    pub = r["pub"]; h = head[pub]
    S, Cc, E, A = h["S"], h["C"], h["E"], h["A"]
    d, raw = load(r)
    tp = conv(raw, r["winner_idx"], r["winner_outcome"])
    oldest = tp[0][0] if tp else None
    ls = ts(r["leg_start"]) if r.get("leg_start") else None
    inw = [x for x in tp if S <= x[0] <= E]
    rec = dict(pub=pub, event_id=r["event_id"], title=r["title"][:50], winner=r["winner_leg"][:40], rows=len(tp), rows_in_SE=len(inw), tape_status=d["status"],
               oldest=iso(oldest), status="", t_inf=None, lag=None, p_pre=None, p_pre_age=None, leaked=None, pool95=0.0, fill50=0.0, pool95_narrow=0.0,
               pool99=0.0, pool95_after=0.0, y_first_after_A=None, pool95_any=0.0, n_win_rows=0)
    complete = bool(tp) and (oldest <= S or (d["status"] == "exhausted" and ls is not None and oldest - ls <= 6 * 3600))
    if not tp or not inw:
        rec["status"] = "no tape" if not tp else "no print in [S,E]"
        side_res.append(rec); continue
    if not complete:
        rec["status"] = "truncated"; side_res.append(rec); continue
    if A is None:
        rec["status"] = "no anchor"; side_res.append(rec); continue
    t_inf = next((x[0] for x in inw if x[1] >= 0.90), None)
    rec["t_inf"] = t_inf
    rec["lag"] = (t_inf - A) if t_inf is not None else math.inf
    rec["status"] = "usable" if t_inf is not None else "usable, censored"
    pre = [x for x in tp if x[0] < A]
    if pre and A - pre[-1][0] <= 86400:
        rec["p_pre"], rec["p_pre_age"] = pre[-1][1], A - pre[-1][0]
    rec["leaked"] = bool(rec["p_pre"] is not None and rec["p_pre"] >= 0.95)
    el = [(x[0], x[1], x[4]) for x in tp if x[2] and A + 5 <= x[0] <= A + 35 and x[1] <= 0.95]
    rec["pool95"] = sum(y * s for _, y, s in el); rec["fill50"] = fill(el)
    rec["pool95_any"] = sum(x[1] * x[4] for x in tp if A + 5 <= x[0] <= A + 35 and x[1] <= 0.95)
    rec["n_win_rows"] = sum(1 for x in tp if A + 5 <= x[0] <= A + 35)
    rec["pool95_narrow"] = sum(x[1] * x[4] for x in tp if x[3] and A + 5 <= x[0] <= A + 35 and x[1] <= 0.95)
    rec["pool99"] = sum(x[1] * x[4] for x in tp if x[2] and A + 5 <= x[0] <= A + 35 and x[1] <= 0.99)
    rec["pool95_after"] = sum(x[1] * x[4] for x in tp if x[2] and A + 35 < x[0] <= E and x[1] <= 0.95)
    aft = [x for x in tp if x[0] >= A]
    rec["y_first_after_A"] = aft[0][1] if aft else None
    side_res.append(rec)

# ---------- tape table
with open("out/tapes.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["pub", "role", "event_id", "winner_leg", "rows", "walk_status", "oldest_utc", "newest_utc", "sum_shares", "gamma_leg_volume_shares", "shares_over_gamma"])
    for r in [x for x in rows if x["role"] in ("headline", "side")]:
        d, raw = load(r)
        sh = sum(x[5] for x in raw)
        w.writerow([r["pub"], r["role"], r["event_id"], r["winner_leg"][:40], len(raw), d["status"], iso(raw[0][0]) if raw else "", iso(raw[-1][0]) if raw else "", round(sh, 2), r["leg_volume"], round(sh / r["leg_volume"], 4) if r["leg_volume"] else ""])
# ---------- per publication
res = {}
for pub in PUBS:
    h = head[pub]
    us = [x for x in side_res if x["pub"] == pub and x["status"].startswith("usable")]
    lags = [x["lag"] for x in us]
    unc = [x for x in us if x["lag"] != math.inf]
    ex = [x for x in side_res if x["pub"] == pub and not x["status"].startswith("usable")]
    medlag = med(lags) if lags else None
    medabs = med([abs(l) for l in lags]) if lags else None
    pool = sum(x["pool95"] for x in us); cell = sum(x["fill50"] for x in us)
    k1 = medabs is not None and medabs <= 2
    k2 = bool(us) and sum(1 for x in us if x["leaked"]) >= len(us) / 2
    computable = h["complete"] and h["A"] is not None and h["pre_priced"] is False and len(us) >= 3
    pass_ = computable and medlag >= 10 and cell >= 50
    res[pub] = dict(headline=h, usable=len(us), censored=len(us) - len(unc), excluded=[(x["event_id"], x["status"]) for x in ex], median_lag=medlag,
                    median_lag_uncensored=med([x["lag"] for x in unc]) if unc else None, median_abs_lag=medabs, pool95=pool, cell50=cell,
                    leaked_n=sum(1 for x in us if x["leaked"]), K1=k1, K2=k2, computable=computable, PASS=pass_,
                    pool95_narrow=sum(x["pool95_narrow"] for x in us), pool99=sum(x["pool99"] for x in us), pool95_after=sum(x["pool95_after"] for x in us), pool95_any=sum(x["pool95_any"] for x in us), n_win_rows=sum(x["n_win_rows"] for x in us))
# verdict
inc = [p for p in PUBS if not res[p]["computable"]]
kills = [p for p in PUBS if res[p]["computable"] and (res[p]["K1"] or res[p]["K2"])]
kill_any = [p for p in PUBS if res[p]["usable"] and (res[p]["K1"] or res[p]["K2"])]
if inc: verdict = "INCONCLUSIVE"; why = f"not computable in {inc}"
elif len(kills) >= 2: verdict = "KILL"; why = f"K1 or K2 in {kills}"
elif all(res[p]["PASS"] for p in PUBS): verdict = "CANDIDATE"; why = "pass in all three"
else: verdict = "INCONCLUSIVE"; why = "neither kill nor pass"
sens = {}
def verdict_for(comp):
    ki = [p for p in PUBS if comp[p] and (res[p]["K1"] or res[p]["K2"])]
    if [p for p in PUBS if not comp[p]]: return "INCONCLUSIVE (uncomputable " + str([p for p in PUBS if not comp[p]]) + ")", ki
    if len(ki) >= 2: return "KILL", ki
    if all(res[p]["PASS_if_computable"] for p in PUBS): return "CANDIDATE", ki
    return "INCONCLUSIVE (no kill, no pass)", ki
for p in PUBS:
    res[p]["PASS_if_computable"] = res[p]["median_lag"] is not None and res[p]["median_lag"] >= 10 and res[p]["cell50"] >= 50
sens["amended_completeness"] = verdict_for({p: (head[p]["complete_amended"] and head[p]["A"] is not None and head[p]["pre_priced"] is False and res[p]["usable"] >= 3) for p in PUBS})
sens["ignore_pre_priced_flag_and_truncation"] = verdict_for({p: (head[p]["A"] is not None and res[p]["usable"] >= 3) for p in PUBS})
# shares and halves over all usable side events
us_all = [x for x in side_res if x["status"].startswith("usable")]
tot = sum(x["pool95"] for x in us_all)
srt = sorted((x["pool95"] for x in us_all), reverse=True)
shares = {k: (sum(srt[:k]) / tot if tot else None) for k in (1, 3, 10)}
order = sorted(us_all, key=lambda x: (x["t_inf"] if x["t_inf"] is not None else head[x["pub"]]["A"] or 0))
half = len(order) // 2
halves = {}
for name, grp in (("first", order[:half]), ("second", order[half:])):
    halves[name] = dict(n=len(grp), median_lag=med([x["lag"] for x in grp]) if grp else None, pool95=sum(x["pool95"] for x in grp), cell50=sum(x["fill50"] for x in grp),
                        )
out = dict(verdict=verdict, why=why, res={p: {k: v for k, v in res[p].items()} for p in PUBS}, shares=shares, halves=halves, sens=sens, total_pool95=tot, kill_publications=kill_any)
json.dump(out, open(f"{D}/analysis.json", "w"), indent=1, default=str)
with open("out/side_events.csv", "w", newline="") as f:
    cols = ["pub", "event_id", "title", "winner", "status", "tape_status", "rows", "rows_in_SE", "oldest", "t_inf", "lag", "p_pre", "p_pre_age", "leaked", "y_first_after_A", "pool95", "fill50", "pool95_narrow", "pool99", "pool95_after", "pool95_any", "n_win_rows"]
    w = csv.writer(f); w.writerow(cols)
    for x in side_res:
        w.writerow([("inf" if (c == "lag" and x[c] == math.inf) else (iso(x[c]) if c == "t_inf" and x[c] else (round(x[c], 2) if isinstance(x[c], float) else x[c]))) for c in cols])
with open("out/publications.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["pub", "headline_winner", "C_utc", "S_utc", "A_utc", "pre_priced", "tape_complete", "tape_status", "rows", "oldest_utc", "max_gap_s", "usable_side", "censored", "median_lag_s", "median_lag_uncensored_s", "median_abs_lag_s", "pool95_usd", "cell50_usd", "leaked_n", "K1", "K2", "PASS", "pool95_narrow_usd", "pool99_usd", "pool95_after_usd", "pool95_any_usd", "rows_in_A5_A35", "headline_shares_vs_gamma", "complete_amended"])
    for p in PUBS:
        h, v = head[p], res[p]
        w.writerow([p, h["winner"], iso(h["C"]), iso(h["S"]), iso(h["A"]), h["pre_priced"], h["complete"], h["status"], h["rows"], iso(h["oldest"]), h["max_gap_s"], v["usable"], v["censored"], v["median_lag"], v["median_lag_uncensored"], v["median_abs_lag"], round(v["pool95"], 2), round(v["cell50"], 2), v["leaked_n"], v["K1"], v["K2"], v["PASS"], round(v["pool95_narrow"], 2), round(v["pool99"], 2), round(v["pool95_after"], 2), round(v["pool95_any"], 2), v["n_win_rows"], round(h["shares_sum"]/h["gamma_vol_shares"],4) if h["gamma_vol_shares"] else None, h["complete_amended"]])
print(json.dumps({k: out[k] for k in ("verdict", "why", "sens", "shares", "halves", "total_pool95", "kill_publications")}, indent=1, default=str))
for p in PUBS:
    print(p, json.dumps({k: v for k, v in res[p].items() if k != "headline"}, default=str)); print("   head", json.dumps(head[p], default=str))
for x in side_res: print(x["pub"][:6], x["event_id"], x["status"], "lag", x["lag"], "p_pre", x["p_pre"], "pool95", round(x["pool95"], 1), "fill50", round(x["fill50"], 1), "y1", x["y_first_after_A"])
