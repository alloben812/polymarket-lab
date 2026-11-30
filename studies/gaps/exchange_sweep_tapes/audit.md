# Audit: exchange sweep from the trade tape (studies/gaps/exchange_sweep_tapes)

Auditor: independent agent, fresh context, 2026-11-30 13:32-13:55 UTC. Checklist: `docs/audit-checklist.md`.
Audit code: `audit/` (own parser, event finder, stale and fill code; nothing imported from the study's scripts).
Sources and their dates: the study's files (written 2026-11-30 13:15-13:31 UTC), the original lab caches it drew on
(downloaded 2026-11-27..30), the gamma listing in `data/gaps_calibration_map/listing/` (2026-11-27), three Data API
pages fetched again by this audit (2026-11-30 13:40 UTC), and one hour of the parallel book study's derived output
(`data/exchange_sweep_books/hours/2026-11-22T14.sports.*`, unaudited, used only as a cross-check of one event).

## Verdict: WEAKENED

The numbers reproduce exactly and no family passes the decision rule, also under a much wider event definition the
audit tried. But the headline claims more coverage than was measured, and its dollar figures are per sample, not per
family. What holds is a measured "nowhere" for about ten families, not for 82.

## Corrected headline

In 4,714 markets with cached tapes (1.06% of the 443,580 markets closed 2026-09-01..11-29, 13.2% of their gamma
volume), no family passes the pre-registered rule: 979 repricing events (580 confirmed) in the protocol definition.
The audit reproduced this exactly. No family passes either when events in thin books are allowed: 6,974 events,
3,875 confirmed, real-time trigger. This is a measured "nowhere" only where the sample is large and covers both halves of the
window: soccer moneylines (top leagues 150 markets = 124 matches; other leagues 150 = 98 matches), BTC 5m, weather
temperature, economics, geopolitics, elections, counters, mentions, culture-other, and the tennis lines.
- 37 of 82 families have no market, or one market, in the early half, so the rule's "positive in both halves"
  condition could not be met there whatever the data said. All the crypto families except BTC 5m are among them, and
  so are CS2, tech, the NBA lines and the soccer lines.
- 36 families have fewer than 10 markets.
- Esports is the second-largest group by volume (2.22B USD in 90 days) and has 109 markets in the sample, 6 protocol
  events, and no early half.
- MLB has 5 markets of 6,545.

The "USD a week" figures are sample totals divided by 12.86 weeks. Scaled to the family's volume, the ceiling for a
50 USD order arriving 5 s after the first print (side and limit known from the future) is about:
- 56 USD a week in soccer-top-ml (not 23);
- 121 USD a week in soccer-other-ml (not 20);
- 656 USD a week in BTC 5m (not 12).

The real-time rule (R1, 5 s, 50 USD, sharing each print) stays at or below about 50 USD a week family-wide. It is
negative in BTC 5m (about -360 USD a week) and never positive in both halves with a 90% interval above 0, at least
10 clusters and a top cluster of at most 30%.

## Checks

### 6. Independent reproduction (done first)

`audit/a1_recompute.py` reads the ORIGINAL caches named in `status.jsonl` (gaps_cross_venue_signal, gaps_sports_lag,
tape, gaps_copy, gaps_maker_edge, gaps_weather_obs, culture_tapes), not the author's normalised copies. It maps
outcomes by the gamma listing, cuts each tape to its newest 4,000 rows, and implements the protocol text from scratch.

```
python3 -I audit/a1_recompute.py data data/exchange_sweep_tapes/raw/cache_tapes/status.jsonl audit/a1_out.json \
        esports-cs2-ml soccer-top-ml weather-temperature
```

| family (why chosen) | markets | rows | events c/r | after-5 s stale /wk | UB 5 s 50 USD /wk | R1 5 s /wk | R1 early / late total |
|---|---|---|---|---|---|---|---|
| soccer-top-ml (most slow money) | 150 | 380,605 | 107 / 43 | 15,038.8 (study 15,038.8) | 23.05 (23.05) | 2.33 (2.33) | -50.7 / 80.7 (same) |
| weather-temperature (large, fast) | 150 | 78,876 | 35 / 32 | 42.0 (42.0) | 1.64 (1.64) | 0.83 (0.83) | 9.2 / 1.4 (same) |
| esports-cs2-ml (small, my pick) | 71 of 72 | 101,935 | 2 / 4 | 274.9 (274.9) | 0.64 (0.64) | 0.68 (0.68) | 0 / 8.7 (same) |

All 371 market row counts equal the author's copies. The 72nd CS2 tape is this study's own list format, which my
parser skips.

`audit/a2_sweep.py` runs my code over all 82 families (on the author's normalised tapes, validated above). It gives
979 events and 580 confirmed, the author's totals.

Raw-data check. `audit/a4_apicheck.py` compares a fresh `trades?condition=` page with the cache, for one weather
market, one CS2 market and the Villarreal moneyline (3 requests, 3 s apart, User-Agent `research-probe/1.0`, raw
pages deleted after comparison):
- 588/588, 656/656 and 1,000/1,000 rows match on (stamp, side, outcome, price, size);
- there are no fresh-only and no cached-only rows;
- every row is a taker row with one wallet, so mirrored rows are not in the tape.

Book cross-check (one event). Barcelona-Villarreal, 22 Nov, first print 14:21:17 block time:
- Tape (Villarreal market): R1 = UB at 5 s buys 74.6 shares for 50 USD, +22.3 USD at the 10-minute level.
- The book study's L2 replay for the same market and delay: 74.6 shares for 50 USD, +16.5 USD (different mark), gone by 30 s.

The fills the tape rules assume were really in the book at that time. On the Barcelona market the tape upper bound
fills 82.7 shares at 5 s, while the book shows no order left at the OLD price. Those tape fills are at the new,
still-moving price. This supports the author's diagnostic that the soccer "after 5 s" money is mostly not orders
left behind.

### 1. Look-ahead

- UB uses the 10-minute level for side and limit. It is labelled a ceiling and is never used as a finding. Correct.
- R1 and R2 take part in events selected with a window that reaches 10 s into the future: an event exists only if a
  print 10c from the level appears within t0..t0+10. At d = 5 s a real-time program could not know that yet.
  Correction in `a2_sweep.py` (trade only if the 10c print was public by t0+5): R1 changes from 2.33 to 2.20 a week
  in soccer-top-ml and from 6.70 to 6.70 in soccer-other-ml. Only 6-17% of events see the 10c print after 5 s.
  Small, and in the conservative direction for a negative result.
- No outcome or closing price enters R1/R2 except as the P&L mark (V' = level 10 minutes later, else the resolution).
  That is allowed.

### 2. Execution

- Fills only against prints with stamps in [arrival, arrival+5], half of each print, at most the shown size, budget
  capped, taker delay added. Verified in code (`s3_events.sim`) and reproduced.
- The price did trade at that stamp, and in the one book cross-check it was really standing.
- Limitation, important for the "nowhere" direction: the tape only sees liquidity that someone took. A stale order
  that nobody hit, the cleanest case of the owner's hypothesis, is invisible here. The UB ceiling therefore does not
  bound what was available. The book sweep (`studies/gaps/exchange_sweep_books`, still running at audit time) is the
  needed complement.

### 3. Fees and accounting

The audit code computes the fee independently (listing `feeRate`, else category rates of NOTES.md, `rate*q*(1-q)`)
and matches to the cent. The sign and side mapping (buy outcome k at q = sell outcome 1-k at 1-q) were checked.
Today's rates are applied to September-November trades, as declared. Sports was already 0.05 before Nov 20. Weather
and mentions paid 0.04-0.05 before Nov 20, so today's 0.01 understates their historical fee, which only matters for a
positive result.

### 4. Statistics, variants, protocol

- Variants: 60 cells per family x 82 families = 4,920 cells plus 1 unplanned diagnostic, all disclosed. Since nothing
  passed, multiplicity does not change the verdict.
- The decision rule as coded (`s4_report.py` lines 162-169) matches protocol.md.
- Time split: 37 families have no (or one) early market (`a2_out.json`, `early_markets`). For them condition 2 is
  structurally unpassable. The report should have said "not testable" for them instead of counting them in "82
  families, none passed".
- Clustering: the author clusters by event slug and a 120-s window. The audit used event slug only and found the same
  conclusions. Every family's money after 5 s is dominated by 1-3 events (top cluster 23-100%), as reported.
- Protocol timing:
  - `protocol.md` was last written 13:23:54 UTC (Amendment 1 included). Its header says "Written 13:20-13:40 UTC", a
    range that ends after the file's last write.
  - PROGRESS says the frozen part was written at 13:19. The main download started at 13:18 (per the amendment).
  - The first outcome file, `events.jsonl.gz`, is from 13:25:52, after both, so no outcome statistic predates the
    protocol. The code test on 67 markets is disclosed.
  - `s4_report.py` (tables and decision) was last edited at 13:31:41, after the outcomes and the diagnostic (13:27). No
    deviation from the protocol was found in it, but the order of edits cannot be proven.
- Deviation already declared: Amendment 1 replaced the planned sample (top 150 by volume, fresh downloads) with
  whatever earlier studies had cached. The selection is therefore not "without choosing". Soccer comes from the
  cross-venue and score-lag studies, politics, geopolitics and elections from the news-jump study, tennis from the
  walkover studies.

### 5. Data and coverage

Independent recount: 4,714 markets = 1.06% of 443,580; 1.733B of 13.11B USD gamma volume = 13.2%. Both confirmed.

Coverage by group (sample share of the group's volume):
- economics 84%, politics 57%, mentions 52%, soccer-top-ml 41%;
- soccer overall 16.8%, tennis 11.3%, NBA 6.9%, NFL 6.2%, crypto 5.8%, esports 5.2%, CFB 4.3%, NHL 2.5%, MLB 2.3%,
  weather 1.7%.

The 46 families with at least 10 sample markets hold 79% of the exchange's volume, but most of them are covered at a
few percent.

Errors found:
- "150 matches" in soccer-top-ml is 150 markets of 124 matches; soccer-other-ml is 98 matches.
- "Miss Universe 2026" markets (tags world / awards / celebrities) are filed under geopolitics. In the audit's
  thin-book run they are geopolitics' largest cluster.
- "USD a week" divides sample totals by 12.86 weeks even where the sample's markets cover a few days. For example,
  150 BTC 5m markets are about 12.5 hours of trading. The weekly figures are therefore not weekly rates of the
  family. Scaled by volume share they are 2.4 to 53 times larger (table below).

Within-stamp order differs by cache. Some caches are oldest-first, the API order is newest-first, and the study's
re-sorting keeps the file order within a stamp. This only moves prints inside one 1-s stamp, and the audit's
direction-aware parser gets identical results.

### Mistakes that could hide slow money (the "nowhere" direction)

1. **The event definition excludes thin books by construction.** It requires at least 5 prints in the 300 s before
   the move and a 10c move within 10 s. Variant tried by the audit (not pre-registered, one variant): pre-level =
   last 3 prints within 1 h, everything else unchanged. Events rise from 979 to 6,974 (confirmed 580 to 3,875):
   - esports-cs2-ml 6 to 157 events, weather 67 to 614, tennis-ml 6 to 224;
   - after-5 s stale money in CS2 rises from 275 to 17,583 USD a week (sample).

   Even so, no family passes:

   | family | events | R1 5 s /wk | early / late total | 90% interval | clusters with fills | failed condition |
   |---|---|---|---|---|---|---|
   | weather-temperature | 614 | +3.76 | 21 / 28 | 5.9..96 | 41 | top cluster > 30%; total 48 USD in 90 days, 6 USD without the top 3 clusters |
   | geopolitics | 323 | +6.28 | 8 / 73 | 18..156 | 15 | top cluster (Miss Universe) > 30% |
   | crypto-hit | 255 | +26.3 | 0 / 338 | 4.5..760 | 14 | no early half; two events carry it all, without the top 3: 62 USD |
   | soccer-other-ml | 325 | +18.7 | -12 / 253 | -181..755 | 77 | one match carries more than the total |
   | esports-cs2-ml | 157 | +4.58 | -21 / 80 | -106..265 | 25 | without the top match it is negative |
   | BTC 5m, BTC/ETH 15m, daily crypto | 150-246 | -6.7 to -20.2 | - | - | - | negative |

2. **Margin, sign and side** are correct (reproduced). The 2c margin is not what kills the result: UB is a ceiling and
   the real-time rules fail on reverted events and concentration.
3. **Mirrored orders**: the tape has taker rows only (API fields checked), so there is no double counting. The three
   moneyline markets of one match are separate books. They are summed, but clustered by event.
4. **Time zone / block lag**: delays are stamp-to-stamp. The book cross-check puts the first print 3 s after the
   book's receive-time t0 (14:21:16.0 vs 14:21:19), consistent with NOTES.
5. **Narrowing rule**: families with fewer than 200 markets were merged into their parents (golf into sports-other).
   No family is missing from the 82, but 36 are near-empty.
6. **Missing categories**: the universe holds markets with volume of at least 500 USD only (443,580 of about 480K).
   The thinnest markets, where stale orders might stand longest, are absent.

### Mistakes that could fake slow money (the "found" direction)

None of the large "after 5 s" totals is a find:
- Soccer: book cross-check plus the author's diagnostic. Most tape fills after 5 s are at the moving price.
- BTC 5m: long shots that won. R1 is negative.
- One or two events carry every family.

The "left behind" split is definition-sensitive. The author's "2c under the median of the previous 5 s" gives 355
USD a week in soccer-top-ml. The audit's "2c under a price already printed for that side since t0" gives 6,819 USD a
week (45% of the after-5 s money). Neither is pre-registered, and neither isolates orders left at the old price; only
the book can.

## Scaled ceilings (from `audit/a2_out.json`, per week, family-wide by volume share)

| family | sample volume share | UB 5 s 50 USD, protocol: sample, family | UB, thin-book: family | R1 real-time, protocol / thin: family |
|---|---|---|---|---|
| crypto-updown-5m-btc | 1.9% | 12.3, 656 | 10,450 | -357 / -872 |
| crypto-updown-15m-btc | 2.6% | 6.9, 270 | 5,752 | -45 / -791 |
| soccer-other-ml | 16.9% | 20.4, 121 | 382 | +40 / +111 (fails halves) |
| weather-temperature | 1.7% | 1.6, 98 | 690 | +51 / +224 (fails concentration) |
| soccer-top-ml | 41.4% | 23.1, 56 | 186 | +5 / -9 |
| geopolitics | 32.2% | 18.0, 56 | 116 | -1 / +20 |

Scaling by volume is rough: gamma volume of up/down markets is in shares, and the cached markets are the larger ones.
The UB columns know the future and are not reachable.

## What remains

- Stale money that a slow program could take 5 s or more after the first print has not been shown in any family.
- The one confirmed physical case is real but rare: Villarreal market, 22 Nov, 75 shares for 50 USD standing 5-10 s
  after a goal, +16-22 USD. The tape and the book agree on it.
- For an account of about 200 EUR with 20-50 USD orders, the honest expected take from the measured families is
  0-10 USD a week. No rule tested is reliably positive.
- The families where slow money could still hide were not measured:
  - esports beyond about 70 CS2 moneylines;
  - MLB, NHL, MMA, cricket, international soccer;
  - all props, and lines outside soccer and tennis;
  - markets under 500 USD of volume;
  - stale orders that nobody took.

## To trade this live you would need

- A recording of the full L2 book (WebSocket, receive clock) across ALL markets, including thin esports, props and
  lines, so that untaken stale orders become visible. The book sweep study is the start.
- A pre-registered thin-book event definition with its own thresholds, and a sample with both halves in every family.
- The program's own measured reaction time from eu-west-1 (first public print to order accepted).
- A paper-trading log of first print, arrival and book state before any money.
- Then a micro-test of 5-20 USD orders only in a family that passes on the book data. At a 0.05 sports fee, a 2c edge
  at mid prices is about half eaten by the fee.

## Checked and clean

- Fee formula and rates.
- Side and sign mapping.
- Taker-only tape, no mirrored double counting.
- Caches equal the live API.
- Event, stale and UB/R1/R2 code equals the protocol text.
- Coverage numbers.
- Decision-rule code.
- Bootstrap by cluster.
- Reverted events are included in R1/R2.
- Every variant is disclosed.

## Audit variants run (all reported)

- a1: protocol replication on 3 families, plus the thin-book variant, real-time trigger and alternative "left behind".
- a2: 2 event definitions x (stale after 5 s, left behind, UB 5 s, R1 real-time 5 s), with the decision rule
  re-applied, on 82 families.
- a3: cluster detail for 5 families (`audit/a3_out.txt`).
- a4: 3 fresh API pages.
