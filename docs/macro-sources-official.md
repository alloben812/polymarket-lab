# Official machine routes for scheduled macro numbers (BLS, BEA, Fed, Census, Treasury, FRED; ONS, Eurostat, StatCan)

Written 2026-11-30 from this sandbox (Chicago egress through the agent proxy). Scope: legitimate, documented routes
only: APIs, bulk files, feeds, e-mail and social channels, lock-ups. No accounts, keys or sign-ups were created; every
site got a handful of requests. Agency pages were read on 2026-11-30 unless a date says otherwise; a page's own
"last modified" date is given where it shows one. Statements from an agency about its own systems are labelled
"(agency)"; measurements made here are labelled "(measured)". Lab rule reminder (AGENTS.md, hard rule 1): any API key
or registration below (BLS v2 key, BEA UserID, Census key, FRED key) needs the owner's written word first.

Context: `studies/gaps/econ_release_sniper/results.md` assumes the number can be read within ~1 s of the scheduled
second; the tape there says nothing stale trades before block +4 s on BLS/BEA releases and the main wave is block
+6..+9 s (blocks lag matches 1-3 s).

## Bottom line by release

| release (Dec 2026, UTC) | fastest legitimate official machine route | documented update time | expected delay (what we know) | verdict |
|---|---|---|---|---|
| JOLTS, BLS, Tue 1 Dec 15:00 | BLS Public Data API (v2 with free key, or v1 keyless for a 25-query test) | not documented to the second; only "when we publish ... we update our databases" (agency) and an old 2013 v1 note "one day lag" (agency, page last modified 2020) | unknown; at 1 query/s polling, detection = API flip lag + 0-1 s + ~0.3 s round trip | measure on 1 Dec with v1 keyless (plan below) |
| Employment Situation, BLS, Fri 4 Dec 13:30 | same | same | same | measure on 4 Dec |
| CPI, BLS, Thu 10 Dec 13:30 | same | same | same | decide after 1 and 4 Dec |
| FOMC statement, Fed Board, Wed 9 Dec 19:00 | statement page at its predictable URL, then `press_monetary.xml` | not documented | the last three Board web artifacts carry Last-Modified 12-18 s after the scheduled second (measured); news agencies get the statement at T+0 through the Fed press lock-up | official web route very likely loses to wires by 10+ s; do not race it, measure only |
| PCE and GDP, BEA, Wed 23 Dec 13:30 | release page HTML on bea.gov (the API needs a UserID and BEA discourages polling it for data not yet updated) | API "on the same release schedule as other published sources" (agency), no second given | page: fresh at Age 0 with a varying query string (earlier measurement); RSS: last rebuilt ~137 s after 8:30 on 25 Nov (measured) | page route is plausible at <=1 request/s; markets are thin |
| Census indicators (retail sales, durable goods, housing starts) | Census Data API (key now mandatory, measured) or release pages | not documented | unknown | no Polymarket event in the December list; skip |
| Treasury auctions, fiscal data | TreasuryDirect `TA_WS` JSON (keyless, measured) and Fiscal Data API (keyless, measured) | not checked | unknown | no market in the December list; skip |
| FRED / ALFRED (secondary) | FRED API (key required) or keyless `fredgraph.csv` | none promised | Last-Modified of five release series: +11 min to +2 h 13 min after release (measured, upper bounds); CDN max-age 74-506 s | not a race route; use for cross-checks |
| Canada GDP, StatCan, Mon 30 Nov 13:30 | WDS REST API, keyless | "Data updates will be available every business day at 8:30 am" (agency) | not measured at the second (probe prepared, not run); pre-release the vector answers "not released yet" (measured) | best-documented official route of all; measure at a later 8:30 release |

Main consequences for the lab:

1. **No lock-up exists any more for BLS, BEA or Census.** The Labor Department ended its lock-up permanently on
   3 June 2020 (Federal Register 85 FR 31810, 27 May 2020); BEA and Census suspended theirs on 16 March 2020 "until
   further notice" and no reinstatement was found. So for BLS and BEA numbers, news agencies also read the agency's
   public site at the scheduled second. The phrase in `results.md` ("BLS/BEA/Fed news-agency lock-ups ... deliver the
   number at T + 0") is out of date for BLS and BEA; it still holds for the Fed (press lock-up with Fed-controlled
   transmission lines, see Fed section). Pre-release copies go only to the President via the CEA chair (OMB
   Statistical Policy Directive 3) and, at BEA, to Commerce policy officials up to 30 minutes ahead in a secure room
   with no external communication (agency).
2. **For BLS the only legitimate machine route is the Public Data API.** Release pages, RSS feeds and the LABSTAT
   bulk files all answer scripted requests with 403 from Akamai (measured today, also for the RSS feeds). BLS's own
   policy calls access "multiple times per second" excessive and says it may block robots in real time; its API rate
   limit is 50 requests per 10 s and 500 queries a day with a free key. Polling the API once a second around the
   release second stays inside every published limit.
3. **Whether the BLS race survives depends on one unmeasured number: how many seconds after 8:30:00 (10:00:00 for
   JOLTS) the API returns the new period.** BLS does not document it. If it flips within ~1 s, a 1 Hz poller sees the
   number at about T+0.3..1.3 s, which on the tape is still ahead of the first stale print (block +4 s). If it lags
   by tens of seconds or minutes, the BLS race is closed for legitimate players and the lead should be dropped.
4. **FOMC via the Board's website is a losing race.** Wires deliver from the lock-up at T+0; the Board's statement page
   and PDF for 28 Oct carry Last-Modified 18:00:18 GMT (18 s after 2:00 p.m. EDT), the minutes page 19:00:12 GMT
   (+12 s), and the RSS feeds were last rebuilt +15 s and +17 s after their release minutes. Whether an earlier
   version of the page was already visible must be measured, but the file times point to the site trailing the wires
   by 10-20 s on a market (`fed-decision-in-december`) that is the most competed one in the list.

## Measurements made today (2026-11-30, 12:15-12:25 UTC, 1-3 requests per URL)

| URL | result | headers that matter |
|---|---|---|
| `www.bls.gov/feed/cpi.rss`, `/feed/empsit.rss` | 403 Access Denied, AkamaiGHost | `no-cache, no-store` |
| `download.bls.gov/pub/time.series/cu/cu.data.0.Current` (LABSTAT bulk) | 403, AkamaiGHost | `no-cache, no-store` |
| `www.bls.gov/robots.txt` | 403 | - |
| `api.bls.gov/publicAPI/v2/timeseries/data/CUSR0000SA0` (no key) | 200 with `REQUEST_NOT_PROCESSED`: "daily threshold for total number of requests allocated to the user with registration key has been reached" | `max-age=0, no-cache, no-store`; `server-timing: cdn-cache; desc=MISS`, origin 16 ms |
| `api.bls.gov/publicAPI/v1/timeseries/data/` POST, 3 series (no key) | 200 `REQUEST_SUCCEEDED` in 0.53 s; CPI-U SA Oct 2026 337.476, payrolls Oct 159293 (P), JOLTS openings Sep 7523 (P); each carries `"latest":"true"` | `no-cache, no-store`, CDN MISS: always served from origin |
| `apps.bea.gov/rss/rss.xml` | 200; items carry `pubDate` = scheduled time (e.g. "Wed, 25 Nov 2026 08:30:00 EST") | `Last-Modified: Wed, 25 Nov 2026 13:32:17 GMT` = 08:32:17 EST, i.e. last rebuild 137 s after the 8:30 releases (GDP second estimate and PCE) |
| `apps.bea.gov/api/data?method=GETDATASETLIST` (no UserID) | 200, empty body | - |
| `www.bea.gov/news/2026/personal-income-and-outlays-october-2026` | 200 | `max-age=60, public`, Varnish, Age 18 |
| `www.bea.gov/sites/default/files/2026-11/pi1026.pdf` | 200 | `Last-Modified: Wed, 25 Nov 2026 12:10:24 GMT` = 07:10 EST: the PDF was placed 80 min before release (so files are pre-staged and access-gated) |
| `www.federalreserve.gov/feeds/press_monetary.xml` | 200; item `pubDate` for the 28 Oct statement is "Wed, 28 Oct 2026 18:00:00 GMT" (the scheduled time, not the posting time) | Cloudflare HIT, Age 4; `Last-Modified: Tue, 24 Nov 2026 19:00:17 GMT` (+17 s after a 2:00 p.m. EST release) |
| `www.federalreserve.gov/feeds/press_all.xml` | 200 | HIT, Age 1; `Last-Modified: Wed, 25 Nov 2026 20:00:15 GMT` (+15 s after a 3:00 p.m. EST release) |
| `.../pressreleases/monetary20261028a.htm` and `.../files/monetary20261028a1.pdf` (28 Oct statement) | 200 | both `Last-Modified: Wed, 28 Oct 2026 18:00:18 GMT` (+18 s after 2:00 p.m. EDT) |
| `.../monetarypolicy/fomcminutes20261028.htm` (minutes released 18 Nov) | 200 | `Last-Modified: Wed, 18 Nov 2026 19:00:12 GMT` (+12 s) |
| `www.federalreserve.gov/robots.txt` | 404 (no robots rules) | - |
| `api.census.gov/data/timeseries/eits/marts?...` (no key) | 302 to `api.census.gov/data/missing_key.html` | keyless access is gone |
| `www.census.gov/robots.txt` | 200 | `Crawl-delay: 15` for `*`, 3 for some agents |
| `api.fiscaldata.treasury.gov/.../auctions_query` | 200 JSON, no key | Cloudflare DYNAMIC |
| `www.treasurydirect.gov/TA_WS/securities/announced?format=json` | 200 JSON, no key | - |
| `api.stlouisfed.org/fred/series?...` (no key) | 400 "Variable api_key is not set" | - |
| `fred.stlouisfed.org/graph/fredgraph.csv?id=...` (no key) | 200 CSV | `cache-control: public, max-age` 74-506 s; Last-Modified: PAYEMS Fri 6 Nov 15:43:20 GMT (+2 h 13 min after 13:30), CPIAUCSL Tue 10 Nov 14:12:46 (+42.8 min), JTSJOL Tue 3 Nov 15:10:46 (+10.8 min after 15:00), PCEPI Wed 25 Nov 13:42:50 (+12.8 min), GDPC1 Wed 25 Nov 13:57:22 (+27.4 min). Last-Modified is the last write, so first availability was no later than these times |
| `api.beta.ons.gov.uk/v1/datasets?limit=1` | 200 | Cloudflare HIT, Age 2707 s: the ONS API itself is CDN-cached |
| Eurostat dissemination API `.../data/prc_hicp_manr?...` | 200 JSON-stat with an `updated` field | - |
| StatCan WDS `getAllCubesListLite`, `getChangedCubeList/2026-11-27` | 200, no key; change list gives `releaseTime` per table | `max-age=1800` on list methods |
| StatCan WDS `getDataFromVectorsAndLatestNPeriods` for Canada GDP vector 65201210, 12:19 UTC | 200 `{"message":"The product is not released yet"}` | `no-cache, no-store`: the table is locked before 8:30 ET |

Local clock agreed with the Date headers of three servers to within the 1 s resolution of those headers.
Interpretation limits: a Last-Modified time is when the file was last written; it shows that the file content we see
did not exist earlier, not that no earlier version was visible.

## BLS (JOLTS, Employment Situation, CPI, PPI)

Routes and what BLS says (all agency, read 2026-11-30):

- **Website.** "Our economic news releases appear on our homepage within seconds of their official release time."
  PFEIs (CPI, Employment Situation, PPI, ...) at 8:30 a.m. ET, non-PFEI (JOLTS) at 10:00 a.m. ET.
  (`bls.gov/about-bls/dissemination.htm`, last modified 28 Aug 2026.) Scripted access: 403 (measured).
- **Databases and API.** "When we publish economic news releases, we update our databases, which you can access
  through our data retrieval tools" (same page): no second given. The only API timing statement found is a 2013
  addendum for v1: "There is a one day lag between published data and its availability for retrieval from the API"
  (`bls.gov/bls/api_features.htm`, last modified 5 Oct 2020); it predates v2 and the current dissemination page, and the
  2020 DOL notice says data are available "immediately upon their 8:30AM Eastern Time release through the Web and other
  sources". Treat the real lag as unknown until measured.
- **API limits** (`bls.gov/developers/api_faqs.htm`): v2 requires registration (free e-mailed key, renew yearly);
  registered 500 queries/day, 50 series/query; unregistered 25 queries/day, 25 series/query; "50 requests per 10
  seconds" for both. Terms (`bls.gov/developers/termsOfService.htm`, last modified 30 Aug 2023): use "may be subject to
  certain limitations"; access "may be permanently or temporarily blocked" if a user tries to exceed or get around
  limits. Today the keyless v2 quota was already used up for the sandbox's shared egress IP (measured), while keyless v1
  still answered: the keyless quota is per IP, so it must be measured from the lab's own server, not this sandbox.
- **Robot policy** (`bls.gov/bls/pss.htm`, last modified 5 May 2023): "excessive robot activity on BLS websites is
  prohibited"; BLS "will block robots that access the website in any way that BLS considers excessive or malicious",
  examples include attempts to "access or download survey information multiple times per second"; BLS may block robots
  "that do not contain information that can be used to contact the owner"; "Blocking may occur in real time"; robots
  hitting a BLS IP address instead of the official URL "are at risk of not receiving data promptly at prescribed times".
  Note for the owner: the contact-information clause means a legitimate client should identify itself (a project
  contact in the User-Agent). We did not put any personal data into requests; choosing a contact is the owner's call.
- **E-mail** alerts (subscriptions page) and **social** posts on X, Threads and Bluesky: links to every release (agency);
  no timing promise. Not usable as a sub-second source; reading X by machine is a paid API (covered by the vendor
  notes, not here).
- **Lock-up:** none since 3 June 2020 (85 FR 31810; BLS notice "discontinuing Department of Labor media lockup
  effective June 3").

Fastest legitimate route: one POST to `api.bls.gov/publicAPI/v2/timeseries/data/` per second carrying every series the
markets resolve on (CPI: CUSR0000SA0, CUUR0000SA0, CUSR0000SA0L1E, CUUR0000SA0L1E; jobs: CES0000000001, LNS14000000;
JOLTS: JTS000000000000000JOL), from T-5 s to about T+60 s, then stop: about 70 of the 500 daily queries, 1 request/s,
well under 50 per 10 s. Caveats: (a) 1 Hz adds 0-1 s (mean 0.5 s) to detection; going faster would cross BLS's
"multiple times per second" line and is not proposed; (b) markets resolve on one-decimal figures printed in the
release (e.g. U-3 rate, CPI m/m one decimal); the API gives index levels, so the program must reproduce the release
table exactly (BLS computes CPI percent changes from the three-decimal indexes, which the API returns, and publishes
them to one decimal: BLS Q&A on three-decimal indexes, 2007; check the parser against past releases before use); (c) a key needs the owner's word.

## BEA (PCE, GDP)

- **Release procedures** (memo "Security and Release Procedures", 19 Dec 2025, `bea.gov/system/files/2025-12/...`):
  schedule fixed in advance; pre-release to the President via the CEA chair; Commerce officials up to 30 min before in a
  secure environment with no external communication; in "extremely limited situations" embargoed copies to officials or
  news media no more than 30 min ahead for a PFEI, logged by name. "Authorized BEA employees responsible for
  disseminating the Data Application Programming Interface (API) follow the strict procedures for all news releases."
  Lock-ups for the press suspended since 16 March 2020 (Census press release CB20-RTQ.07; BEA PDF of the same date).
- **API** (BEA API User Guide dated 20 April 2026): requires a 36-character UserID obtained by registering name and
  e-mail; throttling at 100 requests/min, 100 MB/min, 30 errors/min, then HTTP 429 with Retry-After (timeout currently
  one minute). "The release of all updated API data is on the same release schedule as other published sources of BEA
  data (e.g. Interactive Tables). Automating API retrievals to obtain data that has not been updated is discouraged."
  That sentence argues against polling the API around the release second.
- **Website:** release pages behind Varnish `max-age=60` (measured); earlier study measured Age 0 with a varying query
  string. Files are pre-staged (the PCE PDF was written at 07:10 EST for an 8:30 release, measured) and gated until the
  release time. Using a varying query string defeats the CDN cache; it is not a protection, but at more than ~1 request/s
  it shifts load onto BEA's origin and should be kept to a few requests around the second.
- **RSS** `apps.bea.gov/rss/rss.xml`: item `pubDate` is the scheduled time; the file itself was last rebuilt 137 s after
  the 25 Nov releases (measured). Not a race source.
- robots.txt on www.bea.gov and apps.bea.gov: no crawl-delay (measured).

Fastest legitimate route: the release HTML at its URL (pattern `bea.gov/news/<year>/personal-income-and-outlays-<month>-<year>`),
a few requests around T. Delay must be measured on 23 Dec. The PCE markets are thin (0-3K volume), so the value of this
measurement is low.

## Federal Reserve Board (FOMC statement)

- No API for policy statements. Channels (`federalreserve.gov/feeds/feeds.htm`): RSS `press_monetary.xml`,
  `press_all.xml`, `prates.xml`; e-mail subscriptions; social accounts. No statement on feed update timing or polling.
  No robots.txt (404, measured). No terms on automated access were found (the archived disclaimer only says use implies
  consent to monitoring).
- **Lock-up:** the Board runs a press lock-up for FOMC decisions with "transmission of the news ... over data lines
  controlled by the central bank" (AP report of the 2013 change, via MPR News, 25 Oct 2013); the Board's Inspector
  General reviewed the lock-up room in 2015-2016 (OIG report, April 2016; the embargo application was dropped on
  21 Aug 2015). Reuters' account of the lock-up describes communications cut before 2 p.m. and filing at the release
  time. Current-year rules are not published; treat "wires at T+0" as the working assumption.
- **Timing evidence (measured):** statement page and PDF for 28 Oct: Last-Modified +18 s; minutes page 18 Nov: +12 s;
  RSS files +15 s and +17 s. The RSS item `pubDate` is the scheduled minute, so it says nothing about posting time.
  Cloudflare also serves the RSS with Age 1-4 s (earlier and today's measurement).

Fastest legitimate official route: the statement URL `federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm`
(pattern confirmed by the 28 Oct release). Expected delay from the file times: roughly T+12..18 s, against wires at T+0.
The official web route is not a race route for the FOMC market; measure it anyway on 9 Dec (plan below) because the
answer settles the question.

## Census Bureau

- Census Data API: "all data queries to the Census Data API now require an API key" (census.gov developer page, via
  search, read 2026-11-30); confirmed by the keyless redirect to `missing_key.html` (measured). Economic indicators sit
  under `api.census.gov/data/timeseries/eits/...` (marts, m3, advm3, resconst, ...). No update-time statement found.
- Lock-ups suspended since 16 March 2020 (CB20-RTQ.07, page last revised 8 Oct 2021).
- robots.txt: `Crawl-delay: 15` for generic agents (measured), which is a strong hint against second-level polling of
  www.census.gov pages.
- No December Polymarket event depends on a Census number (per the calendar in `results.md`). Skip.

## Treasury

- Fiscal Data API (`api.fiscaldata.treasury.gov`) and TreasuryDirect `TA_WS` JSON answer without a key (measured).
  Auction-result timing was not researched: no Polymarket market in the December list depends on it.

## FRED and ALFRED (Federal Reserve Bank of St. Louis), secondary route

- API requires a key ("Your FRED API implementation must use this key"; terms at `fred.stlouisfed.org/docs/api/terms_of_use.html`);
  the terms allow the Bank to "impose or adjust the limit on the amount of bandwidth" and forbid use that "adversely
  impacts the stability" of its servers; no timeliness warranty. `fred/series/updates` lists series by update time on
  FRED's server; no push or stream.
- Measured lag: five release series last written 10.8 min to 2 h 13 min after their releases, CDN max-age up to ~8 min.
  FRED and ALFRED (same pipeline, vintages) are a cross-check and an archive, not a race source.

## Outside the US (brief)

- **Statistics Canada** WDS: keyless; "Data updates will be available every business day at 8:30 am Eastern Standard
  Time"; between midnight and 8:30 certain methods do not return data; tables can be "locked and unavailable while they
  are being updated" (HTTP 409); limits 50 requests/s per server and 25 requests/s per IP (WDS user guide). This is the
  only agency here that documents the update second and a per-second limit. Media lock-ups exist for some StatCan
  releases (not re-checked today).
- **UK ONS**: releases at 07:00 UK time; developer guide: 120 requests per 10 s and 200 per minute across site and API,
  15 per 10 s for "high demand" assets, 429 with Retry-After, block length varies "depending on release schedules"
  (`developer.ons.gov.uk/bots/`). The beta API answered from a Cloudflare cache with Age 2707 s today (measured), so its
  freshness at 07:00:00 is doubtful without a cache-busting route. Pre-release access for ministers was abolished in
  2017 (from memory, not re-checked today).
- **Eurostat**: euro indicators released at 11:00 CET per the release calendar; the ICS calendar feed refreshes at
  11:00 and 23:00; the dissemination API is keyless and returns an `updated` stamp (measured). Update time of the API
  relative to 11:00:00 not documented.

## StatCan measurement at today's release second (Canada GDP September, 30 Nov 13:30 UTC)

Probe: `getDataFromVectorsAndLatestNPeriods` for vector 65201210 at T-5, 0, +1, +2, +3, +4, +6, +8, +12, +20, +30,
+60, +120 s (13 requests, one at each offset), then one `getChangedCubeList/2026-11-30`. **Not run**: the release was
70 minutes after this note was written and the probe was stopped so as not to hold the workflow. The script is kept at
`/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad/statcan_probe.sh` (scratchpad, may be
cleared) and can be reused for any StatCan 8:30 release by changing the date and vector. Before release the vector
answers `{"message":"The product is not released yet"}` (measured 12:19 UTC), so the flip to data is a clean signal.

## How to measure the US routes on a release day within the limits

Run from the lab's own server (its IP has its own keyless BLS quota; this sandbox's shared IP does not), with the clock
synced by NTP, and log for every request: local send time, first-byte time, HTTP status, Date / Age / Last-Modified
headers, and the parsed value or "old period".

1. **JOLTS, 1 Dec 15:00 UTC, BLS API v1 keyless** (25 queries/day available): one POST with the JOLTS series (and the
   CPI series as a control) at T-3, T+0, +1, +2, +3, +4, +5, +7, +10, +15, +20, +30, +45, +60, +90, +120, +180, +300 s:
   18 queries. Output: the first offset at which `latest` moves to October. This single number decides the BLS lead.
2. **Employment Situation, 4 Dec 13:30 UTC**: repeat with CES0000000001 and LNS14000000. If the owner approves a v2 key
   before then, use 1 request/s from T-5 to T+60 s (66 queries).
3. **FOMC, 9 Dec 19:00 UTC**: GET the statement URL at T-2, T+0, +1, +2, +3, +5, +8, +12, +16, +20, +30, +60 s (404
   until posted), plus `press_monetary.xml` at T+5, +15, +30, +60 s. Output: first 200 and its Last-Modified.
4. **CPI, 10 Dec 13:30 UTC**: as step 1 or 2 with the four CPI series.
5. **PCE/GDP, 23 Dec 13:30 UTC**: the BEA release page at T-2, T+0, +1, +2, +3, +5, +10, +30 s; the API (only if the
   owner approves a UserID) once at T+60 s and T+300 s to time its update without polling it pre-release.
6. Compare each first-seen time with the tape for the same release (first stale print, block time minus 1-3 s).

## Is the race still worth running (official routes only)

- BLS: open question, cheap to settle. Everything hinges on the API's flip time; one keyless 18-query test on 1 Dec
  answers it. If the API is live within ~2 s, a legitimate 1 Hz API poller from Ireland detects at about T+1..3 s and
  could still be ahead of the first stale print at block +4 s; it would no longer be "matched within ~1 s", so the
  edge estimate in `results.md` has to be redone with the measured lag. If the API lags by more than ~4 s, drop BLS.
- BEA: legitimate page route exists; value low because the December PCE/GDP markets are thin.
- FOMC: official web route trails wires by about 10-20 s on the evidence of file times; not worth racing.
- Census, Treasury: no matching markets.
- FRED/ALFRED: minutes to hours late; not a race route.

## Sources (read 2026-11-30)

- BLS dissemination policy, https://www.bls.gov/about-bls/dissemination.htm (last modified 28 Aug 2026)
- BLS API FAQ, https://www.bls.gov/developers/api_faqs.htm
- BLS API features (2013 v1 addendum), https://www.bls.gov/bls/api_features.htm (last modified 5 Oct 2020)
- BLS API terms of service, https://www.bls.gov/developers/termsOfService.htm (last modified 30 Aug 2023)
- BLS robot policy, https://www.bls.gov/bls/pss.htm (last modified 5 May 2023)
- DOL lock-up discontinued: https://www.bls.gov/bls/discontinuing-department-of-labor-media-lockup-effective-june-3.pdf ;
  Federal Register 85 FR 31810 (27 May 2020), https://www.govinfo.gov/content/pkg/FR-2020-05-27/html/2020-11297.htm
- BEA Security and Release Procedures memo (19 Dec 2025), https://www.bea.gov/system/files/2025-12/Security-and-Release-Procedures.pdf
- BEA data dissemination policy, https://bea.gov/about/policies-and-information/data-dissemination
- BEA API User Guide (20 Apr 2026), https://apps.bea.gov/api/_pdf/bea_web_service_api_user_guide.pdf ; sign-up page https://apps.bea.gov/api/signup/
- Census/BEA lock-up suspension (16 Mar 2020), https://www.census.gov/newsroom/press-releases/2020/suspension-prerelease-lockups-econ-indicators.html
- Census economic indicators API, https://www.census.gov/data/developers/data-sets/economic-indicators.html
- Fed RSS feeds page, https://www.federalreserve.gov/feeds/feeds.htm
- Fed lock-up: MPR News (AP), 25 Oct 2013, https://www.mprnews.org/story/2013/10/25/fed-announces-enhanced-news-security-procedures ;
  Fed OIG, April 2016, https://oig.federalreserve.gov/reports/board-controls-sensitive-economic-information-apr2016.pdf (not opened; via search summary)
- FRED API docs and terms, https://fred.stlouisfed.org/docs/api/fred/ , https://fred.stlouisfed.org/docs/api/terms_of_use.html
- StatCan WDS user guide, https://www.statcan.gc.ca/en/developers/wds/user-guide
- ONS rate limits, https://developer.ons.gov.uk/bots/ (via search summary)
- Eurostat euro indicators calendar, https://ec.europa.eu/eurostat/en/web/main/news/euro-indicators (via search summary)
