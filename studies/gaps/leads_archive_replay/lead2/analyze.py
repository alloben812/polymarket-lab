"""Lead 2 analysis exactly as protocol.md says: decisions -> tickets in t_d order -> verdict sample, checkpoint, pass
conditions, decision; reported tables. usage: python3 -I analyze.py <data_dir> <study_dir>
Writes <study_dir>/out/{summary.json,tickets.csv,tables.md,markets.csv} and <data_dir>/decisions_all.csv."""
import sys, os, json, csv, math, collections, datetime as dt
sys.path.insert(0, "/home/user/polymarket-lab")
from pmlab.stats import ratio_cluster

D, S = sys.argv[1], sys.argv[2]
OUT = f"{S}/out"
os.makedirs(OUT, exist_ok=True)
M = json.load(open(f"{D}/meta/markets.json"))
MB = {m["cid"]: m for m in M}
A0 = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc)
DISC = (dt.datetime(2026, 8, 1, tzinfo=dt.timezone.utc).timestamp(), dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc).timestamp())
for m in M:
    m["wa"] = int(m["start"] * 1000) - 6 * 3600 * 1000
    m["wb"] = int(m["start"] * 1000) - 300 * 1000
hours_planned = sorted({h for m in M for h in range(m["wa"] // 3600000, m["wb"] // 3600000 + 1)})
HR = {}
for line in open(f"{D}/hours.jsonl"):
    x = json.loads(line)
    HR[x["hour"]] = x
proc = {h for h, x in HR.items() if not x.get("failed")}
failed = sorted(h for h, x in HR.items() if x.get("failed"))
skipped = sorted(h for h, x in HR.items() if x.get("skipped"))
tagf = lambda h: dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H")

# per market and grid: walk the processed hours in order
dec = {g: {} for g in ("0", "30")}
seen = collections.defaultdict(dict)
match_rows = []
for h in sorted(HR):
    x = HR[h]
    for r in x.get("markets", []):
        cid = r["cid"]
        for g, res in r["grids"].items():
            if cid in dec[g]:
                continue
            sm = seen[cid].setdefault(g, {"first_ask": None, "polls": 0, "hours": 0, "last_ask": None})
            sm["hours"] += 1
            sm["polls"] += res.get("polls", 0) or 0
            if sm["first_ask"] is None and res.get("first_ask") is not None:
                sm["first_ask"] = res["first_ask"]
            if res.get("last_ask") is not None:
                sm["last_ask"] = res["last_ask"]
            st = res.get("status")
            if st in ("filled", "missed", "below_min", "resolved_before"):
                d = dict(res); d["hour"] = h; d["canon"] = r["canon"]; d["nrows_hour"] = sum(r["nrows"].values())
                dec[g][cid] = d


def market_complete(m):
    hs = range(m["wa"] // 3600000, m["wb"] // 3600000 + 1)
    return all(h in proc for h in hs), all(h in HR for h in hs)


def outcome(m):
    op = m.get("op")
    if op == ["0", "1"]:
        return 1.0  # No won
    if op == ["1", "0"]:
        return 0.0
    return None


def fee_at(levels, rate):
    return sum(rate * p * (1 - p) * z for p, z in levels)


rows = {}
for g in ("0", "30"):
    R = []
    for m in M:
        cid = m["cid"]
        comp, touched = market_complete(m)
        d = dec[g].get(cid)
        sm = seen[cid].get(g, {})
        row = dict(grid=g, cid=cid, question=m["q"], event=m["event"], event_id=m["event_id"], type=m["ty"],
                   start=dt.datetime.fromtimestamp(m["start"], dt.timezone.utc).isoformat()[:16],
                   weekday=dt.datetime.fromtimestamp(m["start"], dt.timezone.utc).weekday() < 5,
                   start_after_first_close=m["start_after_first_close"], gamma_fee=m["fee_rate"], fee_type=m["fee_type"],
                   no_won=outcome(m), first_ask=sm.get("first_ask"), polls=sm.get("polls", 0))
        if d and d["status"] != "resolved_before":
            td = d["hour"] * 3600000 + d["q"]
            row.update(status=d["status"], t_d=td, poll_time=dt.datetime.fromtimestamp(td / 1000, dt.timezone.utc).isoformat()[:19],
                       ask_trigger=d["ask"], ask_size=d.get("ask_size"), shares=round(d["shares"], 4),
                       avg=(round(d["avg"], 5) if d.get("avg") else None), fee=round(d["fee"], 5), cost=round(d["cost"], 5),
                       fill_ask=d.get("fill_ask"), match=d.get("match"), canon=d["canon"], rep_bk=d.get("rep_bk"),
                       rec_bk=d.get("rec_bk"), rep_bb=d.get("rep_bb"), rec_bb=d.get("rec_bb"),
                       rec_src=d.get("rec_src") or ("start_state" if d["nrows_hour"] == 0 else "row(proxy)"),
                       mins_before_start=round((m["start"] * 1000 - td) / 60000, 1), nrows_hour=d["nrows_hour"],
                       levels=json.dumps(d.get("levels")), fill_no_asks=json.dumps(d.get("fill_no_asks")))
            if d["status"] == "filled" and row["no_won"] is not None:
                row["result"] = round(d["shares"] * row["no_won"] - d["cost"], 5)
                gr = m["fee_rate"] if m["fee_rate"] is not None else 0.01
                row["result_gamma_fee"] = round(d["shares"] * row["no_won"] - d["notional"] - fee_at(d["levels"], gr), 5)
            if d["status"] == "missed" and row["no_won"] is not None:
                sh = 10.0 / 0.95
                row["result_assumed_limit"] = round(sh * row["no_won"] - 10.0 - 0.01 * 0.95 * 0.05 * sh, 5)
        elif d:
            row.update(status="resolved_before", t_d=d["hour"] * 3600000 + d["q"])
        elif comp:
            row.update(status="not_by_price" if sm.get("first_ask") is not None else "no_book")
        else:
            row.update(status="not_processed" if not touched else "incomplete_hours")
        R.append(row)
    rows[g] = R

R0 = rows["0"]
dec_rows = sorted([r for r in R0 if r["status"] in ("filled", "missed", "below_min")], key=lambda r: r["t_d"])
filled = [r for r in dec_rows if r["status"] == "filled"]
no_res = [r for r in filled if r["no_won"] is None]
fk = [r for r in filled if r["no_won"] is not None]


def summ(T):
    by = collections.defaultdict(lambda: [0.0, 0])
    for r in T:
        by[r["event_id"]][0] += r["result"]; by[r["event_id"]][1] += 1
    num = [v[0] for v in by.values()]; den = [v[1] for v in by.values()]
    est, se, t = ratio_cluster(num, den) if T else (float("nan"),) * 3
    days = {r["poll_time"][:10] for r in T}
    return dict(n=len(T), clusters=len(by), total=round(sum(r["result"] for r in T), 2), mean=round(est, 4) if T else None,
                se=round(se, 4) if T and se == se else None, lower90=round(est - 1.2816 * se, 4) if T and se == se else None,
                t=round(t, 3) if T and t == t else None, losing=sum(1 for r in T if r["result"] < 0),
                win_share=round(sum(1 for r in T if r["no_won"] == 1) / len(T), 4) if T else None,
                mean_entry=round(sum(r["avg"] for r in T) / len(T), 4) if T else None,
                mean_trigger=round(sum(r["ask_trigger"] for r in T) / len(T), 4) if T else None,
                ticket_days=len(days),
                cal_days=((max(dt.date.fromisoformat(r["poll_time"][:10]) for r in T) - A0.date()).days + 1) if T else 0)


def cal_days(r):
    return (dt.date.fromisoformat(r["poll_time"][:10]) - A0.date()).days + 1


# verdict sample in t_d order
cp = None; vol_idx = None
ev = set()
for i, r in enumerate(fk):
    ev.add(r["event_id"])
    if i + 1 == 210 and cp is None:
        s = summ(fk[:210]); cp = dict(at_ticket=210, t_d=r["poll_time"], mean=s["mean"], fired=s["mean"] <= 0)
    if vol_idx is None and i + 1 >= 420 and len(ev) >= 100 and cal_days(r) >= 42:
        vol_idx = i
first60 = [r for r in fk if cal_days(r) <= 60]
pause = dict(tickets_first_60_days=len(first60), threshold=150, fired=len(first60) < 150)
procd_last = max(proc) if proc else None
arch_days_proc = None
if cp and cp["fired"]:
    decision = "ARCHIVE-FAIL"; reason = "checkpoint at 210 tickets: mean <= 0"; VS = fk[:210]
elif vol_idx is not None:
    VS = fk[:vol_idx + 1]
    s = summ(VS)
    p1 = s["mean"] >= 0.344; p2 = s["lower90"] is not None and s["lower90"] > 0
    decision = "ARCHIVE-PASS" if (p1 and p2) else "ARCHIVE-FAIL"
    reason = f"volume reached at ticket {vol_idx + 1}; mean>=0.344 {p1}; lower90>0 {p2}"
else:
    VS = fk
    decision = "INCONCLUSIVE"; reason = "volume not reached in the processed part and no stop fired"
vs = summ(VS)
allp = summ(fk)
# replay match
mt_all = [r for r in dec_rows if r.get("match") is not None]
rate = lambda L: (sum(1 for r in L if r["match"]) / len(L)) if L else float("nan")
match_rate_all = rate(mt_all)
mt = [r for r in mt_all if r["rec_src"].startswith("row")]
match_rate = rate(mt)
mt_rows = mt
match_rate_rows = match_rate


def side_ok(r):
    a, b = (r["rep_bb"], r["rec_bb"]) if r["canon"] == "yes" else (r["rep_bk"], r["rec_bk"])
    return a is not None and b is not None and abs(a - b) < 1e-6


match_no_ask_rows = (sum(1 for r in mt if side_ok(r)) / len(mt)) if mt else float("nan")
match_no_ask_all = (sum(1 for r in mt_all if side_ok(r)) / len(mt_all)) if mt_all else float("nan")
gate = match_rate >= 0.97
if not gate and decision != "INCONCLUSIVE":
    reason += f"; replay gate failed ({match_rate:.3f}) -> INCONCLUSIVE"; decision = "INCONCLUSIVE"

st0 = collections.Counter(r["status"] for r in R0)
st30 = collections.Counter(r["status"] for r in rows["30"])
f30 = sorted([r for r in rows["30"] if r["status"] == "filled" and r["no_won"] is not None], key=lambda r: r["t_d"])
missed = [r for r in dec_rows if r["status"] == "missed" and r.get("result_assumed_limit") is not None]


def tab(T, keyf, name):
    g = collections.defaultdict(list)
    for r in T:
        g[keyf(r)].append(r)
    out = [f"\n### {name}\n", "| group | tickets | events | total USD | mean USD | se | lower90 | losing | mean entry |", "|---|---|---|---|---|---|---|---|---|"]
    for k in sorted(g):
        s = summ(g[k])
        out.append(f"| {k} | {s['n']} | {s['clusters']} | {s['total']} | {s['mean']} | {s['se']} | {s['lower90']} | {s['losing']} | {s['mean_entry']} |")
    return "\n".join(out)


def disc(r):
    st = MB[r["cid"]]["start"]
    return "before" if st < DISC[0] else ("inside" if st < DISC[1] else "after")


def pb(r):
    a = r["ask_trigger"]
    return "0.50-0.70" if a < 0.70 else ("0.70-0.85" if a < 0.85 else "0.85-0.95")


T = []
T.append("# Lead 2 tables (generated by analyze.py)\n")
for nm, sample in (("verdict sample", VS), ("all processed filled tickets", fk)):
    T.append(f"\n## {nm}")
    T.append(tab(sample, lambda r: r["poll_time"][:7], "by month (poll time)"))
    T.append(tab(sample, lambda r: "weekday" if r["weekday"] else "weekend", "event start weekday / weekend (UTC)"))
    T.append(tab(sample, disc, "discovery period of the lead (event start 2026-08-01..2026-11-27)"))
    T.append(tab(sample, pb, "price at trigger (for information, rules file)"))
    T.append(tab(sample, lambda r: "startTime after first close" if r["start_after_first_close"] else "normal", "events with startTime after the close of their first market (flag, stay in)"))
    T.append(tab(sample, lambda r: r["type"], "event type"))
    T.append(tab(sample, lambda r: str(r["gamma_fee"]), "gamma fee rate of the market"))
T.append(tab(f30, lambda r: "all", "grid shifted by 30 s (for information), all processed"))
open(f"{OUT}/tables.md", "w").write("\n".join(T) + "\n")

# event concentration
byev = collections.defaultdict(float)
for r in VS:
    byev[r["event"]] += r["result"]
top_ev = sorted(byev.items(), key=lambda kv: -abs(kv[1]))[:5]
best3 = sorted(byev, key=lambda e: -byev[e])[:3]
vs_wo3 = summ([r for r in VS if r["event"] not in best3]) if VS else None
# fill rate by outcome
fr = {}
for o in (0.0, 1.0):
    dd = [r for r in dec_rows if r["no_won"] == o]
    fr["no_won" if o else "yes_won"] = dict(decisions=len(dd), filled=sum(1 for r in dd if r["status"] == "filled"))

summary = dict(
    lead=2, decision=decision, reason=reason,
    hours_planned=len(hours_planned), hours_processed=len(proc), hours_skipped_no_active_market=len(skipped),
    hours_failed=[tagf(h) for h in failed], last_processed_hour=tagf(max(HR)) if HR else None,
    markets=len(M), events=len({m["event_id"] for m in M}),
    status_counts_grid0=dict(st0), status_counts_grid30=dict(st30),
    filled_without_01_outcome=[(r["cid"], r["question"]) for r in no_res],
    markets_without_01_outcome=sum(1 for m in M if outcome(m) is None),
    replay_match_rate=round(match_rate, 4), replay_match_rate_markets_with_rows=round(match_rate_rows, 4),
    replay_checked=len(mt), replay_gate_pass=gate, replay_match_rate_all_decisions=round(match_rate_all, 4),
    replay_checked_all=len(mt_all), replay_match_no_ask_side_rows=round(match_no_ask_rows, 4),
    replay_match_no_ask_side_all=round(match_no_ask_all, 4),
    replay_ref_sources=dict(collections.Counter(r["rec_src"] for r in mt_all)),
    checkpoint_210=cp, pause_rule_60_days=pause,
    volume_conditions=dict(filled=vs["n"], filled_need=420, events=vs["clusters"], events_need=100,
                           calendar_days=(cal_days(VS[-1]) if VS else 0), days_need=42, reached=vol_idx is not None),
    pass_conditions=dict(mean=vs["mean"], mean_need=0.344, mean_ok=(vs["mean"] or -9) >= 0.344,
                         lower90=vs["lower90"], lower90_ok=(vs["lower90"] or -9) > 0),
    verdict_sample=vs, whole_archive=allp,
    verdict_sample_without_best3_events=vs_wo3, top_events_by_abs_result=top_ev,
    tickets_per_day=round(len(fk) / max(1, (cal_days(fk[-1]) if fk else 1)), 3),
    fill_rate=round(len(filled) / len(dec_rows), 4) if dec_rows else None,
    decisions=len(dec_rows), missed=st0.get("missed", 0), below_min=st0.get("below_min", 0),
    missed_assumed_fill_at_limit=dict(n=len(missed), total=round(sum(r["result_assumed_limit"] for r in missed), 2)),
    fill_rate_by_outcome=fr,
    grid30=summ(f30), grid30_status=dict(st30),
    gamma_fee_variant=dict(n=len(fk), total=round(sum(r["result_gamma_fee"] for r in fk), 2),
                           mean=round(sum(r["result_gamma_fee"] for r in fk) / len(fk), 4) if fk else None),
    discovery_period="event start 2026-08-01..2026-11-27 (studies/gaps/mentions_model/protocol.md line 36; audit/timing.py run2 uses the same tapes)",
)
json.dump(summary, open(f"{OUT}/summary.json", "w"), indent=1, default=str)
cols = ["grid", "status", "poll_time", "t_d", "cid", "question", "event", "event_id", "type", "start", "weekday",
        "mins_before_start", "ask_trigger", "ask_size", "fill_ask", "shares", "avg", "fee", "cost", "no_won", "result",
        "result_gamma_fee", "result_assumed_limit", "match", "rec_src", "canon", "rep_bb", "rep_bk", "rec_bb", "rec_bk",
        "start_after_first_close", "gamma_fee", "fee_type", "first_ask", "polls", "nrows_hour", "levels", "fill_no_asks"]
with open(f"{D}/decisions_all.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
    for g in ("0", "30"):
        for r in sorted(rows[g], key=lambda r: (r.get("t_d") or 9e15)):
            w.writerow(r)
with open(f"{OUT}/tickets.csv", "w", newline="") as f:
    c2 = [c for c in cols if c not in ("levels", "fill_no_asks", "first_ask", "polls")]
    w = csv.DictWriter(f, fieldnames=c2, extrasaction="ignore"); w.writeheader()
    for r in dec_rows:
        w.writerow(r)
with open(f"{OUT}/losing.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["poll_time", "question", "event", "ask_trigger", "avg", "shares", "result", "mins_before_start", "weekday"], extrasaction="ignore")
    w.writeheader()
    for r in VS:
        if r["result"] < 0:
            w.writerow(r)
with open(f"{OUT}/markets.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["cid", "event", "type", "start", "question", "fee_type", "start_after_first_close"])
    for m in M:
        w.writerow([m["cid"], m["event"], m["ty"], dt.datetime.fromtimestamp(m["start"], dt.timezone.utc).isoformat()[:16], m["q"], m["fee_type"], m["start_after_first_close"]])
print(json.dumps({k: summary[k] for k in ("decision", "reason", "hours_processed", "status_counts_grid0", "replay_match_rate", "checkpoint_210", "verdict_sample", "whole_archive")}, indent=1, default=str))
