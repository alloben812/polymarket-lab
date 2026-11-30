# Reward farmers, per-day money before and after the pool increase (for information)

Source: public profile data (data-api, user-pnl, daily points), 44 wallets from `data/r3/reward_wallets.json`. Fetched 2026-11-30 (data to 19:58 UTC that day). Script `wallets.py`, per-day rows `out/wallets_daily.csv`.

Definitions. Day D (UTC) is the change in the cumulative fields between 00:00 of D and 00:00 of D+1. Reward = reward_income. Rebates = maker + taker rebate. Net = change of economic_pnl. Trade result = net minus reward minus rebates (so it also holds fees, refunds, yield and open-position revaluation). Fees are shown separately and are already inside the trade result. "Before" = mean of full days 10-24 Nov, "after" = mean of full days 25-29 Nov (5 days); 30 Nov is a partial day (about 20 h), kept in the csv with a flag and left out of the means. All figures are USD per day. Small = 30-day fill volume under 100,000 USD where the profile gives it, else reward under 200 USD a day before 25 Nov. `rewardspopeye.` has no days before 25 Nov and is not in the table (rows in the csv).

| wallet | small | vol30 USD | reward before | reward after | ratio | trade before | trade after | fees before | fees after | rebates before | rebates after | net before | net after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0xddfa38..637a | yes | n/a | 133 | 353 | 2.66 | -254 | 14 | -5 | -28 | 12 | 0 | -110 | 366 |
| 0xed9330..8538 | yes | n/a | 98 | 589 | 5.99 | -348 | -1,072 | -36 | -122 | 6 | 0 | -244 | -483 |
| 0xffe343..a517 | yes | n/a | 0 | 0 | n/a | -6 | -60 | -2 | -3 | 0 | 0 | -6 | -60 |
| blacknest | yes | n/a | 0 | 14 | 51.41 | -17 | -28 | -0 | 0 | 2 | 0 | -15 | -13 |
| pootythefinancefarmer | yes | 42,666 | 120 | 255 | 2.12 | -27 | -75 | 0 | -0 | 3 | 0 | 95 | 180 |
| pootythetemperaturefarmer | yes | 69,747 | 67 | 77 | 1.15 | -74 | -92 | 0 | -1 | 5 | 0 | -2 | -15 |
| tiongbu | yes | 11,220 | 5 | 9 | 1.83 | -11 | -6 | -1 | -0 | 0 | 0 | -6 | 3 |
| vaguetrader | yes | n/a | 0 | 0 | n/a | 114 | 205 | -14 | -27 | 0 | 0 | 114 | 205 |
| wristwarning | yes | 61,279 | 12 | 43 | 3.47 | 5 | 81 | -1 | 0 | 4 | 0 | 21 | 124 |
| 0x279c5d..2b82 | no | 1,482,610 | 98 | 229 | 2.35 | 106 | -182 | -91 | -54 | 51 | 0 | 255 | 47 |
| 0x49f206..d7b4 | no | 787,080 | 400 | 858 | 2.14 | -586 | -368 | -5 | -64 | 30 | 0 | -156 | 490 |
| 0x689158..6bb9 | no | 7,567,558 | 201 | 175 | 0.87 | 305 | 893 | -3 | 0 | 575 | 179 | 1,081 | 1,248 |
| 0xeb1b3e..87c0 | no | 388,284 | 2 | 5 | 2.56 | -39 | 726 | -60 | -50 | 10 | 0 | -27 | 731 |
| 241532532432 | no | 1,064,398 | 87 | 137 | 1.57 | 34 | 749 | -203 | -50 | 75 | 0 | 196 | 885 |
| 29EDa18df836aD93a8c285F97873bBE26118A8da. | no | 246,299 | 349 | 340 | 0.98 | -256 | -213 | -27 | -10 | 18 | 0 | 110 | 127 |
| a5533 | no | 11,969,343 | 147 | 168 | 1.14 | -714 | -185 | 0 | 0 | 882 | 248 | 316 | 230 |
| AiBird | no | 551,655 | 501 | 1,056 | 2.11 | 282 | -18 | -132 | -209 | 35 | 0 | 818 | 1,038 |
| ArmageddonRewardsBilly | no | 8,341,093 | 527 | 751 | 1.43 | -363 | 4,368 | -30 | -14 | 121 | 22 | 285 | 5,141 |
| automatedmm | no | 879,799 | 0 | 580 | n/a | -139 | -1,216 | 0 | 0 | 0 | 0 | -139 | -636 |
| balabalababalabala | no | 698,129 | 146 | 237 | 1.62 | 91 | 802 | -97 | -146 | 40 | 0 | 277 | 1,038 |
| Cb94C437EA5e6f088c6c0C143c592ab8EFBed | no | 5,606,591 | 0 | 0 | n/a | 838 | 769 | -937 | -788 | 280 | 85 | 1,119 | 854 |
| chessplayer | no | 388,928 | 108 | 419 | 3.88 | 571 | 120 | -114 | -156 | 14 | 0 | 693 | 540 |
| cigarettes | no | 11,262,253 | 206 | 183 | 0.89 | 6,623 | 8,509 | -840 | -619 | 770 | 465 | 7,599 | 9,158 |
| df4d8fa4sdf5 | no | 113,535 | 1 | 194 | 237.84 | -19 | -17 | -0 | 0 | 11 | 0 | -7 | 177 |
| Haradwaith | no | 6,371,473 | 2,272 | 2,655 | 1.17 | -1,196 | -421 | -1 | -2 | 257 | 27 | 1,333 | 2,262 |
| hello.67 | no | 239,182 | 0 | 0 | n/a | -411 | 241 | -148 | -21 | 26 | 0 | -385 | 241 |
| JokerTheClown | no | 1,251,227 | 7 | 7 | 0.96 | -4,046 | 7,353 | -467 | -334 | 105 | 33 | -3,934 | 7,393 |
| kadsd | no | 143,100 | 16 | 532 | 34.29 | -143 | -1,074 | -20 | -45 | 0 | 0 | -127 | -542 |
| Laribobibo | no | 118,135 | 230 | 268 | 1.17 | -220 | -191 | 0 | 0 | 11 | 0 | 21 | 78 |
| LornaPredicts | no | 413,140 | 281 | 373 | 1.33 | -166 | 1,148 | -5 | -8 | 41 | 0 | 156 | 1,521 |
| mashuuuu | no | 156,283 | 0 | 0 | n/a | 131 | 149 | -22 | -6 | 2 | 0 | 134 | 149 |
| needleladder | no | 1,424,665 | 1,176 | 4,876 | 4.15 | -1,144 | -2,720 | -173 | -347 | 43 | 0 | 75 | 2,156 |
| pootytherewardfarmer | no | 228,939 | 491 | 417 | 0.85 | -488 | -419 | 0 | -5 | 20 | 0 | 23 | -2 |
| pupka-zalupka | no | 194,954 | 287 | 238 | 0.83 | -203 | -218 | -36 | -4 | 15 | 0 | 100 | 20 |
| puravida | no | 654,547 | 89 | 313 | 3.53 | 4 | 301 | -47 | -35 | 42 | 0 | 135 | 614 |
| rainbowlilies | no | 621,185 | 52 | 40 | 0.77 | 243 | 31 | -1 | -1 | 15 | 0 | 311 | 71 |
| Roflan-ludoman | no | 118,389 | 83 | 261 | 3.15 | -147 | -251 | -3 | 0 | 7 | 0 | -58 | 10 |
| runechiters | no | 140,135 | 1 | 69 | 78.79 | 38 | -111 | -0 | -6 | 0 | 0 | 39 | -42 |
| shirrrrrtybonds | no | n/a | 291 | 375 | 1.29 | 464 | -8 | -21 | 0 | 6 | 0 | 760 | 367 |
| Temp-Ting | no | 310,594 | 0 | 0 | n/a | 0 | -259 | -60 | -35 | 5 | 0 | 5 | -259 |
| verybadtrader | no | n/a | 354 | 216 | 0.61 | -417 | -289 | -5 | -9 | 27 | 0 | -36 | -73 |
| xtxpleasecallme | no | 4,733,680 | 840 | 891 | 1.06 | 2,303 | 4,963 | -605 | -394 | 287 | 48 | 3,431 | 5,902 |
| zhaocaimao8888 | no | 2,107,779 | 1,566 | 4,642 | 2.96 | -1,742 | -2,493 | -308 | -397 | 90 | 2 | -85 | 2,151 |

## Reading

Nine small wallets: after 25 Nov six of them end the day with more money than before, the median change is +9 USD a day (range -239 to +476), and the median day ends at +3 USD (range -483 to +366); three of the nine are almost idle (reward near zero), so among the six active ones the median change is about +47 USD a day. Reward income rose for most (median ratio 2.7x), but the trading leg ate most of it: the small wallets lost 77 percent of their after-25-Nov reward on trades (pooled; median wallet 66 percent), against more than 100 percent before. The picture is noisy: five days, a few wallets, trade results swing by hundreds of dollars from one day to the next.

## Limits

Capital deployed by a wallet is not visible, so none of this is a yield on capital. Rebates after 25 Nov show as about zero for most wallets; they are probably booked with a delay, so net after may be understated by the rebates still to come. Reward income may also be booked with a lag. Open-position revaluation sits inside the trade result. Volume was missing for part of the small group, which was then sorted by reward.
