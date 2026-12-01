"""Step 2 (metadata only, no trade rows): publications, events, winner legs from the gamma search results saved by find_events.py."""
import json, csv, os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "data", "r02_annual_lists")
U = json.load(open(os.path.join(D, "search_union.json")))
by = {e["id"]: e for e in U}
PUBS = {
  "GOOGLE_YIS_2025": {"headline": "59297", "side": ["64121", "59787", "59790", "63198", "63206", "63211", "63212", "63532", "83915"],
                      "excluded": {"62580": "multi-winner (top 5 list)", "85772": "multi-winner (top 5 list)"}},
  "SPOTIFY_WRAPPED_2025": {"headline": "35754", "side": ["53297", "79034", "79112", "79118", "81652", "81653"], "excluded": {}},
  "TIME_POY_2025": {"headline": "28833", "side": ["32288", "53041", "101164"],
                    "excluded": {"98286": "shortlist: all legs No, not set by the cover", "101179": "resolved from the headline price, not from a release",
                                 "97387": "resolved from the headline price, not from a release"}},
}
def J(v):
    return json.loads(v) if isinstance(v, str) else v
out, rows = [], []
for pub, d in PUBS.items():
    for role, ids in (("headline", [d["headline"]]), ("side", d["side"])):
        for i in ids:
            e = by[i]
            wins = []
            for m in e["markets"]:
                op = [float(x) for x in J(m["outcomePrices"])]
                oc = J(m["outcomes"])
                if len(e["markets"]) > 1:
                    if op[0] > 0.99:  # ladder: the winner leg is the leg whose Yes settled at 1
                        wins.append((m, oc, 0))
                elif max(op) > 0.99:  # single binary market: the outcome that settled at 1
                    k = op.index(max(op))
                    wins.append((m, oc, k))
            assert len(wins) == 1, (i, len(wins))
            m, oc, k = wins[0]
            rows.append(dict(pub=pub, role=role, event_id=i, slug=e["slug"], title=e["title"], legs=len(e["markets"]),
                             winner_leg=m.get("groupItemTitle") or m["question"], winner_outcome=oc[k], winner_idx=k,
                             condition=m["conditionId"], leg_start=m.get("startDate"), leg_closed=m.get("closedTime"),
                             leg_volume=round(float(m.get("volumeNum") or 0)), fees_enabled=m.get("feesEnabled"), fee_type=m.get("feeType"),
                             event_volume=round(float(e.get("volume") or 0)), event_closed=e.get("closedTime")))
    for i, why in d["excluded"].items():
        e = by[i]
        rows.append(dict(pub=pub, role="EXCLUDED: " + why, event_id=i, slug=e["slug"], title=e["title"], legs=len(e["markets"])))
cols = ["pub", "role", "event_id", "title", "legs", "winner_leg", "winner_outcome", "winner_idx", "condition", "leg_start", "leg_closed", "leg_volume", "fees_enabled", "fee_type", "event_volume", "slug", "event_closed"]
with open("out/events_legs.csv", "w", newline="") as f:
    w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
json.dump(rows, open(os.path.join(D, "events_legs.json"), "w"), indent=1)
for r in rows:
    print(r["pub"], r["role"][:30], r["event_id"], r["title"][:50], "| legs", r["legs"], "| winner:", r.get("winner_leg"), r.get("winner_outcome"), "| leg_closed", r.get("leg_closed"), "| vol", r.get("leg_volume"))
