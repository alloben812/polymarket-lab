import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import sys, time, json
sys.path.insert(0, HERE)
import c3_account as A
t=time.time()
cm=A.load_comp_med()
P=A.Period("2026-11-28","2026-11-29",cm); print("loaded",P.n,round(time.time()-t),flush=True)
for mo in (False,True):
    r,F,rw,lg=A.account(P,mo,log=True); print("report",r["fill_model"],round(r["usd_per_day"],2),round(r["reward_per_day"],2),round(r["fill_result_per_day"],2),r["markets"],r["market_days"],r["fills"],round(time.time()-t),flush=True)
