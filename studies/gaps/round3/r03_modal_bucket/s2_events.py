"""Step 2: fetch every sample candidate event whole (gamma /events?slug=..., 8 slugs per request; missing ones singly).
Closed events return all their markets, volume < 500 included. Saved to data/r03_modal_bucket/events/<slug>.json.gz.
Events already saved by s0_list_aug.py are not fetched again. Nothing in the saved files is read here."""
import csv, gzip, json, os, sys
from pathlib import Path
from urllib.parse import quote
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from net import request, DATA

G = "https://gamma-api.polymarket.com"
EVD = DATA / "events"


def save(ev):
    p = EVD / (ev["slug"] + ".json.gz")
    with gzip.open(str(p) + ".tmp", "wt") as f:
        json.dump(ev, f)
    os.replace(str(p) + ".tmp", p)


def main():
    rows = [r for r in csv.DictReader(open(HERE / "candidates.csv")) if r["sample"] == "1"]
    order = {"economics": 0, "counters": 1, "weather-temp": 2}
    rows.sort(key=lambda r: (r["period"] != "tune", order[r["family"]], r["P"]))
    todo = [r["event"] for r in rows if not (EVD / (r["event"] + ".json.gz")).exists()]
    print("todo", len(todo), flush=True)
    miss = []
    for i in range(0, len(todo), 8):
        chunk = todo[i:i + 8]
        r = request(f"{G}/events?" + "&".join("slug=" + quote(s) for s in chunk))
        got = {e["slug"]: e for e in r}
        for s in chunk:
            if s in got:
                save(got[s])
            else:
                miss.append(s)
        print(i, len(got), len(chunk), flush=True)
    for s in miss:
        r = request(f"{G}/events?slug={quote(s)}")
        if r:
            save(r[0])
        else:
            print("MISSING", s, flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
