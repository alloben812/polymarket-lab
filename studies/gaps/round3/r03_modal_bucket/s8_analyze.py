"""Step 8b: book audit numbers for the placed ladders of the selected variant (report period) whose T hour is an audited hour with an
extracted pickle. Leg A only (the selected variant). See NOTES_IMPL.md (top of book only; size at the touch not checked)."""
import csv, json, pickle, sys, datetime as dt
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib import *

AUD = DATA / "audit"
SEL = json.load(open(HERE / "out" / "tune_selected.json"))["variant"]


def hexid(tok):
    return format(int(tok), "064x")


def main():
    rows = [r for r in csv.DictReader(open(HERE / "out" / "orders_report_main.csv")) if r["variant"] == SEL and r["status"] in ("placed", "unsettled")]
    mk = {}
    for m in csv.DictReader(open(HERE / "markets.csv")):
        mk[m["cid"]] = m
    audited_tags = [r["hour_tag"] for r in csv.DictReader(open(HERE / "out" / "audit_hours.csv")) if r["first_40"] == "1"]
    pk = {}
    out = []
    n_placed_total = len(rows)
    for r in rows:
        T = int(r["T"])
        tag = dt.datetime.fromtimestamp(T, dt.timezone.utc).strftime("%Y-%m-%dT%H")
        if tag not in audited_tags:
            continue
        if tag not in pk:
            p = AUD / f"{tag}.pkl"
            pk[tag] = pickle.load(open(p, "rb")) if p.exists() else None
        d = pk[tag]
        if d is None:
            out.append({"event": r["event"], "T": T, "tag": tag, "state": "hour_not_extracted"}); continue
        # the bought market of leg A is the modal market (modal_title); find cid from the orders file by title in the event
        cid = None
        for c, m in mk.items():
            if m["event"] == r["event"] and m["title"] == r["bought_title"]:
                cid = c; break
        yes = hexid(mk[cid]["yes_token"]); cx = cid[2:]
        df = d["rows"]
        rec = {"event": r["event"], "family": r["family"], "T": T, "tag": tag, "cid": cid, "modal_print": float(r["print"]), "model_cost": float(r["cost"]),
               "stake": float(r["stake"]), "payout": r["payout"], "net_model": r["net_ladder"], "state": "ok"}
        if df is None or len(df) == 0:
            rec["state"] = "market_not_in_files"; out.append(rec); continue
        sub = df[df.m == cx]
        if len(sub) == 0 and not any(v.get("market") == cx for v in d["open"].values()):
            rec["state"] = "market_not_in_files"; out.append(rec); continue
        Tms = T * 1000
        live = sub[(sub.et.isin(["book", "price_change"])) & (sub.rts >= Tms - 600_000) & (sub.rts <= Tms)]
        rec["live_rows_10min"] = len(live)
        rec["book_live"] = int(len(live) > 0)
        rec["window_complete"] = int(T % 3600 >= 600)
        rec["any_rows_10min"] = int(len(sub[(sub.rts >= Tms - 600_000) & (sub.rts <= Tms)]))
        rec["last_row_age_min"] = round((Tms - sub[sub.rts <= Tms].rts.max()) / 60000, 1) if (sub.rts <= Tms).any() else ""
        bba = sub[(sub.et == "best_bid_ask") & (sub.rts <= Tms)].sort_values("rts")
        bid = ask = None; src = ""
        if len(bba):
            x = bba.iloc[-1]
            if x.a == yes:
                bid, ask = x.bb, x.ba
            else:
                bid, ask = 1 - x.ba, 1 - x.bb
            src = "bba"; rec["bba_age_s"] = round((Tms - x.rts) / 1000, 1)
        else:
            for a, v in d["open"].items():
                if v.get("market") == cx and v["bb"] is not None and v["ba"] is not None:
                    a_hex = a.hex() if isinstance(a, bytes) else a
                    if a_hex == yes:
                        bid, ask = v["bb"], v["ba"]
                    else:
                        bid, ask = 1 - v["ba"], 1 - v["bb"]
                    src = "opening_state"; break
        if bid is None or (isinstance(bid, float) and np.isnan(bid)):
            rec["state"] = "no_book_state"; out.append(rec); continue
        rec["yes_bid"], rec["yes_ask"], rec["state_src"] = round(float(bid), 4), (round(float(ask), 4) if ask == ask else ""), src
        rec["no_ask"] = round(1 - float(bid), 4)
        rec["no_ask_minus_model"] = round(rec["no_ask"] - rec["model_cost"], 4)
        out.append(rec)
    cols = ["event", "family", "tag", "T", "state", "cid", "modal_print", "model_cost", "book_live", "window_complete", "live_rows_10min", "any_rows_10min", "last_row_age_min", "state_src", "bba_age_s", "yes_bid", "yes_ask", "no_ask", "no_ask_minus_model", "stake", "payout", "net_model"]
    with open(HERE / "out" / "audit_ladders.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader()
        for r in out:
            w.writerow({k: r.get(k, "") for k in cols})
    ok = [r for r in out if r["state"] == "ok"]
    live = [r for r in ok if r.get("book_live")]
    frozen_c = [r for r in ok if not r.get("book_live") and r.get("window_complete")]
    notev = [r for r in ok if not r.get("book_live") and not r.get("window_complete")]
    print("placed ladders (report, selected variant):", n_placed_total, "| in audited hours:", len(out), "| hour not extracted:", sum(1 for r in out if r["state"] == "hour_not_extracted"),
          "| market not in files:", sum(1 for r in out if r["state"] == "market_not_in_files"), "| no book state:", sum(1 for r in out if r["state"] == "no_book_state"),
          "| with book state:", len(ok), "| live:", len(live), "| frozen (window inside the hour, no row):", len(frozen_c), "| not evaluable (window starts in the previous hour, no row in the part inside):", len(notev))
    res = {"placed_total": n_placed_total, "in_audited_hours": len(out), "with_state": len(ok), "live": len(live), "frozen_confirmed": len(frozen_c), "not_evaluable": len(notev),
           "market_not_in_files": sum(1 for r in out if r["state"] == "market_not_in_files")}
    def book_d1(sub):
        nets, nm, un = [], [], 0
        for r in sub:
            if r["payout"] == "":
                continue
            if r["no_ask_minus_model"] > 0.02:
                un += 1; continue
            c = r["no_ask"]; fee = fee_per_share(c); sh = r["stake"] / (c + fee)
            nets.append(sh * (float(r["payout"]) - c - fee)); nm.append(float(r["net_model"]))
        return {"n_ladders": len(sub), "placed_with_book_cost": len(nets), "unplaced_ask_gt_cost+0.02": un,
                "D1_book_cost": float(np.mean(nets)) if nets else None, "D1_model_same_ladders": float(np.mean(nm)) if nm else None}
    for label, sub in (("live", live), ("live+not_evaluable", live + notev), ("all_with_book_state", ok)):
        if sub:
            res[label] = {"share_ask_exceeds_cost_by_gt_0.01": sum(1 for r in sub if r["no_ask_minus_model"] > 0.01) / len(sub),
                          "mean_no_ask_minus_model": float(np.mean([r["no_ask_minus_model"] for r in sub])), **book_d1(sub)}
    print(json.dumps(res, indent=1))
    json.dump(res, open(HERE / "out" / "audit_summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
