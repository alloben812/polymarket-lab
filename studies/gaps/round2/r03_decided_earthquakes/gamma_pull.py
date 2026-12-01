"""Pull earthquake events from gamma (public read-only): tag_slug earthquake / earthquakes, closed true and false, paged.
Raw pages go to data/r03_decided_earthquakes/gamma/; events_all.json is the merged, de-duplicated list."""
import sys, json
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes")
import net
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/gamma/"
seen = {}
for tag in ("earthquakes", "earthquake"):
    for closed in ("true", "false"):
        off = 0
        while True:
            u = f"https://gamma-api.polymarket.com/events?tag_slug={tag}&closed={closed}&limit=100&offset={off}&order=endDate&ascending=false"
            b = net.get(u)
            if b is None:
                print("fail", u); break
            d = json.loads(b)
            for e in d:
                seen[e["id"]] = e
            print(tag, closed, off, len(d), len(seen), flush=True)
            if len(d) < 100:
                break
            off += 100
json.dump(list(seen.values()), open(D + "events_all.json", "w"))
print(len(seen))
