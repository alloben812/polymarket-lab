# R4-05 results: the expensive side at the birth of a market (follow the first buyer at 0.70-0.90)

Executed by the executing agent on 2026-12-01 (start 08:04:57 UTC, end 10:01:36 UTC by `date -u`, 117 minutes). Protocol, round2/COMMON.md and round1/COMMON.md were read completely first and not edited; sha256 at the start and at the end (identical): protocol.md `5ad6631f407e75be38ab94179fdd2931cb96bb668ed83ee5ede2d9c1ff80a7d3`, round2/COMMON.md `127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8`, round1/COMMON.md `1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38`. Implementation decisions: `NOTES_IMPL.md` (frozen copy `NOTES_IMPL.frozen.md`, saved 08:14:46 UTC before any deciding number; addenda after it are listed there).

## Verdict

**KILL.** Rule F (follow the first taker buy at 0.70-0.90 in a new market, 20 USD at the displayed asks 60 s later, sell into the displayed bids 24 h after the entry) returned -11.06% pooled over 375 entries in 227 events; the event-bootstrap 5th-95th percentile is -12.80% to -9.40%, so the whole interval lies below zero.

Every condition of the protocol, in its order, with the value (INCONCLUSIVE first):

| Order | Condition | Value | Fires |
|---|---|---|---|
| 1 INCONCLUSIVE | under 100 entries | 375 | no |
| 1 INCONCLUSIVE | under 30 events | 227 | no |
| 1 INCONCLUSIVE | decision exit taken from displayed bids for under 60% of the USD entered | 99.12% of entry USD (entry-level version 99.12%); 3 entries (60 USD) settled before the exit moment | no |
| 2 KILL | RET zero or negative | RET = -0.1106 | **yes** |
| 2 KILL | 5th percentile zero or negative | -0.1280 | **yes** |
| 2 KILL | one event carries over 30% of the positive results | largest event (e1463392) 6.2% | no |
| 2 KILL | one creation day carries over 70% | largest day (2026-11-26) 30.1% | no |
| 3 CANDIDATE | not KILL and RET at least +0.03 | not reached (KILL fired) | no |

No INCONCLUSIVE condition fired, so the KILL conditions were applied: two of the four fire (RET and the 5th percentile; the 95th percentile is -0.0940, also below zero). The registry entry B15 is closed with this number. A subset that looks better (below) does not reopen it.

### Deciding numbers

| Item | Value |
|---|---|
| Sample | births of classes L and S (R4-04 definition), created 2026-11-25 02:00 to 2026-11-28 18:00 UTC; hours processed 118 (2026-11-25T02 to 2026-11-29T23); esports, short-life markets (scheduled life under 25 h) and short crypto slugs apart; sports not read |
| Births in the sample | 6600 births (L 6198, S 402) in 863 events |
| Triggers of rule F | 549 markets; entry made 375; no ask at or under 0.90 at +60 s (no entry) 174; exit after the record 0 |
| N entries / events / markets / calendar days / event families | 375 / 227 / 375 / 4 / 141 |
| USD entered (notional) / spent including fees | 6849.67 / 6869.46 (entry fees 19.79, sale fees 23.35) |
| RET at the decision exit (displayed bids, after fees) | -0.1106 (5th -0.1280, 95th -0.0940) |
| RET at the adjusted midpoint at +24 h (no sale fee) | -0.0681 (5th -0.0826, 95th -0.0541); coverage 100.0% of cost |
| RET holding to the outcome (no sale fee; outcome known) | -0.0560 (5th -0.1054, 95th -0.0071); coverage 64.6% of cost (135 entries have no 0/1 outcome yet) |
| Largest share of one event in the sum of positive entry results | 6.22% (top 3 17.29%, top 10 38.42%, over 95 events with a positive result) |
| Largest share of one creation day | 30.11% (2026-11-26; top 3 days 78.8%) |
| Share of entry USD whose exit came from displayed bids | 99.12%; remainders the bids could not absorb: 0 entries, 0 shares |
| RET before fees | -0.1047 |
| Chronological halves (by creation time) | first half -0.1008 (188 entries, 5th -0.1254, 95th -0.0789); second half -0.1202 (187 entries, 5th -0.1474, 95th -0.0943) |

Reading: the loss is not a fee effect (RET without any fee -0.1047) and not an entry-delay effect (entry 5 s after the trigger -0.1048, 300 s -0.1221). The follower buys at a mean 0.028 above the trigger price (the first buyer has already lifted the best ask), the mark at +24 h is lower than the entry price on average, and the sale into the bids costs a further spread (mean 0.032 below the midpoint per share). Every split of table 1 is negative at the decision exit.

## Tables

### Table 1. RET by class, category, creation day, price paid by the first taker, market age at the trigger (three marks; event-bootstrap 5th-95th percentile)

`bids` = decision exit (displayed bids, after fees); `mid` = adjusted midpoint at +24 h; `out` = held to the outcome (only entries whose market has a 0/1 outcome; `out_cov` = share of the subset's cost with an outcome). Price paid = price of the first taker's print (0.70-0.80 is [0.70, 0.80), 0.80-0.90 is [0.80, 0.90]).

| split | value | entries | events | cost | bids [5th, 95th] | mid [5th, 95th] | out [5th, 95th] | out_cov |
|---|---|---|---|---|---|---|---|---|
| cls | L | 344 | 202 | 6332.900 | -0.108 [-0.127, -0.092] | -0.067 [-0.083, -0.054] | -0.064 [-0.116, -0.014] | 0.665 |
| cls | S | 31 | 26 | 536.500 | -0.138 [-0.224, -0.066] | -0.075 [-0.130, -0.022] | 0.090 [-0.014, 0.193] | 0.413 |
| cat | ai | 23 | 13 | 444.600 | -0.162 [-0.240, -0.094] | -0.115 [-0.184, -0.062] | no outcome yet | 0.000 |
| cat | crypto | 7 | 5 | 140.200 | -0.164 [-0.244, -0.101] | -0.143 [-0.225, -0.076] | 0.223 [0.189, 0.257] | 0.286 |
| cat | crypto.bitcoin | 12 | 5 | 240.400 | -0.057 [-0.126, 0.061] | -0.043 [-0.106, 0.070] | -0.014 [-0.146, 0.185] | 0.417 |
| cat | earnings | 8 | 8 | 81.100 | -0.246 [-0.537, 0.010] | -0.088 [-0.249, 0.071] | 0.142 [0.142, 0.142] | 0.054 |
| cat | economy | 11 | 5 | 201.500 | -0.096 [-0.279, -0.010] | -0.055 [-0.261, 0.029] | no outcome yet | 0.000 |
| cat | elections | 2 | 1 | 38.400 | -0.326 [-0.326, -0.326] | -0.294 [-0.294, -0.294] | no outcome yet | 0.000 |
| cat | finance | 13 | 9 | 256.400 | -0.192 [-0.362, -0.093] | -0.060 [-0.156, -0.003] | 0.059 [-0.265, 0.285] | 0.551 |
| cat | geopolitics | 24 | 15 | 443.400 | -0.150 [-0.290, -0.053] | -0.101 [-0.222, -0.015] | 0.176 [0.176, 0.176] | 0.038 |
| cat | politics | 10 | 5 | 194.000 | -0.041 [-0.108, 0.042] | -0.008 [-0.067, 0.067] | no outcome yet | 0.000 |
| cat | pop-culture | 27 | 17 | 444.100 | -0.092 [-0.152, -0.031] | -0.038 [-0.082, 0.005] | 0.072 [-0.139, 0.278] | 0.280 |
| cat | tech | 6 | 3 | 118.700 | -0.053 [-0.082, -0.031] | -0.006 [-0.038, 0.017] | no outcome yet | 0.000 |
| cat | weather | 225 | 135 | 4175.600 | -0.098 [-0.118, -0.080] | -0.063 [-0.080, -0.047] | -0.069 [-0.121, -0.019] | 0.960 |
| cat | world | 7 | 6 | 90.900 | -0.209 [-0.282, -0.107] | -0.156 [-0.222, -0.060] | no outcome yet | 0.000 |
| created_day | 2026-11-25 | 94 | 60 | 1707.800 | -0.118 [-0.155, -0.088] | -0.070 [-0.103, -0.041] | -0.051 [-0.168, 0.058] | 0.543 |
| created_day | 2026-11-26 | 99 | 59 | 1783.000 | -0.077 [-0.108, -0.048] | -0.041 [-0.069, -0.015] | -0.094 [-0.188, 0.001] | 0.683 |
| created_day | 2026-11-27 | 104 | 65 | 1916.900 | -0.153 [-0.192, -0.116] | -0.096 [-0.127, -0.067] | 0.058 [-0.041, 0.145] | 0.549 |
| created_day | 2026-11-28 | 78 | 47 | 1461.800 | -0.088 [-0.115, -0.063] | -0.063 [-0.088, -0.038] | -0.120 [-0.212, -0.028] | 0.846 |
| price_band | 0.70-0.80 | 190 | 143 | 3565.800 | -0.135 [-0.158, -0.114] | -0.083 [-0.101, -0.065] | -0.078 [-0.155, -0.004] | 0.702 |
| price_band | 0.80-0.90 | 185 | 135 | 3303.600 | -0.084 [-0.110, -0.061] | -0.052 [-0.074, -0.032] | -0.028 [-0.095, 0.040] | 0.585 |
| age_band | 0-1 h | 88 | 70 | 1449.600 | -0.112 [-0.154, -0.070] | -0.072 [-0.114, -0.032] | -0.011 [-0.107, 0.084] | 0.799 |
| age_band | 1-6 h | 287 | 188 | 5419.900 | -0.110 [-0.129, -0.093] | -0.067 [-0.083, -0.053] | -0.072 [-0.136, -0.011] | 0.604 |

Small categories (under 15 entries) carry intervals that mean little; the largest, weather (daily temperature ladders), is also negative. Top event families by cost (decision exit):

| family | entries | cost | result | ret |
|---|---|---|---|---|
| highest-temperature-in-wellington-on | 11 | 213.835 | -11.437 | -0.053 |
| highest-temperature-in-tokyo-on | 11 | 208.462 | -11.348 | -0.054 |
| highest-temperature-in-paris-on | 11 | 204.928 | -32.514 | -0.159 |
| highest-temperature-in-seoul-on | 10 | 200.403 | -20.856 | -0.104 |
| highest-temperature-in-london-on | 9 | 164.707 | -13.374 | -0.081 |
| highest-temperature-in-chengdu-on | 7 | 140.209 | -8.828 | -0.063 |
| bitcoin-above-on | 7 | 140.209 | -16.136 | -0.115 |
| japan-gdp-growth-in-q4 | 7 | 140.152 | -9.287 | -0.066 |
| lowest-temperature-in-paris-on | 8 | 137.101 | -7.140 | -0.052 |
| highest-temperature-in-shanghai-on | 8 | 136.432 | -0.970 | -0.007 |
| elon-musk-of-tweets | 7 | 135.968 | -12.632 | -0.093 |
| highest-temperature-in-lucknow-on | 8 | 132.828 | -14.662 | -0.110 |

### Table 2. Replication of R4-04's table of first trades by price paid (age 0-6 h, classes L and S, all prints; gross result per USD of the printed side; this sample next to R4-04's)

`res_24h` = (mark at +24 h minus price) x size over USD, mark as in R4-04 (adjusted midpoint, settlement, last valid, last print); `res_outcome` = at the outcome. Intervals: event bootstrap, 5th-95th percentile. Buckets as R4-04 (right-open: 0.70-0.90 excludes 0.90 itself). R4-04 columns are copied from its `out/table2_price_bucket.csv` (births 20-23 Nov, no intervals).

| side | price_paid | prints | usd | res_24h [5th, 95th] | res_outcome [5th, 95th] | cov_outcome | r04_usd | r04_res_24h | r04_res_outcome |
|---|---|---|---|---|---|---|---|---|---|
| buy | <0.10 | 448 | 1273.000 | 0.082 [-0.056, 0.224] | -0.171 [-0.734, 0.611] | 0.400 | 16746.000 | -0.457 | -0.955 |
| buy | 0.10-0.30 | 1669 | 12167.000 | 0.030 [-0.084, 0.146] | -0.317 [-0.538, -0.037] | 0.646 | 51165.000 | -0.510 | -0.746 |
| buy | 0.30-0.70 | 2883 | 55544.000 | 0.050 [0.014, 0.087] | 0.026 [-0.107, 0.158] | 0.633 | 95065.000 | 0.009 | 0.092 |
| buy | 0.70-0.90 | 2175 | 59261.000 | 0.036 [-0.001, 0.074] | 0.096 [0.015, 0.162] | 0.671 | 162266.000 | 0.081 | 0.126 |
| buy | >0.90 | 3764 | 167183.000 | -0.009 [-0.025, -0.000] | 0.005 [-0.000, 0.011] | 0.786 | 345681.000 | 0.024 | 0.037 |
| sell | <0.10 | 366 | 185.000 | -1.061 [-2.063, -0.428] | 0.087 [-2.105, 0.893] | 0.425 | 4008.000 | 0.503 | 0.990 |
| sell | 0.10-0.30 | 251 | 1656.000 | -0.044 [-0.174, 0.084] | 0.129 [-0.487, 0.634] | 0.346 | 3261.000 | 0.155 | 0.864 |
| sell | 0.30-0.70 | 461 | 5977.000 | -0.027 [-0.072, 0.013] | -0.082 [-0.226, 0.120] | 0.468 | 10822.000 | -0.158 | -0.215 |
| sell | 0.70-0.90 | 207 | 4549.000 | -0.005 [-0.059, 0.034] | -0.167 [-0.236, -0.060] | 0.314 | 13448.000 | -0.156 | -0.182 |
| sell | >0.90 | 115 | 2710.000 | 0.011 [-0.003, 0.027] | -0.045 [-0.061, -0.026] | 0.361 | 10474.000 | -0.024 | -0.038 |

Reading: the buys at 0.70-0.90 keep their sign but are smaller than in R4-04 (0.036 at +24 h, interval -0.001 to 0.074; R4-04 0.081); the buys under 0.30 did NOT lose 46-51% at +24 h in this sample (0.082 and 0.030), they lose at the outcome (-0.171 and -0.317) with wide intervals; the USD under 0.30 is a small fraction of R4-04's (1273 + 12167 against 16746 + 51165). The R4-04 pattern is therefore only partly reproduced on births it did not read. Note the gap between the first trades' result at +24 h (0.036, at the first buyer's own price) and rule F (-0.0681 at the midpoint): the follower pays the price after the first buyer has lifted the asks, plus the spread.

### Table 3. Mirror rules (decide nothing)

G: follow the first taker buy under 0.30 (20 USD at the asks up to 0.30, +60 s, exit +24 h as in F). H: after that trigger buy 20 USD of the OTHER token at its asks, only if its best ask is in [0.70, 0.90], walking up to 0.90. Cap of G and the band of H fixed in NOTES_IMPL.md section 9.

| rule | triggers | entries | events | cost | bids [5th, 95th] | mid [5th, 95th] | out [5th, 95th] |
|---|---|---|---|---|---|---|---|
| G | 594 | 371 | 204 | 5169.300 | -0.462 [-0.517, -0.408] | -0.320 [-0.380, -0.257] | -0.576 [-0.711, -0.424] |
| H | 594 | 287 | 194 | 5350.900 | -0.153 [-0.179, -0.129] | -0.091 [-0.111, -0.073] | -0.028 [-0.087, 0.029] |

### Table 4. Excluded classes apart (rule F, same code; not in the deciding numbers)

| class | triggers | entries | events | cost | bids [5th, 95th] | mid [5th, 95th] | out [5th, 95th] |
|---|---|---|---|---|---|---|---|
| short_life | 329 | 234 | 123 | 4051.100 | -0.006 [-0.066, 0.052] | -0.007 [-0.067, 0.052] | -0.006 [-0.066, 0.052] |
| esports | 116 | 103 | 60 | 2019.400 | -0.112 [-0.246, 0.008] | -0.112 [-0.245, 0.008] | -0.107 [-0.241, 0.015] |

`short_life` = replayed markets with scheduled end minus creation under 25 h (mostly daily price-hit and temperature markets that settle inside 24 h, hence exits at settlement). `esports`: age from the gamma creation time. Short crypto slug markets (`<asset>-updown-...`) are not replayed (no book): 14 births met the birth rule in the window and 0 had a trigger-like print, so nothing is simulated for them. (Short-slug markets are listed about 24.4 h before their 5-minute window on every day of the archive: slug epoch minus new_market hour has a median of 24.4 h, range 23.9-24.9 h in this window. The R4-04 birth rule, a first record within 1-2 h of the new_market hour, therefore finds almost none here; R4-04 reported a much larger count for this class, for a reason I did not investigate; the class is out of the deciding sample either way.) Sports: not read (about 200 MB an hour in the archive, as in R4-04).

### Table 5. Depth

- Triggers with an entry book: 549; median USD offered at or under 0.90 at the entry moment: 41.2; share of triggers with no ask at or under 0.90: 31.7%.
- Entries with an exit from bids: 372; median USD bid at the exit moment (all levels): 926.7.
- Entries: 375; share filled in full (20 USD): 83.2%; median entry price 0.835.

### Table 6. Sensitivities and checks (decide nothing)

| variant | entries | events | cost | bids [5th, 95th] | ret_mid | ret_out |
|---|---|---|---|---|---|---|
| F | 375 | 227 | 6869.500 | -0.111 [-0.128, -0.094] | -0.068 | -0.056 |
| F_5s | 391 | 233 | 7040.700 | -0.105 [-0.121, -0.089] | -0.063 | -0.053 |
| F_300s | 360 | 222 | 6913.300 | -0.122 [-0.140, -0.106] | -0.078 | -0.057 |
| F_5usd | 375 | 227 | 1842.100 | -0.099 [-0.115, -0.083] | -0.060 | -0.043 |
| F_100usd | 375 | 227 | 27375.200 | -0.163 [-0.182, -0.144] | -0.098 | -0.085 |
| F_nofee | 375 | 227 | 6849.700 | -0.105 [-0.122, -0.088] | -0.065 | -0.054 |
| F without augmented Other | 375 | 227 | 6869.500 | -0.111 [-0.128, -0.094] | -0.068 | -0.056 |
| F live only (no frozen entry/exit snapshot) | 373 | 227 | 6829.400 | -0.113 [-0.130, -0.096] | -0.070 | -0.059 |
| F without triggers contradicting the pre-print book | 351 | 218 | 6501.200 | -0.114 [-0.132, -0.097] | -0.072 | -0.063 |
| F without the 3 largest events by entry USD | 357 | 224 | 6521.400 | -0.113 [-0.132, -0.097] | -0.071 | -0.056 |
| F only triggers that are the first taker buy of their token | 307 | 200 | 5579.400 | -0.107 [-0.127, -0.090] | -0.066 | -0.066 |
| F only rate established in the docs | 327 | 195 | 6058.900 | -0.106 [-0.124, -0.089] | -0.065 | -0.056 |
| F only exits from displayed bids (not settled before exit) | 372 | 226 | 6809.400 | -0.114 [-0.131, -0.098] | -0.071 | -0.060 |
| F only entries filled in full | 312 | 194 | 6258.100 | -0.116 [-0.134, -0.098] | -0.073 | -0.059 |
| F bootstrap over families | 375 | 141 | 6869.500 | -0.111 [-0.130, -0.094] | -0.068 | -0.056 |

`F_5s`, `F_300s`: entry 5 s / 300 s after the trigger (exit 24 h after that entry); `F_5usd`, `F_100usd`: entry size; `F_nofee`: no fee on the buy and the sale. The last row resamples event families instead of events.

## What would make this untrustworthy (checks done)

- **Side mislabelling.** R4-04 established the taker-side convention on 50 prints (50 of 50, state 100 ms before the print). On this sample, of the 549 rule F triggers in classes L and S, 543 have a two-sided pre-print book and 92.3% of them are consistent with a taker buy (price at or above the best ask minus 0.0005). Without the contradicting triggers RET is -0.1143 (351 entries): no change in sign or size.
- **Look-ahead in the entry.** By construction the entry book is the replayed state after every event with receive time <= trigger + 60 s, taken before the first later event. Checked: all 375 entries have entry time = trigger time + 60 s exactly (True); an independent replay by a plain loop of the raw hour 2026-11-27T05 (26 markets, snapshots 5 s, 60 s and 300 s after the trigger) gave identical books (all levels and sizes) for 87 of 87 snapshots; a second implementation of the walks (numpy cumulative sums) re-priced 120 entries and 66 exits into bids with a largest difference of 3.6e-15; the repair pass (below) reproduced all 260 snapshots and 71 triggers of the main pass before the hole. Against R4-04's minute series (a grid of 60 s, so the book can move inside the minute) the snapshot adjusted midpoint agrees on 65.9% of 1988 snapshots and on 85.7% of the 757 where the series shows no change in the next minute; the rest are small quote movements (median difference 0.015); this check is weaker than the raw replay and decides nothing.
- **Exit from a midpoint instead of bids.** The decision exit is the walk into displayed bids with no price floor; the midpoint is a separate mark. 99.1% of the entry USD exits through bids, 0 entries have a remainder, 3 entries settled before the exit moment. The median bid depth at the exit is 927 USD against a 20 USD position.
- **Outcomes of one week moving together.** Four creation days, all negative at the decision exit (2026-11-25 -0.118, 2026-11-26 -0.077, 2026-11-27 -0.153, 2026-11-28 -0.088); 375 entries in 141 event families (weather ladders are 61% of the cost, RET -0.098); the largest family (what-price-will-bitcoin-hit) carries 10.9% of the positive results; resampling families gives the 5th-95th percentile -0.130 to -0.094; without the three largest events RET -0.113.
- **Frozen recordings.** A snapshot is frozen if the market printed more than 60 s after the last book update of the stored token. Frozen entry snapshots: 0.00%, frozen exit snapshots: 0.53%; RET with live entries only -0.113. The last book update at the entry snapshot was never older than 10 minutes.
- **Fee rates.** 48 of 375 entries are in categories whose rate the documentation file does not settle (politics, ai, earnings, world, science, business): 0.05 was used. RET on the entries with an established rate only: -0.106; without fees -0.105.
- **Selection by the entry condition.** 31.7% of the triggers (174 of 549) have no ask at or under 0.90 60 s later and give no entry; 17 of them have no ask at all and 157 have a best ask above 0.90 (median 0.94); they are the expensive triggers (mean trigger price 0.849 against 0.796 for the entries; share without entry 14% of the triggers in 0.70-0.80 and 43% in 0.80-0.90), so the protocol's cap of 0.90 removes the triggers after which the best ask is above 0.90 or missing, and the deciding numbers describe the rest. 135 entries (35% of cost) have no 0/1 outcome yet, so the outcome column describes the markets that settled by 1 Dec (mostly daily markets).
- **A hole in the archive and a repair.** The main extraction pass lost the archive hour 2026-11-29T19 (the download failed four times; R4-04's loop, kept unchanged, skips such an hour and goes on, which would leave the replayed books stale afterwards). The markets that could be affected (created from 28 Nov 12:00 UTC, the only ones with an entry or exit moment after 29T19:00) were re-read from 28T12 to 29T23 in a repair pass with a retry and no hole; their table rows come from the repair pass (`s2c_merge.py`), and on the overlap before the hole the two passes are identical (see above). Hours processed: all 118 (2026-11-25T02 to 2026-11-29T23).
- **Memory and files.** Peak resident memory of the extraction process, sampled every 0.5 s from 08:31 (every 30 s before): 2327 MiB (2.27 GiB) in the first run on an esports hour (below 2.5 GB but with little margin; the pass was stopped after a completed hour and restarted with that file in two market batches), 1883 MiB in the second run and 1350 MiB in the repair pass. No archive file is left on disk (0 raw files), new files under `data/round4_r05_birth_favourite/`: 212 MB.
- **Class membership.** L and S are R4-04's definition; esports and short-life markets are excluded from the deciding numbers and reported in table 4. Short-life is defined by the scheduled end date (gamma `endDate` minus `createdAt`), as the protocol says (R4-04 had used the actual close time).
- **Trigger reading.** The protocol sentence admits two readings of 'first taker buy of a token'; the trigger used is the first taker buy print in the band, and 79.8% of the triggers are also the first taker buy of their token. Restricting to those triggers: RET -0.107 (307 entries).

## Hosts, requests, deviations

- Hosts touched: `huggingface.co` (tree listing and file downloads of the recorded-book archive; files are served after a redirect from `us.aws.cdn.hf.co`) and `gamma-api.polymarket.com` (public market records). Both are on the allowed list of round2/COMMON.md, so their robots.txt was not read (as in R4-04). No other host, no data API, no CLOB. User-Agent `research-probe/1.0` everywhere.
- Requests from my own log: gamma 35 (all HTTP 200, no 429, no 403; one request per 2.1 s; 2006 ids for the esports candidates and a refresh of the outcomes of the trigger markets). Hugging Face: the extraction pass does not log its requests; derived from the hour tables, at least 2785 requests (one tree listing per hour read, 153 in total, and one download per category file, 2612 in total, over the main pass, the repair pass and the independent replay check; retries and multi-part files are not counted, so the true number is somewhat higher; the four failed attempts for 29T19 are in addition). One archive download in flight at any time; the pass does not record HTTP status codes (a failed download is retried by the code; the only failure that survived the retries was the hour 29T19, and no 403 stopped anything).
- Deviations from the task or the rules, all disclosed: (1) memory in the first run reached 2.27 GiB on esports hours (limit 2.5 GB; under it, but with little margin, so I changed the code for the remaining hours); (2) the archive hour 29T19 failed and was repaired by a second pass (above); (3) the candidate set was restricted to markets listed from 25 Nov 01:00 (neutral for births); (4) short test runs of s4/s5/s6 on the first 33 hours (12 rule F triggers, numbers not used) and a gamma refresh ran beside the extraction (a second, light process, memory far below 0.5 GB); (5) no sports files read; the scripts were made independent of the absolute repo path by a mechanical text substitution after the runs (all outputs recomputed and byte-identical; `mk_extract.py` regenerates the extraction code with R4-04's literal root); (6) the exit moment of an entry after the end of the record excludes the entry (none occurred in the deciding sample); (7) no independent auditor ran: the checks in `check/` are mine.

## Ideas, not tested

These come from reading the tables after the numbers existed. None is a variant of this test and none can reopen B15.
- Resting bids instead of lifting asks: Table 2 shows that taker SELLS at 0.70-0.90 lost at the outcome (see the sell rows) and taker buys there gained at the outcome; a resting bid at 0.70-0.90 would buy from such sellers without paying the spread, but would face adverse selection and queue position; needs the queue model of the earlier maker tests and a protocol of its own.
- The band 0.80-0.90 is less negative than 0.70-0.80 at the decision exit (table 1); a narrower band is a new hypothesis with its own sample.
- The stricter reading of the trigger (the first taker buy of the token must itself be in the band) is a different rule; its subset is shown only as a check row.
- Following into the daily temperature ladders only, or excluding them (60% of the cost), would be a category rule; the weather rows are negative at all three marks.
- An exit at the outcome instead of +24 h would avoid the sale spread, but table 1 shows the outcome mark also negative on the entries that settled by 1 Dec; the entries without an outcome are the markets that had not settled by 1 Dec (all categories except weather are mostly in this group), so a re-read after they settle would be informative.

## Files

`studies/gaps/round4/r05_birth_favourite/`: `NOTES_IMPL.md`, `NOTES_IMPL.frozen.md`, `PROGRESS.md`, `results.md`; scripts `mk_extract.py` (builds `s2_extract.py` from R4-04's final pass), `s1_gamma_esports.py`, `s2_extract.py`, `mk_extract_fix.py`, `s2b_extract_fix.py`, `s2c_merge.py`, `s3_refresh.py`, `s4_marks.py`, `s5_entries.py`, `s6_tables.py`, `s7_report.py`, `s8_meta.py`, `mon.sh`, `mon2.sh` (memory samplers), `check/c1_snapcheck.py`, `check/c2_midcheck.py`, `check/c3_walkcheck.py`. `out/`: `entries_F.csv` (one row per rule F trigger: trigger time, entry time, exit time, token index, price paid, USD, fees, the three marks, source of the exit; `deciding` marks the 375 rows of the deciding sample), `entries_GH.csv` (rules G and H), `events.csv` (one row per event of the deciding sample), `table1_splits.csv`, `table2_replication.csv`, `table3_rules_GH.csv`, `table4_excluded.csv`, `table5_depth.csv`, `table6_sensitivities.csv`, `families_top.csv`, `numbers.json`, `tables.md`, `check_midseries.json`, `check_repair_overlap.json`, `check_snapshots_replay.json`, `check_walks.json`, `run_meta.json`. Large intermediates are in `data/round4_r05_birth_favourite/` (git-ignored). To recompute: `mk_extract.py`, `s1_gamma_esports.py`, `s2_extract.py <first> <last> <deadline>`, `mk_extract_fix.py`, `s2b_extract_fix.py 2026-11-28T12 2026-11-29T23 <deadline>`, `s2c_merge.py`, `s3_refresh.py`, `s4_marks.py`, `s5_entries.py`, `s6_tables.py`, `s8_meta.py`, `s7_report.py` (all with `python3 -I`; the extraction needs the archive).
