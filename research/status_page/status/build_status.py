"""Build the owner's status page from data files.
usage: python3 build_status.py <stamp 'DD.MM, HH:MM'>
inputs next to this file: status_data.json, cloud_rows.json; ../codex-status.json; ../reward_market_rows.json"""
import sys, json, datetime as dt
stamp = sys.argv[1]
d = json.load(open("status_data.json", encoding="utf-8"))
cloud = json.load(open("cloud_rows.json", encoding="utf-8"))
cx = json.load(open("../codex-status.json", encoding="utf-8"))
rows = json.load(open("../reward_market_rows.json", encoding="utf-8"))
def bel(u):
    if not u: return ""
    return (dt.datetime.fromisoformat(u.replace("Z", "+00:00")) + dt.timedelta(hours=1)).strftime("%H:%M")
PILL = {"идёт": "run", "сдана": "ok", "ждёт данных": "wait", "взята": "wait"}
fresh = []
for c in cloud:
    fresh.append({"who": "облако", "title": c["what"], "src": c["source"], "taken": c["taken"], "state": c["pill"], "label": c["state"], "detail": c["detail"]})
new = [t for t in cx["tasks"] if t.get("is_new")]
new.sort(key=lambda t: t.get("accepted_utc") or "", reverse=True)
for t in new:
    st = t.get("state", ""); p = PILL.get(st, "wait")
    label = "сдано " + bel(t.get("submitted_utc")) if st == "сдана" and t.get("submitted_utc") else ("сдано" if st == "сдана" else st)
    det = (t.get("counter") or "").replace(" ", " ")
    if st != "сдана" and t.get("expected"): det += ". " + t["expected"].replace(" ", " ")
    fresh.append({"who": "Astra", "title": t["title"], "src": ("моё сообщение " + bel(t.get("source_utc"))) if t.get("source_utc") else "журнал",
                  "taken": ("взято " + bel(t.get("accepted_utc"))) if t.get("accepted_utc") else "", "state": p, "label": label, "detail": det})
FAM = {'elections': 'выборы', 'economics': 'экономика', 'finance-other': 'финансы', 'culture-other': 'культура', 'geopolitics': 'геополитика', 'counters': 'счётчики', 'finance-earnings': 'отчётность', 'weather-temperature': 'погода', 'tech-ai': 'технологии', 'politics': 'политика', 'esports-cs2-other': 'киберспорт', 'esports-lol-other': 'киберспорт', 'esports-dota2-other': 'киберспорт', 'mma-futures': 'бои', 'crypto-level': 'крипто', 'crypto-other': 'крипто', 'sports-other': 'спорт', 'ornn-gpu': 'цены GPU', 'nfl-futures': 'NFL', 'nba-futures': 'NBA', 'cfb-futures': 'студ. футбол', 'soccer-top-futures': 'футбол', 'soccer-other-futures': 'футбол', 'mentions': 'упоминания', 'culture-awards': 'премии', 'tennis-futures': 'теннис', 'finance-prices': 'цены', 'weather-other': 'погода', 'other': 'прочее', 'unknown': '—'}
alive = [r for r in rows if r['rate_today'] >= 20 and r['net_day'] > 0 and not r['closed']]
alive.sort(key=lambda r: -r['net_day'])
def comp(c): return 'пусто' if c < 1 else ('почти пусто' if c < 10 else ('мало' if c < 100 else 'есть'))
markets = [{"q": r['q'], "fam": FAM.get(r['fam'], r['fam']), "pool": round(r['rate_today']), "msz": round(r['msz']), "net": round(r['net_day'], 1), "comp": comp(r['comp'])} for r in alive[:40]]
def bel_full(u):
    if not u: return ""
    return (dt.datetime.fromisoformat(u.replace("Z", "+00:00")) + dt.timedelta(hours=1)).strftime("%d.%m, %H:%M")
live = None
rc = cx.get("reward_candidates")
if rc:
    LF = ("question", "daily_rate_usd", "observed_competitor", "quote_share", "estimated_daily_reward_usd", "collateral_usd")
    bas = (rc.get("basket") or {}).get("rows") or []
    bas_ids = {r.get("condition_id") for r in bas}
    def lrow(r, top=False):
        o = {k: r.get(k) for k in LF}
        if top:
            o["mark"] = "basket" if r.get("condition_id") in bas_ids else ("pass" if r.get("meets_basket_filters") else "fail")
        return o
    sm = rc.get("summary") or {}
    live = {"snapshot": bel_full(rc.get("snapshot_minute_utc")),
            "summary": {k: sm.get(k) for k in ("rate_ge_20", "zero_markets", "zero_pool_usd_day", "lt10_markets", "lt10_pool_usd_day", "zero_open_markets", "zero_open_basket_eligible_markets", "zero_open_basket_eligible_pool_usd_day")},
            "basket": [lrow(r) for r in bas], "top20": [lrow(r, True) for r in (rc.get("top20_open") or rc.get("top20") or [])]}
data = {"live": live, "stamp": stamp, "lead": d["lead"], "stages": d["stages"], "concl": d["concl"], "now": d["now"], "you": d["you"], "cands": d["cands"], "fresh": fresh,
        "markets": markets, "markets_total": len(alive), "markets_sum": round(sum(r['net_day'] for r in alive)),
        "astra_journal": bel((cx.get("journal") or {}).get("last_read_utc"))}
tpl = open("template.html", encoding="utf-8").read()
out = tpl.replace("/*__DATA__*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
open("status.html", "w", encoding="utf-8").write(out)
print("built: plan items", sum(len(s["items"]) for s in data["stages"]), "| fresh", len(fresh), "| markets", len(markets), "| bytes", len(out.encode()))
