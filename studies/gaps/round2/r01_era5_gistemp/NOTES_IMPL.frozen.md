# RND2-01 implementation notes (written before any deciding number was computed)

Executor run, started 2026-12-01 00:11:58 UTC. Frozen inputs: `../COMMON.md`, `../../round1/COMMON.md`, `protocol.md`
(hashes in results.md). Everything below is a decision the protocol leaves open. It is frozen when this file is copied to
`NOTES_IMPL.frozen.md`; later changes would be listed as deviations in results.md.

## What was done before this file (data collection and discovery only, no deciding number)

- ERA5: monthly and daily global 2 m temperature CSV from the Climate Pulse data host `sites.ecmwf.int` (the Pulse web page
  is a single-page app whose own code names that host). `pulse.climate.copernicus.eu/robots.txt`: `Allow: /`. `sites.ecmwf.int`
  has no robots.txt (404, no restriction). Terms read at `www.ecmwf.int/en/terms-use` (robots.txt of that host does not
  disallow it): public content under CC BY 4.0, no ban on automated reading. Data file header: CC-BY-4.0. One download of
  each series (monthly, daily), both global, anomalies vs 1991-2020.
- GISTEMP: never requested from `data.giss.nasa.gov`. Two republications found by one web search and read from
  `raw.githubusercontent.com` (no robots.txt there, 404; GitHub Acceptable Use Policies read: research use of public data is
  allowed, excessive bulk automation is not; a handful of files is requested):
  (1) `datasets/global-temp` `data/monthly.csv`, source `GISTEMP`, 1880-01..2025-12, 2 decimals, anomalies vs 1951-1980;
  (2) `Volgat/nasa-jukebox-2026` `gistemp_monthly.csv` (Apache-2.0 repository, copy of the GISS table taken about
  2026-11-15 according to the repository's own submission note), 1999-01..2026-10, 2 decimals, 1951-1980 base.
  The `api.github.com` host answered 403 on its first path (proxy message), so it is treated as dead for the whole run.
- C3S bulletin dates: `climate.copernicus.eu` robots.txt carries `Crawl-delay: 10`, which was honoured (10 s between
  requests). Terms: the site's data-protection page states reproduction of public content is authorised with the source
  acknowledged. The bulletin pages (October 2026 and September 2025 checked, plus one news page) carry NO publication
  date: no `<time>`, no `datePublished`, only the month in the image paths; the HTTP `Last-Modified` is an edit time
  (2026-11-30 for the October 2026 page). So bulletin dates cannot be read from the pages and the protocol's fallback entry
  point is used for EVERY ladder (see below). No further bulletin pages were requested.
- Gamma `public-search` was used to list closed events (queries: "Temperature Increase (ºC)", "1st, 2nd, or 3rd hottest", and
  several broader ones); the raw result is `data/r01_era5_gistemp/events_search_raw.json`.

## Universe

- Ladder = one gamma event. Included: events whose title is "<Month> <Year> Temperature Increase (ºC)" with any parenthesised
  suffix (sibling ladders such as "Lower strikes", "Lower Ranges", "HIGHER STRIKES" are separate ladders of the same month),
  and events titled "... 1st, 2nd, 3rd hottest on record?" / "1st, 2nd, or 3rd hottest on record?"; target month (the month in
  the title) from 2024-09 to 2026-10 inclusive; closed. The single-market binary "hottest on record?" events and the 2025-08
  separate "second/third hottest" binaries are not ladders of the two named types and are out. Part-B annual market is Part B only.
- A ladder is USABLE when every bucket resolved to an exact 0/1 and exactly one bucket is Yes (others listed and left out), and
  every bucket has a price at the entry time (below). "Priced ladders" in the protocol = usable ladders.
- Temperature ladder bucket parsing from `groupItemTitle` (fallback: question), in hundredths of a degree: "<a" means
  value <= a-1, "a-b" means a..b, ">b" means >= b+1. A modelled value X (continuous) is rounded to 0.01 by GISS, so
  P(bucket a..b) = Phi((b+0.005-mu)/s) - Phi((a-0.005-mu)/s); open ends use -inf / +inf.
- Rank ladders: rank of the month among all earlier years' values of the same calendar month = 1 + number of earlier
  years strictly greater than the rounded value (a tie takes the rank of the value it ties with, as the market text says);
  years later than the target year are not used (not known at entry). Values for the calendar month: Volgat series for
  1999 onwards, `datasets/global-temp` for years before 1999 (different vintage, immaterial for ranks 1-3 which are all
  recent years). Buckets: 1st / 2nd / 3rd / "4th or lower" (or "Lower").

## Model (frozen)

- GISTEMP_m = a + b * ERA5_m, ordinary least squares with intercept on the 120 months m-120..m-1 (all of them published
  before the C3S bulletin of month m, because GISS for month m-1 appears about the 10th of month m).
  ERA5_m = `anom_1991_2020` of the monthly CSV (global); GISTEMP = values as given by the republication, 1951-1980 base.
  GISTEMP source for the fit: Volgat series (revised snapshot of about 2026-11-15; it is today's revised series, not the
  series an observer had on each date; this is a stated limitation). The clarification asks for a second residual SD on bucket
  midpoints (true to their dates): it is reported, it does not decide.
- Bucket probabilities: normal with mean a+b*ERA5_m and SD s = sqrt(SSE/(n-2)) of that fit (no parameter-uncertainty term).
- Deciding residual-SD number (K1): the mean over the 26 target months 2024-09..2026-10 of the per-month s. Reported next to
  it: out-of-sample RMSE of the one-step prediction against the revised series, and against bucket midpoints
  (interior buckets of the resolved bucket only; the open-ended winners are skipped there), and the revision check
  (two vintages overlap 1999-2025).

## Entry time, price, fills, fee

- Entry (all ladders, fallback because no bulletin date is readable): planned GISS date proxy G = the 10th of month m+1;
  entry = G minus 3 days = the 7th of month m+1, 12:00:00 UTC. G is a proxy (the GISS schedule page is on the forbidden host;
  the gamma end dates of the newest ladders sit on the 10th/11th). Flagged "fallback entry" in every table.
- Price: CLOB `prices-history` of the Yes token, window [entry-10 d, entry], fidelity 60 (minutes); if empty, window
  [entry-30 d, entry] with fidelity 720; if empty, the bucket is unpriced. Price used = last point at or before the entry time
  (`p`, which is a price print or midpoint, not a bid/ask; the lab holds recorded books only for 20-29 Nov 2026 hours, none at
  these entry times, and I do not download archive hours for this test). So the "ask" is the last price and the whole trading
  result is a TAPE RESULT: 20 USD assumed filled at that price. Staleness (entry minus the time of the last point) is
  reported; no staleness filter is applied. `lab tapes`: no ladder market is in them for these times.
- Market mid for Brier: the same price. Market probabilities do not sum to 1; primary Brier of the market uses the prices
  normalised by their sum inside the ladder (like-for-like with a distribution); the raw variant is reported next to it.
- Rule: buy bucket b when p_model(b) - price(b) >= 0.10 (inclusive, computed in floating point after rounding both to
  6 decimals); spend 20 USD per qualifying bucket (shares = 20 / price); hold to resolution; taker fee per share
  rate * p * (1-p) added on top, rate = the market's `feeSchedule.rate` where gamma has it, else 0.01 (today's weather rate;
  conservative for the pre-fee 2024-25 markets); net = shares*(y - p) - fee. Buckets with price <= 0 or >= 1 are skipped.
- Per-ladder net = sum over bought buckets (0 when none). Mean net per event = mean over all usable ladders (zeros
  included). Bootstrap over ladders (events): 2,000 draws, numpy default_rng(7), percentiles 5 and 95 of the mean.

## Verdict conditions (frozen; the verdict order of round2/COMMON.md)

- Sample: usable ladders N. N < 24 -> INCONCLUSIVE (above every kill). A deciding number that cannot be computed ->
  INCONCLUSIVE.
- K1 KILL if mean per-month residual SD > 0.06.
- K2 KILL if the number of ladders on which Brier(model) < Brier(market, normalised) is < 24 (ties count against the model).
  Brier of a ladder = sum over its buckets of (p - y)^2.
- K3 KILL if the share of usable ladders in which the raw market price of the realised bucket at entry is >= 0.8 is >= 70%.
  The by-month version (one count per target month, a month counts as a hit when all its usable ladders are hits) is reported.
- K4 KILL if the sum of net results after fees over all usable ladders is < 0 (equivalently mean per event < 0).
- CANDIDATE only when none fires, N >= 24 and the 5th percentile of the bootstrap mean per event is > 0; INCONCLUSIVE otherwise.
- Reported with every deciding number: chronological halves (usable ladders sorted by target month, equal halves), the share
  of the total (absolute net result) carried by the top 1, 3 and 10 ladders, split by ladder type (temperature / rank).

## Part B (written last, `partB_forecast.md`)

Not a trade. Inputs: Jan-Oct 2026 GISS values from the Volgat series; Nov 2026 GISS not yet published (about 10 Dec): estimated
by the same fit (window 2016-11..2026-10) from ERA5 November = mean of the daily anomalies 1-28 Nov (published daily CSV, last
day preliminary); December ERA5 anomaly not yet known: modelled as N(ERA5 Nov estimate, SD of month-to-month changes of
the monthly ERA5 anomaly 1996-01..2026-10); December GISS = a + b*ERA5_Dec + N(0, s^2). Annual value = mean of the 12 monthly values (each
rounded to 0.01 first); record to beat = maximum annual mean of earlier years computed the same way from the Volgat series
(1999..2025). P(rank 1) by Monte Carlo (200,000 draws, seed 7) with a tie counted for the higher rank; also the December GISS value
and the December ERA5 anomaly needed for rank 1 at the central Nov estimate. The current price of the "Where will 2026 rank"
rank-1 market is read from gamma with its clock time; the comparison is arithmetic, not a trade.
