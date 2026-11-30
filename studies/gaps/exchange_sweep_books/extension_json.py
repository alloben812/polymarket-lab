"""Build out/extension.json from the extension's analyze output and add the extension, cross-check and verdict blocks to
out/summary.json (analyze.py writes neither). Same fields as the version of 2026-11-30 15:15 UTC.

usage: python3 -I extension_json.py <ext analyze out dir> <study out dir>
"""
import json, sys

ext, out = sys.argv[1], sys.argv[2]
F = json.load(open(f"{ext}/families.json")); S = json.load(open(f"{ext}/summary.json"))
KEYS = ["family", "markets", "markets_traded", "events", "confirmed", "reverted", "noref", "events_per_week", "clusters_confirmed",
        "stale_profit_standing_per_week", "share_gone_1s", "share_gone_2s", "ub_per_week", "rt_per_week", "exploratory_ref60"]
fams = []
for f in F:
    r = {k: f.get(k) for k in KEYS}
    # all extension hours fall in the protocol's "early" part (dates before 25 Nov)
    r["rt_50usd_5s"] = (f.get("parts", {}).get("early") or {}).get("rt", {}).get("50usd_5s")
    fams.append(r)
label = "EXTENSION: small categories (all but sports*, crypto*, weather), 2026-11-02..06, 120 hours; not pooled with the main table"
json.dump({"label": label, "summary": S, "families": fams}, open(f"{out}/extension.json", "w"), indent=1)

M = json.load(open(f"{out}/summary.json"))
byf = {f["family"]: f for f in fams}
M["extension"] = {"file": "out/extension.json", "hours": S["hours_processed"], "days": "2026-11-02..06",
                  "categories": "all except sports*, crypto*, weather", "events": S["events"],
                  "rt_50usd_5s_per_week": S.get("rt_per_week_all", {}).get("50usd_5s"),
                  "esports_dota2_rt_50usd_5s_per_week": (byf.get("esports_dota2", {}).get("rt_50usd_5s") or {}).get("per_week"),
                  "elections_other_rt_50usd_5s_per_week": (byf.get("elections_other", {}).get("rt_50usd_5s") or {}).get("per_week"),
                  "stale_profit_per_week_all": S.get("stale_profit_per_week_all"), "ub_per_week_all": S.get("ub_per_week_all"),
                  "exploratory_ref60_ub50_per_week_all": S.get("exploratory_ref60_ub50_per_week_all")}
try:
    C = json.load(open(f"{out}/crosscheck.json"))
    M["crosscheck"] = {"n_compared": C.get("n_compared"), "within_5pct": C.get("within_5pct"), "median_ratio": C.get("median_usd_ratio"),
                       "no_overlap": len(C.get("markets", [])) - (C.get("n_compared") or 0)}
except Exception as ex:
    M["crosscheck"] = {"error": repr(ex)}
ns, nt = len(M["families_slow"]), M["families_tradable"]
M["verdict"] = (f"no slow stale money for a slow follower; protocol slow flag fires in {ns} families (hindsight-driven), "
                f"tradable flag only {', '.join(nt) or 'none'} late part, not confirmed (early ~0, extension negative)")
M["correction"] = "2026-11-30: event tables re-written with an explicit schema and the affected hour files re-run; see CORRECTION.md"
json.dump(M, open(f"{out}/summary.json", "w"), indent=1)
print(json.dumps(M["extension"])[:600]); print(M["verdict"])
