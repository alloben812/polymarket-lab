## Hosts touched and requests

User-Agent `research-probe/1.0` throughout. At most one request per 2 s per host (10 s on `climate.copernicus.eu`, whose robots.txt asks for `Crawl-delay: 10`). No 429 anywhere. The only 403 was on `api.github.com` (first path, proxy message), which was then never requested again.
Request log: `data/r01_era5_gistemp/request_log.tsv` (git-ignored; the first 8 lines are hand-entered counts of the curl requests made before the Python helper existed).

| host | requests | robots.txt | terms | notes |
|---|---|---|---|---|
| pulse.climate.copernicus.eu | 7 (all 200) | `Allow: /` | credits, FAQ and about pages are single-page shells (no terms text); the app code named the data host | page shell, 3 sub-pages, stylesheet (by mistake), app script |
| sites.ecmwf.int | 4 (3 x 200, robots 404) | none (404) | via `www.ecmwf.int/en/terms-use`: public content CC BY 4.0; data header CC-BY-4.0 | status JSON, monthly CSV, daily CSV (one download of each) |
| www.ecmwf.int | 2 (200) | no restriction on `/en/terms-use` | read | robots.txt, terms page |
| climate.copernicus.eu | 8 (200) | `Crawl-delay: 10`, no disallow on bulletin pages | data-protection page: reproduction authorised with source acknowledged | home, privacy, bulletin list, Oct 2026 bulletin (+1 HEAD), Sep 2025 bulletin, one news page; no bulletin date found |
| raw.githubusercontent.com | 4 (3 x 200, robots 404) | none (404) | GitHub Acceptable Use Policies read on `docs.github.com` | `datasets/global-temp` monthly.csv; `Volgat/nasa-jukebox-2026` README and gistemp_monthly.csv |
| docs.github.com | 2 (200) | `User-agent: *` with no disallow | the page itself | robots.txt, acceptable use policies |
| api.github.com | 2 (403, 403) | n/a | n/a | proxy refusal; host treated as dead; nothing used from it |
| gamma-api.polymarket.com | 22 (200) | allowed without check (round 2 rules) | n/a | public-search (events with markets), one event read for Part B |
| clob.polymarket.com | 229 (200) | allowed without check | n/a | `prices-history`: 226 Yes tokens, plus 3 early test calls |

Never requested: `data.giss.nasa.gov`, `api.weather.gov`, `bls.gov`, `api.bls.gov`, ESPN, LiveScore, 365Scores, BBC, SofaScore, FotMob, Flashscore. One web-search call was used to find the republications of the GISS table (a search, not a request to a data host). No logins, keys or accounts; the proxy's
environment tokens were not used.

## Deviations and open points against the protocol

- Bulletin dates could not be read from the C3S pages, so the protocol's fallback entry (planned GISS date minus 3 days) is used for all 43 ladders, with the 10th of the following month as the planned-date proxy and 12:00 UTC as the hour (frozen in NOTES_IMPL before any number).
- "One download" of ERA5 was read as one download per series: monthly and daily CSV (two files, one host). The daily file is used only in Part B.
- The GISTEMP monthly table was never requested from GISS; two public copies were used (the revised table, not a vintage). The coordinator's alternative (bucket midpoints) is reported as a second residual SD.
- Prices are `prices-history` prints (tape result); no recorded books exist for these entry times.
- Nothing in the frozen files was edited; thresholds and the decision rule are applied as written.

## Hashes (`date -u`)

Start 2026-12-01 00:11:58 UTC, end 2026-12-01 00:35:39 UTC:

```
127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8  round2/COMMON.md          (start and end)
54723c8d07a970fab5e6e2bc09fc5682a0475ee252cd794c585432ea33f12b33  round2/r01_era5_gistemp/protocol.md   (start and end)
1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38  round1/COMMON.md          (start and end)
cff68d75caee6eecadf01e166a8a61aa38260a96700b509ceb9361952ffd369f  NOTES_IMPL.frozen.md (00:22:57 UTC; NOTES_IMPL.md is byte-identical)
```

Disk: `data/r01_era5_gistemp/` about 11 MB (raw downloads, price histories, event JSON); nothing of other studies touched or deleted.
