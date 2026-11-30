"""For information: daily reward income and daily P&L change of the wallets in data/r3/reward_wallets.json, 15-30 Nov,
from public profile data (data-api /v2/activity type=REWARD, /v2/user-pnl fidelity 1d). 1 request per 2 s, UA
research-probe/1.0; 429 -> pause >= 90 s then 1 request per 5 s; a second 429 stops; 403 stops.
Writes data/rewards_yield_map/wallets/*.json and studies/gaps/rewards_yield_map/out/wallets_daily.csv"""
import datetime as dt, json, os, sys, time, urllib.request, urllib.parse, urllib.error
import pandas as pd

ROOT = "/home/user/polymarket-lab/data"
OUT = ROOT + "/rewards_yield_map/wallets"; RES = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
os.makedirs(OUT, exist_ok=True)
W = json.load(open(ROOT + "/r3/reward_wallets.json"))
S = int(dt.datetime(2026, 11, 15, tzinfo=dt.timezone.utc).timestamp()); E = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp()) - 1
gap = 2.0; n429 = 0


def get(path, q):
    global gap, n429
    url = f"https://data-api.polymarket.com/v2/{path}?" + urllib.parse.urlencode(q)
    while True:
        req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read())
            time.sleep(gap); return d
        except urllib.error.HTTPError as e:
            if e.code == 429:
                n429 += 1
                if gap >= 5.0:
                    print("429 again at 5 s: stop"); sys.exit(2)
                time.sleep(max(90, int(e.headers.get("Retry-After") or 0))); gap = 5.0; continue
            if e.code == 403:
                print("403: stop"); sys.exit(3)
            time.sleep(gap); return None


rows = []
for w in W:
    f = f"{OUT}/{w['w']}.json"
    if not os.path.exists(f):
        acts, cur = [], None
        for _ in range(20):
            q = {"user": w["w"], "type": "REWARD", "start": S, "end": E, "limit": 1000} if cur is None else {"user": w["w"], "type": "REWARD", "start": S, "end": E, "cursor": cur}
            d = get("activity", q)
            if not d:
                break
            acts += d.get("data") or []
            cur = (d.get("pagination") or {}).get("next_cursor")
            if not cur or not d.get("data"):
                break
        pnl = get("user-pnl", {"user": w["w"], "interval": "1m", "fidelity": "1d"})
        json.dump({"acts": [{k: a.get(k) for k in ("type", "timestamp", "usdc_size", "usdcSize", "size")} for a in acts], "pnl": pnl}, open(f, "w"))
    d = json.load(open(f))
    rew = pd.DataFrame(d["acts"])
    if len(rew):
        amt = rew.get("usdc_size", rew.get("usdcSize")).astype(float)
        rew = rew.assign(day=pd.to_datetime(rew.timestamp, unit="s").dt.strftime("%Y-%m-%d"), amt=amt).groupby("day").amt.sum()
    pts = ((d.get("pnl") or {}).get("data") or {}).get("points") or []
    pp = pd.DataFrame(pts)
    if len(pp):
        pp = pp.sort_values("timestamp"); pp["day"] = pd.to_datetime(pp.timestamp, unit="s").dt.strftime("%Y-%m-%d")
        pr = pp.groupby("day")["reward_income"].last().diff() if "reward_income" in pp else None
        pp = pp.groupby("day")["trade_pnl"].last().diff()
    for day in pd.date_range("2026-11-15", "2026-11-30").strftime("%Y-%m-%d"):
        rows.append({"wallet": w["w"], "name": w.get("name"), "day": day, "reward_usd": float(rew.get(day, 0.0)) if len(rew) else 0.0,
                     "trade_pnl_change_usd": float(pp.get(day, float("nan"))) if len(pp) else float("nan"),
                     "reward_income_change_usd": float(pr.get(day, float("nan"))) if (len(pp) and pr is not None) else float("nan")})
R = pd.DataFrame(rows)
R.to_csv(RES + "/wallets_daily.csv", index=False)
print(R.groupby("day")[["reward_usd", "reward_income_change_usd", "trade_pnl_change_usd"]].sum(min_count=1).to_string())
print("wallets", R.wallet.nunique(), "429s", n429)
