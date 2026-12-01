# R3-02 addendum 1: audit

**Verdict: WEAKENED.** The label "WORTH A PAPER RUN" does follow from addendum_1.md and the data. With my own code, every number that decides it matches the executor to the cent, and so does the cell I fixed by hash. Three things are weaker than results_add1.md makes them look:

- One more losing fill would turn every qualifying cell negative. The "days erased" wording hides this.
- The best cell named in the headline (1,000 USD) is capital-bound once the hours run live.
- With zero losses in 103 fills, the data cannot show whether the edge is positive.

Auditor of addendum 1. Started 2026-12-01 02:59:32 UTC (`date -u`), budget 25 minutes. One process at a time, `ulimit -v` 2.5 GB, no network. I did not edit any executor or frozen file. My code is in `add1/audit/`:

- `b1_cells.py`: own fills, capital and halves. It does not import the executor's code. The fills follow the main-run auditor's `audit/a2_account.py` and `audit/a5_api_info.py`.
- `b3_extra.py`: live-equivalent capital, the API double-count guard, the wrong-reading event and the loss-rate arithmetic.
- `hash_cell.txt`, plus logs `b1.log`, `b2_match.log`, `b3.log` and `b1_out.json`.

## What matched

**Frozen files.** addendum_1.md is unchanged since commit 749bb2e. sha256 `82dec010…c842`, the same on disk and at HEAD, and `git diff HEAD` is empty. protocol.md is unchanged since 62b889f, sha256 `cd01a3dd…d31f`. round2/COMMON.md is unchanged since cb84c0d, sha256 `127c04a6…bbe8`. NOTES_ADD1.md is identical to NOTES_ADD1.frozen.md.

**Tape reading.** I ran the main-run auditor's own match code (`audit/a1_match.py`, not the executor's) on the same 20 validation markets. At 5 s on venue time it gives 971 of 1,051 = 92.39%. At 2 s it gives 482 of 1,051 = 45.86%, and on receive time at 2 s it gives 504. The 10 s, 30 s and any-offset windows also give 971, so every price-and-size match falls within 5 s. T2 is valid under the addendum's rule and decides.

**Scaling.** I counted 85 S hours and 40 F hours processed, and 1,218 S and 2,365 F candidate hours. That gives S 0.151567 and F 0.582273 USD a day per sample USD, the same as the main run and the executor. Part S and Part F are scaled separately and then summed.

**Cells.** The extra cell, fixed by hash before I looked at any value, is 5000/50/0.999: the smallest sha1 of `'R3-02-add1-audit:'+cell` among the 28 cells that are not named best. Every cell below matches the executor exactly. The table shows reading T2; each entry is account, order size and level.

| cell | USD a day | yield % | taken / placed | with fill | filled USD | peak | halves | losing | no tape |
|---|---|---|---|---|---|---|---|---|---|
| 1000/50/0.995 (best, 1,000 USD) | 3.5411 | 0.3541 | 1997 / 4830 | 49 | 1880.99 | 1000 | 1.380 / 2.161 | 0 | 1010 |
| 5000/50/0.995 (best, 5,000 USD) | 6.6715 | 0.1334 | 4642 / 4830 | 103 | 4101.52 | 5000 | 2.777 / 3.895 | 0 | 2905 |
| 20000/200/0.995 (best, 20,000 USD) | 22.6547 | 0.1133 | 4642 / 4830 | 103 | 13064.87 | 20000 | 9.613 / 13.042 | 0 | 2905 |
| unlimited/50/0.995 (best, unlimited) | 6.6885 | 0.0826 on peak 8100 | 4830 / 4830 | 104 | 4123.85 | 8100 | 2.794 / 3.895 | 0 | 3054 |
| 5000/50/0.999 (hash cell) | 1.4597 | 0.0292 | 4398 / 4527 | 135 | 5241.00 | 5000 | 0.658 / 0.802 | 0 | 2743 |

These also match in T2: 1000/50/0.990 (3.662 USD a day, 18 fills), 5000/200/0.995 (12.620, 54 fills), 20000/50/0.995 (6.688, 104 fills, peak 8100) and unlimited/200/0.995 (22.672, peak 32400). Under T1 these match: 1000/50/0.995 (3.5493, 52 fills, peak 1003.32), 5000/50/0.995 (5.9604, 0.1192%, 96 fills), 20000/200/0.995 (20.5392, 0.1027%, 96 fills) and the hash cell (1.2561, 125 fills).

Bootstrap over 2,612 games, 2,000 draws, seed 7, 5th to 95th percentile of yield: 0.2524 to 0.4643% for 1000/50/0.995 and 0.1055 to 0.1622% for 5000/50/0.995. Both match.

**Capital rule.** Each taken order reserves B at t0. At the order end, B minus the cost of the filled part returns. The cost of the filled shares stays committed until max(closedTime, end), or q + 6 h if there is no closedTime, and then the payout returns. Releases at a time are processed before reservations at that time. Peak = the largest committed amount. My independent heap gives the same peaks.

I ran a second model that follows the addendum's text literally: free = account − committed, so realised gains cannot be reused. In T2 it gives identical results in every cell above. In T1 it differs only in the last order or two: 1000/50/0.995 takes 2209 orders instead of 2210, with the same D3 and peak 1000.00 instead of 1003.32. In 5000/200/0.995 the T1 yield is 0.2779% instead of 0.2809%. The executor's cash model, with gains reusable, is a small and declared deviation that changes no label cell.

**Losing fills are in the totals.** A lost side pays 0 against the full cost, in both my code and the executor's. There are none in any cell. The only wrong reading among the 4,957 alive events is `scoc-kir-rut-2026-09-12-kir`. It is placed only at 0.990, where its eligible size is below the queue ahead (no fill). At 0.995, 0.997 and 0.999 it fails the tick check, so in the deciding level it is not even placed.

**Halves.** I sorted the alive events by q, took the first ceil(4957/2) against the rest, and scaled each order's net into the half of its event. The halves sum to D3.

**Label from my numbers.** 1000/50/0.995 in T2 has a yield of 0.354% (0.10% or more), 49 orders with a fill (30 or more) and both halves above 0, so the label is WORTH A PAPER RUN. 5000/50/0.995 qualifies too: 0.133%, 103 fills, both halves above 0. In T1 the same two cells qualify.

## Findings

1. **One more losing fill in the sample makes every qualifying cell negative. results_add1.md (Table 9 and item 5) misstates this as "erases 1.1 to 4.6 days".** One lost 50 USD fill takes 50 × 0.995 × the scale factor off D3: about 7.54 USD a day in Part S and 28.97 USD a day in Part F. A lost 200 USD fill takes 30.2 and 115.9. The executor's "days erased" is that loss in USD a day divided by D3 in USD a day. Every ratio is at least 1.1, which means D3 goes below zero. It does not mean the cell loses about a day's result. From my code:
   - 1000/50/0.995 goes from 3.54 to −4.00 with one S loss, or to −25.4 with one F loss.
   - 5000/50/0.995 goes from 6.67 to −0.87 with one S loss, or to −22.3 with one F loss.
   - 5000/200/0.995 goes to about −17.6 with one S loss.
   - 20000/200/0.995 goes to about −7.5 with one S loss.

   The label sits on the 0-loss outcome. One wrong fill anywhere in the 0.995 flow would remove all six qualifying cells, as long as the cell took that order.
2. **With few fills, the sign of the edge is not determined. The bootstrap interval does not show this.** At 0.995 the break-even loss rate is 0.50% of fills: the mean gain is 0.20 USD and the mean cost 39.8 USD per fill. The data give 0 losses in 103 fills, with an exact 95% upper bound of 2.9%. For the 1,000 USD cell it is 0 in 49, upper bound 5.9%. If the true loss rate were exactly break-even, 0 losses in 103 fills would still occur 60% of the time (78% in 49 fills). The bootstrap over games resamples a sample with no losses in it, so its 5th percentile (0.105%) cannot reflect this.

   The loss rate per fill = wrong-reading rate × P(fill | wrong) / fill rate. The fill rate is 103 / 4642 = 2.2%. At the observed wrong rate of 0.020%, the edge is positive only if P(fill | wrong) is below about 0.55. At the Wilson upper bound of 0.114%, it must be below about 0.10. The only direct evidence on P(fill | wrong): the 300 s rule's one wrong event got no fill (0 of 1, and it is not placeable at 0.995), and the main run's 120 s variant filled 1 of its 4 wrong readings.
3. **One fewer fill does not move the label. One more ordinary winning fill hardly moves it either.** A winning fill adds about 0.20 sample USD, which is 0.03 to 0.12 USD a day. The fill count is well above 30 in the deciding cells (49 and 103), and the top 3 games carry 0.07 of the net in the 5,000 USD cell. The fragile direction is a single loss (finding 1).
4. **The headline's best cell (1,000 USD, 0.354%) would be capital-bound live.** I recomputed the live-equivalent average capital: capital-hours × scale / 24.

   | cell | live-equivalent average capital |
   |---|---|
   | 1000/50/0.995 | 1625.9 USD |
   | 5000/50/0.995 | 3428.6 USD |
   | unlimited/50/0.995 | 3573.0 USD |
   | 5000/200/0.995 | 7323.1 USD |
   | 20000/200/0.995 | 13556.8 USD |

   These match the executor's Table 11. In the sample the 125 processed hours are spread over about 100 days, so the hours do not compete. A live day has about 36 candidate hours, with locks up to 6 h. Four of the six qualifying cells need more average capital than the account holds, so their yields are overstated. The unlimited flow earns 6.688 / 3573 = 0.187% a day per average dollar tied up. That suggests the 1,000 USD account would earn roughly half of the 0.354% live, which is a rough estimate and not a measurement.

   The 5,000 USD / 50 USD / 0.995 cell is the only 50 USD qualifying cell whose average need is below its account size. Its peak need is above 5,000 (the sample peak with no limit is 8,100), so its 0.133% is an upper value too. A haircut of more than 25% in orders taken would put it below 0.10%.
5. **Possible double counting of API trades just after the hour is small.** I dropped every API trade with block time within 5 s after h1. That costs exactly one fill in each deciding cell:

   | cell | D3, USD a day | yield % |
   |---|---|---|
   | 1000/50/0.995 | 3.395 | 0.340 |
   | 5000/50/0.995 | 6.525 | 0.1305 |
   | 20000/200/0.995 | 22.270 | 0.1114 |
   | 5000/200/0.995 | 12.235 | 0.2447 |

   All four still qualify.
6. **T2 is a floor for large accounts.** 2905 of the 4642 orders taken by 5000/50/0.995 have no tape on disk. They get archive fills inside the hour only, while their capital stays locked to the long end. The executor declared this, and I confirm the counts. T1, with no API at all, also gives 0.119% and 96 fills for that cell.
7. **Selection.** The label needs one cell among 32, and 6 qualify in both readings. 5000/50/0.995 clears the bar by 33% on the point value, and its bootstrap 5th percentile is 0.105%. The other 50 USD qualifier with enough capital does not exist. The 0.990 level, which the main run called p*, does not qualify in any grid cell (at most 29 fills).
8. **Minor process points.** The freeze of NOTES_ADD1.md (02:54 UTC) rests on file mtimes, not on git order: the notes, the frozen copy and the results entered git in the same commit 24707d4 (02:58:26). After that commit, results_add1.md and a4_report.py were edited further in the working tree. The edits filled in the finish time and the hashes, added the live-capital sentence to the label paragraph and broadened item 1 of "What would make this untrustworthy". No cell number changed. I audited the working-tree version.

## What is safe to say and what is not

**Safe:**
- Under the frozen addendum, reading T2 decides. The 5 s match check gives 92.4%, and I reproduced it with the main-run auditor's code.
- The label rule is met, so the label is WORTH A PAPER RUN.
- The numbers of the deciding cells are reproduced exactly by independent code, including capital, peaks, halves and the bootstrap.
- No order in any cell lost. The one wrong reading was not filled, and at 0.995 it was not even placeable.
- The most defensible cell is 5,000 USD, 50 USD per order, 0.995: 6.67 USD a day, 0.133% a day in the sample (T1 0.119%), 103 fills.

**Not safe:**
- To quote 0.354% a day (1,000 USD) as an expected live yield. It is capital-bound live, and the live value is plausibly about half.
- To say a single lost fill "erases about 1 to 5 days". One lost fill in this sample turns every qualifying cell negative.
- To read the bootstrap interval as an interval for the edge. It contains no losses, and 0 in 103 fills is consistent with a loss rate up to 2.9%, about six times break-even.
- To say the rule has a positive expected value. That depends on P(fill | wrong reading), and the data estimate it from 0 of 1 (and 1 of 4 in the 120 s variant).

The paper run is the right next step only as a test of the loss rate per fill. It needs enough fills to see about one expected loss at break-even, roughly 200 or more fills at 0.995. Its pass rule should be fixed in advance on losses and not on yield.
