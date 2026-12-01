"""Fetch taker trades of one gamma event from the Polymarket data API v2, newest first, until rows are older than --stop.
usage: python3 -I fetch_tape.py <event_id> <stop_epoch_seconds> <out.jsonl>
Keeps only: ts, side, outcome_index, token_id, condition_id, price, size, tx (no wallet / name / profile fields).
Neutral UA, >= 2.2 s between requests, 429 -> pause 90 s, 403 -> stop (final)."""
import json, subprocess, sys, time
eid, stop, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
UA = "research-probe/1.0"
base = "https://data-api.polymarket.com/v2/trades"
cursor = None; n = 0; pages = 0; oldest = None
fo = open(out, "w")
while True:
    args = ["curl", "-s", "-A", UA, "--compressed", "--max-time", "90", "-w", "\n%{http_code}", "-G", base,
            "--data-urlencode", f"event_id={eid}", "--data-urlencode", "limit=1000", "--data-urlencode", "taker_only=true"]
    if cursor: args += ["--data-urlencode", f"cursor={cursor}"]
    for attempt in range(5):
        r = subprocess.run(args, capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        if code == "200": break
        print("http", code, body[:200], flush=True)
        if code == "403": sys.exit(3)
        time.sleep(90 if code == "429" else 10)
    else:
        print("giving up", flush=True); sys.exit(4)
    d = json.loads(body); pages += 1
    rows = d["data"] or []
    for x in rows:
        fo.write(json.dumps({"ts": x["timestamp"], "side": x["side"], "oi": x["outcome_index"], "token": x["token_id"],
                             "cid": x["condition_id"], "p": x["price"], "z": x["size"], "tx": x["transaction_hash"]}) + "\n")
        n += 1
    if rows: oldest = rows[-1]["timestamp"]
    fo.flush()
    nc = (d.get("pagination") or {}).get("next_cursor")
    print(f"page {pages} rows {len(rows)} total {n} oldest {oldest} next {'yes' if nc else 'no'}", flush=True)
    if not nc or not rows or oldest < stop: break
    cursor = nc
    time.sleep(2.2)
print("done", n, "rows", pages, "pages, oldest", oldest, flush=True)
