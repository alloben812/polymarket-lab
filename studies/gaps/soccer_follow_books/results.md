# Football match result, follow the jump: replay on recorded order books

Protocol: `protocol.md` (frozen, not edited). sha256 at the start of the work: `aaa`; at the end: `bbb` (frozen value `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`).
Clock (all from `date -u`): started 2026-11-30 20:48:49 UTC; the main run was started at 21:02 UTC (minute 13); stopped at 21:58 UTC (minute 70, hours in progress finished); finished 22:10 UTC.

Question: does rule R1 (buy in the direction of a print jump, event decided only from prints received by t0 + D, order filled against the recorded book, exit at +600 s) make money after fees on football match-result markets of matches the tape sample did not contain?

**Hours: candidate / processed = 1218 / 79.** The hours were taken in sha1 order of the hour tag, so this is a random sample of the candidate hours, not the whole period (a partial run, reported as such). USD a week = total x 15.418 (candidate hours / processed hours) / 13.506 weeks.

Sample (from the lab gamma listing and `sample_full.json.gz`): all 24,494 listed markets of the two families, 9,501 matches. In-sample (never part of the verdict): 254 matches, 762 markets. Out-of-sample: 9,247 matches, 23,732 markets (soccer-top-ml 564 matches / 1,692 markets; soccer-other-ml 8,683 matches / 22,040 markets), starts 2026-08-25 .. 2026-11-27. Candidate hours (at least 5 out-of-sample matches in play): 1,218. Matching delay from gamma: 1 s for all 24,494 markets; fee rate 0.05 (15 markets 0.03).


## 1. Decision per family (decision cell: D = 5 s, B = 50 USD, V_exit10)

Replay check at the order moments of the decision cell: 100.00% of 568 orders have the replayed best bid and best ask equal to the last recorded `best_bid_ask` row (gate 97%: passed). By D: D=1: 100.00% of 498, D=2: 100.00% of 532, D=5: 100.00% of 568, D=10: 99.83% of 586.


### soccer-top-ml: **INCONCLUSIVE**

Out-of-sample matches processed: 103. Events in the decision cell: 113 (orders placed), filled 75 (66%). Net result -332.9 USD in the processed hours = -380 USD a week scaled to all candidate hours (random sample of hours, see the header).

| condition | value | verdict |
|---|---|---|
| (a) at least 150 filled events from at least 40 matches | 75 filled events from 38 matches | does not hold |
| (b) total above zero and bootstrap lower bound above zero | total -332.9 USD, 95% interval [-673, -51] | does not hold |
| (c) both halves positive | first half -202.0 USD, second half -130.9 USD | does not hold |
| (d) no match carries more than 25% of the total | best match bun-mai-b04-2026-10-10 37.0 USD; share of the total n/a (total not above zero) | does not hold |
| (e) total without the three best matches above zero | -418.5 USD | does not hold |


### soccer-other-ml: **FAIL**

Out-of-sample matches processed: 1756. Events in the decision cell: 406 (orders placed), filled 227 (56%). Net result -1,001.0 USD in the processed hours = -1,143 USD a week scaled to all candidate hours (random sample of hours, see the header).

| condition | value | verdict |
|---|---|---|
| (a) at least 150 filled events from at least 40 matches | 227 filled events from 170 matches | holds |
| (b) total above zero and bootstrap lower bound above zero | total -1,001.0 USD, 95% interval [-1,620, -430] | does not hold |
| (c) both halves positive | first half -273.1 USD, second half -727.9 USD | does not hold |
| (d) no match carries more than 25% of the total | best match bra3-int-ara-2026-09-05 107.0 USD; share of the total n/a (total not above zero) | does not hold |
| (e) total without the three best matches above zero | -1,252.7 USD | does not hold |


## 2. The 24 cells per family (out-of-sample)


### soccer-top-ml

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 87 | 48 | 29 | -52.3 | [-155, 30] | -9.4 | -42.9 | n/a | -84.0 | -60 |
| 1 | 20 | V_mid10 | 85 | 47 | 29 | -65.3 | [-165, 15] | -33.4 | -31.9 | n/a | -89.3 | -75 |
| 1 | 20 | V_hold | 87 | 48 | 29 | -244.6 | [-434, -68] | -127.3 | -117.3 | n/a | -284.8 | -279 |
| 1 | 50 | V_exit10 | 87 | 48 | 29 | -142.3 | [-356, 38] | -34.1 | -108.2 | n/a | -204.7 | -162 |
| 1 | 50 | V_mid10 | 85 | 47 | 29 | -174.8 | [-376, 18] | -93.0 | -81.7 | n/a | -219.8 | -199 |
| 1 | 50 | V_hold | 87 | 48 | 29 | -576.2 | [-1,041, -160] | -323.0 | -253.2 | n/a | -676.4 | -658 |
| 2 | 20 | V_exit10 | 99 | 62 | 36 | -28.7 | [-148, 88] | 9.5 | -38.1 | n/a | -88.8 | -33 |
| 2 | 20 | V_mid10 | 97 | 61 | 36 | -30.4 | [-146, 86] | -8.0 | -22.4 | n/a | -88.7 | -35 |
| 2 | 20 | V_hold | 99 | 62 | 36 | -216.9 | [-476, 28] | -138.9 | -78.0 | n/a | -295.0 | -248 |
| 2 | 50 | V_exit10 | 99 | 62 | 36 | -125.9 | [-408, 122] | -10.1 | -115.8 | n/a | -240.4 | -144 |
| 2 | 50 | V_mid10 | 97 | 61 | 36 | -131.3 | [-424, 136] | -53.1 | -78.2 | n/a | -241.9 | -150 |
| 2 | 50 | V_hold | 99 | 62 | 36 | -676.7 | [-1,334, -86] | -411.1 | -265.6 | n/a | -829.8 | -772 |
| 5 | 20 | V_exit10 | 113 | 75 | 38 | -113.5 | [-249, 10] | -74.7 | -38.8 | n/a | -160.9 | -130 |
| 5 | 20 | V_mid10 | 111 | 74 | 38 | -95.8 | [-246, 35] | -70.0 | -25.8 | n/a | -148.4 | -109 |
| 5 | 20 | V_hold | 113 | 75 | 38 | -405.0 | [-775, -60] | -299.7 | -105.3 | n/a | -500.7 | -462 |
| 5 | 50 | V_exit10 | 113 | 75 | 38 | -332.9 | [-673, -51] | -202.0 | -130.9 | n/a | -418.5 | -380 |
| 5 | 50 | V_mid10 | 111 | 74 | 38 | -297.2 | [-630, -5] | -196.4 | -100.9 | n/a | -393.0 | -339 |
| 5 | 50 | V_hold | 113 | 75 | 38 | -1,091.9 | [-1,988, -261] | -814.8 | -277.1 | n/a | -1,298.0 | -1,246 |
| 10 | 20 | V_exit10 | 117 | 86 | 41 | -91.7 | [-246, 53] | -46.5 | -45.2 | n/a | -154.6 | -105 |
| 10 | 20 | V_mid10 | 115 | 85 | 40 | -57.3 | [-206, 87] | -32.7 | -24.6 | n/a | -128.0 | -65 |
| 10 | 20 | V_hold | 117 | 86 | 41 | -423.7 | [-790, -81] | -317.2 | -106.6 | n/a | -519.1 | -484 |
| 10 | 50 | V_exit10 | 117 | 86 | 41 | -288.7 | [-627, 17] | -143.8 | -144.9 | n/a | -397.7 | -330 |
| 10 | 50 | V_mid10 | 115 | 85 | 40 | -208.2 | [-519, 90] | -110.3 | -98.0 | n/a | -330.5 | -238 |
| 10 | 50 | V_hold | 117 | 86 | 41 | -1,098.4 | [-2,010, -275] | -839.2 | -259.2 | n/a | -1,327.2 | -1,254 |


### soccer-other-ml

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 373 | 160 | 138 | -317.4 | [-554, -52] | -100.1 | -217.3 | n/a | -458.3 | -362 |
| 1 | 20 | V_mid10 | 320 | 142 | 125 | -262.0 | [-445, -85] | -89.7 | -172.3 | n/a | -337.6 | -299 |
| 1 | 20 | V_hold | 373 | 160 | 138 | -199.3 | [-585, 206] | -95.5 | -103.9 | n/a | -386.0 | -228 |
| 1 | 50 | V_exit10 | 373 | 160 | 138 | -719.4 | [-1,207, -212] | -244.0 | -475.4 | n/a | -985.5 | -821 |
| 1 | 50 | V_mid10 | 320 | 142 | 125 | -549.3 | [-972, -126] | -153.1 | -396.2 | n/a | -731.9 | -627 |
| 1 | 50 | V_hold | 373 | 160 | 138 | -446.2 | [-1,314, 403] | -209.3 | -236.9 | n/a | -828.6 | -509 |
| 2 | 20 | V_exit10 | 390 | 197 | 161 | -487.6 | [-745, -231] | -135.4 | -352.3 | n/a | -597.1 | -557 |
| 2 | 20 | V_mid10 | 336 | 174 | 146 | -272.2 | [-483, -55] | -69.7 | -202.5 | n/a | -363.4 | -311 |
| 2 | 20 | V_hold | 390 | 197 | 161 | -361.5 | [-802, 68] | -76.6 | -285.0 | n/a | -550.4 | -413 |
| 2 | 50 | V_exit10 | 390 | 197 | 161 | -1,137.9 | [-1,699, -642] | -355.2 | -782.7 | n/a | -1,317.8 | -1,299 |
| 2 | 50 | V_mid10 | 336 | 174 | 146 | -636.8 | [-1,098, -142] | -144.8 | -492.0 | n/a | -842.4 | -727 |
| 2 | 50 | V_hold | 390 | 197 | 161 | -983.1 | [-1,961, -47] | -281.9 | -701.2 | n/a | -1,338.3 | -1,122 |
| 5 | 20 | V_exit10 | 406 | 227 | 170 | -361.9 | [-650, -47] | -65.9 | -296.0 | n/a | -506.8 | -413 |
| 5 | 20 | V_mid10 | 350 | 199 | 152 | -199.9 | [-425, 21] | -46.8 | -153.0 | n/a | -302.2 | -228 |
| 5 | 20 | V_hold | 406 | 227 | 170 | -152.5 | [-622, 364] | -41.0 | -111.5 | n/a | -374.4 | -174 |
| 5 | 50 | V_exit10 | 406 | 227 | 170 | -1,001.0 | [-1,620, -430] | -273.1 | -727.9 | n/a | -1,252.7 | -1,143 |
| 5 | 50 | V_mid10 | 350 | 199 | 152 | -499.5 | [-1,026, 6] | -137.0 | -362.4 | n/a | -754.1 | -570 |
| 5 | 50 | V_hold | 406 | 227 | 170 | -622.9 | [-1,631, 377] | -291.3 | -331.5 | n/a | -990.2 | -711 |
| 10 | 20 | V_exit10 | 418 | 245 | 186 | -481.6 | [-781, -196] | -178.4 | -303.1 | n/a | -603.6 | -550 |
| 10 | 20 | V_mid10 | 358 | 219 | 170 | -263.2 | [-514, -14] | -85.5 | -177.6 | n/a | -376.9 | -300 |
| 10 | 20 | V_hold | 418 | 245 | 186 | 14.7 | [-565, 541] | 52.3 | -37.7 | 6.400 | -206.2 | 17 |
| 10 | 50 | V_exit10 | 418 | 245 | 186 | -1,258.7 | [-1,885, -613] | -529.4 | -729.3 | n/a | -1,486.1 | -1,437 |
| 10 | 50 | V_mid10 | 358 | 219 | 170 | -644.8 | [-1,237, -52] | -211.3 | -433.4 | n/a | -928.5 | -736 |
| 10 | 50 | V_hold | 418 | 245 | 186 | -60.8 | [-1,226, 1,044] | -15.4 | -45.4 | n/a | -502.6 | -69 |


### The two families pooled (no role in the verdict)

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 460 | 208 | 167 | -369.8 | [-635, -70] | -100.5 | -269.3 | n/a | -510.6 | -422 |
| 1 | 20 | V_mid10 | 405 | 189 | 154 | -327.3 | [-520, -140] | -118.3 | -209.0 | n/a | -406.8 | -374 |
| 1 | 20 | V_hold | 460 | 208 | 167 | -443.9 | [-872, -1] | -219.1 | -224.8 | n/a | -630.5 | -507 |
| 1 | 50 | V_exit10 | 460 | 208 | 167 | -861.7 | [-1,363, -319] | -256.3 | -605.4 | n/a | -1,127.8 | -984 |
| 1 | 50 | V_mid10 | 405 | 189 | 154 | -724.1 | [-1,176, -253] | -233.8 | -490.2 | n/a | -913.9 | -827 |
| 1 | 50 | V_hold | 460 | 208 | 167 | -1,022.5 | [-1,958, -56] | -522.2 | -500.2 | n/a | -1,404.9 | -1,167 |
| 2 | 20 | V_exit10 | 489 | 259 | 197 | -516.3 | [-811, -231] | -121.7 | -394.6 | n/a | -633.2 | -589 |
| 2 | 20 | V_mid10 | 433 | 235 | 182 | -302.6 | [-555, -64] | -74.5 | -228.1 | n/a | -409.1 | -345 |
| 2 | 20 | V_hold | 489 | 259 | 197 | -578.4 | [-1,081, -84] | -258.7 | -319.7 | n/a | -767.2 | -660 |
| 2 | 50 | V_exit10 | 489 | 259 | 197 | -1,263.7 | [-1,879, -689] | -351.5 | -912.3 | n/a | -1,445.5 | -1,443 |
| 2 | 50 | V_mid10 | 433 | 235 | 182 | -768.1 | [-1,316, -222] | -186.2 | -581.9 | n/a | -988.0 | -877 |
| 2 | 50 | V_hold | 489 | 259 | 197 | -1,659.8 | [-2,860, -509] | -755.4 | -904.4 | n/a | -2,014.9 | -1,895 |
| 5 | 20 | V_exit10 | 519 | 302 | 208 | -475.4 | [-792, -154] | -109.5 | -365.9 | n/a | -620.2 | -543 |
| 5 | 20 | V_mid10 | 461 | 273 | 190 | -295.7 | [-557, -36] | -89.9 | -205.8 | n/a | -398.0 | -338 |
| 5 | 20 | V_hold | 519 | 302 | 208 | -557.5 | [-1,172, 46] | -289.8 | -267.6 | n/a | -780.7 | -636 |
| 5 | 50 | V_exit10 | 519 | 302 | 208 | -1,334.0 | [-1,975, -637] | -409.3 | -924.6 | n/a | -1,585.7 | -1,523 |
| 5 | 50 | V_mid10 | 461 | 273 | 190 | -796.7 | [-1,424, -187] | -276.9 | -519.8 | n/a | -1,051.4 | -909 |
| 5 | 50 | V_hold | 519 | 302 | 208 | -1,714.8 | [-3,036, -419] | -986.1 | -728.7 | n/a | -2,092.5 | -1,957 |
| 10 | 20 | V_exit10 | 535 | 331 | 227 | -573.3 | [-882, -265] | -203.8 | -369.5 | n/a | -695.3 | -654 |
| 10 | 20 | V_mid10 | 473 | 304 | 210 | -320.5 | [-602, -19] | -100.2 | -220.2 | n/a | -444.1 | -366 |
| 10 | 20 | V_hold | 535 | 331 | 227 | -409.1 | [-1,057, 202] | -236.4 | -172.6 | n/a | -629.9 | -467 |
| 10 | 50 | V_exit10 | 535 | 331 | 227 | -1,547.4 | [-2,260, -858] | -634.6 | -912.8 | n/a | -1,774.9 | -1,766 |
| 10 | 50 | V_mid10 | 473 | 304 | 210 | -853.0 | [-1,546, -176] | -294.2 | -558.8 | n/a | -1,136.8 | -974 |
| 10 | 50 | V_hold | 535 | 331 | 227 | -1,159.3 | [-2,656, 256] | -806.9 | -352.4 | n/a | -1,601.6 | -1,323 |


## 3. Reported next to the decision, no role in the verdict


### soccer-top-ml

**In-sample matches, same code** (22 in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 16 | 7 | 5 | -5.1 | [-31, 19] | 6.4 | -11.5 | n/a | -12.6 | -6 |
| 1 | 50 | V_exit10 | 16 | 7 | 5 | -11.8 | [-78, 44] | 15.8 | -27.5 | n/a | -30.5 | -13 |
| 2 | 20 | V_exit10 | 18 | 10 | 7 | 8.2 | [-49, 68] | -6.4 | 14.6 | 3.002 | -24.6 | 9 |
| 2 | 50 | V_exit10 | 18 | 10 | 7 | 11.9 | [-101, 136] | -7.1 | 18.9 | 3.767 | -52.5 | 14 |
| 5 | 20 | V_exit10 | 22 | 18 | 9 | -18.4 | [-55, 16] | -4.2 | -14.2 | n/a | -30.5 | -21 |
| 5 | 50 | V_exit10 | 22 | 18 | 9 | -50.8 | [-147, 35] | -12.5 | -38.3 | n/a | -80.9 | -58 |
| 10 | 20 | V_exit10 | 22 | 16 | 8 | -11.7 | [-85, 67] | -12.4 | 0.7 | n/a | -46.0 | -13 |
| 10 | 50 | V_exit10 | 22 | 16 | 8 | -31.9 | [-198, 176] | -32.9 | 1.0 | n/a | -117.7 | -36 |


**Fade control** (same events, opposite side; V_exit10 cells):

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 87 | 45 | 30 | -191.6 | [-333, -58] | -87.0 | -104.5 | n/a | -239.5 | -219 |
| 1 | 50 | V_exit10 | 87 | 45 | 30 | -445.4 | [-828, -139] | -227.5 | -217.9 | n/a | -544.6 | -508 |
| 2 | 20 | V_exit10 | 99 | 53 | 35 | -240.6 | [-392, -93] | -117.1 | -123.5 | n/a | -291.3 | -275 |
| 2 | 50 | V_exit10 | 99 | 53 | 35 | -528.8 | [-887, -187] | -268.9 | -259.9 | n/a | -647.0 | -604 |
| 5 | 20 | V_exit10 | 113 | 69 | 36 | -57.2 | [-333, 329] | 64.4 | -121.5 | n/a | -270.5 | -65 |
| 5 | 50 | V_exit10 | 113 | 69 | 36 | -210.1 | [-841, 674] | 94.6 | -304.6 | n/a | -640.6 | -240 |
| 10 | 20 | V_exit10 | 117 | 85 | 39 | -109.7 | [-391, 258] | 54.9 | -164.6 | n/a | -333.1 | -125 |
| 10 | 50 | V_exit10 | 117 | 85 | 39 | -307.4 | [-953, 548] | 75.4 | -382.8 | n/a | -793.1 | -351 |


**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): 113 events, fill rate 66.4%. Real total -332.9 USD. If every event had been filled in full at its limit: -390.9 USD, of which the events that really filled -419.5 USD (-5.59 USD per event) and the events that did not fill 28.6 USD (0.75 USD per event).


**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 50 | V_exit10 | 31 | 19 | 14 | -146.0 | [-373, 56] | -32.9 | -113.2 | n/a | -218.5 | -167 |
| 5 | 50 | V_exit10 | 82 | 56 | 33 | -186.9 | [-437, 2] | -169.1 | -17.8 | n/a | -243.4 | -213 |
| 5 | 50 | V_exit10 | 62 | 44 | 32 | -265.9 | [-512, -51] | -210.5 | -55.4 | n/a | -318.4 | -304 |
| 5 | 50 | V_exit10 | 51 | 31 | 25 | -67.0 | [-244, 116] | 8.6 | -75.5 | n/a | -160.9 | -76 |

(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)


**Per day** (decision cell): {'days': 17, 'positive_days': 5, 'best_day_usd': 22.63, 'worst_day_usd': -133.54}. **Per match**: {'matches_with_fills': 38, 'positive_matches': 15, 'negative_matches': 23, 'best_3': [37.04, 29.98, 18.61], 'worst_3': [-87.37, -74.79, -48.23]}. Tables: `out/perday_soccer-top-ml_main.csv`, `out/permatch_soccer-top-ml_main.csv`, `out/perhour_soccer-top-ml_main.csv` (for pooled see the family files).


### soccer-other-ml

**In-sample matches, same code** (37 in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 22 | 9 | 9 | -30.9 | [-82, 3] | -31.6 | 0.7 | n/a | -33.8 | -35 |
| 1 | 50 | V_exit10 | 22 | 9 | 9 | -53.0 | [-136, 4] | -53.3 | 0.3 | n/a | -57.8 | -61 |
| 2 | 20 | V_exit10 | 25 | 14 | 11 | -33.7 | [-85, 1] | -34.4 | 0.7 | n/a | -37.2 | -39 |
| 2 | 50 | V_exit10 | 25 | 14 | 11 | -64.2 | [-140, -4] | -55.8 | -8.3 | n/a | -69.3 | -73 |
| 5 | 20 | V_exit10 | 27 | 22 | 15 | -54.8 | [-116, -11] | -56.6 | 1.8 | n/a | -58.4 | -63 |
| 5 | 50 | V_exit10 | 27 | 22 | 15 | -150.1 | [-307, -32] | -143.0 | -7.1 | n/a | -156.7 | -171 |
| 10 | 20 | V_exit10 | 29 | 20 | 14 | -56.6 | [-114, -11] | -56.7 | 0.2 | n/a | -59.8 | -65 |
| 10 | 50 | V_exit10 | 29 | 20 | 14 | -140.7 | [-266, -41] | -130.9 | -9.8 | n/a | -147.3 | -161 |


**Fade control** (same events, opposite side; V_exit10 cells):

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 373 | 156 | 136 | -492.1 | [-824, -104] | -173.5 | -318.6 | n/a | -668.5 | -562 |
| 1 | 50 | V_exit10 | 373 | 156 | 136 | -1,050.1 | [-1,794, -247] | -448.7 | -601.5 | n/a | -1,471.5 | -1,199 |
| 2 | 20 | V_exit10 | 390 | 150 | 128 | -690.7 | [-999, -371] | -268.1 | -422.6 | n/a | -832.0 | -788 |
| 2 | 50 | V_exit10 | 390 | 150 | 128 | -1,598.1 | [-2,218, -930] | -694.2 | -903.9 | n/a | -1,877.4 | -1,824 |
| 5 | 20 | V_exit10 | 406 | 159 | 132 | -470.8 | [-770, -165] | -182.3 | -288.5 | n/a | -606.3 | -537 |
| 5 | 50 | V_exit10 | 406 | 159 | 132 | -1,160.6 | [-1,802, -516] | -460.4 | -700.1 | n/a | -1,436.0 | -1,325 |
| 10 | 20 | V_exit10 | 418 | 190 | 147 | -506.3 | [-968, 42] | -150.2 | -356.1 | n/a | -828.2 | -578 |
| 10 | 50 | V_exit10 | 418 | 190 | 147 | -1,328.6 | [-2,167, -410] | -531.1 | -797.6 | n/a | -1,863.2 | -1,517 |


**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): 406 events, fill rate 55.9%. Real total -1,001.0 USD. If every event had been filled in full at its limit: -2,179.4 USD, of which the events that really filled -1,786.5 USD (-7.87 USD per event) and the events that did not fill -392.9 USD (-2.19 USD per event).


**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 50 | V_exit10 | 103 | 58 | 49 | -261.2 | [-708, 203] | 30.4 | -291.6 | n/a | -504.4 | -298 |
| 5 | 50 | V_exit10 | 303 | 169 | 141 | -739.8 | [-1,138, -380] | -303.5 | -436.3 | n/a | -797.3 | -845 |
| 5 | 50 | V_exit10 | 221 | 133 | 115 | -590.1 | [-981, -206] | -67.5 | -522.6 | n/a | -753.4 | -674 |
| 5 | 50 | V_exit10 | 185 | 94 | 89 | -411.0 | [-758, -36] | -205.6 | -205.3 | n/a | -585.2 | -469 |

(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)


**Per day** (decision cell): {'days': 45, 'positive_days': 12, 'best_day_usd': 106.96, 'worst_day_usd': -141.5}. **Per match**: {'matches_with_fills': 170, 'positive_matches': 65, 'negative_matches': 105, 'best_3': [106.96, 84.6, 60.14], 'worst_3': [-100.3, -80.39, -74.29]}. Tables: `out/perday_soccer-other-ml_main.csv`, `out/permatch_soccer-other-ml_main.csv`, `out/perhour_soccer-other-ml_main.csv` (for pooled see the family files).


### pooled

**In-sample matches, same code** (59 in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 38 | 16 | 14 | -36.0 | [-92, 6] | -26.4 | -9.7 | n/a | -45.8 | -41 |
| 1 | 50 | V_exit10 | 38 | 16 | 14 | -64.8 | [-176, 17] | -40.1 | -24.6 | n/a | -86.7 | -74 |
| 2 | 20 | V_exit10 | 43 | 24 | 18 | -25.5 | [-99, 55] | -41.1 | 15.6 | n/a | -59.1 | -29 |
| 2 | 50 | V_exit10 | 43 | 24 | 18 | -52.3 | [-192, 91] | -63.8 | 11.5 | n/a | -117.9 | -60 |
| 5 | 20 | V_exit10 | 49 | 40 | 24 | -73.2 | [-139, -16] | -61.3 | -11.8 | n/a | -85.8 | -84 |
| 5 | 50 | V_exit10 | 49 | 40 | 24 | -200.9 | [-378, -52] | -156.8 | -44.0 | n/a | -231.3 | -229 |
| 10 | 20 | V_exit10 | 51 | 36 | 22 | -68.3 | [-159, 28] | -69.6 | 1.3 | n/a | -103.1 | -78 |
| 10 | 50 | V_exit10 | 51 | 36 | 22 | -172.5 | [-404, 57] | -164.4 | -8.1 | n/a | -259.6 | -197 |


**Fade control** (same events, opposite side; V_exit10 cells):

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 460 | 201 | 166 | -683.6 | [-1,064, -292] | -240.9 | -442.8 | n/a | -860.1 | -780 |
| 1 | 50 | V_exit10 | 460 | 201 | 166 | -1,495.5 | [-2,341, -599] | -626.9 | -868.6 | n/a | -1,916.9 | -1,707 |
| 2 | 20 | V_exit10 | 489 | 203 | 163 | -931.3 | [-1,263, -589] | -362.8 | -568.5 | n/a | -1,072.6 | -1,063 |
| 2 | 50 | V_exit10 | 489 | 203 | 163 | -2,126.9 | [-2,885, -1,334] | -910.7 | -1,216.2 | n/a | -2,406.2 | -2,428 |
| 5 | 20 | V_exit10 | 519 | 228 | 168 | -528.0 | [-954, -49] | -79.5 | -448.5 | n/a | -769.6 | -603 |
| 5 | 50 | V_exit10 | 519 | 228 | 168 | -1,370.6 | [-2,308, -330] | -255.2 | -1,115.4 | n/a | -1,917.8 | -1,565 |
| 10 | 20 | V_exit10 | 535 | 275 | 186 | -616.1 | [-1,180, 43] | -61.9 | -554.2 | n/a | -1,012.4 | -703 |
| 10 | 50 | V_exit10 | 535 | 275 | 186 | -1,636.0 | [-2,742, -438] | -360.3 | -1,275.7 | n/a | -2,332.5 | -1,868 |


**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): 519 events, fill rate 58.2%. Real total -1,334.0 USD. If every event had been filled in full at its limit: -2,570.3 USD, of which the events that really filled -2,205.9 USD (-7.30 USD per event) and the events that did not fill -364.4 USD (-1.68 USD per event).


**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 50 | V_exit10 | 134 | 77 | 63 | -407.2 | [-920, 90] | 29.6 | -436.8 | n/a | -650.4 | -465 |
| 5 | 50 | V_exit10 | 385 | 225 | 174 | -926.7 | [-1,396, -519] | -438.9 | -487.9 | n/a | -1,001.5 | -1,058 |
| 5 | 50 | V_exit10 | 283 | 177 | 147 | -856.0 | [-1,315, -399] | -233.7 | -622.3 | n/a | -1,019.3 | -977 |
| 5 | 50 | V_exit10 | 236 | 125 | 114 | -477.9 | [-883, -67] | -175.6 | -302.4 | n/a | -672.2 | -546 |

(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)


(per-day and per-match tables of the pooled sample are the two family tables.)


## 4. The attacks listed in the protocol, each answered with a number

**Reasons not to trust the tape result (protocol, first section)**

- soccer-top-ml. (1) The tape does not say whether a late order would fill: in the book replay 66.4% of the 113 events of the decision cell filled at all; the fills that happened cost a real total of -332.9 USD, and the same events at an assumed full fill at the limit would give -390.9 USD (-419.5 on events that really filled, 28.6 on events that did not). (2) Event decided by prints after the order: here the event, the direction and the limit use only prints received by t0 + D; rows that used a later print: 0. The D = 10 s cell (order 10 s after the start, B = 50, V_exit10) gives -288.7 USD on 86 fills against -332.9 USD on 75 fills at D = 5 s. (3) The book sweep of 20-29 November found the follower rule in football match-result markets at about -900 to -1,800 USD a week; here soccer-top-ml gives -380 USD a week in the decision cell. Other valuations of the same fills (D = 5 s, B = 50): V_mid10 -297.2 USD, V_hold -1,091.9 USD; fade control (opposite side) -210.1 USD on 69 fills.
- soccer-other-ml. (1) The tape does not say whether a late order would fill: in the book replay 55.9% of the 406 events of the decision cell filled at all; the fills that happened cost a real total of -1,001.0 USD, and the same events at an assumed full fill at the limit would give -2,179.4 USD (-1,786.5 on events that really filled, -392.9 on events that did not). (2) Event decided by prints after the order: here the event, the direction and the limit use only prints received by t0 + D; rows that used a later print: 0. The D = 10 s cell (order 10 s after the start, B = 50, V_exit10) gives -1,258.7 USD on 245 fills against -1,001.0 USD on 227 fills at D = 5 s. (3) The book sweep of 20-29 November found the follower rule in football match-result markets at about -900 to -1,800 USD a week; here soccer-other-ml gives -1,143 USD a week in the decision cell. Other valuations of the same fills (D = 5 s, B = 50): V_mid10 -499.5 USD, V_hold -622.9 USD; fade control (opposite side) -1,160.6 USD on 159 fills.

**What would make the result untrustworthy (protocol, last section)**

- Anything received after t0 + D used for the event or the limit: 0 event rows of the two families (the counter in `compute.py` also reports 0); the fill book contains only messages received by the order moment.
- Fills against orders that were not in the book: replayed best bid and best ask equal the recorded `best_bid_ask` row at 100.00% of 568 order moments (D = 5 s); every fill is capped by the shown size at each level. Three events were also checked by hand against a naive loop (same shares and cost, see NOTES_IMPL.md).
- Recording gaps (markets without rows): 0 events dropped because the market had no row in the 60 s before the order (of 2184 events in all D); in the 71 hours with the diagnostic, 2 of 1612 in-play match-hours had no row in any market of the match, and 4126 of 4134 in-play markets had at least one row in the hour. Events with no order because the market was already resolved: 0.
- One match or one fill carrying the total, soccer-top-ml: best match bun-mai-b04-2026-10-10 37.0 USD (share of the total n/a, total not above zero); best fill 48.3 USD; total without the best fill -381.2 USD; without the three best matches -418.5 USD. Exit: 0 of 75 fills could not be sold in full into the book at the exit moment (unabsorbed shares 0.0% of shares bought, held to the result).
- One match or one fill carrying the total, soccer-other-ml: best match bra3-int-ara-2026-09-05 107.0 USD (share of the total n/a, total not above zero); best fill 107.0 USD; total without the best fill -1,108.0 USD; without the three best matches -1,252.7 USD. Exit: 8 of 227 fills could not be sold in full into the book at the exit moment (unabsorbed shares 8.4% of shares bought, held to the result).
- A fill rate that depends on what happens next: answered in section 3 per family (filled against unfilled events at an assumed full fill).
- A family rule that puts another sport or a non-result market into the sample: 0 of the 24,494 listed markets of the two families carry a tag of another sport, all have the outcomes Yes / No, 17,470 are team-win markets and 7,024 are draw markets by their slug, and no slug contains total, spread, btts, handicap, exact, prop, first or both.
- Any difference between this file and the code: none that I know of. The places where the protocol left room are listed as choices 1-19 in NOTES_IMPL.md (written before the main run). One implementation difference worth knowing: the previous hour is read to build the 300 s pre-window, so events are not lost at the hour edge; only events with t0 in the processed hour are counted.

## 5. Ideas, not tested

- A passive (limit) entry instead of a taker order, and an exit that waits for the book to recover instead of selling at +600 s.
- Restricting to draw or to team-win markets, or to markets with a deep book at the decision moment (the protocol only allows the 24 cells above).
- A jump size or window other than 0.10 / 5 s, the minute of the match, and the leagues with the most prints.
- The live recording of football matches from the Mac with the same rule evaluated by other code is allowed by the protocol only after a PASS; there is no PASS.

## 6. Limits of this run

- The hours are a random sample (sha1 order) of the 1218 candidate hours; 79 were processed, so USD a week is the processed total times 15.42 divided by 13.506 weeks. Hours that failed after three polite attempts: ['2026-09-16T23'].
- The market list comes from the lab's gamma listing (closed markets with volume of at least 500 USD, closing 2026-08-25 to 2026-12-03): matches before 2026-08-25 and markets under 500 USD are not in the sample.
- Prints are `last_trade_price` rows of the archive on the receive clock; the real order of events at the venue can differ by the receive lag (a few ms to tens of ms).
- Unit of the bootstrap is the match, and processed matches without events count as zero.
