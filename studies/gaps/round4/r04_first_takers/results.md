# R4-04 results: census of the first takers of a new market (registry RND3-04, decides B14)

Executed 2026-12-01 by the executing agent. Start `date -u` Tue Dec  1 05:41:05 UTC 2026, end Tue Dec  1 07:54:38 UTC 2026. sha256 of protocol.md `3328c51bf3b00b975d56afd50f76a25ecd67e4e0650355e4747a19843846f7af` and of round2/COMMON.md `127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8` (round1/COMMON.md `1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38`), identical at the start and at the end. Rules frozen at commit 936b901; nothing was edited, no threshold changed, no variant added.

## Verdict: **NEUTRAL**

None of the three INCONCLUSIVE conditions fired, so the kill-style conditions below were applied in the order EMPTY, SELLERS, BUYERS, NEUTRAL.

Every condition and its value (classes L and S together; sports, esports and short crypto excluded; marks as fixed in NOTES_IMPL.md):

| condition | value | threshold | holds |
|---|---|---|---|
| events with a birth (INCONCLUSIVE if under) | 1669 | 20 | True |
| taker-side check on 50 prints (INCONCLUSIVE if under) | 100% (50 of 50) | 95% | True |
| USD of first trades with no +24 h mark (INCONCLUSIVE if over) | 0.0% | 30% | True |
| D1, USD of taker buys at age 0-6 h per recorded day (EMPTY if under) | 175,023.2 (buys 670,922 USD over 3.833 days) | 50 | True |
| D2, result of those buys at +24 h per USD bought | -0.0169 | <= -0.05 (SELLERS) or >= +0.05 (BUYERS) | at most -0.05: False; at least +0.05: False |
| bootstrap of D2 over events, 5th / 95th percentile (2,000 resamples, seed 20261201) | -0.0503 / +0.0190 | 95th below 0 (SELLERS), 5th above 0 (BUYERS) | p95<0: False; p5>0: False |
| largest share of one event in D1 | 15.9% (event key `e1435243`) | 50% | True |
| D3, taker sells at +24 h per USD sold (no verdict) | -0.0365; bootstrap -0.1195 / +0.0220; sells 42,013 USD | none | negative means the resting buyers won |

Top events in D1: top 1 15.9%, top 3 32.0%, top 10 55.0% of 444 events with a first buy; largest day 2026-11-23 carries 38.0% of D1 (top 3 days 83.7%).

In words: first buyers of new markets are not absent (D1 is far above 50 USD a day) and they were not clearly paid or clearly fleeced at the +24 h mark: D2 = -0.0169 per USD with a 5th-95th percentile interval over events of -0.0503 / +0.0190, which reaches neither -0.05 nor +0.05 and contains zero, so the protocol's answer is NEUTRAL, not SELLERS or BUYERS. The same reading for taker sells (no verdict): D3 = -0.0365, -0.1195 / +0.0220. Scope: births of 3.83 days (20 Nov 00:00 to 23 Nov 20:00 UTC) out of the 10-day sweep period, because the extraction stopped at its time limit after 122 of 240 hours; sports files were not read.

Chronological halves of the birth window (buys, D2 and its 5th/95th percentile): first half -0.0372 (-0.0850 / +0.0370, buy USD 299,553); second half -0.0005 (-0.0200 / +0.0220, buy USD 371,370). Halves of D3: -0.0067 and -0.0618. D1 by half (USD a day): 78,144.2 (first half) and 96,879.0 (second half; the day divisor is the whole window, so the two add to D1).

Sensitivities that change the reading (all in the first table below, none decides): live book marks only D2 +0.0108 (-0.0077 / +0.0254) and D3 -0.1077 (-0.1928 / -0.0063); without the three largest events D2 +0.0192 (+0.0038 / +0.0323); with esports added D2 -0.0817 (-0.1258 / -0.0228). Under the protocol's own set none of these crosses the verdict thresholds for D2 except the esports addition (the protocol excludes sports), which would have read SELLERS on D2 alone; esports is treated as sports here (NOTES_IMPL.md section 2), a choice made before any number.

## What was measured

Hours processed 122 (2026-11-20T00 to 2026-11-25T01); the birth window is 2026-11-20 00:00 to 2026-11-23 20:00 UTC (3.833 days): the end is 30 h before the last processed hour so that the first six hours and the +24 h mark lie inside the record. Hours of the sweep period not processed (time budget): 2026-11-25T02 to 2026-11-29T23 (118 hours). Fetch failures: none.

Births in the deciding set: 7091 markets (L 5888, S 1203) in 1669 events; 2246 of them have a print at age 0-6 h (2279 market-days, 5 calendar days with first trades); first-trade prints: 14714 buys and 2688 sells. Births of other classes in the window: {"short_crypto": 3401, "esports": 1985}; sports births (new_market rows of the sports files, not read): 79302. Candidate accounting for the 27,380 non-sports, non-slug-short-crypto candidates: {"no_record_in_hours": 13343, "birth": 10476, "created_outside_window": 3414, "no_gamma_record": 147}. Augmented negative-risk 'Other' markets among the deciding births: 0. gamma orderMinSize of the deciding births: {"5.0": 7091} (the adjusted midpoint uses 5 shares).

Sports (reported apart, sports files not read): 79302 births by new_market hour inside the window; 1690 of them have a print in clock hours h0..h0+5; 8,822 prints and 817,616 USD notional (all sides together, no marks) = 213,291 USD a day.

Marks of the deciding first trades by source (USD share): see the table 'Source of the +24 h mark' below.

## Tables


### Sensitivities of the deciding numbers (no verdict attached; buys = D2 side, sells = D3 side)

| name | buy_usd | D1 | D2 | D2_p5 | D2_p95 | D3 | D3_p5 | D3_p95 | top1 |
|---|---|---|---|---|---|---|---|---|---|
| deciding (as pre-registered) | 670922.3611 | 175023.2246 | -0.0169 | -0.0503 | 0.0190 | -0.0365 | -0.1195 | 0.0220 | 0.1588 |
| live book marks only (src24=book) | 287184.9057 | 74917.8015 | 0.0108 | -0.0077 | 0.0254 | -0.1077 | -0.1928 | -0.0063 | 0.1159 |
| without marks settled before +24h | 350380.5028 | 91403.6094 | 0.0100 | -0.0068 | 0.0240 | -0.0912 | -0.1752 | 0.0015 | 0.0950 |
| without last-print / last-valid marks | 607726.7640 | 158537.4167 | -0.0193 | -0.0523 | 0.0186 | -0.0403 | -0.1237 | 0.0196 | 0.1743 |
| without replay-inconsistent prints | 629648.8744 | 164256.2281 | -0.0159 | -0.0480 | 0.0170 | -0.0556 | -0.1196 | 0.0008 | 0.1560 |
| without augmented 'Other' markets | 670922.3611 | 175023.2246 | -0.0169 | -0.0503 | 0.0190 | -0.0365 | -0.1195 | 0.0220 | 0.1588 |
| with esports added | 1448863.5799 | 377964.4121 | -0.0817 | -0.1258 | -0.0228 | 0.0323 | -0.0037 | 0.0680 | 0.1318 |
| class L only | 627108.8747 | 163593.6195 | -0.0178 | -0.0519 | 0.0208 | -0.0331 | -0.1152 | 0.0211 | 0.1699 |
| class S only | 43813.4864 | 11429.6051 | -0.0039 | -0.0475 | 0.0426 | -0.1144 | -0.3134 | 0.2584 | 0.4694 |
| first half of the birth window | 299552.8229 | 78144.2147 | -0.0372 | -0.0850 | 0.0370 | -0.0067 | -0.1698 | 0.0590 | 0.3557 |
| second half of the birth window | 371369.5382 | 96879.0100 | -0.0005 | -0.0200 | 0.0220 | -0.0618 | -0.1464 | 0.0125 | 0.1559 |
| without the largest event | 564386.0492 | 147231.1433 | 0.0066 | -0.0111 | 0.0242 | -0.0695 | -0.1434 | 0.0021 | 0.1026 |
| without the three largest events | 456014.6407 | 118960.3411 | 0.0192 | 0.0038 | 0.0323 | -0.0934 | -0.1631 | 0.0011 | 0.0730 |

### By category (classes L+S, first trades; descriptive, no verdict attached)

| category | births | events | buy_usd | D2 | sell_usd | D3 |
|---|---|---|---|---|---|---|
| crypto | 539 | 38 | 232686.8181 | -0.0566 | 15939.4571 | -0.0089 |
| crypto.bitcoin | 109 | 9 | 139130.7733 | -0.0374 | 11950.3179 | -0.0518 |
| weather | 3548 | 261 | 103677.4593 | -0.0033 | 1280.0424 | -0.1723 |
| ai | 398 | 25 | 75842.4763 | 0.0289 | 6257.6605 | 0.0098 |
| pop-culture | 200 | 26 | 64532.8048 | 0.0365 | 2150.7419 | 0.0097 |
| tech | 44 | 8 | 37392.8260 | 0.0480 | 3726.7069 | -0.1765 |
| finance | 2106 | 52 | 5626.6286 | 0.0540 | 126.7889 | -0.1378 |
| economy | 74 | 9 | 4850.2460 | 0.0699 | 223.8143 | 0.2245 |
| politics | 26 | 6 | 3776.5451 | 0.0552 | 183.7574 | -0.0283 |
| earnings | 7 | 6 | 1700.5298 | 0.0919 | 109.3908 | 0.0528 |
| geopolitics | 24 | 3 | 935.0839 | -0.0029 | 32.4264 | -0.0105 |
| elections | 7 | 1 | 415.4851 | -0.0160 | 5.6000 | -2.3911 |
| uncategorised | 8 | 1 | 354.6847 | 0.0954 | 25.7978 | 0.1701 |

### Table 1: by class and age (births = births of the class in the window; esports and short crypto: age from the first record; sports: see text)

| class | age | births | prints | buy_usd | sell_usd | buy_res_24h | sell_res_24h | buy_res_7d | sell_res_7d | buy_res_outcome | sell_res_outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L | 0-1 h | 5888 | 3308 | 89514.3123 | 1290.9111 | -0.0197 | 0.0447 | -0.0392 | 0.1777 | -0.0230 | 0.1845 |
| L | 1-6 h | 5888 | 13273 | 537594.5624 | 38948.8403 | -0.0175 | -0.0356 | -0.0188 | -0.0246 | -0.0163 | -0.0247 |
| L | 6-24 h | 5888 | 54981 | 1932150.0802 | 303976.2472 | 0.0027 | 0.0250 | -0.0140 | 0.0705 | -0.0129 | 0.0709 |
| S | 0-1 h | 1203 | 182 | 8497.9772 | 34.4649 | 0.0166 | 0.2862 | 0.2270 | -0.2677 | 0.3063 | -0.0374 |
| S | 1-6 h | 1203 | 639 | 35315.5092 | 1738.2859 | -0.0088 | -0.1223 | 0.0392 | 0.5219 | 0.0018 | 0.6322 |
| S | 6-24 h | 1203 | 2744 | 103528.7027 | 14807.6393 | 0.1076 | -0.0041 | 0.0863 | 0.1653 | 0.1150 | 0.1233 |
| esports | 0-1 h | 1985 | 1433 | 155541.0502 | 7515.5541 | -0.2577 | 0.9654 | -0.2585 | 0.9654 | -0.2585 | 0.9654 |
| esports | 1-6 h | 1985 | 9349 | 622400.1686 | 228584.0339 | -0.1075 | 0.0142 | -0.1080 | 0.0144 | -0.1080 | 0.0144 |
| esports | 6-24 h | 1985 | 90417 | 8223809.5332 | 2340415.5647 | -0.0058 | 0.0013 | -0.0061 | 0.0014 | -0.0061 | 0.0014 |
| short_crypto | 0-1 h | 3401 | 3903 | 115938.4341 | 2753.7209 | 0.0602 | -0.1275 | 0.0607 | -0.1283 | 0.0607 | -0.1283 |
| short_crypto | 1-6 h | 3401 | 11470 | 277934.9901 | 17901.5807 | -0.1235 | 0.3451 | -0.1235 | 0.3451 | -0.1235 | 0.3451 |
| short_crypto | 6-24 h | 3401 | 12932 | 919947.1316 | 148178.4882 | 0.0544 | -0.3645 | 0.0544 | -0.3645 | 0.0544 | -0.3645 |

### Table 1b: share of USD with a mark (coverage of the three result columns)

| class | age | buy_cov_24h | sell_cov_24h | buy_cov_7d | sell_cov_7d | buy_cov_outcome | sell_cov_outcome |
|---|---|---|---|---|---|---|---|
| L | 0-1 h | 1.0000 | 1.0000 | 0.8149 | 0.7203 | 0.9191 | 0.7263 |
| L | 1-6 h | 1.0000 | 1.0000 | 0.7936 | 0.7906 | 0.8348 | 0.8019 |
| L | 6-24 h | 1.0000 | 1.0000 | 0.7714 | 0.5476 | 0.8114 | 0.5577 |
| S | 0-1 h | 1.0000 | 1.0000 | 0.7544 | 0.5818 | 0.9837 | 0.7109 |
| S | 1-6 h | 1.0000 | 1.0000 | 0.8201 | 0.6006 | 0.8933 | 0.9295 |
| S | 6-24 h | 1.0000 | 1.0000 | 0.8118 | 0.9001 | 0.8823 | 0.9669 |
| esports | 0-1 h | 1.0000 | 1.0000 | 0.9954 | 1.0000 | 0.9954 | 1.0000 |
| esports | 1-6 h | 1.0000 | 1.0000 | 0.9915 | 0.9997 | 0.9915 | 0.9997 |
| esports | 6-24 h | 1.0000 | 1.0000 | 0.9942 | 0.9937 | 0.9942 | 0.9937 |
| short_crypto | 0-1 h | 0.9991 | 0.9991 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| short_crypto | 1-6 h | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| short_crypto | 6-24 h | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |

### Table 2: first trades (age 0-6 h, classes L+S) by price paid for the printed token

| side | price_paid | prints | usd | res_24h | res_7d | res_outcome |
|---|---|---|---|---|---|---|
| buy | <0.10 | 1604 | 16745.8308 | -0.4565 | -0.9617 | -0.9554 |
| buy | 0.10-0.30 | 1991 | 51165.4628 | -0.5095 | -0.8332 | -0.7461 |
| buy | 0.30-0.70 | 3157 | 95064.5584 | 0.0085 | 0.0926 | 0.0920 |
| buy | 0.70-0.90 | 2512 | 162265.8961 | 0.0815 | 0.1474 | 0.1257 |
| buy | >0.90 | 5450 | 345680.6130 | 0.0242 | 0.0378 | 0.0368 |
| sell | <0.10 | 1131 | 4008.4866 | 0.5033 | 0.9929 | 0.9899 |
| sell | 0.10-0.30 | 377 | 3260.8280 | 0.1549 | 0.8800 | 0.8637 |
| sell | 0.30-0.70 | 435 | 10821.5552 | -0.1577 | -0.2208 | -0.2146 |
| sell | 0.70-0.90 | 376 | 13447.7422 | -0.1563 | -0.2239 | -0.1823 |
| sell | >0.90 | 369 | 10473.8902 | -0.0235 | -0.0389 | -0.0381 |

### Table 4a: births per UTC day of creation by class

| day | L | S | esports | short_crypto | sports (new_market hour) |
|---|---|---|---|---|---|
| 11-20 | 1931 | 84 | 382 | 890 | 17929 |
| 11-21 | 1216 | 55 | 597 | 887 | 24565 |
| 11-22 | 1055 | 462 | 353 | 878 | 25382 |
| 11-23 | 1686 | 602 | 653 | 746 | 11426 |

### Table 4b: births per UTC hour of creation by class

| hour | L | S | esports | short_crypto |
|---|---|---|---|---|
| 0 | 72 | 41 | 14 | 144 |
| 1 | 4 | 45 | 14 | 145 |
| 2 | 71 | 47 | 10 | 145 |
| 3 | 220 | 40 | 56 | 144 |
| 4 | 0 | 40 | 37 | 145 |
| 5 | 2645 | 43 | 77 | 194 |
| 6 | 209 | 40 | 80 | 144 |
| 7 | 316 | 41 | 87 | 146 |
| 8 | 0 | 40 | 37 | 144 |
| 9 | 539 | 40 | 13 | 144 |
| 10 | 137 | 41 | 193 | 144 |
| 11 | 0 | 40 | 34 | 144 |
| 12 | 75 | 40 | 21 | 145 |
| 13 | 96 | 128 | 86 | 146 |
| 14 | 0 | 40 | 68 | 147 |
| 15 | 77 | 50 | 307 | 144 |
| 16 | 46 | 40 | 326 | 145 |
| 17 | 686 | 180 | 102 | 167 |
| 18 | 47 | 119 | 104 | 146 |
| 19 | 27 | 43 | 89 | 145 |
| 20 | 0 | 20 | 47 | 108 |
| 21 | 4 | 21 | 24 | 108 |
| 22 | 0 | 0 | 60 | 108 |
| 23 | 617 | 24 | 99 | 109 |

### Table 3: class L, sum of Yes-token midpoints over the markets of an (event, creation hour) group (an exclusive set adds up to 1)

| group type | groups | median markets | median sum of mids at 1 h | p25 | p75 | median |sum-1| at 1 h | median sum at +24 h | groups with +24h | median |sum-1| at +24 h |
|---|---|---|---|---|---|---|---|---|---|
| exclusive (negRisk) groups | 88 | 11.0000 | 2.3152 | 1.3380 | 3.0375 | 1.3153 | 1.1193 | 88 | 0.1192 |
| other groups (ladders by threshold etc.) | 136 | 8.0000 | 3.0000 | 1.9950 | 5.5738 | 2.0000 | 3.2352 | 136 | 2.2352 |

### Table 5: resting USD within 5 cents of the plain midpoint at 1 h after the first record (markets two-sided at that moment)

| class | births with depth point | two-sided at 1 h | median bid USD within 5c | median ask USD within 5c | p25 bid | p75 bid |
|---|---|---|---|---|---|---|
| L | 5888 | 3178 | 0.0000 | 0.0000 | 0.0000 | 0.4000 |
| S | 1203 | 1090 | 0.0000 | 0.0000 | 0.0000 | 2.3000 |
| esports | 1983 | 1841 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

### Source of the +24 h mark by USD of first trades (classes L+S, buys and sells)

| src24 | prints | usd | share_usd |
|---|---|---|---|
| book | 10197 | 301372.8849 | 0.4227 |
| last_print | 348 | 17435.8080 | 0.0245 |
| last_valid | 1257 | 47182.1129 | 0.0662 |
| settled | 5600 | 346944.0574 | 0.4866 |

### First-trade buy USD by day of the print

| day | buy_usd | share |
|---|---|---|
| 2026-11-20 | 107090.9035 | 0.1596 |
| 2026-11-21 | 192461.9195 | 0.2869 |
| 2026-11-22 | 113886.6347 | 0.1697 |
| 2026-11-23 | 255241.5468 | 0.3804 |
| 2026-11-24 | 2241.3567 | 0.0033 |

### Ten largest events in D1 (buy USD at age 0-6 h)

| ev_key | buy_usd | res | share | event_slug |
|---|---|---|---|---|
| e1435243 | 106536.3119 | -15044.0348 | 0.1588 | what-price-will-bitcoin-hit-on-november-21-2026 |
| e1440651 | 57879.1363 | -3793.5907 | 0.0863 | what-price-will-bitcoin-hit-on-november-22-2026 |
| e1446095 | 50492.2721 | -1250.1628 | 0.0753 | what-price-will-bitcoin-hit-on-november-23-2026 |
| e1448088 | 33276.1063 | 1753.6615 | 0.0496 | jensen-huang-out-as-nvidia-ceo-again-byptptpt |
| e1445599 | 25534.9612 | 930.6053 | 0.0381 | h100-average-rental-price-in-december-2026 |
| e1429264 | 23784.9830 | 2194.0499 | 0.0355 | what-price-will-bitcoin-hit-on-november-20-2026 |
| e1417295 | 20564.3329 | 334.5157 | 0.0307 | xqc-finishes-gta-vi-by |
| e1446098 | 17277.5888 | 617.4739 | 0.0258 | what-price-will-ethereum-hit-on-november-23-2026 |
| e1292829 | 16834.7652 | -591.4902 | 0.0251 | what-price-will-bitcoin-hit-in-november-2026 |
| e1435246 | 16729.4349 | -343.5278 | 0.0249 | what-price-will-ethereum-hit-on-november-21-2026 |

## What would make this untrustworthy (checks done)

- Side mislabelling: the 50-print check passed 50 of 50 (`out/side_check_50.csv`); the first attempt, with the book state taken at the print itself, gave 28 of 50, because the book rows caused by a match arrive about 20 ms before its print row; the pre-print state was redefined to 100 ms before the print (before D1-D3, see NOTES_IMPL.md section 3). The 1000 ms variant gave 44 of 50. At scale (all prints at age under 6 h, all replayed classes, 28184 prints): 97.0% have a two-sided pre-print book; of those 7.9% by count and 4.7% by USD contradict their taker side (price on the wrong side of the replayed best price); the sensitivity table drops them.
- Price history instead of prints: not used. Every value is built from `last_trade_price` prints (price, size, side) and marks from the replayed order book or settlement; nothing comes from a price-history endpoint.
- Frozen recordings: the yield map's minute gate (replay best against feed best) was not rebuilt per minute. Used instead: the mark must be a two-sided adjusted midpoint (otherwise it is flagged 'last_valid'), prints are checked against their replayed pre-print book, and the sensitivity 'live book marks only' reports D2 and D3 on marks that are live two-sided books at +24 h. The share of births with a depth point and two-sided at 1 h is in Table 5.
- Augmented negative-risk 'Other': 0 deciding births carry the flag; the sensitivity row 'without augmented Other markets' shows the same numbers with them removed.
- One event or one day carrying the total: top event 15.9%, top 3 32.0%, top 10 55.0%; largest day 38.0%; sensitivities without the largest event and without the three largest events are in the first table; chronological halves of the birth window are there too.
- Marks from a last print instead of a book: by USD of first trades (classes L+S, buys and sells) the +24 h mark is a live book midpoint for 42.3%, a settlement value for 48.7% (markets that closed before +24 h, mostly daily crypto hit-price series), the last valid midpoint after the print for 6.6%, a stale last print for 2.4%, missing for 0%. Sensitivities drop settled marks, drop last_valid/last_print marks, and use live book marks only.
- Replay fidelity: only the stored token's rows are applied (rows of the other token in the same market are skipped; counts in `data/.../hours/*.done.json`, not in git); the book starts empty at the first record of the market; displayed size, not hidden size; the minimum size for the adjusted midpoint is 5 shares for every market.
- Birth time: createdAt of the public market record; deciding births need the first recorded row within one hour after createdAt (and not earlier than 5 min before). Esports and short-crypto-slug markets have no createdAt here: their age runs from the first recorded row, so their first-trade windows are by construction anchored to the first print/book row (reported apart).
- A market that closes before +24 h (mostly the daily crypto hit-price series) is marked at settlement (kind 'settled'): that part of D2/D3 is the realised outcome, not a market price; its share of USD is in the source table and the sensitivity 'without marks settled before +24 h' removes it.

## Ideas, not tested

These came up while reading the tables. None was tested, none enters the verdict, and the numbers quoted are descriptive cuts of the same sample (not pre-registered).

1. A longshot / favourite split hides inside the neutral total. First buyers of tokens priced under 0.30 lost heavily (Table 2: -0.46 and -0.51 per USD at +24 h, -0.96 and -0.83 at +7 d), buyers at 0.70-0.90 gained (+0.08 at +24 h, +0.15 at +7 d), and first sellers of tokens under 0.10 won (+0.50 at +24 h). A new protocol could fix the price bands in advance and test "do not buy under 0.30 / sell cheap tokens at birth" on a later week. The caveat is size: the cheap buckets hold 16,746 and 51,165 USD of buys over the window.
2. Most of D1 is a few daily series of "What price will bitcoin / ethereum hit on <date>" events (seven of the ten largest events are bitcoin or ethereum hit-price events of consecutive days; the top ten carry 55% of D1). They settle within 24 h, so their +24 h mark is mostly the realised outcome. A test could price these births with a touch-probability model from spot and volatility and compare with the opening offers; the previous day of the series is a natural anchor for the "previous cycle" idea.
3. On live book marks only (sensitivity), taker sells at birth lost (D3 -0.108, 5th-95th percentile -0.193 / -0.006) while taker buys were flat (D2 +0.011). If that were real, resting bids at birth would be paid, but Table 5 shows almost no resting size near the midpoint one hour after the first record (median 0 USD), and sells total only 42,013 USD of notional in 3.8 days: the capacity looks tiny. Worth a separate look only with a queue model and depth that can actually be quoted.
4. Esports (reported apart, age from the first record): first buyers at 0-1 h and 1-6 h lost 0.26 and 0.11 per USD at +24 h while first sellers at 0-1 h gained 0.97. Esports markets open long before the match; an age counted from the match start would be the right clock for a test.
5. Add shorter marks (+1 h, +6 h) to see how fast the book re-prices after the first takers; the +24 h mark mixes in the news of the day, and for a market that settles inside 24 h it is the outcome.
6. The first-hour midpoint of a ladder is not a price (exclusive groups: median sum of Yes midpoints 2.32 at 1 h, 1.12 at +24 h, because books are thin and wide). A ladder-sum test should use executable best offers, not midpoints.
7. Sports births (79,302 new_market rows in the window) were not read from the archive (~200 MB an hour); the sports class is the largest by births, and its first-trade side and marks are unmeasured here.


## Hosts touched, files, deviations

**Hosts touched.** `huggingface.co` (tree listing and file downloads of the recorded-book archive; the files are served after a redirect from `us.aws.cdn.hf.co`) and `gamma-api.polymarket.com` (public market records, 100 condition ids per request, `closed=true` then `closed=false` for ids not found; about 560 requests, one per 2.1 s, none refused, no 429, no 403; every request is logged in `data/round4_r04_first_takers/gamma_requests.log`, not in git). Both hosts are on the allowed list of round2/COMMON.md, so robots.txt and terms were not read first. No other host. User-Agent `research-probe/1.0` everywhere. The Data API (`data-api`) and the CLOB endpoints were not requested.

**Deviations from the rules of the task (all disclosed, none changes a threshold or a definition of the protocol).**
- Memory. The task allowed 2.5 GB for one process. The first extraction versions reached 4.6-6.9 GB of resident memory on crypto hours (about 06:00-06:18 UTC) and a later version 3.8 GB on weather hours (about 06:33-06:44 UTC); each was killed after I saw it, the code was changed (NOTES_IMPL.md addendum 1; weather file in 4 market batches; short-crypto markets not replayed) and the whole pass was rerun from the first hour; the final pass peaked at about 1.5 GB (sampled every 1.5 s over several hours, not continuously). Hours produced by the killed versions were deleted and recomputed.
- Processes. Test runs of the analysis scripts (`s4_marks.py`, `s5_tables.py`) on the first 38 hours ran while the extraction was running (two processes, together under 2.5 GB resident), and a short memory profile of one hour ran beside it. Their numbers are not used.
- New files. The first versions held two or three raw archive hours on disk at once (peak about 850 MB of new files at 06:31 UTC, under the 1 GB limit); the final version deletes each raw file when it is processed and downloads the next hour only after 60% of the current one is done. Final size of `data/round4_r04_first_takers/`: about 450 MB.
- Time. Extraction was stopped by its deadline (07:50 UTC) before all 240 hours of the sweep period were read; the birth window is shortened accordingly (stated in the verdict section). The sports archive files were not read at all (sports is reported apart; they are about 200 MB an hour).
- The existing sweep hour tables hold no prints; the notes' hint that the tapes of the 12,300 markets might hold the first takers was checked and not used (newest 4,000 fills of the largest markets, no creation time). The raw archive was read again instead, which is allowed by COMMON.md.
- NOTES_IMPL.md was written at 06:02 UTC, before any D1-D3 value; addenda after the freeze are listed at its end; the frozen copy is `NOTES_IMPL.frozen.md`.

**Files.** `studies/gaps/round4/r04_first_takers/`: `NOTES_IMPL.md`, `NOTES_IMPL.frozen.md`, `PROGRESS.md`, `results.md`, scripts `s0_cands.py` (candidates), `s1_gamma.py` (gamma createdAt), `s2_extract.py` (archive pass), `s3_sidecheck.py`, `s4_marks.py` (births, prints, marks), `s5_tables.py` (numbers, verdict, tables), `s6_sports.py`, `s7_report.py`, `s8_meta.py`; `out/`: `numbers.json`, `tables.md`, `side_check_50.csv`, `events.csv` (one row per event: the unit of the bootstrap), `market_stays_a.csv` and `market_stays_b.csv` (one row per market with first trades), `sensitivities.csv`, `table1_class_age.csv`, `table2_price_bucket.csv`, `table3_ladder_sums.csv`, `table4_births_per_day.csv`, `table4_births_per_hour.csv`, `table5_depth.csv`, `by_category.csv`, `mark_sources.csv`, `sports_apart.json`, `run_meta.json`. Large intermediates (hour tables, prints, mid series) are in `data/round4_r04_first_takers/` (git-ignored). To recompute: `s0_cands.py`, `s1_gamma.py`, `s2_extract.py <first> <last> <deadline>` (needs the archive), then `s4_marks.py`, `s5_tables.py`, `s6_sports.py`, `s8_meta.py`, `s7_report.py` (all run with `python3 -I`).
