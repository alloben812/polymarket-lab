"""Sensitivity (diagnostic, not a decision variant): EDGAR-poller timing for several assumed feed latencies L.
Start = T_edgar + L + 2 s, S = 50 USD, cap 0.97, current fee rate. Late and early parts."""
import analyze as A
import statistics as st
out = []
for L in (0, 5, 10, 15, 20, 25, 30, 40, 60):
    res, _ = A.analyse(L)
    for part in ("early", "late"):
        rr = [r for r in res if r["status"] == "ok" and r["part"] == part]
        v = [r["sim_edgar_50_net"] for r in rr]
        nf = sum(1 for r in rr if r["sim_edgar_50_cost"] > 0)
        lo, hi = A.boot_ci(v)
        out.append(f"L={L:>3} {part:5s} markets {len(rr)} filled {nf:3d} sum net {sum(v):7.2f} CI {lo:7.2f}..{hi:7.2f} per day {sum(v)/A.days_in(part):5.2f}")
open(A.O / "sens_L.txt", "w").write("\n".join(out))
print("\n".join(out))
