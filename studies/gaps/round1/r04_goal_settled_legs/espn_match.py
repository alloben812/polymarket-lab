"""ESPN cross-check (RND1-04 'Also reported'): share of guard-passing events matched to an ESPN goal that settles the line within 5 minutes of t_b.
usage: python3 -I espn_match.py <data_dir> <out_dir>"""
import sys, json, re
import numpy as np, pandas as pd
D, OUT = sys.argv[1:3]
ev = pd.read_parquet(f"{D}/events_work/events.parquet"); G = ev[ev.guard].copy()
E = json.load(open(f"{D}/espn_goals.json"))
rows = []
for r in G.itertuples():
    rec = E.get(r.event)
    if rec is None:
        continue
    row = {"slug": r.slug, "ltype": r.ltype, "left_open": r.left_open, "t_b_s": r.t_b_ms / 1000.0, "result0": r.result0, "match_status": rec["status"]}
    if rec["status"] != "ok":
        row["reason"] = rec["status"]; rows.append(row); continue
    g = rec["goals"]; hid = rec["espn"]["home_id"]
    m = re.search(r"-total-(\d+)pt5$", r.slug); m2 = re.search(r"-team-total-(home|away)-(\d+)pt5$", r.slug)
    if r.ltype == "total" and m:
        f = lambda a: a[0] + a[1] >= int(m.group(1)) + 1
    elif r.ltype == "team_total" and m2:
        i = 0 if m2.group(1) == "home" else 1
        f = lambda a, i=i: a[i] >= int(m2.group(2)) + 1
    elif r.ltype == "btts":
        f = lambda a: a[0] >= 1 and a[1] >= 1
    else:
        row["reason"] = "line not parsed"; rows.append(row); continue
    fin = rec["final_from_goals"]
    row["espn_final"] = f"{fin[0]}-{fin[1]}"; row["espn_line_true_at_end"] = bool(f(fin))
    k = next((j for j, x in enumerate(g) if f(x["after"])), None)
    if k is None:
        row["reason"] = "no ESPN goal settles the line"; row["settled_goal_s"] = np.nan
    else:
        row["settled_goal_s"] = g[k]["t"]; row["offset_s"] = row["t_b_s"] - g[k]["t"]
        row["matched_5min"] = abs(row["offset_s"]) <= 300
        row["reason"] = "matched" if row["matched_5min"] else "settling goal more than 5 min from t_b"
    rows.append(row)
d = pd.DataFrame(rows)
d.to_csv(f"{OUT}/espn_crosscheck.csv", index=False)
ok = d[d.match_status == "ok"]
print("guard-passing events in the 40 ESPN-queried matches:", len(d), " with an ESPN game:", len(ok), " matches ok:", sum(1 for v in E.values() if v["status"] == "ok"), "of", len(E))
mt = ok[ok.get("matched_5min", False) == True] if "matched_5min" in ok else ok.iloc[0:0]
print("matched to a settling ESPN goal within 5 min:", len(mt), "share of events with an ESPN game", round(len(mt) / max(len(ok), 1), 4))
print(d.reason.value_counts().to_dict())
print("offset t_b - goal wallclock (s), matched+other with goal:", ok.offset_s.describe().round(1).to_dict())
print(ok[ok.reason != "matched"][["slug", "ltype", "left_open", "espn_final", "espn_line_true_at_end", "result0", "offset_s", "reason"]].to_string(index=False))
json.dump({"n_events_in_espn_matches": int(len(d)), "n_with_espn_game": int(len(ok)), "n_matched": int(len(mt)), "share_matched": float(len(mt) / max(len(ok), 1)), "reasons": d.reason.value_counts().to_dict()}, open(f"{OUT}/espn_summary.json", "w"))
