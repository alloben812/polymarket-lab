# Census of scheduled-number market families: where is a stale pool after the number comes out? — results

Study run 2026-11-30 (11:18-11:45 UTC). Protocol: `protocol.md` (saved before any outcome statistic; frozen). Code:
`enumerate.py` and `templates.py` (event lists), `classify.py` (families), `sample.py` (census counts, frozen sample),
`fetch.py` (tapes), `probe.py` (source readability), `measure.py` (protocol measures and the two cells), `diag.py`
and `diag2.py` (diagnostics, labelled as such). Outputs in `out/` (all small JSON); raw events and tapes in
`data/gaps_sched_census/`.

## Verdict: NOTHING NEW TO TEST LIVE. The macro releases stay the only lead

- **Outside macro, the stale pool is small and goes in the first block.** Of the 11 new families with enough markets
  for a tape sample (125 events, 669 markets), only box office has a pool above $1,000 a month in the 120 s after the
  information arrives: **about $2,300 a month (95% CI $270-4,800; 12 events)**, and 54% of it is printed in the very
  first informed block. Next come Strait-of-Hormuz / Bab el-Mandeb ship counts ($530 a month), album first-week sales
  and similar company numbers ($130), the egg price in the CPI release ($130), Parcl home values ($60). Billboard,
  company earnings, AAA gas, Spotify weekly, GPU rental index: $8-30 a month. **Netflix Top 10: $0** (the winner
  already trades at 0.98-0.999 before the stated update time in 11 of 11 winning markets).
- **The macro yardstick, with the same code:** all mechanical macro markets $9,300 a month (CI $4,200-16,800; 51
  release seconds), of which US BLS/BEA/FOMC/ISM/Michigan $6,500 a month. That is four times every new family
  together.
- **A program that acts 3 s after the information (cell P, $20 per market) earns nothing outside macro:** box office
  $17 a month in total (3 filled orders in 12 events; early part $31, late part $4, CI includes 0), home values $6
  (early only), AAA gas $3, every other new family $0 (0 filled orders). Even a 1-second reference (cell F) gets $84 a
  month on box office and $0-8 elsewhere. Macro, same cell: $323 a month ($100-641), late part $336 ($46-848), US
  releases only $147 ($49-282), late part $72 ($20-131).
- **By the frozen decision rule no new family qualifies for a live micro-test or for a paper test** (no cell P above
  $5 a month in the late part). The one place where the incumbents are slow is the egg-price ladder: every stale print
  came 11-20 s after the CPI second (3 releases, $521 of profit in total, 6 wallets). It is about one event a month
  and the 3-8 s window of cell P caught nothing there; it goes to "Ideas, not tested", not to a test.
- **What to do:** nothing new on the account. Keep the macro paper test of `econ_release_sniper` (December releases)
  as the only thing in this line of work worth money, and add the egg ladder (same CPI second, 10 Dec) to its log.

## Question

Polymarket lists many markets that settle mechanically on a public number published at a known time. The macro release
race (`studies/gaps/econ_release_sniper`) is the only lead with a positive count so far: the source is public and timed
and the main wave of buyers arrives seconds late. This census lists every such family seen in the last four months and
open now, measures for each the "stale pool" (profit after fee that takers made buying the eventual winner below 0.95
after the information appeared), how fast it is taken and by how many wallets, whether the source can be read by a
program, and ranks the families, to say whether any of them gives a small account (about 200 EUR, $1-20 tickets, a Mac
in Serbia reacting in a few seconds) something to test.

## Data

- Census universe: gamma events under 61 tags, closed events with end date 2026-08-01..2026-11-30 (11,273 events) and
  open events (4,318), classified by title (`classify.py`). Macro counts and tapes from the econ study's cache
  (`data/gaps_econ`, 268 markets, 53 release seconds, 51 kept, 229 mechanical markets, 2026-09-01..11-25).
- Tape sample (frozen in the protocol): 11 new families with >= 4 resolved events and >= $100K volume; up to 6 early +
  6 late events per family drawn at random (seed 20261130; earnings 12 + 12) among events with >= $1,000 volume; up to
  8 markets per event. 125 events, 669 markets, all tapes complete (no cap hit, no error, no market without a winner).
  Early part: information before 2026-10-15; late part: from then to 2026-11-29.
- Source probe: 21 scripted GETs from this sandbox (Chicago egress) on 2026-11-30 11:28 UTC (`out/probe.json`).
- All dates: tapes and gamma read 2026-11-30; econ cache downloaded 2026-11-27.

## What was run

- Descriptive (not a strategy): stale pool in windows of 1, 5, 30, 120 s after the anchor; wallets; slowness.
- Anchor: the scheduled second when the rules or the publisher fix it (Netflix: rules text, 12 of 12 events; eggs: CPI
  second from the econ calendar, 3 of 4, the July event falls back to D); otherwise D, the first block where some market's
  winner-side price prints >= 0.90 after a 30-minute median <= 0.75 and stays >= 0.85 for the next 10 minutes. An anchor
  exists in 94 of 125 events (exact time 15; D found in 79 of the 110 D-anchored events); an event without an anchor counts as zero pool.
- **Variants: 2** (cells P and F, the same rule in every family): one prepared $20 buy per market of the winner at
  limit 0.95, matched in [A + r, A + r + 5 s], S share 1/(k + 1); r = 3 s (P, the owner's set-up) and r = 1 s (F).
  Both also run on the econ study's mechanical markets (all, US, non-US) as the yardstick.
- Diagnostics (4, labelled, not strategies): D1 Netflix prices before the update time; D2 earnings prints around D;
  D3 egg-ladder stale profit by second; D4 clock time of D and the first-block share.

## The ranked table

Stale pool = profit after taker fee of all real taker prints that bought the eventual winner below 0.95 inside the
window, per month (sample mean per event x events per month with >= $1,000 volume). CIs: bootstrap by event. "Slow
share" = part of the 120-s pool printed later than 5 s after the anchor (match time). "1st block" = share printed in the
anchor block itself (D families) or within 1 s (exact). Fee rate from gamma today.

| rank | family | anchor | events / month (>= $1K) | volume / month | fee | pool 1 s | pool 5 s | pool 30 s | **pool 120 s / month (CI)** | early / late | slow share | wallets (top-3 share) | cell P $/month all (CI) | early / late | cell F |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | macro, all mechanical (econ cache) | exact | 17.8 | see econ study | 0.01 | 1,465 | 5,390 | 9,136 | **9,296 (4,231-16,820)** | 12,885 / 6,784 | 0.42 | 94 (0.53) | 323 (100-641) | 306 / 336 | 363 |
| — | of which US (BLS/BEA/FOMC/ISM/UMich) | exact | 8.7 | | 0.01 | 1,160 | 2,958 | 6,525 | 6,525 (2,291-12,895) | 9,668 / 3,121 | 0.55 | 69 (0.53) | 147 (49-282) | 216 / 72 | 162 |
| — | of which non-US | exact | 9.1 | | 0.01 | 305 | 2,432 | 2,611 | 2,771 (795-5,893) | 905 / 3,600 | 0.12 | 47 (0.70) | 177 (7-484) | 45 / 235 | 201 |
| 1 | box office (weekend / total gross buckets) | D | 25.4 | $3.2M | 0.01 | 1,229 | 1,439 | 1,536 | **2,292 (269-4,820)** | 4,350 / 234 | 0.37 | 41 (0.56) | 17 (0-50) | 31 / 4 | 84 |
| 2 | ship transits Hormuz / Bab el-Mandeb (IMF PortWatch) | D | 10.8 | $0.8M | 0 | 282 | 283 | 283 | 534 (86-1,135) | 768 / 207 | 0.47 | 18 (0.84) | 0 | 0 / 0 | 1 |
| 3 | company numbers (album first-week sales, NVDA segment revenue) | D | 6.8 | $0.6M | 0.01-0.05 | 66 | 66 | 66 | 131 (4-315) | 111 / 159 | 0.49 | 7 (0.97) | 0 | 0 / 0 | 0 |
| 4 | egg price in the CPI release | exact (3 of 4) | 1.0 | $38K | 0.01 | 0 | 0 | 131 | 131 (38-224) | 106 / 206 | **1.00** | 6 (0.83) | 0 | 0 / 0 | 0 |
| 5 | home value (Parcl Labs index) | D | 2.0 | $0.78M in October, none before | 0.05 | 10 | 32 | 34 | 57 (18-99) | 57 / — | 0.44 | 13 (0.65) | 6 (0-19) | 6 / — | 8 |
| 6 | Billboard Hot 100 #1 / #2 | D | 8.1 | $0.1M | 0.01 | 14 | 26 | 26 | 30 (0-70) | 14 / 46 | 0.14 | 4 (0.99) | 0 | 0 / 0 | 3 |
| 7 | earnings: EPS beats consensus | D | 102.9 | $0.45M | 0.01 | 28 | 28 | 28 | 28 (0-83) | 56 / 0 | 0.00 | 2 (1.00) | 0 | 0 / 0 | 0 |
| 8 | AAA national gas price | D | 12.8 | $68K | 0.05 | 8 | 12 | 14 | 14 (0-32) | 0 / 18 | 0.15 | 2 (1.00) | 3 (0-9) | 0 / 4 | 2 |
| 9 | Spotify weekly #1 song | D | 16.4 | $0.24M | 0.01 | 10 | 10 | 10 | 10 (0-29) | 20 / 0 | 0.00 | 1 (1.00) | 0 | 0 / 0 | 0 |
| 10 | GPU rental index (Ornn) | D | 3.8 | $0.24M | 0.05 | 8 | 8 | 8 | 8 (3-15) | 5 / 22 | 0.02 | 10 (0.54) | 0 | 0 / 0 | 0 |
| 11 | Netflix Top 10 (#1 / #2 show or movie) | exact | 34.0 | $0.57M | 0.01 | 0 | 0 | 0 | **0** | 0 / 0 | — | 0 | 0 | 0 / 0 | 0 |

Sample sizes: 12 events per new family except earnings 24, home value 6 (only October events exist), eggs 4; markets:
box office 72, ships 65, company 66, eggs 32, home 42, Billboard 82, earnings 24, gas 54, Spotify 82, GPU 66, Netflix 84.
Volume per month = 4-month gamma event volume / 4 (`out/census_counts.json`).

Ranked by slowness instead (slow share of the 120-s pool): eggs 1.00, macro US 0.55, company numbers 0.49, ships 0.47,
home value 0.44, macro all 0.42, box office 0.37, the rest 0-0.15. Only eggs and macro US combine a slow share with
a pool that a $20 order could matter in, and eggs is one event a month.

### Families counted but not sampled (census only)

| family | group | events Aug-Nov (>= $1K) | volume Aug-Nov | why no tape | evidence (date) |
|---|---|---|---|---|---|
| macro US, central banks, non-US macro | MACRO | 63 + 42 + 13 (tag walk; econ cache has 51 release seconds in 87 days) | $5.0M + $321M + $0.5M | covered | econ_release_sniper results + audit, 2026-11-27 |
| price close-above / up-down / hit (stocks, indices, FX, metals, oil, crypto) | FIX | 2,093 + 6,367 + 665 events | $250M + $22M + $254M | continuous price, no publication second | finance wallet study 2026-11-27: post-decision pool $889 in 21 days on 723 + 547 markets; crypto_levels 2026-11-27 |
| AI rankings, YouTube views, OpenRouter, app-store rank, earthquakes | CONT | 83, 114, 42, 63, 5 | $21M, $10.8M, $0.8M, $0.5M, $0.2M | running counters or rankings, no publication second | tech wallet study (arena debuts: 85% of $14.1K taken within 3 s), culture study |
| MetaDAO sale commitments | NEW | 3 | $5.2M | < 4 events | on-chain running total; idea below |
| EIA crude inventory ladder | NEW | 3 | $0.19M | < 4 events | EIA PDF 403 to scripts |
| CDC measles count | NEW | 4 | $0.09M (2026 total-count event: $8.5M open) | < $100K | CDC page 403 to scripts |
| Freddie Mac 30-year rate (yearly hit ladder) | NEW | 0 closed, 1 open ($131K) | | none closed | freddiemac.com/pmms 200 |
| crypto ETF daily flows (Farside) | NEW | 166 events, 3 over $1K | $30K in total | < $100K | farside.co.uk 200 (Cloudflare) |
| jobless claims, retail sales, rig counts, auto sales, TSA | — | no market found | | | econ study 2026-11-27 (claims, retail); tag walk today |

## Per family: source, schedule, mapping, readability

| family | source and schedule (from the rules) | mapping | what the tape shows | can a program read it at the second? (probe 2026-11-30) |
|---|---|---|---|---|
| box office | The Numbers daily actuals (final weekend = Monday actuals), studio estimates Sunday; Box Office Mojo for totals | bucket ladder | D at all hours (Thu previews, Fri-Sun estimates, Mon actuals); 54% of the pool in the first block | the-numbers.com 200 today (403 on 11-27 per NOTES), boxofficemojo 200; but no fixed second, and estimates leak first via trade press |
| ship transits | IMF PortWatch daily transit calls, weekly totals | bucket ladder, "0 ships on any day" | 53% in the first block, top-3 wallets 84% | portwatch.imf.org 200 but a JavaScript (ArcGIS) app; update time not published |
| company numbers | Hits Daily Double (album sales), company press release (NVDA segment revenue) | bucket ladder | first block; 7 wallets, top-3 97% | hitsdailydouble.com 200 (Netlify); press wires 403 (below) |
| eggs | BLS average price "eggs, grade A large, dozen" in the CPI release, 8:30 ET | bucket ladder (10 buckets) | first stale print block +16..+19 s after T; all profit at match T+11..+20 s | BLS pages 403 to scripts (econ study); BLS API v1 200 but "daily threshold reached" on this shared IP |
| home value | Parcl Labs price index x fixed square footage, on a stated date | bucket ladder | D found at market creation in July for 5 of 6 events: anchor unreliable | parcllabs.com 200 (Vercel); index data not checked (likely needs an API key) |
| Billboard | Hot 100 chart, published Tuesdays (top of the chart often revealed Sunday/Monday) | exact rank | 1-4 wallets, almost nothing after the first block | billboard.com 200, chart in HTML |
| earnings | company earnings release; consensus EPS fixed at creation | above/below | thin markets (19-259 prints per market in total); most D blocks sit 3-5 s after a wire minute (16:00:03, 16:05:03, 16:10:05, 07:00:04, 07:00:20 ET) and hold one print at 0.95-0.99; no stale liquidity left | SEC EDGAR and Business Wire 403 (Akamai) to this client |
| AAA gas | AAA national average displayed at 10:00 ET | ladder / above-below | tiny | gasprices.aaa.com 200 (Cloudflare); number updates overnight, hours before 10:00 |
| Spotify weekly | Spotify weekly chart (Fridays) | exact rank | one wallet, first block | charts.spotify.com is a login-only app shell (8 KB); playlist page JS |
| GPU index | Ornn daily index, finalized when the next day posts | bucket ladder | 98% in first block | data.ornn.com JSON API 200, no key |
| Netflix Top 10 | top10.netflix.com, rules say Tuesday 3:00 PM ET | exact rank | winners at 0.982-0.999 before T in 11 of 11 winning markets; 2 prints in the 10 minutes after T across 84 markets | top10.netflix.com 200 (app shell) — moot, the ranking is known earlier |

## Headline numbers after fees, by part

| family | pool 120 s per month, early (CI) | late (CI) | cell P early | cell P late (CI, t) | filled orders P (all) |
|---|---|---|---|---|---|
| macro all | 12,885 (2,831-29,780) | 6,784 (3,084-11,991) | 306 (64-641) | 336 (46-848), t 1.43 | 57 |
| macro US | 9,668 (2,046-21,769) | 3,121 (1,512-5,132) | 216 (40-450) | 72 (20-131), t 2.43 | 45 |
| box office | 4,350 (935-8,857) | 234 (0-539) | 31 (0-93) | 4 (0-11), t 1.0 | 3 |
| ship transits | 768 (60-1,640) | 207 (10-589) | 0 | 0 | 0 |
| company numbers | 111 (0-331) | 159 (6-442) | 0 | 0 | 0 |
| eggs | 106 (0-242) | 206 (one event) | 0 | 0 | 0 |
| all other new families | 0-57 | 0-46 | 0-6 | 0-4 | 6 in total |

## Opportunities per day, net per trade, capacity, reaction time

- Opportunities outside macro for a 3-second program: 3 filled $20 orders in 12 box-office events, 5 in 6 home-value
  events, 1 in 8 gas events, 0 in the other 99 sampled events. Scaled: about 0.3 filled orders a day in all new families
  together, net about $2-4 per filled order at $20 (box office $8.2 net on 3 orders, home values $18.9 on 5, gas $1.9
  on 1), so about **$0.9 a day at best ($26 a month), CI including zero**; at $5-10 tickets proportionally less.
- Capacity for 200 EUR: not the constraint; the pool reachable after 3 s is a few dollars a day across all new families.
  Macro (same rule, for comparison): about $10 a day at $20 tickets on all releases, $2-5 a day on US releases.
- Reaction time needed: in every new family with a pool, half or more of the 120-s pool is printed in the first block
  of the informed move (box office 54%, ships 53%, company numbers 51%, GPU 98%, Spotify 100%), so a trader must be
  the first informed taker, i.e. know the number before the market, not 3 s after it. The exception is the egg ladder
  (stale prints at T + 11..20 s), which a program reading the CPI table at T + 5..10 s could reach.

## Live micro-test

Nothing in this census deserves a live micro-test. No new family passes the frozen rule (cell P above $5 a month in
the late part). The only scheduled-number test worth money remains the macro paper test specified in
`studies/gaps/econ_release_sniper/results.md` (December releases); its live micro-test starts only if that paper test
passes.

## What a paper test would need, top five new families by pool

1. **Box office** ($2,300 a month in the 120-s pool, early-part heavy). Detector: poll The Numbers and Box Office Mojo
   daily pages and Deadline's Sunday estimate post (Deadline is 404 through this proxy) every 10-30 s from Friday to
   Monday; record the second each figure first appears. Mapping table: weekend total -> bucket, with the rule that the
   final Monday actual decides, not the Sunday estimate (estimate-to-actual flips near bucket edges are the risk). Log:
   the 1-s book of every bucket from Sunday 09:00 ET and Monday 12:00 ET, compare our first sight with D. Pass only if
   our sight precedes D on most weekends; the tape says D is already the first block of a race (41 wallets).
2. **Ship transits** ($530 a month, top-3 wallets 84%). Detector: find the ArcGIS feature-service JSON behind PortWatch
   and its refresh time (unknown today); poll it each minute; mapping: daily transit calls summed over the week -> bucket.
   Log the second the new day appears vs D. Zero fee, but almost all of the pool is the first block.
3. **Company numbers** ($130 a month, 7 wallets, top-3 97%). Album sales: Hits Daily Double weekly page (Netlify, readable)
   plus the Sunday/Monday leaks; NVDA segment revenue: press release on the wire (16:20 ET) and SEC 8-K (needs a declared
   User-Agent; 403 here). One event every few weeks: a paper log would take months.
4. **Egg price in CPI** ($130 a month, the slowest incumbents). Detector: the BLS average-price series APU0000708111
   through the BLS API v2 with a free key (500 queries a day) from a non-shared IP, polled from T - 5 s at 0.5 s; or
   the CPI release text (table "average price data"). Mapping: price to the cent -> bucket. Log the second the series
   updates and the books of the 10 buckets at 1 s from T to T + 60 s. Pass if the series is readable by T + 8 s and
   stale offers are still resting at that time on at least two of three releases. Fits into the macro paper test (same
   second as CPI: 10 Dec 13:30 UTC).
5. **Home values (Parcl Labs)** ($60 a month, only October events so far). Find whether the index is public without a key
   and when it posts; the D anchor here is unreliable (found at market creation), so first re-measure on the next events.

## Attacks on these numbers

- Look-ahead: the winner is used to locate D and to score prints; no trading rule uses it. Pools are what real takers
  took, not what we would get.
- The D anchor favours finding a pool where a market jumped: events without D count as zero, so the pool is not
  inflated, but for D families every cell number assumes we know the number at D, i.e. as early as the first informed
  taker (optimistic; the true reachable amount is lower).
- Small samples: 4-24 events per family; CIs are wide (box office $270-4,800). Box office is driven by three early
  events ($539, $281, $194 in the 120-s pool); the late part is $234 a month.
- Fills: tape prints are VWAPs per taker order, the S share is an assumption, and resting depth is not observed. For
  families where cell P is zero these caveats cannot make it positive.
- The macro yardstick uses a 5-s window; the econ study's T + 3 s, $20, S cell ($292 a month, window 2 s) is close
  (here $323). The econ audit's "behind the incumbent" correction applies to the macro rows as well.

## Limitations

- The tag walk found 11,273 closed and 4,318 open events but caps each tag at 3,000 events (crypto and stocks hit the cap;
  both are FIX families). Families without any of the 61 tags may be missing.
- Event volume is gamma `volume` (some markets count shares); volumes per month are rough.
- D can be misplaced (home values: market creation in July; one company event in April). D search and eligibility used
  event end dates, while the early/late split uses the anchor date (as the protocol says).
- Netflix: the 3:00 PM ET time is the rules' "expected" time; the market is decided earlier by some other source.
  Not investigated (no pool either way).
- Eggs July had no CPI second in the econ calendar; it fell back to D (found, but no stale print after it: zero pool).
- Fee rates are today's (0.01 economics/culture, 0.05 finance/tech, 0 for ship transits); before 2026-11-21 most of these
  categories paid 4-5 times more, so the takers' historical profit was smaller than shown.
- Source probe from Chicago through the lab proxy, at a quiet time, 1-2 requests per URL; no publication second was
  observed live.
- No order book data; no forward observation.

## Ideas, not tested

- Egg ladder at the CPI second with a T + 10..20 s window (the window was chosen after seeing D3; it must be a new protocol).
- MetaDAO public-sale commitment ladders ($5.2M in 3 events): the total is an on-chain running number with a known end
  time; whether the last minutes leave a stale pool is unmeasured.
- CDC measles yearly count ($8.5M open, weekly Wednesday updates): the CDC page refuses scripts here; a weekly
  publication-time study needs a browser-like client.
- Box office: compare Deadline's Sunday estimate time with D (Deadline is 404 through this proxy).
- Earnings: the markets have almost no resting liquidity at release; a maker study (quoting both sides until the wire
  minute) is a different question.
- Netflix: find the earlier source that decides the market (FlixPatrol daily ranks?) and when prices reach 0.95.
