import sys, glob, pandas as pd, numpy as np
D = sys.argv[1]
E = pd.concat([pd.read_csv(p) for p in glob.glob(f"{D}/audit_add1/early/e_*.csv")])
R = pd.concat([pd.read_csv(p) for p in glob.glob(f"{D}/audit_add1/repro_*.csv")])
X = pd.concat([E, R[R.delay_s.isin([30, 120])]])
X = X[X.placed]
# fees: res = value - cost - fee
X["res_exit"] = np.where(X.shares > 0, X.exit_value_author_conv - X.filled - X.fee, 0)
X["res_hold"] = np.where(X.shares > 0, X.hold_value - X.filled - X.fee, 0)
g = X.groupby(["buyer", "size_usd", "delay_s"]).agg(n=("placed", "size"), filled=("filled", "sum"), ex=("res_exit", "sum"), ho=("res_hold", "sum"))
g["exit_per_usd"] = g.ex / g.filled; g["hold_per_usd"] = g.ho / g.filled
print(g.round(3).to_string())
print("events", E.drop_duplicates(["market", "t0_ms"]).shape[0])
