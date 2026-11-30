"""Step 2: new reward snapshot of GET clob.polymarket.com/rewards/markets/multi (paged like tools_scratch/r3_fetch_rewards.py),
UA research-probe/1.0, 2 s between requests. Saves data/rewards_yield_map/reward_markets_<UTC>.json and the UTC times."""
import json, subprocess, sys, time
OUT = "/home/user/polymarket-lab/data/rewards_yield_map"
def utc(): return subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout.strip()
t0 = utc(); out = []; cur = None; n = 0
while True:
    args = ["curl", "-s", "-m", "60", "-A", "research-probe/1.0", "-G", "https://clob.polymarket.com/rewards/markets/multi",
            "--data-urlencode", "order_by=rate_per_day", "--data-urlencode", "position=DESC", "--data-urlencode", "page_size=500",
            "-w", "\n%{http_code}"]
    if cur: args += ["--data-urlencode", "next_cursor=" + cur]
    r = subprocess.run(args, capture_output=True, text=True).stdout
    body, code = r.rsplit("\n", 1)
    if code == "429":
        print("429, pause 90 s", file=sys.stderr); time.sleep(90); continue
    if code != "200":
        print("HTTP", code, body[:200], file=sys.stderr); break
    d = json.loads(body); out += d["data"]; n += 1; cur = d.get("next_cursor")
    print(n, len(d["data"]), cur, file=sys.stderr, flush=True)
    if not d["data"] or cur in (None, "LTE=") or n > 60: break
    time.sleep(2)
t1 = utc()
json.dump(out, open(f"{OUT}/reward_markets_new.json", "w"))
json.dump({"start_utc": t0, "end_utc": t1, "pages": n, "rows": len(out)}, open(f"{OUT}/reward_markets_new.meta.json", "w"))
print(t0, t1, len(out))
