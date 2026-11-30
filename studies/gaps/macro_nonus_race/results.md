# Non-US macro releases and central banks as a race — results

Study run 2026-11-30, 11:33-13:35 UTC. Protocol: `protocol.md` (file time 11:37:15 UTC, before the S2 download
at 11:37:40 and before `measure.py` was written at 11:40; frozen; its header's "~12:05" is a wrong clock reading).
Code: `build_fetch.py` (S2 market table and tapes), `measure.py` (Part 1: pools, wallets, the 13 cells, per-series
ranking, attacks), `diag.py` (diagnostics, labelled as such), `probe_sources.py` (Part 2 source probe),
`live_statcan.py` (Part 2b, live poll at the Canada GDP release 13:30 UTC today), `dec_books.py` (Part 3 books).
Outputs in `out/` (small JSON). Tapes in `data/gaps_macro_nonus/tapes/` (S2) and `data/gaps_econ/tapes/` (S1, reused).

## Verdict: NOTHING TO TEST LIVE for a Mac that reacts in a few seconds. Paper probe only (no money), at 1-second speed

- **The non-US pool is real but small, and it goes in the first informed block.** Over 122 days (Aug 1 - Nov 30) and
  40 fixed-second non-US releases (145 markets) takers made **$11.8K** after fees buying the eventual winner below 0.95
  after the scheduled second, $8.8K of it within 2 minutes; the first stale block alone holds $6.2K. Three wallets
  (0x0594680e, 0x8cb3ed8b, 0x2f633efb — the same Tier-0 snipers as on US releases) take most of it, matched about
  1-2 s after the second. Two releases are 56% of the 2-minute pool: RBNZ October ($3.7K) and UK CPI October ($1.2K).
- **One prepared $20 order per market, matched 1 s after the second, sharing each print with the real takers (S):
  $32 a month** (95% CI $11-62; 19 filled orders in 122 days, fills in 11 of 40 releases). Early part (to Oct 14)
  $11 a month ($1-23), late part $65 a month ($13-139). $6.7 per filled order. Behind the incumbents (they keep the
  first block): **$8 a month** ($0-20). Without UK CPI October: $20 a month.
- **Matched 3 s after the second: $145 a month on paper, but it is one print.** RBNZ October's resting offer at 0.053
  printed at block 8 is $126 of the $145; without that release $19 a month (CI $1-53, t 1.2); behind the incumbents
  $7 a month (CI $0-18). **Matched 10 s after: $0.2 a month** (1 fill in 122 days). Nothing is left by then.
- **Central banks without a fixed second (Copom, BoJ, BoK, RBI, SARB, Colombia) and China CPI (class N):** 13 of 18
  releases had no anchor (no jump of a market from <= 0.75 to >= 0.90, i.e. no surprise); in the 5 that did, the whole pool ($2.0K) printed within 1 s
  of the fastest informed print and the "1 s after the fastest" cell is $0.
- **Frozen decision rule:** live test needs the 3 s / $20 cell to survive behind the incumbents (>= $10 a month):
  it gives $6.8 -> **no live micro-test**. The 1 s / $20 cell is $32 a month with a lower bound above zero ->
  **paper probe** of the series ranked highest at 1 s. Class N -> nothing.
- **What that means for the owner:** a few-seconds program on a Mac in Serbia arrives after the incumbents on every
  non-US series where money printed, except by luck (RBNZ October). Do not fund an account for this. The only useful
  next step is free: log, at the real December releases, when our program first sees the number and what is still
  resting on the book 1-3 s later (the `paper_probe.py` idea of `econ_release_sniper`, extended to Canada, China CPI
  and RBNZ). Details and dates below.

## Question

`econ_release_sniper` found that more than half of the simulated profit of a 1-second release sniper came from
non-US releases (UK CPI October alone a quarter), and its audit asked whether a reader of the public page could be in
time there. This study takes every non-US scheduled release with Polymarket markets (statistics offices and central
banks, 2026-08-01..11-30, plus the December 2026 calendar), measures the stale pool by seconds after the scheduled
time and who takes it, simulates one prepared $20 / $50 / $200 taker order matched 1, 3 and 10 s after the scheduled
time (fee 0.01 x p x (1 - p), no rebates), checks how each publisher can be read by a program, and ranks the series.

## Data

- **S1 (reused):** the 121 non-US markets of `econ_release_lag` (cache downloaded 2026-11-27, audited), 33 release
  seconds Sep 1 - Nov 23, with that study's scheduled times; 7 releases it had dropped for "no move" are kept here
  at their scheduled second (zeros, not missing).
- **S2 (downloaded today 11:38 UTC):** 86 markets (volumeNum >= 5,000) of 25 further events found in the census lists
  (`data/gaps_sched_census`, read 2026-11-30): 7 fixed-second releases in August (Banxico, RBA, UK GDP Q2, Argentina
  CPI July, Japan GDP Q2, Canada GDP June, Bank of Israel) and 18 class N releases (Copom x3, RBI x2, BoK x3, BoJ x2,
  SARB x2, Colombia x2, China CPI x4). All tapes complete or stopped after the protocol's stop time (none capped).
- Reproduction check: the S1 part of the $50 / 1 s / S cell is $245.6, equal to `econ_release_sniper`'s by-type
  non-US figures (non-US inflation $130 + non-US GDP $98 + central banks $17).
- Total: 207 markets, 58 releases; class F 145 markets / 40 release seconds (early 20, late 20); class N 62 markets /
  18 releases, 5 with an anchor D (a real surprise). Period 122 days. Fee 0.01 (economics) on every market checked.
- Not covered: series with no Polymarket market in the window (UK CPI August, Australia/NZ/Japan data, euro-area CPI,
  China GDP Q3 — its markets closed the day before the release). Canada LFS and Canada CPI markets exist only for
  December (no history).
- Part 2: 148 scripted GETs to 37 URLs of 26 publishers (2026-11-30 11:41-11:44 UTC), egress Chicago through the lab
  proxy. Part 2b: live poll of StatCan at 13:30:00 UTC today (see below). Part 3: open gamma events (census list read
  11:22 UTC, plus 6 gamma lookups), one book snapshot of 21 December events (11:44 UTC).

## What was run (13 variants, all reported; each run on class F and, separately, class N)

One prepared taker buy of the eventual winner per market, limit 0.95, matched at a = 1, 3 or 10 s after the scheduled
second, taking winner-buyable prints matched in [a, a + 2] s (block time - 3 s rule), cheapest first, at most the
printed size. Main grid a in {1, 3, 10} x B in {$20, $50, $200}, fill share S (1/(k+1) of each print, k = real takers
in the window): 9 cells. Bounds at $20 for a = 1 and 3: U (we displace every real taker) and BI (the first stale block
of each market is lost to the incumbents): 4 cells. Attacks on the two ranking cells (declared): best release removed,
best five markets removed, lag 2 s / 4 s, dearest print first. Diagnostics: print timelines, class N prints before the
anchor, China CPI around 01:30:00 UTC (post-hoc, descriptive only).

## Part 1 — the tape

### Pool after the scheduled second (class F, 40 release seconds, 145 markets; profit after the 0.01 fee)

| window (match time after T) | stale $ traded | profit after fee | wallets | top-3 share | releases with any |
|---|---|---|---|---|---|
| first stale block | 13,592 | 6,159 | 35 | 69% | 21 |
| <= 1 s (block <= 4) | 7,121 | 1,633 | 16 | 90% | 9 |
| <= 3 s (block <= 6) | 17,385 | 3,475 | 25 | 68% | 14 |
| <= 5 s | 25,321 | 7,712 | 28 | 79% | 15 |
| <= 10 s | 25,851 | 8,029 | 35 | 78% | 16 |
| <= 30 s | 27,047 | 8,266 | 38 | 76% | 17 |
| <= 120 s | 28,517 | 8,833 | 50 | 71% | 19 |
| all after T | 30,327 | 11,797 | 84 | 56% | 21 |

Per month: about $2.2K within 2 minutes for all takers together. Profit by block second (block = match + ~2-3 s):
block 2 $80, 3 $374, 4 $1,179, 5 $1,650, 6 $192, 7 $568, 8 $3,669 (RBNZ October), 9-19 $484. 19 of 40 releases had
nothing to take (the favourite was already >= 0.95 or nothing moved): ECB x2, BoE x2, BoC x2, RBA x3, SNB, Chile, RBNZ
September, Mexico GDP, Banxico Aug/Sep, Bank of Israel Oct/Nov, Argentina CPI August, Canada GDP July.

First stale block by release (block offset from T): statistics offices 2-6 (UK CPI 5-6, UK GDP 3, Japan GDP 2-3,
Canada GDP 3-4, Brazil GDP 4, Germany GDP 6, euro-area GDP 3, Korea GDP 3); central banks Bank of Russia 3-6, Banxico
6, RBNZ 8, Bank of Israel 9; **Argentina CPI 18-63** (INDEC: everybody is slow); two releases off the clock (Bank of
Israel August: first stale print 32 min after 16:00 local; UK GDP Q2: nothing near T).

### Who takes it (stale prints within 2 minutes, class F)

| wallet | profit | prints | median block | earliest block | releases | series |
|---|---|---|---|---|---|---|
| 0x0594680e… | 2,437 | 13 | 4 | 3 | 9 | Russia, Banxico, Brazil/Canada/Japan/Korea GDP, RBNZ |
| 0x8cb3ed8b… | 1,919 | 14 | 4 | 2 | 8 | Russia, Brazil/Canada/Japan/UK GDP, RBNZ |
| 0x2f633efb… | 1,903 | 10 | 6 | 3 | 6 | Israel, Russia, Germany/Japan/Korea GDP, RBNZ |
| 0xf2fa2060… | 731 | 3 | 5 | 5 | 2 | UK CPI only |
| 0x09b7c743… | 488 | 3 | 5 | 3 | 2 | UK CPI, UK GDP |
| 0x97276d1b… | 170 | 4 | 18 | 7 | 3 | Argentina CPI, Banxico |

`wallet_check.py` (kept after fees, Data API, read today): 0x0594680e kept $4.4K in October and $0.9K in November on
23-32 fills a month; 0x8cb3ed8b (joined 2026-07-21) $0.7-4.9K a month on 16-42 fills; 0x2f633efb $4.6-9.3K a month
since August; all three Tier 0 (no rebates, no fee group seen). 0xf2fa2060 is a new account (Oct-Nov, $0.8K kept on
$3.8K of volume). These are small specialised programs, not market-making firms; they also lead the US releases
(`econ_release_sniper`).

### The cells (class F, $ after fee; per month = total / days x 30.4; CI = 95% bootstrap by release second)

| a | B | fill | orders filled | net per filled order | whole: total / per month (CI) | t | early: per month (CI) | late: per month (CI) | late t |
|---|---|---|---|---|---|---|---|---|---|
| **1 s** | **20** | **S** | **19** | **6.71** | **128 / 32 (11-62)** | 2.34 | 11 (1-23) | 65 (13-139) | 1.92 |
| 1 s | 50 | S | 19 | 15.21 | 289 / 72 (22-146) | 2.18 | 26 (2-54) | 146 (24-329) | 1.77 |
| 1 s | 200 | S | 19 | 35.69 | 678 / 169 (45-359) | 2.01 | 67 (6-159) | 332 (47-786) | 1.60 |
| **3 s** | **20** | **S** | **10** | **58.11** | **581 / 145 (2-412)** | 1.15 | 2 (0-5) | 373 (2-1,064) | 1.14 |
| 3 s | 50 | S | 10 | 84.49 | 845 / 210 (5-589) | 1.20 | 4 (0-13) | 540 (5-1,513) | 1.19 |
| 3 s | 200 | S | 10 | 99.96 | 1,000 / 249 (10-686) | 1.23 | 14 (0-42) | 625 (5-1,734) | 1.20 |
| 10 s | 20 / 50 / 200 | S | 1 | 0.86 | 1 / 0.2 (0-0.6) | — | 0 | 0.6 | — |
| 1 s | 20 | U | 19 | 7.84 | 149 / 37 (13-70) | 2.50 | 11 | 79 (20-156) | 2.14 |
| 3 s | 20 | U | 10 | 59.80 | 598 / 149 (2-421) | 1.18 | 2 | 384 | 1.18 |
| 1 s | 20 | BI | 5 | 6.17 | 31 / 8 (0-20) | 1.41 | 0 | 20 (0-51) | 1.43 |
| 3 s | 20 | BI | 4 | 6.83 | 27 / 7 (0-18) | 1.26 | 2 | 15 (0-44) | 1.09 |

Class N (5 releases with a surprise, 19 markets; anchor = first informed print at >= 0.90): every one of the 13 cells
is $0. The pool of those releases ($2.0K) printed in the anchor block and the next one (blocks 0-1); in the
120 s before the anchor there is one winner-buyable print below 0.95 in five releases ($4, Colombia October), so the
anchor does not hide an earlier wave.

How to read: the 1 s rows are spread over 11 releases (t 2.0-2.5) but sit inside the incumbents' block; BI shows
what is left if they are matched first ($8 a month). The 3 s rows are mostly one release (RBNZ October, offers at 0.053-0.25 taken
in block 8) plus four small fills (Germany GDP Q3, Banxico, Bank of Russia, UK CPI September); the $58 per filled
order is that one print, not a typical fill.

### Attacks on the ranking cells ($20, S, class F)

| check | 1 s cell | 3 s cell |
|---|---|---|
| as run (whole) | $32/month (11-62), t 2.34 | $145/month (2-412), t 1.15 |
| without the best release | $20 (8-34), t 2.83 — best: UK CPI October | $19 (1-53), t 1.22 — best: RBNZ October |
| without the best 5 markets | $12 (4-21), t 2.65 — two UK CPI Oct, three Japan GDP | $3 (0-8) — two RBNZ Oct, two Germany GDP, one UK CPI Sep |
| lag 2 s instead of 3 s | $33 (11-63) | $32 (3-75) |
| lag 4 s | $32 (3-75) | $120 (2-335) |
| dearest print first | $23 (9-43) | $20 (1-53) |
| capital | max $40 per release (2 orders) | max $50 per release (3 orders) |

What the checks cannot fix: (1) the simulation knows the winner, so a wrong parse never appears (one wrong $20 order
at 0.80 erases three average fills); (2) queue position inside the block is unobservable — the truth lies between
the S row and the BI row; (3) whether the stale offers were already resting when our order would have arrived.

### Ranking by series (whole period; $ a month at $20, S; "rel." = releases with a fill)

| series | class | releases (anchored) | 2-min pool $ | matched 1 s: $/month (rel.) | matched 3 s: $/month (rel.) | 1 s at $50 | behind incumbent 1 s / 3 s | publisher route and speed (Part 2) |
|---|---|---|---|---|---|---|---|---|
| UK CPI | F | 2 | 1,239 | **13.1** (2) | 0.9 (1) | 32.4 | 0 / 0 | ONS page 07:00 UK; Cloudflare 900 s cache, query ignored |
| Japan GDP | F | 2 | 1,055 | **7.7** (2) | 0 | 17.0 | 5.2 / 0 | ESRI (Cabinet Office) 08:50 JST; no-store, 1.35 s from US |
| UK GDP | F | 2 | 146 | 3.2 (1) | 0 | 7.7 | 1.6 / 0 | ONS, as UK CPI |
| Germany GDP | F | 1 | 611 | 1.9 (1) | **15.7** (1) | 2.3 | 0 / 5.3 | Destatis 10:00 CET; myracloud CDN, max-age 60 |
| Canada GDP | F | 3 | 131 | 1.9 (1) | 0 | 4.6 | 0 / 0 | StatCan 8:30 ET; Daily not cached, API embargoed |
| Brazil GDP | F | 1 | 57 | 1.8 (1) | 0 | 3.7 | 0 / 0 | IBGE 09:00 BRT; 403 to scripts from this IP |
| Bank of Russia | F | 2 | 1,046 | 1.5 (2) | 1.0 (1) | 3.6 | 0.9 / 1.0 | cbr.ru 13:30 MSK; DDoS-Guard, private |
| Banxico | F | 3 | 99 | 0.7 (1) | 1.6 (1) | 0.7 | 0 / 0.5 | banxico.org.mx 13:00 CDMX |
| RBNZ | F | 2 | 3,702 | 0 | **125.6** (1) | 0 | 0 / 0 | rbnz.govt.nz 14:00 NZ; 403 (Cloudflare) to scripts |
| Bank of Israel | F | 4 | 263 | 0 | 0 | 0 | 0 / 0 | boi.org.il; no-store; time off by 32 min in August |
| Korea GDP | F | 1 | 53 | 0 | 0 | 0 | 0 / 0 | BoK 08:00 KST |
| Argentina CPI | F | 4 | 426 | 0 | 0 | 0 | 0 / 0 | INDEC 16:00 ART; slow site (1.1 s); first prints 18-63 s |
| ECB, BoE, BoC, RBA, SNB, Chile, Mexico GDP, euro-area GDP | F | 1-3 each | 0-4 | 0 | 0 | 0 | 0 / 0 | no surprise in the window |
| China CPI | N | 4 (2) | 993 | 0 | 0 | 0 | 0 / 0 | NBS 09:30 Beijing; 3 s from US |
| Bank of Korea | N | 3 (1) | 963 | 0 | 0 | 0 | 0 / 0 | no fixed second |
| Colombia | N | 2 (2) | 28 | 0 | 0 | 0 | 0 / 0 | no fixed second |
| Copom, BoJ, RBI, SARB | N | 2-3 each (0) | 0 | 0 | 0 | 0 | 0 / 0 | no surprise in the window |

## Part 2 — publication and readability (measured from this sandbox, Chicago, 2026-11-30 11:41-11:44 UTC)

4 GETs per URL (the 4th with a cache-busting query), browser-like User-Agent. Times include the lab proxy. Not
measured at a release (except Part 2b), not from Serbia or Ireland.

| publisher | URL tested | status | time to first byte | cache behaviour | next release at a predictable address? |
|---|---|---|---|---|---|
| ONS (UK CPI, GDP) | bulletin `/consumerpriceinflation/latest`, `/october2026` | 200 | 0.04-0.67 s | Cloudflare HIT, `s-maxage=900`, Age up to 602 s; **busting query still HIT** (cache key ignores the query) | yes: `/consumerpriceinflation/november2026` -> 404 now, and **the 404 itself is edge-cached** (HIT, Age 117 s) |
| ONS API (beta) | `/v1/datasets` | 200 | 0.23-0.51 s | Cloudflare HIT, Age ~700 s; busting gives MISS | dataset versions, not tested at a release |
| Bank of England | `/monetary-policy-summary-and-minutes/2026/november-2026` | 200 | 0.24-0.64 s | IIS, `max-age` 4-30 s (counts down) | `december-2026` already returns 200 (a placeholder page) |
| StatCan | The Daily indicators page (Canada GDP rules source) | 200 | 1.13-1.22 s | Cloudflare DYNAMIC (not cached), `max-age=3` | Daily article `dq261204a-eng.htm` -> 404, not cached; WDS API answers 409 "product not released yet" before the release |
| Bank of Canada | rate announcement page | 200 | 0.13-0.57 s | origin, `max-age=30` | `2026/12/fad-press-release-2026-12-09/` -> 404 with `no-cache`; Valet API `max-age=30` |
| ECB | press RSS / data API | 200 | 0.11 s / 0.9-3.8 s | myracloud, `max-age` 60 / 30 | press URLs carry a hash (not predictable); `press/pr/date/2026` 404 |
| Destatis | press releases | 200 | 0.38-0.99 s | myracloud, `max-age=60` | — |
| Eurostat | euro indicators | 200 | 0.53-0.95 s | `no-cache, no-store` | — |
| RBA | media releases 2026; F1.1 CSV | 200 | 0.27-0.78 s | Apache, `max-age=30` | release number not predictable |
| RBNZ | OCR decisions page | **403** | 0.18-0.57 s | Cloudflare bot block | not readable by a script from this IP |
| SNB | decisions page | 200 | 0.82-0.97 s | `max-age` 19-41 s | — |
| BoJ | statements 2026 | 200 | 0.19-0.89 s | Apache, no cache header | — |
| ESRI (Japan GDP) | quick estimates page | 200 | 1.07-1.65 s | `no-store` | — |
| NBS China | English press releases | 200 | 1.8-3.5 s | none | — |
| Bank of Russia | key-rate press releases | 200 | 0.74-1.02 s | DDoS-Guard, `private` | — |
| Bank of Israel | press releases | 200 | 0.17-0.41 s | `no-store` | — |
| Banxico / BCCh / INEGI / SARB | home or statement pages | 200 | 0.08-0.81 s | mostly no cache | — |
| INDEC | home | 200 | 1.05-1.08 s | `private` | — |
| IBGE (Brazil GDP) | home | **403** | 0.29-0.43 s | Cloudflare | not readable by a script from this IP |
| BCB | SGS API (Selic) | 200 | 0.27-0.71 s | `max-age=900` | — |
| BoK / RBI | home / press releases | 200 (RBI 418 once) | 0.76-1.08 / 0.79-5.67 s | no cache | — |
| Polymarket CLOB `/time` | reference | 200 | 0.21-0.52 s | — | — |

What this says about the race:
- **The two series with the most 1 s money are the hardest to read.** ONS serves its bulletins from a Cloudflare
  cache of up to 15 minutes keyed without the query string, and it caches the 404 of the next bulletin too; unless
  ONS purges the edge at 07:00:00 (not observable without a release), a poller of the predictable URL can see the old
  answer. The incumbents still print at block 5 (match about T + 2 s), so some route works for them (an ONS purge,
  the ONS API, or a news wire). Japan's ESRI page is not cached but answers in 1.1-1.6 s from the US.
- RBNZ and IBGE refuse scripted clients from this IP (403). StatCan and the Bank of Canada are the cleanest: no edge
  cache on the release pages, a 404 that flips at release, and an API that is embargoed until the release.
- Location: from Serbia to London the order leg is 40-80 ms; the read leg to these origins adds 0.1-3 s (NBS, ESRI,
  StatCan 1+ s even from Chicago). A few-seconds Mac program adds its own poll interval on top. The tape says the
  incumbents are matched 1-2 s after the second on statistics-office releases; nothing measured here shows a public
  route that would put a home machine ahead of them.

## Part 2b — live: Canada GDP September, StatCan, 2026-11-30 13:30:00 UTC

Written by the coordinator session after the release: the author's run was interrupted at about 13:00 UTC, before
the release. The poller was the author's `live_statcan.py`; the coordinator changed it BEFORE the first request
(12:55 UTC): a neutral User-Agent instead of a browser string; the two pages polled in turn, each every 4 s (one page
request per 2 s, as robots.txt of www150.statcan.gc.ca asks with "Crawl-delay: 2"); the WDS API once a second (its
documented limit is 25 requests a second per IP); the Polymarket books of the six Yes tokens once a second (top six
levels per side). Window T - 20 s to T + 70 s, from the lab sandbox (egress in the US), read-only. Report script
`live_report.py` (written at 13:12 UTC, before the release); outputs `out/live_statcan.json`,
`data/gaps_macro_nonus/live_statcan.jsonl`, `canada_event.json`, `canada_trades_live.json`. T = 13:30:00.000 UTC.
"Exchange time" is the timestamp the CLOB puts on a book (the time of its last change).

| when | what was observed |
|---|---|
| T - 0.98 s, T + 0.02 s (requests sent) | all six books unchanged since T - 11 s or earlier. Favourite "-0.2 to -0.1%" 0.56 / 0.64; the eventual winner "<-0.2%" 0.09 / 0.23 |
| T + 0.79 s (exchange time) | the books of the five losing buckets are rewritten: no bids left |
| T + 0.94 s (exchange time) | the winner's book has no offers left; best bid 0.99, then 0.86 |
| block T + 1 s (tape) | all informed prints: 0x8cb3ed8b buys 1,006 Yes of the winner at 0.863 ($868) and 135 No of the favourite at 0.976 ($132), exactly $1,000; 0x0594680e buys 553 No of the favourite at 0.904 ($500) and 20 Yes of the winner at 0.81 |
| T + 0.12 s sent, T + 1.80 s received | The Daily article page at its predictable address answers 200 for the first time (404 at T - 14 s; the requests at T - 10 s and T - 5 s timed out) |
| between T + 4.0 s and T + 8.9 s | the indicators page named in the market rules changes (29,985 -> 29,987 bytes) |
| T - 20 s .. T + 34 s | WDS API: 409 "not released" on all 34 answers |
| T + 25 s .. T + 66 s | WDS API: 8 read timeouts and one status 430 at T + 65 s; polling ended at T + 66 s |
| T + 221 s (one later request, answered after 19 s) | WDS API returns the number: 2,390,036 -> 2,383,264 (-0.28%), the "<-0.2%" bucket |

What the takers got. Right-side takers made $208 after fees, all of it in the block at T + 1 s; the two known
incumbents (0x8cb3ed8b and 0x0594680e, the same wallets as in Part 1) took $196 of it (94%) with $1,516. They paid
0.86 and 0.90-0.98: the cheap orders that stood before the release (offers of the winner at 0.23-0.50, 122 shares;
bids on the favourite at 0.44-0.56, 62 shares; about $174 of profit in the top six levels) did NOT print at all.
Their makers pulled them inside the first second. What the incumbents hit were deep resting orders far from the old
price.

Reading.
1. The market was repriced completely within 0.94 s of the scheduled second, and the first changes are earlier than
   0.79 s (the timestamp is that of the last change before the snapshot).
2. No public route measured here had the number that early for a client that keeps the site's rules. The article page
   was served to a request sent at T + 0.12 s, but the answer took 1.7 s; at one page request per 2 s the expected
   detection is 1-3 s after T. The page named in the rules lags 4-9 s. The official API lags more than a minute and
   was unresponsive exactly then.
3. A few-seconds program arrives after everything is gone, and even a program matched at T + 0.5 s would have found
   the cheap orders already pulled: the stale book that is visible before a release overstates what can be taken.
4. This agrees with Part 1 (first informed block at about T + 1-2 s) and sharpens it. One release, one observation.

Limits: one release; book snapshots once a second (sub-second times come from the exchange timestamps); top six
levels only; the article polled was the quarterly GDP page published at the same second, so it shows the publication
moment and not the monthly figure; the sandbox is in the US, a European client may see other response times; the
local clock agrees with the HTTP Date headers and with the CLOB server second in every check, at one-second
resolution.

## Part 3 — December 2026 (markets open now; times are the publishers' standing times, dates from the rules)

| date, time (UTC) | release | Polymarket event (gamma volume, markets) | favourite now (11:44 UTC) | class / note |
|---|---|---|---|---|
| Mon 30 Nov 13:30 | Canada GDP September (StatCan) | `canada-gdp-september-2026-mom` (22.9K, 6) | 0.58-0.71 | F; measured live (Part 2b) |
| Wed 2 Dec 12:00 | Brazil GDP Q3 (IBGE 09:00 BRT) | `brazil-gdp-growth-in-q3-2026-qoq` (82.6K, 7) | 0.47-0.52 / 0.28-0.34 | F; IBGE 403 to scripts |
| Fri 4 Dec ~04:30 | RBI decision | `reserve-bank-of-india-decision-in-december-2026` (50.3K, 5) | 0.77-0.79 | N |
| Fri 4 Dec 13:30 | Canada LFS November (StatCan) | `november-2026-unemployment-rate-canada` (45.1K, 7) | 0.13-0.23 on four buckets | F; no history (new series), wide-open outcome |
| Tue 8 Dec 03:30 | RBA decision (14:30 AEDT) | `reserve-bank-of-australia-decision-in-december-2026` (124K, 5) | 0.97-0.99 | F; decided already |
| Wed 9 Dec 01:00 | RBNZ decision (14:00 NZDT) | `reserve-bank-of-new-zealand-decision-in-december-…` (76.6K, 5) | 0.89-0.91 | F; site 403 to scripts |
| Wed 9 Dec 01:30 | China CPI November (NBS 09:30 Beijing) | `november-inflation-china-annual-20261209` (23.8K), `-monthly-` (20.5K) | annual 0.35-0.41 x2; monthly 0.82 | gamma end time 01:30 UTC; see Ideas |
| Wed 9 Dec 14:45 | Bank of Canada (09:45 ET) | `bank-of-canada-decision-in-december-…` (405K, 5) | 0.82 / 0.15 | F; URL predictable, no cache |
| Wed 9 Dec ~21:30 | Copom | `bank-of-brazil-decision-in-december-20260918` (188K, 5) | 0.93-0.95 | N |
| Thu 10 Dec 08:30 | SNB (09:30 CET) | `swiss-national-bank-decision-in-december-2026` (121K, 5) | 0.72 / 0.26 | F |
| Mon 14 or Tue 15 Dec 13:30 | Canada CPI November (StatCan; rules say 14 Dec, StatCan calendar not checked) | `november-inflation-canada-annual-20261214` (9.2K), `-monthly-` (19.5K) | annual 0.87, monthly 0.95-0.99 | F; no history |
| Tue 15 Dec 21:00 | Chile CB (18:00 Santiago) | `central-bank-of-chile-decision-in-december-2026` (47.6K, 5) | 0.61 / 0.36 | F |
| Wed 16 Dec 07:00 | UK CPI November (ONS) | **no market yet** (the Sep and Oct events were listed about a month ahead) | — | F; the best 1 s series if a market appears |
| Wed 16 Dec | Korea unemployment (up/down) | `south-korean-sa-unemployment-updown-in-november` (8.2K, 3) | 0.47 / 0.24 | time not checked |
| Thu 17 Dec 12:00 | Bank of England | `bank-of-england-decision-in-december-2026` (232K, 5) | 0.78 / 0.19 | F; page exists already (placeholder) |
| Thu 17 Dec 13:15 | ECB (14:15 CET) | `ecb-interest-rates-december-2026` (120K, 5) | 0.96-0.97 | F |
| Thu 17 Dec 19:00 | Banxico (13:00 CDMX) | `bank-of-mexico-decision-in-december-2026` (34.7K, 5) | 0.95-0.98 | F |
| Fri 18 Dec ~03:00 | BoJ | `bank-of-japan-decision-in-december-20260918` (123K, 5) | 0.93-0.94 | N |
| Fri 18 Dec 10:30 | Bank of Russia (13:30 MSK) | `bank-of-russia-decision-in-december` (95K, 5) | 0.85-0.87 | F |
| Fri 18 Dec | Colombia | `central-bank-of-colombia-decision-in-december-2026` (48.7K, 5) | 0.67 / 0.25 | N |

Resting asks between 0.20 and 0.95 on these books (Yes side, snapshot): $1.4K (Banxico) to $171K (Bank of Russia);
Canada LFS $6.3K, Canada GDP $5.9K, China CPI annual $5.5K. As on US releases, far more rests now than ever trades
stale after a release: most of it is pulled before the second.

**Which series deserve a paper probe first** (frozen rule: highest at 1 s; adjusted only for whether a December
market exists): (1) UK CPI on 16 Dec, only if a market is listed — it carries the most 1 s money ($13 a month) but
needs proof that ONS's edge cache flips at 07:00:00; (2) Canada (GDP 30 Nov — done live below; LFS 4 Dec; CPI 14/15
Dec) — the cleanest source, so the probe measures the incumbents' lead and not our cache problem; (3) Bank of Russia
18 Dec and Germany/Japan GDP when listed. RBNZ (9 Dec) is the 3 s outlier but its site refuses scripts here; China
CPI (9 Dec) is an idea (below), not a rule result. None of this is a money test.

## Opportunities, net per trade, capacity, reaction time

- Opportunities: 19 filled orders in 122 days at 1 s (0.16 a day, 11 of 40 releases with a fill; 4 of 20 early,
  7 of 20 late); 10 at 3 s (5 releases); 1 at 10 s.
- Net per trade after fee: $6.7 per filled $20 order at 1 s (S); $6.2 behind the incumbents; at $10 roughly half
  (the order, not the print, limits most fills). At $5 about $1.7.
- Capacity for an account of about 200 EUR: at 1 s, $20 orders: **about $1 a day** ($32 a month, CI $11-62; $8 a
  month behind the incumbents); $50 orders: $72 a month; capital needed per release at most $40 / $100. At 3 s:
  $0.2-0.6 a day after removing the one RBNZ print, $0.2 a day behind the incumbents. At 10 s: zero.
- Reaction time needed: matched within about 1-2 s of the scheduled second (detection well under 1 s) on statistics
  offices and the Bank of Russia; that is the incumbents' slot. A few-seconds program (3-10 s) gets only releases
  where the incumbents are late (RBNZ October, Argentina CPI at 18-63 s, which the 10 s window missed).

## Live micro-test

Nothing here deserves a live micro-test. The frozen rule's live condition fails (behind the incumbents the 3 s
$20 cell is $6.8 a month, below $10); a home program reacting in a few seconds would be testing queue luck against
three established programs. The free step is the paper probe above: log our own detection time and the book at
1-second steps at the December releases, compare with the tape afterwards, and only reconsider money if our
detection is at or before T + 0.7 s and stale offers are still resting at T + 1 s on at least three releases.

## Limitations

- Small and concentrated: 40 fixed-second releases, 11 with a 1 s fill; UK CPI October is 21% of the 1 s cell and
  RBNZ October 87% of the 3 s cell. Most series have 1-4 releases in four months; per-series dollars are anecdotes.
- Fill model: S is an assumption, U an upper bound, BI a pessimistic bound; the block-time stamp (1 s resolution,
  1.06-3.33 s lag, order inside a block not match order) cannot tell T + 0 from T + 2 s.
- The winner is known to the simulation (no parse or mapping errors). On the tape, takers who bought a losing
  outcome below 0.95 in the first 30 s lost $119 in total over 16 releases (`out/diag.json`), against an $8.3K pool
  in the same window: wrong-bucket buying is rare there, but one wrong $20 order erases about three good fills. Fee 0.01 used throughout; the economics fee was
  0.036-0.048 before 2026-11-21 (a few cents per order at these prices).
- Scheduled times are the publishers' standing times (S2 August rows and all S1 tier-B rows), not fetched from the
  publishers today; Bank of Israel August and UK GDP Q2 did not move at their time (zeros here). The 7 S1 releases
  "dropped" in the earlier study are zeros here.
- Class N anchor is the first print >= 0.90; it measures "after the fastest", not "after publication".
- Part 2 is from Chicago through the lab proxy, at a quiet time; RBNZ and IBGE refuse this IP, which may not hold
  for a home line in Serbia. The ONS cache behaviour at 07:00:00 is unknown.
- The census lists come from 61 gamma tags; a non-US release event outside those tags would be missing.

## Ideas, not tested

- **China CPI looks like a fixed-second race where everyone is late (post-hoc, descriptive).** NBS publishes at
  09:30 Beijing (01:30:00 UTC; the new December events carry an end time of exactly 01:30 UTC). In all four
  releases Jul-Oct the first stale print is at block 21, 15, 17 and 9 after 01:30:00 (match about T + 6 to T + 18 s),
  by the same incumbents, with $106-666 of stale profit within 2 minutes per release ($1.66K in four releases). Either
  NBS posts several seconds after 09:30:00 or the incumbents read a slow route; only a live poll of the NBS Chinese
  and English pages on 9 Dec 01:30 UTC can tell. This would need its own protocol (class F with T = 01:30:00), not a
  re-labelling of this one.
- **Argentina CPI (INDEC 16:00 ART) is slow for everybody:** first stale prints 18-63 s after the second in 3 of 4
  releases ($426 in two minutes, 6 wallets). A 15-60 s window was not a cell here. No December market seen yet (the
  monthly series usually lists mid-month).
- Bank of Israel: the August pool ($2.9K) printed 32 minutes after the assumed 16:00 local time; the real
  announcement time should be checked before any measurement.
- Record the books of the December non-US events at 1 s around the release (part of the paper probe) to see how much
  of the resting depth survives to T + 1 s and T + 3 s.
- Check whether ONS purges its Cloudflare edge at 07:00:00 (poll the predictable November bulletin URL and the ONS API
  at 16 Dec 06:59:50-07:00:30 UTC) and whether a home line in Serbia gets 403 from RBNZ and IBGE.
