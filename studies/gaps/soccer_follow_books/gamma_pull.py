"""Pull matching delay, fee schedule and result of the family markets from gamma (closed=true), 40 slugs a request.
usage: python3 -I gamma_pull.py <data_dir>
Order: markets of the matches by the sha1 position of their first candidate hour (so the first hours of the run are ready first).
UA research-probe/1.0; at most 1 request per 2.1 s; 429 -> wait max(90, Retry-After); 403 -> stop. Resumable (jsonl, one line per slug asked).
"""
import sys, os, json, time, urllib.request, urllib.error, urllib.parse
import pandas as pd
D = sys.argv[1]
G = pd.read_parquet(f"{D}/markets_base.parquet")
PH = json.load(open(f"{D}/planned_hours.json"))
pos = {h: i for i, h in enumerate(PH["order"])}
def first_pos(st):
    best = 10**9
    h = st.floor("h")
    while h <= st + pd.Timedelta(minutes=135):
        if h + pd.Timedelta(hours=1) > st:
            best = min(best, pos.get(h.strftime("%Y-%m-%dT%H"), 10**9))
        h += pd.Timedelta(hours=1)
    return best
ev = G.drop_duplicates("event")[["event", "start"]]
ev["pos"] = [first_pos(s) for s in ev.start]
G["pos"] = G.event.map(dict(zip(ev.event, ev.pos)))
G = G.sort_values(["pos", "event", "slug"])
out = f"{D}/gamma_markets.jsonl"
done = set()
if os.path.exists(out):
    for l in open(out):
        done.add(json.loads(l)["slug_asked"])
todo = [s for s in G.slug if s not in done]
print("markets", len(G), "todo", len(todo), flush=True)
fo = open(out, "a"); B = 40; last = 0.0
for i in range(0, len(todo), B):
    batch = todo[i:i + B]
    url = "https://gamma-api.polymarket.com/markets?" + "&".join("slug=" + urllib.parse.quote(s) for s in batch) + "&closed=true&limit=100"
    data = None
    for att in range(8):
        w = last + 2.1 - time.time()
        if w > 0: time.sleep(w)
        last = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code == 403:
                print("403 final", flush=True); sys.exit(2)
            if e.code == 429:
                w = max(90, int(e.headers.get("Retry-After") or 0)); print("429 wait", w, flush=True); time.sleep(w); last = time.time()
            else:
                print("http", e.code, flush=True); time.sleep(5)
        except Exception as e:
            print("err", e, flush=True); time.sleep(5)
    if data is None:
        print("give up batch", i, flush=True); continue
    got = {m.get("slug"): m for m in data}
    for s in batch:
        m = got.get(s)
        if m is None:
            r = {"slug": None}
        else:
            r = {"slug": s, "cid": m.get("conditionId"), "secondsDelay": m.get("secondsDelay"), "feeSchedule": m.get("feeSchedule"),
                 "orderMinSize": m.get("orderMinSize"), "gameStartTime": m.get("gameStartTime"), "op": m.get("outcomePrices"),
                 "tokens": m.get("clobTokenIds"), "uma": m.get("umaResolutionStatus"), "closed": m.get("closed")}
        r["slug_asked"] = s
        fo.write(json.dumps(r) + "\n")
    fo.flush()
    if (i // B) % 20 == 0: print("batch", i // B, "of", (len(todo) + B - 1) // B, time.strftime("%H:%M:%S", time.gmtime()), flush=True)
print("done", flush=True)
