"""Auditor: fills against trade prints, replay check, exit depth, look-ahead flags, from the auditor's own event files.
usage: python3 -I prints.py <audit_work_dir> <games_csv>"""
import sys, glob, json
import numpy as np, pandas as pd

W, gcsv = sys.argv[1:3]
GATE = {"2026-11-20T01", "2026-11-22T01", "2026-11-26T02", "2026-11-27T20", "2026-11-27T22"}
OOS = set(pd.read_csv(gcsv).market_slug)
st = {"gate": {}, "oos": {}}
for k in st:
    st[k] = {"hours": 0, "events": 0, "filled": 0, "print_any": 0, "print_in_band_before": 0, "print_in_band_after": 0,
             "chk_ok": 0, "chk_n": 0, "exit_left_fills": 0, "det_recv_after_order": 0, "beyond": 0,
             "net_exit": 0.0, "net_mid": 0.0, "net_hold": 0.0, "ff_f": 0.0, "ff_u": 0.0, "n_u": 0, "games": set()}
for f in sorted(glob.glob(f"{W}/ev_*.json")):
    tag = f.split("ev_")[1][:13]
    A = json.load(open(f)); g = "gate" if tag in GATE else "oos"; s = st[g]
    s["hours"] += 1; s["chk_ok"] += A["chk_rate"][0]; s["chk_n"] += A["chk_rate"][1]
    for e in A["events"]:
        if not e["primary"] or (g == "oos" and e["slug"] not in OOS):
            continue
        s["events"] += 1; s["games"].add(e["slug"])
        if e["det_recv"] > e["tdet"] + 6000:
            s["det_recv_after_order"] += 1
        r = e.get("D5_B50")
        if not isinstance(r, dict):
            continue
        if isinstance(r["vexit"], str):
            s["beyond"] += 1
        else:
            s["net_exit"] += r["vexit"]
        s["net_mid"] += r["vmid"] or 0.0; s["net_hold"] += r["vhold"]
        ffx = r.get("ff_vexit")
        if r["sh"] > 0:
            s["filled"] += 1
            if isinstance(ffx, float): s["ff_f"] += ffx
            if r.get("exit_left", 0) > 1e-6:
                s["exit_left_fills"] += 1
            pr = r.get("prints", [])
            if pr:
                s["print_any"] += 1
            # band: canonical print price consistent with the bought levels (up: <= best ask + 0.01; down: >= best bid - 0.01)
            inb = [x for x in pr if (x[1] <= e["bk"] + 0.01 + 1e-9 if e["sg"] > 0 else x[1] >= e["bb"] - 0.01 - 1e-9)]
            if any(x[0] <= 0 for x in inb):
                s["print_in_band_before"] += 1
            if any(x[0] > 0 for x in inb):
                s["print_in_band_after"] += 1
        else:
            s["n_u"] += 1
            if isinstance(ffx, float): s["ff_u"] += ffx
for k, s in st.items():
    s["games"] = len(s["games"])
    print(k, {a: (round(b, 2) if isinstance(b, float) else b) for a, b in s.items()})
