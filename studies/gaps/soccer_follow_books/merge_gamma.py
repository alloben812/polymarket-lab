"""markets.parquet = markets_base.parquet (same row order = market code) + gamma delay / fee / result.
usage: python3 -I merge_gamma.py <data_dir>
gamma_seen: the slug was asked from gamma already (an answer without the market counts as seen: then delay 1 s, fee from the listing).
"""
import sys, json, os
import pandas as pd, numpy as np
D = sys.argv[1]
G = pd.read_parquet(f"{D}/markets_base.parquet")
gm = {}
p = f"{D}/gamma_markets.jsonl"
if os.path.exists(p):
    for l in open(p):
        try:
            r = json.loads(l)
        except Exception:
            continue
        gm[r["slug_asked"]] = r
seen, delay, fee, dfg, ffg, res_g = [], [], [], [], [], []
for s, fr in zip(G.slug, G.fee_rate):
    r = gm.get(s)
    seen.append(r is not None)
    sd = r.get("secondsDelay") if r else None
    delay.append(float(sd) if sd is not None else 1.0); dfg.append(sd is not None)
    fs = (r.get("feeSchedule") or {}) if r else {}
    fee.append(float(fs["rate"]) if fs.get("rate") is not None else float(fr)); ffg.append(fs.get("rate") is not None)
G["gamma_seen"] = seen; G["delay_s"] = delay; G["delay_from_gamma"] = dfg
G["fee_rate_listing"] = G.fee_rate; G["fee_rate"] = fee; G["fee_from_gamma"] = ffg
G.to_parquet(f"{D}/markets.parquet.tmp", index=False); os.replace(f"{D}/markets.parquet.tmp", f"{D}/markets.parquet")
print("markets", len(G), "gamma seen", int(G.gamma_seen.sum()), "delay from gamma", int(G.delay_from_gamma.sum()),
      "delays", G.delay_s.value_counts().to_dict(), "fee from gamma", int(G.fee_from_gamma.sum()), G.fee_rate.value_counts().to_dict())
