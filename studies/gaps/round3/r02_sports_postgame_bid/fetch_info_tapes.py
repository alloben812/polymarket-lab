"""Information only (not part of the verdict): data-API trades of the events on which the 50 USD account takes an order, to measure what the archive prints miss.
Writes data/.../tapes_info/<cid>.json (side, price, size, ts, token, oi; no wallet fields). Back to the hour start of the event; at most 25 pages per market.
usage: python3 -I fetch_info_tapes.py HH:MM  (stop time UTC)"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net, lib, report2
stop = sys.argv[1]
D = lib.D
os.makedirs(D + "tapes_info", exist_ok=True)
N = report2.analyse(report2.evs, "base")
take = {}
for p in lib.PS:
    for (o, t, f, nt) in N["cells"][(p, 50)]["res_q"]:
        if t: take[o["e"]["cid"]] = o["e"]
order = sorted(take.values(), key=lambda e: (e["t0"], e["cid"]))
print("unique taken events", len(order), flush=True)
done = 0
for e in order:
    if time.strftime("%H:%M", time.gmtime()) >= stop:
        print("stop time", flush=True); break
    fn = D + f"tapes_info/{e['cid']}.json"
    if os.path.exists(fn): continue
    out, cur, pages, ok = [], None, 0, True
    try:
        while True:
            u = f"https://data-api.polymarket.com/v2/trades?condition={e['cid']}&limit=1000&taker_only=true&filter_amount=0" + (f"&cursor={cur}" if cur else "")
            b = net.get(u); pages += 1
            if b is None: ok = False; break
            d = json.loads(b)
            for x in d["data"]:
                out.append(dict(side=x["side"], price=x["price"], size=x["size"], ts=x["timestamp"], token=x["token_id"], oi=x["outcome_index"]))
            cur = (d.get("pagination") or {}).get("next_cursor")
            if not d["data"] or not cur or min(x["timestamp"] for x in d["data"]) < e["h0"] / 1000 - 60 or pages >= 25: break
    except net.Forbidden as ex:
        print("403 final", ex, flush=True); break
    json.dump(dict(cid=e["cid"], rows=out if ok else None, pages=pages, reached=bool(ok and (not cur or (out and min(x["ts"] for x in out) < e["h0"] / 1000 - 60)))), open(fn, "w"))
    done += 1
    if done % 25 == 0: print("fetched", done, time.strftime("%H:%M:%S", time.gmtime()), flush=True)
print("done", done, flush=True)
