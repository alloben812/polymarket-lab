# Football match result, follow the jump: replay on recorded order books

**Result: soccer-top-ml: INCONCLUSIVE (decision cell -976.8 USD, 95% interval [-1,554, -445], 147 fills from 72 matches); soccer-other-ml: FAIL (decision cell -1,249.3 USD, 95% interval [-2,347, 2], 465 fills from 349 matches).**

Protocol: `protocol.md` (frozen, not edited). sha256 at the start of the work: `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`; at the end: `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d` (frozen value `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`).
Clock (all from `date -u`): started 2026-11-30 20:48:49 UTC; the main run was started at 21:02 UTC (minute 13); stopped at 21:58:49 UTC (minute 70, hours in progress finished); finished 22:01:30 UTC.

Process: the first start of the main run (21:00:31 UTC) lost its first hour to the container's out-of-memory killer; extract.py was fixed and the run restarted at 21:02 (no definition changed, see NOTES_IMPL.md). No HTTP 429 and no failed hour in the final run. Files in this folder named `addendum_1.md`, `add1_*`, `NOTES_ADDENDUM_1.md` belong to another session's addendum and are not part of this run.

Question: does rule R1 (buy in the direction of a print jump, event decided only from prints received by t0 + D, order filled against the recorded book, exit at +600 s) make money after fees on football match-result markets of matches the tape sample did not contain?

**Hours: candidate / processed = 1218 / 170.** The hours were taken in sha1 order of the hour tag, so this is a random sample of the candidate hours, not the whole period (a partial run, reported as such). USD a week = total x 7.165 (candidate hours / processed hours) / 13.506 weeks.

Sample (from the lab gamma listing and `sample_full.json.gz`): all 24,494 listed markets of the two families, 9,501 matches. In-sample (never part of the verdict): 254 matches, 762 markets. Out-of-sample: 9,247 matches, 23,732 markets (soccer-top-ml 564 matches / 1,692 markets; soccer-other-ml 8,683 matches / 22,040 markets), starts 2026-08-25 .. 2026-11-27. Candidate hours (at least 5 out-of-sample matches in play): 1,218. Matching delay from gamma: 1 s for all 24,494 markets; fee rate 0.05 (15 markets 0.03).


## 1. Decision per family (decision cell: D = 5 s, B = 50 USD, V_exit10)

Replay check at the order moments of the decision cell: 99.64% of 1121 orders have the replayed best bid and best ask equal to the last recorded `best_bid_ask` row (gate 97%: passed). By D: D=1: 99.90% of 970, D=2: 99.90% of 1046, D=5: 99.64% of 1121, D=10: 99.83% of 1171.


### soccer-top-ml: **INCONCLUSIVE**

Out-of-sample matches processed: 179. Events in the decision cell: 210 (orders placed), filled 147 (70%). Net result -976.8 USD in the processed hours = -518 USD a week scaled to all candidate hours (random sample of hours, see the header).

| condition | value | verdict |
|---|---|---|
| (a) at least 150 filled events from at least 40 matches | 147 filled events from 72 matches | does not hold |
| (b) total above zero and bootstrap lower bound above zero | total -976.8 USD, 95% interval [-1,554, -445] | does not hold |
| (c) both halves positive | first half -748.5 USD, second half -228.3 USD | does not hold |
| (d) no match carries more than 25% of the total | best match bun-mai-b04-2026-10-10 37.0 USD; share of the total n/a (total not above zero) | does not hold |
| (e) total without the three best matches above zero | -1,064.0 USD | does not hold |


### soccer-other-ml: **FAIL**

Out-of-sample matches processed: 3381. Events in the decision cell: 838 (orders placed), filled 465 (55%). Net result -1,249.3 USD in the processed hours = -663 USD a week scaled to all candidate hours (random sample of hours, see the header).

| condition | value | verdict |
|---|---|---|
| (a) at least 150 filled events from at least 40 matches | 465 filled events from 349 matches | holds |
| (b) total above zero and bootstrap lower bound above zero | total -1,249.3 USD, 95% interval [-2,347, 2] | does not hold |
| (c) both halves positive | first half -366.6 USD, second half -882.7 USD | does not hold |
| (d) no match carries more than 25% of the total | best match pol-wis-cze-2026-10-24 313.9 USD; share of the total n/a (total not above zero) | does not hold |
| (e) total without the three best matches above zero | -1,955.2 USD | does not hold |


**In plain words.** soccer-top-ml is INCONCLUSIVE by the rule only because condition (a) is short: 147 filled events where 150 are needed (3 fills short); every number that exists points the same way: total -976.8 USD, interval [-1,554, -445] entirely below zero, both halves negative, 6 of 27 days positive, 28 of 72 matches with fills positive. soccer-other-ml is FAIL: condition (a) holds (465 fills from 349 matches) and the total is -1,249.3 USD (interval [-2,347, 2]; the upper end is just above zero), both halves negative. The tape result (+55 / +78 USD and +13 / +69 USD in the two halves) does not carry over to filled orders on recorded books. The candidate is closed for soccer-other-ml; for soccer-top-ml the rule does not close the candidate (condition (a) is short), but no number gives support for going on. No money, and no live recording under the protocol (it needs a PASS).


## 2. The 24 cells per family (out-of-sample)


### soccer-top-ml

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 162 | 84 | 49 | -227.5 | [-381, -89] | -138.2 | -89.3 | n/a | -262.5 | -121 |
| 1 | 20 | V_mid10 | 159 | 82 | 49 | -204.9 | [-359, -77] | -129.0 | -75.9 | n/a | -230.5 | -109 |
| 1 | 20 | V_hold | 162 | 84 | 49 | -491.5 | [-782, -230] | -328.5 | -162.9 | n/a | -544.8 | -261 |
| 1 | 50 | V_exit10 | 162 | 84 | 49 | -523.9 | [-887, -194] | -354.1 | -169.8 | n/a | -595.7 | -278 |
| 1 | 50 | V_mid10 | 159 | 82 | 49 | -470.3 | [-817, -172] | -331.3 | -139.0 | n/a | -518.6 | -250 |
| 1 | 50 | V_hold | 162 | 84 | 49 | -1,100.0 | [-1,801, -514] | -791.8 | -308.3 | n/a | -1,234.7 | -584 |
| 2 | 20 | V_exit10 | 183 | 115 | 63 | -289.0 | [-504, -96] | -201.8 | -87.2 | n/a | -355.6 | -153 |
| 2 | 20 | V_mid10 | 180 | 113 | 63 | -245.4 | [-445, -64] | -178.0 | -67.5 | n/a | -303.8 | -130 |
| 2 | 20 | V_hold | 183 | 115 | 63 | -570.5 | [-924, -241] | -457.2 | -113.2 | n/a | -649.4 | -303 |
| 2 | 50 | V_exit10 | 183 | 115 | 63 | -758.9 | [-1,279, -295] | -543.7 | -215.2 | n/a | -888.5 | -403 |
| 2 | 50 | V_mid10 | 180 | 113 | 63 | -653.9 | [-1,111, -206] | -484.1 | -169.8 | n/a | -764.5 | -347 |
| 2 | 50 | V_hold | 183 | 115 | 63 | -1,573.6 | [-2,466, -824] | -1,228.5 | -345.2 | n/a | -1,732.2 | -835 |
| 5 | 20 | V_exit10 | 210 | 147 | 72 | -367.9 | [-594, -146] | -290.3 | -77.6 | n/a | -415.3 | -195 |
| 5 | 20 | V_mid10 | 207 | 145 | 72 | -296.5 | [-524, -92] | -237.0 | -59.6 | n/a | -349.1 | -157 |
| 5 | 20 | V_hold | 210 | 147 | 72 | -798.7 | [-1,276, -392] | -680.8 | -117.9 | n/a | -894.6 | -424 |
| 5 | 50 | V_exit10 | 210 | 147 | 72 | -976.8 | [-1,554, -445] | -748.5 | -228.3 | n/a | -1,064.0 | -518 |
| 5 | 50 | V_mid10 | 207 | 145 | 72 | -809.7 | [-1,371, -296] | -623.5 | -186.2 | n/a | -905.9 | -430 |
| 5 | 50 | V_hold | 210 | 147 | 72 | -2,041.2 | [-3,106, -1,037] | -1,726.4 | -314.9 | n/a | -2,267.1 | -1,083 |
| 10 | 20 | V_exit10 | 218 | 165 | 75 | -383.2 | [-637, -154] | -299.5 | -83.7 | n/a | -446.1 | -203 |
| 10 | 20 | V_mid10 | 215 | 163 | 75 | -291.7 | [-522, -69] | -235.0 | -56.7 | n/a | -362.4 | -155 |
| 10 | 20 | V_hold | 218 | 165 | 75 | -831.9 | [-1,277, -410] | -738.4 | -93.5 | n/a | -927.3 | -441 |
| 10 | 50 | V_exit10 | 218 | 165 | 75 | -1,027.8 | [-1,632, -465] | -790.3 | -237.5 | n/a | -1,135.5 | -545 |
| 10 | 50 | V_mid10 | 215 | 163 | 75 | -806.4 | [-1,367, -301] | -631.8 | -174.6 | n/a | -928.6 | -428 |
| 10 | 50 | V_hold | 218 | 165 | 75 | -2,086.8 | [-3,206, -1,149] | -1,864.6 | -222.3 | n/a | -2,315.6 | -1,107 |


### soccer-other-ml

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 752 | 302 | 263 | -423.9 | [-828, 21] | -196.9 | -227.0 | n/a | -691.8 | -225 |
| 1 | 20 | V_mid10 | 637 | 258 | 229 | -359.6 | [-628, -78] | -126.8 | -232.9 | n/a | -531.8 | -191 |
| 1 | 20 | V_hold | 752 | 302 | 263 | -417.6 | [-966, 163] | -143.9 | -273.7 | n/a | -708.1 | -222 |
| 1 | 50 | V_exit10 | 752 | 302 | 263 | -1,020.6 | [-1,853, -46] | -516.4 | -504.2 | n/a | -1,546.3 | -541 |
| 1 | 50 | V_mid10 | 637 | 258 | 229 | -804.1 | [-1,335, -238] | -287.3 | -516.9 | n/a | -1,113.8 | -427 |
| 1 | 50 | V_hold | 752 | 302 | 263 | -942.2 | [-2,145, 327] | -439.5 | -502.8 | n/a | -1,516.9 | -500 |
| 2 | 20 | V_exit10 | 799 | 374 | 307 | -674.8 | [-1,088, -217] | -254.4 | -420.4 | n/a | -905.3 | -358 |
| 2 | 20 | V_mid10 | 681 | 320 | 270 | -423.9 | [-738, -99] | -97.0 | -326.8 | n/a | -596.0 | -225 |
| 2 | 20 | V_hold | 799 | 374 | 307 | -758.8 | [-1,385, -139] | -168.3 | -590.4 | n/a | -1,048.2 | -403 |
| 2 | 50 | V_exit10 | 799 | 374 | 307 | -1,550.0 | [-2,462, -543] | -651.3 | -898.8 | n/a | -2,062.1 | -822 |
| 2 | 50 | V_mid10 | 681 | 320 | 270 | -994.5 | [-1,640, -333] | -254.2 | -740.3 | n/a | -1,363.8 | -528 |
| 2 | 50 | V_hold | 799 | 374 | 307 | -1,782.3 | [-3,147, -324] | -584.6 | -1,197.7 | n/a | -2,444.1 | -946 |
| 5 | 20 | V_exit10 | 838 | 465 | 349 | -439.2 | [-949, 151] | -65.3 | -373.9 | n/a | -762.5 | -233 |
| 5 | 20 | V_mid10 | 716 | 394 | 301 | -368.5 | [-705, -20] | -40.4 | -328.1 | n/a | -517.4 | -196 |
| 5 | 20 | V_hold | 838 | 465 | 349 | -224.3 | [-977, 566] | 2.0 | -226.2 | n/a | -568.4 | -119 |
| 5 | 50 | V_exit10 | 838 | 465 | 349 | -1,249.3 | [-2,347, 2] | -366.6 | -882.7 | n/a | -1,955.2 | -663 |
| 5 | 50 | V_mid10 | 716 | 394 | 301 | -929.8 | [-1,647, -212] | -183.2 | -746.6 | n/a | -1,285.9 | -493 |
| 5 | 50 | V_hold | 838 | 465 | 349 | -725.4 | [-2,524, 1,087] | -205.0 | -520.4 | n/a | -1,532.6 | -385 |
| 10 | 20 | V_exit10 | 875 | 504 | 374 | -578.1 | [-1,117, -3] | -224.5 | -353.6 | n/a | -885.8 | -307 |
| 10 | 20 | V_mid10 | 747 | 440 | 333 | -419.8 | [-780, -40] | -87.0 | -332.9 | n/a | -575.4 | -223 |
| 10 | 20 | V_hold | 875 | 504 | 374 | -85.0 | [-855, 796] | 10.5 | -95.5 | n/a | -430.9 | -45 |
| 10 | 50 | V_exit10 | 875 | 504 | 374 | -1,674.0 | [-2,920, -375] | -854.3 | -819.7 | n/a | -2,404.6 | -888 |
| 10 | 50 | V_mid10 | 747 | 440 | 333 | -1,073.1 | [-1,975, -208] | -313.8 | -759.3 | n/a | -1,441.8 | -569 |
| 10 | 50 | V_hold | 875 | 504 | 374 | -534.3 | [-2,398, 1,368] | -356.2 | -178.1 | n/a | -1,375.3 | -283 |


### The two families pooled (no role in the verdict)

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 914 | 386 | 312 | -651.4 | [-1,079, -191] | -301.2 | -350.1 | n/a | -919.3 | -346 |
| 1 | 20 | V_mid10 | 796 | 340 | 278 | -564.5 | [-878, -232] | -249.5 | -315.1 | n/a | -736.7 | -299 |
| 1 | 20 | V_hold | 914 | 386 | 312 | -909.1 | [-1,522, -270] | -461.9 | -447.3 | n/a | -1,199.6 | -482 |
| 1 | 50 | V_exit10 | 914 | 386 | 312 | -1,544.5 | [-2,468, -543] | -793.9 | -750.6 | n/a | -2,070.2 | -819 |
| 1 | 50 | V_mid10 | 796 | 340 | 278 | -1,274.4 | [-1,878, -645] | -605.3 | -669.1 | n/a | -1,584.2 | -676 |
| 1 | 50 | V_hold | 914 | 386 | 312 | -2,042.3 | [-3,454, -608] | -1,218.4 | -823.9 | n/a | -2,617.0 | -1,083 |
| 2 | 20 | V_exit10 | 982 | 489 | 370 | -963.8 | [-1,463, -471] | -402.6 | -561.1 | n/a | -1,194.3 | -511 |
| 2 | 20 | V_mid10 | 861 | 433 | 333 | -669.3 | [-1,041, -285] | -252.5 | -416.8 | n/a | -841.5 | -355 |
| 2 | 20 | V_hold | 982 | 489 | 370 | -1,329.2 | [-2,049, -615] | -674.0 | -655.2 | n/a | -1,618.7 | -705 |
| 2 | 50 | V_exit10 | 982 | 489 | 370 | -2,308.9 | [-3,383, -1,156] | -1,067.5 | -1,241.5 | n/a | -2,821.0 | -1,225 |
| 2 | 50 | V_mid10 | 861 | 433 | 333 | -1,648.5 | [-2,500, -857] | -686.4 | -962.1 | n/a | -2,017.8 | -874 |
| 2 | 50 | V_hold | 982 | 489 | 370 | -3,356.0 | [-4,962, -1,687] | -1,881.0 | -1,475.0 | n/a | -4,017.8 | -1,780 |
| 5 | 20 | V_exit10 | 1048 | 612 | 421 | -807.1 | [-1,379, -183] | -298.4 | -508.7 | n/a | -1,130.4 | -428 |
| 5 | 20 | V_mid10 | 923 | 539 | 373 | -665.1 | [-1,053, -265] | -252.4 | -412.7 | n/a | -813.9 | -353 |
| 5 | 20 | V_hold | 1048 | 612 | 421 | -1,022.9 | [-1,882, -100] | -621.1 | -401.8 | n/a | -1,367.0 | -543 |
| 5 | 50 | V_exit10 | 1048 | 612 | 421 | -2,226.1 | [-3,549, -887] | -980.6 | -1,245.5 | n/a | -2,932.1 | -1,181 |
| 5 | 50 | V_mid10 | 923 | 539 | 373 | -1,739.5 | [-2,640, -814] | -749.1 | -990.4 | n/a | -2,095.6 | -923 |
| 5 | 50 | V_hold | 1048 | 612 | 421 | -2,766.6 | [-4,813, -826] | -1,793.7 | -972.9 | n/a | -3,573.8 | -1,468 |
| 10 | 20 | V_exit10 | 1093 | 669 | 449 | -961.3 | [-1,570, -343] | -473.4 | -487.9 | n/a | -1,269.0 | -510 |
| 10 | 20 | V_mid10 | 962 | 603 | 408 | -711.5 | [-1,148, -272] | -303.2 | -408.3 | n/a | -867.1 | -377 |
| 10 | 20 | V_hold | 1093 | 669 | 449 | -916.9 | [-1,917, 30] | -667.3 | -249.6 | n/a | -1,262.8 | -486 |
| 10 | 50 | V_exit10 | 1093 | 669 | 449 | -2,701.7 | [-4,078, -1,277] | -1,517.6 | -1,184.1 | n/a | -3,432.3 | -1,433 |
| 10 | 50 | V_mid10 | 962 | 603 | 408 | -1,879.5 | [-2,870, -889] | -900.0 | -979.4 | n/a | -2,248.2 | -997 |
| 10 | 50 | V_hold | 1093 | 669 | 449 | -2,621.2 | [-4,875, -443] | -2,090.0 | -531.2 | n/a | -3,462.2 | -1,390 |


## 3. Reported next to the decision, no role in the verdict


### soccer-top-ml

**In-sample matches, same code** (40 in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 29 | 17 | 13 | -11.8 | [-48, 23] | 10.1 | -21.9 | n/a | -29.5 | -6 |
| 1 | 50 | V_exit10 | 29 | 17 | 13 | -16.9 | [-103, 67] | 22.9 | -39.8 | n/a | -61.2 | -9 |
| 2 | 20 | V_exit10 | 31 | 17 | 14 | 14.8 | [-48, 86] | -3.6 | 18.4 | 1.673 | -25.6 | 8 |
| 2 | 50 | V_exit10 | 31 | 17 | 14 | 25.6 | [-99, 162] | -2.9 | 28.4 | 1.747 | -57.2 | 14 |
| 5 | 20 | V_exit10 | 38 | 29 | 17 | -22.5 | [-68, 20] | -1.0 | -21.4 | n/a | -41.2 | -12 |
| 5 | 50 | V_exit10 | 38 | 29 | 17 | -62.6 | [-182, 50] | -5.8 | -56.8 | n/a | -109.4 | -33 |
| 10 | 20 | V_exit10 | 40 | 31 | 15 | -29.4 | [-117, 60] | -8.4 | -21.1 | n/a | -70.6 | -16 |
| 10 | 50 | V_exit10 | 40 | 31 | 15 | -78.9 | [-304, 147] | -25.3 | -53.6 | n/a | -181.8 | -42 |


**Fade control** (same events, opposite side; V_exit10 cells):

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 162 | 84 | 55 | -159.6 | [-340, 2] | -44.4 | -115.2 | n/a | -228.8 | -85 |
| 1 | 50 | V_exit10 | 162 | 84 | 55 | -368.1 | [-782, 27] | -115.5 | -252.6 | n/a | -542.9 | -195 |
| 2 | 20 | V_exit10 | 183 | 90 | 60 | -93.8 | [-377, 297] | 21.2 | -115.0 | n/a | -290.0 | -50 |
| 2 | 50 | V_exit10 | 183 | 90 | 60 | -224.3 | [-856, 602] | 30.9 | -255.2 | n/a | -641.4 | -119 |
| 5 | 20 | V_exit10 | 210 | 129 | 65 | 145.5 | [-260, 631] | 228.5 | -82.9 | 0.956 | -176.2 | 77 |
| 5 | 50 | V_exit10 | 210 | 129 | 65 | 208.2 | [-695, 1,317] | 429.2 | -221.0 | 1.592 | -502.0 | 110 |
| 10 | 20 | V_exit10 | 218 | 157 | 71 | 81.5 | [-348, 650] | 200.0 | -118.5 | 2.045 | -275.9 | 43 |
| 10 | 50 | V_exit10 | 218 | 157 | 71 | 156.5 | [-890, 1,437] | 424.2 | -267.8 | 2.639 | -710.8 | 83 |


**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): 210 events, fill rate 70.0%. Real total -976.8 USD. If every event had been filled in full at its limit: -1,473.0 USD, of which the events that really filled -1,266.8 USD (-8.62 USD per event) and the events that did not fill -206.2 USD (-3.27 USD per event).


**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 50 | V_exit10 | 60 | 42 | 31 | -596.7 | [-1,025, -233] | -397.4 | -199.2 | n/a | -678.4 | -317 |
| 5 | 50 | V_exit10 | 150 | 105 | 62 | -380.1 | [-723, -91] | -351.1 | -29.1 | n/a | -450.1 | -202 |
| 5 | 50 | V_exit10 | 116 | 87 | 60 | -791.7 | [-1,237, -394] | -632.0 | -159.8 | n/a | -853.7 | -420 |
| 5 | 50 | V_exit10 | 94 | 60 | 46 | -185.1 | [-455, 60] | -116.6 | -68.5 | n/a | -288.0 | -98 |

(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)


**Per day** (decision cell): {'days': 27, 'positive_days': 6, 'best_day_usd': 22.63, 'worst_day_usd': -194.52}. **Per match**: {'matches_with_fills': 72, 'positive_matches': 28, 'negative_matches': 44, 'best_3': [37.04, 29.98, 20.21], 'worst_3': [-141.66, -101.6, -94.43]}. Tables: `out/perday_soccer-top-ml_main.csv`, `out/permatch_soccer-top-ml_main.csv`, `out/perhour_soccer-top-ml_main.csv` (for pooled see the family files).


### soccer-other-ml

**In-sample matches, same code** (55 in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 27 | 10 | 10 | -32.6 | [-87, 2] | -31.1 | -1.5 | n/a | -35.5 | -17 |
| 1 | 50 | V_exit10 | 27 | 10 | 10 | -54.7 | [-138, 3] | -53.2 | -1.6 | n/a | -59.5 | -29 |
| 2 | 20 | V_exit10 | 33 | 18 | 14 | -33.5 | [-87, 2] | -36.1 | 2.6 | n/a | -38.1 | -18 |
| 2 | 50 | V_exit10 | 33 | 18 | 14 | -61.3 | [-138, 0] | -68.2 | 6.9 | n/a | -69.9 | -33 |
| 5 | 20 | V_exit10 | 35 | 28 | 20 | -56.4 | [-118, -10] | -57.3 | 0.9 | n/a | -60.4 | -30 |
| 5 | 50 | V_exit10 | 35 | 28 | 20 | -149.4 | [-296, -36] | -154.6 | 5.2 | n/a | -157.9 | -79 |
| 10 | 20 | V_exit10 | 38 | 25 | 19 | -58.7 | [-122, -11] | -57.6 | -1.1 | n/a | -63.1 | -31 |
| 10 | 50 | V_exit10 | 38 | 25 | 19 | -140.6 | [-271, -36] | -142.6 | 2.0 | n/a | -151.0 | -75 |


**Fade control** (same events, opposite side; V_exit10 cells):

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 752 | 314 | 263 | -1,107.3 | [-1,589, -602] | -567.8 | -539.5 | n/a | -1,315.8 | -587 |
| 1 | 50 | V_exit10 | 752 | 314 | 263 | -2,432.8 | [-3,516, -1,299] | -1,431.4 | -1,001.4 | n/a | -2,949.6 | -1,291 |
| 2 | 20 | V_exit10 | 799 | 323 | 266 | -1,308.5 | [-1,794, -827] | -639.8 | -668.7 | n/a | -1,504.4 | -694 |
| 2 | 50 | V_exit10 | 799 | 323 | 266 | -2,960.1 | [-4,034, -1,886] | -1,609.9 | -1,350.2 | n/a | -3,434.4 | -1,570 |
| 5 | 20 | V_exit10 | 838 | 346 | 280 | -1,166.2 | [-1,641, -692] | -630.5 | -535.7 | n/a | -1,351.0 | -619 |
| 5 | 50 | V_exit10 | 838 | 346 | 280 | -2,773.6 | [-3,812, -1,747] | -1,583.5 | -1,190.1 | n/a | -3,232.0 | -1,471 |
| 10 | 20 | V_exit10 | 875 | 417 | 310 | -1,460.0 | [-2,074, -757] | -704.7 | -755.3 | n/a | -1,783.8 | -774 |
| 10 | 50 | V_exit10 | 875 | 417 | 310 | -3,478.6 | [-4,773, -2,149] | -1,771.6 | -1,707.0 | n/a | -4,013.2 | -1,845 |


**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): 838 events, fill rate 55.5%. Real total -1,249.3 USD. If every event had been filled in full at its limit: -3,681.7 USD, of which the events that really filled -3,403.5 USD (-7.32 USD per event) and the events that did not fill -278.2 USD (-0.75 USD per event).


**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 50 | V_exit10 | 224 | 130 | 110 | -10.0 | [-1,011, 1,205] | 321.1 | -331.1 | n/a | -716.0 | -5 |
| 5 | 50 | V_exit10 | 614 | 335 | 277 | -1,239.2 | [-1,696, -801] | -687.6 | -551.6 | n/a | -1,303.3 | -657 |
| 5 | 50 | V_exit10 | 470 | 270 | 236 | -1,146.9 | [-1,894, -361] | -226.4 | -920.4 | n/a | -1,517.5 | -608 |
| 5 | 50 | V_exit10 | 368 | 195 | 177 | -102.4 | [-863, 777] | -140.1 | 37.7 | n/a | -709.1 | -54 |

(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)


**Per day** (decision cell): {'days': 69, 'positive_days': 16, 'best_day_usd': 324.3, 'worst_day_usd': -176.16}. **Per match**: {'matches_with_fills': 349, 'positive_matches': 136, 'negative_matches': 213, 'best_3': [313.89, 206.22, 185.87], 'worst_3': [-103.56, -100.3, -92.76]}. Tables: `out/perday_soccer-other-ml_main.csv`, `out/permatch_soccer-other-ml_main.csv`, `out/perhour_soccer-other-ml_main.csv` (for pooled see the family files).


### pooled

**In-sample matches, same code** (95 in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 56 | 27 | 23 | -44.4 | [-108, 9] | -23.2 | -21.2 | n/a | -62.1 | -24 |
| 1 | 50 | V_exit10 | 56 | 27 | 23 | -71.6 | [-199, 39] | -32.8 | -38.8 | n/a | -115.9 | -38 |
| 2 | 20 | V_exit10 | 64 | 35 | 28 | -18.8 | [-101, 62] | -37.2 | 18.4 | n/a | -59.1 | -10 |
| 2 | 50 | V_exit10 | 64 | 35 | 28 | -35.7 | [-179, 124] | -56.6 | 20.9 | n/a | -118.5 | -19 |
| 5 | 20 | V_exit10 | 73 | 57 | 37 | -78.9 | [-156, -13] | -59.7 | -19.1 | n/a | -97.6 | -42 |
| 5 | 50 | V_exit10 | 73 | 57 | 37 | -212.0 | [-411, -39] | -154.2 | -57.9 | n/a | -258.8 | -112 |
| 10 | 20 | V_exit10 | 78 | 56 | 34 | -88.1 | [-196, 20] | -67.4 | -20.7 | n/a | -129.3 | -47 |
| 10 | 50 | V_exit10 | 78 | 56 | 34 | -219.4 | [-479, 29] | -162.0 | -57.5 | n/a | -322.4 | -116 |


**Fade control** (same events, opposite side; V_exit10 cells):

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 914 | 398 | 318 | -1,266.9 | [-1,760, -754] | -625.7 | -641.2 | n/a | -1,475.4 | -672 |
| 1 | 50 | V_exit10 | 914 | 398 | 318 | -2,800.9 | [-4,005, -1,669] | -1,551.8 | -1,249.1 | n/a | -3,317.7 | -1,486 |
| 2 | 20 | V_exit10 | 982 | 413 | 326 | -1,402.3 | [-1,949, -786] | -615.4 | -786.9 | n/a | -1,676.2 | -744 |
| 2 | 50 | V_exit10 | 982 | 413 | 326 | -3,184.4 | [-4,403, -1,911] | -1,555.1 | -1,629.4 | n/a | -3,821.8 | -1,689 |
| 5 | 20 | V_exit10 | 1048 | 475 | 345 | -1,020.7 | [-1,669, -382] | -387.1 | -633.5 | n/a | -1,353.5 | -541 |
| 5 | 50 | V_exit10 | 1048 | 475 | 345 | -2,565.4 | [-3,971, -1,012] | -1,095.2 | -1,470.1 | n/a | -3,333.6 | -1,361 |
| 10 | 20 | V_exit10 | 1093 | 574 | 381 | -1,378.5 | [-2,095, -505] | -506.6 | -871.9 | n/a | -1,871.1 | -731 |
| 10 | 50 | V_exit10 | 1093 | 574 | 381 | -3,322.1 | [-5,033, -1,516] | -1,356.0 | -1,966.1 | n/a | -4,253.5 | -1,762 |


**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): 1048 events, fill rate 58.4%. Real total -2,226.1 USD. If every event had been filled in full at its limit: -5,154.6 USD, of which the events that really filled -4,670.3 USD (-7.63 USD per event) and the events that did not fill -484.4 USD (-1.11 USD per event).


**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:

| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 50 | V_exit10 | 284 | 172 | 141 | -606.7 | [-1,735, 619] | 0.3 | -607.0 | n/a | -1,312.7 | -322 |
| 5 | 50 | V_exit10 | 764 | 440 | 339 | -1,619.4 | [-2,200, -1,091] | -980.9 | -638.5 | n/a | -1,694.1 | -859 |
| 5 | 50 | V_exit10 | 586 | 357 | 296 | -1,938.6 | [-2,812, -1,087] | -715.3 | -1,223.3 | n/a | -2,309.3 | -1,028 |
| 5 | 50 | V_exit10 | 462 | 255 | 223 | -287.5 | [-1,099, 688] | -265.3 | -22.2 | n/a | -894.2 | -153 |

(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)


(per-day and per-match tables of the pooled sample are the two family tables.)


## 4. The attacks listed in the protocol, each answered with a number

**Reasons not to trust the tape result (protocol, first section)**

- soccer-top-ml. (1) The tape does not say whether a late order would fill: in the book replay 70.0% of the 210 events of the decision cell filled at all; the fills that happened cost a real total of -976.8 USD, and the same events at an assumed full fill at the limit would give -1,473.0 USD (-1,266.8 on events that really filled, -206.2 on events that did not). (2) Event decided by prints after the order: here the event, the direction and the limit use only prints received by t0 + D; rows that used a later print: 0. The D = 10 s cell (order 10 s after the start, B = 50, V_exit10) gives -1,027.8 USD on 165 fills against -976.8 USD on 147 fills at D = 5 s. (3) The book sweep of 20-29 November found the follower rule in football match-result markets at about -900 to -1,800 USD a week; here soccer-top-ml gives -518 USD a week in the decision cell. Other valuations of the same fills (D = 5 s, B = 50): V_mid10 -809.7 USD, V_hold -2,041.2 USD; fade control (opposite side) 208.2 USD on 129 fills.
- soccer-other-ml. (1) The tape does not say whether a late order would fill: in the book replay 55.5% of the 838 events of the decision cell filled at all; the fills that happened cost a real total of -1,249.3 USD, and the same events at an assumed full fill at the limit would give -3,681.7 USD (-3,403.5 on events that really filled, -278.2 on events that did not). (2) Event decided by prints after the order: here the event, the direction and the limit use only prints received by t0 + D; rows that used a later print: 0. The D = 10 s cell (order 10 s after the start, B = 50, V_exit10) gives -1,674.0 USD on 504 fills against -1,249.3 USD on 465 fills at D = 5 s. (3) The book sweep of 20-29 November found the follower rule in football match-result markets at about -900 to -1,800 USD a week; here soccer-other-ml gives -663 USD a week in the decision cell. Other valuations of the same fills (D = 5 s, B = 50): V_mid10 -929.8 USD, V_hold -725.4 USD; fade control (opposite side) -2,773.6 USD on 346 fills.

**What would make the result untrustworthy (protocol, last section)**

- Anything received after t0 + D used for the event or the limit: 0 event rows of the two families (the counter in `compute.py` also reports 0); the fill book contains only messages received by the order moment.
- Fills against orders that were not in the book: replayed best bid and best ask equal the recorded `best_bid_ask` row at 99.64% of 1121 order moments (D = 5 s); every fill is capped by the shown size at each level. Three events were also checked by hand against a naive loop (same shares and cost, see NOTES_IMPL.md).
- Recording gaps (markets without rows): 0 events dropped because the market had no row in the 60 s before the order (of 4308 events in all D); in the 162 hours with the diagnostic, 3 of 3790 in-play match-hours had no row in any market of the match, and 9681 of 9694 in-play markets had at least one row in the hour. Events with no order because the market was already resolved: 0.
- One match or one fill carrying the total, soccer-top-ml: best match bun-mai-b04-2026-10-10 37.0 USD (share of the total n/a, total not above zero); best fill 48.3 USD; total without the best fill -1,025.2 USD; without the three best matches -1,064.0 USD. Exit: 2 of 147 fills could not be sold in full into the book at the exit moment (unabsorbed shares 2.7% of shares bought, held to the result).
- One match or one fill carrying the total, soccer-other-ml: best match pol-wis-cze-2026-10-24 313.9 USD (share of the total n/a, total not above zero); best fill 313.9 USD; total without the best fill -1,563.1 USD; without the three best matches -1,955.2 USD. Exit: 16 of 465 fills could not be sold in full into the book at the exit moment (unabsorbed shares 9.3% of shares bought, held to the result).
- A fill rate that depends on what happens next: answered in section 3 per family (filled against unfilled events at an assumed full fill).
- A family rule that puts another sport or a non-result market into the sample: 0 of the 24,494 listed markets of the two families carry a tag of another sport, all have the outcomes Yes / No, 17,470 are team-win markets and 7,024 are draw markets by their slug, and no slug contains total, spread, btts, handicap, exact, prop, first or both.
- Any difference between this file and the code: none that I know of. The places where the protocol left room are listed as choices 1-19 in NOTES_IMPL.md (written before the main run). One implementation difference worth knowing: the previous hour is read to build the 300 s pre-window, so events are not lost at the hour edge; only events with t0 in the processed hour are counted.

## 5. Ideas, not tested

- A passive (limit) entry instead of a taker order, and an exit that waits for the book to recover instead of selling at +600 s.
- Restricting to draw or to team-win markets, or to markets with a deep book at the decision moment (the protocol only allows the 24 cells above).
- A jump size or window other than 0.10 / 5 s, the minute of the match, and the leagues with the most prints.
- The live recording of football matches from the Mac with the same rule evaluated by other code is allowed by the protocol only after a PASS; there is no PASS.

## 6. Limits of this run

- The hours are a random sample (sha1 order) of the 1218 candidate hours; 170 were processed, so USD a week is the processed total times 7.17 divided by 13.506 weeks. Hours that failed after three polite attempts: none.
- The market list comes from the lab's gamma listing (closed markets with volume of at least 500 USD, closing 2026-08-25 to 2026-12-03): matches before 2026-08-25 and markets under 500 USD are not in the sample.
- Prints are `last_trade_price` rows of the archive on the receive clock; the real order of events at the venue can differ by the receive lag (a few ms to tens of ms).
- Unit of the bootstrap is the match, and processed matches without events count as zero.
