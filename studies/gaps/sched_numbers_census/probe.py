"""Readability probe (protocol Data 4): up to 2 scripted GETs per resolution source. Read-only, bodies not executed.
Output: out/probe.json"""
import json, time, urllib.request, urllib.error, ssl, re

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
SRC = {
    "netflix_top10": ["https://top10.netflix.com/", "https://top10.netflix.com/data/all-weeks-global.tsv"],
    "billboard": ["https://www.billboard.com/charts/hot-100/"],
    "spotify_weekly": ["https://charts.spotify.com/charts/view/regional-global-weekly/latest",
                       "https://open.spotify.com/playlist/37i9dQZEVXbNG2KDcFcKOF"],
    "box_office": ["https://www.the-numbers.com/weekend-box-office-chart", "https://www.boxofficemojo.com/weekend/"],
    "ship_transits": ["https://portwatch.imf.org/pages/cb5856222a5b4105adc6ee7e880a1730"],
    "gpu_rental_index": ["https://data.ornn.com/api/public-index/gpu/H100%20SXM/index-history"],
    "home_value_index": ["https://www.parcllabs.com/"],
    "aaa_gas": ["https://gasprices.aaa.com/"],
    "eggs_cpi_avg_price": ["https://api.bls.gov/publicAPI/v1/timeseries/data/APU0000708111"],
    "earnings_beat": ["https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&output=atom",
                      "https://www.businesswire.com/newsroom"],
    "company_operating": ["https://hitsdailydouble.com/sales_plus_streaming"],
    "crypto_etf_flows": ["https://farside.co.uk/btc/"],
    "eia_crude": ["https://ir.eia.gov/wpsr/wpsrsummary.pdf"],
    "mortgage_pmms": ["https://www.freddiemac.com/pmms"],
    "cdc_measles": ["https://www.cdc.gov/measles/data-research/index.html"],
}
ctx = ssl.create_default_context(cafile="/root/.ccr/ca-bundle.crt")
out = {}
for fam, urls in SRC.items():
    out[fam] = []
    for u in urls:
        rec = {"url": u}
        t0 = time.time()
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"})
            with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
                body = r.read(400_000)
                rec.update(status=r.status, ttfb=round(time.time() - t0, 2),
                           headers={k: v for k, v in r.headers.items() if k.lower() in ("server", "cache-control", "age", "x-cache", "cf-cache-status", "content-type", "last-modified", "expires")},
                           bytes=len(body))
                txt = body.decode("utf-8", "ignore")
                rec["bot_wall"] = bool(re.search(r"cf-chl|captcha|Just a moment|Access Denied|enable JavaScript", txt, re.I))
                rec["n_digits_groups"] = len(re.findall(r"\d[\d,.]{2,}", txt))
                rec["snippet"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", txt))[:200]
        except urllib.error.HTTPError as e:
            rec.update(status=e.code, ttfb=round(time.time() - t0, 2), headers={k: v for k, v in e.headers.items() if k.lower() in ("server", "cf-mitigated", "cache-control")})
        except Exception as e:  # noqa
            rec.update(status=None, error=str(e)[:150])
        out[fam].append(rec)
        print(fam, rec.get("status"), rec.get("ttfb"), rec.get("headers", {}).get("Server") or rec.get("headers", {}).get("server"), rec.get("bytes"), rec.get("bot_wall"), u[:70], flush=True)
        time.sleep(0.5)
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/sched_numbers_census/out/probe.json", "w"), indent=1)
