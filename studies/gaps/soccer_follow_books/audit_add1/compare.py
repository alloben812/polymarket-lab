import sys, glob, json, numpy as np, pandas as pd
D, CSVP = sys.argv[1], sys.argv[2]
R = pd.concat([pd.read_csv(p) for p in sorted(glob.glob(f"{D}/audit_add1/repro_*.csv"))])
R["t0_utc"] = pd.to_datetime(R.t0_ms, unit="ms").dt.strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3]
A = pd.read_csv(CSVP)
A = A[A.t0_utc.str[:13].str.replace(" ", "T").isin(set(R.tag))]
A = A[A.delay_s.isin([5, 30, 120]) & A.size_usd.isin([50, 5000])]
k = ["market", "t0_utc", "buyer", "delay_s", "size_usd"]
M = R[R.placed].merge(A, on=k, how="outer", suffixes=("_me", "_au"), indicator=True)
out = {"my_placed": int(R.placed.sum()), "author_rows": len(A), "join": M["_merge"].value_counts().to_dict()}
B = M[M["_merge"] == "both"].copy()
B["exit_au_value"] = B.exit_value
def cmp(a, b, tol):
    d = (B[a] - B[b]).abs()
    return {"n": int(d.notna().sum()), "max_abs": float(d.max()), "n_over_tol": int((d > tol).sum())}
out["best_ask"] = cmp("best_ask_me", "best_ask_au", 1e-6)
out["filled"] = cmp("filled", "dollars_filled", 1e-4)
out["shares"] = cmp("shares_me", "shares_au", 1e-4)
out["fee"] = cmp("fee_me", "fee_au", 1e-4)
out["hold"] = cmp("hold_value_me", "hold_value_au", 1e-4)
out["exit_author_conv"] = cmp("exit_value_author_conv", "exit_au_value", 1e-3)
out["real"] = int((B.real != B.real_move).sum())
out["side_mismatch_S2"] = None
out["unabsorbed_rows"] = int((B.unabsorbed > 1e-6).sum())
out["unabsorbed_value_at_hold_usd"] = float((B.exit_value_author_conv - B.exit_book_value).sum())
bad = B[(B.filled - B.dollars_filled).abs() > 1e-4][k + ["filled", "dollars_filled", "best_ask_me", "best_ask_au"]]
out["bad_fill_examples"] = bad.head(8).to_dict("records")
badx = B[(B.exit_value_author_conv - B.exit_au_value).abs() > 1e-3][k + ["exit_value_author_conv", "exit_au_value", "unabsorbed"]]
out["bad_exit_examples"] = badx.head(8).to_dict("records")
only = M[M["_merge"] != "both"][k + ["_merge"]]
out["unmatched_examples"] = only.head(10).astype(str).to_dict("records")
# all rows per buyer/delay/size totals
print(json.dumps(out, indent=1, default=str))
