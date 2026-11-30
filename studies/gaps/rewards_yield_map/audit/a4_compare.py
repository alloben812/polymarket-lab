import json, csv
A = "/home/user/polymarket-lab/data/rewards_yield_map"
S = json.load(open(A + "/audit/sample12.json"))["selected"]
U = {}
for r in csv.DictReader(open("/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out/universe_market_days.csv")):
    U[(int(r["ci"]), r["date"])] = r
rows = []
print("ci day | cost | comp_med auth/mine | share_med auth/mine | raw hP auth/mine | raw hO | raw k0P | raw k0O | fills hP hO k0P k0O auth/mine")
for s in S:
    a = U[(s["ci"], s["day"])]; m = json.load(open(f"{A}/audit/rep_{s['ci']}.json"))["days"][s["day"]]
    f = lambda k: float(a[k])
    row = dict(ci=s["ci"], day=s["day"], cost=m.get("cost"), comp_a=f("comp_med"), comp_m=m.get("comp_h_med"), comp_m_noq=m.get("comp_raw_med"),
               sh_a=f("share_med"), sh_m=m.get("sh_h_med"),
               **{f"raw_{k}_a": f(f"raw__{kk}") for k, kk in (("hP", "halfP"), ("hO", "halfO"), ("0P", "k0P"), ("0O", "k0O"))},
               **{f"raw_{k}_m": m.get(f"raw_{k}", 0.0) for k in ("hP", "hO", "0P", "0O")},
               **{f"fills_{k}_a": int(float(a[f"fills__{kk}"])) for k, kk in (("hP", "halfP"), ("hO", "halfO"), ("0P", "k0P"), ("0O", "k0O"))},
               **{f"fills_{k}_m": m.get(f"fills_{k}", 0) for k in ("hP", "hO", "0P", "0O")})
    rows.append(row)
    print(s["ci"], s["day"], "|", row["cost"], "|", round(row["comp_a"], 1), round(row["comp_m"] or -1, 1), "|", round(row["sh_a"], 3), round(row["sh_m"] or -1, 3), "|",
          *[f"{row[f'raw_{k}_a']:.3f}/{row[f'raw_{k}_m']:.3f}" for k in ("hP", "hO", "0P", "0O")], "|",
          *[f"{row[f'fills_{k}_a']}/{row[f'fills_{k}_m']}" for k in ("hP", "hO", "0P", "0O")])
json.dump(rows, open("/home/user/polymarket-lab/studies/gaps/rewards_yield_map/audit/compare12.json", "w"), indent=1)
