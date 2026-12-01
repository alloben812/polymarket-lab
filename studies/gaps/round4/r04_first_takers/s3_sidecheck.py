"""Taker-side check on 50 prints (protocol: before any deciding number; convention must hold on >= 95%).
Convention under test: `side` of a last_trade_price row is the TAKER's side (BUY = the taker lifted a resting offer).
Print mapped to canonical token space (other token: price -> 1 - price, side flipped). Pre-print state = replayed canonical book 100 ms before the
print's receive time (the book rows caused by the match arrive about 20 ms BEFORE the print row; found on the first try with the state
at the print itself, 28 of 50; that first try is kept in NOTES_IMPL.md): plain best bid pbb / best ask pbk. Taker buy consistent: price >= pbk - 0.0005 (a resting offer was lifted);
taker sell consistent: price <= pbb + 0.0005. The reverse convention (side = maker side) is tested the same way.
Selection: all prints of hours 2026-11-20T00..T11 with a two-sided pre-print book (pbb < pbk), seed 20261201, 50 drawn without replacement."""
import glob, sys
import numpy as np, pyarrow.parquet as pq, pyarrow as pa
HR = "/home/user/polymarket-lab/data/round4_r04_first_takers/hours"
OUT = "/home/user/polymarket-lab/studies/gaps/round4/r04_first_takers/out"
fs = [f for h in range(12) for f in glob.glob(f"{HR}/2026-11-20T{h:02d}.tr.parquet")]
T = pa.concat_tables([pq.read_table(f) for f in sorted(fs)]).to_pandas()
print("prints in hours 00..11:", len(T))
T["cflip"] = (T["canon"].notna()) & (T["asset"] != T["canon"])
T["p_c"] = np.where(T["cflip"], 1 - T["price"], T["price"])
T["buy_c"] = np.where(T["cflip"], -T["buy"] * 0 + (1 - T["buy"]), T["buy"])   # buy flag 1/0 in canonical space
T = T[(T["pbb"] < T["pbk"]) & T["canon"].notna()].sort_values(["t", "cid", "price"]).reset_index(drop=True)
print("with two-sided pre book:", len(T))
rng = np.random.default_rng(20261201)
ix = np.sort(rng.choice(len(T), size=50, replace=False))
S = T.iloc[ix].copy()
tol = 0.0005
conv = np.where(S["buy_c"] == 1, S["p_c"] >= S["pbk"] - tol, S["p_c"] <= S["pbb"] + tol)
rev = np.where(S["buy_c"] == 1, S["p_c"] <= S["pbb"] + tol, S["p_c"] >= S["pbk"] - tol)
conv1 = np.where(S["buy_c"] == 1, S["p_c"] >= S["pbk1"] - tol, S["p_c"] <= S["pbb1"] + tol)
print("variant, state 1000 ms before the print: convention holds", int(conv1.sum()), "of 50")
S["taker_convention_ok"] = conv; S["reverse_ok"] = rev
S[["cid", "t", "price", "size", "buy", "cflip", "pbb", "pbk", "taker_convention_ok", "reverse_ok"]].to_csv(f"{OUT}/side_check_50.csv", index=False)
print("taker convention holds:", int(conv.sum()), "of 50; reverse convention holds:", int(rev.sum()), "of 50")
print(S[["price", "buy", "cflip", "pbb", "pbk", "taker_convention_ok"]].head(12).to_string())
