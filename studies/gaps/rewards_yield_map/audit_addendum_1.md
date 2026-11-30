# Independent audit: addendum 1 to the rewards yield map (larger accounts)

Auditor: a fresh-context session that did not write the addendum code. Start 2026-11-30 22:11:51 UTC; computing stopped
22:19:05 UTC; written after that (all times from `date -u`). Own code: `audit_add1/b1_acc.py` (account simulator, written from
the main auditor's `audit/a8_account.py`; it does not import `add1_sim.py`), `audit_add1/b2_checks.py` (checks), small output
`audit_add1/checks.json`. Per-run results and per-market-day tables: `data/rewards_yield_map/audit_add1/acc_*.json`, `md_*.csv`.

## Verdict: WEAKENED

The dollars reproduce. My own simulator gives the author's reward to the cent at 200, 1,000, 5,000 and 20,000 USD under both
fill models, and the fill result within 0.1-1.5%. The stress variants reproduce too. What does not hold is the label and how the
numbers are read:

1. **CANDIDATE ignores a check that decides the verdict in the main protocol.** protocol.md, "Checks that decide whether the
   numbers can be trusted": if the recording-gap check fails, "the fill results are reported as not trustworthy and the verdict
   is INCONCLUSIVE". It failed (48 of 105 = 45.7%), and that is why the main run is INCONCLUSIVE. The addendum uses the same
   data and the same prints, and it says the verdict uses "the same wording as the main protocol". Partial fills depend on
   print *sizes*, so they lean on the archive's prints even more than full fills do. On a consistent reading all four sizes
   are **INCONCLUSIVE**. They are CANDIDATE only if the addendum's short verdict paragraph is read as replacing the
   protocol's check. The main audit found that the gap flag looks like an artefact of price representation (646 of 646
   prints present), so the formal label is weak either way, but the author should not have presented CANDIDATE as settled.
2. **Quotes below the minimum size are paid.** After a partial fill, `step()` in add1_sim.py keeps scoring what is left of
   the quote, even when that is below the market's minimum size. It scales the share by `rb/msz < 1`. A resting order below
   the minimum size earns nothing. With those sides set to zero (`minsz`): 1,000 P 578.34 (author 597.93), 5,000 P 1,582.52 /
   O 1,528.24 (author 1,643.37 / 1,585.13), 20,000 P 1,689.94 (author 1,784.93). That is an overstatement of 3-5%. The
   verdict and the shape of the curve do not change.
3. **The second day is half the first.** 5,000 P net: 28 Nov +2,284.6, 29 Nov +999.7. 20,000 P: +2,430.0 / +1,135.0.
   200 addendum P: +253.4 / +137.2. Most of the drop is reward (5,000 P reward 2,514.7, then 1,189.2), which fits pools of
   markets that leave the reward list. A two-day mean is not a run rate.
4. The stress variants are the author's own, and I reproduce them independently. They remove most of the result at
   5,000 and 20,000 USD, which the author's headline does mention.

**Corrected headline.** The extended model reproduces exactly. Under the frozen model with partial fills, the four sizes
make, in USD a day (P / O): 200: +195 / +192; 1,000: +598 / +611; 5,000: +1,642 / +1,585; 20,000: +1,783 / +1,854. If
quotes left below the minimum size earn nothing, that is 3-5% less. By the main protocol's full verdict rule these are
INCONCLUSIVE (the recording-gap check, same data), not CANDIDATE. The second day is half the first at every size. With the
audit's pick-off at settlement, 5,000 USD makes -27 / +13 and 20,000 USD makes -375 / -117 USD a day. Treat the dollar
figures as an upper bound for a quoter nobody reacts to. Do not treat them as an expected yield.

## 1. Frozen files

| file | sha256 at start (22:11:51 UTC) | sha256 at end |
|---|---|---|
| addendum_1.md | bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5 (= frozen value) | bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5 |
| protocol.md | 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb (= value quoted in the addendum) | unchanged |

`git diff` in the study shows one uncommitted file, `add1_sim.py`, with 14 changed lines. They add diagnostics only
(`share_full_frac`, `share_*_competed`, `max_raw_over_rate`) and an exploratory `grid` job set. The simulation logic is not
touched. `NOTES_ADDENDUM_1.md`, `add1_tables.py` and `addendum_1_results.md` are untracked. No frozen file is modified.

## 2. Reproduction with my own code

Reporting period 28-29 Nov, USD a day. Author's figures in brackets.

| account | net | reward | fills | n fills | markets / m-days | capital peak |
|---|---|---|---|---|---|---|
| 200 main, m=1, full, P | **163.649** (163.649) | 189.594 (189.594) | -25.945 (-25.945) | 48 (48) | 10 / 16 | 191.64 |
| 200 main, m=1, full, O | **162.049** (162.049) | 190.584 | -28.535 | 61 (61) | 10 / 16 | 191.64 |
| 200 addendum, partial, P | 195.30 (195.30) | 199.04 (199.04) | -3.74 | 52 (52) | 11 / 19 | 200.0 |
| 200 addendum, partial, O | 192.28 (192.28) | 201.06 (201.06) | -8.78 | 79 (79) | 11 / 19 | 200.0 |
| 1,000 addendum, partial, P | 598.06 (597.93) | 634.94 (634.94) | -36.88 (-37.01) | 148 (148) | 51 / 92 | 1,000 |
| 1,000 addendum, partial, O | 611.20 (611.13) | 652.31 (652.31) | -41.11 (-41.18) | 225 (225) | 51 / 92 | 1,000 |
| 5,000 addendum, partial, P | 1,642.17 (1,643.37) | 1,851.95 (1,851.95) | -209.78 (-208.58) | 1,079 (1,079) | 228 / 389 | 5,000 |
| 5,000 addendum, partial, O | 1,584.92 (1,585.13) | 1,787.99 (1,787.99) | -203.07 (-202.86) | 1,621 (1,621) | 228 / 388 | 5,000 |
| 5,000 addendum, **full** fills, P | 1,678.41 | 1,976.38 | -297.96 | 1,107 | 228 / 389 | 5,000 |
| 5,000 addendum, **full** fills, O | 1,713.18 | 1,932.20 | -219.02 | 1,667 | 228 / 388 | 5,000 |
| 20,000 addendum, partial, P | 1,782.51 (1,784.93) | 2,576.55 (2,576.55) | -794.04 (-791.62) | 2,659 (2,659) | 478 / 829 | 19,999.7 |
| 20,000 addendum, partial, O | 1,854.20 (1,855.96) | 2,445.00 (2,445.00) | -590.80 (-589.04) | 4,176 (4,176) | 479 / 829 | 19,995.2 |

Reward, fill counts, markets and market-days match exactly. The fill result differs by 0.1-2.4 USD a day. The cause is the
value used for unsettled markets: the author takes the last mid up to 30 Nov 05:00 over the whole series and falls back to the
120-minute mark; I take the last mid of 29 Nov plus 30 Nov 00:00-05:00 and drop a fill that has no value. Daily nets match
within 0.2-9 USD (for example 5,000 P: mine 2,284.63 / 999.71, the author's 2,283.62 / 1,003.12). Full fills at 5,000 USD
come out 2-8% *above* partial fills. Partial fills mostly cut the fill losses, and the two fill models do not change the
picture.

The author writes no per-market-day table, so the comparison by market-day was done on what both sides do write: per-day
totals, number of fills, markets and market-days, and the m distribution. My per-market-day tables (m, raw reward, reward
after the 1-USD rule, fills, fill result) are in `data/rewards_yield_map/audit_add1/md_*.csv` for the next check.

## 3. Attacks

| attack | result |
|---|---|
| Size rule (smallest m with estimated daily reward >= 2 USD, reserve <= 20% of the account) | Written independently as a loop over m (`choose_m`); same rewards to the cent. m is 1 for every entry at 200, 1,000 and 5,000 USD: capital is gone before markets that would need m > 1 rank high enough on reward per dollar. At 20,000 USD: m=1 in 355 market-day entries, m=2 in 63, m=3 in 24, m=4 in 11, m=5-8 in 25 (mean 1.58, as reported). No entry is at the 20% cap. **Holds.** |
| Share that ignores our own size | The author scales the odds by m (`m*s/(m*s+1-s)`), which is right for a score linear in size. With m = 1 at 5,000 USD the scaling bites only on part-filled quotes. Dropping it (`ownC`) gives 5,000 P +1,696.08, up 54 USD a day. **Holds; dilution is applied.** |
| Reward of a market-day above its daily pool | Max raw reward / daily rate: 0.639 (200 main), 0.673 (200 add), 0.996 (1,000), 1.000 (5,000 and 20,000). Two market-days exceed the rate by less than 1e-6 (float32 rounding). **Holds**, but at 5,000 USD and up the model collects a whole market's daily pool alone (empty band all day). |
| Partial fill larger than the print, or the same print used twice | Both codes fill min(remaining quote, sum of qualifying prints in that half-minute on that side). A print belongs to one half-minute and one side, and each half is read once per market-minute. Fill counts are identical (1,079 / 1,621 / 2,659 / 4,176). **Holds.** Model O still fills the whole print at our price ahead of the queue there; that is the frozen model, not a bug. |
| Quote smaller than the minimum size still paid | **Found (finding 2).** After a partial fill, the remaining quote is scored even below the minimum size. Effect -20 (1,000), -60 / -57 (5,000 P / O) and -93 (20,000 P) USD a day. |
| Capital in use above the account | Peak 200.0 / 1,000.0 / 5,000.0 / 19,999.7. The reserve is m x minimum size x 1 USD per held market, plus unpaired cost locked until settlement. Unpaired inventory never exceeds the quote size. **Holds.** |
| 1-USD rule | Applied per market per UTC day on the raw sum. Share of market-days under 1 USD: .211 / .174 / .183 / .257 (P), the same as the author's. **Holds.** |
| Choices that use the reporting period | I recomputed the excluded families myself from the choice-period `net__halfP` and got identical results. m and the ranking use only that minute's book. The 30 Nov list is used only in the "inlist" stress. **No leak found.** The universe t-test is a reporting-period quantity by the protocol's own design. |
| One market or event carrying a size | 200 add P: the top event (1310070, the Spanish election markets) is 45% of net and the top 5 events are 87%; without the top event, +107 USD a day. 1,000 P: 15% / 44%, +510 without the top event. 5,000 P: 5% / 21%, +1,554. 20,000 P: 6% / 22%, +1,677. Concentration matters for the 200 and 1,000 accounts only. |
| Stress variants as the audit defined them (own code) | 200 main full: pick-off at settlement P **15.15** (audit 15.2). Addendum rule, partial, P / O: 1,000 at settlement 48.69 (author 47.33); 5,000 at settlement **-27.11 / +13.19** (author -27.85 / +12.44); 5,000 thin + settlement -3.22 (author -4.57); 5,000 thin P 568.92 (author 569.26); 20,000 at settlement **-375.47 / -117.39** (author -374.52 / -114.60). **Reproduced.** |
| Percent a day halves at about 2,600 USD | From the author's grid: 97.6% at 200, 53.1% at 2,000, 46.4% at 3,000; linear interpolation gives about 2,640 (P). Arithmetic holds. The curve is not monotone (67.5% at 300, 58.0% at 750, 59.8% at 1,000), and the 200 figure rests on one event, so "relative to 200" is a fragile anchor (the author says so). |

## 4. What each size should expect live tomorrow (plain words)

The model assumes nobody reacts to our quote, the 26-27 Nov pools are still paid, and a resting order at the midpoint is
not picked off. Each of these is already known to be weak. The 29 Nov figure is half the 28 Nov one, 91% of the 200-USD
main reward came from markets that were off the reward list by 30 Nov, and the audit's pick-off stress wipes out the larger
accounts. My ranges, USD a day, before fees and before any reward actually paid is measured:

- **200 USD:** about -10 to +60, central guess +20 to +40. The model's +195 comes from about 11 markets and one Spanish
  election event. The listed-only stress gives +108 and pick-off +37 / +30.
- **1,000 USD:** about 0 to +200, central guess +50 to +100. Pick-off +48, thin-band exclusion +202, listed-only +625.
- **5,000 USD:** about -200 to +500, central guess near 0 to +200. Pick-off at settlement -27 / +13, judged at 120 min
  +265 / +318, thin-band +569.
- **20,000 USD:** about -400 to +400, central guess near zero or a loss. Pick-off at settlement -375 / -117. Reward is
  capped near 3,000 USD a day while fill losses grow with size.

What would make the larger sizes worse than the model:

1. **Visibility.** At 20,000 USD the quotes go up to 8 times the minimum size and take the whole in-band score in 14-30% of
   scored minutes. A large resting order at the midpoint invites informed takers, so the pick-off case becomes the base
   case. The model has no reaction from other makers or takers.
2. **Pools cut or delisted.** Most of the dollars at every size come from pools on the 27 Nov configuration. The second day
   already halves, and pools that end take the reward with them while fills and inventory stay.
3. **Other makers joining.** The share of an empty band is 1.0 in the model. One competitor at equal score halves it, and at
   the median competed share (3-5%) the reward per market is cents. Larger accounts depend more on spreading into many thin
   markets, so they lose more when makers arrive.
4. Fill losses scale with size and are measured on archive prints whose recording check failed under its frozen rule.
5. Quotes left below the minimum size after a partial fill earn nothing: 3-5% off the model at once.

A larger account is not justified by these numbers. The next useful step is the one the main protocol already allows: a live
measurement of the minimum quote in at most three markets, to read the reward actually paid.
