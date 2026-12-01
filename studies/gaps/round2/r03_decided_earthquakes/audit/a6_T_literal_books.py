"""Audit RND2-03, part 6: books at the decision moment (window end + 24 h = exactly the hour start, so the hour's opening_state is
the book at q) for the 10 country-No windows that the literal specification labels but the executor's strict rule leaves out.
Taker at q (<= 0.985, up to 50 USD, fee rate from gamma), maker bound (bid fully filled) per window.
Run: python3 -I a6_T_literal_books.py <data_dir> <dir with the two opening_state files>"""
import sys, json, glob
import pandas as pd, pyarrow.parquet as pq, pyarrow as pa, pyarrow.compute as pc
D, S = sys.argv[1], sys.argv[2]
R = pd.read_csv(sys.argv[0].replace("a6_T_literal_books.py", "a5_T_relabel.csv"))
new = R[(R.mine_L == "No") & (R.exec == "unl") & R.cty.notna()].copy()
G = {}
for e in json.load(open(f"{D}/gamma/events_all.json")):
    for m in e["markets"]: G[m["conditionId"]] = m
out = []
for tag in ("2026-10-02T04", "2026-11-02T04"):
    sub = new[pd.to_datetime(new.dec, utc=True).dt.strftime("%Y-%m-%dT%H") == tag]
    toks = {}
    for r in sub.itertuples():
        m = G[r.cid]; oc = json.loads(m["outcomes"]); tk = json.loads(m["clobTokenIds"])
        toks[int(tk[oc.index("No")]).to_bytes(32, "big")] = (r.cid, "win"); toks[int(tk[oc.index("Yes")]).to_bytes(32, "big")] = (r.cid, "lose")
    t = pq.read_table(f"{S}/{tag}.opening_state.parquet", columns=["asset_id", "bids", "asks"])
    t = t.filter(pc.is_in(t["asset_id"].cast(pa.binary()), value_set=pa.array(list(toks), type=pa.binary())))
    found = {}
    for a, b, k in zip(t["asset_id"].to_pylist(), t["bids"].to_pylist(), t["asks"].to_pylist()):
        cid, role = toks[a]
        bl = {float(x["price"]): float(x["size"]) for x in (b or []) if float(x["size"]) > 0}
        al = {float(x["price"]): float(x["size"]) for x in (k or []) if float(x["size"]) > 0}
        found.setdefault(cid, {})[role] = (bl, al)
    for r in sub.itertuples():
        f = found.get(r.cid)
        if not f: out.append(dict(tag=tag, cty=r.cty, book="missing")); continue
        if "win" in f: wb, wa = f["win"]
        else: lb, la = f["lose"]; wb = {round(1 - p, 4): s for p, s in la.items()}; wa = {round(1 - p, 4): s for p, s in lb.items()}
        m = G[r.cid]; rate = float((m.get("feeSchedule") or {}).get("rate", 0)) if m.get("feesEnabled") else 0.0
        cost = sh = net = 0.0
        for p, s in sorted(wa.items()):
            if p > 0.985 + 1e-9 or cost >= 50: break
            k = min(s, (50 - cost) / p); cost += k * p; sh += k; net += k * (1 - p - rate * p * (1 - p))
        ba = min(wa) if wa else 1.0
        out.append(dict(tag=tag, cty=r.cty, book="ok", roles="+".join(sorted(f)), best_ask=ba, best_bid=max(wb) if wb else 0.0,
                        depth985=sum(p * s for p, s in wa.items() if p <= 0.985 + 1e-9), tk_cost=cost, tk_net=net,
                        maker_bound=(50 / 0.97) * 0.03 if ba > 0.97 else 0.0, ahead097=wb.get(0.97, 0.0)))
O = pd.DataFrame(out); print(O.round(4).to_string())
mo = 105 / 30.44
tn = O.tk_net.fillna(0).sum(); mb = O.maker_bound.fillna(0).sum()
print(f"books found {int((O.book=='ok').sum())} of {len(O)}; taker net {tn:.4f}; maker bound {mb:.4f}")
print(f"T literal: windows 22, with book {9 + int((O.book=='ok').sum())}; D1 upper bound (executor T net 3.8467 + new taker + maker bound, no capital rule) = {(3.8467 + tn + mb)/mo:.2f} USD/month")
O.to_csv(sys.argv[0].replace(".py", ".csv"), index=False)
