# Rewards yield map, 26-29 November 2026: results

Protocol `protocol.md`, sha256 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb at the start
(20:48:50 UTC) and at the end (see the last section). Implementation choices: `NOTES_IMPL.md` (written before phase B
of the main run). Every number below is in a file under `out/` (git-ignored) or `data/rewards_yield_map/`; the file is
named next to each block.

## Verdict: INCONCLUSIVE

The verdict rule of the protocol, condition by condition (reporting period 28-29 November, all four days complete):

| condition (CANDIDATE needs all) | value | met |
|---|---|---|
| account net > 0 under fill model P | +163.65 USD a day (+81.8% a day on 200 USD) | yes |
| account net > 0 under fill model O | +162.05 USD a day (+81.0% a day) | yes |
| account reward after the 1-USD rule >= 1 USD a day | 189.59 (P) / 190.58 (O) USD a day | yes |
| universe test: net per market-day of the chosen placement (half band, P) > 0 | +0.779 USD (se 0.213) | yes |
| universe test: t by event > 2 | 3.65 (427 events) | yes |
| universe test: at least 100 market-days | 2,539 | yes |
| check "recording gaps": at most 10% of sampled market-days miss prints | **48 of 105 = 45.7%** by the rule written in NOTES_IMPL (choice 18) | **no** |

Files: `out/verdict.json` (verdict before the print check: CANDIDATE), `out/account.json`, `out/tapecheck.json`.

The protocol says: if more than 10% of sampled market-days miss prints, the fill results are not trustworthy and the
verdict is INCONCLUSIVE. Under the operational rule fixed before the tape was downloaded (a market-day misses prints
when more than 5% of its Data API trades have no archive print at the same YES price within 0.0005 in
[t_api - 60 s, t_api + 5 s]), 45.7% are flagged, so the verdict is INCONCLUSIVE.

What the flags are, read after the fact (`out/tapecheck_diag.json`, not a rule change): no sampled market-day has fewer
archive prints than API trades (103 of 105 have exactly equal counts, 2 have more archive prints; 4,874 archive prints
against 4,870 API trades); every one of the 4,870 API trades has an archive print with the same size in the window and
a YES price within 1 cent. The unmatched trades are trades whose API price is not on the 1-cent grid (for example
0.398, 0.343, 0.257: the taker's execution price), while the archive print is at the resting level (0.40, 0.34, 0.26).
So the flag measures price representation, not missing rows; under a count reading of "miss prints" the share is 0%,
and then every CANDIDATE condition holds. The rule was written first and is kept; the owner decides whether the
operational definition was the intended one.

Independently of that check, the size of the account result rests on one mechanism that the public data cannot
validate (section "Limitations", first item): the half-band quote placed at the midpoint of wide, nearly empty books
collects most or all of small pools. 64% of the reporting-period net of the chosen placement over the universe
(1,271 of 1,979 USD) comes from the 185 of 2,539 market-days (7%) whose median competitors' score was 0, and 81% of the
account's reporting-period reward (306 of 379 USD under P) comes from market-days with a median competitors' score
below 10 (`out/universe_market_days.csv`, `out/account_reward_report_P.csv`).

A CANDIDATE, if the owner reads the check the second way, allows no money: only a paper quoter on live books and,
after the owner's word and a funded account, one live measurement of the minimum quote in at most three markets with a
loss limit written first, to read the reward actually paid.

## Universe

`out/checks.json` ("universe"), `data/rewards_yield_map/params.json`.

- Reward snapshot taken for this study: 2026-11-30T20:49:19Z .. 20:53:52Z, 30,500 rows, 905 with a rate >= 20 USD a
  day (`data/rewards_yield_map/reward_markets_2026-11-30T204919Z.json`). Old snapshot: 2026-11-27 15:40 UTC.
- Candidate markets (rate >= 20 on some day 26-29 by the protocol rule): 1,399; gamma facts for 1,387 (12 not
  returned, family "unknown").
- Universe (rate >= 20 USD a day and minimum quote <= 200 USD at the first valid minute): **4,637 market-days, 1,383
  markets, 448 events (gamma event)**. Market-days by day: 762 / 1,336 / 1,307 / 1,232 (26 / 27 / 28 / 29). 185 of
  4,822 rate-qualified market-days with a book failed the 200-USD test.
- Pool a day in the universe: 81,204 / 113,272 / 111,867 / 107,810 USD.
- Share of the pool whose rate rests on the older (27 November) snapshot: 84.8% / 86.4% / 84.1% / 79.9%. Most
  configurations in the new snapshot start on 28-30 November or later, so for most market-days the 27 November
  configuration applies under the protocol rule.

## The choice (26-27 November, model P)

`out/verdict.json`, `out/variants.csv`.

| placement (P) | net per universe market-day, 26-27 Nov |
|---|---|
| k0 (at the best bid) | -0.536 USD |
| k1 | -0.280 USD |
| k2 | -0.277 USD |
| **half band** | **+2.714 USD** (chosen) |

Excluded families (choice-period net of the half-band placement under P negative): **mentions, ornn-gpu,
soccer-other-futures**.

## The 200-dollar account

`out/account.json`, `out/account_fills_*.csv`, `out/account_reward_*.csv`. Placement half band, families above
excluded, budget 200 USD, reserve minimum size x 1 USD per market, 1-USD rule per market per day.

| period | fill model | USD a day | % a day on 200 | reward a day | fill result a day | markets | market-days | fills | pairs (shares) | worst day |
|---|---|---|---|---|---|---|---|---|---|---|
| 28-29 Nov (reporting) | P | **+163.65** | **+81.8%** | 189.59 | -25.95 | 10 | 16 | 48 | 480 | +124.37 |
| 28-29 Nov (reporting) | O | **+162.05** | **+81.0%** | 190.58 | -28.54 | 10 | 16 | 61 | 600 | +120.40 |
| 26-27 Nov (reference) | P | +103.12 | +51.6% | 108.32 | -5.19 | 8 | 16 | 7 | 20 | +44.88 |
| 26-27 Nov (reference) | O | +101.32 | +50.7% | 108.32 | -6.99 | 8 | 16 | 8 | 20 | +41.28 |

Daily (reporting, P): 28 Nov reward 262.80, fills -59.88, net +202.92; 29 Nov reward 116.38, fills +7.99, net
+124.37 USD. Capital in use about 190 USD every minute. The account sat in 8-10 small markets at a time (minimum size
20, one at 50): US gas price buckets (pool 100-187 USD a day), a Spanish municipal election market, Hong Kong lowest
temperature buckets, "Democratic 2028 odds" range markets, a Fear & Greed index market whose date had already
passed (fill result -38.40 USD on 28 Nov), a Canadian unemployment bucket. Fill values: 36 settled, 12 at the end mark
(P).

These numbers are what the frozen model gives. They are not a forecast of what a real 200-dollar account would earn:
see Limitations.

## The map

Full tables: `out/tables.md` (generated by `s8_tables.py` from `out/map_*.csv`), per market `out/map_market.csv`,
per market-day `out/universe_market_days.csv`. "comp. score" = competitors' in-band score (bound C, median over valid
sample minutes); "min-quote reward" = reward of the minimum quote of the chosen placement per universe market-day
after the 1-USD rule, under bound C and (C') the one-maker sensitivity; markouts are per share, chosen placement,
model P, with t by event in the csv files.

### By family, all four days (half band; P and O)

| family | markets | market-days | pool USD/day | comp. score | min-quote reward USD/md (C / C') | md under 1 USD | markout 120 min / settle-or-end USD/share | net/md P (t) | net/md O (t) |
|---|---|---|---|---|---|---|---|---|---|
| ornn-gpu | 468 | 1,870 | 51,841 | 3,515 | 0.30 / 0.38 | 89% | -0.015 / -0.009 | -0.19 (-1.5) | -0.10 (-0.7) |
| finance-other | 75 | 278 | 9,895 | 3,401 | 1.83 / 2.01 | 73% | -0.020 / -0.022 | 1.00 (2.0) | 0.82 (2.0) |
| weather-temperature | 182 | 437 | 8,917 | 21 | 3.92 / 4.18 | 22% | -0.015 / -0.013 | 2.37 (6.3) | 3.56 (10.4) |
| economics | 151 | 477 | 8,017 | 45 | 9.51 / 9.72 | 35% | -0.027 / -0.021 | 8.85 (2.8) | 8.60 (2.9) |
| elections | 94 | 270 | 7,372 | 2,123 | 2.91 / 3.04 | 76% | -0.014 / -0.015 | 1.07 (0.8) | 1.62 (1.3) |
| geopolitics | 115 | 366 | 4,662 | 1,896 | 1.23 / 1.26 | 83% | -0.013 / -0.012 | 1.00 (2.7) | 1.04 (2.8) |
| tech-ai | 75 | 262 | 4,552 | 942 | 1.15 / 1.24 | 81% | -0.016 / -0.007 | 0.73 (2.2) | 0.95 (2.9) |
| culture-other | 39 | 105 | 2,897 | 670 | 1.74 / 1.82 | 67% | -0.026 / -0.034 | 1.10 (2.0) | 1.01 (1.9) |
| politics | 26 | 86 | 1,997 | 4,119 | 0.57 / 0.60 | 81% | -0.016 / +0.003 | 0.65 (1.8) | 0.46 (1.1) |
| counters | 49 | 138 | 1,825 | 30 | 5.95 / 6.11 | 38% | -0.021 / -0.023 | 2.08 (1.0) | 1.92 (1.1) |
| finance-earnings | 19 | 60 | 1,376 | 55 | 6.02 / 6.27 | 35% | +0.010 / +0.012 | 6.10 (2.9) | 5.33 (2.9) |
| mentions | 12 | 48 | 650 | 646 | 0.09 / 0.16 | 92% | -0.010 / -0.038 | -0.49 | -0.48 |
| unknown (not in gamma) | 8 | 32 | 434 | 21,966 | 0.00 / 0.00 | 100% | n/a | 0.00 | 0.00 |
| esports-cs2-other | 19 | 51 | 406 | 53 | 6.07 / 6.08 | 53% | -0.152 / -0.057 | 5.98 (3.7) | 5.16 (10.9) |
| finance-prices | 3 | 12 | 190 | 2,137 | 0.00 / 0.00 | 100% | n/a | 0.00 | 0.21 |
| tennis-futures | 6 | 21 | 182 | 14,623 | 0.14 / 0.20 | 90% | -0.013 / -0.007 | -0.14 (-0.6) | -0.05 (-0.4) |
| sports-other | 8 | 24 | 180 | 73 | 2.83 / 2.83 | 75% | -0.036 / -0.060 | 2.14 (1.9) | 2.32 (3.0) |
| culture-awards | 5 | 15 | 139 | 3,950 | 0.83 / 0.91 | 80% | n/a | 0.83 (1.1) | 0.83 (1.1) |
| esports-lol-other | 5 | 15 | 120 | 5 | 10.91 / 10.93 | 27% | -0.065 / -0.024 | 10.60 (6.1) | 10.52 (5.7) |
| mma-futures | 3 | 8 | 90 | 18 | 10.46 / 10.78 | 12% | -0.040 / -0.065 | 10.14 (2.7) | 6.58 (1.2) |
| crypto-level | 2 | 7 | 88 | 1,305 | 0.89 / 1.08 | 57% | -0.003 / +0.017 | 3.75 (1.2) | 6.41 (1.4) |
| soccer-top-futures | 2 | 6 | 75 | 2,885 | 0.00 / 0.00 | 100% | +0.006 / +0.003 | 0.05 (0.4) | 0.05 (0.4) |
| cfb-futures | 2 | 6 | 71 | 105 | 2.03 / 2.37 | 33% | -0.061 / -0.134 | -3.33 (-2.4) | -3.71 (-2.1) |
| soccer-other-futures | 3 | 8 | 71 | 32 | 1.58 / 1.61 | 62% | -0.240 / -0.287 | 0.14 (0.1) | 0.14 (0.1) |
| weather-other | 3 | 9 | 70 | 254 | 0.29 / 0.34 | 78% | -0.100 / -0.110 | -2.27 (-1.1) | -1.91 (-1.0) |
| esports-dota2-other | 2 | 8 | 70 | 0 | 28.43 / 28.45 | 0% | -0.355 / -0.470 | 26.08 | 26.08 |
| crypto-other | 3 | 6 | 68 | 380 | 2.26 / 2.72 | 17% | -0.002 / +0.000 | 2.36 (1.3) | 2.36 (1.3) |
| nfl-futures | 2 | 5 | 47 | 2 | 6.87 / 7.24 | 20% | +0.006 / -0.062 | 6.13 (1.6) | 5.21 (1.1) |
| nba-futures | 1 | 3 | 28 | 41 | 2.96 / 3.28 | 0% | +0.007 / +0.000 | 2.96 | 6.51 |
| other | 1 | 4 | 25 | 5,012 | 0.00 / 0.00 | 100% | -0.100 / -0.215 | -1.08 | -0.85 |

(pool USD/day = sum of daily rates over the family's universe market-days / 4 days; source `out/map_fam_all.csv`.
The same table for the choice and the reporting period: `out/map_fam_choice.csv`, `out/map_fam_report.csv`, and in
`out/tables.md`.)

Reading: the largest pool, Ornn GPU prices (52 K USD a day, about half of the universe pool of 103.5 K USD a day averaged over the four days), is the least useful to a small
quote: competitors' score 3,515 in the band, the minimum quote earns 0.30 USD a market-day and 89% of its market-days
fall under the 1-USD minimum. The money for a minimum quote is in markets where the band is nearly empty:
temperature, economics buckets, counters, earnings, small esports props.

### Splits, reporting period (half band; files `out/map_<split>_report.csv`)

| split | class | markets | md | pool USD/day | min-quote reward USD/md | md under 1 USD | net/md P (t) | net/md O (t) |
|---|---|---|---|---|---|---|---|---|
| rate | 20-50 | 887 | 1,703 | 25,464 | 1.44 | 76% | 0.76 (3.3) | 0.89 (4.1) |
| rate | 50-200 | 268 | 493 | 20,000 | 2.35 | 68% | 0.94 (1.6) | 1.32 (2.4) |
| rate | > 200 | 176 | 343 | 64,376 | 1.53 | 76% | 0.62 (1.0) | 0.96 (1.5) |
| 24 h volume | < 1k | 728 | 1,418 | 34,545 | 2.06 | 70% | 1.53 (5.7) | 1.59 (6.4) |
| 24 h volume | 1k-10k | 417 | 779 | 34,271 | 1.02 | 79% | -0.10 (-0.3) | 0.30 (1.0) |
| 24 h volume | 10k-100k | 156 | 297 | 33,448 | 1.32 | 81% | -0.18 (-0.2) | -0.02 (0.0) |
| 24 h volume | >= 100k | 24 | 45 | 7,576 | 0.76 | 78% | -1.22 (-0.5) | -0.03 (0.0) |
| minimum size | 20 | 536 | 983 | 27,055 | 3.12 | 52% | 2.19 (6.0) | 2.45 (7.2) |
| minimum size | 30 | 16 | 31 | 534 | 1.21 | 71% | -1.43 (-1.3) | -0.16 (-0.1) |
| minimum size | 50 | 289 | 563 | 23,831 | 0.75 | 93% | 0.21 (0.5) | 0.25 (0.6) |
| minimum size | 100 | 80 | 146 | 6,377 | 2.20 | 73% | -1.65 (-1.0) | -1.42 (-1.1) |
| minimum size | 200 | 409 | 816 | 52,042 | 0.35 | 89% | -0.01 (-0.1) | 0.18 (0.9) |
| quiet pool (rate >= 100, volume < 5,000) | yes | 130 | 247 | 28,245 | 2.40 | 70% | 1.39 (2.2) | 1.77 (2.5) |
| quiet pool | no | 1,195 | 2,292 | 81,594 | 1.55 | 75% | 0.71 (3.2) | 0.90 (4.2) |

### Eight variants (all universe market-days; `out/variants.csv`)

| variant | period | md | reward/md | fill result/md | net/md (t by event) | net per capital-day | fills | markout 5 / 30 / 120 min / settle-or-end USD/share |
|---|---|---|---|---|---|---|---|---|
| k0P | 26-27 | 2,098 | 1.92 | -2.46 | -0.54 (-2.1) | -0.0056 | 5,199 | -0.0144 / -0.0145 / -0.0138 / -0.0128 |
| k0P | 28-29 | 2,539 | 1.80 | -2.10 | -0.30 (-1.4) | -0.0035 | 8,720 | -0.0088 / -0.0090 / -0.0087 / -0.0082 |
| k0O | 26-27 | 2,098 | 1.70 | -1.00 | 0.69 (2.0) | 0.0073 | 16,984 | -0.0014 / -0.0015 / -0.0016 / -0.0015 |
| k0O | 28-29 | 2,539 | 1.49 | -0.08 | 1.41 (2.9) | 0.0165 | 27,705 | +0.0002 / 0.0000 / 0.0000 / -0.0001 |
| k1P | 26-27 | 2,098 | 0.94 | -1.21 | -0.28 (-1.4) | -0.0030 | 2,890 | -0.0153 / -0.0154 / -0.0136 / -0.0108 |
| k1P | 28-29 | 2,539 | 0.96 | -1.24 | -0.28 (-1.6) | -0.0034 | 4,725 | -0.0104 / -0.0102 / -0.0100 / -0.0088 |
| k1O | 26-27 | 2,098 | 0.88 | -1.30 | -0.42 (-2.2) | -0.0045 | 5,056 | -0.0084 / -0.0084 / -0.0077 / -0.0068 |
| k1O | 28-29 | 2,539 | 0.89 | -0.73 | 0.15 (0.8) | 0.0019 | 8,384 | -0.0038 / -0.0041 / -0.0037 / -0.0029 |
| k2P | 26-27 | 2,098 | 0.38 | -0.66 | -0.28 (-2.2) | -0.0031 | 1,927 | -0.0153 / -0.0143 / -0.0116 / -0.0087 |
| k2P | 28-29 | 2,539 | 0.50 | -0.72 | -0.22 (-1.8) | -0.0027 | 3,085 | -0.0095 / -0.0092 / -0.0099 / -0.0075 |
| k2O | 26-27 | 2,098 | 0.36 | -0.44 | -0.08 (-0.4) | -0.0009 | 2,729 | -0.0096 / -0.0092 / -0.0073 / -0.0040 |
| k2O | 28-29 | 2,539 | 0.45 | -0.61 | -0.17 (-1.0) | -0.0021 | 4,418 | -0.0057 / -0.0056 / -0.0054 / -0.0044 |
| halfP | 26-27 | 2,098 | 3.38 | -0.66 | 2.71 (2.9) | 0.0293 | 2,131 | -0.0200 / -0.0191 / -0.0172 / -0.0123 |
| halfP | 28-29 | 2,539 | 1.63 | -0.85 | **0.78 (3.7)** | 0.0097 | 3,434 | -0.0161 / -0.0165 / -0.0156 / -0.0138 |
| halfO | 26-27 | 2,098 | 3.30 | -0.54 | 2.76 (3.1) | 0.0299 | 3,312 | -0.0112 / -0.0106 / -0.0097 / -0.0066 |
| halfO | 28-29 | 2,539 | 1.54 | -0.56 | 0.98 (4.7) | 0.0122 | 5,362 | -0.0081 / -0.0078 / -0.0067 / -0.0061 |

The net per market-day of the half-band placement fell from 2.71 USD (26-27) to 0.78 USD (28-29) under P, mostly
through the reward (3.38 to 1.63 USD a market-day). The reward the protocol computes is always after the 1-USD rule;
the amount removed by the rule per variant is in `out/variants.csv` (reward_removed_1usd).

### 20 markets with the highest net per capital-day in the choice period (`out/top20_choice.csv`)

14 of the 20 are economics buckets, 3 temperature, 2 elections, 1 counters. Their choice-period net was 412.60 USD in
total (half band, P); in the reporting period the same markets made 303.96 USD (one had no reporting-period
market-day); 4 of the 20 lost money in the reporting period and 2 made exactly 0, the largest loss a temperature bucket at -10.49 USD
(fills -19.60 USD against 9.11 USD of reward).

### Wallet line, for information (`out/wallets_daily.csv`)

44 wallets are in `data/r3/reward_wallets.json` (the protocol says 45). Sum of their REWARD activity from the public
Data API: 8,661-11,271 USD a day on 15-23 November, 20,144 USD on 24 November, 22,888 / 24,536 / 22,275 / 22,903 /
21,965 / 21,029 USD on 25-30 November. Their daily change of `trade_pnl` (user-pnl, 1-day points) swings between
-95,362 and +77,750 USD a day over 26-29 November. The pool increase of 24-27 November roughly doubled what these
farmers are paid.

## Checks

`out/checks.json`, `out/tapecheck.json`, `out/tapecheck_md.csv`, `out/tapecheck_diag.json`,
`data/rewards_yield_map/build/qc_*.json`.

| check | value |
|---|---|
| Recording gaps, rule of NOTES_IMPL 18 (40 markets, seed 7; 135 market-days, 105 with API trades) | 48 of 105 market-days flagged = 45.7% (> 10%: fill results not trustworthy under this rule) |
| same, counts | archive prints 4,874 vs API trades 4,870; 0 market-days with fewer archive prints; 103 equal, 2 more |
| same, price within 1 cent and same size in [t-60 s, t+5 s] | 4,870 of 4,870 API trades (diagnostic, after the fact) |
| Data API requests | 41, no 429, no 403, 1 request per 2 s |
| Book quality gate: invalid sample instants among universe market-minutes | 3.72% (quote instants 3.72%) |
| Book gate over all candidate instants (incl. closed markets) | valid 92.95%, rebuilt best != feed best 0.24%, book unknown 1.90% |
| Print side convention (sample instants before each print) | bid-side prints at or below mid 95,599 vs above 7,653 (92.6%); ask-side at or above mid 93,910 vs below 7,098 (93.0%) |
| Reward share in [0, 1] | min 0.0, max 1.0 |
| Income of a market-day never above its daily rate | max income / rate = 1.000 (reached: market-days with nobody else in the band) |
| Realised win rate of fills priced 0.40-0.60, resolved (half band, O) | 0.509 (Wilson 0.485-0.534), 1,575 fills, 104 events, mean price 0.499 |
| Look-ahead | quotes at t_m use the book visible at t_m (receive time); reward sample at t_m + 30 s; day-D parameters only from snapshots with start_date <= D |
| Fill values (all variants) | 44,957 at settlement, 61,104 at the end mark (2026-11-30 05:00 UTC), 0 missing |
| Markets resolved in the universe | 251 of 1,383 |
| Archive rows of an unknown asset (dropped) | 733 of 425,068,395 extracted rows |

## Limitations

1. **New quotes and empty bands.** The largest single driver of the positive numbers is the half-band quote placed at
   the midpoint of wide books (for example best bid 0.04, best ask 0.94) where nobody else rests in the band. The
   model credits it with up to the whole daily pool and fills it only from prints recorded against the real book.
   A real quote at the midpoint changes the book: sellers and buyers who did not trade at 0.04 / 0.94 would trade
   against it, and other farmers would join the band. Neither is in the archive. 64% of the chosen placement's
   reporting-period net comes from the 7% of market-days with a median competitors' score of 0.
2. The recording-gap check failed under its pre-written rule for a reason that looks like price representation (see
   the verdict section); the fills themselves are not missing in the sample.
3. Reward rates: 80-86% of the pool rests on the 27 November snapshot; configurations that changed twice between the
   two snapshots are not visible.
4. Whether a pool is paid as configured to a new small account, and whether the 1-USD minimum is per market or per
   account, cannot be read without a funded account.
5. 2 days of choice and 2 days of reporting; unresolved markets valued at the 05:00 UTC end mark of 30 November
   (61,104 of 106,061 fill valuations across variants).
6. Queue position (P and O bracket it), owner of each resting order (bound C, sensitivity C'), the exact sampling
   instants: as in the protocol.

What public data cannot tell (repeated from the protocol): queue position; which maker owns which order; whether
rewards under a dollar are cut per market or per account; the exact sampling instants; whether the pool is paid as
configured to a new small account; how competitors react to a new quote; rates between the two snapshots where a
configuration changed twice.

## Ideas, not tested

- Split the map and the account by the competitors' score at t_m (empty band, thin band, crowded band) to show how
  much of the result needs an empty band; and a placement capped at the real best bid (never improving the book by
  more than a few ticks) as a variant that does not assume new flow.
- Re-run the recording-gap check with a 1-cent price tolerance or a count rule, if the owner reads "miss prints" as
  missing rows.
- Paper quoter on live books in the economics, temperature and counters families with a recorded reward share, before
  any funded measurement.
- Drop markets whose event date has passed but are still rewarded (the Fear & Greed market quoted on 28 November).

## What was run (counts)

- Archive: 101 hours (2026-11-26T00 .. 2026-11-30T04), 46.9 GB of category files downloaded, 0 download retries, raw
  files deleted after extraction; 425,068,395 rows of candidate markets extracted (`data/rewards_yield_map/ext/`).
- Book replay: 15 shard-days (3 shards x 5 days), about 140 s each; 6,677,280 in-universe market-minutes
  (`data/rewards_yield_map/build/min_<day>.s<j>.parquet`, explicit schema).
- Variants: 8 (4 placements x 2 fill models), each over all four days; account runs: 4 (2 periods x 2 fill models).
- HTTP: 61 reward-table pages (clob), at most 140 gamma requests (70 batches of 20, open then closed), 41 Data API trade requests, 44 wallets x (1-2
  activity + 1 user-pnl) requests; 0 HTTP 429, 0 HTTP 403.
- One code test of `s5_sim.py` on 26 November alone before all days were built (NOTES_IMPL, process note); one build
  restart after a memory kill (no definition changed).

## Hashes

protocol.md sha256 at start (20:48:50 UTC): 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb
protocol.md sha256 at end (Mon Nov 30 21:32:55 UTC 2026): 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb
