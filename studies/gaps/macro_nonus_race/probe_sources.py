"""Part 2 of protocol.md: scripted reads of non-US publishers from this sandbox (Chicago egress via the lab proxy).
3 plain GETs + 1 cache-busting GET per URL, round-robin (same URL >= 2 s apart). Output: out/probe.json (small)."""
import json, time, statistics
import requests

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
U = [
    # (publisher, role, url)
    ("ONS", "UK CPI bulletin, current (latest)", "https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/latest"),
    ("ONS", "UK CPI bulletin, October 2026", "https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/october2026"),
    ("ONS", "UK CPI bulletin, NEXT (Nov 2026, due 16 Dec)", "https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/november2026"),
    ("ONS", "UK GDP first quarterly estimate, latest", "https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpfirstquarterlyestimateuk/latest"),
    ("ONS", "ONS API (beta) datasets", "https://api.beta.ons.gov.uk/v1/datasets?limit=1"),
    ("BoE", "MPC summary, November 2026", "https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes/2026/november-2026"),
    ("BoE", "MPC summary, NEXT (December 2026, due 17 Dec)", "https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes/2026/december-2026"),
    ("StatCan", "The Daily, indicators (Canada GDP rules source)", "https://www150.statcan.gc.ca/n1/dai-quo/ind1-eng.htm"),
    ("StatCan", "The Daily, NEXT article (LFS, 4 Dec)", "https://www150.statcan.gc.ca/n1/daily-quotidien/261204/dq261204a-eng.htm"),
    ("StatCan", "The Daily, past article (Canada GDP Aug, 30 Oct)", "https://www150.statcan.gc.ca/n1/daily-quotidien/261030/dq261030a-eng.htm"),
    ("BoC", "Rate announcement, October 2026", "https://www.bankofcanada.ca/2026/10/fad-press-release-2026-10-28/"),
    ("BoC", "Rate announcement, NEXT (9 Dec)", "https://www.bankofcanada.ca/2026/12/fad-press-release-2026-12-09/"),
    ("BoC", "Valet API, target rate", "https://www.bankofcanada.ca/valet/observations/V39079/json?recent=1"),
    ("ECB", "Press releases by date 2026", "https://www.ecb.europa.eu/press/pr/date/2026/html/index.en.html"),
    ("ECB", "ECB data API, deposit facility rate", "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?lastNObservations=1&format=jsondata"),
    ("ECB", "Press RSS", "https://www.ecb.europa.eu/rss/press.html"),
    ("Eurostat", "Euro indicators page", "https://ec.europa.eu/eurostat/web/euro-indicators"),
    ("Destatis", "Press releases", "https://www.destatis.de/EN/Press/_node.html"),
    ("RBA", "Media releases 2026", "https://www.rba.gov.au/media-releases/2026/"),
    ("RBA", "Cash rate table F1.1 CSV", "https://www.rba.gov.au/statistics/tables/csv/f1.1-data.csv"),
    ("RBNZ", "OCR decisions page", "https://www.rbnz.govt.nz/monetary-policy/official-cash-rate-decisions"),
    ("SNB", "Monetary policy decisions", "https://www.snb.ch/en/the-snb/mandates-goals/monetary-policy/decisions"),
    ("BoJ", "Statements on monetary policy 2026", "https://www.boj.or.jp/en/mopo/mpmdeci/state_2026/index.htm"),
    ("ESRI (Japan)", "GDP quick estimates", "https://www.esri.cao.go.jp/en/sna/sokuhou/sokuhou_top.html"),
    ("NBS China", "Press releases", "https://www.stats.gov.cn/english/PressRelease/"),
    ("Bank of Russia", "Key rate press releases", "https://www.cbr.ru/eng/press/keypr/"),
    ("Bank of Israel", "Press releases", "https://www.boi.org.il/en/communication-and-publications/press-releases/"),
    ("Banxico", "Home", "https://www.banxico.org.mx/"),
    ("BCCh", "Home (EN)", "https://www.bcentral.cl/en/"),
    ("INDEC", "Home", "https://www.indec.gob.ar/"),
    ("IBGE", "Home (EN)", "https://www.ibge.gov.br/en/"),
    ("INEGI", "Home", "https://www.inegi.org.mx/"),
    ("BCB", "SGS API, Selic target (series 432)", "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"),
    ("BoK", "Home (EN)", "https://www.bok.or.kr/eng/main/main.do"),
    ("RBI", "Press releases", "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx"),
    ("SARB", "MPC statements", "https://www.resbank.co.za/en/home/publications/statements/mpc-statements.html"),
    ("Polymarket", "CLOB /time (reference)", "https://clob.polymarket.com/time"),
]
KEEP = ("age", "cache-control", "expires", "last-modified", "etag", "cf-cache-status", "x-cache", "server", "via",
        "x-served-by", "x-cache-hits", "akamai-cache-status", "x-varnish", "content-type", "cf-ray", "x-amz-cf-pop")
s = requests.Session(); s.headers["User-Agent"] = UA
res = {u: {"publisher": p, "role": r, "url": u, "tries": []} for p, r, u in U}
for rnd in range(4):
    for p, r, u in U:
        params = {"_": str(int(time.time() * 1000))} if rnd == 3 else None
        t0 = time.time()
        try:
            resp = s.get(u, params=params, timeout=12, stream=True, allow_redirects=True)
            ttfb = resp.elapsed.total_seconds()
            body = resp.content
            tot = time.time() - t0
            res[u]["tries"].append({"bust": rnd == 3, "status": resp.status_code, "ttfb": round(ttfb, 3), "total": round(tot, 3),
                                    "len": len(body), "final_url": resp.url if resp.url != u else None,
                                    "redirects": [h.status_code for h in resp.history],
                                    "h": {k.lower(): v for k, v in resp.headers.items() if k.lower() in KEEP}})
        except Exception as e:
            res[u]["tries"].append({"bust": rnd == 3, "err": repr(e)[:160], "total": round(time.time() - t0, 3)})
        time.sleep(0.25)
for v in res.values():
    ok = [t for t in v["tries"] if "status" in t]
    v["statuses"] = [t.get("status", "ERR") for t in v["tries"]]
    v["ttfb_med"] = round(statistics.median([t["ttfb"] for t in ok]), 3) if ok else None
    v["ttfb_range"] = (min(t["ttfb"] for t in ok), max(t["ttfb"] for t in ok)) if ok else None
    v["ages"] = [t["h"].get("age") for t in ok]
    v["cdn"] = sorted({t["h"].get("server", "") for t in ok})
    v["cache_control"] = sorted({t["h"].get("cache-control", "") for t in ok})
    v["cache_status"] = [t["h"].get("cf-cache-status") or t["h"].get("x-cache") or t["h"].get("akamai-cache-status") for t in ok]
json.dump({"run_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "egress": "sandbox (Chicago) via lab proxy",
           "urls": list(res.values())}, open("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out/probe.json", "w"), indent=1)
print("done")
