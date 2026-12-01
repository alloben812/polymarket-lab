"""Audit RND2-03, part 8: Step 0 from the XML (own parse: first = magnitude with the earliest creationTime, final = preferred), and the
liveness gate (a row of the market with receive time in [q-1800 s, q], or q within 1800 s of the hour start with the market in the
opening state) recomputed from ex/*.pkl allrt; D1 on live windows from my own account rows (a3_account.csv).
Run: python3 -I a8_step0_live.py <data_dir>"""
import sys, os, pickle, csv, json
import numpy as np, pandas as pd, xml.etree.ElementTree as ET
D = sys.argv[1]; HERE = os.path.dirname(os.path.abspath(__file__))
TH = [5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0]; TD = [5.3, 5.5, 5.7, 5.9, 6.1]
n = 0; cr = {"ladder": [], "daily": [], "all": []}
for _, el in ET.iterparse(f"{D}/fdsn_all_mags.xml"):
    if not el.tag.endswith("}event"): continue
    ns = el.tag[:-5]; n += 1
    pm = el.find(ns + "preferredMagnitudeID").text
    mags = []
    for mm in el.findall(ns + "magnitude"):
        v = float(mm.find(ns + "mag").find(ns + "value").text)
        ci = mm.find(ns + "creationInfo"); ct = ci.find(ns + "creationTime").text if ci is not None and ci.find(ns + "creationTime") is not None else None
        mags.append((ct, v, mm.attrib["publicID"] == pm))
    fin = [v for _, v, p in mags if p][0]
    withct = [x for x in mags if x[0]]
    first = min(withct)[1] if withct else fin
    t_first = pd.Timestamp(min(withct)[0]) if withct else None
    t_fin = pd.Timestamp([c for c, v, p in mags if p][0]) if [c for c, v, p in mags if p][0] else None
    lo, hi = min(first, fin), max(first, fin)
    for k, ths in (("ladder", TH), ("daily", TD), ("all", TH + TD)):
        if any(lo < t <= hi or (lo < t and hi >= t and lo != hi and not (lo >= t)) for t in ths):
            cr[k].append((t_fin - t_first).total_seconds() / 3600 if t_first is not None and t_fin is not None else np.nan)
    el.clear()
for k, v in cr.items():
    v = np.array(v); print(f"step0 {k}: {len(v)} of {n} ({100*len(v)/n:.2f}%), hours median {np.nanmedian(v):.1f} max {np.nanmax(v):.1f}")
# liveness
G = list(csv.DictReader(open(f"{D}/markets_extract.csv"))); ro = {r["cid"]: i for i, r in enumerate(G)}
A = pd.read_csv(f"{HERE}/a3_account.csv"); B = pd.read_csv(f"{HERE}/a2_books.csv")
L = pd.read_csv(f"{D}/labels.csv").set_index("cid")
live = {}
for hour, grp in B[B.book != "missing"].groupby("hour"):
    X = pickle.load(open(f"{D}/ex/{hour}.pkl", "rb")); h0 = pd.Timestamp(hour + ":00", tz="UTC").value // 10**6
    for cid in grp.cid:
        i = ro[cid]; q = pd.Timestamp(L.loc[cid, "decision"]).value // 10**6
        rt = X["allrt"][1][X["allrt"][0] == i]
        ok = bool(((rt >= max(h0, q - 1800_000)) & (rt <= q)).any()) or ((q - h0) <= 1800_000 and (2 * i in X["open"] or 2 * i + 1 in X["open"]))
        live[cid] = ok
A["live"] = A.cid.map(live)
W = pd.read_csv(f"{D}/windows.csv").set_index("cid")
print("live windows mine:", int(A.live.sum()), "of", len(A), "; agree with executor flag:", int((A.live.astype(int).values == W.loc[A.cid, "alive"].values).sum()))
lv = A[A.live]; net = (lv.tk_net + lv.mk_net).sum(); mo = 105 / 30.44
print(f"D1 live: net {net:.4f} -> {net/mo:.3f}/month, scaled x203/{len(lv)} {net/mo*203/len(lv):.3f}")
chk = W.loc[A.cid, "checked"].values.astype(bool) & A.live.values
lc = A[chk]; net2 = (lc.tk_net + lc.mk_net).sum()
print(f"D1 live+checked (executor's checked flag): {len(lc)} windows net {net2:.4f} -> {net2/mo:.3f}/month, scaled {net2/mo*203/len(lc):.3f}")
