import csv, json, sys
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C
R = json.load(open(C.OUT + "/verdict_numbers.json")); X = json.load(open(C.OUT + "/extra_tables.json"))
L = list(csv.DictReader(open(C.OUT + "/ladders_summary.csv"))); F = list(csv.DictReader(open(C.OUT + "/fits.csv"))); MID = list(csv.DictReader(open(C.OUT + "/midpoint_check.csv")))
f4 = lambda x: f"{float(x):.4f}"; f2 = lambda x: f"{float(x):.2f}"
def tbl(h, rows): return "\n".join(["| " + " | ".join(h) + " |", "|" + "|".join("---" for _ in h) + "|"] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])
Ls = sorted(L, key=lambda r: (r["month"], r["type"], r["event"]))
ladder_tab = tbl(["target month", "type", "event slug (cut)", "model mean", "Brier model", "Brier market (norm.)", "price sum", "price of realised bucket", "trades", "net USD"],
                 [[r["month"], r["type"], r["event"][:46], r["mu"], r["brier_model"], r["brier_mkt_norm"], r["mkt_sum"], r["realised_mid"], r["n_trades"], f2(r["net"])] for r in Ls])
fit_tab = tbl(["month", "a", "b", "s (in-sample)", "ERA5 anom", "prediction", "GISTEMP (revised copy)", "error"], [[r["month"], r["a"], r["b"], r["s"], r["era5_anom"], r["pred"], r["giss"], r["err"]] for r in F])
mid_tab = tbl(["month", "winning bucket", "midpoint", "prediction", "midpoint - prediction"], [[r["month"], r["bucket"], r["midpoint"], r["pred"], r["err"]] for r in MID])
def blk(name, b): return [name, b["n"], b["wins"], f4(b["mean_dBrier_norm"]), f4(b["mean_dBrier_raw"]), f"{100*b['hit08']:.1f}%", b["n_trades"], b["ladders_with_trade"], f2(b["total_net"]), f2(b["mean_net"])]
H = ["subset", "ladders", "model Brier < market", "mean dBrier (norm.)", "mean dBrier (raw)", "market >= 0.8 on realised", "trades", "ladders with a trade", "total net USD", "mean net per ladder USD"]
split_tab = tbl(H, [blk("all usable", {"n": R["N_usable"], "wins": R["K2_wins_norm"], "mean_dBrier_norm": R["mean_dBrier_norm"], "mean_dBrier_raw": R["mean_dBrier_raw"], "hit08": R["K3_hit_share"], "n_trades": R["n_trades"], "ladders_with_trade": R["ladders_with_trade"], "total_net": R["K4_total_net"], "mean_net": R["mean_net_per_event"]}),
                    blk("temperature ladders", R["by_type"]["temp"]), blk("rank ladders", R["by_type"]["rank"]),
                    blk(f"first half ({R['first_half_months'][0]}..{R['first_half_months'][1]})", R["first_half"]), blk(f"second half ({R['second_half_months'][0]}..{R['second_half_months'][1]})", R["second_half"])])
open(C.DATA + "/md_tables.txt", "w").write("\n\n=====LADDER=====\n" + ladder_tab + "\n\n=====FIT=====\n" + fit_tab + "\n\n=====MID=====\n" + mid_tab + "\n\n=====SPLIT=====\n" + split_tab + "\n")
print(split_tab)
