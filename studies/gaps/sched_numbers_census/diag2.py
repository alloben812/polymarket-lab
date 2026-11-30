"""Diagnostic D4: local (ET) time of the decisive block D for D-anchored families with a pool, and the share of the
120-s pool printed in the D block itself."""
import json, collections
from datetime import datetime
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York")
M = json.load(open("out/measure.json"))["new"]
out = {}
for f in ["box_office", "ship_transits", "company_operating", "home_value_index", "billboard", "aaa_gas", "gpu_rental_index", "spotify_weekly"]:
    s = M[f]
    out[f] = {"D_et": [datetime.fromtimestamp(e["D"], ET).strftime("%a %m-%d %H:%M:%S") for e in s["events"] if e["D"]],
              "pool1_share_of_pool120": (s["all"]["pool1_pm"][0] / s["all"]["pool120_pm"][0]) if s["all"]["pool120_pm"][0] else None,
              "median_offset_s": s.get("median_offset_s")}
json.dump(out, open("out/diag2.json", "w"), indent=1)
for f, v in out.items(): print(f, v)
