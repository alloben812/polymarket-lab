"""Data-API tape of the event markets (NOTES section 5). usage: python3 -I tapes.py   (reads stage-1 events present now)
Writes data/.../tapes/<cid>.json (rows: side, price, size, ts, token, oi; no wallet or profile fields) and the list data/.../tape_plan.json.
Order: the 20 validation markets first (pages back to the hour start), then alive events whose order can outlive the coverage, then the others."""
import sys, os, json, hashlib, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net, lib
D = lib.D
os.makedirs(D + "tapes", exist_ok=True)
evs, summ, dropped = lib.load_events()
def need(e):
    end, why = lib.order_end(e, True)
    return end > e["h1"] and (e["best_ask_X"] is None or e["best_ask_X"] > 9900)
# validation set: alive events with >= 5 archive prints in the coverage, sha1 order of the condition id, first 20
val = sorted([e for e in evs if e["alive"] and e["prints"].shape[1] >= 5], key=lambda e: hashlib.sha1(e["cid"].encode()).hexdigest())[:20]
vset = set(e["cid"] for e in val)
alive = sorted([e for e in evs if e["alive"] and need(e) and e["cid"] not in vset], key=lambda e: hashlib.sha1(e["cid"].encode()).hexdigest())   # sha1 order: any stop leaves a random subset
rest = [e for e in evs if (not e["alive"]) and need(e) and e["cid"] not in vset]
plan = [(e["cid"], "validation", e["h0"]) for e in val] + [(e["cid"], "alive", e["h1"]) for e in alive] + [(e["cid"], "other", e["h1"]) for e in rest]
json.dump(plan, open(D + "tape_plan.json", "w"))
print("plan", len(val), len(alive), len(rest), flush=True)
stop_at = sys.argv[1] if len(sys.argv) > 1 else "9999"
for i, (cid, kind, back_to) in enumerate(plan):
    if time.strftime("%Y-%m-%dT%H:%M", time.gmtime()) >= stop_at:
        print("stop time", flush=True); break
    fn = D + f"tapes/{cid}.json"
    if os.path.exists(fn): continue
    out, cur, pages = [], None, 0
    ok = True
    while True:
        u = f"https://data-api.polymarket.com/v2/trades?condition={cid}&limit=1000&taker_only=true&filter_amount=0" + (f"&cursor={cur}" if cur else "")
        b = net.get(u)
        pages += 1
        if b is None:
            ok = False; break
        d = json.loads(b)
        for x in d["data"]:
            out.append(dict(side=x["side"], price=x["price"], size=x["size"], ts=x["timestamp"], token=x["token_id"], oi=x["outcome_index"]))
        cur = (d.get("pagination") or {}).get("next_cursor")
        if not d["data"] or not cur or min(x["timestamp"] for x in d["data"]) < back_to / 1000 - 60 or pages > 80:
            break
    json.dump(dict(cid=cid, kind=kind, rows=out if ok else None, pages=pages, complete=bool(ok and not cur), back_to=back_to), open(fn, "w"))
    print(i + 1, len(plan), kind, cid[:10], len(out), pages, flush=True)
