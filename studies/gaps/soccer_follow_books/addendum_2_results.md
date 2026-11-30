# Addendum 2 results: what a signal is worth when it comes before the market's first move

## Summary in five lines

1. The quotes move before the trades. On the 519 out-of-sample events the best ask of the side of the move had already risen by 0.02 or more a median 5.0 s before the first print of the jump (quartiles 0.9 and 27 s): in 74% of events more than 1 s before, in 59% more than 3 s, in 38% more than 10 s, and in only 4.8% of events not before at all; in the top leagues the lead of the quotes is short (median 1.3 s), in the other leagues long (6.0 s).
2. A buyer who knows what happened (E0, orders walking up to best ask + 0.02, sold 600 s after the first print) makes, per dollar filled and per week with 50 / 500 / 5,000 USD orders: at 120 s before the first print +53 c / +44 c / +23 c and +14.6 / +107.8 / +361.5 thousand USD a week (interval of the 5,000 cell [+217, +528] thousand); at 10 s before +11.1 / +68.3 / +165.4 thousand; at 3 s before +6.6 / +22.6 / +20.3; at 1 s before +3.0 / +8.9 [-1, +19] / +9.4; 1 ms before -2.0 / -10.3 / -44.7; after the first print it loses (-2.7 / -19.8 / -89.4 at 5 s after, addendum 1). The prize is large and sits 3 to 120 s before the first print; within the last second it is gone for 500 and 5,000 USD (the intervals at 1 s before include zero) and for 50 USD it is gone in the last millisecond. Held to the result instead of sold, E0 with 5,000 USD makes +771.6 thousand a week at 120 s before.
3. The book limits the size more than the lead does: of 5,000 USD sent only 54% is filled at 120 s before (cap +0.02), 15% at 3 s and 10% at 1 s before; of 50 USD 94% / 78% / 73%. The price paid is only 0.1 to 1 cent above the best ask at the order moment, but already 1.0 to 1.3 cents above the stable level L at 120 s before and 10 to 21 cents above it at 1 s and 1 ms before (the quotes have moved). Paying up to +0.10 fills more (68% of 5,000 USD at 120 s) and changes little by exit at long leads.
4. How good the signal must be (E0 on these events, by exit, cap +0.02): 62% of the out-of-sample events are real moves (the mid 600 s later still 0.10 beyond L); at 120 s before a 50 USD buyer does not lose even on the moves that do not hold (break-even precision at or below 0), a 500 USD buyer needs 0.08 and a 5,000 USD buyer 0.37; at 3 s before 0.15 / 0.33 / 0.55; at 1 s before 0.41 / 0.50 / 0.64; at 1 ms before 0.85 / 0.90 / above 1. A signal that comes less than about 3 s before the market's first print is worth little (for 5,000 USD orders already indistinguishable from zero at 3 s); one that comes 10 s or more before keeps most of the prize for 50 and 500 USD orders.
5. Limits: every event here is a jump that did happen, so these are results for a signal that fires exactly on these 519 events (and the oracles E1 and E2 know the next ten minutes or the result: E1 at 50 USD +81 c per dollar and +14.1 thousand a week at 120 s before, E2 116 c and +32.6 thousand by hold); false alarms are not priced; 73 of 1,218 candidate hours, scaled by 15.4; the lead is measured against the market's first print, not against the real event; resting quotes that react to a real order are not in recorded data.

## Run

- Addendum: `addendum_2.md` (frozen, not edited), sha256 at the start `e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332`, at the end `e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332`. Clock from `date -u`: started 22:14:34 UTC, finished 22:39:18 UTC. Choices and the hand check: `NOTES_ADDENDUM_2.md`; hand check output `out/add2_hand_check.txt` (5 events, 630 compared order lines, all SAME).
- Events: the 568 events of addendum 1 (519 out-of-sample: 113 soccer-top-ml, 406 soccer-other-ml; 49 in-sample, kept apart and with no role) from the first 79 hours of `planned_hours.json` (73 with events). All 73 hours were downloaded again by the archive rules (research-probe/1.0, one download in flight, the main run's lock file, no 429 and no 403 seen); 79 hours processed, hours failed: 0, events dropped for a failed hour: 0; the run is complete (not partial). Extracts are kept in `data/soccer_follow_books/add2/extract/` (not in git).
- Orders: 568 events x 7 leads x 3 buyers x 3 sizes x 2 caps = 71,568 rows; none dropped for liveness at any lead, none for a resolved market, E1 sends no order on the not-real events by design (62,832 orders sent: E0 and E2 on every event, E1 only on real moves, 360 of 568). Rows of orders sent: `out/addendum2_orders.csv` (62,832 rows; both the matched moment and the sent moment, one matching delay earlier, are in it), events with t0 and tq: `out/addendum2_events.csv` (568 rows). Summary with all intervals: `out/add2_summary.json`.
- Replay check at the order moments (replayed best bid and ask against the last recorded `best_bid_ask`): 3,963 of 3,976 equal (99.67%; gate 97% passed); by lead (ms before t0): 1: 562/568, 1000: 565/568, 3000: 567/568, 10000: 567/568, 30000: 567/568, 60000: 567/568, 120000: 568/568.
- Real moves (E1, and the precision tables): 63.4% of all 568 events; the mid at t0 + 600 s is missing (book not two-sided or spread above 0.10) in 59 events, counted as not real (as in addendum 1).
- Weekly scale: total x 15.418 / 13.506 weeks; intervals resample the 1,859 out-of-sample matches (matches without events count 0), 2,000 resamples, seed 20261130. "w/o5" = without the five best matches.

## What this cannot tell, and what the numbers do not say

- The lead is measured against the market's own first print. The data holds no moment of the goal, so "120 s before the first print" says nothing about how many seconds after the real event that is; the quotes themselves started to move a median 5.0 s before the first print, so a source that is faster than the quotes has a lead of at least that, a source that is slower than the quotes has none.
- E0 knows direction and that a jump of at least 0.10 happens within 5 s of its first print; the events are selected by that. A real signal also fires when nothing happens (false alarms cost spread and fees) and misses jumps; the break-even precision tables use the gain and loss that E0 itself had on real and other moves, which is a model of a signal that is wrong at random.
- "Real move" (E1, precision) is "the mid 600 s later is still 0.10 beyond the old level", not "the goal stands". E1 and E2 are oracles of the next ten minutes and of the result.
- Fills walk the displayed book at the matched moment, without the order's own effect and without resting quotes; a market maker who pulls quotes when a real order arrives is not visible in a recorded book. Orders of 5,000 USD against resting depth of a few thousand dollars are an upper bound of what was there. For leads before 3 s the quote state of the matched moment is the recorded one on the receive clock (receive time = timestamp + recv lag, millisecond resolution): a 1 ms lead is as good as the clock.
- The 1 ms lead is the book 1 ms before the first print; because the print itself eats the ask, its book is that of the instant before and the result at 1 ms is not "free": it pays the already moved quotes (E0 loses 8 to 10 cents per dollar there).
- The after-part of the prize table (5 to 120 s after) is taken from `out/addendum_orders.csv` of addendum 1 (buyer B0, cap +0.02), restricted to the same events; it reproduces the addendum 1 numbers.
- No PASS / FAIL: the tables measure a prize.

## Reported


## The three buyers, compact (pooled, out-of-sample; per leads 120, 60, 30, 10, 3, 1 s and 0.001 s before the first print)

Each cell: result per USD filled in cents [95% interval over matches] ; USD a week in thousands [interval] ; w/o5 = per week without the five best matches. E0 / E1 by exit at t0 + 600 s (and by hold), E2 by hold.

- E0 by exit, cap +0.02, 50 USD: 120s: +53c [+42,+65] ; +14.6k [+11,+18] w/o5 +12.1k | 60s: +61c [+47,+76] ; +16.7k [+12,+21] w/o5 +13.2k | 30s: +53c [+40,+67] ; +14.2k [+10,+19] w/o5 +11.3k | 10s: +43c [+32,+56] ; +11.1k [+8,+15] w/o5 +8.4k | 3s: +29c [+19,+40] ; +6.6k [+4,+9] w/o5 +4.6k | 1s: +14c [+6,+22] ; +3.0k [+1,+5] w/o5 +1.4k | 0.001s: -9c [-13,-4] ; -2.0k [-3,-1] w/o5 -2.8k
- E0 by exit, cap +0.02, 500 USD: 120s: +44c [+34,+56] ; +107.8k [+80,+140] w/o5 +86.3k | 60s: +47c [+36,+60] ; +113.3k [+82,+148] w/o5 +88.1k | 30s: +39c [+28,+51] ; +85.3k [+59,+114] w/o5 +64.7k | 10s: +36c [+25,+49] ; +68.3k [+45,+95] w/o5 +50.6k | 3s: +18c [+8,+29] ; +22.6k [+10,+36] w/o5 +10.9k | 1s: +8c [-1,+18] ; +8.9k [-1,+19] w/o5 -0.5k | 0.001s: -8c [-12,-2] ; -10.3k [-17,-2] w/o5 -15.3k
- E0 by exit, cap +0.02, 5000 USD: 120s: +23c [+14,+32] ; +361.5k [+217,+528] w/o5 +242.9k | 60s: +21c [+11,+32] ; +314.4k [+155,+486] w/o5 +190.6k | 30s: +20c [+12,+29] ; +254.7k [+145,+376] w/o5 +179.5k | 10s: +16c [+6,+27] ; +165.4k [+63,+279] w/o5 +91.5k | 3s: +5c [-7,+17] ; +20.3k [-28,+73] w/o5 -16.7k | 1s: +3c [-6,+14] ; +9.4k [-18,+42] w/o5 -16.8k | 0.001s: -10c [-16,-5] ; -44.7k [-69,-23] w/o5 -57.1k
- E0 by exit, cap +0.10, 50 USD: 120s: +54c [+43,+66] ; +15.5k [+12,+20] w/o5 +13.0k | 60s: +59c [+46,+74] ; +17.2k [+13,+22] w/o5 +13.7k | 30s: +51c [+39,+65] ; +14.7k [+11,+19] w/o5 +11.7k | 10s: +42c [+31,+55] ; +11.9k [+9,+16] w/o5 +9.2k | 3s: +27c [+19,+37] ; +7.5k [+5,+10] w/o5 +5.5k | 1s: +12c [+5,+20] ; +3.2k [+1,+5] w/o5 +1.6k | 0.001s: -9c [-14,-4] ; -2.5k [-4,-1] w/o5 -3.4k
- E0 by exit, cap +0.10, 500 USD: 120s: +43c [+33,+54] ; +112.1k [+83,+146] w/o5 +90.1k | 60s: +46c [+34,+58] ; +121.2k [+88,+159] w/o5 +92.4k | 30s: +38c [+27,+50] ; +94.2k [+65,+128] w/o5 +71.2k | 10s: +33c [+22,+46] ; +77.9k [+51,+109] w/o5 +57.1k | 3s: +15c [+7,+24] ; +30.1k [+14,+49] w/o5 +16.0k | 1s: +4c [-3,+10] ; +6.5k [-6,+19] w/o5 -5.1k | 0.001s: -13c [-17,-8] ; -29.6k [-40,-19] w/o5 -35.5k
- E0 by exit, cap +0.10, 5000 USD: 120s: +20c [+12,+29] ; +407.0k [+232,+604] w/o5 +272.1k | 60s: +17c [+8,+26] ; +344.3k [+160,+551] w/o5 +197.4k | 30s: +14c [+6,+22] ; +252.3k [+108,+413] w/o5 +146.8k | 10s: +12c [+3,+21] ; +183.0k [+54,+330] w/o5 +87.4k | 3s: +0c [-8,+9] ; +0.9k [-69,+82] w/o5 -55.0k | 1s: -6c [-12,+1] ; -53.6k [-102,+5] w/o5 -94.6k | 0.001s: -17c [-21,-13] ; -237.8k [-299,-181] w/o5 -262.4k
- E0 by hold, cap +0.02, 50 USD: 120s: +61c [+44,+79] ; +16.9k [+12,+22] w/o5 +13.6k | 60s: +68c [+48,+90] ; +18.8k [+13,+25] w/o5 +14.3k | 30s: +56c [+40,+75] ; +15.2k [+10,+20] w/o5 +12.0k | 10s: +51c [+35,+68] ; +12.9k [+9,+17] w/o5 +10.2k | 3s: +34c [+21,+48] ; +7.7k [+5,+11] w/o5 +5.6k | 1s: +24c [+12,+37] ; +5.3k [+3,+8] w/o5 +3.4k | 0.001s: -4c [-12,+5] ; -0.9k [-3,+1] w/o5 -2.0k
- E0 by hold, cap +0.02, 500 USD: 120s: +60c [+44,+78] ; +145.2k [+104,+192] w/o5 +117.4k | 60s: +59c [+41,+78] ; +140.7k [+94,+189] w/o5 +110.6k | 30s: +49c [+32,+68] ; +106.4k [+68,+148] w/o5 +79.7k | 10s: +50c [+32,+69] ; +94.4k [+61,+130] w/o5 +72.2k | 3s: +27c [+12,+44] ; +34.4k [+15,+55] w/o5 +18.6k | 1s: +20c [+7,+36] ; +21.5k [+7,+38] w/o5 +8.8k | 0.001s: -3c [-12,+6] ; -4.3k [-16,+8] w/o5 -12.2k
- E0 by hold, cap +0.02, 5000 USD: 120s: +48c [+34,+64] ; +771.6k [+532,+1035] w/o5 +600.0k | 60s: +40c [+24,+56] ; +589.1k [+348,+832] w/o5 +427.0k | 30s: +38c [+23,+54] ; +493.1k [+298,+703] w/o5 +373.8k | 10s: +38c [+22,+56] ; +390.7k [+226,+566] w/o5 +292.4k | 3s: +22c [+3,+41] ; +95.5k [+14,+180] w/o5 +37.2k | 1s: +16c [+1,+32] ; +47.7k [+3,+100] w/o5 +9.7k | 0.001s: -5c [-16,+4] ; -23.4k [-68,+18] w/o5 -42.9k
- E0 by hold, cap +0.10, 50 USD: 120s: +62c [+45,+80] ; +17.9k [+13,+23] w/o5 +14.6k | 60s: +69c [+50,+90] ; +20.0k [+14,+26] w/o5 +15.4k | 30s: +56c [+40,+74] ; +16.1k [+11,+21] w/o5 +12.8k | 10s: +49c [+34,+66] ; +14.0k [+10,+19] w/o5 +11.2k | 3s: +34c [+21,+48] ; +9.3k [+6,+13] w/o5 +6.9k | 1s: +21c [+10,+33] ; +5.5k [+2,+9] w/o5 +3.3k | 0.001s: -4c [-11,+5] ; -1.0k [-3,+1] w/o5 -2.2k
- E0 by hold, cap +0.10, 500 USD: 120s: +57c [+42,+75] ; +150.8k [+108,+199] w/o5 +121.3k | 60s: +58c [+41,+77] ; +154.4k [+106,+207] w/o5 +120.2k | 30s: +48c [+33,+66] ; +120.5k [+79,+165] w/o5 +93.1k | 10s: +45c [+30,+61] ; +105.8k [+69,+146] w/o5 +83.0k | 3s: +21c [+10,+34] ; +41.5k [+19,+66] w/o5 +24.7k | 1s: +12c [+1,+23] ; +21.9k [+2,+43] w/o5 +7.6k | 0.001s: -6c [-14,+2] ; -14.2k [-32,+4] w/o5 -23.1k
- E0 by hold, cap +0.10, 5000 USD: 120s: +49c [+36,+64] ; +993.1k [+698,+1320] w/o5 +787.0k | 60s: +39c [+24,+54] ; +780.3k [+488,+1093] w/o5 +582.0k | 30s: +37c [+23,+53] ; +665.5k [+409,+953] w/o5 +501.8k | 10s: +34c [+21,+50] ; +525.0k [+310,+754] w/o5 +395.1k | 3s: +11c [-2,+24] ; +99.0k [-17,+229] w/o5 +11.0k | 1s: +3c [-6,+13] ; +22.8k [-58,+107] w/o5 -31.1k | 0.001s: -7c [-14,+0] ; -98.5k [-198,+0] w/o5 -145.3k
- E1 by exit, cap +0.02, 50 USD: 120s: +81c [+70,+92] ; +14.1k [+11,+17] w/o5 +12.1k | 60s: +82c [+70,+95] ; +14.1k [+11,+17] w/o5 +12.0k | 30s: +74c [+63,+87] ; +12.6k [+10,+16] w/o5 +10.6k | 10s: +69c [+57,+82] ; +10.9k [+8,+14] w/o5 +9.0k | 3s: +51c [+41,+62] ; +7.4k [+6,+9] w/o5 +5.7k | 1s: +34c [+25,+44] ; +4.7k [+3,+6] w/o5 +3.3k | 0.001s: +6c [+3,+10] ; +1.0k [+0,+2] w/o5 +0.5k
- E1 by exit, cap +0.02, 500 USD: 120s: +73c [+63,+84] ; +113.6k [+90,+141] w/o5 +96.1k | 60s: +77c [+65,+89] ; +114.8k [+91,+143] w/o5 +95.7k | 30s: +67c [+56,+78] ; +91.4k [+70,+115] w/o5 +74.3k | 10s: +65c [+52,+80] ; +77.2k [+57,+100] w/o5 +61.3k | 3s: +39c [+28,+50] ; +31.2k [+21,+43] w/o5 +20.2k | 1s: +22c [+13,+33] ; +15.8k [+9,+25] w/o5 +8.1k | 0.001s: +3c [-1,+9] ; +2.9k [-1,+8] w/o5 -0.6k
- E1 by exit, cap +0.02, 5000 USD: 120s: +48c [+39,+59] ; +510.8k [+371,+677] w/o5 +391.3k | 60s: +51c [+40,+62] ; +476.6k [+341,+636] w/o5 +352.9k | 30s: +45c [+36,+53] ; +369.2k [+274,+472] w/o5 +294.5k | 10s: +43c [+34,+54] ; +282.0k [+199,+373] w/o5 +212.9k | 3s: +24c [+15,+36] ; +68.3k [+38,+104] w/o5 +39.9k | 1s: +9c [+1,+18] ; +20.8k [+3,+42] w/o5 +3.2k | 0.001s: -2c [-6,+4] ; -4.8k [-19,+10] w/o5 -15.3k
- E1 by exit, cap +0.10, 50 USD: 120s: +81c [+71,+92] ; +14.5k [+12,+18] w/o5 +12.6k | 60s: +80c [+68,+92] ; +14.4k [+12,+18] w/o5 +12.4k | 30s: +72c [+61,+84] ; +12.9k [+10,+16] w/o5 +10.9k | 10s: +65c [+54,+77] ; +11.5k [+9,+14] w/o5 +9.6k | 3s: +50c [+41,+60] ; +8.7k [+7,+11] w/o5 +7.0k | 1s: +33c [+25,+42] ; +5.5k [+4,+7] w/o5 +4.0k | 0.001s: +6c [+3,+10] ; +1.1k [+0,+2] w/o5 +0.5k
- E1 by exit, cap +0.10, 500 USD: 120s: +71c [+61,+82] ; +117.6k [+94,+145] w/o5 +100.1k | 60s: +71c [+60,+83] ; +119.7k [+95,+149] w/o5 +100.7k | 30s: +60c [+50,+71] ; +96.1k [+74,+120] w/o5 +78.6k | 10s: +57c [+45,+69] ; +83.9k [+62,+108] w/o5 +67.8k | 3s: +36c [+27,+45] ; +44.3k [+31,+59] w/o5 +32.2k | 1s: +18c [+11,+26] ; +21.9k [+13,+32] w/o5 +12.3k | 0.001s: +0c [-3,+4] ; +0.2k [-5,+6] w/o5 -4.4k
- E1 by exit, cap +0.10, 5000 USD: 120s: +44c [+35,+53] ; +582.6k [+426,+763] w/o5 +451.2k | 60s: +43c [+33,+53] ; +553.7k [+395,+737] w/o5 +413.0k | 30s: +36c [+28,+44] ; +412.9k [+296,+546] w/o5 +316.3k | 10s: +36c [+27,+47] ; +352.6k [+238,+476] w/o5 +256.3k | 3s: +17c [+10,+25] ; +99.6k [+56,+152] w/o5 +58.3k | 1s: +0c [-4,+5] ; +2.9k [-24,+30] w/o5 -18.2k | 0.001s: -8c [-11,-5] ; -77.3k [-114,-42] w/o5 -98.4k
- E1 by hold, cap +0.02, 50 USD: 120s: +89c [+68,+112] ; +15.5k [+11,+20] w/o5 +12.4k | 60s: +89c [+66,+114] ; +15.2k [+11,+20] w/o5 +11.6k | 30s: +76c [+56,+98] ; +12.9k [+9,+17] w/o5 +10.2k | 10s: +73c [+54,+94] ; +11.7k [+8,+15] w/o5 +9.4k | 3s: +54c [+38,+72] ; +7.9k [+5,+11] w/o5 +5.9k | 1s: +47c [+31,+64] ; +6.6k [+4,+9] w/o5 +4.6k | 0.001s: +10c [+0,+21] ; +1.6k [+0,+3] w/o5 +0.6k
- E1 by hold, cap +0.02, 500 USD: 120s: +90c [+68,+114] ; +140.1k [+103,+180] w/o5 +113.6k | 60s: +85c [+62,+110] ; +128.1k [+91,+168] w/o5 +99.3k | 30s: +75c [+53,+100] ; +103.3k [+71,+140] w/o5 +77.9k | 10s: +77c [+55,+102] ; +91.8k [+63,+124] w/o5 +70.0k | 3s: +49c [+29,+70] ; +39.2k [+22,+58] w/o5 +23.1k | 1s: +37c [+20,+58] ; +27.2k [+14,+44] w/o5 +14.6k | 0.001s: +8c [-2,+20] ; +7.3k [-2,+18] w/o5 +0.6k
- E1 by hold, cap +0.02, 5000 USD: 120s: +77c [+58,+96] ; +812.7k [+590,+1064] w/o5 +635.8k | 60s: +66c [+47,+87] ; +625.7k [+418,+844] w/o5 +464.2k | 30s: +65c [+47,+85] ; +536.0k [+369,+709] w/o5 +428.4k | 10s: +65c [+45,+88] ; +424.5k [+293,+571] w/o5 +336.8k | 3s: +41c [+20,+65] ; +115.1k [+52,+185] w/o5 +60.0k | 1s: +22c [+6,+42] ; +52.5k [+13,+97] w/o5 +21.3k | 0.001s: +3c [-9,+15] ; +8.5k [-28,+44] w/o5 -11.0k
- E1 by hold, cap +0.10, 50 USD: 120s: +90c [+69,+113] ; +16.0k [+12,+20] w/o5 +13.0k | 60s: +89c [+67,+114] ; +16.2k [+12,+21] w/o5 +12.5k | 30s: +76c [+56,+96] ; +13.5k [+10,+18] w/o5 +10.8k | 10s: +71c [+52,+91] ; +12.5k [+9,+16] w/o5 +10.1k | 3s: +56c [+40,+73] ; +9.8k [+7,+13] w/o5 +7.5k | 1s: +43c [+28,+59] ; +7.2k [+5,+10] w/o5 +5.0k | 0.001s: +11c [+1,+22] ; +2.0k [+0,+4] w/o5 +0.9k
- E1 by hold, cap +0.10, 500 USD: 120s: +86c [+65,+108] ; +143.3k [+105,+185] w/o5 +115.0k | 60s: +82c [+61,+104] ; +137.1k [+99,+179] w/o5 +107.9k | 30s: +70c [+50,+91] ; +111.5k [+77,+149] w/o5 +85.6k | 10s: +67c [+48,+89] ; +99.2k [+68,+133] w/o5 +77.4k | 3s: +40c [+25,+57] ; +50.5k [+31,+72] w/o5 +35.0k | 1s: +27c [+13,+43] ; +33.2k [+16,+53] w/o5 +20.0k | 0.001s: +7c [-2,+17] ; +10.7k [-4,+26] w/o5 +2.3k
- E1 by hold, cap +0.10, 5000 USD: 120s: +76c [+58,+95] ; +1013.0k [+746,+1317] w/o5 +801.3k | 60s: +63c [+45,+82] ; +811.3k [+560,+1074] w/o5 +618.8k | 30s: +61c [+43,+80] ; +703.1k [+476,+949] w/o5 +544.9k | 10s: +59c [+41,+79] ; +569.0k [+392,+765] w/o5 +442.6k | 3s: +26c [+11,+44] ; +156.7k [+65,+259] w/o5 +77.9k | 1s: +9c [-0,+21] ; +58.9k [-1,+127] w/o5 +20.4k | 0.001s: +1c [-7,+10] ; +13.5k [-69,+96] w/o5 -31.6k
- E2 by hold, cap +0.02, 50 USD: 120s: +116c [+103,+131] ; +32.6k [+27,+38] w/o5 +29.1k | 60s: +124c [+107,+143] ; +34.6k [+28,+41] w/o5 +30.0k | 30s: +114c [+101,+129] ; +31.4k [+26,+37] w/o5 +28.1k | 10s: +109c [+96,+123] ; +29.1k [+24,+34] w/o5 +26.2k | 3s: +92c [+81,+103] ; +22.8k [+19,+27] w/o5 +20.1k | 1s: +84c [+74,+94] ; +20.1k [+17,+24] w/o5 +17.7k | 0.001s: +68c [+60,+76] ; +17.1k [+14,+20] w/o5 +15.2k
- E2 by hold, cap +0.02, 500 USD: 120s: +113c [+100,+127] ; +285.2k [+239,+337] w/o5 +255.9k | 60s: +113c [+100,+129] ; +279.9k [+232,+329] w/o5 +247.6k | 30s: +104c [+91,+118] ; +241.3k [+200,+285] w/o5 +213.2k | 10s: +104c [+92,+118] ; +221.1k [+184,+262] w/o5 +198.4k | 3s: +77c [+67,+89] ; +132.7k [+107,+161] w/o5 +114.4k | 1s: +70c [+60,+81] ; +106.8k [+84,+132] w/o5 +89.3k | 0.001s: +59c [+50,+69] ; +89.7k [+71,+112] w/o5 +74.6k
- E2 by hold, cap +0.02, 5000 USD: 120s: +89c [+79,+99] ; +1650.6k [+1348,+1988] w/o5 +1448.8k | 60s: +85c [+75,+95] ; +1471.0k [+1213,+1767] w/o5 +1276.3k | 30s: +81c [+72,+90] ; +1301.0k [+1066,+1551] w/o5 +1153.4k | 10s: +80c [+71,+90] ; +1123.8k [+915,+1351] w/o5 +992.1k | 3s: +60c [+50,+70] ; +544.5k [+422,+682] w/o5 +447.4k | 1s: +51c [+42,+61] ; +361.1k [+275,+460] w/o5 +285.6k | 0.001s: +48c [+39,+57] ; +265.0k [+198,+343] w/o5 +212.1k
- E2 by hold, cap +0.10, 50 USD: 120s: +119c [+106,+134] ; +34.3k [+29,+40] w/o5 +30.8k | 60s: +126c [+109,+144] ; +36.5k [+30,+43] w/o5 +31.9k | 30s: +116c [+102,+131] ; +33.1k [+28,+39] w/o5 +29.9k | 10s: +111c [+98,+125] ; +31.5k [+26,+37] w/o5 +28.5k | 3s: +97c [+86,+109] ; +27.1k [+23,+32] w/o5 +24.2k | 1s: +86c [+76,+97] ; +23.4k [+19,+28] w/o5 +20.7k | 0.001s: +71c [+62,+80] ; +19.8k [+16,+23] w/o5 +17.6k
- E2 by hold, cap +0.10, 500 USD: 120s: +112c [+100,+126] ; +300.7k [+253,+354] w/o5 +269.1k | 60s: +113c [+99,+128] ; +304.0k [+253,+358] w/o5 +268.0k | 30s: +105c [+93,+119] ; +270.9k [+226,+320] w/o5 +242.0k | 10s: +103c [+91,+117] ; +254.9k [+214,+301] w/o5 +231.3k | 3s: +78c [+69,+89] ; +175.4k [+144,+209] w/o5 +155.7k | 1s: +70c [+61,+80] ; +149.6k [+122,+181] w/o5 +131.1k | 0.001s: +61c [+53,+68] ; +144.8k [+120,+172] w/o5 +127.7k
- E2 by hold, cap +0.10, 5000 USD: 120s: +95c [+86,+106] ; +2109.9k [+1756,+2506] w/o5 +1883.0k | 60s: +90c [+80,+100] ; +1922.1k [+1593,+2277] w/o5 +1686.1k | 30s: +85c [+76,+96] ; +1702.9k [+1407,+2030] w/o5 +1507.7k | 10s: +83c [+74,+94] ; +1515.1k [+1256,+1804] w/o5 +1361.6k | 3s: +61c [+52,+70] ; +833.3k [+657,+1029] w/o5 +708.2k | 1s: +49c [+42,+57] ; +649.3k [+504,+812] w/o5 +532.3k | 0.001s: +45c [+38,+53] ; +666.4k [+516,+833] w/o5 +531.4k

## 1. The market's own first reaction: t0 - tq (seconds)

tq = earliest moment in [t0 - 120 s, t0) from which the best ask of the side of the move stays at least 0.02 above its value at t0 - 120 s up to 1 ms before t0 (or the ask side is empty up to then); none = t0. t0 - tq = 0 means that no quote reaction came before the first print. n = events.

| sample | group | n | share with no reaction (t0 - tq = 0) | median | Q1 | Q3 | share > 1 s | share > 3 s | share > 10 s | share > 60 s |
|---|---|---|---|---|---|---|---|---|---|---|
| out | pooled | 519 | 0.048 | 5.045 | 0.921 | 27.091 | 0.742 | 0.588 | 0.378 | 0.119 |
| out | soccer-top-ml | 113 | 0.018 | 1.296 | 0.299 | 7.717 | 0.593 | 0.398 | 0.239 | 0.035 |
| out | soccer-other-ml | 406 | 0.057 | 5.990 | 1.155 | 33.932 | 0.783 | 0.640 | 0.416 | 0.143 |
| out | phase a: first 45 min | 212 | 0.024 | 5.830 | 1.031 | 27.958 | 0.759 | 0.608 | 0.425 | 0.127 |
| out | phase b: 45-75 min | 77 | 0.065 | 4.129 | 1.039 | 27.329 | 0.753 | 0.558 | 0.338 | 0.130 |
| out | phase c: 75 min and later | 230 | 0.065 | 4.540 | 0.893 | 24.962 | 0.722 | 0.578 | 0.348 | 0.109 |
| out | soccer-top-ml / phase a: first 45 min | 46 | 0.022 | 1.227 | 0.306 | 11.857 | 0.543 | 0.413 | 0.304 | 0.043 |
| out | soccer-top-ml / phase b: 45-75 min | 19 | 0.000 | 1.281 | 0.208 | 4.302 | 0.632 | 0.316 | 0.053 | 0.000 |
| out | soccer-top-ml / phase c: 75 min and later | 48 | 0.021 | 1.958 | 0.331 | 8.760 | 0.625 | 0.417 | 0.250 | 0.042 |
| out | soccer-other-ml / phase a: first 45 min | 166 | 0.024 | 7.544 | 1.397 | 33.807 | 0.819 | 0.663 | 0.458 | 0.151 |
| out | soccer-other-ml / phase b: 45-75 min | 58 | 0.086 | 5.410 | 1.822 | 42.897 | 0.793 | 0.638 | 0.431 | 0.172 |
| out | soccer-other-ml / phase c: 75 min and later | 182 | 0.077 | 5.473 | 1.014 | 31.390 | 0.747 | 0.621 | 0.374 | 0.126 |
| in | pooled | 49 | 0.000 | 0.766 | 0.111 | 3.177 | 0.469 | 0.265 | 0.163 | 0.000 |
| in | soccer-top-ml | 22 | 0.000 | 0.209 | 0.094 | 0.961 | 0.273 | 0.136 | 0.091 | 0.000 |
| in | soccer-other-ml | 27 | 0.000 | 1.479 | 0.182 | 7.138 | 0.630 | 0.370 | 0.222 | 0.000 |
| in | phase a: first 45 min | 22 | 0.000 | 0.912 | 0.149 | 3.980 | 0.500 | 0.318 | 0.182 | 0.000 |
| in | phase b: 45-75 min | 11 | 0.000 | 0.685 | 0.129 | 19.150 | 0.364 | 0.364 | 0.273 | 0.000 |
| in | phase c: 75 min and later | 16 | 0.000 | 0.693 | 0.068 | 1.755 | 0.500 | 0.125 | 0.062 | 0.000 |
| in | soccer-top-ml / phase a: first 45 min | 9 | 0.000 | 0.465 | 0.147 | 1.351 | 0.333 | 0.222 | 0.111 | 0.000 |
| in | soccer-top-ml / phase b: 45-75 min | 5 | 0.000 | 0.149 | 0.141 | 0.685 | 0.200 | 0.200 | 0.200 | 0.000 |
| in | soccer-top-ml / phase c: 75 min and later | 8 | 0.000 | 0.174 | 0.062 | 0.526 | 0.250 | 0.000 | 0.000 | 0.000 |
| in | soccer-other-ml / phase a: first 45 min | 13 | 0.000 | 1.347 | 0.249 | 8.354 | 0.615 | 0.385 | 0.231 | 0.000 |
| in | soccer-other-ml / phase b: 45-75 min | 6 | 0.000 | 3.321 | 0.267 | 25.764 | 0.500 | 0.500 | 0.333 | 0.000 |
| in | soccer-other-ml / phase c: 75 min and later | 8 | 0.000 | 2.030 | 0.789 | 3.457 | 0.750 | 0.250 | 0.125 | 0.000 |

## 2. How much of the prize is left: E0 (knows what happened), cap best ask + 0.02, by lead (negative = before the first print, positive = after; the after-part is the buyer B0 of addendum 1 on the same events)


### prize by exit at t0 + 600 s, out, pooled (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]

| size USD | 120 s before | 60 s before | 30 s before | 10 s before | 3 s before | 1 s before | 0.001 s before | 5 s after | 15 s after | 30 s after | 60 s after | 120 s after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 52.6 c ; +14.6 [+11.2, +18.4] k | 60.8 c ; +16.7 [+12.4, +21.5] k | 52.7 c ; +14.2 [+10.5, +18.6] k | 43.3 c ; +11.1 [+7.9, +14.6] k | 28.8 c ; +6.6 [+4.3, +9.4] k | 13.8 c ; +3.0 [+1.3, +4.9] k | -8.5 c ; -2.0 [-3.1, -0.9] k | -10.4 c ; -2.7 [-3.6, -1.7] k | -10.6 c ; -2.8 [-3.8, -1.8] k | -9.8 c ; -2.6 [-3.6, -1.5] k | -11.0 c ; -2.9 [-4.0, -1.9] k | -11.1 c ; -3.1 [-4.0, -2.0] k |
| 500 | 44.4 c ; +107.8 [+80.0, +139.6] k | 47.4 c ; +113.3 [+82.0, +147.7] k | 39.2 c ; +85.3 [+59.4, +114.3] k | 36.1 c ; +68.3 [+45.0, +94.5] k | 17.9 c ; +22.6 [+10.0, +36.4] k | 8.4 c ; +8.9 [-0.6, +19.3] k | -7.7 c ; -10.3 [-17.0, -2.5] k | -12.9 c ; -19.8 [-26.3, -13.0] k | -12.7 c ; -22.0 [-29.0, -15.2] k | -13.4 c ; -25.6 [-33.4, -18.3] k | -13.1 c ; -28.5 [-37.6, -19.0] k | -12.5 c ; -30.0 [-38.7, -21.0] k |
| 5000 | 22.7 c ; +361.5 [+217.1, +527.9] k | 21.3 c ; +314.4 [+155.3, +486.5] k | 19.7 c ; +254.7 [+145.3, +375.8] k | 16.2 c ; +165.4 [+63.2, +278.8] k | 4.6 c ; +20.3 [-28.1, +73.3] k | 3.1 c ; +9.4 [-17.9, +42.2] k | -10.4 c ; -44.7 [-69.1, -23.1] k | -16.4 c ; -89.4 [-124.3, -53.6] k | -17.3 c ; -115.6 [-158.3, -75.2] k | -17.6 c ; -142.8 [-190.2, -99.4] k | -16.2 c ; -187.3 [-246.6, -131.4] k | -16.5 c ; -281.6 [-351.5, -209.0] k |

### prize by hold, out, pooled (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]

| size USD | 120 s before | 60 s before | 30 s before | 10 s before | 3 s before | 1 s before | 0.001 s before | 5 s after | 15 s after | 30 s after | 60 s after | 120 s after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 60.7 c ; +16.9 [+12.0, +22.0] k | 68.4 c ; +18.8 [+13.0, +25.1] k | 56.3 c ; +15.2 [+10.4, +20.3] k | 50.5 c ; +12.9 [+8.9, +17.3] k | 33.6 c ; +7.7 [+4.7, +11.1] k | 24.4 c ; +5.3 [+2.6, +8.1] k | -3.9 c ; -0.9 [-2.8, +1.2] k | -5.4 c ; -1.4 [-3.3, +0.8] k | -5.1 c ; -1.3 [-3.4, +0.8] k | -3.4 c ; -0.9 [-2.9, +1.3] k | -6.0 c ; -1.6 [-3.6, +0.5] k | -3.8 c ; -1.1 [-3.2, +1.3] k |
| 500 | 59.8 c ; +145.2 [+103.8, +192.0] k | 58.8 c ; +140.7 [+94.3, +188.6] k | 49.0 c ; +106.4 [+68.2, +148.1] k | 49.9 c ; +94.4 [+60.6, +130.4] k | 27.3 c ; +34.4 [+15.2, +55.1] k | 20.4 c ; +21.5 [+7.0, +38.1] k | -3.2 c ; -4.3 [-16.4, +8.4] k | -8.7 c ; -13.3 [-26.9, +0.2] k | -5.5 c ; -9.5 [-24.8, +6.6] k | -3.0 c ; -5.8 [-21.5, +10.5] k | -6.1 c ; -13.3 [-30.3, +4.5] k | -1.9 c ; -4.5 [-23.0, +16.8] k |
| 5000 | 48.3 c ; +771.6 [+532.5, +1035.2] k | 40.0 c ; +589.1 [+347.8, +831.8] k | 38.1 c ; +493.1 [+297.8, +703.1] k | 38.2 c ; +390.7 [+226.0, +566.1] k | 21.5 c ; +95.5 [+14.4, +180.2] k | 15.6 c ; +47.7 [+3.0, +99.8] k | -5.4 c ; -23.4 [-67.9, +17.8] k | -14.4 c ; -78.7 [-140.7, -20.9] k | -11.7 c ; -78.3 [-157.7, +2.9] k | -10.8 c ; -87.7 [-182.2, +10.5] k | -6.5 c ; -74.9 [-176.0, +27.3] k | 1.7 c ; +28.7 [-106.7, +169.5] k |

### prize by exit at t0 + 600 s, out, soccer-top-ml (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]

| size USD | 120 s before | 60 s before | 30 s before | 10 s before | 3 s before | 1 s before | 0.001 s before | 5 s after | 15 s after | 30 s after | 60 s after | 120 s after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 57.0 c ; +3.6 [+1.9, +5.6] k | 53.1 c ; +3.3 [+1.6, +5.3] k | 55.6 c ; +3.4 [+1.8, +5.3] k | 53.8 c ; +3.3 [+1.6, +5.1] k | 45.9 c ; +2.7 [+1.2, +4.3] k | 29.7 c ; +1.5 [+0.5, +2.7] k | 1.7 c ; +0.1 [-0.4, +0.7] k | -6.5 c ; -0.4 [-0.8, -0.0] k | -6.5 c ; -0.4 [-0.9, +0.0] k | -7.0 c ; -0.4 [-0.9, -0.0] k | -6.3 c ; -0.4 [-0.9, +0.0] k | -5.4 c ; -0.3 [-0.8, +0.0] k |
| 500 | 54.1 c ; +32.3 [+15.5, +51.3] k | 49.0 c ; +28.9 [+13.0, +47.6] k | 47.7 c ; +27.3 [+12.7, +43.7] k | 45.9 c ; +24.0 [+11.0, +39.0] k | 35.1 c ; +13.4 [+5.5, +22.5] k | 26.3 c ; +6.9 [+2.2, +12.8] k | 3.3 c ; +1.1 [-2.4, +6.2] k | -11.4 c ; -4.9 [-8.8, -1.8] k | -9.9 c ; -5.0 [-8.5, -1.9] k | -8.5 c ; -4.7 [-9.1, -1.2] k | -6.9 c ; -3.8 [-7.8, -0.4] k | -5.9 c ; -3.6 [-7.5, +0.2] k |
| 5000 | 35.3 c ; +173.5 [+53.2, +321.2] k | 31.3 c ; +152.4 [+41.4, +288.7] k | 26.2 c ; +117.8 [+39.2, +202.1] k | 25.3 c ; +99.3 [+23.8, +182.8] k | 20.0 c ; +29.2 [+1.9, +63.5] k | 25.7 c ; +21.6 [+3.6, +49.5] k | -2.8 c ; -3.1 [-10.4, +5.0] k | -14.4 c ; -26.8 [-49.5, -10.4] k | -13.1 c ; -33.1 [-61.6, -13.5] k | -11.9 c ; -37.0 [-68.2, -14.4] k | -12.2 c ; -43.9 [-76.0, -17.1] k | -11.0 c ; -55.6 [-94.0, -20.5] k |

### prize by hold, out, soccer-top-ml (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]

| size USD | 120 s before | 60 s before | 30 s before | 10 s before | 3 s before | 1 s before | 0.001 s before | 5 s after | 15 s after | 30 s after | 60 s after | 120 s after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 27.4 c ; +1.8 [-0.1, +3.8] k | 19.8 c ; +1.2 [-0.5, +3.2] k | 27.2 c ; +1.7 [-0.2, +3.7] k | 23.8 c ; +1.4 [-0.2, +3.3] k | 24.7 c ; +1.4 [-0.1, +3.1] k | 23.5 c ; +1.2 [-0.2, +2.7] k | -16.7 c ; -0.9 [-1.9, +0.1] k | -22.5 c ; -1.3 [-2.4, -0.4] k | -23.5 c ; -1.5 [-2.5, -0.5] k | -20.2 c ; -1.3 [-2.4, -0.2] k | -23.3 c ; -1.5 [-2.5, -0.5] k | -20.1 c ; -1.3 [-2.4, -0.2] k |
| 500 | 30.4 c ; +18.2 [+0.4, +38.3] k | 19.6 c ; +11.6 [-5.6, +30.2] k | 17.8 c ; +10.2 [-5.5, +26.3] k | 12.7 c ; +6.6 [-7.0, +21.3] k | 17.6 c ; +6.7 [-4.3, +18.6] k | 20.3 c ; +5.4 [-1.8, +13.0] k | -12.6 c ; -4.1 [-11.8, +3.6] k | -27.1 c ; -11.6 [-20.4, -3.7] k | -25.9 c ; -12.9 [-21.9, -5.2] k | -19.1 c ; -10.6 [-19.9, -1.7] k | -24.0 c ; -13.4 [-22.7, -4.8] k | -18.1 c ; -11.0 [-21.0, -1.4] k |
| 5000 | 36.6 c ; +179.8 [+23.9, +355.0] k | 27.0 c ; +131.1 [-21.1, +309.1] k | 13.0 c ; +58.4 [-60.8, +182.9] k | 13.5 c ; +52.9 [-58.7, +170.2] k | 18.8 c ; +27.5 [-20.8, +76.9] k | 26.9 c ; +22.7 [-7.7, +56.0] k | -13.2 c ; -14.2 [-40.3, +8.4] k | -25.7 c ; -48.0 [-93.8, -9.1] k | -28.5 c ; -71.9 [-129.5, -25.8] k | -28.4 c ; -88.0 [-150.6, -32.8] k | -26.1 c ; -93.7 [-161.2, -35.8] k | -15.7 c ; -79.2 [-155.3, -5.9] k |

### prize by exit at t0 + 600 s, out, soccer-other-ml (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]

| size USD | 120 s before | 60 s before | 30 s before | 10 s before | 3 s before | 1 s before | 0.001 s before | 5 s after | 15 s after | 30 s after | 60 s after | 120 s after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 51.3 c ; +11.0 [+8.0, +14.4] k | 63.0 c ; +13.4 [+9.6, +18.1] k | 51.8 c ; +10.8 [+7.4, +14.6] k | 40.1 c ; +7.8 [+5.1, +11.0] k | 23.0 c ; +3.9 [+2.2, +6.2] k | 9.0 c ; +1.5 [+0.2, +3.0] k | -11.4 c ; -2.1 [-3.1, -1.1] k | -11.6 c ; -2.3 [-3.2, -1.4] k | -11.9 c ; -2.4 [-3.2, -1.5] k | -10.6 c ; -2.1 [-3.1, -1.1] k | -12.4 c ; -2.5 [-3.5, -1.6] k | -12.8 c ; -2.7 [-3.6, -1.8] k |
| 500 | 41.3 c ; +75.5 [+52.2, +101.6] k | 46.9 c ; +84.4 [+58.4, +115.4] k | 36.2 c ; +58.0 [+36.7, +82.9] k | 32.4 c ; +44.3 [+25.2, +66.8] k | 10.5 c ; +9.2 [-0.4, +20.6] k | 2.5 c ; +2.0 [-5.7, +11.7] k | -11.2 c ; -11.4 [-17.2, -4.8] k | -13.4 c ; -15.0 [-20.5, -9.2] k | -13.8 c ; -17.1 [-22.9, -11.2] k | -15.4 c ; -20.9 [-27.6, -14.5] k | -15.2 c ; -24.7 [-32.7, -16.3] k | -14.7 c ; -26.4 [-34.1, -18.7] k |
| 5000 | 17.0 c ; +188.0 [+107.3, +277.1] k | 16.4 c ; +162.0 [+68.6, +267.3] k | 16.2 c ; +136.9 [+57.5, +224.3] k | 10.5 c ; +66.1 [-4.6, +143.3] k | -3.0 c ; -9.0 [-49.9, +34.2] k | -5.6 c ; -12.3 [-31.9, +9.3] k | -12.9 c ; -41.6 [-66.1, -18.6] k | -17.4 c ; -62.6 [-93.7, -32.8] k | -19.9 c ; -82.5 [-118.2, -52.3] k | -21.1 c ; -105.8 [-146.8, -71.2] k | -18.0 c ; -143.4 [-194.5, -97.2] k | -18.7 c ; -225.9 [-286.4, -168.0] k |

### prize by hold, out, soccer-other-ml (E0, cap +0.02): result per USD filled | per week USD, thousand [95% interval]

| size USD | 120 s before | 60 s before | 30 s before | 10 s before | 3 s before | 1 s before | 0.001 s before | 5 s after | 15 s after | 30 s after | 60 s after | 120 s after |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 50 | 70.7 c ; +15.1 [+10.5, +20.0] k | 82.6 c ; +17.6 [+12.2, +23.7] k | 64.9 c ; +13.5 [+9.3, +18.3] k | 58.9 c ; +11.5 [+7.7, +15.8] k | 36.7 c ; +6.3 [+3.6, +9.4] k | 24.6 c ; +4.1 [+1.9, +6.6] k | -0.2 c ; -0.0 [-1.8, +1.7] k | -0.3 c ; -0.1 [-1.8, +1.7] k | 0.7 c ; +0.1 [-1.7, +1.9] k | 1.9 c ; +0.4 [-1.4, +2.1] k | -0.7 c ; -0.1 [-1.9, +1.6] k | 1.0 c ; +0.2 [-1.8, +2.3] k |
| 500 | 69.4 c ; +127.1 [+87.3, +169.2] k | 71.7 c ; +129.1 [+87.8, +176.4] k | 60.1 c ; +96.2 [+63.6, +134.2] k | 64.1 c ; +87.8 [+56.9, +122.3] k | 31.5 c ; +27.8 [+11.6, +47.8] k | 20.4 c ; +16.2 [+3.4, +32.9] k | -0.2 c ; -0.2 [-9.8, +10.0] k | -1.6 c ; -1.7 [-12.1, +8.8] k | 2.8 c ; +3.5 [-9.3, +16.9] k | 3.5 c ; +4.8 [-7.8, +17.8] k | 0.1 c ; +0.1 [-14.0, +14.5] k | 3.6 c ; +6.5 [-10.4, +23.5] k |
| 5000 | 53.6 c ; +591.8 [+410.4, +779.1] k | 46.4 c ; +458.0 [+288.6, +630.5] k | 51.4 c ; +434.7 [+286.0, +590.6] k | 53.7 c ; +337.8 [+212.6, +480.0] k | 22.9 c ; +68.0 [-0.2, +144.8] k | 11.3 c ; +25.0 [-10.9, +63.6] k | -2.8 c ; -9.1 [-46.6, +25.6] k | -8.6 c ; -30.8 [-71.9, +8.8] k | -1.5 c ; -6.4 [-62.1, +51.1] k | 0.1 c ; +0.3 [-69.4, +72.7] k | 2.4 c ; +18.8 [-59.2, +95.3] k | 9.0 c ; +107.9 [-6.3, +227.2] k |

(cell = cents per USD filled ; thousand USD per week [interval over matches].)


## 3. Buyers E0 / E1 / E2: capacity, price paid, result, by lead, size and cap (out-of-sample unless marked)

tried = orders sent; filled = orders with at least one share; sent / filled USD = capacity; paid = mean price per share, ask = mean best ask of the bought side at the matched moment, L = mean stable level of the bought side (both weighted by shares); per event = result / tried; per USD = result / USD filled [95% interval over matches]; week = USD per week [interval]; w/o5 = per week without the five best matches, and per USD without them. Results after entry and exit fees.


### out: buyer E0 (exit at t0 + 600 s and hold)

| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L | exit: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD | hold: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pooled | 120 | 50 | +0.02 | 519 | 518 | 25,950 | 24,340 | 0.292 | 0.291 | 0.281 | 24.68 | 0.526 [0.416, 0.646] | 14,624 [11,200, 18,411] | 12,079 | 0.446 | 28.46 | 0.607 [0.439, 0.788] | 16,863 [12,049, 22,049] | 13,596 | 0.498 |
| pooled | 60 | 50 | +0.02 | 519 | 517 | 25,950 | 24,115 | 0.294 | 0.293 | 0.279 | 28.24 | 0.608 [0.467, 0.760] | 16,729 [12,369, 21,491] | 13,246 | 0.495 | 31.80 | 0.684 [0.484, 0.899] | 18,839 [12,989, 25,139] | 14,311 | 0.530 |
| pooled | 30 | 50 | +0.02 | 519 | 517 | 25,950 | 23,619 | 0.307 | 0.305 | 0.285 | 23.96 | 0.527 [0.399, 0.668] | 14,197 [10,482, 18,591] | 11,257 | 0.425 | 25.61 | 0.563 [0.399, 0.748] | 15,172 [10,408, 20,294] | 11,965 | 0.451 |
| pooled | 10 | 50 | +0.02 | 519 | 517 | 25,950 | 22,370 | 0.319 | 0.317 | 0.286 | 18.68 | 0.433 [0.317, 0.563] | 11,068 [7,915, 14,646] | 8,409 | 0.341 | 21.78 | 0.505 [0.350, 0.676] | 12,904 [8,872, 17,283] | 10,168 | 0.406 |
| pooled | 3 | 50 | +0.02 | 519 | 516 | 25,950 | 20,122 | 0.373 | 0.369 | 0.316 | 11.18 | 0.288 [0.192, 0.398] | 6,625 [4,254, 9,360] | 4,623 | 0.210 | 13.03 | 0.336 [0.208, 0.477] | 7,721 [4,741, 11,088] | 5,575 | 0.251 |
| pooled | 1 | 50 | +0.02 | 519 | 515 | 25,950 | 18,899 | 0.465 | 0.461 | 0.362 | 5.04 | 0.138 [0.064, 0.219] | 2,987 [1,335, 4,877] | 1,427 | 0.068 | 8.87 | 0.244 [0.121, 0.367] | 5,257 [2,616, 8,085] | 3,352 | 0.160 |
| pooled | 0.001 | 50 | +0.02 | 519 | 511 | 25,950 | 21,106 | 0.589 | 0.585 | 0.380 | -3.46 | -0.085 [-0.128, -0.038] | -2,048 [-3,118, -884] | -2,775 | -0.118 | -1.57 | -0.039 [-0.116, 0.049] | -929 [-2,770, 1,193] | -1,980 | -0.084 |
| pooled | 120 | 500 | +0.02 | 519 | 518 | 259,500 | 212,639 | 0.303 | 0.299 | 0.293 | 181.98 | 0.444 [0.342, 0.560] | 107,819 [79,952, 139,575] | 86,323 | 0.369 | 245.11 | 0.598 [0.440, 0.783] | 145,219 [103,841, 191,981] | 117,424 | 0.499 |
| pooled | 60 | 500 | +0.02 | 519 | 517 | 259,500 | 209,552 | 0.308 | 0.303 | 0.295 | 191.31 | 0.474 [0.355, 0.599] | 113,347 [82,022, 147,732] | 88,095 | 0.380 | 237.45 | 0.588 [0.406, 0.780] | 140,680 [94,278, 188,570] | 110,633 | 0.476 |
| pooled | 30 | 500 | +0.02 | 519 | 517 | 259,500 | 190,314 | 0.314 | 0.309 | 0.296 | 143.91 | 0.392 [0.277, 0.512] | 85,261 [59,425, 114,333] | 64,743 | 0.311 | 179.59 | 0.490 [0.322, 0.681] | 106,404 [68,177, 148,053] | 79,720 | 0.375 |
| pooled | 10 | 500 | +0.02 | 519 | 517 | 259,500 | 165,664 | 0.323 | 0.318 | 0.296 | 115.29 | 0.361 [0.246, 0.490] | 68,305 [45,037, 94,508] | 50,637 | 0.277 | 159.35 | 0.499 [0.324, 0.691] | 94,411 [60,621, 130,351] | 72,237 | 0.389 |
| pooled | 3 | 500 | +0.02 | 519 | 516 | 259,500 | 110,542 | 0.421 | 0.415 | 0.360 | 38.11 | 0.179 [0.084, 0.286] | 22,580 [9,999, 36,402] | 10,870 | 0.090 | 58.14 | 0.273 [0.119, 0.436] | 34,448 [15,236, 55,143] | 18,593 | 0.155 |
| pooled | 1 | 500 | +0.02 | 519 | 515 | 259,500 | 92,539 | 0.539 | 0.532 | 0.425 | 15.03 | 0.084 [-0.006, 0.182] | 8,903 [-630, 19,293] | -452 | -0.004 | 36.36 | 0.204 [0.067, 0.357] | 21,541 [7,040, 38,057] | 8,797 | 0.088 |
| pooled | 0.001 | 500 | +0.02 | 519 | 511 | 259,500 | 117,888 | 0.650 | 0.641 | 0.444 | -17.45 | -0.077 [-0.125, -0.019] | -10,340 [-17,013, -2,469] | -15,328 | -0.118 | -7.31 | -0.032 [-0.122, 0.064] | -4,330 [-16,377, 8,356] | -12,190 | -0.093 |
| pooled | 120 | 5000 | +0.02 | 519 | 518 | 2,595,000 | 1,398,032 | 0.372 | 0.363 | 0.359 | 610.14 | 0.227 [0.143, 0.316] | 361,487 [217,140, 527,863] | 242,918 | 0.161 | 1,302.34 | 0.483 [0.343, 0.637] | 771,589 [532,464, 1,035,224] | 600,011 | 0.398 |
| pooled | 60 | 5000 | +0.02 | 519 | 517 | 2,595,000 | 1,291,330 | 0.374 | 0.365 | 0.360 | 530.61 | 0.213 [0.110, 0.317] | 314,365 [155,348, 486,469] | 190,584 | 0.137 | 994.35 | 0.400 [0.240, 0.562] | 589,116 [347,825, 831,807] | 426,985 | 0.304 |
| pooled | 30 | 5000 | +0.02 | 519 | 517 | 2,595,000 | 1,134,035 | 0.379 | 0.370 | 0.363 | 429.93 | 0.197 [0.116, 0.287] | 254,718 [145,293, 375,778] | 179,519 | 0.145 | 832.22 | 0.381 [0.233, 0.540] | 493,059 [297,755, 703,123] | 373,840 | 0.304 |
| pooled | 10 | 5000 | +0.02 | 519 | 517 | 2,595,000 | 895,207 | 0.380 | 0.372 | 0.355 | 279.19 | 0.162 [0.061, 0.270] | 165,408 [63,182, 278,776] | 91,477 | 0.093 | 659.44 | 0.382 [0.220, 0.565] | 390,693 [225,951, 566,073] | 292,405 | 0.305 |
| pooled | 3 | 5000 | +0.02 | 519 | 516 | 2,595,000 | 388,198 | 0.470 | 0.460 | 0.407 | 34.19 | 0.046 [-0.065, 0.173] | 20,254 [-28,147, 73,280] | -16,726 | -0.040 | 161.16 | 0.215 [0.031, 0.412] | 95,484 [14,351, 180,210] | 37,230 | 0.087 |
| pooled | 1 | 5000 | +0.02 | 519 | 515 | 2,595,000 | 267,735 | 0.614 | 0.604 | 0.486 | 15.78 | 0.031 [-0.061, 0.141] | 9,352 [-17,946, 42,219] | -16,830 | -0.059 | 80.48 | 0.156 [0.010, 0.325] | 47,680 [2,955, 99,824] | 9,662 | 0.034 |
| pooled | 0.001 | 5000 | +0.02 | 519 | 511 | 2,595,000 | 376,726 | 0.732 | 0.721 | 0.522 | -75.43 | -0.104 [-0.155, -0.054] | -44,692 [-69,055, -23,065] | -57,075 | -0.138 | -39.47 | -0.054 [-0.157, 0.043] | -23,383 [-67,914, 17,839] | -42,891 | -0.104 |
| pooled | 120 | 50 | +0.10 | 519 | 518 | 25,950 | 25,248 | 0.293 | 0.290 | 0.278 | 26.24 | 0.539 [0.429, 0.658] | 15,548 [11,953, 19,526] | 12,952 | 0.462 | 30.22 | 0.621 [0.454, 0.796] | 17,906 [12,903, 23,217] | 14,588 | 0.516 |
| pooled | 60 | 50 | +0.10 | 519 | 517 | 25,950 | 25,335 | 0.296 | 0.292 | 0.278 | 29.04 | 0.595 [0.459, 0.742] | 17,207 [12,875, 22,080] | 13,708 | 0.487 | 33.69 | 0.690 [0.499, 0.900] | 19,960 [14,102, 26,336] | 15,417 | 0.543 |
| pooled | 30 | 50 | +0.10 | 519 | 517 | 25,950 | 24,997 | 0.310 | 0.305 | 0.283 | 24.73 | 0.514 [0.393, 0.646] | 14,653 [10,850, 19,024] | 11,713 | 0.417 | 27.09 | 0.563 [0.405, 0.742] | 16,052 [11,193, 21,358] | 12,845 | 0.457 |
| pooled | 10 | 50 | +0.10 | 519 | 517 | 25,950 | 24,776 | 0.323 | 0.316 | 0.284 | 20.12 | 0.421 [0.312, 0.549] | 11,918 [8,616, 15,794] | 9,183 | 0.333 | 23.59 | 0.494 [0.344, 0.659] | 13,974 [9,599, 18,610] | 11,217 | 0.404 |
| pooled | 3 | 50 | +0.10 | 519 | 516 | 25,950 | 24,004 | 0.370 | 0.358 | 0.304 | 12.66 | 0.274 [0.187, 0.374] | 7,503 [4,934, 10,347] | 5,452 | 0.206 | 15.62 | 0.338 [0.211, 0.476] | 9,253 [5,737, 13,113] | 6,854 | 0.257 |
| pooled | 1 | 50 | +0.10 | 519 | 515 | 25,950 | 22,958 | 0.451 | 0.437 | 0.341 | 5.39 | 0.122 [0.055, 0.197] | 3,194 [1,396, 5,259] | 1,581 | 0.062 | 9.28 | 0.210 [0.096, 0.326] | 5,499 [2,469, 8,736] | 3,347 | 0.131 |
| pooled | 0.001 | 50 | +0.10 | 519 | 511 | 25,950 | 24,355 | 0.571 | 0.560 | 0.357 | -4.20 | -0.090 [-0.136, -0.041] | -2,489 [-3,774, -1,097] | -3,436 | -0.127 | -1.68 | -0.036 [-0.114, 0.050] | -998 [-3,187, 1,334] | -2,191 | -0.081 |
| pooled | 120 | 500 | +0.10 | 519 | 518 | 259,500 | 229,842 | 0.304 | 0.297 | 0.290 | 189.29 | 0.427 [0.326, 0.537] | 112,145 [82,572, 145,542] | 90,145 | 0.355 | 254.61 | 0.575 [0.419, 0.749] | 150,847 [107,562, 198,528] | 121,275 | 0.476 |
| pooled | 60 | 500 | +0.10 | 519 | 517 | 259,500 | 231,729 | 0.311 | 0.303 | 0.291 | 204.55 | 0.458 [0.339, 0.585] | 121,186 [87,788, 158,901] | 92,376 | 0.360 | 260.57 | 0.584 [0.407, 0.774] | 154,378 [105,620, 207,011] | 120,242 | 0.464 |
| pooled | 30 | 500 | +0.10 | 519 | 517 | 259,500 | 218,972 | 0.322 | 0.312 | 0.295 | 158.96 | 0.377 [0.266, 0.498] | 94,181 [64,790, 128,348] | 71,184 | 0.294 | 203.34 | 0.482 [0.326, 0.658] | 120,471 [78,894, 165,480] | 93,102 | 0.382 |
| pooled | 10 | 500 | +0.10 | 519 | 517 | 259,500 | 206,262 | 0.335 | 0.323 | 0.295 | 131.51 | 0.331 [0.223, 0.455] | 77,916 [51,296, 109,474] | 57,104 | 0.248 | 178.55 | 0.449 [0.300, 0.613] | 105,785 [69,126, 145,754] | 83,039 | 0.358 |
| pooled | 3 | 500 | +0.10 | 519 | 516 | 259,500 | 170,707 | 0.429 | 0.406 | 0.348 | 50.87 | 0.155 [0.074, 0.243] | 30,139 [14,421, 48,539] | 16,000 | 0.085 | 70.11 | 0.213 [0.101, 0.342] | 41,540 [19,331, 66,137] | 24,697 | 0.130 |
| pooled | 1 | 500 | +0.10 | 519 | 515 | 259,500 | 159,221 | 0.531 | 0.503 | 0.394 | 10.90 | 0.036 [-0.032, 0.105] | 6,461 [-5,647, 19,308] | -5,053 | -0.029 | 36.99 | 0.121 [0.009, 0.232] | 21,918 [1,571, 42,612] | 7,613 | 0.043 |
| pooled | 0.001 | 500 | +0.10 | 519 | 511 | 259,500 | 203,464 | 0.630 | 0.601 | 0.395 | -49.88 | -0.127 [-0.166, -0.082] | -29,551 [-39,746, -18,631] | -35,455 | -0.157 | -24.05 | -0.061 [-0.135, 0.018] | -14,248 [-32,210, 4,239] | -23,054 | -0.101 |
| pooled | 120 | 5000 | +0.10 | 519 | 518 | 2,595,000 | 1,769,427 | 0.361 | 0.343 | 0.338 | 686.88 | 0.201 [0.122, 0.285] | 406,953 [232,160, 603,622] | 272,100 | 0.141 | 1,676.25 | 0.492 [0.355, 0.643] | 993,121 [697,950, 1,320,129] | 787,028 | 0.405 |
| pooled | 60 | 5000 | +0.10 | 519 | 517 | 2,595,000 | 1,753,681 | 0.370 | 0.350 | 0.342 | 581.09 | 0.172 [0.081, 0.262] | 344,273 [160,265, 550,705] | 197,368 | 0.103 | 1,317.12 | 0.390 [0.244, 0.537] | 780,344 [488,471, 1,093,014] | 582,048 | 0.304 |
| pooled | 30 | 5000 | +0.10 | 519 | 517 | 2,595,000 | 1,565,274 | 0.383 | 0.363 | 0.349 | 425.93 | 0.141 [0.062, 0.222] | 252,349 [108,473, 412,818] | 146,835 | 0.085 | 1,123.25 | 0.372 [0.234, 0.527] | 665,488 [408,590, 953,473] | 501,834 | 0.292 |
| pooled | 10 | 5000 | +0.10 | 519 | 517 | 2,595,000 | 1,336,906 | 0.390 | 0.368 | 0.346 | 308.86 | 0.120 [0.035, 0.209] | 182,986 [53,825, 329,993] | 87,423 | 0.060 | 886.15 | 0.344 [0.207, 0.498] | 525,010 [310,157, 753,859] | 395,076 | 0.271 |
| pooled | 3 | 5000 | +0.10 | 519 | 516 | 2,595,000 | 824,198 | 0.512 | 0.480 | 0.417 | 1.53 | 0.001 [-0.075, 0.088] | 907 [-68,993, 81,867] | -54,967 | -0.061 | 167.15 | 0.105 [-0.019, 0.245] | 99,028 [-16,778, 229,460] | 11,031 | 0.012 |
| pooled | 1 | 5000 | +0.10 | 519 | 515 | 2,595,000 | 768,362 | 0.676 | 0.636 | 0.502 | -90.41 | -0.061 [-0.117, 0.006] | -53,567 [-101,577, 5,061] | -94,640 | -0.110 | 38.43 | 0.026 [-0.064, 0.125] | 22,766 [-57,758, 106,512] | -31,071 | -0.036 |
| pooled | 0.001 | 5000 | +0.10 | 519 | 511 | 2,595,000 | 1,217,107 | 0.734 | 0.688 | 0.478 | -401.45 | -0.171 [-0.207, -0.135] | -237,847 [-298,934, -180,807] | -262,417 | -0.195 | -166.23 | -0.071 [-0.141, 0.000] | -98,486 [-197,719, 295] | -145,301 | -0.109 |
| soccer-top-ml | 120 | 50 | +0.02 | 113 | 113 | 5,650 | 5,610 | 0.287 | 0.287 | 0.282 | 28.29 | 0.570 [0.349, 0.788] | 3,649 [1,945, 5,638] | 1,874 | 0.360 | 13.58 | 0.274 [-0.016, 0.587] | 1,752 [-84, 3,792] | 156 | 0.030 |
| soccer-top-ml | 60 | 50 | +0.02 | 113 | 113 | 5,650 | 5,425 | 0.287 | 0.287 | 0.283 | 25.47 | 0.531 [0.291, 0.766] | 3,286 [1,591, 5,262] | 1,420 | 0.284 | 9.50 | 0.198 [-0.096, 0.503] | 1,226 [-547, 3,156] | -298 | -0.060 |
| soccer-top-ml | 30 | 50 | +0.02 | 113 | 113 | 5,650 | 5,428 | 0.291 | 0.291 | 0.286 | 26.71 | 0.556 [0.334, 0.772] | 3,445 [1,795, 5,329] | 1,752 | 0.347 | 13.06 | 0.272 [-0.027, 0.600] | 1,685 [-162, 3,717] | 120 | 0.024 |
| soccer-top-ml | 10 | 50 | +0.02 | 113 | 113 | 5,650 | 5,319 | 0.303 | 0.302 | 0.292 | 25.32 | 0.538 [0.310, 0.761] | 3,266 [1,624, 5,131] | 1,534 | 0.317 | 11.21 | 0.238 [-0.036, 0.521] | 1,447 [-229, 3,251] | 59 | 0.012 |
| soccer-top-ml | 3 | 50 | +0.02 | 113 | 113 | 5,650 | 5,108 | 0.323 | 0.319 | 0.303 | 20.75 | 0.459 [0.242, 0.657] | 2,676 [1,241, 4,317] | 1,158 | 0.252 | 11.14 | 0.247 [-0.023, 0.520] | 1,438 [-120, 3,107] | 92 | 0.020 |
| soccer-top-ml | 1 | 50 | +0.02 | 113 | 113 | 5,650 | 4,439 | 0.406 | 0.402 | 0.361 | 11.68 | 0.297 [0.115, 0.491] | 1,507 [497, 2,746] | 465 | 0.120 | 9.24 | 0.235 [-0.039, 0.519] | 1,192 [-192, 2,717] | -55 | -0.013 |
| soccer-top-ml | 0.001 | 50 | +0.02 | 113 | 113 | 5,650 | 4,666 | 0.549 | 0.544 | 0.392 | 0.69 | 0.017 [-0.082, 0.122] | 88 [-420, 659] | -308 | -0.069 | -6.89 | -0.167 [-0.330, 0.027] | -888 [-1,892, 130] | -1,374 | -0.303 |
| soccer-top-ml | 120 | 500 | +0.02 | 113 | 113 | 56,500 | 52,363 | 0.287 | 0.285 | 0.281 | 250.58 | 0.541 [0.298, 0.773] | 32,324 [15,520, 51,350] | 15,087 | 0.317 | 140.83 | 0.304 [0.006, 0.627] | 18,166 [355, 38,334] | 2,221 | 0.046 |
| soccer-top-ml | 60 | 500 | +0.02 | 113 | 113 | 56,500 | 51,775 | 0.291 | 0.288 | 0.285 | 224.42 | 0.490 [0.253, 0.723] | 28,949 [12,986, 47,639] | 11,423 | 0.242 | 89.85 | 0.196 [-0.100, 0.511] | 11,590 [-5,628, 30,188] | -2,589 | -0.054 |
| soccer-top-ml | 30 | 500 | +0.02 | 113 | 113 | 56,500 | 50,052 | 0.297 | 0.293 | 0.290 | 211.35 | 0.477 [0.260, 0.682] | 27,264 [12,721, 43,726] | 11,933 | 0.259 | 78.88 | 0.178 [-0.096, 0.468] | 10,176 [-5,459, 26,270] | -3,244 | -0.072 |
| soccer-top-ml | 10 | 500 | +0.02 | 113 | 113 | 56,500 | 45,815 | 0.312 | 0.308 | 0.301 | 185.93 | 0.459 [0.237, 0.673] | 23,984 [11,004, 39,025] | 10,564 | 0.247 | 51.53 | 0.127 [-0.136, 0.409] | 6,647 [-6,956, 21,331] | -4,485 | -0.104 |
| soccer-top-ml | 3 | 500 | +0.02 | 113 | 113 | 56,500 | 33,285 | 0.366 | 0.359 | 0.345 | 103.51 | 0.351 [0.169, 0.545] | 13,352 [5,500, 22,457] | 4,991 | 0.160 | 51.91 | 0.176 [-0.114, 0.476] | 6,696 [-4,315, 18,622] | -3,353 | -0.110 |
| soccer-top-ml | 1 | 500 | +0.02 | 113 | 113 | 56,500 | 23,074 | 0.489 | 0.482 | 0.444 | 53.68 | 0.263 [0.098, 0.464] | 6,924 [2,181, 12,807] | 1,858 | 0.095 | 41.48 | 0.203 [-0.072, 0.489] | 5,351 [-1,830, 12,995] | -1,229 | -0.059 |
| soccer-top-ml | 0.001 | 500 | +0.02 | 113 | 113 | 56,500 | 28,705 | 0.608 | 0.598 | 0.450 | 8.42 | 0.033 [-0.075, 0.192] | 1,086 [-2,406, 6,185] | -1,750 | -0.064 | -31.89 | -0.126 [-0.347, 0.120] | -4,114 [-11,839, 3,587] | -8,426 | -0.316 |
| soccer-top-ml | 120 | 5000 | +0.02 | 113 | 113 | 565,000 | 430,774 | 0.332 | 0.326 | 0.323 | 1,344.79 | 0.353 [0.122, 0.580] | 173,471 [53,225, 321,182] | 54,902 | 0.137 | 1,394.02 | 0.366 [0.052, 0.691] | 179,822 [23,941, 355,014] | 28,883 | 0.074 |
| soccer-top-ml | 60 | 5000 | +0.02 | 113 | 113 | 565,000 | 426,063 | 0.338 | 0.330 | 0.328 | 1,181.39 | 0.313 [0.096, 0.535] | 152,394 [41,372, 288,669] | 39,100 | 0.105 | 1,016.30 | 0.270 [-0.047, 0.630] | 131,098 [-21,132, 309,147] | -10,932 | -0.028 |
| soccer-top-ml | 30 | 5000 | +0.02 | 113 | 113 | 565,000 | 393,300 | 0.349 | 0.342 | 0.339 | 913.22 | 0.262 [0.097, 0.425] | 117,801 [39,221, 202,067] | 44,873 | 0.125 | 452.44 | 0.130 [-0.145, 0.406] | 58,363 [-60,795, 182,881] | -39,886 | -0.107 |
| soccer-top-ml | 10 | 5000 | +0.02 | 113 | 113 | 565,000 | 343,866 | 0.358 | 0.350 | 0.344 | 769.61 | 0.253 [0.065, 0.443] | 99,276 [23,790, 182,815] | 27,798 | 0.087 | 410.09 | 0.135 [-0.155, 0.435] | 52,900 [-58,727, 170,232] | -40,660 | -0.127 |
| soccer-top-ml | 3 | 5000 | +0.02 | 113 | 113 | 565,000 | 127,877 | 0.444 | 0.434 | 0.418 | 226.48 | 0.200 [0.013, 0.437] | 29,215 [1,861, 63,506] | 3,781 | 0.032 | 212.81 | 0.188 [-0.155, 0.529] | 27,452 [-20,849, 76,855] | -13,647 | -0.125 |
| soccer-top-ml | 1 | 5000 | +0.02 | 113 | 113 | 565,000 | 73,865 | 0.570 | 0.562 | 0.524 | 167.81 | 0.257 [0.056, 0.567] | 21,647 [3,566, 49,464] | 2,179 | 0.043 | 175.83 | 0.269 [-0.113, 0.630] | 22,681 [-7,671, 56,005] | -6,125 | -0.120 |
| soccer-top-ml | 0.001 | 5000 | +0.02 | 113 | 113 | 565,000 | 94,225 | 0.730 | 0.717 | 0.549 | -23.75 | -0.028 [-0.090, 0.052] | -3,064 [-10,356, 5,034] | -7,805 | -0.087 | -110.45 | -0.132 [-0.347, 0.094] | -14,248 [-40,260, 8,390] | -23,992 | -0.275 |
| soccer-top-ml | 120 | 50 | +0.10 | 113 | 113 | 5,650 | 5,650 | 0.287 | 0.286 | 0.282 | 28.25 | 0.565 [0.345, 0.783] | 3,644 [1,937, 5,622] | 1,868 | 0.356 | 13.50 | 0.270 [-0.018, 0.581] | 1,742 [-110, 3,771] | 146 | 0.028 |
| soccer-top-ml | 60 | 50 | +0.10 | 113 | 113 | 5,650 | 5,650 | 0.289 | 0.286 | 0.282 | 27.47 | 0.549 [0.321, 0.777] | 3,544 [1,800, 5,548] | 1,678 | 0.320 | 12.18 | 0.244 [-0.038, 0.555] | 1,571 [-214, 3,578] | 29 | 0.006 |
| soccer-top-ml | 30 | 50 | +0.10 | 113 | 113 | 5,650 | 5,576 | 0.293 | 0.291 | 0.286 | 26.90 | 0.545 [0.328, 0.761] | 3,470 [1,797, 5,364] | 1,768 | 0.339 | 13.05 | 0.264 [-0.022, 0.578] | 1,683 [-147, 3,675] | 118 | 0.023 |
| soccer-top-ml | 10 | 50 | +0.10 | 113 | 113 | 5,650 | 5,650 | 0.303 | 0.299 | 0.289 | 25.77 | 0.515 [0.304, 0.722] | 3,325 [1,720, 5,157] | 1,626 | 0.310 | 10.89 | 0.218 [-0.054, 0.509] | 1,405 [-333, 3,310] | -61 | -0.011 |
| soccer-top-ml | 3 | 50 | +0.10 | 113 | 113 | 5,650 | 5,608 | 0.320 | 0.310 | 0.293 | 21.50 | 0.433 [0.239, 0.621] | 2,773 [1,342, 4,409] | 1,270 | 0.244 | 9.38 | 0.189 [-0.075, 0.468] | 1,210 [-440, 3,048] | -167 | -0.032 |
| soccer-top-ml | 1 | 50 | +0.10 | 113 | 113 | 5,650 | 5,422 | 0.397 | 0.383 | 0.337 | 12.00 | 0.250 [0.087, 0.413] | 1,547 [478, 2,836] | 502 | 0.098 | 6.36 | 0.133 [-0.116, 0.407] | 821 [-729, 2,519] | -520 | -0.102 |
| soccer-top-ml | 0.001 | 50 | +0.10 | 113 | 113 | 5,650 | 5,516 | 0.523 | 0.510 | 0.360 | -0.57 | -0.012 [-0.106, 0.075] | -73 [-640, 490] | -442 | -0.084 | -7.58 | -0.155 [-0.312, 0.020] | -978 [-2,070, 103] | -1,533 | -0.273 |
| soccer-top-ml | 120 | 500 | +0.10 | 113 | 113 | 56,500 | 54,886 | 0.291 | 0.288 | 0.284 | 256.15 | 0.527 [0.300, 0.749] | 33,042 [16,401, 52,054] | 16,013 | 0.316 | 131.86 | 0.271 [-0.014, 0.587] | 17,009 [-942, 37,346] | 1,064 | 0.021 |
| soccer-top-ml | 60 | 500 | +0.10 | 113 | 113 | 56,500 | 53,689 | 0.295 | 0.291 | 0.287 | 232.55 | 0.489 [0.259, 0.720] | 29,998 [13,748, 48,558] | 12,472 | 0.253 | 98.62 | 0.208 [-0.082, 0.522] | 12,721 [-4,765, 31,827] | -1,510 | -0.031 |
| soccer-top-ml | 30 | 500 | +0.10 | 113 | 113 | 56,500 | 53,531 | 0.301 | 0.295 | 0.291 | 226.54 | 0.478 [0.266, 0.676] | 29,223 [14,267, 45,867] | 13,600 | 0.274 | 105.64 | 0.223 [-0.055, 0.526] | 13,627 [-3,277, 31,633] | -394 | -0.008 |
| soccer-top-ml | 10 | 500 | +0.10 | 113 | 113 | 56,500 | 50,493 | 0.313 | 0.305 | 0.296 | 194.29 | 0.435 [0.230, 0.631] | 25,062 [11,962, 40,464] | 11,481 | 0.248 | 54.80 | 0.123 [-0.120, 0.380] | 7,069 [-6,799, 21,389] | -4,245 | -0.088 |
| soccer-top-ml | 3 | 500 | +0.10 | 113 | 113 | 56,500 | 46,063 | 0.351 | 0.330 | 0.315 | 137.75 | 0.338 [0.167, 0.503] | 17,769 [7,758, 28,857] | 7,593 | 0.183 | 26.91 | 0.066 [-0.180, 0.331] | 3,472 [-9,068, 16,872] | -6,104 | -0.142 |
| soccer-top-ml | 1 | 500 | +0.10 | 113 | 113 | 56,500 | 40,782 | 0.467 | 0.439 | 0.388 | 65.73 | 0.182 [0.044, 0.325] | 8,479 [1,849, 15,957] | 1,958 | 0.054 | 4.19 | 0.012 [-0.207, 0.255] | 541 [-9,844, 10,740] | -7,288 | -0.183 |
| soccer-top-ml | 0.001 | 500 | +0.10 | 113 | 113 | 56,500 | 48,205 | 0.575 | 0.545 | 0.393 | -5.97 | -0.014 [-0.104, 0.084] | -770 [-5,721, 4,659] | -4,224 | -0.092 | -76.98 | -0.180 [-0.338, 0.000] | -9,930 [-20,044, 6] | -14,506 | -0.295 |
| soccer-top-ml | 120 | 5000 | +0.10 | 113 | 113 | 565,000 | 494,422 | 0.323 | 0.311 | 0.308 | 1,532.95 | 0.350 [0.134, 0.562] | 197,743 [63,664, 349,816] | 69,832 | 0.151 | 1,412.56 | 0.323 [0.031, 0.627] | 182,213 [15,338, 370,904] | 30,774 | 0.067 |
| soccer-top-ml | 60 | 5000 | +0.10 | 113 | 113 | 565,000 | 493,794 | 0.325 | 0.311 | 0.308 | 1,341.40 | 0.307 [0.100, 0.507] | 173,034 [49,397, 321,138] | 50,403 | 0.112 | 882.93 | 0.202 [-0.082, 0.517] | 113,893 [-45,436, 286,708] | -18,456 | -0.041 |
| soccer-top-ml | 30 | 5000 | +0.10 | 113 | 113 | 565,000 | 466,454 | 0.344 | 0.330 | 0.326 | 1,091.23 | 0.264 [0.104, 0.413] | 140,764 [48,667, 242,221] | 51,932 | 0.125 | 557.57 | 0.135 [-0.108, 0.389] | 71,924 [-56,205, 202,486] | -29,186 | -0.068 |
| soccer-top-ml | 10 | 5000 | +0.10 | 113 | 113 | 565,000 | 413,123 | 0.352 | 0.338 | 0.331 | 911.93 | 0.249 [0.074, 0.418] | 117,635 [30,854, 215,097] | 35,630 | 0.097 | 271.68 | 0.074 [-0.172, 0.327] | 35,046 [-80,906, 151,516] | -59,254 | -0.151 |
| soccer-top-ml | 3 | 5000 | +0.10 | 113 | 113 | 565,000 | 252,399 | 0.448 | 0.418 | 0.398 | 336.29 | 0.151 [0.006, 0.326] | 43,380 [1,405, 95,962] | 6,079 | 0.027 | -100.76 | -0.045 [-0.284, 0.235] | -12,997 [-87,629, 62,413] | -59,435 | -0.251 |
| soccer-top-ml | 1 | 5000 | +0.10 | 113 | 113 | 565,000 | 220,000 | 0.628 | 0.588 | 0.521 | 178.13 | 0.091 [-0.048, 0.292] | 22,977 [-11,865, 72,025] | -7,418 | -0.039 | -109.78 | -0.056 [-0.288, 0.233] | -14,161 [-74,728, 51,632] | -54,429 | -0.261 |
| soccer-top-ml | 0.001 | 5000 | +0.10 | 113 | 113 | 565,000 | 327,370 | 0.703 | 0.657 | 0.489 | -217.27 | -0.075 [-0.130, -0.014] | -28,026 [-52,353, -4,514] | -39,056 | -0.119 | -537.07 | -0.185 [-0.321, -0.033] | -69,279 [-132,168, -10,414] | -89,802 | -0.282 |
| soccer-other-ml | 120 | 50 | +0.02 | 406 | 405 | 20,300 | 18,730 | 0.294 | 0.292 | 0.280 | 23.68 | 0.513 [0.384, 0.652] | 10,975 [8,035, 14,415] | 8,536 | 0.408 | 32.61 | 0.707 [0.508, 0.914] | 15,112 [10,479, 20,021] | 11,844 | 0.567 |
| soccer-other-ml | 60 | 50 | +0.02 | 406 | 404 | 20,300 | 18,690 | 0.297 | 0.294 | 0.278 | 29.00 | 0.630 [0.460, 0.814] | 13,443 [9,613, 18,060] | 9,984 | 0.479 | 38.00 | 0.826 [0.591, 1.085] | 17,613 [12,178, 23,721] | 13,085 | 0.628 |
| soccer-other-ml | 30 | 50 | +0.02 | 406 | 404 | 20,300 | 18,191 | 0.312 | 0.309 | 0.285 | 23.20 | 0.518 [0.363, 0.683] | 10,752 [7,387, 14,611] | 7,812 | 0.385 | 29.10 | 0.649 [0.457, 0.860] | 13,487 [9,344, 18,326] | 10,280 | 0.506 |
| soccer-other-ml | 10 | 50 | +0.02 | 406 | 404 | 20,300 | 17,051 | 0.324 | 0.322 | 0.285 | 16.83 | 0.401 [0.267, 0.544] | 7,801 [5,106, 11,038] | 5,306 | 0.282 | 24.72 | 0.589 [0.405, 0.782] | 11,457 [7,651, 15,775] | 8,721 | 0.460 |
| soccer-other-ml | 3 | 50 | +0.02 | 406 | 403 | 20,300 | 15,015 | 0.394 | 0.390 | 0.321 | 8.52 | 0.230 [0.128, 0.347] | 3,949 [2,153, 6,157] | 2,176 | 0.131 | 13.56 | 0.367 [0.217, 0.530] | 6,284 [3,647, 9,365] | 4,258 | 0.255 |
| soccer-other-ml | 1 | 50 | +0.02 | 406 | 402 | 20,300 | 14,461 | 0.487 | 0.483 | 0.363 | 3.19 | 0.090 [0.011, 0.177] | 1,480 [174, 3,022] | 170 | 0.011 | 8.77 | 0.246 [0.117, 0.390] | 4,066 [1,931, 6,574] | 2,318 | 0.145 |
| soccer-other-ml | 0.001 | 50 | +0.02 | 406 | 398 | 20,300 | 16,440 | 0.602 | 0.598 | 0.376 | -4.61 | -0.114 [-0.161, -0.060] | -2,137 [-3,092, -1,092] | -2,695 | -0.147 | -0.09 | -0.002 [-0.092, 0.089] | -41 [-1,754, 1,698] | -1,043 | -0.057 |
| soccer-other-ml | 120 | 500 | +0.02 | 406 | 405 | 203,000 | 160,276 | 0.309 | 0.304 | 0.298 | 162.89 | 0.413 [0.292, 0.534] | 75,496 [52,213, 101,586] | 57,236 | 0.321 | 274.13 | 0.694 [0.496, 0.892] | 127,053 [87,262, 169,219] | 99,736 | 0.558 |
| soccer-other-ml | 60 | 500 | +0.02 | 406 | 404 | 203,000 | 157,778 | 0.314 | 0.309 | 0.298 | 182.10 | 0.469 [0.329, 0.624] | 84,398 [58,393, 115,375] | 61,028 | 0.348 | 278.53 | 0.717 [0.504, 0.948] | 129,091 [87,831, 176,417] | 99,598 | 0.567 |
| soccer-other-ml | 30 | 500 | +0.02 | 406 | 404 | 203,000 | 140,262 | 0.320 | 0.315 | 0.299 | 125.14 | 0.362 [0.234, 0.507] | 57,997 [36,728, 82,881] | 40,246 | 0.259 | 207.63 | 0.601 [0.408, 0.813] | 96,228 [63,592, 134,156] | 69,544 | 0.447 |
| soccer-other-ml | 10 | 500 | +0.02 | 406 | 404 | 203,000 | 119,849 | 0.328 | 0.323 | 0.294 | 95.63 | 0.324 [0.186, 0.471] | 44,321 [25,151, 66,830] | 27,612 | 0.209 | 189.36 | 0.641 [0.428, 0.856] | 87,764 [56,897, 122,343] | 65,589 | 0.491 |
| soccer-other-ml | 3 | 500 | +0.02 | 406 | 403 | 203,000 | 77,257 | 0.450 | 0.445 | 0.368 | 19.91 | 0.105 [-0.005, 0.236] | 9,228 [-428, 20,598] | -69 | -0.001 | 59.88 | 0.315 [0.133, 0.529] | 27,752 [11,559, 47,780] | 12,845 | 0.152 |
| soccer-other-ml | 1 | 500 | +0.02 | 406 | 402 | 203,000 | 69,465 | 0.558 | 0.551 | 0.418 | 4.27 | 0.025 [-0.072, 0.152] | 1,980 [-5,682, 11,668] | -5,601 | -0.073 | 34.93 | 0.204 [0.044, 0.403] | 16,190 [3,448, 32,936] | 4,873 | 0.065 |
| soccer-other-ml | 0.001 | 500 | +0.02 | 406 | 398 | 203,000 | 89,183 | 0.664 | 0.656 | 0.442 | -24.65 | -0.112 [-0.162, -0.049] | -11,427 [-17,214, -4,798] | -14,510 | -0.147 | -0.47 | -0.002 [-0.095, 0.101] | -216 [-9,785, 9,958] | -6,344 | -0.064 |
| soccer-other-ml | 120 | 5000 | +0.02 | 406 | 405 | 2,030,000 | 967,257 | 0.393 | 0.383 | 0.378 | 405.67 | 0.170 [0.100, 0.245] | 188,016 [107,311, 277,123] | 140,795 | 0.133 | 1,276.82 | 0.536 [0.386, 0.686] | 591,767 [410,358, 779,111] | 469,837 | 0.446 |
| soccer-other-ml | 60 | 5000 | +0.02 | 406 | 404 | 2,030,000 | 865,267 | 0.395 | 0.385 | 0.378 | 349.47 | 0.164 [0.072, 0.268] | 161,971 [68,557, 267,299] | 97,699 | 0.102 | 988.24 | 0.464 [0.305, 0.622] | 458,018 [288,650, 630,493] | 339,822 | 0.363 |
| soccer-other-ml | 30 | 5000 | +0.02 | 406 | 404 | 2,030,000 | 740,735 | 0.397 | 0.387 | 0.377 | 295.42 | 0.162 [0.070, 0.262] | 136,917 [57,478, 224,350] | 83,564 | 0.102 | 937.92 | 0.514 [0.354, 0.680] | 434,696 [286,028, 590,631] | 339,600 | 0.413 |
| soccer-other-ml | 10 | 5000 | +0.02 | 406 | 404 | 2,030,000 | 551,340 | 0.396 | 0.386 | 0.362 | 142.69 | 0.105 [-0.008, 0.229] | 66,132 [-4,564, 143,261] | 16,054 | 0.026 | 728.84 | 0.537 [0.348, 0.737] | 337,793 [212,566, 480,016] | 257,946 | 0.427 |
| soccer-other-ml | 3 | 5000 | +0.02 | 406 | 403 | 2,030,000 | 260,320 | 0.484 | 0.474 | 0.401 | -19.33 | -0.030 [-0.160, 0.119] | -8,961 [-49,933, 34,188] | -34,701 | -0.123 | 146.79 | 0.229 [-0.001, 0.487] | 68,033 [-204, 144,769] | 13,751 | 0.049 |
| soccer-other-ml | 1 | 5000 | +0.02 | 406 | 402 | 2,030,000 | 193,870 | 0.632 | 0.622 | 0.469 | -26.53 | -0.056 [-0.135, 0.046] | -12,295 [-31,851, 9,268] | -25,356 | -0.118 | 53.94 | 0.113 [-0.048, 0.305] | 24,999 [-10,944, 63,611] | -170 | -0.001 |
| soccer-other-ml | 0.001 | 5000 | +0.02 | 406 | 398 | 2,030,000 | 282,502 | 0.733 | 0.722 | 0.513 | -89.82 | -0.129 [-0.197, -0.063] | -41,628 [-66,092, -18,578] | -50,677 | -0.164 | -19.71 | -0.028 [-0.140, 0.081] | -9,135 [-46,576, 25,629] | -27,465 | -0.089 |
| soccer-other-ml | 120 | 50 | +0.10 | 406 | 405 | 20,300 | 19,598 | 0.294 | 0.291 | 0.277 | 25.68 | 0.532 [0.402, 0.672] | 11,904 [8,906, 15,437] | 9,414 | 0.431 | 34.88 | 0.723 [0.524, 0.924] | 16,164 [11,419, 21,277] | 12,847 | 0.588 |
| soccer-other-ml | 60 | 50 | +0.10 | 406 | 404 | 20,300 | 19,685 | 0.299 | 0.294 | 0.277 | 29.48 | 0.608 [0.447, 0.788] | 13,662 [9,856, 18,371] | 10,188 | 0.464 | 39.68 | 0.818 [0.588, 1.070] | 18,389 [12,894, 24,541] | 13,846 | 0.631 |
| soccer-other-ml | 30 | 50 | +0.10 | 406 | 404 | 20,300 | 19,421 | 0.315 | 0.309 | 0.282 | 24.13 | 0.504 [0.359, 0.663] | 11,183 [7,796, 15,053] | 8,243 | 0.380 | 31.00 | 0.648 [0.463, 0.846] | 14,368 [10,060, 19,315] | 11,162 | 0.514 |
| soccer-other-ml | 10 | 50 | +0.10 | 406 | 404 | 20,300 | 19,126 | 0.329 | 0.321 | 0.282 | 18.54 | 0.394 [0.260, 0.538] | 8,594 [5,578, 12,105] | 5,947 | 0.279 | 27.12 | 0.576 [0.403, 0.758] | 12,569 [8,523, 17,238] | 9,812 | 0.460 |
| soccer-other-ml | 3 | 50 | +0.10 | 406 | 403 | 20,300 | 18,396 | 0.389 | 0.375 | 0.308 | 10.20 | 0.225 [0.130, 0.333] | 4,729 [2,665, 7,132] | 2,868 | 0.140 | 17.35 | 0.383 [0.237, 0.538] | 8,044 [4,896, 11,646] | 5,715 | 0.279 |
| soccer-other-ml | 1 | 50 | +0.10 | 406 | 402 | 20,300 | 17,536 | 0.471 | 0.456 | 0.342 | 3.55 | 0.082 [0.008, 0.163] | 1,647 [168, 3,338] | 304 | 0.016 | 10.09 | 0.234 [0.114, 0.369] | 4,678 [2,232, 7,557] | 2,657 | 0.136 |
| soccer-other-ml | 0.001 | 50 | +0.10 | 406 | 398 | 20,300 | 18,839 | 0.586 | 0.576 | 0.356 | -5.21 | -0.112 [-0.167, -0.054] | -2,416 [-3,629, -1,139] | -3,259 | -0.156 | -0.04 | -0.001 [-0.092, 0.091] | -20 [-1,969, 2,016] | -1,213 | -0.058 |
| soccer-other-ml | 120 | 500 | +0.10 | 406 | 405 | 203,000 | 174,956 | 0.308 | 0.300 | 0.292 | 170.68 | 0.396 [0.285, 0.515] | 79,103 [55,731, 105,801] | 60,320 | 0.310 | 288.77 | 0.670 [0.477, 0.873] | 133,838 [92,057, 179,019] | 104,744 | 0.537 |
| soccer-other-ml | 60 | 500 | +0.10 | 406 | 404 | 203,000 | 178,041 | 0.316 | 0.307 | 0.293 | 196.75 | 0.449 [0.313, 0.605] | 91,188 [61,759, 126,342] | 64,261 | 0.325 | 305.65 | 0.697 [0.493, 0.914] | 141,657 [97,791, 192,278] | 107,520 | 0.544 |
| soccer-other-ml | 30 | 500 | +0.10 | 406 | 404 | 203,000 | 165,441 | 0.330 | 0.319 | 0.296 | 140.16 | 0.344 [0.214, 0.485] | 64,958 [39,811, 93,870] | 43,676 | 0.237 | 230.53 | 0.566 [0.388, 0.758] | 106,844 [70,558, 147,689] | 79,667 | 0.432 |
| soccer-other-ml | 10 | 500 | +0.10 | 406 | 404 | 203,000 | 155,770 | 0.343 | 0.329 | 0.294 | 114.04 | 0.297 [0.163, 0.439] | 52,853 [28,751, 79,728] | 32,352 | 0.187 | 212.99 | 0.555 [0.374, 0.747] | 98,715 [63,925, 138,155] | 75,970 | 0.436 |
| soccer-other-ml | 3 | 500 | +0.10 | 406 | 403 | 203,000 | 124,644 | 0.467 | 0.443 | 0.364 | 26.69 | 0.087 [-0.004, 0.189] | 12,370 [-479, 27,192] | -381 | -0.003 | 82.14 | 0.268 [0.131, 0.425] | 38,069 [17,739, 61,576] | 21,226 | 0.154 |
| soccer-other-ml | 1 | 500 | +0.10 | 406 | 402 | 203,000 | 118,439 | 0.558 | 0.530 | 0.396 | -4.36 | -0.015 [-0.090, 0.076] | -2,019 [-12,158, 10,230] | -11,941 | -0.091 | 46.12 | 0.158 [0.038, 0.300] | 21,377 [4,885, 41,595] | 7,508 | 0.057 |
| soccer-other-ml | 0.001 | 500 | +0.10 | 406 | 398 | 203,000 | 155,259 | 0.650 | 0.621 | 0.396 | -62.10 | -0.162 [-0.207, -0.114] | -28,781 [-37,997, -19,723] | -33,032 | -0.191 | -9.32 | -0.024 [-0.110, 0.061] | -4,318 [-19,457, 11,023] | -12,542 | -0.073 |
| soccer-other-ml | 120 | 5000 | +0.10 | 406 | 405 | 2,030,000 | 1,275,004 | 0.378 | 0.357 | 0.351 | 451.40 | 0.144 [0.066, 0.223] | 209,210 [92,044, 330,259] | 131,793 | 0.094 | 1,749.65 | 0.557 [0.400, 0.716] | 810,908 [557,906, 1,075,284] | 639,343 | 0.456 |
| soccer-other-ml | 60 | 5000 | +0.10 | 406 | 404 | 2,030,000 | 1,259,887 | 0.391 | 0.368 | 0.358 | 369.47 | 0.119 [0.028, 0.217] | 171,239 [40,757, 319,251] | 70,280 | 0.050 | 1,437.96 | 0.463 [0.304, 0.621] | 666,451 [420,041, 923,848] | 495,597 | 0.361 |
| soccer-other-ml | 30 | 5000 | +0.10 | 406 | 404 | 2,030,000 | 1,098,820 | 0.402 | 0.379 | 0.360 | 240.76 | 0.089 [-0.004, 0.186] | 111,585 [-4,828, 235,285] | 27,044 | 0.022 | 1,280.70 | 0.473 [0.315, 0.647] | 593,563 [373,040, 836,848] | 436,074 | 0.360 |
| soccer-other-ml | 10 | 5000 | +0.10 | 406 | 404 | 2,030,000 | 923,783 | 0.410 | 0.384 | 0.353 | 141.00 | 0.062 [-0.034, 0.167] | 65,351 [-36,203, 176,599] | -11,345 | -0.011 | 1,057.17 | 0.465 [0.296, 0.647] | 489,965 [302,359, 695,501] | 370,384 | 0.362 |
| soccer-other-ml | 3 | 5000 | +0.10 | 406 | 403 | 2,030,000 | 571,798 | 0.546 | 0.514 | 0.428 | -91.64 | -0.065 [-0.148, 0.034] | -42,473 [-99,155, 20,942] | -81,811 | -0.129 | 241.71 | 0.172 [0.016, 0.333] | 112,026 [10,071, 225,666] | 29,824 | 0.048 |
| soccer-other-ml | 1 | 5000 | +0.10 | 406 | 402 | 2,030,000 | 548,362 | 0.697 | 0.657 | 0.493 | -165.16 | -0.122 [-0.170, -0.067] | -76,544 [-113,754, -38,540] | -96,639 | -0.156 | 79.67 | 0.059 [-0.029, 0.153] | 36,926 [-19,073, 93,255] | -569 | -0.001 |
| soccer-other-ml | 0.001 | 5000 | +0.10 | 406 | 398 | 2,030,000 | 889,737 | 0.746 | 0.701 | 0.474 | -452.72 | -0.207 [-0.249, -0.163] | -209,821 [-266,174, -154,288] | -228,011 | -0.231 | -63.02 | -0.029 [-0.106, 0.046] | -29,207 [-107,594, 46,969] | -75,505 | -0.077 |

### out: buyer E1 (exit at t0 + 600 s and hold)

| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L | exit: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD | hold: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pooled | 120 | 50 | +0.02 | 322 | 322 | 16,100 | 15,238 | 0.309 | 0.308 | 0.299 | 38.22 | 0.808 [0.704, 0.923] | 14,050 [11,357, 17,088] | 12,137 | 0.739 | 42.14 | 0.890 [0.678, 1.122] | 15,490 [11,392, 19,859] | 12,431 | 0.741 |
| pooled | 60 | 50 | +0.02 | 322 | 322 | 16,100 | 15,016 | 0.315 | 0.313 | 0.300 | 38.40 | 0.823 [0.704, 0.953] | 14,114 [11,238, 17,336] | 12,022 | 0.738 | 41.43 | 0.888 [0.658, 1.141] | 15,228 [10,971, 20,089] | 11,564 | 0.698 |
| pooled | 30 | 50 | +0.02 | 322 | 322 | 16,100 | 14,814 | 0.330 | 0.329 | 0.307 | 34.26 | 0.745 [0.631, 0.866] | 12,593 [9,919, 15,558] | 10,597 | 0.662 | 35.06 | 0.762 [0.562, 0.976] | 12,886 [9,235, 16,957] | 10,157 | 0.626 |
| pooled | 10 | 50 | +0.02 | 322 | 322 | 16,100 | 13,974 | 0.340 | 0.338 | 0.305 | 29.77 | 0.686 [0.569, 0.818] | 10,943 [8,423, 13,791] | 9,044 | 0.597 | 31.85 | 0.734 [0.539, 0.943] | 11,707 [8,401, 15,387] | 9,367 | 0.607 |
| pooled | 3 | 50 | +0.02 | 322 | 321 | 16,100 | 12,722 | 0.393 | 0.389 | 0.333 | 20.12 | 0.509 [0.410, 0.616] | 7,396 [5,504, 9,429] | 5,745 | 0.422 | 21.46 | 0.543 [0.380, 0.720] | 7,889 [5,370, 10,661] | 5,936 | 0.425 |
| pooled | 1 | 50 | +0.02 | 322 | 321 | 16,100 | 12,345 | 0.477 | 0.473 | 0.376 | 12.90 | 0.337 [0.249, 0.440] | 4,743 [3,286, 6,400] | 3,262 | 0.243 | 17.95 | 0.468 [0.311, 0.636] | 6,596 [4,285, 9,228] | 4,615 | 0.341 |
| pooled | 0.001 | 50 | +0.02 | 322 | 320 | 16,100 | 13,572 | 0.598 | 0.594 | 0.390 | 2.61 | 0.062 [0.029, 0.101] | 961 [440, 1,610] | 501 | 0.034 | 4.36 | 0.103 [0.004, 0.211] | 1,602 [66, 3,214] | 643 | 0.043 |
| pooled | 120 | 500 | +0.02 | 322 | 322 | 161,000 | 136,157 | 0.314 | 0.310 | 0.305 | 309.12 | 0.731 [0.629, 0.844] | 113,624 [90,178, 140,833] | 96,117 | 0.660 | 381.06 | 0.901 [0.682, 1.138] | 140,069 [103,011, 180,302] | 113,597 | 0.761 |
| pooled | 60 | 500 | +0.02 | 322 | 322 | 161,000 | 131,214 | 0.317 | 0.313 | 0.305 | 312.18 | 0.766 [0.650, 0.892] | 114,752 [90,764, 142,965] | 95,716 | 0.679 | 348.36 | 0.855 [0.624, 1.102] | 128,051 [90,604, 167,881] | 99,251 | 0.688 |
| pooled | 30 | 500 | +0.02 | 322 | 322 | 161,000 | 119,902 | 0.332 | 0.328 | 0.313 | 248.79 | 0.668 [0.557, 0.782] | 91,448 [70,003, 114,896] | 74,290 | 0.580 | 281.03 | 0.755 [0.534, 0.996] | 103,302 [70,771, 139,622] | 77,874 | 0.598 |
| pooled | 10 | 500 | +0.02 | 322 | 322 | 161,000 | 103,950 | 0.334 | 0.330 | 0.304 | 210.16 | 0.651 [0.519, 0.795] | 77,249 [56,746, 99,786] | 61,295 | 0.539 | 249.75 | 0.774 [0.546, 1.024] | 91,804 [63,211, 123,576] | 70,019 | 0.605 |
| pooled | 3 | 500 | +0.02 | 322 | 321 | 161,000 | 70,585 | 0.420 | 0.414 | 0.356 | 84.85 | 0.387 [0.282, 0.504] | 31,188 [20,851, 43,228] | 20,238 | 0.273 | 106.53 | 0.486 [0.288, 0.703] | 39,159 [22,233, 58,318] | 23,097 | 0.308 |
| pooled | 1 | 500 | +0.02 | 322 | 321 | 161,000 | 64,056 | 0.532 | 0.525 | 0.419 | 43.06 | 0.216 [0.127, 0.330] | 15,830 [8,633, 24,785] | 8,098 | 0.121 | 73.89 | 0.371 [0.196, 0.582] | 27,161 [13,799, 43,762] | 14,578 | 0.212 |
| pooled | 0.001 | 500 | +0.02 | 322 | 320 | 161,000 | 78,918 | 0.638 | 0.630 | 0.434 | 7.81 | 0.032 [-0.010, 0.088] | 2,872 [-851, 8,044] | -633 | -0.007 | 19.83 | 0.081 [-0.024, 0.196] | 7,289 [-2,203, 17,512] | 570 | 0.007 |
| pooled | 120 | 5000 | +0.02 | 322 | 322 | 1,610,000 | 929,241 | 0.377 | 0.368 | 0.363 | 1,389.57 | 0.482 [0.386, 0.587] | 510,778 [370,656, 676,721] | 391,335 | 0.401 | 2,211.01 | 0.766 [0.579, 0.956] | 812,720 [590,206, 1,063,770] | 635,782 | 0.639 |
| pooled | 60 | 5000 | +0.02 | 322 | 322 | 1,610,000 | 825,101 | 0.377 | 0.369 | 0.363 | 1,296.49 | 0.506 [0.399, 0.624] | 476,562 [341,368, 636,382] | 352,903 | 0.407 | 1,702.33 | 0.664 [0.467, 0.865] | 625,743 [418,249, 843,964] | 464,222 | 0.529 |
| pooled | 30 | 5000 | +0.02 | 322 | 322 | 1,610,000 | 723,394 | 0.390 | 0.381 | 0.373 | 1,004.38 | 0.447 [0.365, 0.533] | 369,189 [273,520, 472,257] | 294,451 | 0.397 | 1,458.22 | 0.649 [0.467, 0.855] | 536,013 [368,892, 709,321] | 428,395 | 0.541 |
| pooled | 10 | 5000 | +0.02 | 322 | 322 | 1,610,000 | 572,103 | 0.395 | 0.386 | 0.364 | 767.29 | 0.432 [0.335, 0.538] | 282,040 [198,816, 373,320] | 212,862 | 0.363 | 1,154.91 | 0.650 [0.455, 0.877] | 424,521 [293,013, 570,883] | 336,837 | 0.544 |
| pooled | 3 | 5000 | +0.02 | 322 | 321 | 1,610,000 | 246,710 | 0.478 | 0.468 | 0.401 | 185.86 | 0.243 [0.149, 0.361] | 68,319 [37,970, 103,704] | 39,948 | 0.156 | 313.12 | 0.409 [0.199, 0.649] | 115,095 [52,470, 185,445] | 59,952 | 0.224 |
| pooled | 1 | 5000 | +0.02 | 322 | 321 | 1,610,000 | 204,700 | 0.611 | 0.601 | 0.476 | 56.51 | 0.089 [0.012, 0.180] | 20,772 [2,535, 42,088] | 3,150 | 0.015 | 142.92 | 0.225 [0.058, 0.415] | 52,535 [13,270, 96,529] | 21,252 | 0.101 |
| pooled | 0.001 | 5000 | +0.02 | 322 | 320 | 1,610,000 | 268,246 | 0.713 | 0.701 | 0.501 | -13.13 | -0.016 [-0.060, 0.035] | -4,828 [-18,906, 10,459] | -15,299 | -0.053 | 23.16 | 0.028 [-0.091, 0.151] | 8,511 [-28,197, 44,258] | -11,044 | -0.038 |
| pooled | 120 | 50 | +0.10 | 322 | 322 | 16,100 | 15,641 | 0.309 | 0.307 | 0.297 | 39.45 | 0.812 [0.707, 0.925] | 14,502 [11,748, 17,580] | 12,588 | 0.746 | 43.58 | 0.897 [0.688, 1.133] | 16,017 [11,783, 20,489] | 12,959 | 0.752 |
| pooled | 60 | 50 | +0.10 | 322 | 322 | 16,100 | 15,850 | 0.317 | 0.313 | 0.298 | 39.29 | 0.798 [0.684, 0.920] | 14,444 [11,567, 17,733] | 12,352 | 0.717 | 44.03 | 0.895 [0.670, 1.140] | 16,185 [11,798, 21,200] | 12,521 | 0.715 |
| pooled | 30 | 50 | +0.10 | 322 | 322 | 16,100 | 15,677 | 0.333 | 0.328 | 0.304 | 35.05 | 0.720 [0.612, 0.836] | 12,885 [10,224, 15,873] | 10,890 | 0.641 | 36.76 | 0.755 [0.561, 0.955] | 13,513 [9,782, 17,614] | 10,785 | 0.627 |
| pooled | 10 | 50 | +0.10 | 322 | 322 | 16,100 | 15,508 | 0.346 | 0.339 | 0.303 | 31.31 | 0.650 [0.542, 0.774] | 11,510 [8,915, 14,398] | 9,611 | 0.569 | 34.08 | 0.708 [0.520, 0.909] | 12,528 [9,014, 16,418] | 10,125 | 0.591 |
| pooled | 3 | 50 | +0.10 | 322 | 321 | 16,100 | 15,193 | 0.390 | 0.377 | 0.321 | 23.63 | 0.501 [0.411, 0.599] | 8,687 [6,665, 10,899] | 7,036 | 0.428 | 26.54 | 0.562 [0.396, 0.733] | 9,754 [6,760, 13,026] | 7,548 | 0.452 |
| pooled | 1 | 50 | +0.10 | 322 | 321 | 16,100 | 14,688 | 0.461 | 0.448 | 0.352 | 14.98 | 0.328 [0.250, 0.419] | 5,506 [3,951, 7,284] | 4,019 | 0.250 | 19.45 | 0.426 [0.275, 0.591] | 7,150 [4,504, 10,044] | 4,961 | 0.307 |
| pooled | 0.001 | 50 | +0.10 | 322 | 320 | 16,100 | 15,379 | 0.580 | 0.570 | 0.367 | 2.87 | 0.060 [0.029, 0.098] | 1,054 [478, 1,754] | 536 | 0.032 | 5.34 | 0.112 [0.012, 0.217] | 1,962 [221, 3,739] | 902 | 0.053 |
| pooled | 120 | 500 | +0.10 | 322 | 322 | 161,000 | 145,906 | 0.318 | 0.312 | 0.305 | 320.01 | 0.706 [0.607, 0.815] | 117,628 [93,706, 145,144] | 100,121 | 0.638 | 389.75 | 0.860 [0.650, 1.085] | 143,265 [105,230, 184,641] | 115,016 | 0.718 |
| pooled | 60 | 500 | +0.10 | 322 | 322 | 161,000 | 147,166 | 0.326 | 0.319 | 0.306 | 325.75 | 0.713 [0.604, 0.833] | 119,741 [94,911, 148,919] | 100,677 | 0.634 | 373.01 | 0.816 [0.606, 1.042] | 137,111 [98,703, 179,293] | 107,884 | 0.664 |
| pooled | 30 | 500 | +0.10 | 322 | 322 | 161,000 | 139,315 | 0.344 | 0.335 | 0.313 | 261.32 | 0.604 [0.500, 0.714] | 96,055 [74,249, 120,317] | 78,608 | 0.524 | 303.25 | 0.701 [0.498, 0.912] | 111,468 [76,935, 148,546] | 85,617 | 0.563 |
| pooled | 10 | 500 | +0.10 | 322 | 322 | 161,000 | 129,310 | 0.356 | 0.344 | 0.311 | 228.25 | 0.568 [0.451, 0.693] | 83,900 [62,433, 108,129] | 67,756 | 0.476 | 269.99 | 0.672 [0.479, 0.885] | 99,241 [68,402, 132,812] | 77,439 | 0.535 |
| pooled | 3 | 500 | +0.10 | 322 | 321 | 161,000 | 109,347 | 0.436 | 0.413 | 0.351 | 120.59 | 0.355 [0.271, 0.448] | 44,327 [31,315, 59,102] | 32,206 | 0.276 | 137.44 | 0.405 [0.250, 0.575] | 50,522 [31,005, 71,602] | 34,991 | 0.295 |
| pooled | 1 | 500 | +0.10 | 322 | 321 | 161,000 | 106,049 | 0.528 | 0.501 | 0.391 | 59.64 | 0.181 [0.115, 0.259] | 21,923 [13,315, 32,493] | 12,281 | 0.106 | 90.40 | 0.274 [0.133, 0.430] | 33,230 [16,111, 52,543] | 19,958 | 0.170 |
| pooled | 0.001 | 500 | +0.10 | 322 | 320 | 161,000 | 136,494 | 0.624 | 0.596 | 0.393 | 0.44 | 0.001 [-0.033, 0.041] | 162 [-5,189, 6,377] | -4,425 | -0.030 | 29.08 | 0.069 [-0.023, 0.168] | 10,689 [-3,511, 25,792] | 2,281 | 0.015 |
| pooled | 120 | 5000 | +0.10 | 322 | 322 | 1,610,000 | 1,170,860 | 0.369 | 0.352 | 0.346 | 1,584.96 | 0.436 [0.349, 0.527] | 582,598 [425,741, 762,581] | 451,234 | 0.362 | 2,755.98 | 0.758 [0.579, 0.947] | 1,013,042 [746,215, 1,317,112] | 801,280 | 0.631 |
| pooled | 60 | 5000 | +0.10 | 322 | 322 | 1,610,000 | 1,124,995 | 0.378 | 0.358 | 0.349 | 1,506.37 | 0.431 [0.333, 0.530] | 553,711 [395,068, 736,650] | 413,011 | 0.344 | 2,207.03 | 0.632 [0.453, 0.823] | 811,257 [560,170, 1,073,579] | 618,800 | 0.513 |
| pooled | 30 | 5000 | +0.10 | 322 | 322 | 1,610,000 | 1,014,790 | 0.396 | 0.375 | 0.359 | 1,123.22 | 0.356 [0.276, 0.437] | 412,872 [296,453, 545,640] | 316,262 | 0.294 | 1,912.90 | 0.607 [0.427, 0.805] | 703,141 [475,506, 948,755] | 544,940 | 0.491 |
| pooled | 10 | 5000 | +0.10 | 322 | 322 | 1,610,000 | 846,622 | 0.403 | 0.382 | 0.354 | 959.12 | 0.365 [0.268, 0.466] | 352,553 [238,375, 476,272] | 256,257 | 0.284 | 1,547.99 | 0.589 [0.412, 0.793] | 569,008 [391,975, 765,301] | 442,567 | 0.480 |
| pooled | 3 | 5000 | +0.10 | 322 | 321 | 1,610,000 | 527,905 | 0.529 | 0.496 | 0.420 | 271.01 | 0.165 [0.097, 0.245] | 99,619 [56,285, 151,967] | 58,325 | 0.103 | 426.37 | 0.260 [0.106, 0.437] | 156,726 [65,240, 258,848] | 77,870 | 0.135 |
| pooled | 1 | 5000 | +0.10 | 322 | 321 | 1,610,000 | 544,097 | 0.674 | 0.635 | 0.494 | 7.92 | 0.005 [-0.037, 0.048] | 2,911 [-23,560, 30,188] | -18,185 | -0.031 | 160.26 | 0.095 [-0.002, 0.207] | 58,910 [-1,005, 126,599] | 20,446 | 0.035 |
| pooled | 0.001 | 5000 | +0.10 | 322 | 320 | 1,610,000 | 874,548 | 0.718 | 0.672 | 0.464 | -210.27 | -0.077 [-0.109, -0.045] | -77,290 [-114,366, -42,384] | -98,353 | -0.103 | 36.69 | 0.014 [-0.066, 0.099] | 13,487 [-69,433, 95,816] | -31,591 | -0.033 |
| soccer-top-ml | 120 | 50 | +0.02 | 75 | 75 | 3,750 | 3,735 | 0.273 | 0.272 | 0.269 | 46.03 | 0.924 [0.671, 1.199] | 3,941 [2,185, 5,836] | 2,151 | 0.677 | 28.24 | 0.567 [0.220, 0.987] | 2,418 [872, 4,286] | 845 | 0.257 |
| soccer-top-ml | 60 | 50 | +0.02 | 75 | 75 | 3,750 | 3,575 | 0.274 | 0.274 | 0.271 | 44.06 | 0.924 [0.658, 1.225] | 3,772 [2,086, 5,750] | 1,900 | 0.634 | 24.66 | 0.517 [0.173, 0.923] | 2,112 [628, 3,825] | 635 | 0.208 |
| soccer-top-ml | 30 | 50 | +0.02 | 75 | 75 | 3,750 | 3,608 | 0.284 | 0.283 | 0.279 | 43.45 | 0.903 [0.652, 1.183] | 3,720 [2,082, 5,586] | 2,021 | 0.654 | 27.49 | 0.571 [0.217, 0.973] | 2,353 [875, 4,143] | 807 | 0.256 |
| soccer-top-ml | 10 | 50 | +0.02 | 75 | 75 | 3,750 | 3,540 | 0.282 | 0.282 | 0.273 | 41.16 | 0.872 [0.613, 1.145] | 3,524 [1,956, 5,363] | 1,758 | 0.595 | 23.52 | 0.498 [0.174, 0.869] | 2,013 [670, 3,586] | 683 | 0.216 |
| soccer-top-ml | 3 | 50 | +0.02 | 75 | 75 | 3,750 | 3,356 | 0.304 | 0.300 | 0.284 | 34.25 | 0.766 [0.546, 0.999] | 2,933 [1,582, 4,529] | 1,393 | 0.507 | 23.34 | 0.522 [0.217, 0.867] | 1,998 [759, 3,456] | 705 | 0.249 |
| soccer-top-ml | 1 | 50 | +0.02 | 75 | 75 | 3,750 | 2,983 | 0.400 | 0.396 | 0.353 | 20.13 | 0.506 [0.319, 0.756] | 1,723 [832, 2,928] | 714 | 0.318 | 20.86 | 0.524 [0.215, 0.894] | 1,786 [666, 3,218] | 545 | 0.203 |
| soccer-top-ml | 0.001 | 50 | +0.02 | 75 | 75 | 3,750 | 3,177 | 0.561 | 0.556 | 0.384 | 5.18 | 0.122 [0.073, 0.181] | 443 [213, 713] | 179 | 0.063 | -3.37 | -0.080 [-0.233, 0.100] | -288 [-931, 302] | -618 | -0.213 |
| soccer-top-ml | 120 | 500 | +0.02 | 75 | 75 | 37,500 | 34,394 | 0.270 | 0.268 | 0.265 | 414.22 | 0.903 [0.632, 1.193] | 35,464 [18,891, 53,969] | 18,053 | 0.635 | 280.42 | 0.611 [0.258, 1.047] | 24,009 [8,836, 42,831] | 8,496 | 0.283 |
| soccer-top-ml | 60 | 500 | +0.02 | 75 | 75 | 37,500 | 33,684 | 0.276 | 0.273 | 0.271 | 397.52 | 0.885 [0.620, 1.176] | 34,035 [18,556, 52,697] | 16,434 | 0.595 | 233.47 | 0.520 [0.165, 0.923] | 19,989 [5,605, 37,249] | 5,440 | 0.193 |
| soccer-top-ml | 30 | 500 | +0.02 | 75 | 75 | 37,500 | 32,926 | 0.293 | 0.288 | 0.285 | 355.01 | 0.809 [0.566, 1.083] | 30,394 [16,466, 46,343] | 15,001 | 0.542 | 191.13 | 0.435 [0.112, 0.783] | 16,364 [3,909, 30,359] | 3,801 | 0.137 |
| soccer-top-ml | 10 | 500 | +0.02 | 75 | 75 | 37,500 | 29,668 | 0.285 | 0.282 | 0.274 | 308.02 | 0.779 [0.532, 1.076] | 26,371 [14,155, 40,670] | 12,859 | 0.513 | 127.42 | 0.322 [0.031, 0.658] | 10,909 [977, 21,697] | 1,098 | 0.043 |
| soccer-top-ml | 3 | 500 | +0.02 | 75 | 75 | 37,500 | 20,877 | 0.332 | 0.324 | 0.310 | 164.96 | 0.593 [0.419, 0.775] | 14,123 [7,710, 22,073] | 6,825 | 0.395 | 128.26 | 0.461 [0.129, 0.799] | 10,982 [2,508, 20,893] | 1,522 | 0.090 |
| soccer-top-ml | 1 | 500 | +0.02 | 75 | 75 | 37,500 | 16,337 | 0.481 | 0.475 | 0.434 | 73.76 | 0.339 [0.228, 0.477] | 6,315 [3,329, 9,878] | 2,531 | 0.208 | 72.00 | 0.331 [0.072, 0.626] | 6,164 [1,144, 11,559] | 1,042 | 0.076 |
| soccer-top-ml | 0.001 | 500 | +0.02 | 75 | 75 | 37,500 | 19,600 | 0.596 | 0.587 | 0.418 | 16.84 | 0.064 [0.014, 0.132] | 1,442 [295, 2,877] | 137 | 0.008 | -26.36 | -0.101 [-0.305, 0.120] | -2,257 [-7,005, 2,319] | -4,775 | -0.283 |
| soccer-top-ml | 120 | 5000 | +0.02 | 75 | 75 | 375,000 | 273,871 | 0.313 | 0.306 | 0.304 | 2,555.26 | 0.700 [0.457, 0.976] | 218,772 [105,794, 359,834] | 99,329 | 0.435 | 2,690.83 | 0.737 [0.368, 1.163] | 230,379 [99,485, 396,516] | 83,169 | 0.348 |
| soccer-top-ml | 60 | 5000 | +0.02 | 75 | 75 | 375,000 | 279,608 | 0.331 | 0.323 | 0.322 | 2,386.46 | 0.640 [0.417, 0.908] | 204,320 [99,695, 338,327] | 90,131 | 0.383 | 2,174.28 | 0.583 [0.206, 0.998] | 186,154 [58,712, 350,454] | 44,834 | 0.182 |
| soccer-top-ml | 30 | 5000 | +0.02 | 75 | 75 | 375,000 | 242,671 | 0.355 | 0.348 | 0.345 | 1,749.15 | 0.541 [0.395, 0.734] | 149,755 [82,260, 223,767] | 75,017 | 0.388 | 1,208.32 | 0.373 [0.077, 0.706] | 103,452 [19,699, 193,680] | 21,946 | 0.103 |
| soccer-top-ml | 10 | 5000 | +0.02 | 75 | 75 | 375,000 | 213,110 | 0.349 | 0.341 | 0.334 | 1,481.40 | 0.521 [0.370, 0.730] | 126,832 [69,836, 195,179] | 62,670 | 0.376 | 936.23 | 0.329 [0.049, 0.663] | 80,156 [10,283, 156,779] | 7,079 | 0.037 |
| soccer-top-ml | 3 | 5000 | +0.02 | 75 | 75 | 375,000 | 80,189 | 0.410 | 0.399 | 0.381 | 357.59 | 0.334 [0.245, 0.443] | 30,616 [16,272, 47,306] | 14,649 | 0.263 | 467.82 | 0.438 [0.161, 0.716] | 40,053 [11,230, 73,855] | 9,033 | 0.169 |
| soccer-top-ml | 1 | 5000 | +0.02 | 75 | 75 | 375,000 | 54,106 | 0.583 | 0.575 | 0.530 | 171.87 | 0.238 [0.144, 0.335] | 14,715 [6,160, 25,270] | 4,168 | 0.133 | 241.51 | 0.335 [0.074, 0.562] | 20,678 [3,231, 42,170] | 1,016 | 0.037 |
| soccer-top-ml | 0.001 | 5000 | +0.02 | 75 | 75 | 375,000 | 67,528 | 0.714 | 0.700 | 0.513 | 3.64 | 0.004 [-0.046, 0.075] | 311 [-4,033, 5,217] | -2,521 | -0.042 | -53.36 | -0.059 [-0.282, 0.175] | -4,568 [-24,323, 11,695] | -12,602 | -0.241 |
| soccer-top-ml | 120 | 50 | +0.10 | 75 | 75 | 3,750 | 3,750 | 0.273 | 0.273 | 0.269 | 46.20 | 0.924 [0.671, 1.198] | 3,955 [2,198, 5,870] | 2,166 | 0.678 | 28.47 | 0.569 [0.222, 0.987] | 2,437 [893, 4,304] | 864 | 0.261 |
| soccer-top-ml | 60 | 50 | +0.10 | 75 | 75 | 3,750 | 3,750 | 0.277 | 0.274 | 0.270 | 45.82 | 0.916 [0.658, 1.205] | 3,923 [2,192, 5,920] | 2,047 | 0.640 | 27.43 | 0.549 [0.205, 0.947] | 2,349 [846, 4,187] | 820 | 0.248 |
| soccer-top-ml | 30 | 50 | +0.10 | 75 | 75 | 3,750 | 3,676 | 0.284 | 0.282 | 0.277 | 44.09 | 0.900 [0.647, 1.176] | 3,775 [2,120, 5,657] | 2,044 | 0.645 | 27.93 | 0.570 [0.223, 0.958] | 2,391 [913, 4,163] | 844 | 0.262 |
| soccer-top-ml | 10 | 50 | +0.10 | 75 | 75 | 3,750 | 3,750 | 0.284 | 0.281 | 0.271 | 42.83 | 0.857 [0.611, 1.126] | 3,667 [2,038, 5,500] | 1,901 | 0.595 | 24.70 | 0.494 [0.175, 0.860] | 2,114 [734, 3,792] | 689 | 0.208 |
| soccer-top-ml | 3 | 50 | +0.10 | 75 | 75 | 3,750 | 3,708 | 0.307 | 0.297 | 0.280 | 36.68 | 0.742 [0.535, 0.969] | 3,141 [1,747, 4,750] | 1,601 | 0.508 | 22.73 | 0.460 [0.149, 0.817] | 1,946 [633, 3,538] | 569 | 0.173 |
| soccer-top-ml | 1 | 50 | +0.10 | 75 | 75 | 3,750 | 3,570 | 0.393 | 0.379 | 0.330 | 23.18 | 0.487 [0.314, 0.717] | 1,985 [1,023, 3,258] | 910 | 0.313 | 18.59 | 0.391 [0.092, 0.753] | 1,592 [354, 3,130] | 286 | 0.089 |
| soccer-top-ml | 0.001 | 50 | +0.10 | 75 | 75 | 3,750 | 3,685 | 0.531 | 0.519 | 0.352 | 5.84 | 0.119 [0.070, 0.174] | 500 [242, 798] | 213 | 0.065 | -1.74 | -0.035 [-0.190, 0.147] | -149 [-885, 555] | -573 | -0.162 |
| soccer-top-ml | 120 | 500 | +0.10 | 75 | 75 | 37,500 | 36,426 | 0.276 | 0.272 | 0.269 | 426.11 | 0.877 [0.620, 1.149] | 36,482 [19,925, 54,936] | 19,070 | 0.620 | 273.64 | 0.563 [0.210, 0.988] | 23,428 [8,392, 42,136] | 7,971 | 0.246 |
| soccer-top-ml | 60 | 500 | +0.10 | 75 | 75 | 37,500 | 35,477 | 0.282 | 0.278 | 0.275 | 407.17 | 0.861 [0.603, 1.149] | 34,860 [19,002, 53,640] | 17,260 | 0.582 | 244.07 | 0.516 [0.165, 0.932] | 20,896 [6,193, 38,172] | 6,348 | 0.210 |
| soccer-top-ml | 30 | 500 | +0.10 | 75 | 75 | 37,500 | 35,491 | 0.296 | 0.289 | 0.285 | 381.29 | 0.806 [0.574, 1.059] | 32,645 [18,024, 49,362] | 16,960 | 0.561 | 233.73 | 0.494 [0.163, 0.859] | 20,011 [6,197, 35,722] | 6,391 | 0.206 |
| soccer-top-ml | 10 | 500 | +0.10 | 75 | 75 | 37,500 | 32,674 | 0.292 | 0.284 | 0.276 | 332.18 | 0.763 [0.531, 1.024] | 28,440 [15,660, 43,270] | 14,285 | 0.517 | 149.51 | 0.343 [0.056, 0.671] | 12,801 [2,142, 24,322] | 2,134 | 0.073 |
| soccer-top-ml | 3 | 500 | +0.10 | 75 | 75 | 37,500 | 29,985 | 0.328 | 0.307 | 0.291 | 241.65 | 0.604 [0.432, 0.793] | 20,689 [11,347, 31,285] | 10,133 | 0.410 | 120.80 | 0.302 [0.019, 0.628] | 10,343 [642, 20,879] | 587 | 0.022 |
| soccer-top-ml | 1 | 500 | +0.10 | 75 | 75 | 37,500 | 27,783 | 0.448 | 0.420 | 0.366 | 117.42 | 0.317 [0.199, 0.472] | 10,053 [5,125, 16,467] | 4,419 | 0.209 | 60.17 | 0.162 [-0.055, 0.444] | 5,152 [-1,967, 13,027] | -1,458 | -0.057 |
| soccer-top-ml | 0.001 | 500 | +0.10 | 75 | 75 | 37,500 | 34,027 | 0.571 | 0.543 | 0.372 | 28.63 | 0.063 [0.015, 0.114] | 2,451 [513, 4,851] | 155 | 0.005 | -53.18 | -0.117 [-0.267, 0.061] | -4,553 [-11,397, 1,981] | -7,501 | -0.229 |
| soccer-top-ml | 120 | 5000 | +0.10 | 75 | 75 | 375,000 | 320,755 | 0.308 | 0.294 | 0.292 | 2,826.84 | 0.661 [0.438, 0.917] | 242,023 [119,136, 390,714] | 112,974 | 0.417 | 2,756.04 | 0.644 [0.298, 1.063] | 235,962 [94,901, 412,567] | 88,478 | 0.321 |
| soccer-top-ml | 60 | 5000 | +0.10 | 75 | 75 | 375,000 | 322,320 | 0.314 | 0.299 | 0.297 | 2,742.99 | 0.638 [0.425, 0.882] | 234,844 [118,631, 376,170] | 110,517 | 0.414 | 2,240.26 | 0.521 [0.174, 0.904] | 191,803 [58,193, 355,232] | 55,765 | 0.210 |
| soccer-top-ml | 30 | 5000 | +0.10 | 75 | 75 | 375,000 | 306,232 | 0.348 | 0.332 | 0.329 | 2,074.75 | 0.508 [0.365, 0.670] | 177,632 [93,237, 272,510] | 86,393 | 0.363 | 1,452.13 | 0.356 [0.093, 0.646] | 124,326 [30,808, 224,861] | 33,336 | 0.131 |
| soccer-top-ml | 10 | 5000 | +0.10 | 75 | 75 | 375,000 | 261,255 | 0.338 | 0.322 | 0.315 | 1,788.93 | 0.514 [0.355, 0.712] | 153,161 [80,191, 241,091] | 70,130 | 0.352 | 895.11 | 0.257 [-0.001, 0.560] | 76,636 [-427, 161,609] | 830 | 0.004 |
| soccer-top-ml | 3 | 5000 | +0.10 | 75 | 75 | 375,000 | 154,076 | 0.442 | 0.412 | 0.390 | 622.04 | 0.303 [0.217, 0.426] | 53,257 [30,473, 80,855] | 29,641 | 0.269 | 309.61 | 0.151 [-0.059, 0.401] | 26,508 [-10,366, 65,250] | -4,747 | -0.037 |
| soccer-top-ml | 1 | 5000 | +0.10 | 75 | 75 | 375,000 | 147,797 | 0.629 | 0.591 | 0.516 | 254.89 | 0.129 [0.065, 0.231] | 21,823 [9,730, 37,323] | 7,929 | 0.073 | -10.80 | -0.005 [-0.193, 0.245] | -925 [-36,069, 35,752] | -23,748 | -0.182 |
| soccer-top-ml | 0.001 | 5000 | +0.10 | 75 | 75 | 375,000 | 240,988 | 0.684 | 0.638 | 0.454 | -95.39 | -0.030 [-0.070, 0.014] | -8,167 [-21,069, 3,615] | -14,349 | -0.062 | -545.89 | -0.170 [-0.301, -0.011] | -46,737 [-98,951, -2,340] | -59,276 | -0.266 |
| soccer-other-ml | 120 | 50 | +0.02 | 247 | 247 | 12,350 | 11,503 | 0.322 | 0.321 | 0.310 | 35.85 | 0.770 [0.659, 0.888] | 10,109 [8,130, 12,482] | 8,611 | 0.682 | 46.36 | 0.995 [0.733, 1.271] | 13,071 [9,333, 17,209] | 10,105 | 0.794 |
| soccer-other-ml | 60 | 50 | +0.02 | 247 | 247 | 12,350 | 11,441 | 0.330 | 0.328 | 0.311 | 36.68 | 0.792 [0.656, 0.932] | 10,342 [8,045, 12,863] | 8,651 | 0.689 | 46.52 | 1.004 [0.722, 1.327] | 13,117 [9,185, 17,961] | 9,594 | 0.754 |
| soccer-other-ml | 30 | 50 | +0.02 | 247 | 247 | 12,350 | 11,207 | 0.349 | 0.347 | 0.318 | 31.47 | 0.694 [0.563, 0.828] | 8,873 [6,833, 11,192] | 7,237 | 0.592 | 37.35 | 0.823 [0.599, 1.067] | 10,532 [7,347, 14,296] | 7,979 | 0.650 |
| soccer-other-ml | 10 | 50 | +0.02 | 247 | 247 | 12,350 | 10,434 | 0.365 | 0.363 | 0.319 | 26.31 | 0.623 [0.484, 0.772] | 7,419 [5,519, 9,661] | 5,825 | 0.506 | 34.38 | 0.814 [0.586, 1.058] | 9,693 [6,789, 13,080] | 7,454 | 0.642 |
| soccer-other-ml | 3 | 50 | +0.02 | 247 | 246 | 12,350 | 9,367 | 0.439 | 0.435 | 0.358 | 15.83 | 0.417 [0.318, 0.529] | 4,464 [3,312, 5,891] | 3,313 | 0.320 | 20.89 | 0.551 [0.372, 0.760] | 5,891 [3,887, 8,364] | 4,154 | 0.401 |
| soccer-other-ml | 1 | 50 | +0.02 | 247 | 246 | 12,350 | 9,361 | 0.508 | 0.505 | 0.385 | 10.71 | 0.283 [0.192, 0.393] | 3,020 [1,966, 4,282] | 1,861 | 0.180 | 17.06 | 0.450 [0.277, 0.658] | 4,810 [2,935, 7,094] | 3,101 | 0.299 |
| soccer-other-ml | 0.001 | 50 | +0.02 | 247 | 245 | 12,350 | 10,395 | 0.611 | 0.607 | 0.392 | 1.83 | 0.044 [0.005, 0.092] | 517 [58, 1,093] | 128 | 0.011 | 6.70 | 0.159 [0.043, 0.281] | 1,890 [526, 3,396] | 932 | 0.081 |
| soccer-other-ml | 120 | 500 | +0.02 | 247 | 247 | 123,500 | 101,763 | 0.332 | 0.328 | 0.321 | 277.20 | 0.673 [0.565, 0.789] | 78,160 [61,366, 96,036] | 65,434 | 0.586 | 411.61 | 0.999 [0.738, 1.271] | 116,060 [82,232, 153,988] | 90,660 | 0.807 |
| soccer-other-ml | 60 | 500 | +0.02 | 247 | 247 | 123,500 | 97,530 | 0.334 | 0.330 | 0.319 | 286.27 | 0.725 [0.597, 0.861] | 80,718 [62,458, 100,914] | 66,609 | 0.616 | 383.25 | 0.971 [0.699, 1.274] | 108,063 [74,004, 147,298] | 80,941 | 0.749 |
| soccer-other-ml | 30 | 500 | +0.02 | 247 | 247 | 123,500 | 86,976 | 0.350 | 0.345 | 0.326 | 216.53 | 0.615 [0.489, 0.752] | 61,054 [46,143, 79,080] | 47,619 | 0.509 | 308.33 | 0.876 [0.614, 1.158] | 86,938 [58,493, 120,549] | 62,562 | 0.664 |
| soccer-other-ml | 10 | 500 | +0.02 | 247 | 247 | 123,500 | 74,282 | 0.359 | 0.354 | 0.319 | 180.44 | 0.600 [0.435, 0.772] | 50,878 [35,618, 68,684] | 36,019 | 0.444 | 286.90 | 0.954 [0.661, 1.254] | 80,895 [54,592, 111,823] | 59,110 | 0.721 |
| soccer-other-ml | 3 | 500 | +0.02 | 247 | 246 | 123,500 | 49,709 | 0.474 | 0.468 | 0.383 | 60.52 | 0.301 [0.181, 0.460] | 17,065 [9,685, 26,890] | 9,278 | 0.174 | 99.93 | 0.497 [0.258, 0.796] | 28,178 [14,027, 45,762] | 13,322 | 0.249 |
| soccer-other-ml | 1 | 500 | +0.02 | 247 | 246 | 123,500 | 47,719 | 0.552 | 0.545 | 0.413 | 33.75 | 0.175 [0.061, 0.328] | 9,515 [3,143, 18,488] | 2,728 | 0.053 | 74.46 | 0.385 [0.167, 0.670] | 20,996 [8,644, 37,249] | 9,018 | 0.176 |
| soccer-other-ml | 0.001 | 500 | +0.02 | 247 | 245 | 123,500 | 59,317 | 0.653 | 0.645 | 0.440 | 5.07 | 0.021 [-0.031, 0.099] | 1,430 [-2,063, 6,744] | -1,644 | -0.026 | 33.86 | 0.141 [0.021, 0.275] | 9,546 [1,473, 18,636] | 3,347 | 0.052 |
| soccer-other-ml | 120 | 5000 | +0.02 | 247 | 247 | 1,235,000 | 655,370 | 0.413 | 0.403 | 0.396 | 1,035.62 | 0.390 [0.313, 0.475] | 292,006 [219,577, 373,946] | 240,777 | 0.345 | 2,065.31 | 0.778 [0.587, 0.974] | 582,341 [417,583, 764,262] | 460,560 | 0.646 |
| soccer-other-ml | 60 | 5000 | +0.02 | 247 | 247 | 1,235,000 | 545,494 | 0.407 | 0.397 | 0.389 | 965.52 | 0.437 [0.329, 0.552] | 272,242 [196,313, 360,170] | 206,897 | 0.347 | 1,559.03 | 0.706 [0.496, 0.921] | 439,589 [300,531, 592,837] | 328,511 | 0.567 |
| soccer-other-ml | 30 | 5000 | +0.02 | 247 | 247 | 1,235,000 | 480,722 | 0.411 | 0.401 | 0.389 | 778.24 | 0.400 [0.297, 0.503] | 219,434 [155,796, 288,557] | 175,642 | 0.339 | 1,534.11 | 0.788 [0.581, 1.016] | 432,561 [295,353, 585,056] | 333,161 | 0.634 |
| soccer-other-ml | 10 | 5000 | +0.02 | 247 | 247 | 1,235,000 | 358,993 | 0.428 | 0.418 | 0.385 | 550.46 | 0.379 [0.250, 0.521] | 155,208 [99,353, 218,047] | 105,018 | 0.268 | 1,221.31 | 0.840 [0.594, 1.093] | 344,365 [230,350, 472,268] | 260,432 | 0.682 |
| soccer-other-ml | 3 | 5000 | +0.02 | 247 | 246 | 1,235,000 | 166,521 | 0.520 | 0.510 | 0.414 | 133.72 | 0.198 [0.070, 0.371] | 37,703 [13,068, 70,778] | 12,118 | 0.069 | 266.14 | 0.395 [0.105, 0.739] | 75,043 [19,013, 140,477] | 23,893 | 0.136 |
| soccer-other-ml | 1 | 5000 | +0.02 | 247 | 246 | 1,235,000 | 150,594 | 0.621 | 0.611 | 0.455 | 21.48 | 0.035 [-0.048, 0.155] | 6,057 [-8,344, 25,510] | -6,424 | -0.040 | 112.99 | 0.185 [-0.020, 0.436] | 31,858 [-3,398, 72,440] | 5,785 | 0.037 |
| soccer-other-ml | 0.001 | 5000 | +0.02 | 247 | 245 | 1,235,000 | 200,717 | 0.712 | 0.701 | 0.497 | -18.23 | -0.022 [-0.076, 0.045] | -5,139 [-18,064, 10,037] | -14,186 | -0.066 | 46.39 | 0.057 [-0.080, 0.193] | 13,080 [-18,688, 42,402] | -5,272 | -0.025 |
| soccer-other-ml | 120 | 50 | +0.10 | 247 | 247 | 12,350 | 11,891 | 0.323 | 0.320 | 0.308 | 37.40 | 0.777 [0.664, 0.896] | 10,546 [8,449, 12,977] | 9,048 | 0.693 | 48.16 | 1.000 [0.742, 1.271] | 13,580 [9,806, 17,878] | 10,613 | 0.806 |
| soccer-other-ml | 60 | 50 | +0.10 | 247 | 247 | 12,350 | 12,100 | 0.332 | 0.328 | 0.309 | 37.31 | 0.762 [0.630, 0.891] | 10,521 [8,275, 13,052] | 8,830 | 0.664 | 49.07 | 1.002 [0.727, 1.315] | 13,837 [9,720, 18,735] | 10,314 | 0.766 |
| soccer-other-ml | 30 | 50 | +0.10 | 247 | 247 | 12,350 | 12,001 | 0.352 | 0.346 | 0.315 | 32.31 | 0.665 [0.540, 0.791] | 9,110 [7,077, 11,476] | 7,474 | 0.569 | 39.45 | 0.812 [0.596, 1.042] | 11,122 [7,873, 15,080] | 8,569 | 0.650 |
| soccer-other-ml | 10 | 50 | +0.10 | 247 | 247 | 12,350 | 11,758 | 0.371 | 0.364 | 0.317 | 27.82 | 0.584 [0.461, 0.716] | 7,843 [5,927, 10,077] | 6,249 | 0.480 | 36.93 | 0.776 [0.561, 1.003] | 10,413 [7,246, 14,093] | 8,089 | 0.618 |
| soccer-other-ml | 3 | 50 | +0.10 | 247 | 246 | 12,350 | 11,484 | 0.427 | 0.413 | 0.340 | 19.67 | 0.423 [0.326, 0.525] | 5,547 [4,163, 7,183] | 4,233 | 0.332 | 27.69 | 0.596 [0.412, 0.798] | 7,808 [5,275, 10,786] | 5,762 | 0.453 |
| soccer-other-ml | 1 | 50 | +0.10 | 247 | 246 | 12,350 | 11,118 | 0.488 | 0.475 | 0.361 | 12.49 | 0.277 [0.192, 0.373] | 3,521 [2,360, 4,863] | 2,344 | 0.191 | 19.71 | 0.438 [0.272, 0.629] | 5,559 [3,352, 8,212] | 3,584 | 0.292 |
| soccer-other-ml | 0.001 | 50 | +0.10 | 247 | 245 | 12,350 | 11,694 | 0.597 | 0.588 | 0.373 | 1.96 | 0.041 [0.004, 0.087] | 553 [46, 1,154] | 107 | 0.008 | 7.49 | 0.158 [0.041, 0.275] | 2,111 [522, 3,730] | 1,051 | 0.081 |
| soccer-other-ml | 120 | 500 | +0.10 | 247 | 247 | 123,500 | 109,480 | 0.334 | 0.328 | 0.319 | 287.79 | 0.649 [0.549, 0.761] | 81,147 [63,857, 99,856] | 68,319 | 0.568 | 425.01 | 0.959 [0.706, 1.223] | 119,837 [85,343, 159,039] | 92,661 | 0.766 |
| soccer-other-ml | 60 | 500 | +0.10 | 247 | 247 | 123,500 | 111,688 | 0.343 | 0.334 | 0.318 | 301.03 | 0.666 [0.542, 0.788] | 84,881 [65,192, 106,918] | 70,105 | 0.568 | 412.16 | 0.911 [0.661, 1.186] | 116,214 [81,192, 157,421] | 88,475 | 0.712 |
| soccer-other-ml | 30 | 500 | +0.10 | 247 | 247 | 123,500 | 103,824 | 0.365 | 0.354 | 0.325 | 224.89 | 0.535 [0.423, 0.655] | 63,410 [47,769, 81,775] | 49,976 | 0.443 | 324.36 | 0.772 [0.540, 1.021] | 91,457 [62,157, 126,864] | 67,080 | 0.592 |
| soccer-other-ml | 10 | 500 | +0.10 | 247 | 247 | 123,500 | 96,637 | 0.384 | 0.371 | 0.326 | 196.69 | 0.503 [0.362, 0.651] | 55,460 [38,728, 75,235] | 40,422 | 0.382 | 306.57 | 0.784 [0.548, 1.036] | 86,441 [58,633, 119,235] | 64,638 | 0.602 |
| soccer-other-ml | 3 | 500 | +0.10 | 247 | 246 | 123,500 | 79,363 | 0.497 | 0.474 | 0.385 | 83.83 | 0.261 [0.173, 0.365] | 23,638 [15,379, 33,713] | 15,656 | 0.180 | 142.50 | 0.443 [0.266, 0.647] | 40,179 [23,996, 59,573] | 25,304 | 0.290 |
| soccer-other-ml | 1 | 500 | +0.10 | 247 | 246 | 123,500 | 78,266 | 0.564 | 0.537 | 0.402 | 42.10 | 0.133 [0.054, 0.239] | 11,870 [4,783, 21,435] | 4,089 | 0.047 | 99.58 | 0.314 [0.151, 0.508] | 28,078 [13,300, 46,321] | 15,124 | 0.175 |
| soccer-other-ml | 0.001 | 500 | +0.10 | 247 | 245 | 123,500 | 102,467 | 0.644 | 0.615 | 0.401 | -8.12 | -0.020 [-0.060, 0.031] | -2,289 [-7,017, 3,623] | -6,144 | -0.055 | 54.06 | 0.130 [0.023, 0.236] | 15,242 [2,837, 28,394] | 6,834 | 0.060 |
| soccer-other-ml | 120 | 5000 | +0.10 | 247 | 247 | 1,235,000 | 850,105 | 0.399 | 0.380 | 0.373 | 1,207.87 | 0.351 [0.277, 0.429] | 340,575 [252,296, 438,042] | 276,351 | 0.299 | 2,755.96 | 0.801 [0.606, 1.006] | 777,080 [554,868, 1,031,516] | 608,408 | 0.655 |
| soccer-other-ml | 60 | 5000 | +0.10 | 247 | 247 | 1,235,000 | 802,674 | 0.411 | 0.389 | 0.377 | 1,130.88 | 0.348 [0.249, 0.449] | 318,867 [219,351, 432,008] | 236,430 | 0.270 | 2,196.94 | 0.676 [0.473, 0.889] | 619,454 [420,061, 839,874] | 465,397 | 0.533 |
| soccer-other-ml | 30 | 5000 | +0.10 | 247 | 247 | 1,235,000 | 708,558 | 0.421 | 0.398 | 0.375 | 834.29 | 0.291 [0.197, 0.384] | 235,239 [151,879, 324,722] | 173,705 | 0.226 | 2,052.81 | 0.716 [0.504, 0.943] | 578,815 [385,756, 813,751] | 420,614 | 0.554 |
| soccer-other-ml | 10 | 5000 | +0.10 | 247 | 247 | 1,235,000 | 585,367 | 0.442 | 0.416 | 0.376 | 707.16 | 0.298 [0.180, 0.424] | 199,392 [114,225, 291,884] | 123,247 | 0.194 | 1,746.23 | 0.737 [0.512, 0.973] | 492,371 [327,234, 677,083] | 370,543 | 0.583 |
| soccer-other-ml | 3 | 5000 | +0.10 | 247 | 246 | 1,235,000 | 373,829 | 0.576 | 0.542 | 0.436 | 164.42 | 0.109 [0.021, 0.221] | 46,361 [8,576, 94,822] | 10,076 | 0.025 | 461.83 | 0.305 [0.110, 0.529] | 130,218 [44,347, 226,212] | 53,299 | 0.132 |
| soccer-other-ml | 1 | 5000 | +0.10 | 247 | 246 | 1,235,000 | 396,299 | 0.692 | 0.653 | 0.484 | -67.07 | -0.042 [-0.088, 0.013] | -18,912 [-42,529, 5,379] | -32,743 | -0.073 | 212.21 | 0.132 [0.024, 0.252] | 59,835 [11,574, 112,529] | 24,057 | 0.055 |
| soccer-other-ml | 0.001 | 5000 | +0.10 | 247 | 245 | 1,235,000 | 633,560 | 0.732 | 0.687 | 0.468 | -245.15 | -0.096 [-0.133, -0.053] | -69,123 [-100,109, -36,783] | -87,777 | -0.125 | 213.59 | 0.083 [-0.005, 0.169] | 60,224 [-3,791, 124,520] | 15,146 | 0.022 |

### out: buyer E2 (valued by hold)

| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L | hold: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pooled | 120 | 50 | +0.02 | 519 | 518 | 25,950 | 24,527 | 0.458 | 0.456 | 0.447 | 55.02 | 1.164 [1.028, 1.312] | 32,600 [27,398, 38,176] | 29,135 | 1.071 |
| pooled | 60 | 50 | +0.02 | 519 | 515 | 25,950 | 24,385 | 0.442 | 0.440 | 0.429 | 58.39 | 1.243 [1.073, 1.429] | 34,594 [28,434, 41,270] | 30,001 | 1.098 |
| pooled | 30 | 50 | +0.02 | 519 | 516 | 25,950 | 24,087 | 0.463 | 0.461 | 0.448 | 52.92 | 1.140 [1.008, 1.294] | 31,351 [26,155, 36,775] | 28,083 | 1.050 |
| pooled | 10 | 50 | +0.02 | 519 | 514 | 25,950 | 23,316 | 0.473 | 0.471 | 0.455 | 49.10 | 1.093 [0.964, 1.233] | 29,091 [24,230, 33,968] | 26,173 | 1.011 |
| pooled | 3 | 50 | +0.02 | 519 | 513 | 25,950 | 21,650 | 0.516 | 0.513 | 0.489 | 38.41 | 0.921 [0.815, 1.034] | 22,759 [18,871, 26,838] | 20,124 | 0.843 |
| pooled | 1 | 50 | +0.02 | 519 | 508 | 25,950 | 20,997 | 0.539 | 0.536 | 0.505 | 33.91 | 0.838 [0.740, 0.938] | 20,089 [16,549, 24,019] | 17,750 | 0.779 |
| pooled | 0.001 | 50 | +0.02 | 519 | 506 | 25,950 | 21,983 | 0.590 | 0.586 | 0.532 | 28.81 | 0.680 [0.596, 0.764] | 17,072 [14,197, 20,178] | 15,243 | 0.633 |
| pooled | 120 | 500 | +0.02 | 519 | 518 | 259,500 | 222,073 | 0.466 | 0.463 | 0.457 | 481.41 | 1.125 [0.999, 1.267] | 285,219 [238,754, 337,328] | 255,918 | 1.039 |
| pooled | 60 | 500 | +0.02 | 519 | 515 | 259,500 | 216,056 | 0.464 | 0.460 | 0.453 | 472.37 | 1.135 [0.996, 1.286] | 279,860 [232,234, 328,897] | 247,631 | 1.032 |
| pooled | 30 | 500 | +0.02 | 519 | 516 | 259,500 | 203,549 | 0.486 | 0.482 | 0.473 | 407.27 | 1.038 [0.910, 1.178] | 241,292 [199,851, 284,806] | 213,164 | 0.947 |
| pooled | 10 | 500 | +0.02 | 519 | 514 | 259,500 | 186,421 | 0.486 | 0.482 | 0.470 | 373.18 | 1.039 [0.918, 1.176] | 221,095 [183,878, 261,835] | 198,416 | 0.948 |
| pooled | 3 | 500 | +0.02 | 519 | 513 | 259,500 | 150,337 | 0.559 | 0.553 | 0.535 | 223.92 | 0.773 [0.669, 0.886] | 132,663 [106,563, 161,014] | 114,391 | 0.695 |
| pooled | 1 | 500 | +0.02 | 519 | 508 | 259,500 | 133,659 | 0.583 | 0.577 | 0.555 | 180.32 | 0.700 [0.596, 0.810] | 106,833 [84,442, 132,020] | 89,252 | 0.623 |
| pooled | 0.001 | 500 | +0.02 | 519 | 506 | 259,500 | 133,489 | 0.624 | 0.617 | 0.564 | 151.43 | 0.589 [0.497, 0.687] | 89,717 [70,531, 111,754] | 74,574 | 0.517 |
| pooled | 120 | 5000 | +0.02 | 519 | 518 | 2,595,000 | 1,632,426 | 0.525 | 0.517 | 0.512 | 2,786.03 | 0.886 [0.792, 0.994] | 1,650,625 [1,348,224, 1,987,841] | 1,448,767 | 0.822 |
| pooled | 60 | 5000 | +0.02 | 519 | 515 | 2,595,000 | 1,513,898 | 0.535 | 0.527 | 0.522 | 2,482.86 | 0.851 [0.754, 0.951] | 1,471,005 [1,212,639, 1,766,693] | 1,276,338 | 0.793 |
| pooled | 30 | 5000 | +0.02 | 519 | 516 | 2,595,000 | 1,411,624 | 0.548 | 0.540 | 0.534 | 2,195.87 | 0.807 [0.720, 0.901] | 1,300,975 [1,065,683, 1,551,388] | 1,153,416 | 0.765 |
| pooled | 10 | 5000 | +0.02 | 519 | 514 | 2,595,000 | 1,225,915 | 0.549 | 0.542 | 0.534 | 1,896.89 | 0.803 [0.713, 0.904] | 1,123,843 [915,274, 1,350,609] | 992,119 | 0.772 |
| pooled | 3 | 5000 | +0.02 | 519 | 513 | 2,595,000 | 801,582 | 0.621 | 0.612 | 0.598 | 919.08 | 0.595 [0.503, 0.700] | 544,521 [422,095, 681,790] | 447,366 | 0.526 |
| pooled | 1 | 5000 | +0.02 | 519 | 508 | 2,595,000 | 621,341 | 0.657 | 0.648 | 0.630 | 609.43 | 0.509 [0.421, 0.612] | 361,065 [274,617, 459,612] | 285,578 | 0.434 |
| pooled | 0.001 | 5000 | +0.02 | 519 | 506 | 2,595,000 | 486,429 | 0.671 | 0.661 | 0.612 | 447.29 | 0.477 [0.390, 0.572] | 265,003 [197,579, 342,511] | 212,052 | 0.406 |
| pooled | 120 | 50 | +0.10 | 519 | 518 | 25,950 | 25,238 | 0.452 | 0.449 | 0.438 | 57.96 | 1.192 [1.058, 1.341] | 34,337 [28,904, 40,145] | 30,823 | 1.101 |
| pooled | 60 | 50 | +0.10 | 519 | 515 | 25,950 | 25,461 | 0.439 | 0.435 | 0.423 | 61.61 | 1.256 [1.092, 1.439] | 36,503 [30,174, 43,240] | 31,894 | 1.117 |
| pooled | 30 | 50 | +0.10 | 519 | 516 | 25,950 | 25,118 | 0.460 | 0.455 | 0.440 | 55.93 | 1.156 [1.025, 1.307] | 33,139 [27,826, 38,815] | 29,871 | 1.069 |
| pooled | 10 | 50 | +0.10 | 519 | 514 | 25,950 | 24,827 | 0.469 | 0.464 | 0.445 | 53.20 | 1.112 [0.984, 1.251] | 31,520 [26,450, 36,938] | 28,539 | 1.036 |
| pooled | 3 | 50 | +0.10 | 519 | 513 | 25,950 | 24,499 | 0.503 | 0.493 | 0.469 | 45.73 | 0.969 [0.859, 1.088] | 27,095 [22,578, 31,934] | 24,175 | 0.888 |
| pooled | 1 | 50 | +0.10 | 519 | 508 | 25,950 | 23,692 | 0.531 | 0.521 | 0.489 | 39.48 | 0.865 [0.760, 0.971] | 23,392 [19,365, 27,940] | 20,674 | 0.795 |
| pooled | 0.001 | 50 | +0.10 | 519 | 506 | 25,950 | 24,398 | 0.579 | 0.570 | 0.511 | 33.46 | 0.712 [0.624, 0.803] | 19,826 [16,388, 23,364] | 17,598 | 0.655 |
| pooled | 120 | 500 | +0.10 | 519 | 518 | 259,500 | 234,803 | 0.467 | 0.461 | 0.454 | 507.49 | 1.122 [0.998, 1.261] | 300,672 [252,793, 354,155] | 269,125 | 1.035 |
| pooled | 60 | 500 | +0.10 | 519 | 515 | 259,500 | 236,215 | 0.466 | 0.458 | 0.448 | 513.09 | 1.127 [0.989, 1.277] | 303,990 [253,054, 358,012] | 267,953 | 1.023 |
| pooled | 30 | 500 | +0.10 | 519 | 516 | 259,500 | 225,746 | 0.483 | 0.474 | 0.461 | 457.28 | 1.051 [0.929, 1.191] | 270,923 [225,864, 319,575] | 242,039 | 0.963 |
| pooled | 10 | 500 | +0.10 | 519 | 514 | 259,500 | 215,725 | 0.487 | 0.477 | 0.461 | 430.20 | 1.035 [0.913, 1.171] | 254,876 [213,724, 301,312] | 231,259 | 0.957 |
| pooled | 3 | 500 | +0.10 | 519 | 513 | 259,500 | 196,209 | 0.556 | 0.538 | 0.515 | 296.11 | 0.783 [0.690, 0.885] | 175,436 [143,828, 209,156] | 155,692 | 0.720 |
| pooled | 1 | 500 | +0.10 | 519 | 508 | 259,500 | 186,586 | 0.582 | 0.562 | 0.530 | 252.45 | 0.702 [0.611, 0.796] | 149,570 [121,631, 180,731] | 131,106 | 0.645 |
| pooled | 0.001 | 500 | +0.10 | 519 | 506 | 259,500 | 208,963 | 0.617 | 0.592 | 0.531 | 244.48 | 0.607 [0.531, 0.684] | 144,846 [119,969, 172,150] | 127,731 | 0.558 |
| pooled | 120 | 5000 | +0.10 | 519 | 518 | 2,595,000 | 1,939,692 | 0.507 | 0.492 | 0.486 | 3,561.21 | 0.953 [0.856, 1.062] | 2,109,891 [1,755,854, 2,505,721] | 1,882,995 | 0.884 |
| pooled | 60 | 5000 | +0.10 | 519 | 515 | 2,595,000 | 1,874,636 | 0.522 | 0.505 | 0.498 | 3,244.19 | 0.898 [0.802, 1.001] | 1,922,069 [1,593,383, 2,276,631] | 1,686,129 | 0.827 |
| pooled | 30 | 5000 | +0.10 | 519 | 516 | 2,595,000 | 1,745,730 | 0.534 | 0.517 | 0.508 | 2,874.27 | 0.855 [0.760, 0.961] | 1,702,901 [1,407,336, 2,030,182] | 1,507,725 | 0.800 |
| pooled | 10 | 5000 | +0.10 | 519 | 514 | 2,595,000 | 1,590,970 | 0.540 | 0.522 | 0.510 | 2,557.21 | 0.834 [0.745, 0.936] | 1,515,058 [1,256,244, 1,804,496] | 1,361,638 | 0.792 |
| pooled | 3 | 5000 | +0.10 | 519 | 513 | 2,595,000 | 1,196,903 | 0.616 | 0.592 | 0.568 | 1,406.56 | 0.610 [0.524, 0.699] | 833,334 [656,649, 1,029,459] | 708,175 | 0.548 |
| pooled | 1 | 5000 | +0.10 | 519 | 508 | 2,595,000 | 1,149,139 | 0.663 | 0.633 | 0.597 | 1,095.95 | 0.495 [0.418, 0.574] | 649,313 [503,895, 811,880] | 532,315 | 0.439 |
| pooled | 0.001 | 5000 | +0.10 | 519 | 506 | 2,595,000 | 1,289,975 | 0.683 | 0.643 | 0.569 | 1,124.86 | 0.453 [0.378, 0.533] | 666,438 [515,682, 833,145] | 531,370 | 0.386 |
| soccer-top-ml | 120 | 50 | +0.02 | 113 | 113 | 5,650 | 5,590 | 0.487 | 0.486 | 0.483 | 51.18 | 1.035 [0.830, 1.252] | 6,602 [4,302, 9,066] | 4,407 | 0.870 |
| soccer-top-ml | 60 | 50 | +0.02 | 113 | 113 | 5,650 | 5,446 | 0.493 | 0.492 | 0.488 | 48.70 | 1.011 [0.791, 1.237] | 6,283 [4,004, 8,615] | 4,109 | 0.868 |
| soccer-top-ml | 30 | 50 | +0.02 | 113 | 113 | 5,650 | 5,562 | 0.485 | 0.485 | 0.478 | 51.24 | 1.041 [0.830, 1.257] | 6,610 [4,387, 8,962] | 4,462 | 0.886 |
| soccer-top-ml | 10 | 50 | +0.02 | 113 | 113 | 5,650 | 5,527 | 0.496 | 0.495 | 0.484 | 48.69 | 0.995 [0.804, 1.195] | 6,281 [4,179, 8,475] | 4,270 | 0.864 |
| soccer-top-ml | 3 | 50 | +0.02 | 113 | 113 | 5,650 | 5,396 | 0.503 | 0.501 | 0.488 | 46.22 | 0.968 [0.773, 1.172] | 5,962 [3,994, 8,079] | 4,082 | 0.814 |
| soccer-top-ml | 1 | 50 | +0.02 | 113 | 113 | 5,650 | 5,219 | 0.509 | 0.507 | 0.497 | 43.70 | 0.946 [0.756, 1.143] | 5,637 [3,649, 7,697] | 3,626 | 0.772 |
| soccer-top-ml | 0.001 | 50 | +0.02 | 113 | 113 | 5,650 | 5,131 | 0.568 | 0.565 | 0.545 | 33.87 | 0.746 [0.559, 0.959] | 4,370 [2,715, 6,080] | 2,746 | 0.569 |
| soccer-top-ml | 120 | 500 | +0.02 | 113 | 113 | 56,500 | 54,135 | 0.487 | 0.485 | 0.481 | 495.87 | 1.035 [0.824, 1.259] | 63,965 [41,204, 88,273] | 42,369 | 0.863 |
| soccer-top-ml | 60 | 500 | +0.02 | 113 | 113 | 56,500 | 53,210 | 0.497 | 0.495 | 0.490 | 467.88 | 0.994 [0.772, 1.224] | 60,354 [38,510, 83,537] | 38,940 | 0.828 |
| soccer-top-ml | 30 | 500 | +0.02 | 113 | 113 | 56,500 | 52,363 | 0.503 | 0.500 | 0.494 | 449.96 | 0.971 [0.770, 1.178] | 58,043 [38,021, 79,849] | 38,208 | 0.843 |
| soccer-top-ml | 10 | 500 | +0.02 | 113 | 113 | 56,500 | 50,296 | 0.522 | 0.519 | 0.509 | 398.80 | 0.896 [0.725, 1.077] | 51,443 [33,603, 70,342] | 35,061 | 0.782 |
| soccer-top-ml | 3 | 500 | +0.02 | 113 | 113 | 56,500 | 43,646 | 0.539 | 0.534 | 0.523 | 323.60 | 0.838 [0.639, 1.048] | 41,743 [26,070, 58,988] | 26,766 | 0.658 |
| soccer-top-ml | 1 | 500 | +0.02 | 113 | 113 | 56,500 | 38,021 | 0.548 | 0.543 | 0.541 | 271.50 | 0.807 [0.620, 0.999] | 35,022 [21,500, 49,667] | 21,546 | 0.622 |
| soccer-top-ml | 0.001 | 500 | +0.02 | 113 | 113 | 56,500 | 35,741 | 0.576 | 0.569 | 0.554 | 227.80 | 0.720 [0.502, 0.958] | 29,385 [17,277, 43,779] | 15,334 | 0.475 |
| soccer-top-ml | 120 | 5000 | +0.02 | 113 | 113 | 565,000 | 497,255 | 0.505 | 0.499 | 0.496 | 4,228.80 | 0.961 [0.755, 1.191] | 545,495 [347,425, 755,498] | 360,308 | 0.786 |
| soccer-top-ml | 60 | 5000 | +0.02 | 113 | 113 | 565,000 | 476,279 | 0.517 | 0.511 | 0.507 | 3,861.96 | 0.916 [0.707, 1.141] | 498,174 [311,220, 707,048] | 307,916 | 0.744 |
| soccer-top-ml | 30 | 5000 | +0.02 | 113 | 113 | 565,000 | 456,908 | 0.538 | 0.533 | 0.528 | 3,396.49 | 0.840 [0.670, 1.023] | 438,130 [288,102, 605,031] | 295,061 | 0.716 |
| soccer-top-ml | 10 | 5000 | +0.02 | 113 | 113 | 565,000 | 419,883 | 0.551 | 0.545 | 0.536 | 2,963.45 | 0.798 [0.637, 0.964] | 382,271 [247,542, 528,562] | 250,547 | 0.685 |
| soccer-top-ml | 3 | 5000 | +0.02 | 113 | 113 | 565,000 | 286,383 | 0.596 | 0.587 | 0.578 | 1,680.43 | 0.663 [0.485, 0.884] | 216,768 [133,974, 313,718] | 126,522 | 0.492 |
| soccer-top-ml | 1 | 5000 | +0.02 | 113 | 113 | 565,000 | 213,425 | 0.610 | 0.601 | 0.597 | 1,179.24 | 0.624 [0.443, 0.844] | 152,116 [90,598, 225,896] | 83,666 | 0.435 |
| soccer-top-ml | 0.001 | 5000 | +0.02 | 113 | 113 | 565,000 | 140,101 | 0.624 | 0.614 | 0.591 | 728.30 | 0.587 [0.410, 0.827] | 93,947 [51,711, 144,077] | 47,182 | 0.395 |
| soccer-top-ml | 120 | 50 | +0.10 | 113 | 113 | 5,650 | 5,611 | 0.487 | 0.486 | 0.482 | 51.43 | 1.036 [0.832, 1.251] | 6,634 [4,363, 9,096] | 4,439 | 0.872 |
| soccer-top-ml | 60 | 50 | +0.10 | 113 | 113 | 5,650 | 5,650 | 0.488 | 0.484 | 0.478 | 51.58 | 1.032 [0.824, 1.248] | 6,653 [4,390, 9,051] | 4,479 | 0.902 |
| soccer-top-ml | 30 | 50 | +0.10 | 113 | 113 | 5,650 | 5,642 | 0.486 | 0.484 | 0.477 | 51.86 | 1.039 [0.832, 1.250] | 6,690 [4,452, 9,048] | 4,542 | 0.886 |
| soccer-top-ml | 10 | 50 | +0.10 | 113 | 113 | 5,650 | 5,650 | 0.494 | 0.491 | 0.480 | 50.27 | 1.005 [0.809, 1.206] | 6,485 [4,341, 8,778] | 4,448 | 0.866 |
| soccer-top-ml | 3 | 50 | +0.10 | 113 | 113 | 5,650 | 5,633 | 0.499 | 0.493 | 0.483 | 49.14 | 0.986 [0.791, 1.183] | 6,339 [4,209, 8,590] | 4,296 | 0.849 |
| soccer-top-ml | 1 | 50 | +0.10 | 113 | 113 | 5,650 | 5,606 | 0.508 | 0.501 | 0.490 | 47.15 | 0.950 [0.765, 1.142] | 6,082 [3,985, 8,316] | 4,010 | 0.788 |
| soccer-top-ml | 0.001 | 50 | +0.10 | 113 | 113 | 5,650 | 5,585 | 0.554 | 0.547 | 0.519 | 38.89 | 0.787 [0.603, 0.994] | 5,017 [3,188, 6,906] | 3,220 | 0.615 |
| soccer-top-ml | 120 | 500 | +0.10 | 113 | 113 | 56,500 | 55,215 | 0.489 | 0.487 | 0.483 | 500.19 | 1.024 [0.818, 1.245] | 64,522 [41,930, 88,733] | 42,926 | 0.853 |
| soccer-top-ml | 60 | 500 | +0.10 | 113 | 113 | 56,500 | 54,516 | 0.495 | 0.492 | 0.487 | 482.11 | 0.999 [0.779, 1.223] | 62,190 [40,561, 85,303] | 40,776 | 0.840 |
| soccer-top-ml | 30 | 500 | +0.10 | 113 | 113 | 56,500 | 55,197 | 0.498 | 0.492 | 0.485 | 482.63 | 0.988 [0.787, 1.190] | 62,257 [41,376, 84,721] | 41,965 | 0.871 |
| soccer-top-ml | 10 | 500 | +0.10 | 113 | 113 | 56,500 | 52,818 | 0.519 | 0.512 | 0.502 | 425.32 | 0.910 [0.735, 1.092] | 54,865 [36,441, 74,891] | 37,965 | 0.804 |
| soccer-top-ml | 3 | 500 | +0.10 | 113 | 113 | 56,500 | 50,239 | 0.531 | 0.518 | 0.510 | 384.60 | 0.865 [0.681, 1.046] | 49,611 [31,929, 68,239] | 32,659 | 0.737 |
| soccer-top-ml | 1 | 500 | +0.10 | 113 | 113 | 56,500 | 47,912 | 0.546 | 0.531 | 0.525 | 345.09 | 0.814 [0.635, 0.987] | 44,515 [28,701, 61,278] | 29,731 | 0.684 |
| soccer-top-ml | 0.001 | 500 | +0.10 | 113 | 113 | 56,500 | 51,398 | 0.580 | 0.561 | 0.534 | 322.10 | 0.708 [0.530, 0.906] | 41,550 [25,736, 58,136] | 25,937 | 0.525 |
| soccer-top-ml | 120 | 5000 | +0.10 | 113 | 113 | 565,000 | 529,592 | 0.494 | 0.486 | 0.483 | 4,702.59 | 1.003 [0.797, 1.224] | 606,612 [393,580, 836,414] | 404,425 | 0.838 |
| soccer-top-ml | 60 | 5000 | +0.10 | 113 | 113 | 565,000 | 519,884 | 0.508 | 0.499 | 0.494 | 4,368.36 | 0.949 [0.742, 1.164] | 563,498 [359,287, 779,662] | 361,933 | 0.793 |
| soccer-top-ml | 30 | 5000 | +0.10 | 113 | 113 | 565,000 | 507,619 | 0.527 | 0.517 | 0.511 | 3,949.25 | 0.879 [0.715, 1.055] | 509,435 [336,809, 695,953] | 346,991 | 0.791 |
| soccer-top-ml | 10 | 5000 | +0.10 | 113 | 113 | 565,000 | 472,132 | 0.546 | 0.536 | 0.527 | 3,398.41 | 0.813 [0.656, 0.976] | 438,379 [284,205, 605,401] | 294,057 | 0.702 |
| soccer-top-ml | 3 | 5000 | +0.10 | 113 | 113 | 565,000 | 374,565 | 0.583 | 0.565 | 0.557 | 2,317.93 | 0.699 [0.535, 0.891] | 299,001 [189,272, 424,640] | 184,793 | 0.538 |
| soccer-top-ml | 1 | 5000 | +0.10 | 113 | 113 | 565,000 | 354,485 | 0.603 | 0.577 | 0.577 | 2,021.02 | 0.644 [0.485, 0.822] | 260,702 [155,893, 376,867] | 144,994 | 0.472 |
| soccer-top-ml | 0.001 | 5000 | +0.10 | 113 | 113 | 565,000 | 379,778 | 0.641 | 0.603 | 0.577 | 1,833.39 | 0.546 [0.388, 0.728] | 236,499 [133,515, 351,192] | 126,522 | 0.372 |
| soccer-other-ml | 120 | 50 | +0.02 | 406 | 405 | 20,300 | 18,937 | 0.450 | 0.448 | 0.437 | 56.09 | 1.203 [1.035, 1.383] | 25,997 [21,199, 31,263] | 22,664 | 1.073 |
| soccer-other-ml | 60 | 50 | +0.02 | 406 | 402 | 20,300 | 18,939 | 0.429 | 0.427 | 0.415 | 61.09 | 1.310 [1.099, 1.546] | 28,311 [22,840, 34,807] | 23,718 | 1.124 |
| soccer-other-ml | 30 | 50 | +0.02 | 406 | 403 | 20,300 | 18,525 | 0.457 | 0.455 | 0.439 | 53.38 | 1.170 [0.998, 1.358] | 24,741 [19,959, 30,104] | 21,530 | 1.043 |
| soccer-other-ml | 10 | 50 | +0.02 | 406 | 401 | 20,300 | 17,788 | 0.467 | 0.464 | 0.447 | 49.22 | 1.123 [0.957, 1.297] | 22,810 [18,453, 27,922] | 19,983 | 1.012 |
| soccer-other-ml | 3 | 50 | +0.02 | 406 | 400 | 20,300 | 16,253 | 0.520 | 0.517 | 0.489 | 36.24 | 0.905 [0.778, 1.047] | 16,797 [13,586, 20,335] | 14,407 | 0.803 |
| soccer-other-ml | 1 | 50 | +0.02 | 406 | 395 | 20,300 | 15,778 | 0.550 | 0.546 | 0.508 | 31.18 | 0.802 [0.690, 0.927] | 14,452 [11,721, 17,480] | 12,437 | 0.718 |
| soccer-other-ml | 0.001 | 50 | +0.02 | 406 | 393 | 20,300 | 16,852 | 0.597 | 0.593 | 0.528 | 27.41 | 0.660 [0.574, 0.753] | 12,702 [10,405, 15,310] | 11,162 | 0.604 |
| soccer-other-ml | 120 | 500 | +0.02 | 406 | 405 | 203,000 | 167,938 | 0.460 | 0.456 | 0.449 | 477.39 | 1.154 [0.993, 1.321] | 221,254 [179,807, 266,624] | 193,790 | 1.038 |
| soccer-other-ml | 60 | 500 | +0.02 | 406 | 402 | 203,000 | 162,846 | 0.454 | 0.450 | 0.442 | 473.62 | 1.181 [1.008, 1.370] | 219,506 [178,002, 264,607] | 189,357 | 1.043 |
| soccer-other-ml | 30 | 500 | +0.02 | 406 | 403 | 203,000 | 151,186 | 0.481 | 0.477 | 0.466 | 395.39 | 1.062 [0.904, 1.241] | 183,250 [146,266, 223,127] | 156,566 | 0.932 |
| soccer-other-ml | 10 | 500 | +0.02 | 406 | 401 | 203,000 | 136,125 | 0.474 | 0.469 | 0.457 | 366.05 | 1.092 [0.927, 1.262] | 169,652 [135,964, 208,099] | 146,973 | 0.967 |
| soccer-other-ml | 3 | 500 | +0.02 | 406 | 400 | 203,000 | 106,691 | 0.567 | 0.562 | 0.540 | 196.17 | 0.747 [0.621, 0.887] | 90,920 [70,590, 113,658] | 74,317 | 0.640 |
| soccer-other-ml | 1 | 500 | +0.02 | 406 | 395 | 203,000 | 95,638 | 0.598 | 0.591 | 0.561 | 154.94 | 0.658 [0.539, 0.799] | 71,811 [55,464, 91,841] | 55,796 | 0.542 |
| soccer-other-ml | 0.001 | 500 | +0.02 | 406 | 393 | 203,000 | 97,748 | 0.643 | 0.637 | 0.568 | 130.17 | 0.541 [0.457, 0.638] | 60,332 [47,938, 75,142] | 48,846 | 0.462 |
| soccer-other-ml | 120 | 5000 | +0.02 | 406 | 405 | 2,030,000 | 1,135,171 | 0.535 | 0.525 | 0.519 | 2,384.47 | 0.853 [0.750, 0.958] | 1,105,130 [901,990, 1,317,963] | 968,423 | 0.783 |
| soccer-other-ml | 60 | 5000 | +0.02 | 406 | 402 | 2,030,000 | 1,037,619 | 0.544 | 0.535 | 0.530 | 2,099.02 | 0.821 [0.723, 0.926] | 972,831 [793,796, 1,162,784] | 849,556 | 0.757 |
| soccer-other-ml | 30 | 5000 | +0.02 | 406 | 403 | 2,030,000 | 954,716 | 0.553 | 0.544 | 0.537 | 1,861.71 | 0.792 [0.690, 0.904] | 862,845 [697,650, 1,041,852] | 749,338 | 0.723 |
| soccer-other-ml | 10 | 5000 | +0.02 | 406 | 401 | 2,030,000 | 806,032 | 0.549 | 0.540 | 0.532 | 1,600.04 | 0.806 [0.699, 0.928] | 741,572 [591,762, 908,357] | 639,702 | 0.730 |
| soccer-other-ml | 3 | 5000 | +0.02 | 406 | 400 | 2,030,000 | 515,199 | 0.637 | 0.627 | 0.610 | 707.17 | 0.557 [0.457, 0.670] | 327,753 [246,506, 419,251] | 258,695 | 0.473 |
| soccer-other-ml | 1 | 5000 | +0.02 | 406 | 395 | 2,030,000 | 407,916 | 0.685 | 0.675 | 0.650 | 450.84 | 0.449 [0.360, 0.543] | 208,949 [155,535, 273,028] | 161,209 | 0.368 |
| soccer-other-ml | 0.001 | 5000 | +0.02 | 406 | 393 | 2,030,000 | 346,328 | 0.692 | 0.682 | 0.621 | 369.08 | 0.433 [0.341, 0.528] | 171,056 [123,130, 224,430] | 127,627 | 0.348 |
| soccer-other-ml | 120 | 50 | +0.10 | 406 | 405 | 20,300 | 19,627 | 0.443 | 0.439 | 0.427 | 59.77 | 1.236 [1.067, 1.419] | 27,703 [22,638, 33,185] | 24,320 | 1.112 |
| soccer-other-ml | 60 | 50 | +0.10 | 406 | 402 | 20,300 | 19,811 | 0.427 | 0.423 | 0.410 | 64.41 | 1.320 [1.116, 1.551] | 29,850 [24,027, 36,681] | 25,241 | 1.142 |
| soccer-other-ml | 30 | 50 | +0.10 | 406 | 403 | 20,300 | 19,477 | 0.453 | 0.447 | 0.430 | 57.07 | 1.190 [1.026, 1.372] | 26,449 [21,479, 31,940] | 23,238 | 1.070 |
| soccer-other-ml | 10 | 50 | +0.10 | 406 | 401 | 20,300 | 19,177 | 0.462 | 0.456 | 0.436 | 54.02 | 1.144 [0.982, 1.320] | 25,035 [20,309, 30,341] | 22,123 | 1.038 |
| soccer-other-ml | 3 | 50 | +0.10 | 406 | 400 | 20,300 | 18,867 | 0.505 | 0.493 | 0.464 | 44.78 | 0.964 [0.838, 1.104] | 20,756 [17,010, 25,052] | 17,945 | 0.854 |
| soccer-other-ml | 1 | 50 | +0.10 | 406 | 395 | 20,300 | 18,086 | 0.539 | 0.528 | 0.488 | 37.35 | 0.838 [0.722, 0.972] | 17,310 [14,089, 21,014] | 14,802 | 0.742 |
| soccer-other-ml | 0.001 | 50 | +0.10 | 406 | 393 | 20,300 | 18,813 | 0.586 | 0.577 | 0.509 | 31.95 | 0.690 [0.596, 0.796] | 14,809 [12,070, 17,801] | 12,834 | 0.619 |
| soccer-other-ml | 120 | 500 | +0.10 | 406 | 405 | 203,000 | 179,588 | 0.460 | 0.453 | 0.445 | 509.53 | 1.152 [0.991, 1.320] | 236,150 [192,656, 284,526] | 206,434 | 1.033 |
| soccer-other-ml | 60 | 500 | +0.10 | 406 | 402 | 203,000 | 181,699 | 0.458 | 0.448 | 0.437 | 521.72 | 1.166 [0.997, 1.350] | 241,800 [195,755, 291,751] | 207,007 | 1.025 |
| soccer-other-ml | 30 | 500 | +0.10 | 406 | 403 | 203,000 | 170,549 | 0.478 | 0.469 | 0.453 | 450.23 | 1.072 [0.921, 1.240] | 208,666 [167,821, 252,532] | 181,283 | 0.953 |
| soccer-other-ml | 10 | 500 | +0.10 | 406 | 401 | 203,000 | 162,907 | 0.478 | 0.466 | 0.448 | 431.55 | 1.076 [0.917, 1.238] | 200,011 [160,982, 242,543] | 176,395 | 0.973 |
| soccer-other-ml | 3 | 500 | +0.10 | 406 | 400 | 203,000 | 145,970 | 0.565 | 0.545 | 0.517 | 271.49 | 0.755 [0.641, 0.876] | 125,825 [100,984, 152,732] | 107,537 | 0.671 |
| soccer-other-ml | 1 | 500 | +0.10 | 406 | 395 | 203,000 | 138,674 | 0.596 | 0.573 | 0.532 | 226.67 | 0.664 [0.561, 0.778] | 105,055 [83,904, 129,404] | 88,004 | 0.585 |
| soccer-other-ml | 0.001 | 500 | +0.10 | 406 | 393 | 203,000 | 157,565 | 0.630 | 0.604 | 0.530 | 222.88 | 0.574 [0.500, 0.656] | 103,296 [84,407, 124,192] | 90,012 | 0.522 |
| soccer-other-ml | 120 | 5000 | +0.10 | 406 | 405 | 2,030,000 | 1,410,100 | 0.512 | 0.494 | 0.488 | 3,243.53 | 0.934 [0.817, 1.056] | 1,503,279 [1,229,511, 1,799,975] | 1,319,025 | 0.852 |
| soccer-other-ml | 60 | 5000 | +0.10 | 406 | 402 | 2,030,000 | 1,354,753 | 0.527 | 0.508 | 0.499 | 2,931.31 | 0.878 [0.770, 0.994] | 1,358,571 [1,110,124, 1,619,540] | 1,181,982 | 0.799 |
| soccer-other-ml | 30 | 5000 | +0.10 | 406 | 403 | 2,030,000 | 1,238,111 | 0.537 | 0.518 | 0.507 | 2,575.07 | 0.844 [0.732, 0.979] | 1,193,466 [959,626, 1,449,530] | 1,027,257 | 0.757 |
| soccer-other-ml | 10 | 5000 | +0.10 | 406 | 401 | 2,030,000 | 1,118,838 | 0.538 | 0.516 | 0.503 | 2,323.08 | 0.843 [0.732, 0.962] | 1,076,679 [869,079, 1,307,473] | 945,013 | 0.777 |
| soccer-other-ml | 3 | 5000 | +0.10 | 406 | 400 | 2,030,000 | 822,338 | 0.632 | 0.606 | 0.574 | 1,152.90 | 0.569 [0.470, 0.675] | 534,333 [409,056, 673,312] | 425,730 | 0.484 |
| soccer-other-ml | 1 | 5000 | +0.10 | 406 | 395 | 2,030,000 | 794,654 | 0.694 | 0.663 | 0.608 | 838.48 | 0.428 [0.358, 0.505] | 388,611 [303,323, 489,120] | 313,819 | 0.364 |
| soccer-other-ml | 0.001 | 5000 | +0.10 | 406 | 393 | 2,030,000 | 910,197 | 0.702 | 0.662 | 0.565 | 927.65 | 0.414 [0.341, 0.501] | 429,939 [332,284, 544,208] | 341,448 | 0.345 |

### in: buyer E0 (exit at t0 + 600 s and hold)

| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L | exit: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD | hold: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pooled | 120 | 50 | +0.02 | 49 | 49 | 2,450 | 2,286 | 0.328 | 0.326 | 0.321 | 30.35 | 0.651 | 1,698 | 583 | 0.277 | 39.08 | 0.838 | 2,186 | 494 | 0.241 |
| pooled | 60 | 50 | +0.02 | 49 | 49 | 2,450 | 2,409 | 0.292 | 0.292 | 0.291 | 31.76 | 0.646 | 1,776 | 613 | 0.274 | 39.08 | 0.795 | 2,186 | 442 | 0.203 |
| pooled | 30 | 50 | +0.02 | 49 | 49 | 2,450 | 2,323 | 0.320 | 0.319 | 0.311 | 30.56 | 0.645 | 1,710 | 574 | 0.269 | 37.91 | 0.800 | 2,121 | 409 | 0.197 |
| pooled | 10 | 50 | +0.02 | 49 | 49 | 2,450 | 2,326 | 0.311 | 0.310 | 0.304 | 32.07 | 0.676 | 1,794 | 630 | 0.294 | 39.74 | 0.837 | 2,223 | 525 | 0.252 |
| pooled | 3 | 50 | +0.02 | 49 | 49 | 2,450 | 2,086 | 0.319 | 0.317 | 0.305 | 27.69 | 0.651 | 1,549 | 440 | 0.233 | 36.07 | 0.848 | 2,018 | 350 | 0.182 |
| pooled | 1 | 50 | +0.02 | 49 | 49 | 2,450 | 1,969 | 0.405 | 0.401 | 0.362 | 21.90 | 0.545 | 1,225 | 176 | 0.102 | 29.29 | 0.729 | 1,639 | 240 | 0.139 |
| pooled | 0.001 | 50 | +0.02 | 49 | 49 | 2,450 | 2,030 | 0.519 | 0.516 | 0.365 | 2.55 | 0.062 | 143 | -178 | -0.101 | 9.65 | 0.233 | 540 | -182 | -0.103 |
| pooled | 120 | 500 | +0.02 | 49 | 49 | 24,500 | 20,740 | 0.349 | 0.346 | 0.342 | 245.13 | 0.579 | 13,712 | 4,227 | 0.219 | 374.31 | 0.884 | 20,938 | 5,778 | 0.288 |
| pooled | 60 | 500 | +0.02 | 49 | 49 | 24,500 | 23,251 | 0.293 | 0.291 | 0.290 | 299.32 | 0.631 | 16,743 | 5,320 | 0.249 | 371.80 | 0.784 | 20,797 | 3,636 | 0.175 |
| pooled | 30 | 500 | +0.02 | 49 | 49 | 24,500 | 21,051 | 0.331 | 0.329 | 0.326 | 253.53 | 0.590 | 14,182 | 3,571 | 0.183 | 357.42 | 0.832 | 19,993 | 4,119 | 0.213 |
| pooled | 10 | 500 | +0.02 | 49 | 49 | 24,500 | 21,071 | 0.314 | 0.312 | 0.308 | 284.25 | 0.661 | 15,900 | 4,946 | 0.247 | 341.09 | 0.793 | 19,079 | 4,109 | 0.206 |
| pooled | 3 | 500 | +0.02 | 49 | 49 | 24,500 | 14,278 | 0.323 | 0.316 | 0.309 | 178.80 | 0.614 | 10,001 | 1,863 | 0.161 | 206.11 | 0.707 | 11,529 | 1,438 | 0.119 |
| pooled | 1 | 500 | +0.02 | 49 | 49 | 24,500 | 13,438 | 0.487 | 0.481 | 0.446 | 115.99 | 0.423 | 6,488 | 874 | 0.086 | 167.52 | 0.611 | 9,370 | 2,205 | 0.181 |
| pooled | 0.001 | 500 | +0.02 | 49 | 49 | 24,500 | 12,634 | 0.595 | 0.589 | 0.457 | 21.34 | 0.083 | 1,194 | -1,220 | -0.113 | 86.44 | 0.335 | 4,835 | -88 | -0.009 |
| pooled | 120 | 5000 | +0.02 | 49 | 49 | 245,000 | 160,630 | 0.391 | 0.385 | 0.383 | 1,139.77 | 0.348 | 63,754 | 16,770 | 0.110 | 2,820.51 | 0.860 | 157,768 | 37,393 | 0.271 |
| pooled | 60 | 5000 | +0.02 | 49 | 49 | 245,000 | 180,752 | 0.349 | 0.342 | 0.340 | 1,830.21 | 0.496 | 102,375 | 33,490 | 0.193 | 3,342.13 | 0.906 | 186,945 | 39,637 | 0.235 |
| pooled | 30 | 5000 | +0.02 | 49 | 49 | 245,000 | 155,356 | 0.372 | 0.366 | 0.367 | 1,674.14 | 0.528 | 93,645 | 18,189 | 0.155 | 3,025.37 | 0.954 | 169,227 | 35,398 | 0.265 |
| pooled | 10 | 5000 | +0.02 | 49 | 49 | 245,000 | 155,637 | 0.338 | 0.331 | 0.328 | 1,759.04 | 0.554 | 98,394 | 26,757 | 0.214 | 3,206.74 | 1.010 | 179,372 | 52,654 | 0.377 |
| pooled | 3 | 5000 | +0.02 | 49 | 49 | 245,000 | 59,079 | 0.382 | 0.372 | 0.366 | 561.36 | 0.466 | 31,400 | 4,032 | 0.085 | 986.80 | 0.818 | 55,198 | 5,842 | 0.175 |
| pooled | 1 | 5000 | +0.02 | 49 | 49 | 245,000 | 54,212 | 0.531 | 0.524 | 0.493 | 361.94 | 0.327 | 20,245 | 200 | 0.005 | 697.14 | 0.630 | 38,995 | 4,675 | 0.153 |
| pooled | 0.001 | 5000 | +0.02 | 49 | 49 | 245,000 | 54,784 | 0.697 | 0.687 | 0.560 | 37.67 | 0.034 | 2,107 | -6,019 | -0.138 | 259.09 | 0.232 | 14,492 | -1,778 | -0.043 |
| pooled | 120 | 50 | +0.10 | 49 | 49 | 2,450 | 2,450 | 0.322 | 0.315 | 0.309 | 29.45 | 0.589 | 1,648 | 528 | 0.231 | 36.63 | 0.733 | 2,049 | 371 | 0.167 |
| pooled | 60 | 50 | +0.10 | 49 | 49 | 2,450 | 2,409 | 0.292 | 0.292 | 0.291 | 31.76 | 0.646 | 1,776 | 613 | 0.274 | 39.08 | 0.795 | 2,186 | 442 | 0.203 |
| pooled | 30 | 50 | +0.10 | 49 | 49 | 2,450 | 2,382 | 0.315 | 0.311 | 0.304 | 29.65 | 0.610 | 1,659 | 524 | 0.237 | 37.23 | 0.766 | 2,083 | 371 | 0.173 |
| pooled | 10 | 50 | +0.10 | 49 | 49 | 2,450 | 2,354 | 0.312 | 0.310 | 0.304 | 31.74 | 0.661 | 1,775 | 612 | 0.281 | 39.15 | 0.815 | 2,190 | 492 | 0.232 |
| pooled | 3 | 50 | +0.10 | 49 | 49 | 2,450 | 2,282 | 0.324 | 0.318 | 0.304 | 28.43 | 0.611 | 1,590 | 447 | 0.214 | 35.79 | 0.769 | 2,002 | 312 | 0.154 |
| pooled | 1 | 50 | +0.10 | 49 | 49 | 2,450 | 2,237 | 0.406 | 0.396 | 0.355 | 21.53 | 0.472 | 1,204 | 158 | 0.078 | 27.69 | 0.606 | 1,549 | 134 | 0.066 |
| pooled | 0.001 | 50 | +0.10 | 49 | 49 | 2,450 | 2,450 | 0.524 | 0.515 | 0.364 | 1.57 | 0.031 | 88 | -227 | -0.097 | 7.44 | 0.149 | 416 | -284 | -0.128 |
| pooled | 120 | 500 | +0.10 | 49 | 49 | 24,500 | 23,114 | 0.337 | 0.325 | 0.321 | 257.07 | 0.545 | 14,380 | 4,315 | 0.199 | 372.27 | 0.789 | 20,823 | 4,505 | 0.213 |
| pooled | 60 | 500 | +0.10 | 49 | 49 | 24,500 | 24,009 | 0.297 | 0.294 | 0.293 | 296.11 | 0.604 | 16,563 | 5,141 | 0.231 | 384.58 | 0.785 | 21,512 | 4,350 | 0.200 |
| pooled | 30 | 500 | +0.10 | 49 | 49 | 24,500 | 22,110 | 0.332 | 0.327 | 0.321 | 258.52 | 0.573 | 14,461 | 3,850 | 0.186 | 353.16 | 0.783 | 19,754 | 3,592 | 0.177 |
| pooled | 10 | 500 | +0.10 | 49 | 49 | 24,500 | 22,230 | 0.318 | 0.314 | 0.310 | 297.87 | 0.657 | 16,661 | 5,253 | 0.254 | 358.82 | 0.791 | 20,071 | 4,914 | 0.231 |
| pooled | 3 | 500 | +0.10 | 49 | 49 | 24,500 | 19,596 | 0.342 | 0.326 | 0.317 | 231.74 | 0.579 | 12,963 | 3,133 | 0.177 | 283.83 | 0.710 | 15,876 | 2,679 | 0.156 |
| pooled | 1 | 500 | +0.10 | 49 | 49 | 24,500 | 19,172 | 0.458 | 0.437 | 0.395 | 161.69 | 0.413 | 9,045 | 442 | 0.026 | 238.52 | 0.610 | 13,342 | 1,286 | 0.075 |
| pooled | 0.001 | 500 | +0.10 | 49 | 49 | 24,500 | 22,904 | 0.554 | 0.525 | 0.381 | -13.57 | -0.029 | -759 | -3,627 | -0.168 | 54.33 | 0.116 | 3,039 | -2,969 | -0.145 |
| pooled | 120 | 5000 | +0.10 | 49 | 49 | 245,000 | 194,731 | 0.380 | 0.364 | 0.361 | 1,438.45 | 0.362 | 80,461 | 17,897 | 0.096 | 3,230.65 | 0.813 | 180,709 | 51,235 | 0.271 |
| pooled | 60 | 5000 | +0.10 | 49 | 49 | 245,000 | 213,029 | 0.336 | 0.321 | 0.319 | 1,847.95 | 0.425 | 103,367 | 28,372 | 0.145 | 3,445.36 | 0.792 | 192,719 | 35,436 | 0.179 |
| pooled | 30 | 5000 | +0.10 | 49 | 49 | 245,000 | 193,178 | 0.375 | 0.360 | 0.359 | 1,586.87 | 0.403 | 88,763 | 12,743 | 0.071 | 3,144.61 | 0.798 | 175,897 | 34,311 | 0.196 |
| pooled | 10 | 5000 | +0.10 | 49 | 49 | 245,000 | 195,107 | 0.340 | 0.325 | 0.321 | 1,837.74 | 0.462 | 102,796 | 26,962 | 0.153 | 3,271.45 | 0.822 | 182,992 | 47,750 | 0.261 |
| pooled | 3 | 5000 | +0.10 | 49 | 49 | 245,000 | 118,858 | 0.398 | 0.366 | 0.358 | 764.28 | 0.315 | 42,751 | 1,269 | 0.012 | 1,503.36 | 0.620 | 84,092 | 10,773 | 0.126 |
| pooled | 1 | 5000 | +0.10 | 49 | 49 | 245,000 | 113,491 | 0.599 | 0.571 | 0.511 | 387.95 | 0.167 | 21,701 | -4,574 | -0.048 | 950.40 | 0.410 | 53,161 | 11,210 | 0.125 |
| pooled | 0.001 | 5000 | +0.10 | 49 | 49 | 245,000 | 150,472 | 0.709 | 0.666 | 0.515 | -255.90 | -0.083 | -14,314 | -25,131 | -0.175 | 352.71 | 0.115 | 19,729 | -939 | -0.008 |
| soccer-top-ml | 120 | 50 | +0.02 | 22 | 22 | 1,100 | 1,015 | 0.366 | 0.364 | 0.358 | 32.29 | 0.700 | 811 | 10 | 0.028 | 48.07 | 1.042 | 1,207 | 71 | 0.189 |
| soccer-top-ml | 60 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.343 | 0.343 | 0.338 | 33.84 | 0.677 | 850 | 30 | 0.066 | 44.25 | 0.885 | 1,111 | -20 | -0.044 |
| soccer-top-ml | 30 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.351 | 0.349 | 0.343 | 32.87 | 0.657 | 826 | 30 | 0.066 | 43.35 | 0.867 | 1,089 | -20 | -0.043 |
| soccer-top-ml | 10 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.349 | 0.348 | 0.341 | 33.43 | 0.669 | 840 | 29 | 0.063 | 42.67 | 0.853 | 1,072 | -21 | -0.046 |
| soccer-top-ml | 3 | 50 | +0.02 | 22 | 22 | 1,100 | 1,059 | 0.360 | 0.357 | 0.346 | 30.40 | 0.631 | 763 | 12 | 0.028 | 41.04 | 0.852 | 1,031 | 2 | 0.005 |
| soccer-top-ml | 1 | 50 | +0.02 | 22 | 22 | 1,100 | 979 | 0.396 | 0.393 | 0.379 | 29.81 | 0.670 | 749 | 1 | 0.001 | 34.30 | 0.771 | 861 | 60 | 0.161 |
| soccer-top-ml | 0.001 | 50 | +0.02 | 22 | 22 | 1,100 | 854 | 0.560 | 0.558 | 0.411 | 4.53 | 0.117 | 114 | -80 | -0.157 | 9.47 | 0.244 | 238 | -122 | -0.240 |
| soccer-top-ml | 120 | 500 | +0.02 | 22 | 22 | 11,000 | 9,033 | 0.406 | 0.403 | 0.401 | 222.76 | 0.543 | 5,594 | 107 | 0.031 | 412.33 | 1.004 | 10,355 | 992 | 0.287 |
| soccer-top-ml | 60 | 500 | +0.02 | 22 | 22 | 11,000 | 10,884 | 0.346 | 0.344 | 0.338 | 317.13 | 0.641 | 7,964 | 246 | 0.054 | 428.08 | 0.865 | 10,751 | -213 | -0.047 |
| soccer-top-ml | 30 | 500 | +0.02 | 22 | 22 | 11,000 | 10,150 | 0.377 | 0.375 | 0.372 | 251.50 | 0.545 | 6,316 | 234 | 0.051 | 383.51 | 0.831 | 9,632 | -213 | -0.047 |
| soccer-top-ml | 10 | 500 | +0.02 | 22 | 22 | 11,000 | 10,155 | 0.366 | 0.364 | 0.359 | 285.55 | 0.619 | 7,171 | 236 | 0.052 | 304.59 | 0.660 | 7,650 | -213 | -0.047 |
| soccer-top-ml | 3 | 500 | +0.02 | 22 | 22 | 11,000 | 8,347 | 0.391 | 0.384 | 0.374 | 242.90 | 0.640 | 6,100 | 30 | 0.008 | 302.83 | 0.798 | 7,605 | 586 | 0.121 |
| soccer-top-ml | 1 | 500 | +0.02 | 22 | 22 | 11,000 | 7,889 | 0.442 | 0.437 | 0.425 | 220.09 | 0.614 | 5,527 | 6 | 0.002 | 301.27 | 0.840 | 7,566 | 854 | 0.255 |
| soccer-top-ml | 0.001 | 500 | +0.02 | 22 | 22 | 11,000 | 5,683 | 0.629 | 0.625 | 0.514 | 30.99 | 0.120 | 778 | -667 | -0.218 | 47.65 | 0.184 | 1,197 | -1,075 | -0.432 |
| soccer-top-ml | 120 | 5000 | +0.02 | 22 | 22 | 110,000 | 67,992 | 0.402 | 0.397 | 0.397 | 1,340.75 | 0.434 | 33,672 | -412 | -0.009 | 2,868.84 | 0.928 | 72,048 | 410 | 0.010 |
| soccer-top-ml | 60 | 5000 | +0.02 | 22 | 22 | 110,000 | 89,843 | 0.368 | 0.363 | 0.358 | 2,082.62 | 0.510 | 52,303 | 1,408 | 0.031 | 3,426.27 | 0.839 | 86,048 | -3,143 | -0.054 |
| soccer-top-ml | 30 | 5000 | +0.02 | 22 | 22 | 110,000 | 83,057 | 0.401 | 0.397 | 0.398 | 2,243.14 | 0.594 | 56,335 | -584 | -0.023 | 2,889.01 | 0.765 | 72,555 | -5,008 | -0.139 |
| soccer-top-ml | 10 | 5000 | +0.02 | 22 | 22 | 110,000 | 84,094 | 0.371 | 0.365 | 0.361 | 2,224.34 | 0.582 | 55,862 | 771 | 0.019 | 2,815.13 | 0.736 | 70,699 | -4,070 | -0.101 |
| soccer-top-ml | 3 | 5000 | +0.02 | 22 | 22 | 110,000 | 34,940 | 0.443 | 0.432 | 0.430 | 930.91 | 0.586 | 23,379 | -117 | -0.006 | 1,555.64 | 0.980 | 39,068 | 3,445 | 0.282 |
| soccer-top-ml | 1 | 5000 | +0.02 | 22 | 22 | 110,000 | 31,497 | 0.466 | 0.459 | 0.452 | 748.38 | 0.523 | 18,795 | -598 | -0.031 | 1,403.76 | 0.980 | 35,254 | 4,005 | 0.390 |
| soccer-top-ml | 0.001 | 5000 | +0.02 | 22 | 22 | 110,000 | 22,530 | 0.674 | 0.666 | 0.578 | 130.72 | 0.128 | 3,283 | -2,910 | -0.284 | 252.69 | 0.247 | 6,346 | -2,737 | -0.277 |
| soccer-top-ml | 120 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.358 | 0.352 | 0.344 | 32.02 | 0.640 | 804 | -2 | -0.005 | 44.09 | 0.882 | 1,107 | -16 | -0.034 |
| soccer-top-ml | 60 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.343 | 0.343 | 0.338 | 33.84 | 0.677 | 850 | 30 | 0.066 | 44.25 | 0.885 | 1,111 | -20 | -0.044 |
| soccer-top-ml | 30 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.351 | 0.349 | 0.343 | 32.87 | 0.657 | 826 | 30 | 0.066 | 43.35 | 0.867 | 1,089 | -20 | -0.043 |
| soccer-top-ml | 10 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.349 | 0.348 | 0.341 | 33.43 | 0.669 | 840 | 29 | 0.063 | 42.67 | 0.853 | 1,072 | -21 | -0.046 |
| soccer-top-ml | 3 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.357 | 0.353 | 0.342 | 31.82 | 0.636 | 799 | 13 | 0.028 | 41.59 | 0.832 | 1,045 | -26 | -0.057 |
| soccer-top-ml | 1 | 50 | +0.10 | 22 | 22 | 1,100 | 1,040 | 0.391 | 0.384 | 0.368 | 29.17 | 0.617 | 733 | -13 | -0.030 | 32.33 | 0.684 | 812 | -5 | -0.013 |
| soccer-top-ml | 0.001 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.566 | 0.556 | 0.410 | 3.93 | 0.079 | 99 | -92 | -0.124 | 9.61 | 0.192 | 241 | -109 | -0.147 |
| soccer-top-ml | 120 | 500 | +0.10 | 22 | 22 | 11,000 | 9,874 | 0.392 | 0.382 | 0.377 | 272.29 | 0.607 | 6,838 | 56 | 0.015 | 458.07 | 1.021 | 11,504 | 726 | 0.195 |
| soccer-top-ml | 60 | 500 | +0.10 | 22 | 22 | 11,000 | 11,000 | 0.347 | 0.344 | 0.339 | 318.13 | 0.636 | 7,989 | 246 | 0.054 | 434.60 | 0.869 | 10,915 | -213 | -0.047 |
| soccer-top-ml | 30 | 500 | +0.10 | 22 | 22 | 11,000 | 10,377 | 0.373 | 0.369 | 0.366 | 265.77 | 0.563 | 6,675 | 234 | 0.051 | 395.01 | 0.837 | 9,920 | -213 | -0.047 |
| soccer-top-ml | 10 | 500 | +0.10 | 22 | 22 | 11,000 | 10,616 | 0.363 | 0.359 | 0.353 | 317.44 | 0.658 | 7,972 | 236 | 0.052 | 351.60 | 0.729 | 8,830 | -213 | -0.047 |
| soccer-top-ml | 3 | 500 | +0.10 | 22 | 22 | 11,000 | 10,125 | 0.390 | 0.374 | 0.364 | 278.21 | 0.605 | 6,987 | -59 | -0.014 | 340.12 | 0.739 | 8,542 | 113 | 0.027 |
| soccer-top-ml | 1 | 500 | +0.10 | 22 | 22 | 11,000 | 9,594 | 0.435 | 0.420 | 0.403 | 260.10 | 0.596 | 6,532 | -160 | -0.040 | 332.53 | 0.762 | 8,351 | 273 | 0.068 |
| soccer-top-ml | 0.001 | 500 | +0.10 | 22 | 22 | 11,000 | 10,607 | 0.586 | 0.559 | 0.426 | 13.50 | 0.028 | 339 | -1,260 | -0.147 | 67.34 | 0.140 | 1,691 | -1,322 | -0.207 |
| soccer-top-ml | 120 | 5000 | +0.10 | 22 | 22 | 110,000 | 88,987 | 0.421 | 0.408 | 0.406 | 1,822.61 | 0.451 | 45,773 | 336 | 0.010 | 3,756.28 | 0.929 | 94,336 | 9,637 | 0.279 |
| soccer-top-ml | 60 | 5000 | +0.10 | 22 | 22 | 110,000 | 101,154 | 0.363 | 0.354 | 0.348 | 2,338.04 | 0.508 | 58,718 | 1,408 | 0.031 | 3,584.83 | 0.780 | 90,030 | -5,166 | -0.084 |
| soccer-top-ml | 30 | 5000 | +0.10 | 22 | 22 | 110,000 | 94,576 | 0.413 | 0.404 | 0.404 | 2,221.28 | 0.517 | 55,785 | -154 | -0.004 | 3,045.62 | 0.708 | 76,488 | -2,966 | -0.065 |
| soccer-top-ml | 10 | 5000 | +0.10 | 22 | 22 | 110,000 | 98,759 | 0.385 | 0.375 | 0.370 | 2,432.95 | 0.542 | 61,101 | 989 | 0.022 | 2,957.44 | 0.659 | 74,273 | -2,875 | -0.063 |
| soccer-top-ml | 3 | 5000 | +0.10 | 22 | 22 | 110,000 | 66,141 | 0.486 | 0.455 | 0.448 | 1,415.38 | 0.471 | 35,546 | -1,247 | -0.039 | 2,182.63 | 0.726 | 54,815 | 6,182 | 0.191 |
| soccer-top-ml | 1 | 5000 | +0.10 | 22 | 22 | 110,000 | 56,161 | 0.528 | 0.503 | 0.490 | 981.24 | 0.384 | 24,643 | -1,632 | -0.056 | 1,705.27 | 0.668 | 42,826 | 5,642 | 0.192 |
| soccer-top-ml | 0.001 | 5000 | +0.10 | 22 | 22 | 110,000 | 76,685 | 0.708 | 0.659 | 0.546 | -132.51 | -0.038 | -3,328 | -10,968 | -0.182 | 451.08 | 0.129 | 11,329 | -1,929 | -0.039 |
| soccer-other-ml | 120 | 50 | +0.02 | 27 | 27 | 1,350 | 1,271 | 0.303 | 0.301 | 0.296 | 28.77 | 0.611 | 887 | 199 | 0.200 | 31.75 | 0.675 | 979 | -96 | -0.103 |
| soccer-other-ml | 60 | 50 | +0.02 | 27 | 27 | 1,350 | 1,309 | 0.260 | 0.259 | 0.261 | 30.06 | 0.620 | 927 | 203 | 0.196 | 34.87 | 0.719 | 1,075 | -55 | -0.056 |
| soccer-other-ml | 30 | 50 | +0.02 | 27 | 27 | 1,350 | 1,223 | 0.296 | 0.295 | 0.287 | 28.68 | 0.633 | 884 | 196 | 0.208 | 33.48 | 0.739 | 1,032 | -93 | -0.105 |
| soccer-other-ml | 10 | 50 | +0.02 | 27 | 27 | 1,350 | 1,226 | 0.284 | 0.283 | 0.277 | 30.96 | 0.682 | 954 | 220 | 0.220 | 37.36 | 0.823 | 1,152 | 25 | 0.028 |
| soccer-other-ml | 3 | 50 | +0.02 | 27 | 27 | 1,350 | 1,026 | 0.286 | 0.283 | 0.272 | 25.49 | 0.671 | 786 | 109 | 0.132 | 32.03 | 0.843 | 987 | -49 | -0.064 |
| soccer-other-ml | 1 | 50 | +0.02 | 27 | 27 | 1,350 | 990 | 0.414 | 0.409 | 0.344 | 15.45 | 0.421 | 476 | -17 | -0.022 | 25.22 | 0.688 | 777 | -122 | -0.156 |
| soccer-other-ml | 0.001 | 50 | +0.02 | 27 | 27 | 1,350 | 1,176 | 0.493 | 0.490 | 0.336 | 0.94 | 0.021 | 29 | -150 | -0.147 | 9.81 | 0.225 | 302 | -226 | -0.273 |
| soccer-other-ml | 120 | 500 | +0.02 | 27 | 27 | 13,500 | 11,708 | 0.315 | 0.312 | 0.307 | 263.36 | 0.607 | 8,117 | 1,486 | 0.169 | 343.34 | 0.792 | 10,582 | -76 | -0.009 |
| soccer-other-ml | 60 | 500 | +0.02 | 27 | 27 | 13,500 | 12,367 | 0.258 | 0.256 | 0.257 | 284.80 | 0.622 | 8,778 | 1,767 | 0.185 | 325.95 | 0.712 | 10,046 | -688 | -0.068 |
| soccer-other-ml | 30 | 500 | +0.02 | 27 | 27 | 13,500 | 10,900 | 0.297 | 0.295 | 0.292 | 255.19 | 0.632 | 7,865 | 1,165 | 0.129 | 336.16 | 0.833 | 10,361 | -874 | -0.120 |
| soccer-other-ml | 10 | 500 | +0.02 | 27 | 27 | 13,500 | 10,916 | 0.277 | 0.275 | 0.271 | 283.20 | 0.700 | 8,729 | 1,549 | 0.183 | 370.83 | 0.917 | 11,430 | 226 | 0.030 |
| soccer-other-ml | 3 | 500 | +0.02 | 27 | 27 | 13,500 | 5,931 | 0.259 | 0.254 | 0.249 | 126.57 | 0.576 | 3,901 | 120 | 0.031 | 127.31 | 0.580 | 3,924 | -1,223 | -0.287 |
| soccer-other-ml | 1 | 500 | +0.02 | 27 | 27 | 13,500 | 5,548 | 0.569 | 0.562 | 0.485 | 31.17 | 0.152 | 961 | -371 | -0.109 | 58.53 | 0.285 | 1,804 | -730 | -0.220 |
| soccer-other-ml | 0.001 | 500 | +0.02 | 27 | 27 | 13,500 | 6,951 | 0.570 | 0.563 | 0.414 | 13.48 | 0.052 | 415 | -720 | -0.127 | 118.05 | 0.459 | 3,639 | -295 | -0.082 |
| soccer-other-ml | 120 | 5000 | +0.02 | 27 | 27 | 135,000 | 92,638 | 0.384 | 0.376 | 0.373 | 976.01 | 0.284 | 30,082 | 5,543 | 0.075 | 2,781.13 | 0.811 | 85,720 | 5,665 | 0.097 |
| soccer-other-ml | 60 | 5000 | +0.02 | 27 | 27 | 135,000 | 90,910 | 0.331 | 0.324 | 0.324 | 1,624.54 | 0.482 | 50,071 | 13,041 | 0.175 | 3,273.58 | 0.972 | 100,898 | 13,876 | 0.200 |
| soccer-other-ml | 30 | 5000 | +0.02 | 27 | 27 | 135,000 | 72,299 | 0.343 | 0.336 | 0.337 | 1,210.51 | 0.452 | 37,310 | 2,017 | 0.036 | 3,136.48 | 1.171 | 96,672 | 3,647 | 0.086 |
| soccer-other-ml | 10 | 5000 | +0.02 | 27 | 27 | 135,000 | 71,542 | 0.306 | 0.298 | 0.295 | 1,379.91 | 0.521 | 42,531 | 7,336 | 0.133 | 3,525.83 | 1.331 | 108,673 | 15,682 | 0.374 |
| soccer-other-ml | 3 | 5000 | +0.02 | 27 | 27 | 135,000 | 24,139 | 0.319 | 0.309 | 0.300 | 260.25 | 0.291 | 8,021 | -918 | -0.080 | 523.30 | 0.585 | 16,129 | -3,654 | -0.322 |
| soccer-other-ml | 1 | 5000 | +0.02 | 27 | 27 | 135,000 | 22,715 | 0.661 | 0.651 | 0.574 | 47.06 | 0.056 | 1,450 | -2,151 | -0.141 | 121.38 | 0.144 | 3,741 | -3,935 | -0.305 |
| soccer-other-ml | 0.001 | 5000 | +0.02 | 27 | 27 | 135,000 | 32,254 | 0.714 | 0.704 | 0.547 | -38.14 | -0.032 | -1,175 | -3,468 | -0.132 | 264.30 | 0.221 | 8,146 | -2,324 | -0.189 |
| soccer-other-ml | 120 | 50 | +0.10 | 27 | 27 | 1,350 | 1,350 | 0.297 | 0.290 | 0.285 | 27.36 | 0.547 | 843 | 155 | 0.143 | 30.56 | 0.611 | 942 | -133 | -0.130 |
| soccer-other-ml | 60 | 50 | +0.10 | 27 | 27 | 1,350 | 1,309 | 0.260 | 0.259 | 0.261 | 30.06 | 0.620 | 927 | 203 | 0.196 | 34.87 | 0.719 | 1,075 | -55 | -0.056 |
| soccer-other-ml | 30 | 50 | +0.10 | 27 | 27 | 1,350 | 1,282 | 0.290 | 0.284 | 0.276 | 27.03 | 0.569 | 833 | 145 | 0.144 | 32.24 | 0.679 | 994 | -131 | -0.137 |
| soccer-other-ml | 10 | 50 | +0.10 | 27 | 27 | 1,350 | 1,254 | 0.285 | 0.283 | 0.276 | 30.36 | 0.654 | 936 | 201 | 0.196 | 36.29 | 0.781 | 1,118 | -8 | -0.009 |
| soccer-other-ml | 3 | 50 | +0.10 | 27 | 27 | 1,350 | 1,182 | 0.299 | 0.291 | 0.274 | 25.67 | 0.587 | 791 | 115 | 0.114 | 31.07 | 0.710 | 958 | -91 | -0.104 |
| soccer-other-ml | 1 | 50 | +0.10 | 27 | 27 | 1,350 | 1,197 | 0.420 | 0.408 | 0.342 | 15.31 | 0.345 | 472 | -37 | -0.043 | 23.91 | 0.539 | 737 | -205 | -0.207 |
| soccer-other-ml | 0.001 | 50 | +0.10 | 27 | 27 | 1,350 | 1,350 | 0.494 | 0.486 | 0.331 | -0.35 | -0.007 | -11 | -192 | -0.160 | 5.67 | 0.113 | 175 | -354 | -0.344 |
| soccer-other-ml | 120 | 500 | +0.10 | 27 | 27 | 13,500 | 13,240 | 0.305 | 0.293 | 0.288 | 244.68 | 0.499 | 7,541 | 911 | 0.086 | 302.36 | 0.617 | 9,319 | -1,338 | -0.134 |
| soccer-other-ml | 60 | 500 | +0.10 | 27 | 27 | 13,500 | 13,009 | 0.265 | 0.262 | 0.264 | 278.17 | 0.577 | 8,574 | 1,562 | 0.152 | 343.82 | 0.714 | 10,597 | -485 | -0.050 |
| soccer-other-ml | 30 | 500 | +0.10 | 27 | 27 | 13,500 | 11,733 | 0.302 | 0.297 | 0.289 | 252.61 | 0.581 | 7,786 | 1,086 | 0.109 | 319.06 | 0.734 | 9,834 | -1,401 | -0.170 |
| soccer-other-ml | 10 | 500 | +0.10 | 27 | 27 | 13,500 | 11,614 | 0.286 | 0.282 | 0.278 | 281.92 | 0.655 | 8,689 | 1,509 | 0.163 | 364.70 | 0.848 | 11,241 | 10 | 0.001 |
| soccer-other-ml | 3 | 500 | +0.10 | 27 | 27 | 13,500 | 9,471 | 0.303 | 0.286 | 0.278 | 193.88 | 0.553 | 5,976 | 626 | 0.084 | 237.97 | 0.678 | 7,335 | -848 | -0.123 |
| soccer-other-ml | 1 | 500 | +0.10 | 27 | 27 | 13,500 | 9,578 | 0.484 | 0.456 | 0.385 | 81.52 | 0.230 | 2,512 | -846 | -0.118 | 161.91 | 0.456 | 4,990 | -1,606 | -0.263 |
| soccer-other-ml | 0.001 | 500 | +0.10 | 27 | 27 | 13,500 | 12,297 | 0.528 | 0.498 | 0.346 | -35.63 | -0.078 | -1,098 | -2,532 | -0.239 | 43.73 | 0.096 | 1,348 | -3,124 | -0.340 |
| soccer-other-ml | 120 | 5000 | +0.10 | 27 | 27 | 135,000 | 105,744 | 0.351 | 0.333 | 0.329 | 1,125.43 | 0.287 | 34,688 | 1,652 | 0.021 | 2,802.35 | 0.716 | 86,374 | -2,674 | -0.038 |
| soccer-other-ml | 60 | 5000 | +0.10 | 27 | 27 | 135,000 | 111,875 | 0.314 | 0.295 | 0.296 | 1,448.62 | 0.350 | 44,649 | 6,346 | 0.067 | 3,331.71 | 0.804 | 102,690 | 4,517 | 0.051 |
| soccer-other-ml | 30 | 5000 | +0.10 | 27 | 27 | 135,000 | 98,602 | 0.345 | 0.325 | 0.322 | 1,069.95 | 0.293 | 32,978 | -2,769 | -0.035 | 3,225.26 | 0.883 | 99,409 | -3,004 | -0.049 |
| soccer-other-ml | 10 | 5000 | +0.10 | 27 | 27 | 135,000 | 96,347 | 0.304 | 0.285 | 0.281 | 1,352.76 | 0.379 | 41,694 | 2,668 | 0.037 | 3,527.32 | 0.988 | 108,718 | 6,392 | 0.109 |
| soccer-other-ml | 3 | 5000 | +0.10 | 27 | 27 | 135,000 | 52,718 | 0.324 | 0.292 | 0.283 | 233.75 | 0.120 | 7,205 | -4,726 | -0.128 | 949.88 | 0.486 | 29,277 | -10,077 | -0.283 |
| soccer-other-ml | 1 | 5000 | +0.10 | 27 | 27 | 135,000 | 57,330 | 0.690 | 0.657 | 0.539 | -95.46 | -0.045 | -2,942 | -9,250 | -0.205 | 335.31 | 0.158 | 10,335 | -5,856 | -0.170 |
| soccer-other-ml | 0.001 | 5000 | +0.10 | 27 | 27 | 135,000 | 73,786 | 0.710 | 0.673 | 0.482 | -356.45 | -0.130 | -10,986 | -14,744 | -0.226 | 272.55 | 0.100 | 8,401 | -7,673 | -0.169 |

### in: buyer E1 (exit at t0 + 600 s and hold)

| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L | exit: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD | hold: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pooled | 120 | 50 | +0.02 | 38 | 38 | 1,900 | 1,822 | 0.366 | 0.365 | 0.359 | 41.00 | 0.855 | 1,778 | 660 | 0.403 | 49.89 | 1.040 | 2,164 | 717 | 0.441 |
| pooled | 60 | 50 | +0.02 | 38 | 38 | 1,900 | 1,900 | 0.355 | 0.355 | 0.353 | 43.69 | 0.874 | 1,895 | 727 | 0.425 | 51.30 | 1.026 | 2,225 | 717 | 0.419 |
| pooled | 30 | 50 | +0.02 | 38 | 38 | 1,900 | 1,858 | 0.370 | 0.369 | 0.361 | 40.90 | 0.837 | 1,774 | 632 | 0.379 | 48.81 | 0.998 | 2,117 | 588 | 0.353 |
| pooled | 10 | 50 | +0.02 | 38 | 38 | 1,900 | 1,852 | 0.356 | 0.355 | 0.350 | 43.19 | 0.886 | 1,874 | 698 | 0.421 | 52.02 | 1.067 | 2,257 | 739 | 0.446 |
| pooled | 3 | 50 | +0.02 | 38 | 38 | 1,900 | 1,602 | 0.373 | 0.370 | 0.362 | 38.04 | 0.902 | 1,650 | 530 | 0.381 | 47.47 | 1.126 | 2,059 | 588 | 0.447 |
| pooled | 1 | 50 | +0.02 | 38 | 38 | 1,900 | 1,615 | 0.410 | 0.405 | 0.367 | 30.47 | 0.717 | 1,322 | 273 | 0.205 | 41.89 | 0.986 | 1,817 | 399 | 0.329 |
| pooled | 0.001 | 50 | +0.02 | 38 | 38 | 1,900 | 1,560 | 0.561 | 0.560 | 0.400 | 8.89 | 0.217 | 386 | 30 | 0.023 | 16.95 | 0.413 | 735 | 86 | 0.065 |
| pooled | 120 | 500 | +0.02 | 38 | 38 | 19,000 | 16,598 | 0.386 | 0.383 | 0.380 | 337.92 | 0.774 | 14,658 | 5,173 | 0.356 | 464.19 | 1.063 | 20,136 | 6,189 | 0.448 |
| pooled | 60 | 500 | +0.02 | 38 | 38 | 19,000 | 18,599 | 0.356 | 0.354 | 0.353 | 416.85 | 0.852 | 18,083 | 6,614 | 0.397 | 491.59 | 1.004 | 21,325 | 6,484 | 0.389 |
| pooled | 30 | 500 | +0.02 | 38 | 38 | 19,000 | 16,536 | 0.383 | 0.382 | 0.381 | 347.54 | 0.799 | 15,076 | 4,465 | 0.312 | 460.07 | 1.057 | 19,957 | 4,664 | 0.326 |
| pooled | 10 | 500 | +0.02 | 38 | 38 | 19,000 | 16,988 | 0.352 | 0.350 | 0.346 | 385.62 | 0.863 | 16,728 | 5,759 | 0.374 | 485.31 | 1.086 | 21,052 | 6,180 | 0.434 |
| pooled | 3 | 500 | +0.02 | 38 | 38 | 19,000 | 11,068 | 0.385 | 0.378 | 0.371 | 249.77 | 0.857 | 10,835 | 2,677 | 0.333 | 284.94 | 0.978 | 12,360 | 2,084 | 0.289 |
| pooled | 1 | 500 | +0.02 | 38 | 38 | 19,000 | 10,576 | 0.489 | 0.483 | 0.448 | 166.34 | 0.598 | 7,216 | 1,447 | 0.185 | 240.71 | 0.865 | 10,442 | 2,348 | 0.325 |
| pooled | 0.001 | 500 | +0.02 | 38 | 38 | 19,000 | 10,305 | 0.589 | 0.583 | 0.450 | 49.44 | 0.182 | 2,145 | -323 | -0.039 | 118.71 | 0.438 | 5,150 | 284 | 0.045 |
| pooled | 120 | 5000 | +0.02 | 38 | 38 | 190,000 | 129,050 | 0.415 | 0.407 | 0.406 | 1,650.68 | 0.486 | 71,605 | 24,620 | 0.210 | 3,352.28 | 0.987 | 145,418 | 40,967 | 0.387 |
| pooled | 60 | 5000 | +0.02 | 38 | 38 | 190,000 | 150,816 | 0.379 | 0.372 | 0.371 | 2,515.99 | 0.634 | 109,141 | 39,532 | 0.272 | 4,035.77 | 1.017 | 175,067 | 53,397 | 0.381 |
| pooled | 30 | 5000 | +0.02 | 38 | 38 | 190,000 | 129,712 | 0.377 | 0.372 | 0.374 | 2,259.85 | 0.662 | 98,030 | 21,669 | 0.228 | 4,062.83 | 1.190 | 176,241 | 42,412 | 0.407 |
| pooled | 10 | 5000 | +0.02 | 38 | 38 | 190,000 | 133,534 | 0.353 | 0.347 | 0.343 | 2,370.55 | 0.675 | 102,832 | 30,663 | 0.297 | 4,297.89 | 1.223 | 186,438 | 57,843 | 0.561 |
| pooled | 3 | 5000 | +0.02 | 38 | 38 | 190,000 | 46,352 | 0.430 | 0.419 | 0.414 | 797.96 | 0.654 | 34,615 | 7,227 | 0.218 | 1,279.38 | 1.049 | 55,498 | 4,332 | 0.185 |
| pooled | 1 | 5000 | +0.02 | 38 | 38 | 190,000 | 40,759 | 0.506 | 0.499 | 0.470 | 543.95 | 0.507 | 23,596 | 3,298 | 0.133 | 905.08 | 0.844 | 39,261 | 3,795 | 0.153 |
| pooled | 0.001 | 5000 | +0.02 | 38 | 38 | 190,000 | 45,359 | 0.694 | 0.685 | 0.555 | 137.32 | 0.115 | 5,957 | -2,209 | -0.067 | 335.32 | 0.281 | 14,546 | -1,415 | -0.053 |
| pooled | 120 | 50 | +0.10 | 38 | 38 | 1,900 | 1,900 | 0.367 | 0.364 | 0.356 | 41.27 | 0.825 | 1,790 | 666 | 0.389 | 49.10 | 0.982 | 2,130 | 682 | 0.398 |
| pooled | 60 | 50 | +0.10 | 38 | 38 | 1,900 | 1,900 | 0.355 | 0.355 | 0.353 | 43.69 | 0.874 | 1,895 | 727 | 0.425 | 51.30 | 1.026 | 2,225 | 717 | 0.419 |
| pooled | 30 | 50 | +0.10 | 38 | 38 | 1,900 | 1,872 | 0.371 | 0.369 | 0.360 | 40.94 | 0.831 | 1,776 | 633 | 0.377 | 49.15 | 0.998 | 2,132 | 603 | 0.359 |
| pooled | 10 | 50 | +0.10 | 38 | 38 | 1,900 | 1,855 | 0.356 | 0.355 | 0.350 | 43.20 | 0.885 | 1,874 | 698 | 0.420 | 51.95 | 1.064 | 2,254 | 736 | 0.443 |
| pooled | 3 | 50 | +0.10 | 38 | 38 | 1,900 | 1,767 | 0.375 | 0.368 | 0.358 | 39.75 | 0.855 | 1,724 | 569 | 0.365 | 47.94 | 1.031 | 2,080 | 586 | 0.422 |
| pooled | 1 | 50 | +0.10 | 38 | 38 | 1,900 | 1,794 | 0.415 | 0.407 | 0.367 | 31.11 | 0.659 | 1,350 | 300 | 0.196 | 41.72 | 0.884 | 1,810 | 392 | 0.276 |
| pooled | 0.001 | 50 | +0.10 | 38 | 38 | 1,900 | 1,900 | 0.579 | 0.571 | 0.411 | 8.72 | 0.174 | 378 | 30 | 0.018 | 16.25 | 0.325 | 705 | 22 | 0.015 |
| pooled | 120 | 500 | +0.10 | 38 | 38 | 19,000 | 17,987 | 0.384 | 0.376 | 0.371 | 370.33 | 0.782 | 16,065 | 5,954 | 0.363 | 488.46 | 1.032 | 21,189 | 7,084 | 0.444 |
| pooled | 60 | 500 | +0.10 | 38 | 38 | 19,000 | 19,000 | 0.358 | 0.355 | 0.354 | 415.31 | 0.831 | 18,016 | 6,547 | 0.382 | 503.62 | 1.007 | 21,846 | 7,006 | 0.409 |
| pooled | 30 | 500 | +0.10 | 38 | 38 | 19,000 | 17,522 | 0.383 | 0.379 | 0.373 | 355.96 | 0.772 | 15,441 | 4,831 | 0.313 | 456.57 | 0.990 | 19,806 | 4,513 | 0.292 |
| pooled | 10 | 500 | +0.10 | 38 | 38 | 19,000 | 18,065 | 0.356 | 0.353 | 0.348 | 404.14 | 0.850 | 17,531 | 6,085 | 0.379 | 504.55 | 1.061 | 21,887 | 6,918 | 0.431 |
| pooled | 3 | 500 | +0.10 | 38 | 38 | 19,000 | 15,440 | 0.397 | 0.378 | 0.370 | 324.40 | 0.798 | 14,072 | 4,199 | 0.319 | 404.98 | 0.997 | 17,567 | 4,882 | 0.422 |
| pooled | 1 | 500 | +0.10 | 38 | 38 | 19,000 | 15,980 | 0.461 | 0.439 | 0.397 | 232.85 | 0.554 | 10,101 | 1,495 | 0.111 | 340.74 | 0.810 | 14,781 | 2,718 | 0.226 |
| pooled | 0.001 | 500 | +0.10 | 38 | 38 | 19,000 | 17,427 | 0.603 | 0.579 | 0.430 | 55.74 | 0.122 | 2,418 | -713 | -0.048 | 139.77 | 0.305 | 6,063 | 43 | 0.003 |
| pooled | 120 | 5000 | +0.10 | 38 | 38 | 190,000 | 154,216 | 0.413 | 0.397 | 0.395 | 2,164.02 | 0.533 | 93,873 | 31,309 | 0.222 | 3,966.22 | 0.977 | 172,050 | 54,594 | 0.428 |
| pooled | 60 | 5000 | +0.10 | 38 | 38 | 190,000 | 174,047 | 0.380 | 0.367 | 0.365 | 2,704.08 | 0.590 | 117,300 | 41,581 | 0.265 | 4,368.83 | 0.954 | 189,515 | 57,870 | 0.365 |
| pooled | 30 | 5000 | +0.10 | 38 | 38 | 190,000 | 158,727 | 0.403 | 0.391 | 0.390 | 2,267.38 | 0.543 | 98,356 | 21,342 | 0.172 | 4,233.52 | 1.014 | 183,645 | 42,059 | 0.310 |
| pooled | 10 | 5000 | +0.10 | 38 | 38 | 190,000 | 161,326 | 0.369 | 0.356 | 0.351 | 2,601.21 | 0.613 | 112,837 | 36,339 | 0.290 | 4,551.41 | 1.072 | 197,435 | 60,504 | 0.456 |
| pooled | 3 | 5000 | +0.10 | 38 | 38 | 190,000 | 92,224 | 0.460 | 0.428 | 0.419 | 1,216.41 | 0.501 | 52,767 | 11,243 | 0.150 | 2,087.54 | 0.860 | 90,555 | 12,549 | 0.211 |
| pooled | 1 | 5000 | +0.10 | 38 | 38 | 190,000 | 92,668 | 0.593 | 0.564 | 0.503 | 653.89 | 0.268 | 28,365 | 1,195 | 0.016 | 1,274.35 | 0.523 | 55,280 | 8,916 | 0.127 |
| pooled | 0.001 | 5000 | +0.10 | 38 | 38 | 190,000 | 121,461 | 0.734 | 0.690 | 0.538 | 2.07 | 0.001 | 90 | -10,727 | -0.097 | 636.62 | 0.199 | 27,616 | 2,843 | 0.039 |
| soccer-top-ml | 120 | 50 | +0.02 | 16 | 16 | 800 | 756 | 0.387 | 0.384 | 0.379 | 45.52 | 0.963 | 831 | 33 | 0.133 | 56.77 | 1.201 | 1,037 | 40 | 0.161 |
| soccer-top-ml | 60 | 50 | +0.02 | 16 | 16 | 800 | 800 | 0.364 | 0.363 | 0.360 | 47.44 | 0.949 | 866 | 46 | 0.160 | 54.33 | 1.087 | 992 | 1 | 0.002 |
| soccer-top-ml | 30 | 50 | +0.02 | 16 | 16 | 800 | 800 | 0.373 | 0.371 | 0.366 | 46.20 | 0.924 | 844 | 45 | 0.156 | 53.90 | 1.078 | 985 | -1 | -0.002 |
| soccer-top-ml | 10 | 50 | +0.02 | 16 | 16 | 800 | 800 | 0.366 | 0.366 | 0.362 | 47.29 | 0.946 | 864 | 43 | 0.152 | 54.43 | 1.089 | 994 | -2 | -0.008 |
| soccer-top-ml | 3 | 50 | +0.02 | 16 | 16 | 800 | 759 | 0.380 | 0.377 | 0.370 | 43.47 | 0.916 | 794 | 34 | 0.131 | 52.01 | 1.096 | 950 | 24 | 0.093 |
| soccer-top-ml | 1 | 50 | +0.02 | 16 | 16 | 800 | 772 | 0.394 | 0.391 | 0.377 | 42.22 | 0.875 | 771 | 25 | 0.099 | 51.50 | 1.067 | 941 | 29 | 0.115 |
| soccer-top-ml | 0.001 | 50 | +0.02 | 16 | 16 | 800 | 592 | 0.574 | 0.574 | 0.434 | 12.24 | 0.331 | 224 | -5 | -0.020 | 14.33 | 0.387 | 262 | -34 | -0.145 |
| soccer-top-ml | 120 | 500 | +0.02 | 16 | 16 | 8,000 | 6,523 | 0.452 | 0.448 | 0.448 | 330.73 | 0.811 | 6,041 | 340 | 0.148 | 468.25 | 1.149 | 8,552 | 586 | 0.254 |
| soccer-top-ml | 60 | 500 | +0.02 | 16 | 16 | 8,000 | 7,884 | 0.368 | 0.365 | 0.361 | 459.22 | 0.932 | 8,388 | 435 | 0.152 | 524.11 | 1.064 | 9,573 | 6 | 0.002 |
| soccer-top-ml | 30 | 500 | +0.02 | 16 | 16 | 8,000 | 7,150 | 0.415 | 0.413 | 0.416 | 371.76 | 0.832 | 6,790 | 408 | 0.143 | 478.88 | 1.072 | 8,747 | -25 | -0.009 |
| soccer-top-ml | 10 | 500 | +0.02 | 16 | 16 | 8,000 | 7,595 | 0.373 | 0.372 | 0.368 | 415.32 | 0.875 | 7,586 | 409 | 0.143 | 479.79 | 1.011 | 8,763 | -24 | -0.009 |
| soccer-top-ml | 3 | 500 | +0.02 | 16 | 16 | 8,000 | 6,265 | 0.385 | 0.377 | 0.370 | 358.90 | 0.917 | 6,555 | 284 | 0.123 | 440.38 | 1.125 | 8,043 | 501 | 0.218 |
| soccer-top-ml | 1 | 500 | +0.02 | 16 | 16 | 8,000 | 6,076 | 0.434 | 0.429 | 0.419 | 324.98 | 0.856 | 5,936 | 260 | 0.118 | 445.77 | 1.174 | 8,142 | 487 | 0.221 |
| soccer-top-ml | 0.001 | 500 | +0.02 | 16 | 16 | 8,000 | 4,037 | 0.609 | 0.606 | 0.504 | 75.59 | 0.300 | 1,381 | -150 | -0.118 | 79.03 | 0.313 | 1,443 | -503 | -0.396 |
| soccer-top-ml | 120 | 5000 | +0.02 | 16 | 16 | 80,000 | 45,526 | 0.479 | 0.471 | 0.476 | 2,089.54 | 0.734 | 38,165 | 2,616 | 0.151 | 3,030.56 | 1.065 | 55,353 | 4,359 | 0.252 |
| soccer-top-ml | 60 | 5000 | +0.02 | 16 | 16 | 80,000 | 63,907 | 0.390 | 0.383 | 0.381 | 3,083.91 | 0.772 | 56,327 | 3,758 | 0.132 | 3,814.52 | 0.955 | 69,671 | -15 | -0.001 |
| soccer-top-ml | 30 | 5000 | +0.02 | 16 | 16 | 80,000 | 61,741 | 0.405 | 0.401 | 0.405 | 3,259.10 | 0.845 | 59,527 | 1,895 | 0.141 | 4,322.20 | 1.120 | 78,944 | -3,848 | -0.287 |
| soccer-top-ml | 10 | 5000 | +0.02 | 16 | 16 | 80,000 | 66,379 | 0.364 | 0.359 | 0.355 | 3,205.94 | 0.773 | 58,556 | 2,933 | 0.126 | 4,136.47 | 0.997 | 75,552 | -2,086 | -0.089 |
| soccer-top-ml | 3 | 5000 | +0.02 | 16 | 16 | 80,000 | 25,686 | 0.401 | 0.391 | 0.392 | 1,378.71 | 0.859 | 25,182 | 1,387 | 0.138 | 2,094.96 | 1.305 | 38,264 | 2,076 | 0.327 |
| soccer-top-ml | 1 | 5000 | +0.02 | 16 | 16 | 80,000 | 21,722 | 0.411 | 0.405 | 0.402 | 1,146.85 | 0.845 | 20,947 | 1,302 | 0.136 | 1,875.59 | 1.382 | 34,257 | 2,116 | 0.222 |
| soccer-top-ml | 0.001 | 5000 | +0.02 | 16 | 16 | 80,000 | 15,474 | 0.655 | 0.648 | 0.568 | 330.81 | 0.342 | 6,042 | -251 | -0.037 | 372.57 | 0.385 | 6,805 | -760 | -0.387 |
| soccer-top-ml | 120 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.379 | 0.374 | 0.367 | 45.56 | 0.911 | 832 | 28 | 0.098 | 53.93 | 1.079 | 985 | 2 | 0.006 |
| soccer-top-ml | 60 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.364 | 0.363 | 0.360 | 47.44 | 0.949 | 866 | 46 | 0.160 | 54.33 | 1.087 | 992 | 1 | 0.002 |
| soccer-top-ml | 30 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.373 | 0.371 | 0.366 | 46.20 | 0.924 | 844 | 45 | 0.156 | 53.90 | 1.078 | 985 | -1 | -0.002 |
| soccer-top-ml | 10 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.366 | 0.366 | 0.362 | 47.29 | 0.946 | 864 | 43 | 0.152 | 54.43 | 1.089 | 994 | -2 | -0.008 |
| soccer-top-ml | 3 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.374 | 0.370 | 0.363 | 45.43 | 0.909 | 830 | 35 | 0.122 | 52.77 | 1.055 | 964 | -4 | -0.014 |
| soccer-top-ml | 1 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.395 | 0.390 | 0.373 | 41.73 | 0.835 | 762 | 16 | 0.057 | 49.70 | 0.994 | 908 | -4 | -0.013 |
| soccer-top-ml | 0.001 | 50 | +0.10 | 16 | 16 | 800 | 800 | 0.602 | 0.592 | 0.446 | 12.01 | 0.240 | 219 | -7 | -0.015 | 16.99 | 0.340 | 310 | -24 | -0.085 |
| soccer-top-ml | 120 | 500 | +0.10 | 16 | 16 | 8,000 | 7,247 | 0.427 | 0.414 | 0.410 | 400.35 | 0.884 | 7,312 | 317 | 0.131 | 538.75 | 1.189 | 9,840 | 458 | 0.189 |
| soccer-top-ml | 60 | 500 | +0.10 | 16 | 16 | 8,000 | 8,000 | 0.369 | 0.365 | 0.361 | 460.58 | 0.921 | 8,412 | 435 | 0.152 | 533.08 | 1.066 | 9,737 | 6 | 0.002 |
| soccer-top-ml | 30 | 500 | +0.10 | 16 | 16 | 8,000 | 7,377 | 0.407 | 0.403 | 0.403 | 391.37 | 0.849 | 7,148 | 408 | 0.143 | 494.69 | 1.073 | 9,035 | -25 | -0.009 |
| soccer-top-ml | 10 | 500 | +0.10 | 16 | 16 | 8,000 | 8,000 | 0.369 | 0.366 | 0.362 | 460.45 | 0.921 | 8,410 | 409 | 0.143 | 534.16 | 1.068 | 9,756 | -24 | -0.009 |
| soccer-top-ml | 3 | 500 | +0.10 | 16 | 16 | 8,000 | 7,562 | 0.394 | 0.379 | 0.372 | 414.55 | 0.877 | 7,572 | 271 | 0.109 | 508.78 | 1.076 | 9,293 | 317 | 0.127 |
| soccer-top-ml | 1 | 500 | +0.10 | 16 | 16 | 8,000 | 7,746 | 0.428 | 0.411 | 0.395 | 380.45 | 0.786 | 6,949 | 99 | 0.035 | 489.78 | 1.012 | 8,946 | -61 | -0.021 |
| soccer-top-ml | 0.001 | 500 | +0.10 | 16 | 16 | 8,000 | 7,607 | 0.620 | 0.594 | 0.466 | 96.37 | 0.203 | 1,760 | -187 | -0.045 | 139.17 | 0.293 | 2,542 | -316 | -0.131 |
| soccer-top-ml | 120 | 5000 | +0.10 | 16 | 16 | 80,000 | 63,860 | 0.480 | 0.460 | 0.461 | 2,820.75 | 0.707 | 51,520 | 3,167 | 0.138 | 4,193.18 | 1.051 | 76,588 | 5,292 | 0.294 |
| soccer-top-ml | 60 | 5000 | +0.10 | 16 | 16 | 80,000 | 72,926 | 0.386 | 0.375 | 0.371 | 3,497.46 | 0.767 | 63,880 | 3,758 | 0.132 | 4,181.29 | 0.917 | 76,370 | -15 | -0.001 |
| soccer-top-ml | 30 | 5000 | +0.10 | 16 | 16 | 80,000 | 70,377 | 0.430 | 0.423 | 0.426 | 3,310.38 | 0.753 | 60,463 | 2,832 | 0.122 | 4,449.80 | 1.012 | 81,275 | -1,853 | -0.080 |
| soccer-top-ml | 10 | 5000 | +0.10 | 16 | 16 | 80,000 | 76,645 | 0.383 | 0.374 | 0.370 | 3,567.80 | 0.745 | 65,165 | 3,150 | 0.110 | 4,601.32 | 0.961 | 84,042 | -891 | -0.031 |
| soccer-top-ml | 3 | 5000 | +0.10 | 16 | 16 | 80,000 | 51,511 | 0.462 | 0.430 | 0.427 | 2,160.87 | 0.671 | 39,468 | 1,651 | 0.081 | 3,077.16 | 0.956 | 56,204 | 3,437 | 0.168 |
| soccer-top-ml | 1 | 5000 | +0.10 | 16 | 16 | 80,000 | 42,353 | 0.499 | 0.474 | 0.464 | 1,550.69 | 0.586 | 28,323 | 1,153 | 0.064 | 2,399.16 | 0.906 | 43,820 | 2,247 | 0.126 |
| soccer-top-ml | 0.001 | 5000 | +0.10 | 16 | 16 | 80,000 | 57,133 | 0.733 | 0.680 | 0.578 | 298.87 | 0.084 | 5,459 | -2,207 | -0.068 | 836.54 | 0.234 | 15,279 | -2,022 | -0.128 |
| soccer-other-ml | 120 | 50 | +0.02 | 22 | 22 | 1,100 | 1,066 | 0.353 | 0.353 | 0.347 | 37.70 | 0.778 | 947 | 259 | 0.340 | 44.89 | 0.926 | 1,127 | 52 | 0.075 |
| soccer-other-ml | 60 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.349 | 0.349 | 0.348 | 40.96 | 0.819 | 1,029 | 305 | 0.382 | 49.10 | 0.982 | 1,233 | 103 | 0.139 |
| soccer-other-ml | 30 | 50 | +0.02 | 22 | 22 | 1,100 | 1,058 | 0.368 | 0.367 | 0.356 | 37.04 | 0.770 | 930 | 237 | 0.293 | 45.11 | 0.938 | 1,133 | 8 | 0.012 |
| soccer-other-ml | 10 | 50 | +0.02 | 22 | 22 | 1,100 | 1,052 | 0.348 | 0.347 | 0.341 | 40.21 | 0.841 | 1,010 | 275 | 0.345 | 50.26 | 1.051 | 1,262 | 136 | 0.197 |
| soccer-other-ml | 3 | 50 | +0.02 | 22 | 22 | 1,100 | 842 | 0.367 | 0.364 | 0.354 | 34.08 | 0.890 | 856 | 180 | 0.290 | 44.17 | 1.154 | 1,109 | 73 | 0.129 |
| soccer-other-ml | 1 | 50 | +0.02 | 22 | 22 | 1,100 | 843 | 0.425 | 0.419 | 0.358 | 21.93 | 0.573 | 551 | 53 | 0.080 | 34.91 | 0.912 | 877 | -23 | -0.037 |
| soccer-other-ml | 0.001 | 50 | +0.02 | 22 | 22 | 1,100 | 968 | 0.553 | 0.551 | 0.380 | 6.46 | 0.147 | 162 | -17 | -0.021 | 18.86 | 0.429 | 474 | -55 | -0.092 |
| soccer-other-ml | 120 | 500 | +0.02 | 22 | 22 | 11,000 | 10,075 | 0.353 | 0.351 | 0.346 | 343.14 | 0.749 | 8,618 | 1,987 | 0.287 | 461.24 | 1.007 | 11,584 | 926 | 0.145 |
| soccer-other-ml | 60 | 500 | +0.02 | 22 | 22 | 11,000 | 10,715 | 0.349 | 0.347 | 0.347 | 386.04 | 0.793 | 9,695 | 2,684 | 0.350 | 467.94 | 0.961 | 11,752 | 1,018 | 0.124 |
| soccer-other-ml | 30 | 500 | +0.02 | 22 | 22 | 11,000 | 9,385 | 0.362 | 0.361 | 0.358 | 329.92 | 0.773 | 8,286 | 1,585 | 0.217 | 446.39 | 1.046 | 11,211 | -24 | -0.004 |
| soccer-other-ml | 10 | 500 | +0.02 | 22 | 22 | 11,000 | 9,393 | 0.336 | 0.335 | 0.330 | 364.01 | 0.853 | 9,142 | 1,962 | 0.292 | 489.33 | 1.146 | 12,289 | 1,085 | 0.187 |
| soccer-other-ml | 3 | 500 | +0.02 | 22 | 22 | 11,000 | 4,803 | 0.385 | 0.379 | 0.371 | 170.39 | 0.780 | 4,279 | 498 | 0.196 | 171.89 | 0.787 | 4,317 | -679 | -0.228 |
| soccer-other-ml | 1 | 500 | +0.02 | 22 | 22 | 11,000 | 4,501 | 0.590 | 0.582 | 0.502 | 50.96 | 0.249 | 1,280 | -107 | -0.038 | 91.58 | 0.448 | 2,300 | -235 | -0.110 |
| soccer-other-ml | 0.001 | 500 | +0.02 | 22 | 22 | 11,000 | 6,267 | 0.576 | 0.569 | 0.417 | 30.42 | 0.107 | 764 | -371 | -0.076 | 147.57 | 0.518 | 3,706 | -227 | -0.081 |
| soccer-other-ml | 120 | 5000 | +0.02 | 22 | 22 | 110,000 | 83,524 | 0.387 | 0.379 | 0.375 | 1,331.50 | 0.351 | 33,439 | 8,900 | 0.140 | 3,586.26 | 0.945 | 90,066 | 10,011 | 0.208 |
| soccer-other-ml | 60 | 5000 | +0.02 | 22 | 22 | 110,000 | 86,908 | 0.371 | 0.364 | 0.363 | 2,102.96 | 0.532 | 52,814 | 15,784 | 0.226 | 4,196.69 | 1.062 | 105,396 | 18,374 | 0.284 |
| soccer-other-ml | 30 | 5000 | +0.02 | 22 | 22 | 110,000 | 67,970 | 0.355 | 0.348 | 0.350 | 1,533.13 | 0.496 | 38,503 | 3,210 | 0.063 | 3,874.20 | 1.254 | 97,297 | 4,272 | 0.113 |
| soccer-other-ml | 10 | 5000 | +0.02 | 22 | 22 | 110,000 | 67,155 | 0.343 | 0.336 | 0.332 | 1,763.00 | 0.578 | 44,276 | 9,081 | 0.181 | 4,415.29 | 1.446 | 110,886 | 17,895 | 0.484 |
| soccer-other-ml | 3 | 5000 | +0.02 | 22 | 22 | 110,000 | 20,666 | 0.473 | 0.461 | 0.446 | 375.60 | 0.400 | 9,433 | 494 | 0.066 | 686.22 | 0.731 | 17,234 | -1,810 | -0.199 |
| soccer-other-ml | 1 | 5000 | +0.02 | 22 | 22 | 110,000 | 19,037 | 0.687 | 0.678 | 0.600 | 105.49 | 0.122 | 2,649 | -1,029 | -0.097 | 199.26 | 0.230 | 5,004 | -2,459 | -0.258 |
| soccer-other-ml | 0.001 | 5000 | +0.02 | 22 | 22 | 110,000 | 29,885 | 0.716 | 0.706 | 0.548 | -3.41 | -0.003 | -86 | -2,378 | -0.101 | 308.24 | 0.227 | 7,741 | -2,624 | -0.257 |
| soccer-other-ml | 120 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.358 | 0.357 | 0.349 | 38.14 | 0.763 | 958 | 270 | 0.338 | 45.59 | 0.912 | 1,145 | 70 | 0.094 |
| soccer-other-ml | 60 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.349 | 0.349 | 0.348 | 40.96 | 0.819 | 1,029 | 305 | 0.382 | 49.10 | 0.982 | 1,233 | 103 | 0.139 |
| soccer-other-ml | 30 | 50 | +0.10 | 22 | 22 | 1,100 | 1,072 | 0.369 | 0.368 | 0.356 | 37.12 | 0.762 | 932 | 239 | 0.290 | 45.70 | 0.938 | 1,148 | 23 | 0.033 |
| soccer-other-ml | 10 | 50 | +0.10 | 22 | 22 | 1,100 | 1,055 | 0.348 | 0.348 | 0.342 | 40.22 | 0.839 | 1,010 | 275 | 0.345 | 50.15 | 1.046 | 1,259 | 133 | 0.192 |
| soccer-other-ml | 3 | 50 | +0.10 | 22 | 22 | 1,100 | 967 | 0.375 | 0.365 | 0.353 | 35.62 | 0.810 | 894 | 211 | 0.299 | 44.43 | 1.011 | 1,116 | 67 | 0.106 |
| soccer-other-ml | 1 | 50 | +0.10 | 22 | 22 | 1,100 | 994 | 0.433 | 0.422 | 0.362 | 23.39 | 0.518 | 587 | 73 | 0.105 | 35.91 | 0.795 | 902 | -40 | -0.053 |
| soccer-other-ml | 0.001 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.563 | 0.556 | 0.386 | 6.33 | 0.127 | 159 | -22 | -0.024 | 15.72 | 0.314 | 395 | -133 | -0.180 |
| soccer-other-ml | 120 | 500 | +0.10 | 22 | 22 | 11,000 | 10,740 | 0.360 | 0.355 | 0.348 | 348.50 | 0.714 | 8,752 | 2,121 | 0.276 | 451.89 | 0.926 | 11,349 | 691 | 0.097 |
| soccer-other-ml | 60 | 500 | +0.10 | 22 | 22 | 11,000 | 11,000 | 0.351 | 0.349 | 0.349 | 382.38 | 0.765 | 9,603 | 2,592 | 0.324 | 482.19 | 0.964 | 12,110 | 1,028 | 0.139 |
| soccer-other-ml | 30 | 500 | +0.10 | 22 | 22 | 11,000 | 10,145 | 0.367 | 0.363 | 0.353 | 330.21 | 0.716 | 8,293 | 1,592 | 0.195 | 428.85 | 0.930 | 10,770 | -465 | -0.072 |
| soccer-other-ml | 10 | 500 | +0.10 | 22 | 22 | 11,000 | 10,065 | 0.346 | 0.343 | 0.337 | 363.20 | 0.794 | 9,121 | 1,941 | 0.259 | 483.01 | 1.056 | 12,130 | 900 | 0.142 |
| soccer-other-ml | 3 | 500 | +0.10 | 22 | 22 | 11,000 | 7,878 | 0.400 | 0.377 | 0.367 | 258.83 | 0.723 | 6,500 | 1,150 | 0.203 | 329.48 | 0.920 | 8,275 | 92 | 0.018 |
| soccer-other-ml | 1 | 500 | +0.10 | 22 | 22 | 11,000 | 8,235 | 0.498 | 0.469 | 0.399 | 125.49 | 0.335 | 3,152 | -236 | -0.041 | 232.36 | 0.621 | 5,835 | -761 | -0.167 |
| soccer-other-ml | 0.001 | 500 | +0.10 | 22 | 22 | 11,000 | 9,820 | 0.591 | 0.569 | 0.403 | 26.20 | 0.059 | 658 | -776 | -0.100 | 140.22 | 0.314 | 3,521 | -951 | -0.149 |
| soccer-other-ml | 120 | 5000 | +0.10 | 22 | 22 | 110,000 | 90,356 | 0.376 | 0.362 | 0.358 | 1,686.40 | 0.411 | 42,352 | 9,316 | 0.151 | 3,801.16 | 0.926 | 95,463 | 6,415 | 0.120 |
| soccer-other-ml | 60 | 5000 | +0.10 | 22 | 22 | 110,000 | 101,121 | 0.375 | 0.362 | 0.361 | 2,127.07 | 0.463 | 53,420 | 15,117 | 0.184 | 4,505.23 | 0.980 | 113,145 | 14,973 | 0.198 |
| soccer-other-ml | 30 | 5000 | +0.10 | 22 | 22 | 110,000 | 88,350 | 0.384 | 0.368 | 0.365 | 1,508.83 | 0.376 | 37,893 | 2,146 | 0.032 | 4,076.22 | 1.015 | 102,371 | -42 | -0.001 |
| soccer-other-ml | 10 | 5000 | +0.10 | 22 | 22 | 110,000 | 84,681 | 0.357 | 0.340 | 0.335 | 1,898.23 | 0.493 | 47,672 | 8,646 | 0.149 | 4,515.11 | 1.173 | 113,393 | 11,067 | 0.244 |
| soccer-other-ml | 3 | 5000 | +0.10 | 22 | 22 | 110,000 | 40,713 | 0.457 | 0.425 | 0.408 | 529.53 | 0.286 | 13,299 | 1,368 | 0.059 | 1,367.83 | 0.739 | 34,352 | -3,254 | -0.128 |
| soccer-other-ml | 1 | 5000 | +0.10 | 22 | 22 | 110,000 | 50,314 | 0.704 | 0.671 | 0.549 | 1.67 | 0.001 | 42 | -6,265 | -0.169 | 456.31 | 0.200 | 11,460 | -4,731 | -0.179 |
| soccer-other-ml | 0.001 | 5000 | +0.10 | 22 | 22 | 110,000 | 64,328 | 0.734 | 0.699 | 0.503 | -213.79 | -0.073 | -5,369 | -9,127 | -0.168 | 491.23 | 0.168 | 12,337 | -3,737 | -0.108 |

### in: buyer E2 (valued by hold)

| family | lead s | size | cap | tried | filled | sent USD | filled USD | paid | ask | L | hold: per event | per USD [lo, hi] | per week [lo, hi] | w/o5 week | w/o5 per USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| pooled | 120 | 50 | +0.02 | 49 | 49 | 2,450 | 2,416 | 0.462 | 0.462 | 0.456 | 56.36 | 1.143 | 3,153 | 1,376 | 0.683 |
| pooled | 60 | 50 | +0.02 | 49 | 49 | 2,450 | 2,450 | 0.458 | 0.458 | 0.454 | 58.19 | 1.164 | 3,255 | 1,414 | 0.688 |
| pooled | 30 | 50 | +0.02 | 49 | 49 | 2,450 | 2,409 | 0.463 | 0.462 | 0.457 | 56.09 | 1.141 | 3,137 | 1,337 | 0.666 |
| pooled | 10 | 50 | +0.02 | 49 | 49 | 2,450 | 2,450 | 0.462 | 0.460 | 0.455 | 57.25 | 1.145 | 3,203 | 1,405 | 0.684 |
| pooled | 3 | 50 | +0.02 | 49 | 49 | 2,450 | 2,295 | 0.472 | 0.469 | 0.459 | 51.59 | 1.101 | 2,886 | 1,087 | 0.579 |
| pooled | 1 | 50 | +0.02 | 49 | 49 | 2,450 | 2,243 | 0.501 | 0.498 | 0.484 | 44.81 | 0.979 | 2,506 | 999 | 0.533 |
| pooled | 0.001 | 50 | +0.02 | 49 | 49 | 2,450 | 2,132 | 0.592 | 0.592 | 0.525 | 29.21 | 0.671 | 1,634 | 784 | 0.490 |
| pooled | 120 | 500 | +0.02 | 49 | 49 | 24,500 | 23,483 | 0.477 | 0.475 | 0.470 | 515.73 | 1.076 | 28,848 | 13,058 | 0.658 |
| pooled | 60 | 500 | +0.02 | 49 | 49 | 24,500 | 23,742 | 0.460 | 0.457 | 0.453 | 560.29 | 1.156 | 31,340 | 13,349 | 0.674 |
| pooled | 30 | 500 | +0.02 | 49 | 49 | 24,500 | 22,632 | 0.469 | 0.467 | 0.464 | 513.37 | 1.112 | 28,716 | 12,485 | 0.662 |
| pooled | 10 | 500 | +0.02 | 49 | 49 | 24,500 | 21,740 | 0.466 | 0.465 | 0.461 | 499.61 | 1.126 | 27,946 | 11,885 | 0.664 |
| pooled | 3 | 500 | +0.02 | 49 | 49 | 24,500 | 16,751 | 0.514 | 0.508 | 0.500 | 317.51 | 0.929 | 17,760 | 5,848 | 0.469 |
| pooled | 1 | 500 | +0.02 | 49 | 49 | 24,500 | 16,645 | 0.563 | 0.558 | 0.544 | 258.05 | 0.760 | 14,434 | 5,522 | 0.439 |
| pooled | 0.001 | 500 | +0.02 | 49 | 49 | 24,500 | 14,877 | 0.620 | 0.615 | 0.563 | 181.09 | 0.596 | 10,129 | 4,552 | 0.384 |
| pooled | 120 | 5000 | +0.02 | 49 | 49 | 245,000 | 192,860 | 0.498 | 0.492 | 0.489 | 3,893.15 | 0.989 | 217,767 | 92,953 | 0.551 |
| pooled | 60 | 5000 | +0.02 | 49 | 49 | 245,000 | 206,248 | 0.476 | 0.470 | 0.466 | 4,553.62 | 1.082 | 254,711 | 102,735 | 0.525 |
| pooled | 30 | 5000 | +0.02 | 49 | 49 | 245,000 | 186,879 | 0.478 | 0.472 | 0.472 | 4,091.58 | 1.073 | 228,867 | 90,488 | 0.642 |
| pooled | 10 | 5000 | +0.02 | 49 | 49 | 245,000 | 178,182 | 0.463 | 0.457 | 0.455 | 4,145.11 | 1.140 | 231,860 | 94,647 | 0.686 |
| pooled | 3 | 5000 | +0.02 | 49 | 49 | 245,000 | 95,052 | 0.563 | 0.554 | 0.551 | 1,474.68 | 0.760 | 82,488 | 23,067 | 0.373 |
| pooled | 1 | 5000 | +0.02 | 49 | 49 | 245,000 | 82,650 | 0.609 | 0.603 | 0.596 | 1,059.66 | 0.628 | 59,273 | 16,976 | 0.321 |
| pooled | 0.001 | 5000 | +0.02 | 49 | 49 | 245,000 | 56,063 | 0.702 | 0.694 | 0.621 | 471.40 | 0.412 | 26,368 | 10,098 | 0.238 |
| pooled | 120 | 50 | +0.10 | 49 | 49 | 2,450 | 2,450 | 0.464 | 0.463 | 0.457 | 56.68 | 1.134 | 3,170 | 1,394 | 0.678 |
| pooled | 60 | 50 | +0.10 | 49 | 49 | 2,450 | 2,450 | 0.458 | 0.458 | 0.454 | 58.19 | 1.164 | 3,255 | 1,414 | 0.688 |
| pooled | 30 | 50 | +0.10 | 49 | 49 | 2,450 | 2,422 | 0.463 | 0.462 | 0.457 | 56.38 | 1.140 | 3,153 | 1,352 | 0.668 |
| pooled | 10 | 50 | +0.10 | 49 | 49 | 2,450 | 2,450 | 0.462 | 0.460 | 0.455 | 57.25 | 1.145 | 3,203 | 1,405 | 0.684 |
| pooled | 3 | 50 | +0.10 | 49 | 49 | 2,450 | 2,386 | 0.472 | 0.467 | 0.457 | 53.54 | 1.100 | 2,995 | 1,197 | 0.604 |
| pooled | 1 | 50 | +0.10 | 49 | 49 | 2,450 | 2,339 | 0.500 | 0.495 | 0.480 | 46.82 | 0.981 | 2,619 | 1,096 | 0.554 |
| pooled | 0.001 | 50 | +0.10 | 49 | 49 | 2,450 | 2,405 | 0.602 | 0.596 | 0.530 | 31.66 | 0.645 | 1,771 | 872 | 0.491 |
| pooled | 120 | 500 | +0.10 | 49 | 49 | 24,500 | 24,341 | 0.472 | 0.466 | 0.461 | 545.72 | 1.099 | 30,525 | 13,575 | 0.666 |
| pooled | 60 | 500 | +0.10 | 49 | 49 | 24,500 | 24,500 | 0.462 | 0.458 | 0.455 | 573.07 | 1.146 | 32,055 | 13,900 | 0.676 |
| pooled | 30 | 500 | +0.10 | 49 | 49 | 24,500 | 23,372 | 0.472 | 0.468 | 0.465 | 525.38 | 1.101 | 29,388 | 12,750 | 0.651 |
| pooled | 10 | 500 | +0.10 | 49 | 49 | 24,500 | 23,390 | 0.471 | 0.467 | 0.463 | 527.80 | 1.106 | 29,523 | 13,274 | 0.673 |
| pooled | 3 | 500 | +0.10 | 49 | 49 | 24,500 | 21,701 | 0.504 | 0.488 | 0.479 | 427.85 | 0.966 | 23,932 | 9,709 | 0.540 |
| pooled | 1 | 500 | +0.10 | 49 | 49 | 24,500 | 21,398 | 0.528 | 0.512 | 0.498 | 382.21 | 0.875 | 21,379 | 8,346 | 0.473 |
| pooled | 0.001 | 500 | +0.10 | 49 | 49 | 24,500 | 22,124 | 0.624 | 0.602 | 0.536 | 265.45 | 0.588 | 14,848 | 6,699 | 0.431 |
| pooled | 120 | 5000 | +0.10 | 49 | 49 | 245,000 | 220,405 | 0.495 | 0.483 | 0.480 | 4,498.65 | 1.000 | 251,636 | 118,119 | 0.637 |
| pooled | 60 | 5000 | +0.10 | 49 | 49 | 245,000 | 228,643 | 0.478 | 0.468 | 0.464 | 5,004.94 | 1.073 | 279,956 | 115,767 | 0.538 |
| pooled | 30 | 5000 | +0.10 | 49 | 49 | 245,000 | 215,989 | 0.493 | 0.483 | 0.481 | 4,444.90 | 1.008 | 248,630 | 102,494 | 0.595 |
| pooled | 10 | 5000 | +0.10 | 49 | 49 | 245,000 | 210,752 | 0.480 | 0.468 | 0.465 | 4,584.30 | 1.066 | 256,427 | 109,960 | 0.639 |
| pooled | 3 | 5000 | +0.10 | 49 | 49 | 245,000 | 155,744 | 0.572 | 0.546 | 0.537 | 2,326.29 | 0.732 | 130,124 | 44,869 | 0.378 |
| pooled | 1 | 5000 | +0.10 | 49 | 49 | 245,000 | 151,950 | 0.635 | 0.607 | 0.590 | 1,736.19 | 0.560 | 97,116 | 42,926 | 0.361 |
| pooled | 0.001 | 5000 | +0.10 | 49 | 49 | 245,000 | 152,595 | 0.734 | 0.689 | 0.598 | 1,094.77 | 0.352 | 61,237 | 30,214 | 0.269 |
| soccer-top-ml | 120 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.451 | 0.450 | 0.448 | 59.84 | 1.197 | 1,503 | 138 | 0.303 |
| soccer-top-ml | 60 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.451 | 0.451 | 0.446 | 59.86 | 1.197 | 1,503 | 129 | 0.283 |
| soccer-top-ml | 30 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.455 | 0.453 | 0.450 | 59.03 | 1.181 | 1,482 | 130 | 0.285 |
| soccer-top-ml | 10 | 50 | +0.02 | 22 | 22 | 1,100 | 1,100 | 0.457 | 0.455 | 0.451 | 58.38 | 1.168 | 1,466 | 129 | 0.282 |
| soccer-top-ml | 3 | 50 | +0.02 | 22 | 22 | 1,100 | 1,083 | 0.467 | 0.464 | 0.454 | 55.20 | 1.121 | 1,386 | 113 | 0.247 |
| soccer-top-ml | 1 | 50 | +0.02 | 22 | 22 | 1,100 | 1,052 | 0.500 | 0.498 | 0.492 | 46.86 | 0.980 | 1,177 | 131 | 0.286 |
| soccer-top-ml | 0.001 | 50 | +0.02 | 22 | 22 | 1,100 | 911 | 0.626 | 0.624 | 0.545 | 24.12 | 0.582 | 606 | 73 | 0.228 |
| soccer-top-ml | 120 | 500 | +0.02 | 22 | 22 | 11,000 | 10,467 | 0.482 | 0.479 | 0.478 | 501.76 | 1.055 | 12,601 | 1,369 | 0.300 |
| soccer-top-ml | 60 | 500 | +0.02 | 22 | 22 | 11,000 | 10,884 | 0.455 | 0.452 | 0.448 | 584.03 | 1.181 | 14,667 | 1,283 | 0.281 |
| soccer-top-ml | 30 | 500 | +0.02 | 22 | 22 | 11,000 | 10,600 | 0.477 | 0.475 | 0.474 | 518.66 | 1.076 | 13,026 | 1,280 | 0.280 |
| soccer-top-ml | 10 | 500 | +0.02 | 22 | 22 | 11,000 | 10,155 | 0.495 | 0.494 | 0.493 | 461.74 | 1.000 | 11,596 | 1,283 | 0.281 |
| soccer-top-ml | 3 | 500 | +0.02 | 22 | 22 | 11,000 | 8,942 | 0.496 | 0.491 | 0.483 | 405.48 | 0.998 | 10,183 | 1,004 | 0.244 |
| soccer-top-ml | 1 | 500 | +0.02 | 22 | 22 | 11,000 | 9,258 | 0.518 | 0.514 | 0.508 | 384.21 | 0.913 | 9,649 | 1,175 | 0.277 |
| soccer-top-ml | 0.001 | 500 | +0.02 | 22 | 22 | 11,000 | 6,869 | 0.679 | 0.674 | 0.638 | 143.03 | 0.458 | 3,592 | 554 | 0.192 |
| soccer-top-ml | 120 | 5000 | +0.02 | 22 | 22 | 110,000 | 82,926 | 0.498 | 0.493 | 0.494 | 3,732.18 | 0.990 | 93,730 | 11,739 | 0.307 |
| soccer-top-ml | 60 | 5000 | +0.02 | 22 | 22 | 110,000 | 95,792 | 0.477 | 0.472 | 0.467 | 4,702.72 | 1.080 | 118,104 | 12,642 | 0.277 |
| soccer-top-ml | 30 | 5000 | +0.02 | 22 | 22 | 110,000 | 92,223 | 0.506 | 0.501 | 0.504 | 4,012.91 | 0.957 | 100,781 | 9,860 | 0.273 |
| soccer-top-ml | 10 | 5000 | +0.02 | 22 | 22 | 110,000 | 90,491 | 0.503 | 0.497 | 0.496 | 3,992.70 | 0.971 | 100,273 | 10,304 | 0.288 |
| soccer-top-ml | 3 | 5000 | +0.02 | 22 | 22 | 110,000 | 48,351 | 0.526 | 0.517 | 0.517 | 1,942.23 | 0.884 | 48,777 | 3,746 | 0.286 |
| soccer-top-ml | 1 | 5000 | +0.02 | 22 | 22 | 110,000 | 50,179 | 0.553 | 0.548 | 0.545 | 1,808.47 | 0.793 | 45,418 | 5,494 | 0.393 |
| soccer-top-ml | 0.001 | 5000 | +0.02 | 22 | 22 | 110,000 | 24,007 | 0.702 | 0.693 | 0.646 | 449.74 | 0.412 | 11,295 | 1,493 | 0.129 |
| soccer-top-ml | 120 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.451 | 0.450 | 0.448 | 59.84 | 1.197 | 1,503 | 138 | 0.303 |
| soccer-top-ml | 60 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.451 | 0.451 | 0.446 | 59.86 | 1.197 | 1,503 | 129 | 0.283 |
| soccer-top-ml | 30 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.455 | 0.453 | 0.450 | 59.03 | 1.181 | 1,482 | 130 | 0.285 |
| soccer-top-ml | 10 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.457 | 0.455 | 0.451 | 58.38 | 1.168 | 1,466 | 129 | 0.282 |
| soccer-top-ml | 3 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.464 | 0.460 | 0.450 | 56.87 | 1.137 | 1,428 | 113 | 0.247 |
| soccer-top-ml | 1 | 50 | +0.10 | 22 | 22 | 1,100 | 1,057 | 0.498 | 0.495 | 0.489 | 47.51 | 0.989 | 1,193 | 131 | 0.286 |
| soccer-top-ml | 0.001 | 50 | +0.10 | 22 | 22 | 1,100 | 1,100 | 0.644 | 0.636 | 0.545 | 26.93 | 0.539 | 676 | 95 | 0.238 |
| soccer-top-ml | 120 | 500 | +0.10 | 22 | 22 | 11,000 | 10,998 | 0.466 | 0.458 | 0.456 | 562.11 | 1.124 | 14,117 | 1,369 | 0.300 |
| soccer-top-ml | 60 | 500 | +0.10 | 22 | 22 | 11,000 | 11,000 | 0.454 | 0.451 | 0.447 | 590.56 | 1.181 | 14,831 | 1,283 | 0.281 |
| soccer-top-ml | 30 | 500 | +0.10 | 22 | 22 | 11,000 | 10,726 | 0.473 | 0.469 | 0.468 | 534.87 | 1.097 | 13,433 | 1,280 | 0.280 |
| soccer-top-ml | 10 | 500 | +0.10 | 22 | 22 | 11,000 | 10,616 | 0.482 | 0.479 | 0.476 | 508.75 | 1.054 | 12,777 | 1,283 | 0.281 |
| soccer-top-ml | 3 | 500 | +0.10 | 22 | 22 | 11,000 | 10,518 | 0.498 | 0.486 | 0.477 | 473.33 | 0.990 | 11,887 | 1,087 | 0.238 |
| soccer-top-ml | 1 | 500 | +0.10 | 22 | 22 | 11,000 | 10,507 | 0.511 | 0.501 | 0.495 | 448.45 | 0.939 | 11,262 | 1,263 | 0.277 |
| soccer-top-ml | 0.001 | 500 | +0.10 | 22 | 22 | 11,000 | 10,607 | 0.664 | 0.641 | 0.567 | 237.01 | 0.492 | 5,952 | 689 | 0.194 |
| soccer-top-ml | 120 | 5000 | +0.10 | 22 | 22 | 110,000 | 103,611 | 0.499 | 0.486 | 0.485 | 4,634.23 | 0.984 | 116,385 | 13,304 | 0.291 |
| soccer-top-ml | 60 | 5000 | +0.10 | 22 | 22 | 110,000 | 102,926 | 0.476 | 0.469 | 0.463 | 5,058.58 | 1.081 | 127,042 | 12,642 | 0.277 |
| soccer-top-ml | 30 | 5000 | +0.10 | 22 | 22 | 110,000 | 101,918 | 0.517 | 0.508 | 0.509 | 4,255.45 | 0.919 | 106,872 | 11,902 | 0.261 |
| soccer-top-ml | 10 | 5000 | +0.10 | 22 | 22 | 110,000 | 101,761 | 0.510 | 0.500 | 0.498 | 4,367.27 | 0.944 | 109,680 | 11,942 | 0.262 |
| soccer-top-ml | 3 | 5000 | +0.10 | 22 | 22 | 110,000 | 84,540 | 0.573 | 0.545 | 0.537 | 2,801.50 | 0.729 | 70,357 | 8,091 | 0.188 |
| soccer-top-ml | 1 | 5000 | +0.10 | 22 | 22 | 110,000 | 76,160 | 0.592 | 0.573 | 0.569 | 2,333.78 | 0.674 | 58,611 | 10,063 | 0.254 |
| soccer-top-ml | 0.001 | 5000 | +0.10 | 22 | 22 | 110,000 | 84,020 | 0.746 | 0.694 | 0.637 | 1,258.35 | 0.329 | 31,602 | 4,762 | 0.134 |
| soccer-other-ml | 120 | 50 | +0.02 | 27 | 27 | 1,350 | 1,316 | 0.472 | 0.472 | 0.464 | 53.53 | 1.098 | 1,650 | 516 | 0.554 |
| soccer-other-ml | 60 | 50 | +0.02 | 27 | 27 | 1,350 | 1,350 | 0.464 | 0.463 | 0.460 | 56.83 | 1.137 | 1,752 | 567 | 0.585 |
| soccer-other-ml | 30 | 50 | +0.02 | 27 | 27 | 1,350 | 1,309 | 0.470 | 0.469 | 0.463 | 53.70 | 1.108 | 1,655 | 519 | 0.562 |
| soccer-other-ml | 10 | 50 | +0.02 | 27 | 27 | 1,350 | 1,350 | 0.466 | 0.465 | 0.459 | 56.33 | 1.127 | 1,736 | 548 | 0.565 |
| soccer-other-ml | 3 | 50 | +0.02 | 27 | 27 | 1,350 | 1,212 | 0.476 | 0.473 | 0.464 | 48.64 | 1.083 | 1,499 | 414 | 0.488 |
| soccer-other-ml | 1 | 50 | +0.02 | 27 | 27 | 1,350 | 1,192 | 0.501 | 0.497 | 0.477 | 43.13 | 0.977 | 1,329 | 339 | 0.392 |
| soccer-other-ml | 0.001 | 50 | +0.02 | 27 | 27 | 1,350 | 1,221 | 0.570 | 0.569 | 0.511 | 33.35 | 0.738 | 1,028 | 366 | 0.390 |
| soccer-other-ml | 120 | 500 | +0.02 | 27 | 27 | 13,500 | 13,016 | 0.473 | 0.471 | 0.464 | 527.10 | 1.093 | 16,246 | 4,982 | 0.544 |
| soccer-other-ml | 60 | 500 | +0.02 | 27 | 27 | 13,500 | 12,858 | 0.464 | 0.461 | 0.458 | 540.95 | 1.136 | 16,673 | 5,205 | 0.546 |
| soccer-other-ml | 30 | 500 | +0.02 | 27 | 27 | 13,500 | 12,032 | 0.463 | 0.461 | 0.456 | 509.07 | 1.142 | 15,690 | 4,455 | 0.518 |
| soccer-other-ml | 10 | 500 | +0.02 | 27 | 27 | 13,500 | 11,585 | 0.443 | 0.441 | 0.437 | 530.47 | 1.236 | 16,350 | 4,504 | 0.599 |
| soccer-other-ml | 3 | 500 | +0.02 | 27 | 27 | 13,500 | 7,808 | 0.536 | 0.530 | 0.522 | 245.82 | 0.850 | 7,577 | 2,147 | 0.437 |
| soccer-other-ml | 1 | 500 | +0.02 | 27 | 27 | 13,500 | 7,387 | 0.632 | 0.625 | 0.600 | 155.26 | 0.567 | 4,785 | 1,315 | 0.265 |
| soccer-other-ml | 0.001 | 500 | +0.02 | 27 | 27 | 13,500 | 8,007 | 0.577 | 0.571 | 0.509 | 212.10 | 0.715 | 6,537 | 1,789 | 0.379 |
| soccer-other-ml | 120 | 5000 | +0.02 | 27 | 27 | 135,000 | 109,934 | 0.498 | 0.491 | 0.485 | 4,024.31 | 0.988 | 124,037 | 38,533 | 0.531 |
| soccer-other-ml | 60 | 5000 | +0.02 | 27 | 27 | 135,000 | 110,456 | 0.475 | 0.468 | 0.465 | 4,432.13 | 1.083 | 136,606 | 42,445 | 0.529 |
| soccer-other-ml | 30 | 5000 | +0.02 | 27 | 27 | 135,000 | 94,656 | 0.453 | 0.446 | 0.445 | 4,155.69 | 1.185 | 128,086 | 35,061 | 0.515 |
| soccer-other-ml | 10 | 5000 | +0.02 | 27 | 27 | 135,000 | 87,691 | 0.428 | 0.421 | 0.420 | 4,269.29 | 1.315 | 131,588 | 32,003 | 0.649 |
| soccer-other-ml | 3 | 5000 | +0.02 | 27 | 27 | 135,000 | 46,701 | 0.607 | 0.598 | 0.592 | 1,093.72 | 0.632 | 33,710 | 5,181 | 0.309 |
| soccer-other-ml | 1 | 5000 | +0.02 | 27 | 27 | 135,000 | 32,471 | 0.722 | 0.715 | 0.698 | 449.52 | 0.374 | 13,855 | 3,719 | 0.218 |
| soccer-other-ml | 0.001 | 5000 | +0.02 | 27 | 27 | 135,000 | 32,056 | 0.702 | 0.694 | 0.602 | 489.06 | 0.412 | 15,074 | 3,708 | 0.303 |
| soccer-other-ml | 120 | 50 | +0.10 | 27 | 27 | 1,350 | 1,350 | 0.476 | 0.474 | 0.465 | 54.09 | 1.082 | 1,667 | 533 | 0.550 |
| soccer-other-ml | 60 | 50 | +0.10 | 27 | 27 | 1,350 | 1,350 | 0.464 | 0.463 | 0.460 | 56.83 | 1.137 | 1,752 | 567 | 0.585 |
| soccer-other-ml | 30 | 50 | +0.10 | 27 | 27 | 1,350 | 1,322 | 0.470 | 0.469 | 0.462 | 54.21 | 1.107 | 1,671 | 535 | 0.570 |
| soccer-other-ml | 10 | 50 | +0.10 | 27 | 27 | 1,350 | 1,350 | 0.466 | 0.465 | 0.459 | 56.33 | 1.127 | 1,736 | 548 | 0.565 |
| soccer-other-ml | 3 | 50 | +0.10 | 27 | 27 | 1,350 | 1,286 | 0.479 | 0.474 | 0.464 | 50.82 | 1.067 | 1,566 | 477 | 0.514 |
| soccer-other-ml | 1 | 50 | +0.10 | 27 | 27 | 1,350 | 1,282 | 0.502 | 0.495 | 0.474 | 46.27 | 0.975 | 1,426 | 418 | 0.437 |
| soccer-other-ml | 0.001 | 50 | +0.10 | 27 | 27 | 1,350 | 1,305 | 0.571 | 0.567 | 0.518 | 35.51 | 0.735 | 1,095 | 416 | 0.453 |
| soccer-other-ml | 120 | 500 | +0.10 | 27 | 27 | 13,500 | 13,343 | 0.477 | 0.473 | 0.465 | 532.36 | 1.077 | 16,408 | 5,145 | 0.540 |
| soccer-other-ml | 60 | 500 | +0.10 | 27 | 27 | 13,500 | 13,500 | 0.468 | 0.464 | 0.461 | 558.82 | 1.118 | 17,224 | 5,601 | 0.577 |
| soccer-other-ml | 30 | 500 | +0.10 | 27 | 27 | 13,500 | 12,645 | 0.471 | 0.468 | 0.463 | 517.65 | 1.105 | 15,955 | 4,634 | 0.531 |
| soccer-other-ml | 10 | 500 | +0.10 | 27 | 27 | 13,500 | 12,774 | 0.461 | 0.457 | 0.452 | 543.33 | 1.148 | 16,747 | 4,901 | 0.552 |
| soccer-other-ml | 3 | 500 | +0.10 | 27 | 27 | 13,500 | 11,182 | 0.510 | 0.489 | 0.481 | 390.79 | 0.944 | 12,045 | 3,419 | 0.445 |
| soccer-other-ml | 1 | 500 | +0.10 | 27 | 27 | 13,500 | 10,891 | 0.546 | 0.522 | 0.501 | 328.24 | 0.814 | 10,117 | 2,699 | 0.366 |
| soccer-other-ml | 0.001 | 500 | +0.10 | 27 | 27 | 13,500 | 11,518 | 0.591 | 0.570 | 0.511 | 288.61 | 0.677 | 8,896 | 3,022 | 0.386 |
| soccer-other-ml | 120 | 5000 | +0.10 | 27 | 27 | 135,000 | 116,794 | 0.492 | 0.481 | 0.475 | 4,388.17 | 1.014 | 135,251 | 40,754 | 0.524 |
| soccer-other-ml | 60 | 5000 | +0.10 | 27 | 27 | 135,000 | 125,717 | 0.480 | 0.467 | 0.464 | 4,961.22 | 1.066 | 152,914 | 47,603 | 0.517 |
| soccer-other-ml | 30 | 5000 | +0.10 | 27 | 27 | 135,000 | 114,071 | 0.474 | 0.462 | 0.458 | 4,599.27 | 1.089 | 141,758 | 39,371 | 0.487 |
| soccer-other-ml | 10 | 5000 | +0.10 | 27 | 27 | 135,000 | 108,990 | 0.455 | 0.442 | 0.438 | 4,761.14 | 1.179 | 146,747 | 38,374 | 0.561 |
| soccer-other-ml | 3 | 5000 | +0.10 | 27 | 27 | 135,000 | 71,204 | 0.571 | 0.547 | 0.537 | 1,939.09 | 0.735 | 59,766 | 15,818 | 0.425 |
| soccer-other-ml | 1 | 5000 | +0.10 | 27 | 27 | 135,000 | 75,790 | 0.686 | 0.648 | 0.614 | 1,249.27 | 0.445 | 38,505 | 13,777 | 0.281 |
| soccer-other-ml | 0.001 | 5000 | +0.10 | 27 | 27 | 135,000 | 68,575 | 0.719 | 0.683 | 0.553 | 961.47 | 0.379 | 29,634 | 12,937 | 0.324 |

## 4. E0: the share of events where the move is real, and the precision a real signal needs to break even

real move = mid 600 s after t0 at least 0.10 beyond L in the direction of the move, or the market resolved that way by then (as in addendum 1). share real = real events / events with an order sent. gain = result per USD filled of E0 on real moves; loss = minus the result per USD filled of E0 on the other moves; break-even precision = loss / (gain + loss) (at or below 0: E0 does not lose on the other moves; above 1 or gain below 0: no precision is enough). n = filled orders on real / other moves.


### value by exit, out

| family | cap | lead s | size | E0 tried | share real | n real / n other | gain per USD (real) | loss per USD (other) | break-even precision |
|---|---|---|---|---|---|---|---|---|---|
| pooled | +0.02 | 120 | 50 | 519 | 0.620 | 322 / 196 | 0.808 | -0.055 | -0.073 |
| pooled | +0.02 | 120 | 500 | 519 | 0.620 | 322 / 196 | 0.731 | 0.066 | 0.083 |
| pooled | +0.02 | 120 | 5000 | 519 | 0.620 | 322 / 196 | 0.482 | 0.279 | 0.367 |
| pooled | +0.02 | 60 | 50 | 519 | 0.620 | 322 / 195 | 0.823 | -0.252 | -0.440 |
| pooled | +0.02 | 60 | 500 | 519 | 0.620 | 322 / 195 | 0.766 | 0.016 | 0.020 |
| pooled | +0.02 | 60 | 5000 | 519 | 0.620 | 322 / 195 | 0.506 | 0.305 | 0.376 |
| pooled | +0.02 | 30 | 50 | 519 | 0.620 | 322 / 195 | 0.745 | -0.160 | -0.273 |
| pooled | +0.02 | 30 | 500 | 519 | 0.620 | 322 / 195 | 0.668 | 0.077 | 0.103 |
| pooled | +0.02 | 30 | 5000 | 519 | 0.620 | 322 / 195 | 0.447 | 0.244 | 0.353 |
| pooled | +0.02 | 10 | 50 | 519 | 0.620 | 322 / 195 | 0.686 | -0.013 | -0.019 |
| pooled | +0.02 | 10 | 500 | 519 | 0.620 | 322 / 195 | 0.651 | 0.127 | 0.163 |
| pooled | +0.02 | 10 | 5000 | 519 | 0.620 | 322 / 195 | 0.432 | 0.316 | 0.423 |
| pooled | +0.02 | 3 | 50 | 519 | 0.620 | 321 / 195 | 0.509 | 0.091 | 0.152 |
| pooled | +0.02 | 3 | 500 | 519 | 0.620 | 321 / 195 | 0.387 | 0.189 | 0.328 |
| pooled | +0.02 | 3 | 5000 | 519 | 0.620 | 321 / 195 | 0.243 | 0.298 | 0.551 |
| pooled | +0.02 | 1 | 50 | 519 | 0.620 | 321 / 194 | 0.337 | 0.235 | 0.411 |
| pooled | +0.02 | 1 | 500 | 519 | 0.620 | 321 / 194 | 0.216 | 0.213 | 0.496 |
| pooled | +0.02 | 1 | 5000 | 519 | 0.620 | 321 / 194 | 0.089 | 0.159 | 0.641 |
| pooled | +0.02 | 0.001 | 50 | 519 | 0.620 | 320 / 191 | 0.062 | 0.350 | 0.849 |
| pooled | +0.02 | 0.001 | 500 | 519 | 0.620 | 320 / 191 | 0.032 | 0.297 | 0.903 |
| pooled | +0.02 | 0.001 | 5000 | 519 | 0.620 | 320 / 191 | -0.016 | 0.322 | 1.052 |
| pooled | +0.10 | 120 | 50 | 519 | 0.620 | 322 / 196 | 0.812 | -0.095 | -0.133 |
| pooled | +0.10 | 120 | 500 | 519 | 0.620 | 322 / 196 | 0.706 | 0.057 | 0.075 |
| pooled | +0.10 | 120 | 5000 | 519 | 0.620 | 322 / 196 | 0.436 | 0.257 | 0.371 |
| pooled | +0.10 | 60 | 50 | 519 | 0.620 | 322 / 195 | 0.798 | -0.255 | -0.470 |
| pooled | +0.10 | 60 | 500 | 519 | 0.620 | 322 / 195 | 0.713 | -0.015 | -0.021 |
| pooled | +0.10 | 60 | 5000 | 519 | 0.620 | 322 / 195 | 0.431 | 0.292 | 0.404 |
| pooled | +0.10 | 30 | 50 | 519 | 0.620 | 322 / 195 | 0.720 | -0.166 | -0.300 |
| pooled | +0.10 | 30 | 500 | 519 | 0.620 | 322 / 195 | 0.604 | 0.021 | 0.033 |
| pooled | +0.10 | 30 | 5000 | 519 | 0.620 | 322 / 195 | 0.356 | 0.255 | 0.417 |
| pooled | +0.10 | 10 | 50 | 519 | 0.620 | 322 / 195 | 0.650 | -0.039 | -0.063 |
| pooled | +0.10 | 10 | 500 | 519 | 0.620 | 322 / 195 | 0.568 | 0.068 | 0.107 |
| pooled | +0.10 | 10 | 5000 | 519 | 0.620 | 322 / 195 | 0.365 | 0.303 | 0.454 |
| pooled | +0.10 | 3 | 50 | 519 | 0.620 | 321 / 195 | 0.501 | 0.118 | 0.190 |
| pooled | +0.10 | 3 | 500 | 519 | 0.620 | 321 / 195 | 0.355 | 0.203 | 0.363 |
| pooled | +0.10 | 3 | 5000 | 519 | 0.620 | 321 / 195 | 0.165 | 0.292 | 0.638 |
| pooled | +0.10 | 1 | 50 | 519 | 0.620 | 321 / 194 | 0.328 | 0.245 | 0.427 |
| pooled | +0.10 | 1 | 500 | 519 | 0.620 | 321 / 194 | 0.181 | 0.255 | 0.584 |
| pooled | +0.10 | 1 | 5000 | 519 | 0.620 | 321 / 194 | 0.005 | 0.221 | 0.979 |
| pooled | +0.10 | 0.001 | 50 | 519 | 0.620 | 320 / 191 | 0.060 | 0.346 | 0.852 |
| pooled | +0.10 | 0.001 | 500 | 519 | 0.620 | 320 / 191 | 0.001 | 0.389 | 0.997 |
| pooled | +0.10 | 0.001 | 5000 | 519 | 0.620 | 320 / 191 | -0.077 | 0.411 | 1.232 |
| soccer-top-ml | +0.02 | 120 | 50 | 113 | 0.664 | 75 / 38 | 0.924 | 0.136 | 0.128 |
| soccer-top-ml | +0.02 | 120 | 500 | 113 | 0.664 | 75 / 38 | 0.903 | 0.153 | 0.145 |
| soccer-top-ml | +0.02 | 120 | 5000 | 113 | 0.664 | 75 / 38 | 0.700 | 0.253 | 0.265 |
| soccer-top-ml | +0.02 | 60 | 50 | 113 | 0.664 | 75 / 38 | 0.924 | 0.230 | 0.199 |
| soccer-top-ml | +0.02 | 60 | 500 | 113 | 0.664 | 75 / 38 | 0.885 | 0.246 | 0.218 |
| soccer-top-ml | +0.02 | 60 | 5000 | 113 | 0.664 | 75 / 38 | 0.640 | 0.311 | 0.327 |
| soccer-top-ml | +0.02 | 30 | 50 | 113 | 0.664 | 75 / 38 | 0.903 | 0.132 | 0.128 |
| soccer-top-ml | +0.02 | 30 | 500 | 113 | 0.664 | 75 / 38 | 0.809 | 0.160 | 0.165 |
| soccer-top-ml | +0.02 | 30 | 5000 | 113 | 0.664 | 75 / 38 | 0.541 | 0.186 | 0.256 |
| soccer-top-ml | +0.02 | 10 | 50 | 113 | 0.664 | 75 / 38 | 0.872 | 0.127 | 0.127 |
| soccer-top-ml | +0.02 | 10 | 500 | 113 | 0.664 | 75 / 38 | 0.779 | 0.129 | 0.143 |
| soccer-top-ml | +0.02 | 10 | 5000 | 113 | 0.664 | 75 / 38 | 0.521 | 0.185 | 0.262 |
| soccer-top-ml | +0.02 | 3 | 50 | 113 | 0.664 | 75 / 38 | 0.766 | 0.128 | 0.144 |
| soccer-top-ml | +0.02 | 3 | 500 | 113 | 0.664 | 75 / 38 | 0.593 | 0.054 | 0.084 |
| soccer-top-ml | +0.02 | 3 | 5000 | 113 | 0.664 | 75 / 38 | 0.334 | 0.026 | 0.071 |
| soccer-top-ml | +0.02 | 1 | 50 | 113 | 0.664 | 75 / 38 | 0.506 | 0.130 | 0.204 |
| soccer-top-ml | +0.02 | 1 | 500 | 113 | 0.664 | 75 / 38 | 0.339 | -0.079 | -0.305 |
| soccer-top-ml | +0.02 | 1 | 5000 | 113 | 0.664 | 75 / 38 | 0.238 | -0.307 | 4.448 |
| soccer-top-ml | +0.02 | 0.001 | 50 | 113 | 0.664 | 75 / 38 | 0.122 | 0.209 | 0.631 |
| soccer-top-ml | +0.02 | 0.001 | 500 | 113 | 0.664 | 75 / 38 | 0.064 | 0.034 | 0.347 |
| soccer-top-ml | +0.02 | 0.001 | 5000 | 113 | 0.664 | 75 / 38 | 0.004 | 0.111 | 0.965 |
| soccer-top-ml | +0.10 | 120 | 50 | 113 | 0.664 | 75 / 38 | 0.924 | 0.144 | 0.135 |
| soccer-top-ml | +0.10 | 120 | 500 | 113 | 0.664 | 75 / 38 | 0.877 | 0.163 | 0.157 |
| soccer-top-ml | +0.10 | 120 | 5000 | 113 | 0.664 | 75 / 38 | 0.661 | 0.223 | 0.253 |
| soccer-top-ml | +0.10 | 60 | 50 | 113 | 0.664 | 75 / 38 | 0.916 | 0.175 | 0.160 |
| soccer-top-ml | +0.10 | 60 | 500 | 113 | 0.664 | 75 / 38 | 0.861 | 0.234 | 0.214 |
| soccer-top-ml | +0.10 | 60 | 5000 | 113 | 0.664 | 75 / 38 | 0.638 | 0.316 | 0.331 |
| soccer-top-ml | +0.10 | 30 | 50 | 113 | 0.664 | 75 / 38 | 0.900 | 0.141 | 0.135 |
| soccer-top-ml | +0.10 | 30 | 500 | 113 | 0.664 | 75 / 38 | 0.806 | 0.166 | 0.171 |
| soccer-top-ml | +0.10 | 30 | 5000 | 113 | 0.664 | 75 / 38 | 0.508 | 0.202 | 0.284 |
| soccer-top-ml | +0.10 | 10 | 50 | 113 | 0.664 | 75 / 38 | 0.857 | 0.158 | 0.155 |
| soccer-top-ml | +0.10 | 10 | 500 | 113 | 0.664 | 75 / 38 | 0.763 | 0.166 | 0.179 |
| soccer-top-ml | +0.10 | 10 | 5000 | 113 | 0.664 | 75 / 38 | 0.514 | 0.205 | 0.285 |
| soccer-top-ml | +0.10 | 3 | 50 | 113 | 0.664 | 75 / 38 | 0.742 | 0.169 | 0.186 |
| soccer-top-ml | +0.10 | 3 | 500 | 113 | 0.664 | 75 / 38 | 0.604 | 0.159 | 0.208 |
| soccer-top-ml | +0.10 | 3 | 5000 | 113 | 0.664 | 75 / 38 | 0.303 | 0.088 | 0.225 |
| soccer-top-ml | +0.10 | 1 | 50 | 113 | 0.664 | 75 / 38 | 0.487 | 0.207 | 0.298 |
| soccer-top-ml | +0.10 | 1 | 500 | 113 | 0.664 | 75 / 38 | 0.317 | 0.106 | 0.251 |
| soccer-top-ml | +0.10 | 1 | 5000 | 113 | 0.664 | 75 / 38 | 0.129 | -0.014 | -0.121 |
| soccer-top-ml | +0.10 | 0.001 | 50 | 113 | 0.664 | 75 / 38 | 0.119 | 0.274 | 0.698 |
| soccer-top-ml | +0.10 | 0.001 | 500 | 113 | 0.664 | 75 / 38 | 0.063 | 0.199 | 0.759 |
| soccer-top-ml | +0.10 | 0.001 | 5000 | 113 | 0.664 | 75 / 38 | -0.030 | 0.201 | 1.173 |
| soccer-other-ml | +0.02 | 120 | 50 | 406 | 0.608 | 247 / 158 | 0.770 | -0.105 | -0.158 |
| soccer-other-ml | +0.02 | 120 | 500 | 406 | 0.608 | 247 / 158 | 0.673 | 0.040 | 0.056 |
| soccer-other-ml | +0.02 | 120 | 5000 | 406 | 0.608 | 247 / 158 | 0.390 | 0.292 | 0.428 |
| soccer-other-ml | +0.02 | 60 | 50 | 406 | 0.608 | 247 / 157 | 0.792 | -0.375 | -0.898 |
| soccer-other-ml | +0.02 | 60 | 500 | 406 | 0.608 | 247 / 157 | 0.725 | -0.054 | -0.080 |
| soccer-other-ml | +0.02 | 60 | 5000 | 406 | 0.608 | 247 / 157 | 0.437 | 0.302 | 0.409 |
| soccer-other-ml | +0.02 | 30 | 50 | 406 | 0.608 | 247 / 157 | 0.694 | -0.236 | -0.515 |
| soccer-other-ml | +0.02 | 30 | 500 | 406 | 0.608 | 247 / 157 | 0.615 | 0.050 | 0.076 |
| soccer-other-ml | +0.02 | 30 | 5000 | 406 | 0.608 | 247 / 157 | 0.400 | 0.278 | 0.410 |
| soccer-other-ml | +0.02 | 10 | 50 | 406 | 0.608 | 247 / 157 | 0.623 | -0.051 | -0.088 |
| soccer-other-ml | +0.02 | 10 | 500 | 406 | 0.608 | 247 / 157 | 0.600 | 0.126 | 0.174 |
| soccer-other-ml | +0.02 | 10 | 5000 | 406 | 0.608 | 247 / 157 | 0.379 | 0.406 | 0.517 |
| soccer-other-ml | +0.02 | 3 | 50 | 406 | 0.608 | 246 / 157 | 0.417 | 0.080 | 0.161 |
| soccer-other-ml | +0.02 | 3 | 500 | 406 | 0.608 | 246 / 157 | 0.301 | 0.249 | 0.453 |
| soccer-other-ml | +0.02 | 3 | 5000 | 406 | 0.608 | 246 / 157 | 0.198 | 0.436 | 0.687 |
| soccer-other-ml | +0.02 | 1 | 50 | 406 | 0.608 | 246 / 156 | 0.283 | 0.265 | 0.484 |
| soccer-other-ml | +0.02 | 1 | 500 | 406 | 0.608 | 246 / 156 | 0.175 | 0.304 | 0.635 |
| soccer-other-ml | +0.02 | 1 | 5000 | 406 | 0.608 | 246 / 156 | 0.035 | 0.371 | 0.913 |
| soccer-other-ml | +0.02 | 0.001 | 50 | 406 | 0.608 | 245 / 153 | 0.044 | 0.385 | 0.898 |
| soccer-other-ml | +0.02 | 0.001 | 500 | 406 | 0.608 | 245 / 153 | 0.021 | 0.377 | 0.947 |
| soccer-other-ml | +0.02 | 0.001 | 5000 | 406 | 0.608 | 245 / 153 | -0.022 | 0.391 | 1.061 |
| soccer-other-ml | +0.10 | 120 | 50 | 406 | 0.608 | 247 / 158 | 0.777 | -0.154 | -0.248 |
| soccer-other-ml | +0.10 | 120 | 500 | 406 | 0.608 | 247 / 158 | 0.649 | 0.027 | 0.040 |
| soccer-other-ml | +0.10 | 120 | 5000 | 406 | 0.608 | 247 / 158 | 0.351 | 0.271 | 0.436 |
| soccer-other-ml | +0.10 | 60 | 50 | 406 | 0.608 | 247 / 157 | 0.762 | -0.363 | -0.909 |
| soccer-other-ml | +0.10 | 60 | 500 | 406 | 0.608 | 247 / 157 | 0.666 | -0.083 | -0.143 |
| soccer-other-ml | +0.10 | 60 | 5000 | 406 | 0.608 | 247 / 157 | 0.348 | 0.283 | 0.448 |
| soccer-other-ml | +0.10 | 30 | 50 | 406 | 0.608 | 247 / 157 | 0.665 | -0.245 | -0.582 |
| soccer-other-ml | +0.10 | 30 | 500 | 406 | 0.608 | 247 / 157 | 0.535 | -0.022 | -0.043 |
| soccer-other-ml | +0.10 | 30 | 5000 | 406 | 0.608 | 247 / 157 | 0.291 | 0.278 | 0.488 |
| soccer-other-ml | +0.10 | 10 | 50 | 406 | 0.608 | 247 / 157 | 0.584 | -0.089 | -0.180 |
| soccer-other-ml | +0.10 | 10 | 500 | 406 | 0.608 | 247 / 157 | 0.503 | 0.039 | 0.071 |
| soccer-other-ml | +0.10 | 10 | 5000 | 406 | 0.608 | 247 / 157 | 0.298 | 0.347 | 0.538 |
| soccer-other-ml | +0.10 | 3 | 50 | 406 | 0.608 | 246 / 157 | 0.423 | 0.104 | 0.197 |
| soccer-other-ml | +0.10 | 3 | 500 | 406 | 0.608 | 246 / 157 | 0.261 | 0.218 | 0.455 |
| soccer-other-ml | +0.10 | 3 | 5000 | 406 | 0.608 | 246 / 157 | 0.109 | 0.393 | 0.783 |
| soccer-other-ml | +0.10 | 1 | 50 | 406 | 0.608 | 246 / 156 | 0.277 | 0.256 | 0.480 |
| soccer-other-ml | +0.10 | 1 | 500 | 406 | 0.608 | 246 / 156 | 0.133 | 0.303 | 0.695 |
| soccer-other-ml | +0.10 | 1 | 5000 | 406 | 0.608 | 246 / 156 | -0.042 | 0.332 | 1.144 |
| soccer-other-ml | +0.10 | 0.001 | 50 | 406 | 0.608 | 245 / 153 | 0.041 | 0.364 | 0.898 |
| soccer-other-ml | +0.10 | 0.001 | 500 | 406 | 0.608 | 245 / 153 | -0.020 | 0.440 | 1.047 |
| soccer-other-ml | +0.10 | 0.001 | 5000 | 406 | 0.608 | 245 / 153 | -0.096 | 0.481 | 1.248 |

### value by exit, in

| family | cap | lead s | size | E0 tried | share real | n real / n other | gain per USD (real) | loss per USD (other) | break-even precision |
|---|---|---|---|---|---|---|---|---|---|
| pooled | +0.02 | 120 | 50 | 49 | 0.776 | 38 / 11 | 0.855 | 0.153 | 0.151 |
| pooled | +0.02 | 120 | 500 | 49 | 0.776 | 38 / 11 | 0.774 | 0.200 | 0.206 |
| pooled | +0.02 | 120 | 5000 | 49 | 0.776 | 38 / 11 | 0.486 | 0.218 | 0.309 |
| pooled | +0.02 | 60 | 50 | 49 | 0.776 | 38 / 11 | 0.874 | 0.204 | 0.189 |
| pooled | +0.02 | 60 | 500 | 49 | 0.776 | 38 / 11 | 0.852 | 0.252 | 0.229 |
| pooled | +0.02 | 60 | 5000 | 49 | 0.776 | 38 / 11 | 0.634 | 0.198 | 0.238 |
| pooled | +0.02 | 30 | 50 | 49 | 0.776 | 38 / 11 | 0.837 | 0.122 | 0.127 |
| pooled | +0.02 | 30 | 500 | 49 | 0.776 | 38 / 11 | 0.799 | 0.173 | 0.178 |
| pooled | +0.02 | 30 | 5000 | 49 | 0.776 | 38 / 11 | 0.662 | 0.150 | 0.185 |
| pooled | +0.02 | 10 | 50 | 49 | 0.776 | 38 / 11 | 0.886 | 0.148 | 0.143 |
| pooled | +0.02 | 10 | 500 | 49 | 0.776 | 38 / 11 | 0.863 | 0.178 | 0.171 |
| pooled | +0.02 | 10 | 5000 | 49 | 0.776 | 38 / 11 | 0.675 | 0.176 | 0.207 |
| pooled | +0.02 | 3 | 50 | 49 | 0.776 | 38 / 11 | 0.902 | 0.183 | 0.168 |
| pooled | +0.02 | 3 | 500 | 49 | 0.776 | 38 / 11 | 0.857 | 0.227 | 0.210 |
| pooled | +0.02 | 3 | 5000 | 49 | 0.776 | 38 / 11 | 0.654 | 0.221 | 0.253 |
| pooled | +0.02 | 1 | 50 | 49 | 0.776 | 38 / 11 | 0.717 | 0.240 | 0.251 |
| pooled | +0.02 | 1 | 500 | 49 | 0.776 | 38 / 11 | 0.598 | 0.223 | 0.272 |
| pooled | +0.02 | 1 | 5000 | 49 | 0.776 | 38 / 11 | 0.507 | 0.218 | 0.301 |
| pooled | +0.02 | 0.001 | 50 | 49 | 0.776 | 38 / 11 | 0.217 | 0.453 | 0.676 |
| pooled | +0.02 | 0.001 | 500 | 49 | 0.776 | 38 / 11 | 0.182 | 0.358 | 0.662 |
| pooled | +0.02 | 0.001 | 5000 | 49 | 0.776 | 38 / 11 | 0.115 | 0.358 | 0.757 |
| pooled | +0.10 | 120 | 50 | 49 | 0.776 | 38 / 11 | 0.825 | 0.227 | 0.216 |
| pooled | +0.10 | 120 | 500 | 49 | 0.776 | 38 / 11 | 0.782 | 0.288 | 0.269 |
| pooled | +0.10 | 120 | 5000 | 49 | 0.776 | 38 / 11 | 0.533 | 0.290 | 0.352 |
| pooled | +0.10 | 60 | 50 | 49 | 0.776 | 38 / 11 | 0.874 | 0.204 | 0.189 |
| pooled | +0.10 | 60 | 500 | 49 | 0.776 | 38 / 11 | 0.831 | 0.254 | 0.234 |
| pooled | +0.10 | 60 | 5000 | 49 | 0.776 | 38 / 11 | 0.590 | 0.313 | 0.347 |
| pooled | +0.10 | 30 | 50 | 49 | 0.776 | 38 / 11 | 0.831 | 0.202 | 0.195 |
| pooled | +0.10 | 30 | 500 | 49 | 0.776 | 38 / 11 | 0.772 | 0.187 | 0.195 |
| pooled | +0.10 | 30 | 5000 | 49 | 0.776 | 38 / 11 | 0.543 | 0.244 | 0.310 |
| pooled | +0.10 | 10 | 50 | 49 | 0.776 | 38 / 11 | 0.885 | 0.173 | 0.163 |
| pooled | +0.10 | 10 | 500 | 49 | 0.776 | 38 / 11 | 0.850 | 0.183 | 0.177 |
| pooled | +0.10 | 10 | 5000 | 49 | 0.776 | 38 / 11 | 0.613 | 0.260 | 0.298 |
| pooled | +0.10 | 3 | 50 | 49 | 0.776 | 38 / 11 | 0.855 | 0.228 | 0.210 |
| pooled | +0.10 | 3 | 500 | 49 | 0.776 | 38 / 11 | 0.798 | 0.234 | 0.227 |
| pooled | +0.10 | 3 | 5000 | 49 | 0.776 | 38 / 11 | 0.501 | 0.329 | 0.397 |
| pooled | +0.10 | 1 | 50 | 49 | 0.776 | 38 / 11 | 0.659 | 0.287 | 0.303 |
| pooled | +0.10 | 1 | 500 | 49 | 0.776 | 38 / 11 | 0.554 | 0.290 | 0.344 |
| pooled | +0.10 | 1 | 5000 | 49 | 0.776 | 38 / 11 | 0.268 | 0.280 | 0.511 |
| pooled | +0.10 | 0.001 | 50 | 49 | 0.776 | 38 / 11 | 0.174 | 0.462 | 0.726 |
| pooled | +0.10 | 0.001 | 500 | 49 | 0.776 | 38 / 11 | 0.122 | 0.508 | 0.807 |
| pooled | +0.10 | 0.001 | 5000 | 49 | 0.776 | 38 / 11 | 0.001 | 0.435 | 0.999 |
| soccer-top-ml | +0.02 | 120 | 50 | 22 | 0.727 | 16 / 6 | 0.963 | 0.069 | 0.067 |
| soccer-top-ml | +0.02 | 120 | 500 | 22 | 0.727 | 16 / 6 | 0.811 | 0.156 | 0.161 |
| soccer-top-ml | +0.02 | 120 | 5000 | 22 | 0.727 | 16 / 6 | 0.734 | 0.175 | 0.193 |
| soccer-top-ml | +0.02 | 60 | 50 | 22 | 0.727 | 16 / 6 | 0.949 | 0.048 | 0.048 |
| soccer-top-ml | +0.02 | 60 | 500 | 22 | 0.727 | 16 / 6 | 0.932 | 0.124 | 0.117 |
| soccer-top-ml | +0.02 | 60 | 5000 | 22 | 0.727 | 16 / 6 | 0.772 | 0.136 | 0.150 |
| soccer-top-ml | +0.02 | 30 | 50 | 22 | 0.727 | 16 / 6 | 0.924 | 0.053 | 0.055 |
| soccer-top-ml | +0.02 | 30 | 500 | 22 | 0.727 | 16 / 6 | 0.832 | 0.138 | 0.143 |
| soccer-top-ml | +0.02 | 30 | 5000 | 22 | 0.727 | 16 / 6 | 0.845 | 0.131 | 0.134 |
| soccer-top-ml | +0.02 | 10 | 50 | 22 | 0.727 | 16 / 6 | 0.946 | 0.071 | 0.069 |
| soccer-top-ml | +0.02 | 10 | 500 | 22 | 0.727 | 16 / 6 | 0.875 | 0.142 | 0.140 |
| soccer-top-ml | +0.02 | 10 | 5000 | 22 | 0.727 | 16 / 6 | 0.773 | 0.133 | 0.147 |
| soccer-top-ml | +0.02 | 3 | 50 | 22 | 0.727 | 16 / 6 | 0.916 | 0.089 | 0.089 |
| soccer-top-ml | +0.02 | 3 | 500 | 22 | 0.727 | 16 / 6 | 0.917 | 0.191 | 0.173 |
| soccer-top-ml | +0.02 | 3 | 5000 | 22 | 0.727 | 16 / 6 | 0.859 | 0.171 | 0.166 |
| soccer-top-ml | +0.02 | 1 | 50 | 22 | 0.727 | 16 / 6 | 0.875 | 0.095 | 0.098 |
| soccer-top-ml | +0.02 | 1 | 500 | 22 | 0.727 | 16 / 6 | 0.856 | 0.197 | 0.187 |
| soccer-top-ml | +0.02 | 1 | 5000 | 22 | 0.727 | 16 / 6 | 0.845 | 0.193 | 0.186 |
| soccer-top-ml | +0.02 | 0.001 | 50 | 22 | 0.727 | 16 / 6 | 0.331 | 0.367 | 0.526 |
| soccer-top-ml | +0.02 | 0.001 | 500 | 22 | 0.727 | 16 / 6 | 0.300 | 0.321 | 0.517 |
| soccer-top-ml | +0.02 | 0.001 | 5000 | 22 | 0.727 | 16 / 6 | 0.342 | 0.343 | 0.500 |
| soccer-top-ml | +0.10 | 120 | 50 | 22 | 0.727 | 16 / 6 | 0.911 | 0.082 | 0.082 |
| soccer-top-ml | +0.10 | 120 | 500 | 22 | 0.727 | 16 / 6 | 0.884 | 0.158 | 0.152 |
| soccer-top-ml | +0.10 | 120 | 5000 | 22 | 0.727 | 16 / 6 | 0.707 | 0.200 | 0.221 |
| soccer-top-ml | +0.10 | 60 | 50 | 22 | 0.727 | 16 / 6 | 0.949 | 0.048 | 0.048 |
| soccer-top-ml | +0.10 | 60 | 500 | 22 | 0.727 | 16 / 6 | 0.921 | 0.124 | 0.118 |
| soccer-top-ml | +0.10 | 60 | 5000 | 22 | 0.727 | 16 / 6 | 0.767 | 0.160 | 0.173 |
| soccer-top-ml | +0.10 | 30 | 50 | 22 | 0.727 | 16 / 6 | 0.924 | 0.053 | 0.055 |
| soccer-top-ml | +0.10 | 30 | 500 | 22 | 0.727 | 16 / 6 | 0.849 | 0.138 | 0.140 |
| soccer-top-ml | +0.10 | 30 | 5000 | 22 | 0.727 | 16 / 6 | 0.753 | 0.169 | 0.184 |
| soccer-top-ml | +0.10 | 10 | 50 | 22 | 0.727 | 16 / 6 | 0.946 | 0.071 | 0.069 |
| soccer-top-ml | +0.10 | 10 | 500 | 22 | 0.727 | 16 / 6 | 0.921 | 0.147 | 0.137 |
| soccer-top-ml | +0.10 | 10 | 5000 | 22 | 0.727 | 16 / 6 | 0.745 | 0.161 | 0.178 |
| soccer-top-ml | +0.10 | 3 | 50 | 22 | 0.727 | 16 / 6 | 0.909 | 0.089 | 0.089 |
| soccer-top-ml | +0.10 | 3 | 500 | 22 | 0.727 | 16 / 6 | 0.877 | 0.200 | 0.186 |
| soccer-top-ml | +0.10 | 3 | 5000 | 22 | 0.727 | 16 / 6 | 0.671 | 0.235 | 0.259 |
| soccer-top-ml | +0.10 | 1 | 50 | 22 | 0.727 | 16 / 6 | 0.835 | 0.108 | 0.115 |
| soccer-top-ml | +0.10 | 1 | 500 | 22 | 0.727 | 16 / 6 | 0.786 | 0.198 | 0.201 |
| soccer-top-ml | +0.10 | 1 | 5000 | 22 | 0.727 | 16 / 6 | 0.586 | 0.233 | 0.285 |
| soccer-top-ml | +0.10 | 0.001 | 50 | 22 | 0.727 | 16 / 6 | 0.240 | 0.352 | 0.594 |
| soccer-top-ml | +0.10 | 0.001 | 500 | 22 | 0.727 | 16 / 6 | 0.203 | 0.415 | 0.672 |
| soccer-top-ml | +0.10 | 0.001 | 5000 | 22 | 0.727 | 16 / 6 | 0.084 | 0.394 | 0.825 |
| soccer-other-ml | +0.02 | 120 | 50 | 27 | 0.815 | 22 / 5 | 0.778 | 0.258 | 0.249 |
| soccer-other-ml | +0.02 | 120 | 500 | 27 | 0.815 | 22 / 5 | 0.749 | 0.268 | 0.264 |
| soccer-other-ml | +0.02 | 120 | 5000 | 27 | 0.815 | 22 / 5 | 0.351 | 0.323 | 0.479 |
| soccer-other-ml | +0.02 | 60 | 50 | 27 | 0.815 | 22 / 5 | 0.819 | 0.427 | 0.343 |
| soccer-other-ml | +0.02 | 60 | 500 | 27 | 0.815 | 22 / 5 | 0.793 | 0.486 | 0.380 |
| soccer-other-ml | +0.02 | 60 | 5000 | 27 | 0.815 | 22 / 5 | 0.532 | 0.600 | 0.530 |
| soccer-other-ml | +0.02 | 30 | 50 | 27 | 0.815 | 22 / 5 | 0.770 | 0.246 | 0.242 |
| soccer-other-ml | +0.02 | 30 | 500 | 27 | 0.815 | 22 / 5 | 0.773 | 0.243 | 0.239 |
| soccer-other-ml | +0.02 | 30 | 5000 | 27 | 0.815 | 22 / 5 | 0.496 | 0.241 | 0.327 |
| soccer-other-ml | +0.02 | 10 | 50 | 27 | 0.815 | 22 / 5 | 0.841 | 0.280 | 0.250 |
| soccer-other-ml | +0.02 | 10 | 500 | 27 | 0.815 | 22 / 5 | 0.853 | 0.238 | 0.218 |
| soccer-other-ml | +0.02 | 10 | 5000 | 27 | 0.815 | 22 / 5 | 0.578 | 0.348 | 0.376 |
| soccer-other-ml | +0.02 | 3 | 50 | 27 | 0.815 | 22 / 5 | 0.890 | 0.336 | 0.274 |
| soccer-other-ml | +0.02 | 3 | 500 | 27 | 0.815 | 22 / 5 | 0.780 | 0.294 | 0.274 |
| soccer-other-ml | +0.02 | 3 | 5000 | 27 | 0.815 | 22 / 5 | 0.400 | 0.356 | 0.471 |
| soccer-other-ml | +0.02 | 1 | 50 | 27 | 0.815 | 22 / 5 | 0.573 | 0.443 | 0.436 |
| soccer-other-ml | +0.02 | 1 | 500 | 27 | 0.815 | 22 / 5 | 0.249 | 0.267 | 0.517 |
| soccer-other-ml | +0.02 | 1 | 5000 | 27 | 0.815 | 22 / 5 | 0.122 | 0.286 | 0.701 |
| soccer-other-ml | +0.02 | 0.001 | 50 | 27 | 0.815 | 22 / 5 | 0.147 | 0.560 | 0.792 |
| soccer-other-ml | +0.02 | 0.001 | 500 | 27 | 0.815 | 22 / 5 | 0.107 | 0.446 | 0.807 |
| soccer-other-ml | +0.02 | 0.001 | 5000 | 27 | 0.815 | 22 / 5 | -0.003 | 0.403 | 1.006 |
| soccer-other-ml | +0.10 | 120 | 50 | 27 | 0.815 | 22 / 5 | 0.763 | 0.401 | 0.345 |
| soccer-other-ml | +0.10 | 120 | 500 | 27 | 0.815 | 22 / 5 | 0.714 | 0.424 | 0.373 |
| soccer-other-ml | +0.10 | 120 | 5000 | 27 | 0.815 | 22 / 5 | 0.411 | 0.436 | 0.515 |
| soccer-other-ml | +0.10 | 60 | 50 | 27 | 0.815 | 22 / 5 | 0.819 | 0.427 | 0.343 |
| soccer-other-ml | +0.10 | 60 | 500 | 27 | 0.815 | 22 / 5 | 0.765 | 0.449 | 0.370 |
| soccer-other-ml | +0.10 | 60 | 5000 | 27 | 0.815 | 22 / 5 | 0.463 | 0.714 | 0.607 |
| soccer-other-ml | +0.10 | 30 | 50 | 27 | 0.815 | 22 / 5 | 0.762 | 0.414 | 0.352 |
| soccer-other-ml | +0.10 | 30 | 500 | 27 | 0.815 | 22 / 5 | 0.716 | 0.280 | 0.281 |
| soccer-other-ml | +0.10 | 30 | 5000 | 27 | 0.815 | 22 / 5 | 0.376 | 0.420 | 0.528 |
| soccer-other-ml | +0.10 | 10 | 50 | 27 | 0.815 | 22 / 5 | 0.839 | 0.327 | 0.280 |
| soccer-other-ml | +0.10 | 10 | 500 | 27 | 0.815 | 22 / 5 | 0.794 | 0.244 | 0.235 |
| soccer-other-ml | +0.10 | 10 | 5000 | 27 | 0.815 | 22 / 5 | 0.493 | 0.449 | 0.477 |
| soccer-other-ml | +0.10 | 3 | 50 | 27 | 0.815 | 22 / 5 | 0.810 | 0.421 | 0.342 |
| soccer-other-ml | +0.10 | 3 | 500 | 27 | 0.815 | 22 / 5 | 0.723 | 0.288 | 0.285 |
| soccer-other-ml | +0.10 | 3 | 5000 | 27 | 0.815 | 22 / 5 | 0.286 | 0.445 | 0.608 |
| soccer-other-ml | +0.10 | 1 | 50 | 27 | 0.815 | 22 / 5 | 0.518 | 0.498 | 0.490 |
| soccer-other-ml | +0.10 | 1 | 500 | 27 | 0.815 | 22 / 5 | 0.335 | 0.417 | 0.554 |
| soccer-other-ml | +0.10 | 1 | 5000 | 27 | 0.815 | 22 / 5 | 0.001 | 0.373 | 0.998 |
| soccer-other-ml | +0.10 | 0.001 | 50 | 27 | 0.815 | 22 / 5 | 0.127 | 0.595 | 0.824 |
| soccer-other-ml | +0.10 | 0.001 | 500 | 27 | 0.815 | 22 / 5 | 0.059 | 0.621 | 0.914 |
| soccer-other-ml | +0.10 | 0.001 | 5000 | 27 | 0.815 | 22 / 5 | -0.073 | 0.520 | 1.164 |

### value by hold, out

| family | cap | lead s | size | E0 tried | share real | n real / n other | gain per USD (real) | loss per USD (other) | break-even precision |
|---|---|---|---|---|---|---|---|---|---|
| pooled | +0.02 | 120 | 50 | 519 | 0.620 | 322 / 196 | 0.890 | -0.132 | -0.174 |
| pooled | +0.02 | 120 | 500 | 519 | 0.620 | 322 / 196 | 0.901 | -0.059 | -0.070 |
| pooled | +0.02 | 120 | 5000 | 519 | 0.620 | 322 / 196 | 0.766 | 0.077 | 0.091 |
| pooled | +0.02 | 60 | 50 | 519 | 0.620 | 322 / 195 | 0.888 | -0.348 | -0.643 |
| pooled | +0.02 | 60 | 500 | 519 | 0.620 | 322 / 195 | 0.855 | -0.141 | -0.198 |
| pooled | +0.02 | 60 | 5000 | 519 | 0.620 | 322 / 195 | 0.664 | 0.069 | 0.094 |
| pooled | +0.02 | 30 | 50 | 519 | 0.620 | 322 / 195 | 0.762 | -0.227 | -0.426 |
| pooled | +0.02 | 30 | 500 | 519 | 0.620 | 322 / 195 | 0.755 | -0.039 | -0.054 |
| pooled | +0.02 | 30 | 5000 | 519 | 0.620 | 322 / 195 | 0.649 | 0.092 | 0.124 |
| pooled | +0.02 | 10 | 50 | 519 | 0.620 | 322 / 195 | 0.734 | -0.125 | -0.205 |
| pooled | +0.02 | 10 | 500 | 519 | 0.620 | 322 / 195 | 0.774 | -0.037 | -0.050 |
| pooled | +0.02 | 10 | 5000 | 519 | 0.620 | 322 / 195 | 0.650 | 0.092 | 0.124 |
| pooled | +0.02 | 3 | 50 | 519 | 0.620 | 321 / 195 | 0.543 | 0.020 | 0.035 |
| pooled | +0.02 | 3 | 500 | 519 | 0.620 | 321 / 195 | 0.486 | 0.103 | 0.175 |
| pooled | +0.02 | 3 | 5000 | 519 | 0.620 | 321 / 195 | 0.409 | 0.121 | 0.229 |
| pooled | +0.02 | 1 | 50 | 519 | 0.620 | 321 / 194 | 0.468 | 0.179 | 0.277 |
| pooled | +0.02 | 1 | 500 | 519 | 0.620 | 321 / 194 | 0.371 | 0.173 | 0.318 |
| pooled | +0.02 | 1 | 5000 | 519 | 0.620 | 321 / 194 | 0.225 | 0.067 | 0.231 |
| pooled | +0.02 | 0.001 | 50 | 519 | 0.620 | 320 / 191 | 0.103 | 0.294 | 0.740 |
| pooled | +0.02 | 0.001 | 500 | 519 | 0.620 | 320 / 191 | 0.081 | 0.261 | 0.763 |
| pooled | +0.02 | 0.001 | 5000 | 519 | 0.620 | 320 / 191 | 0.028 | 0.258 | 0.903 |
| pooled | +0.10 | 120 | 50 | 519 | 0.620 | 322 / 196 | 0.897 | -0.172 | -0.238 |
| pooled | +0.10 | 120 | 500 | 519 | 0.620 | 322 / 196 | 0.860 | -0.079 | -0.101 |
| pooled | +0.10 | 120 | 5000 | 519 | 0.620 | 322 / 196 | 0.758 | 0.029 | 0.037 |
| pooled | +0.10 | 60 | 50 | 519 | 0.620 | 322 / 195 | 0.895 | -0.349 | -0.639 |
| pooled | +0.10 | 60 | 500 | 519 | 0.620 | 322 / 195 | 0.816 | -0.179 | -0.281 |
| pooled | +0.10 | 60 | 5000 | 519 | 0.620 | 322 / 195 | 0.632 | 0.043 | 0.064 |
| pooled | +0.10 | 30 | 50 | 519 | 0.620 | 322 / 195 | 0.755 | -0.239 | -0.462 |
| pooled | +0.10 | 30 | 500 | 519 | 0.620 | 322 / 195 | 0.701 | -0.099 | -0.164 |
| pooled | +0.10 | 30 | 5000 | 519 | 0.620 | 322 / 195 | 0.607 | 0.060 | 0.090 |
| pooled | +0.10 | 10 | 50 | 519 | 0.620 | 322 / 195 | 0.708 | -0.137 | -0.239 |
| pooled | +0.10 | 10 | 500 | 519 | 0.620 | 322 / 195 | 0.672 | -0.074 | -0.125 |
| pooled | +0.10 | 10 | 5000 | 519 | 0.620 | 322 / 195 | 0.589 | 0.079 | 0.118 |
| pooled | +0.10 | 3 | 50 | 519 | 0.620 | 321 / 195 | 0.562 | 0.050 | 0.081 |
| pooled | +0.10 | 3 | 500 | 519 | 0.620 | 321 / 195 | 0.405 | 0.128 | 0.241 |
| pooled | +0.10 | 3 | 5000 | 519 | 0.620 | 321 / 195 | 0.260 | 0.171 | 0.396 |
| pooled | +0.10 | 1 | 50 | 519 | 0.620 | 321 / 194 | 0.426 | 0.175 | 0.291 |
| pooled | +0.10 | 1 | 500 | 519 | 0.620 | 321 / 194 | 0.274 | 0.186 | 0.404 |
| pooled | +0.10 | 1 | 5000 | 519 | 0.620 | 321 / 194 | 0.095 | 0.141 | 0.598 |
| pooled | +0.10 | 0.001 | 50 | 519 | 0.620 | 320 / 191 | 0.112 | 0.289 | 0.721 |
| pooled | +0.10 | 0.001 | 500 | 519 | 0.620 | 320 / 191 | 0.069 | 0.326 | 0.826 |
| pooled | +0.10 | 0.001 | 5000 | 519 | 0.620 | 320 / 191 | 0.014 | 0.286 | 0.955 |
| soccer-top-ml | +0.02 | 120 | 50 | 113 | 0.664 | 75 / 38 | 0.567 | 0.311 | 0.354 |
| soccer-top-ml | +0.02 | 120 | 500 | 113 | 0.664 | 75 / 38 | 0.611 | 0.285 | 0.318 |
| soccer-top-ml | +0.02 | 120 | 5000 | 113 | 0.664 | 75 / 38 | 0.737 | 0.282 | 0.277 |
| soccer-top-ml | +0.02 | 60 | 50 | 113 | 0.664 | 75 / 38 | 0.517 | 0.419 | 0.448 |
| soccer-top-ml | +0.02 | 60 | 500 | 113 | 0.664 | 75 / 38 | 0.520 | 0.407 | 0.439 |
| soccer-top-ml | +0.02 | 60 | 5000 | 113 | 0.664 | 75 / 38 | 0.583 | 0.329 | 0.361 |
| soccer-top-ml | +0.02 | 30 | 50 | 113 | 0.664 | 75 / 38 | 0.571 | 0.322 | 0.360 |
| soccer-top-ml | +0.02 | 30 | 500 | 113 | 0.664 | 75 / 38 | 0.435 | 0.317 | 0.421 |
| soccer-top-ml | +0.02 | 30 | 5000 | 113 | 0.664 | 75 / 38 | 0.373 | 0.262 | 0.413 |
| soccer-top-ml | +0.02 | 10 | 50 | 113 | 0.664 | 75 / 38 | 0.498 | 0.279 | 0.359 |
| soccer-top-ml | +0.02 | 10 | 500 | 113 | 0.664 | 75 / 38 | 0.322 | 0.231 | 0.418 |
| soccer-top-ml | +0.02 | 10 | 5000 | 113 | 0.664 | 75 / 38 | 0.329 | 0.183 | 0.357 |
| soccer-top-ml | +0.02 | 3 | 50 | 113 | 0.664 | 75 / 38 | 0.522 | 0.280 | 0.350 |
| soccer-top-ml | +0.02 | 3 | 500 | 113 | 0.664 | 75 / 38 | 0.461 | 0.303 | 0.396 |
| soccer-top-ml | +0.02 | 3 | 5000 | 113 | 0.664 | 75 / 38 | 0.438 | 0.231 | 0.346 |
| soccer-top-ml | +0.02 | 1 | 50 | 113 | 0.664 | 75 / 38 | 0.524 | 0.358 | 0.406 |
| soccer-top-ml | +0.02 | 1 | 500 | 113 | 0.664 | 75 / 38 | 0.331 | 0.106 | 0.242 |
| soccer-top-ml | +0.02 | 1 | 5000 | 113 | 0.664 | 75 / 38 | 0.335 | -0.089 | -0.361 |
| soccer-top-ml | +0.02 | 0.001 | 50 | 113 | 0.664 | 75 / 38 | -0.080 | 0.353 | 1.291 |
| soccer-top-ml | +0.02 | 0.001 | 500 | 113 | 0.664 | 75 / 38 | -0.101 | 0.179 | 2.296 |
| soccer-top-ml | +0.02 | 0.001 | 5000 | 113 | 0.664 | 75 / 38 | -0.059 | 0.318 | 1.229 |
| soccer-top-ml | +0.10 | 120 | 50 | 113 | 0.664 | 75 / 38 | 0.569 | 0.321 | 0.360 |
| soccer-top-ml | +0.10 | 120 | 500 | 113 | 0.664 | 75 / 38 | 0.563 | 0.305 | 0.351 |
| soccer-top-ml | +0.10 | 120 | 5000 | 113 | 0.664 | 75 / 38 | 0.644 | 0.271 | 0.296 |
| soccer-top-ml | +0.10 | 60 | 50 | 113 | 0.664 | 75 / 38 | 0.549 | 0.359 | 0.395 |
| soccer-top-ml | +0.10 | 60 | 500 | 113 | 0.664 | 75 / 38 | 0.516 | 0.393 | 0.433 |
| soccer-top-ml | +0.10 | 60 | 5000 | 113 | 0.664 | 75 / 38 | 0.521 | 0.398 | 0.433 |
| soccer-top-ml | +0.10 | 30 | 50 | 113 | 0.664 | 75 / 38 | 0.570 | 0.326 | 0.364 |
| soccer-top-ml | +0.10 | 30 | 500 | 113 | 0.664 | 75 / 38 | 0.494 | 0.310 | 0.386 |
| soccer-top-ml | +0.10 | 30 | 5000 | 113 | 0.664 | 75 / 38 | 0.356 | 0.287 | 0.446 |
| soccer-top-ml | +0.10 | 10 | 50 | 113 | 0.664 | 75 / 38 | 0.494 | 0.327 | 0.399 |
| soccer-top-ml | +0.10 | 10 | 500 | 113 | 0.664 | 75 / 38 | 0.343 | 0.282 | 0.451 |
| soccer-top-ml | +0.10 | 10 | 5000 | 113 | 0.664 | 75 / 38 | 0.257 | 0.240 | 0.483 |
| soccer-top-ml | +0.10 | 3 | 50 | 113 | 0.664 | 75 / 38 | 0.460 | 0.339 | 0.425 |
| soccer-top-ml | +0.10 | 3 | 500 | 113 | 0.664 | 75 / 38 | 0.302 | 0.374 | 0.553 |
| soccer-top-ml | +0.10 | 3 | 5000 | 113 | 0.664 | 75 / 38 | 0.151 | 0.352 | 0.700 |
| soccer-top-ml | +0.10 | 1 | 50 | 113 | 0.664 | 75 / 38 | 0.391 | 0.365 | 0.483 |
| soccer-top-ml | +0.10 | 1 | 500 | 113 | 0.664 | 75 / 38 | 0.162 | 0.311 | 0.657 |
| soccer-top-ml | +0.10 | 1 | 5000 | 113 | 0.664 | 75 / 38 | -0.005 | 0.161 | 1.035 |
| soccer-top-ml | +0.10 | 0.001 | 50 | 113 | 0.664 | 75 / 38 | -0.035 | 0.396 | 1.098 |
| soccer-top-ml | +0.10 | 0.001 | 500 | 113 | 0.664 | 75 / 38 | -0.117 | 0.332 | 1.545 |
| soccer-top-ml | +0.10 | 0.001 | 5000 | 113 | 0.664 | 75 / 38 | -0.170 | 0.229 | 3.894 |
| soccer-other-ml | +0.02 | 120 | 50 | 406 | 0.608 | 247 / 158 | 0.995 | -0.247 | -0.331 |
| soccer-other-ml | +0.02 | 120 | 500 | 406 | 0.608 | 247 / 158 | 0.999 | -0.165 | -0.197 |
| soccer-other-ml | +0.02 | 120 | 5000 | 406 | 0.608 | 247 / 158 | 0.778 | -0.026 | -0.035 |
| soccer-other-ml | +0.02 | 60 | 50 | 406 | 0.608 | 247 / 157 | 1.004 | -0.543 | -1.179 |
| soccer-other-ml | +0.02 | 60 | 500 | 406 | 0.608 | 247 / 157 | 0.971 | -0.306 | -0.460 |
| soccer-other-ml | +0.02 | 60 | 5000 | 406 | 0.608 | 247 / 157 | 0.706 | -0.050 | -0.077 |
| soccer-other-ml | +0.02 | 30 | 50 | 406 | 0.608 | 247 / 157 | 0.823 | -0.371 | -0.818 |
| soccer-other-ml | +0.02 | 30 | 500 | 406 | 0.608 | 247 / 157 | 0.876 | -0.153 | -0.211 |
| soccer-other-ml | +0.02 | 30 | 5000 | 406 | 0.608 | 247 / 157 | 0.788 | -0.007 | -0.009 |
| soccer-other-ml | +0.02 | 10 | 50 | 406 | 0.608 | 247 / 157 | 0.814 | -0.234 | -0.403 |
| soccer-other-ml | +0.02 | 10 | 500 | 406 | 0.608 | 247 / 157 | 0.954 | -0.132 | -0.161 |
| soccer-other-ml | +0.02 | 10 | 5000 | 406 | 0.608 | 247 / 157 | 0.840 | 0.030 | 0.034 |
| soccer-other-ml | +0.02 | 3 | 50 | 406 | 0.608 | 246 / 157 | 0.551 | -0.061 | -0.124 |
| soccer-other-ml | +0.02 | 3 | 500 | 406 | 0.608 | 246 / 157 | 0.497 | 0.014 | 0.027 |
| soccer-other-ml | +0.02 | 3 | 5000 | 406 | 0.608 | 246 / 157 | 0.395 | 0.065 | 0.142 |
| soccer-other-ml | +0.02 | 1 | 50 | 406 | 0.608 | 246 / 156 | 0.450 | 0.128 | 0.221 |
| soccer-other-ml | +0.02 | 1 | 500 | 406 | 0.608 | 246 / 156 | 0.385 | 0.194 | 0.334 |
| soccer-other-ml | +0.02 | 1 | 5000 | 406 | 0.608 | 246 / 156 | 0.185 | 0.139 | 0.428 |
| soccer-other-ml | +0.02 | 0.001 | 50 | 406 | 0.608 | 245 / 153 | 0.159 | 0.280 | 0.637 |
| soccer-other-ml | +0.02 | 0.001 | 500 | 406 | 0.608 | 245 / 153 | 0.141 | 0.286 | 0.670 |
| soccer-other-ml | +0.02 | 0.001 | 5000 | 406 | 0.608 | 245 / 153 | 0.057 | 0.238 | 0.807 |
| soccer-other-ml | +0.10 | 120 | 50 | 406 | 0.608 | 247 / 158 | 1.000 | -0.294 | -0.416 |
| soccer-other-ml | +0.10 | 120 | 500 | 406 | 0.608 | 247 / 158 | 0.959 | -0.187 | -0.243 |
| soccer-other-ml | +0.10 | 120 | 5000 | 406 | 0.608 | 247 / 158 | 0.801 | -0.070 | -0.095 |
| soccer-other-ml | +0.10 | 60 | 50 | 406 | 0.608 | 247 / 157 | 1.002 | -0.526 | -1.105 |
| soccer-other-ml | +0.10 | 60 | 500 | 406 | 0.608 | 247 / 157 | 0.911 | -0.336 | -0.584 |
| soccer-other-ml | +0.10 | 60 | 5000 | 406 | 0.608 | 247 / 157 | 0.676 | -0.090 | -0.154 |
| soccer-other-ml | +0.10 | 30 | 50 | 406 | 0.608 | 247 / 157 | 0.812 | -0.383 | -0.894 |
| soccer-other-ml | +0.10 | 30 | 500 | 406 | 0.608 | 247 / 157 | 0.772 | -0.219 | -0.396 |
| soccer-other-ml | +0.10 | 30 | 5000 | 406 | 0.608 | 247 / 157 | 0.716 | -0.033 | -0.049 |
| soccer-other-ml | +0.10 | 10 | 50 | 406 | 0.608 | 247 / 157 | 0.776 | -0.256 | -0.494 |
| soccer-other-ml | +0.10 | 10 | 500 | 406 | 0.608 | 247 / 157 | 0.784 | -0.182 | -0.302 |
| soccer-other-ml | +0.10 | 10 | 5000 | 406 | 0.608 | 247 / 157 | 0.737 | 0.006 | 0.008 |
| soccer-other-ml | +0.10 | 3 | 50 | 406 | 0.608 | 246 / 157 | 0.596 | -0.030 | -0.053 |
| soccer-other-ml | +0.10 | 3 | 500 | 406 | 0.608 | 246 / 157 | 0.443 | 0.041 | 0.084 |
| soccer-other-ml | +0.10 | 3 | 5000 | 406 | 0.608 | 246 / 157 | 0.305 | 0.081 | 0.209 |
| soccer-other-ml | +0.10 | 1 | 50 | 406 | 0.608 | 246 / 156 | 0.438 | 0.120 | 0.215 |
| soccer-other-ml | +0.10 | 1 | 500 | 406 | 0.608 | 246 / 156 | 0.314 | 0.146 | 0.317 |
| soccer-other-ml | +0.10 | 1 | 5000 | 406 | 0.608 | 246 / 156 | 0.132 | 0.132 | 0.499 |
| soccer-other-ml | +0.10 | 0.001 | 50 | 406 | 0.608 | 245 / 153 | 0.158 | 0.261 | 0.623 |
| soccer-other-ml | +0.10 | 0.001 | 500 | 406 | 0.608 | 245 / 153 | 0.130 | 0.325 | 0.714 |
| soccer-other-ml | +0.10 | 0.001 | 5000 | 406 | 0.608 | 245 / 153 | 0.083 | 0.306 | 0.786 |

### value by hold, in

| family | cap | lead s | size | E0 tried | share real | n real / n other | gain per USD (real) | loss per USD (other) | break-even precision |
|---|---|---|---|---|---|---|---|---|---|
| pooled | +0.02 | 120 | 50 | 49 | 0.776 | 38 / 11 | 1.040 | -0.041 | -0.041 |
| pooled | +0.02 | 120 | 500 | 49 | 0.776 | 38 / 11 | 1.063 | -0.169 | -0.190 |
| pooled | +0.02 | 120 | 5000 | 49 | 0.776 | 38 / 11 | 0.987 | -0.343 | -0.531 |
| pooled | +0.02 | 60 | 50 | 49 | 0.776 | 38 / 11 | 1.026 | 0.068 | 0.062 |
| pooled | +0.02 | 60 | 500 | 49 | 0.776 | 38 / 11 | 1.004 | 0.099 | 0.090 |
| pooled | +0.02 | 60 | 5000 | 49 | 0.776 | 38 / 11 | 1.017 | -0.348 | -0.519 |
| pooled | +0.02 | 30 | 50 | 49 | 0.776 | 38 / 11 | 0.998 | -0.006 | -0.006 |
| pooled | +0.02 | 30 | 500 | 49 | 0.776 | 38 / 11 | 1.057 | -0.007 | -0.006 |
| pooled | +0.02 | 30 | 5000 | 49 | 0.776 | 38 / 11 | 1.190 | 0.240 | 0.168 |
| pooled | +0.02 | 10 | 50 | 49 | 0.776 | 38 / 11 | 1.067 | 0.062 | 0.055 |
| pooled | +0.02 | 10 | 500 | 49 | 0.776 | 38 / 11 | 1.086 | 0.423 | 0.281 |
| pooled | +0.02 | 10 | 5000 | 49 | 0.776 | 38 / 11 | 1.223 | 0.280 | 0.186 |
| pooled | +0.02 | 3 | 50 | 49 | 0.776 | 38 / 11 | 1.126 | 0.075 | 0.062 |
| pooled | +0.02 | 3 | 500 | 49 | 0.776 | 38 / 11 | 0.978 | 0.227 | 0.188 |
| pooled | +0.02 | 3 | 5000 | 49 | 0.776 | 38 / 11 | 1.049 | 0.021 | 0.019 |
| pooled | +0.02 | 1 | 50 | 49 | 0.776 | 38 / 11 | 0.986 | 0.442 | 0.310 |
| pooled | +0.02 | 1 | 500 | 49 | 0.776 | 38 / 11 | 0.865 | 0.328 | 0.275 |
| pooled | +0.02 | 1 | 5000 | 49 | 0.776 | 38 / 11 | 0.844 | 0.017 | 0.020 |
| pooled | +0.02 | 0.001 | 50 | 49 | 0.776 | 38 / 11 | 0.413 | 0.364 | 0.468 |
| pooled | +0.02 | 0.001 | 500 | 49 | 0.776 | 38 / 11 | 0.438 | 0.118 | 0.213 |
| pooled | +0.02 | 0.001 | 5000 | 49 | 0.776 | 38 / 11 | 0.281 | 0.005 | 0.017 |
| pooled | +0.10 | 120 | 50 | 49 | 0.776 | 38 / 11 | 0.982 | 0.129 | 0.116 |
| pooled | +0.10 | 120 | 500 | 49 | 0.776 | 38 / 11 | 1.032 | 0.062 | 0.057 |
| pooled | +0.10 | 120 | 5000 | 49 | 0.776 | 38 / 11 | 0.977 | -0.187 | -0.237 |
| pooled | +0.10 | 60 | 50 | 49 | 0.776 | 38 / 11 | 1.026 | 0.068 | 0.062 |
| pooled | +0.10 | 60 | 500 | 49 | 0.776 | 38 / 11 | 1.007 | 0.059 | 0.055 |
| pooled | +0.10 | 60 | 5000 | 49 | 0.776 | 38 / 11 | 0.954 | -0.072 | -0.082 |
| pooled | +0.10 | 30 | 50 | 49 | 0.776 | 38 / 11 | 0.998 | 0.085 | 0.079 |
| pooled | +0.10 | 30 | 500 | 49 | 0.776 | 38 / 11 | 0.990 | 0.010 | 0.010 |
| pooled | +0.10 | 30 | 5000 | 49 | 0.776 | 38 / 11 | 1.014 | 0.197 | 0.163 |
| pooled | +0.10 | 10 | 50 | 49 | 0.776 | 38 / 11 | 1.064 | 0.112 | 0.095 |
| pooled | +0.10 | 10 | 500 | 49 | 0.776 | 38 / 11 | 1.061 | 0.382 | 0.265 |
| pooled | +0.10 | 10 | 5000 | 49 | 0.776 | 38 / 11 | 1.072 | 0.375 | 0.259 |
| pooled | +0.10 | 3 | 50 | 49 | 0.776 | 38 / 11 | 1.031 | 0.132 | 0.114 |
| pooled | +0.10 | 3 | 500 | 49 | 0.776 | 38 / 11 | 0.997 | 0.356 | 0.263 |
| pooled | +0.10 | 3 | 5000 | 49 | 0.776 | 38 / 11 | 0.860 | 0.213 | 0.198 |
| pooled | +0.10 | 1 | 50 | 49 | 0.776 | 38 / 11 | 0.884 | 0.515 | 0.368 |
| pooled | +0.10 | 1 | 500 | 49 | 0.776 | 38 / 11 | 0.810 | 0.395 | 0.328 |
| pooled | +0.10 | 1 | 5000 | 49 | 0.776 | 38 / 11 | 0.523 | 0.089 | 0.146 |
| pooled | +0.10 | 0.001 | 50 | 49 | 0.776 | 38 / 11 | 0.325 | 0.460 | 0.586 |
| pooled | +0.10 | 0.001 | 500 | 49 | 0.776 | 38 / 11 | 0.305 | 0.484 | 0.613 |
| pooled | +0.10 | 0.001 | 5000 | 49 | 0.776 | 38 / 11 | 0.199 | 0.238 | 0.545 |
| soccer-top-ml | +0.02 | 120 | 50 | 22 | 0.727 | 16 / 6 | 1.201 | -0.575 | -0.919 |
| soccer-top-ml | +0.02 | 120 | 500 | 22 | 0.727 | 16 / 6 | 1.149 | -0.629 | -1.212 |
| soccer-top-ml | +0.02 | 120 | 5000 | 22 | 0.727 | 16 / 6 | 1.065 | -0.651 | -1.572 |
| soccer-top-ml | +0.02 | 60 | 50 | 22 | 0.727 | 16 / 6 | 1.087 | -0.347 | -0.469 |
| soccer-top-ml | +0.02 | 60 | 500 | 22 | 0.727 | 16 / 6 | 1.064 | -0.344 | -0.478 |
| soccer-top-ml | +0.02 | 60 | 5000 | 22 | 0.727 | 16 / 6 | 0.955 | -0.553 | -1.376 |
| soccer-top-ml | +0.02 | 30 | 50 | 22 | 0.727 | 16 / 6 | 1.078 | -0.304 | -0.393 |
| soccer-top-ml | +0.02 | 30 | 500 | 22 | 0.727 | 16 / 6 | 1.072 | -0.258 | -0.318 |
| soccer-top-ml | +0.02 | 30 | 5000 | 22 | 0.727 | 16 / 6 | 1.120 | 0.263 | 0.190 |
| soccer-top-ml | +0.02 | 10 | 50 | 22 | 0.727 | 16 / 6 | 1.089 | -0.226 | -0.262 |
| soccer-top-ml | +0.02 | 10 | 500 | 22 | 0.727 | 16 / 6 | 1.011 | 0.381 | 0.274 |
| soccer-top-ml | +0.02 | 10 | 5000 | 22 | 0.727 | 16 / 6 | 0.997 | 0.240 | 0.194 |
| soccer-top-ml | +0.02 | 3 | 50 | 22 | 0.727 | 16 / 6 | 1.096 | -0.236 | -0.274 |
| soccer-top-ml | +0.02 | 3 | 500 | 22 | 0.727 | 16 / 6 | 1.125 | 0.184 | 0.141 |
| soccer-top-ml | +0.02 | 3 | 5000 | 22 | 0.727 | 16 / 6 | 1.305 | -0.076 | -0.062 |
| soccer-top-ml | +0.02 | 1 | 50 | 22 | 0.727 | 16 / 6 | 1.067 | 0.335 | 0.239 |
| soccer-top-ml | +0.02 | 1 | 500 | 22 | 0.727 | 16 / 6 | 1.174 | 0.278 | 0.192 |
| soccer-top-ml | +0.02 | 1 | 5000 | 22 | 0.727 | 16 / 6 | 1.382 | -0.089 | -0.069 |
| soccer-top-ml | +0.02 | 0.001 | 50 | 22 | 0.727 | 16 / 6 | 0.387 | 0.081 | 0.172 |
| soccer-top-ml | +0.02 | 0.001 | 500 | 22 | 0.727 | 16 / 6 | 0.313 | 0.131 | 0.296 |
| soccer-top-ml | +0.02 | 0.001 | 5000 | 22 | 0.727 | 16 / 6 | 0.385 | 0.057 | 0.129 |
| soccer-top-ml | +0.10 | 120 | 50 | 22 | 0.727 | 16 / 6 | 1.079 | -0.357 | -0.495 |
| soccer-top-ml | +0.10 | 120 | 500 | 22 | 0.727 | 16 / 6 | 1.189 | -0.555 | -0.874 |
| soccer-top-ml | +0.10 | 120 | 5000 | 22 | 0.727 | 16 / 6 | 1.051 | -0.619 | -1.433 |
| soccer-top-ml | +0.10 | 60 | 50 | 22 | 0.727 | 16 / 6 | 1.087 | -0.347 | -0.469 |
| soccer-top-ml | +0.10 | 60 | 500 | 22 | 0.727 | 16 / 6 | 1.066 | -0.344 | -0.476 |
| soccer-top-ml | +0.10 | 60 | 5000 | 22 | 0.727 | 16 / 6 | 0.917 | -0.424 | -0.859 |
| soccer-top-ml | +0.10 | 30 | 50 | 22 | 0.727 | 16 / 6 | 1.078 | -0.304 | -0.393 |
| soccer-top-ml | +0.10 | 30 | 500 | 22 | 0.727 | 16 / 6 | 1.073 | -0.258 | -0.317 |
| soccer-top-ml | +0.10 | 30 | 5000 | 22 | 0.727 | 16 / 6 | 1.012 | 0.173 | 0.146 |
| soccer-top-ml | +0.10 | 10 | 50 | 22 | 0.727 | 16 / 6 | 1.089 | -0.226 | -0.262 |
| soccer-top-ml | +0.10 | 10 | 500 | 22 | 0.727 | 16 / 6 | 1.068 | 0.310 | 0.225 |
| soccer-top-ml | +0.10 | 10 | 5000 | 22 | 0.727 | 16 / 6 | 0.961 | 0.387 | 0.287 |
| soccer-top-ml | +0.10 | 3 | 50 | 22 | 0.727 | 16 / 6 | 1.055 | -0.236 | -0.288 |
| soccer-top-ml | +0.10 | 3 | 500 | 22 | 0.727 | 16 / 6 | 1.076 | 0.257 | 0.193 |
| soccer-top-ml | +0.10 | 3 | 5000 | 22 | 0.727 | 16 / 6 | 0.956 | 0.083 | 0.080 |
| soccer-top-ml | +0.10 | 1 | 50 | 22 | 0.727 | 16 / 6 | 0.994 | 0.350 | 0.260 |
| soccer-top-ml | +0.10 | 1 | 500 | 22 | 0.727 | 16 / 6 | 1.012 | 0.282 | 0.218 |
| soccer-top-ml | +0.10 | 1 | 5000 | 22 | 0.727 | 16 / 6 | 0.906 | 0.063 | 0.065 |
| soccer-top-ml | +0.10 | 0.001 | 50 | 22 | 0.727 | 16 / 6 | 0.340 | 0.201 | 0.372 |
| soccer-top-ml | +0.10 | 0.001 | 500 | 22 | 0.727 | 16 / 6 | 0.293 | 0.248 | 0.459 |
| soccer-top-ml | +0.10 | 0.001 | 5000 | 22 | 0.727 | 16 / 6 | 0.234 | 0.177 | 0.430 |
| soccer-other-ml | +0.02 | 120 | 50 | 27 | 0.815 | 22 / 5 | 0.926 | 0.638 | 0.408 |
| soccer-other-ml | +0.02 | 120 | 500 | 27 | 0.815 | 22 / 5 | 1.007 | 0.537 | 0.348 |
| soccer-other-ml | +0.02 | 120 | 5000 | 27 | 0.815 | 22 / 5 | 0.945 | 0.418 | 0.307 |
| soccer-other-ml | +0.02 | 60 | 50 | 27 | 0.815 | 22 / 5 | 0.982 | 0.662 | 0.403 |
| soccer-other-ml | +0.02 | 60 | 500 | 27 | 0.815 | 22 / 5 | 0.961 | 0.904 | 0.485 |
| soccer-other-ml | +0.02 | 60 | 5000 | 27 | 0.815 | 22 / 5 | 1.062 | 0.985 | 0.481 |
| soccer-other-ml | +0.02 | 30 | 50 | 27 | 0.815 | 22 / 5 | 0.938 | 0.536 | 0.364 |
| soccer-other-ml | +0.02 | 30 | 500 | 27 | 0.815 | 22 / 5 | 1.046 | 0.491 | 0.320 |
| soccer-other-ml | +0.02 | 30 | 5000 | 27 | 0.815 | 22 / 5 | 1.254 | 0.126 | 0.092 |
| soccer-other-ml | +0.02 | 10 | 50 | 27 | 0.815 | 22 / 5 | 1.051 | 0.559 | 0.347 |
| soccer-other-ml | +0.02 | 10 | 500 | 27 | 0.815 | 22 / 5 | 1.146 | 0.494 | 0.301 |
| soccer-other-ml | +0.02 | 10 | 5000 | 27 | 0.815 | 22 / 5 | 1.446 | 0.442 | 0.234 |
| soccer-other-ml | +0.02 | 3 | 50 | 27 | 0.815 | 22 / 5 | 1.154 | 0.582 | 0.335 |
| soccer-other-ml | +0.02 | 3 | 500 | 27 | 0.815 | 22 / 5 | 0.787 | 0.305 | 0.279 |
| soccer-other-ml | +0.02 | 3 | 5000 | 27 | 0.815 | 22 / 5 | 0.731 | 0.279 | 0.276 |
| soccer-other-ml | +0.02 | 1 | 50 | 27 | 0.815 | 22 / 5 | 0.912 | 0.591 | 0.393 |
| soccer-other-ml | +0.02 | 1 | 500 | 27 | 0.815 | 22 / 5 | 0.448 | 0.415 | 0.481 |
| soccer-other-ml | +0.02 | 1 | 5000 | 27 | 0.815 | 22 / 5 | 0.230 | 0.301 | 0.566 |
| soccer-other-ml | +0.02 | 0.001 | 50 | 27 | 0.815 | 22 / 5 | 0.429 | 0.719 | 0.627 |
| soccer-other-ml | +0.02 | 0.001 | 500 | 27 | 0.815 | 22 / 5 | 0.518 | 0.087 | 0.143 |
| soccer-other-ml | +0.02 | 0.001 | 5000 | 27 | 0.815 | 22 / 5 | 0.227 | -0.150 | -1.945 |
| soccer-other-ml | +0.10 | 120 | 50 | 27 | 0.815 | 22 / 5 | 0.912 | 0.712 | 0.438 |
| soccer-other-ml | +0.10 | 120 | 500 | 27 | 0.815 | 22 / 5 | 0.926 | 0.711 | 0.434 |
| soccer-other-ml | +0.10 | 120 | 5000 | 27 | 0.815 | 22 / 5 | 0.926 | 0.517 | 0.359 |
| soccer-other-ml | +0.10 | 60 | 50 | 27 | 0.815 | 22 / 5 | 0.982 | 0.662 | 0.403 |
| soccer-other-ml | +0.10 | 60 | 500 | 27 | 0.815 | 22 / 5 | 0.964 | 0.659 | 0.406 |
| soccer-other-ml | +0.10 | 60 | 5000 | 27 | 0.815 | 22 / 5 | 0.980 | 0.852 | 0.465 |
| soccer-other-ml | +0.10 | 30 | 50 | 27 | 0.815 | 22 / 5 | 0.938 | 0.643 | 0.407 |
| soccer-other-ml | +0.10 | 30 | 500 | 27 | 0.815 | 22 / 5 | 0.930 | 0.517 | 0.357 |
| soccer-other-ml | +0.10 | 30 | 5000 | 27 | 0.815 | 22 / 5 | 1.015 | 0.253 | 0.200 |
| soccer-other-ml | +0.10 | 10 | 50 | 27 | 0.815 | 22 / 5 | 1.046 | 0.619 | 0.372 |
| soccer-other-ml | +0.10 | 10 | 500 | 27 | 0.815 | 22 / 5 | 1.056 | 0.503 | 0.323 |
| soccer-other-ml | +0.10 | 10 | 5000 | 27 | 0.815 | 22 / 5 | 1.173 | 0.351 | 0.230 |
| soccer-other-ml | +0.10 | 3 | 50 | 27 | 0.815 | 22 / 5 | 1.011 | 0.647 | 0.390 |
| soccer-other-ml | +0.10 | 3 | 500 | 27 | 0.815 | 22 / 5 | 0.920 | 0.517 | 0.360 |
| soccer-other-ml | +0.10 | 3 | 5000 | 27 | 0.815 | 22 / 5 | 0.739 | 0.370 | 0.334 |
| soccer-other-ml | +0.10 | 1 | 50 | 27 | 0.815 | 22 / 5 | 0.795 | 0.711 | 0.472 |
| soccer-other-ml | +0.10 | 1 | 500 | 27 | 0.815 | 22 / 5 | 0.621 | 0.551 | 0.470 |
| soccer-other-ml | +0.10 | 1 | 5000 | 27 | 0.815 | 22 / 5 | 0.200 | 0.140 | 0.413 |
| soccer-other-ml | +0.10 | 0.001 | 50 | 27 | 0.815 | 22 / 5 | 0.314 | 0.771 | 0.710 |
| soccer-other-ml | +0.10 | 0.001 | 500 | 27 | 0.815 | 22 / 5 | 0.314 | 0.769 | 0.710 |
| soccer-other-ml | +0.10 | 0.001 | 5000 | 27 | 0.815 | 22 / 5 | 0.168 | 0.365 | 0.685 |
