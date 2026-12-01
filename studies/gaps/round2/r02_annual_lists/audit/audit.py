"""RND2-02 independent audit: recompute every deciding number from the executor's downloaded inputs.
Own code; nothing imported from the executor's scripts. Run: python3 -I audit.py (from any folder)."""
import json, gzip, os, statistics, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", "data", "r02_annual_lists"))
H = 3600
INF = float("inf")


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def parse_ct(s):
    s = s.replace("+00", "+00:00") if s.endswith("+00") else s
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


legs = json.load(open(os.path.join(D, "events_legs.json")))
union = json.load(open(os.path.join(D, "search_union.json")))
ev_by_id = {str(e["id"]): e for e in union}

# --- C from the raw gamma event objects (not from the executor's C_by_pub.json)
C = {}
for L in legs:
    if L["role"] == "headline":
        e = ev_by_id[L["event_id"]]
        cts = [parse_ct(m["closedTime"]) for m in e["markets"] if m.get("closedTime")]
        C[L["pub"]] = min(cts)
C_exec = json.load(open(os.path.join(D, "C_by_pub.json")))
print("C own vs executor:", {p: (iso(C[p]), C[p] == C_exec[p]) for p in C})

# --- winner check from raw gamma outcomePrices
for L in legs:
    if L["role"] not in ("headline", "side"):
        continue
    e = ev_by_id[L["event_id"]]
    m = [m for m in e["markets"] if m["conditionId"] == L["condition"]][0]
    op = json.loads(m["outcomePrices"]); oc = json.loads(m["outcomes"])
    win = [oc[i] for i, v in enumerate(op) if float(v) == 1.0]
    ok = win == [L["winner_outcome"]]
    # in a ladder, exactly one leg should have Yes=1
    if len(e["markets"]) > 1:
        ny = sum(1 for mm in e["markets"] if json.loads(mm["outcomePrices"])[0] in ("1", 1))
    else:
        ny = None
    if not ok or (ny not in (None, 1)):
        print("WINNER CHECK", L["pub"], L["event_id"], L["winner_leg"], win, ny)


def tape(cond):
    t = json.load(gzip.open(os.path.join(D, f"tape_{cond}.json.gz")))
    rows = sorted(t["rows"], key=lambda r: r[0])  # stable: equal timestamps keep file order reversed? keep simple
    return t, rows


def y_of(r, wo):
    return r[4] if r[2] == wo else 1.0 - r[4]


def buyable(r, wo):
    return (r[2] == wo and r[3] == "BUY") or (r[2] != wo and r[3] == "SELL")


res = {}
side_rows = []
for pub in C:
    c = C[pub]; S = c - 48 * H; E = c + 6 * H
    hl = [L for L in legs if L["pub"] == pub and L["role"] == "headline"][0]
    t, rows = tape(hl["condition"])
    wo = hl["winner_outcome"]
    before = [r for r in rows if r[0] < S]
    inwin = [r for r in rows if S <= r[0] <= c + H]
    pre_last = y_of(before[-1], wo) if before else None
    first_in = y_of(inwin[0], wo) if inwin else None
    preprice = (pre_last is not None and pre_last >= 0.90) or (pre_last is None and first_in is not None and first_in >= 0.90)
    A = next((r[0] for r in inwin if y_of(r, wo) >= 0.90), None)
    oldest = rows[0][0]
    start = int(dt.datetime.fromisoformat(hl["leg_start"].replace("Z", "+00:00")).timestamp())
    complete_proxy = (t["status"] != "error") and (oldest <= S or abs(oldest - start) <= 6 * H)
    shares = sum(r[5] for r in rows)
    ratio = shares / hl["leg_volume"] if hl["leg_volume"] else None
    ins = [r[0] for r in rows if S <= r[0] <= c]
    gap = max(b - a for a, b in zip(ins, ins[1:])) if len(ins) > 1 else None
    pr = dict(C=iso(c), S=iso(S), A=iso(A) if A else None, A_ts=A, pre_last=pre_last, first_in=first_in, preprice=preprice,
              oldest=iso(oldest), status=t["status"], complete_proxy=complete_proxy, shares=round(shares, 2),
              vol=hl["leg_volume"], ratio=ratio, maxgap=gap)
    sides = []
    for L in [L for L in legs if L["pub"] == pub and L["role"] == "side"]:
        st, srows = tape(L["condition"])
        swo = L["winner_outcome"]
        w = [r for r in srows if S <= r[0] <= E]
        rec = dict(event=L["event_id"], leg=L["winner_leg"][:28])
        if not w:
            rec["status"] = "no tape"; sides.append(rec); continue
        so = srows[0][0]
        sstart = int(dt.datetime.fromisoformat(L["leg_start"].replace("Z", "+00:00")).timestamp())
        scomp = so <= S or abs(so - sstart) <= 6 * H
        rec["side_complete"] = scomp
        rec["side_ratio"] = round(sum(r[5] for r in srows) / L["leg_volume"], 4) if L["leg_volume"] else None
        rec["side_status"] = st["status"]
        if not scomp:
            rec["status"] = "truncated"
        else:
            rec["status"] = "usable"
        tinf = next((r[0] for r in w if y_of(r, swo) >= 0.90), None)
        rec["lag"] = (tinf - A) if tinf is not None else INF
        rec["tinf"] = tinf
        pb = [r for r in srows if r[0] < A]
        rec["p_pre"] = round(y_of(pb[-1], swo), 4) if pb and A - pb[-1][0] <= 24 * H else None
        rec["p_pre_age_s"] = (A - pb[-1][0]) if pb else None
        el = [r for r in srows if A + 5 <= r[0] <= A + 35 and buyable(r, swo) and y_of(r, swo) <= 0.95 + 1e-12]
        pool = sum(y_of(r, swo) * r[5] for r in el)
        rec["pool"] = round(pool, 4); rec["fill50"] = round(min(50.0, pool), 4)
        rec["n_win_rows_any"] = sum(1 for r in srows if A + 5 <= r[0] <= A + 35)
        el2 = [r for r in srows if A + 35 < r[0] <= E and buyable(r, swo) and y_of(r, swo) <= 0.95 + 1e-12]
        rec["pool_after"] = round(sum(y_of(r, swo) * r[5] for r in el2), 2)
        elw = [r for r in el if r[2] == swo and r[3] == "BUY"]
        rec["pool_winner_buy_only"] = round(sum(y_of(r, swo) * r[5] for r in elw), 4)
        sides.append(rec)
        if rec["status"] == "usable":
            side_rows.append((pub, rec))
    us = [s for s in sides if s["status"] == "usable"]
    lags = [s["lag"] for s in us]
    med = statistics.median(lags) if lags else None
    medabs = statistics.median([abs(x) for x in lags]) if lags else None
    pool = sum(s["pool"] for s in us); cell = sum(s["fill50"] for s in us)
    nleak = sum(1 for s in us if s["p_pre"] is not None and s["p_pre"] >= 0.95)
    pr.update(n_usable=len(us), med_lag=med, med_abs=medabs, pool=round(pool, 2), cell=round(cell, 2),
              pool_after=round(sum(s["pool_after"] for s in us), 2), n_leak=nleak,
              K1=medabs is not None and medabs <= 2, K2=len(us) > 0 and nleak >= len(us) / 2,
              PASS=med is not None and med >= 10 and cell >= 50, sides=sides)
    res[pub] = pr

for p, r in res.items():
    print("\n==", p)
    for k, v in r.items():
        if k != "sides":
            print(f"  {k}: {v}")
    for s in r["sides"]:
        print("   ", s)

# verdict readings
def verdict(res, lift_proxy=False, ignore_preprice=False):
    unc = []
    for p, r in res.items():
        comp = r["complete_proxy"] or (lift_proxy and r["status"] == "exhausted" and r["ratio"] and abs(r["ratio"] - 1) <= 0.005)
        if not comp: unc.append(p + ": headline tape truncated (proxy)")
        if r["preprice"] and not ignore_preprice: unc.append(p + ": headline pre-priced")
        if r["A_ts"] is None: unc.append(p + ": no A")
        if r["n_usable"] < 3: unc.append(p + ": <3 usable")
    k = sum(1 for r in res.values() if r["K1"] or r["K2"])
    ps = all(r["PASS"] for r in res.values())
    if unc: return "INCONCLUSIVE", unc, k, ps
    if k >= 2: return "KILL", unc, k, ps
    if ps: return "CANDIDATE", unc, k, ps
    return "INCONCLUSIVE (neither)", unc, k, ps

print()
print("frozen:", verdict(res))
print("lift proxy:", verdict(res, lift_proxy=True))
print("ignore both:", verdict(res, lift_proxy=True, ignore_preprice=True))

# halves and concentration
side_rows.sort(key=lambda x: (x[1]["tinf"] if x[1]["tinf"] is not None else res[x[0]]["A_ts"]))
n = len(side_rows); h = n // 2
for name, part in (("first", side_rows[:h]), ("second", side_rows[h:])):
    print(name, len(part), "median lag", statistics.median([x[1]["lag"] for x in part]),
          "pool", round(sum(x[1]["pool"] for x in part), 2), "cell", round(sum(x[1]["fill50"] for x in part), 2))
pools = sorted((x[1]["pool"] for x in side_rows), reverse=True)
tot = sum(pools)
print("top1/3/10 share", [round(sum(pools[:k]) / tot, 4) if tot else None for k in (1, 3, 10)])
json.dump(res, open(os.path.join(HERE, "audit_numbers.json"), "w"), indent=1, default=str)
