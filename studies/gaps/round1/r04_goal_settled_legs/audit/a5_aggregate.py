"""Auditor's own aggregation of D1..D5, kill conditions, halves, concentration and sensitivities (RND1-04) from the executor's
per-event table out/events_all.csv (whose per-event values were checked against the auditor's own replays in a1/a3).
No executor code is imported."""
import json
import numpy as np, pandas as pd

A = "/home/user/polymarket-lab/studies/gaps/round1/r04_goal_settled_legs/"
e = pd.read_csv(A + "out/events_all.csv")
PH = json.load(open("/home/user/polymarket-lab/data/soccer_follow_books/planned_hours.json"))
ch = sorted(PH["candidates"])
t0, t1 = pd.Timestamp(ch[0].replace("T", " ") + ":00", tz="UTC"), pd.Timestamp(ch[-1].replace("T", " ") + ":00", tz="UTC")
NC, DAYS, NPROC = len(ch), (t1 - t0).total_seconds() / 86400, 40
print("candidate hours", NC, "period days", round(DAYS, 3), "first 40 of order == fetched?", end=" ")
gj = json.load(open("/home/user/polymarket-lab/data/r04_goal_settled_legs/events_work/groups.json"))["groups"]
fetched = sorted(h for g in gj for h in g["hours"])
print(sorted(PH["order"][:40]) == fetched if isinstance(PH["order"], list) else type(PH["order"]))

print("events", len(e), "guard pass", int(e.guard.sum()), "matches w/ event", e.event.nunique(), "w/ guard-pass", e[e.guard].event.nunique())


def account(g, prefix="b50_c99", reserve_full=False):
    f = g[g[prefix + "_sh"] > 0].sort_values("q_ms")
    free, open_, tot, nt, ns = 200.0, [], 0.0, 0, 0
    for _, r in f.iterrows():
        q = r.q_ms
        for o in sorted(open_):
            if o[0] <= q:
                free += o[1]; tot += o[2]; open_.remove(o)
        need = 50.0 if reserve_full else r[prefix + "_cost"] + r[prefix + "_fee"]
        if free + 1e-9 < 50.0:
            ns += 1; continue
        free -= need; nt += 1
        open_.append((r.close_ms if not np.isnan(r.close_ms) else r.start_ms + 3.5 * 3600000, need, r[prefix + "_net"]))
    tot += sum(o[2] for o in open_)
    return tot, nt, ns


def boot(g, col):
    per = g.groupby("event")[col].sum().to_numpy()
    rng = np.random.default_rng(7)
    s = np.array([per[rng.integers(0, len(per), len(per))].sum() for _ in range(2000)])
    return np.percentile(s, 5), np.percentile(s, 95), len(per)


def deciding(g, label):
    g = g[g.guard]
    wa = g[g.ask_q.notna()]
    d1 = wa.ask_q.median()
    d2 = g.depth99_usd.median(); d2b = wa.depth99_usd.median()
    d4 = g.b50_c99_net.sum(); lo, hi, nm = boot(g, "b50_c99_net")
    tot, nt, ns = account(g); totf, ntf, nsf = account(g, reserve_full=True)
    d5 = tot * NC / NPROC / DAYS; d5f = totf * NC / NPROC / DAYS
    kill = dict(D1=d1 >= 0.995, D2=d2 < 20, D4=d4 <= 0, D5=d5 < 5)
    print(f"{label:28s} D1 {d1:.4f} (n={len(wa)}) D2 {d2:.2f} (D1 set {d2b:.2f}) D3 {len(g)} D4 {d4:+.2f} fills {int((g.b50_c99_sh>0).sum())} "
          f"boot {lo:+.2f}/{hi:+.2f} over {nm} | D5 {d5:.2f} (tot {tot:.2f}, taken {nt}, skipped {ns}); reserve-50 reading {d5f:.2f} ({ntf}/{nsf}) | fired {[k for k,v in kill.items() if v]}")
    return dict(set=label, D1=d1, D1_n=len(wa), D2=d2, D2_D1set=d2b, D3=len(g), D4=d4, D4_p5=lo, D4_p95=hi, D5=d5, D5_reserve50=d5f, fired=",".join(k for k, v in kill.items() if v))


rows = [deciding(e, "main"),
        deciding(e[e.alive60], "alive60"),
        deciding(e[~e.left_open], "start-observed"),
        deciding(e[e.chk_ok.fillna(False).astype(bool)], "replay==recorded bba")]
# also: drop the fills where the recorded best ask is absent (rec_ask==1) — depth not displayed by the venue feed
nodisp = e.guard & (e.b50_c99_sh > 0) & (e.rec_ask >= 1.0 - 1e-9)
print("fills where the recorded best_bid_ask shows no ask:", int(nodisp.sum()), "net", round(e.loc[nodisp, "b50_c99_net"].sum(), 2))
g = e[e.guard]
print("INCONCLUSIVE share (no row q+-30s):", int((~g.around60).sum()), len(g), round((~g.around60).mean(), 4), " via n_rows_q_pm30==0:", int((g.n_rows_q_pm30 == 0).sum()))
print("no ask at q", int(g.ask_q.isna().sum()), "no ask<=0.99", int((g.depth99_usd <= 0).sum()), ">=50 USD depth", int((g.depth99_usd >= 50).sum()))
# halves by t_b
gs = g.sort_values("t_b_ms"); n1 = int(np.ceil(len(gs) / 2))
for nm, h in (("first", gs.iloc[:n1]), ("second", gs.iloc[n1:])):
    print("half", nm, len(h), "net", round(h.b50_c99_net.sum(), 2), "median ask", h.ask_q.median(), "median depth", h.depth99_usd.median())
# concentration
pm = g.groupby("event").b50_c99_net.sum(); ab = pm.abs().sort_values(ascending=False)
print("top 1/3/10 abs share", [round(ab.iloc[:k].sum() / ab.sum() * 100, 1) for k in (1, 3, 10)], "signed", [round(pm.loc[ab.index[:k]].sum(), 2) for k in (1, 3, 10)])
# 500 USD and 0.995 cap
for p in ("b50_c995", "b500_c99", "b500_c995"):
    print(p, "fills", int((g[p + "_sh"] > 0).sum()), "net", round(g[p + "_net"].sum(), 2), "cost", round(g[p + "_cost"].sum(), 2))
print("losers among guard-pass", g[g.result0 == 0].slug.tolist(), "guard fails", int((~e.guard).sum()), "of which lost", int(((~e.guard) & (e.result0 == 0)).sum()), "won", int(((~e.guard) & (e.result0 == 1)).sum()))
# look-ahead checks on timing columns
print("q - t_b == 181000 for all:", bool(((e.q_ms - e.t_b_ms) == 181000).all()), "| t_b within [start, start+3h):", bool(((e.t_b_ms >= e.start_ms) & (e.t_b_ms < e.start_ms + 3 * 3600000)).all()),
      "| resolved before q:", int(e.resolved_before_q.sum()), "| close before q:", int((e.close_ms < e.q_ms).sum()))
pd.DataFrame(rows).to_csv(A + "audit/out_deciding_audit.csv", index=False)
