# Independent audit: rewards yield map (26-29 November 2026)

Auditor: a fresh-context session, did not write the study. Start 2026-11-30 21:33:55 UTC, writing from 21:52 UTC (both from `date -u`).
Code and small outputs: `studies/gaps/rewards_yield_map/audit/`. Audit data: `data/rewards_yield_map/audit/`. Choices written before
results: `audit/NOTES_IMPL.md`.

## Verdict: HOLDS (the verdict INCONCLUSIVE is right; the numbers reproduce; the size of the result is a model upper bound)

The author's verdict, INCONCLUSIVE, follows from the frozen rule: the recording-gap check fails under the operational rule
written before the tape was downloaded. Every number I re-derived matches. My own replay matches the author's book, reward and
fills on 12 market-days chosen by hash. My own account simulator gives +163.64 USD a day where the author has +163.65.

What the audit adds is about how far the dollars can be trusted, not about whether they were computed correctly:

- The universe test (t 3.65) depends on market-days where nobody else quotes in the band. Without the 185 market-days whose
  median competitors' score is 0, the mean is +0.30 USD per market-day with t 1.61. With a competitors' median of at least 10
  it is +0.04 with t 0.25.
- The account's reward depends on staying two-sided all day with no fill. I ran a stress where the losing side of a midpoint
  quote is filled once per market-day, judged by the mid 120 minutes later. The account then makes +29.4 USD a day (P) and
  +24.2 (O), and its reward falls from 190 to about 61 USD a day. Judging the losing side by settlement instead gives +15.2 / +16.1.
  Adding the empty-band exclusion on top gives -6.6 / -4.5.
- 91% of the account's reporting-period reward comes from markets that are no longer on the 30 November reward list. Their
  28-29 November rates rest on the 27 November configuration, and when that configuration ended is unknown. One of these
  markets is the Fear & Greed market. Its event ended at 2026-11-28 04:59 UTC, and the account still earned 61.5 USD in it
  that day. With these effects removed, the account stays positive while the "no new flow" assumption is kept: stopping at
  each market's end date gives +144.9 USD a day; quoting only markets still on the reward list gives +115.4. The size of the
  result therefore rests on the assumption the author already named, not on stale rates.

**Corrected headline.** INCONCLUSIVE stands. The pre-written recording-gap rule flags 45.7% of the sample; I find no rows
missing (646 of 646 prints on 10 more markets). The frozen model, reproduced exactly, gives +163.65 USD a day for 200 USD.
That figure is an upper bound: it assumes a midpoint quote in an empty book attracts no new flow and no other makers.
- With the losing side of each new quote filled once a day: about +15 to +29 USD a day.
- Without empty-band markets: about +55 to +66 USD a day.
- With both: about -7 to +1 USD a day.
- On the universe, outside empty bands, the edge is not significant (t 1.6, or 0.25 with a competitors' median of at least 10).

## 1. Frozen files

- protocol.md sha256 at start: `5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb`; `git diff` empty; last commit
  touching it `3bb1283`. At end: see the last section.
- `addendum_1.md` (larger accounts) is not part of this verdict and was not audited.

## 2. Independent reproduction (own code; no import of the author's functions)

- Sample: I ordered the candidate market-days by sha1("cid|day") with my own code (`a0_sample.py`; 4,838 candidates with
  rate >= 20). The ordered list was fixed in `sample_order.json` (sha256 f8a13482...) at 21:34:47 UTC, before I opened any
  per-market output. I took the first 12 in the universe. None of the first 12 candidates was outside it.
- Rows. Re-downloading every hour of every sample market would not fit the clock, so my replay reads the author's per-hour
  extracts. I checked those extracts against the raw archive (`a1_rawcheck.py`, `a3_rawcmp.py`). For 2026-11-28T12 and
  2026-11-29T03 I downloaded 4 files each, one at a time (HTTP 200 x 12, no 429) and deleted them after counting. Rows per
  sample market and event type: raw 20,593 / 32,732, extract 20,593 / 32,732, no difference.
- My own replay (`a2_replay.py`, about 8 s per market over 101 hours) rebuilds:
  - the YES book with NO rows mirrored, each row visible from its receive time and applied in venue order;
  - the quality gate and the tick;
  - the size-cutoff adjusted midpoint, including our own quotes;
  - the competitors' score with bound C;
  - the share and reward of the minimum quote for half band and k0;
  - fills under P and O on prints of (t_m, t_m+60 s], scoring only when the quote survives to t_m+30 s.

  Result per market-day (`compare12.json`, `a10_pnlcmp.py`):

| quantity (12 market-days) | author | mine | agreement |
|---|---|---|---|
| raw reward, half band P (sum) | 7.39 | 7.42 | 10 of 12 identical to 0.001; max diff 0.017 (both on 26 Nov, first day of the opening state) |
| raw reward, k0 P (sum) | 13.98 | 14.05 | 9 of 12 identical; max diff 0.037 |
| fills hP / hO / k0P / k0O | 10 / 19 / 21 / 75 | the same | 48 of 48 cells equal |
| fill result at settlement / end mark, hP / hO / k0P / k0O | 3.60 / 10.80 / -0.83 / 20.27 | the same | 0 market-days differ by > 0.01 |
| universe cost test (200 USD) | in | in (cost 18.2-198.0 USD) | 12 of 12 |

  Medians of the competitors' score differ on a few days (for example 575 on 28 Nov: 0.1 against 2.2). The two medians are
  taken over different sets of minutes. This does not enter any net figure.
- Parameters: my per-market-day rate, minimum size and band from the two raw snapshots equal `params.json` on all 4,838
  market-days (0 differences). 4,049 of them rest on the 27 November snapshot.

## 3. Re-aggregation (own code: `a5_reagg.py`, `a8_account.py`)

- Eight variants: every mean, se, t (event-clustered ratio estimator) and market-day count of `variants.csv` reproduced. Choice
  period under P: k0 -0.536, k1 -0.280, k2 -0.277, half +2.714, so the chosen placement is half band. Excluded families from
  26-27 Nov only: mentions, ornn-gpu, soccer-other-futures. Universe test, half band P, 28-29 Nov: +0.779, se 0.213, t 3.65,
  2,539 market-days, 427 events.
- 1-USD rule: 0 violations over 8 variants x 4,637 market-days; net = reward + fill result everywhere.
- Account, my own simulator over the author's per-minute tables (`acc_*.json`): reporting period P +163.64 USD a day (reward
  189.59, fills -25.95, 48 fills, 16 market-days, 10 markets, worst day +124.37); O +162.05; choice period P +103.12, O +101.32.
  All equal to `account.json`. The family exclusion changes nothing (+163.64 without it).
- Every condition of the verdict is reproduced: net > 0 under P and O, reward >= 1 USD a day, universe mean > 0 with t > 2 on
  >= 100 market-days. The recording-gap check fails under rule 18, hence INCONCLUSIVE.

## 4. Attacks

| attack | result | effect |
|---|---|---|
| Look-ahead, parameters | rate of day D only from a snapshot config with start_date <= D (and end_date >= D); my computation equals params.json | none |
| Look-ahead, quotes | quotes use the book at t_m (receive time <= t_m); share sampled at t_m+30 s; account ranking uses the share at t_m; placement and families from 26-27 Nov only (checked in code and by re-aggregation) | none |
| Reward formula vs `data/pm_docs/programs_liquidity-rewards.md` | quadratic S = ((v-s)/v)^2, Q_one = bids on m + asks on m', c = 3, single side allowed only for midpoint in [0.10, 0.90], normalised per sample, 1-USD minimum: all as coded. The documented epoch formula pays at least the model's R/1440 x share | none (the model errs low) |
| Our own displacement of the adjusted midpoint | included: the midpoint at the sample uses max(adjusted best bid, our bid) / min(adjusted best ask, our ask); my replay does the same and matches | none |
| Recording gaps, own 10 markets (the account's 10 reporting markets), Data API 10 requests at 1 per 2 s, 0 x 429, 0 x 403 | API trades 646, archive prints 646, 0 hours with API trades and no print; 627 matched by size and price within 1 cent. Under the strict rule 18, 4 of 17 market-days are flagged; all 56 unmatched trades are priced off the 1-cent grid | confirms the author's diagnostic: price representation, not missing rows |
| One market / event carries the result | account P without its best market (PSOE Toledo, +61.0 USD a day): +102.7 USD a day. Universe without top 1 / 3 / 5 events: t 3.56 / 3.25 / 2.96 | not concentrated in one market |
| Empty bands (author's own caveat, quantified) | universe: comp=0 market-days carry 1,271 of 1,979 USD of net; without them +0.30 (t 1.61); comp >= 10: +0.04 (t 0.25). Account: 153.2 of 189.6 USD a day of reward is from market-days with competitors' median < 10. Account re-run with those market-days ineligible: P +66.2, O +54.4 USD a day | universe significance disappears; account shrinks by 60-65% |
| Competitors join an empty band (arithmetic, no reallocation) | half of the thin-band reward lost: +87.0 USD a day (P); two thirds lost: +61.5 | large |
| Stale rates / markets past their end date | 91% of reporting reward from markets missing from the 30 Nov reward list. Stopping each market at its snapshot end_date: P +144.9, O +164.5 (capital moves elsewhere). Quoting only markets still listed on 30 Nov: P +115.4, O +112.9. Universe test on listed markets alive all day: +0.94, t 4.28 | moderate; does not break |
| A new midpoint quote gets picked off (stress, not a model): losing side filled once per market-day, at our price, at the first flat quote | side judged by the mid 120 min later: P +29.4, O +24.2 (reward 61.7: after one fill the quote is one-sided and mostly stops scoring); judged by settlement: P +15.2, O +16.1; choice period by settlement: P -14.2 | the headline needs the quote never to be picked off |
| Stress combined with no empty bands | P -6.6, O -4.5 (settlement side); P +1.4 (120-min side) | about zero |
| Every fill adverse (P) and rewards < 1 USD cut | positive fills set to 0: P +96.9, O +90.6 USD a day; 1-USD cut removes only 0.41 USD a day | survives, on recorded prints only |
| Inventory left at the end | unpaired, unresolved at the end mark: 2 markets, 40 shares, worth 6.2 USD at the end mark (at most 3.1 USD a day at risk); 36 of 48 fills (P) valued at settlement | small |
| Capital vs 200 USD | reserve = min size x 1 USD (two bids never cost more), about 190 USD in use every minute, plus locked inventory counted; minimum sizes 20-50 | consistent |

## 5. What a 200-dollar account should expect live tomorrow

The model figure is +160 USD a day (about 80% a day). It is an upper bound, not an expectation, for three reasons:

- It needs empty bands that stay empty after our quote appears.
- It needs midpoint quotes in wide books that nobody picks off.
- It relies on 28-29 November pools that have since been cut or delisted. For example, Canada unemployment went from 102 to
  3 USD a day on 30 November. Only 905 markets have a rate >= 20 on 30 November, against about 1,200 a day on 26-29 November.

Under the stresses above, the plausible range is about -7 to +30 USD a day. My central expectation is around +10 USD a day
(about 5% a day), with a real chance of zero or a small loss. One adverse fill costs at most min size x price, so 20-50 USD.
I would not expect anything near +160 a day.

Only a funded account can measure the following before real money:

1. The reward actually paid per market per day to a new small maker, read from the authenticated earnings endpoint, compared
   with the model's R/1440 x share. Also whether pools are paid to a new account and after a market's end date.
2. Whether the 1-USD minimum is cut per market or per account.
3. How fast a midpoint quote in a wide book is picked off, and the loss per fill: adverse selection on our own orders. The
   archive cannot show flow that a new price attracts.
4. How fast other makers join an empty band once our quote is visible (share decay).
5. Queue position on our own fills (P against O).

A paper quoter on live books can measure (4) only partly: it can see competitors arrive but not whether our quote caused it.

## Ideas, not tested (not run)

- A placement that never improves the raw best price by more than a few ticks (no quotes in the middle of an empty book), as a
  variant that needs no new-flow assumption.
- Rank the account by the competitors' score at t_m and leave out markets whose midpoint is outside [0.10, 0.90], where one
  fill ends all scoring.
- Re-run the universe test on today's reward list only.

## Hashes and clock

- protocol.md sha256 at start (21:33:55 UTC): 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb
- protocol.md sha256 at end: see below (appended by the auditor from `sha256sum` and `date -u`).
- HTTP: huggingface.co 12 requests (2 listings, 2 indexes, 8 data files), one at a time; data-api.polymarket.com 10 requests at
  1 per 2 s. No 429, no 403. Nothing committed or pushed. No background process left running.
- protocol.md sha256 at end (Mon Nov 30 21:52:34 UTC 2026): 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb
