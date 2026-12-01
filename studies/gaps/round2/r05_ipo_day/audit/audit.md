# RND2-05. IPO day: independent audit

Auditor: Opus agent, started 2026-12-01 00:39:37 UTC (`date -u`). Own code in this folder (`audit_recompute.py`,
`audit_ltp_match.py`, `audit_depth_checkpoints.py`, output `audit_numbers.json`). None of the executor's functions was imported.
No request to any host was made by the audit. No executor file and no frozen file was edited.

## Verdict: WEAKENED

The reported verdict CANDIDATE follows from the frozen rules **under the reading the executor registered before reading any trade row**.
Every deciding number recomputes exactly. But one kill condition passes or fires depending on how its frozen text is read, and the
frozen text does not decide between the readings:

- Pooled over both windows (the executor's registered reading): losing share of purchases at >= 0.97 = **2.38%** by USD, no kill, CANDIDATE.
- Per part: part (b) alone is **15.4%** by USD (6.3% by count). With window (b) ended at the actual official opening (about 16:49 UTC,
  which is what the specification's words "до официального открытия" name), part (b) is **31.5%**. Read per part, the kill fires: KILL.

The pooled 2.38% holds only because part (a)'s denominator holds 472,781 USD of purchases made after the close, when the outcome was
already priced as known (best Yes ask 0.994 or more in the whole window). Those purchases cannot lose, so they dilute the share.
Add the other points below: D rests on part (b) alone, part (b)'s fills are not timed by the signal, and it is one event. CANDIDATE,
evidence only, is what the registered rules give. It is not a robust result.

## 1. Frozen files

`git diff cb84c0d` is empty for all three files, and the sha256 values match the committed versions and the executor's start and end hashes:

| File | sha256 (now = at cb84c0d) |
|---|---|
| `round2/COMMON.md` | 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 |
| `round1/COMMON.md` | 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 |
| `round2/r05_ipo_day/protocol.md` | dc01ced1e70219a8ddb5a0fb22248751882685fb9b672de1f37282aebb1015ad |

Pre-registration order checked from file times. `NOTES_IMPL.frozen.md` has mtime 00:19:00.58, sha256 c5f10f1c…19bfd. The tapes have
mtimes 00:19:40 (`tape_C`) and 00:19:54 (`tape_O`), and the archive extracts were written from 00:21. Sections 1-7 of `NOTES_IMPL.md`
are byte-identical to the frozen copy. So the pooled kill reading, the ladder choice and the window ends were written down before any
trade row was read. Gamma outcomes and the perp data were read before that, which is unavoidable and was disclosed.

## 2. What was recomputed, and whether it matched

All numbers below come from the raw files: gamma `ev_closed.json` for ladders, winners and closedTimes, the perp trade page and candles,
the tapes, and the extracted archive rows. None comes from the executor's `ladders.json` or `out/`.

| Quantity | Executor | Audit | Match |
|---|---|---|---|
| Winners | `$1.25-$1.5T` (C), `$110 to $120` (O) | same, from gamma outcomePrices | yes |
| Bucket boundary of O | [low, high) | description: "exactly $80.00 resolves to $80 to $90", so [low, high) | yes |
| Signal (b) | 08:34:50.320, price 110.0 | 08:34:50.320, 110.0; first trade strictly above 110 at 08:34:50.515; all candles before 08:34 have high <= 105.0 | yes |
| Window (b) start | 08:35:21 | 08:35:21 (signal + 30 s, rounded up to the tape second) | yes |
| A (Ladder C winner Yes BUY, p <= 0.97, 21:00:30-23:07:43) | 0.00 USD, 0 fills | 0.00, 0 fills; 3,068 winner Yes buys in window, 254,489.09 USD, lowest price 0.99595 | yes |
| Archive (a): displayed Yes ask <= 0.97 | none, min recorded best ask 0.995 | none; min best ask (price_change and best_bid_ask fields) 0.994; 0.994 at window start | yes (0.001 apart, method) |
| B (Ladder O winner Yes BUY, p <= 0.50, 08:35:21-18:52:44) | 4,300.45 USD, 128 fills, 128 orders | 4,300.45, 128 fills, 128 tx | yes |
| First and last B fill | 09:21:47, 16:48:01 | same; first fill 2,816.7 s (46.9 min) after the signal | yes |
| B in the 16:00 hour; from 16:27 | 3,686.01 (86%); 2,368.41 | 3,686.01 (85.7%); 2,368.41 | yes |
| D = A + B | 4,300.45 | 4,300.45 | yes |
| Halves (cuts 22:04:06, 13:44:02) | 222.12 / 4,078.33 | 222.12 / 4,078.33 | yes |
| Top 1/3/10 orders | 23.3 / 36.2 / 58.4% | 23.25 / 36.25 / 58.44% | yes |
| Loser purchases >= 0.97, part (a) | 5,862 fills, 472,781.49 USD, 0 losing | same | yes |
| Loser purchases >= 0.97, part (b) | 1,041 fills, 86,436.22 USD, 66 losing, 13,308.55 USD | same | yes |
| Pooled loser share | 2.38% USD, 0.96% count | 2.380% USD, 0.956% count | yes |
| Part (b) loser share | 15.40% USD, 6.34% count | 15.397% USD, 6.34% count | yes |
| B book-supported (information) | 3,610.13 USD (97 fills; replay, best ask <= fill price in [t-3 s, t+1 s]) | 4,218.18 USD (113 fills; same test on the recorded best-ask fields, not a replay) | same conclusion, > 2,000 |
| B live-only (message in the 60 s before) | 4,300.45 (128) | 4,300.45 (128) | yes |
| Tape vs archive, Ladder O winner market in window (b) | 802 vs 802 rows | 802 vs 802 (611 Yes-asset, 207 No-asset trade rows over hours 08-18) | yes |

Extra checks the executor did not run:

- **Each B fill matched to an archive trade.** 93 of 128 tape fills match an archive `last_trade_price` row of the winner market on price
  and size exactly. The other 35 match once the tape's average price is rounded to the tick (for example tape 0.48922 against archive 0.489,
  both 400.00 shares). So every B dollar is a recorded trade. The archive's venue time leads the tape second by 0.3 to 3.0 s (median 2.1 s),
  which confirms the executor's note that the tape lags the match.
- **Displayed depth, as round1/COMMON's fill rule asks.** In the audit's own replay of the winner Yes book, the displayed Yes ask stock at
  <= 0.50 at the window start is 457.86 USD (best ask 0.041). That is exactly the executor's figure, which validates both replays. Sampled
  every 30 min from 08:35:21, at times chosen without looking at the data: 128.84 to 853.40 USD until 14:35, then 1,557.71 (15:05),
  2,149.58 (15:35) and 1,905.56 (16:05). One sweep at 15:35:21 alone exceeds 2,000 USD. The checkpoint sum is 11,063.89 USD; it ignores
  the impact of a sweep, so it is indicative only. A depth-based reading therefore also clears the 2,000 line.
- **Tapes:** no duplicate rows, no condition id outside the ladder. Both tapes reach back past their window starts: C to 20:33:43, O to
  17 Nov 21:43:08.
- Economic Yes purchases booked as taker SELL of the winner's No token are excluded by the executor's definition: 0.00 USD in (a) and
  66.19 USD in (b) at implied Yes <= 0.50. They are immaterial.

## 3. Findings

1. **The kill test depends on a reading the frozen text leaves open (material, decides between CANDIDATE and KILL).**
   The specification says "Закрыть: < 500 USD, или доля проигравших покупок по ≥ 0,97 больше 3%". The clarification adds "Losers bought
   at 0.97 or more are measured on the same window as the winners". Neither says whether the share is pooled or taken per part.
   - The executor registered the pooled reading before reading any data (verified, section 1), so it is not a reading chosen after the fact.
   - Pooled: 2.38%. Per part (b): 15.40%. With (b) ended at the actual opening: 31.51% for (b) alone (16:48:59 end: 66 losing of 542
     purchases, 13,308.55 of 42,239.51 USD), and the pooled share is still 2.58%.
   - The pooled share is carried by part (a)'s post-close, outcome-known purchases. As an illustration only, not a registered variant:
     with window (a) restricted to its first 5 minutes, the pooled share would be 4.15%.
   - In effect, the pooled reading makes the 3% test unable to fire for any IPO day whose closing ladder settles quickly.
2. **Window (b) ends at the gamma closedTime 18:52:44, not at the official opening (no effect on B; small effect on the pooled kill share).**
   The specification lists 18:52:44 among its data, and the executor took it as the official opening before seeing any trade.
   - The tape shows the opening cross at about 16:49: the first winner Yes trade at 0.90 or more is at 16:49:01.
   - B is unchanged for any end after 16:48:01.
   - The pooled loser share moves from 2.38% to 2.58%, still under 3%.
   - The executor disclosed this in NOTES section 8 and results 3.3.
3. **D rests on one part, one hour and one event (size: all of D).**
   - A = 0, so D = B.
   - 85.7% of B falls in the 16:00 hour, 30-47 min before the opening cross. The first half of the windows gives 222.12 USD, which is under
     the 500 USD kill line.
   - The largest order is 1,000 USD (23.3% of B).
   - The signal does not time these purchases. It was a sub-second wick at 08:34:50 (candle 08:34: open 102.6, high 111.2, close 103.6),
     and the perp's next candle touching the bucket is 16:27.
   - B counts every dollar in a ten-hour window, which is what the specification's words allow. It does not show that following the signal
     gives an edge.
4. **The bucket is chosen with hindsight (inherent in the specification, disclosed).** "The winning bucket" is known only from resolution.
   The first perp print happened to land in the bucket that won. For most of the day the perp traded in `$100 to $110`, which lost. No
   ex-ante bucket rule was tested.
5. **Fill model (rule difference, no effect on the verdict).** round1/COMMON says fills count only against displayed depth, never the
   tape. D is tape taker dollars, as the specification's "доллары тейкеров" asks. Both depth-based readings stay above 2,000 USD: the
   executor's book-supported variant (3,610.13) and the audit's checkpoint sweep (section 2). So the divergence does not move the verdict.
6. **Perp trade page partly kept (no effect).**
   - results.md cites 117 trades in the 08:34 minute (the candle count) and 2 trade pages.
   - The kept file `perp_trades_0834_p1.json` holds 100 trades from 08:34:34.577 to 08:34:58.791. The 17 earliest trades of the minute
     were not kept, so the "first in-bucket print" is verified only within that span.
   - An earlier in-bucket print is unlikely: the candle opens at 102.6, and the kept trades climb 106 → 109.6 from 08:34:39. Even if one
     existed, it would move the window start by under a minute; the first B fill is at 09:21:47.
7. **Small number differences (no effect).**
   - Minimum best ask in window (a): 0.995 in results (recorded rows), 0.991 in the executor's own `book_numbers.json` (replay), 0.994 in
     the audit (best-ask fields).
   - Tape against archive in (a): 6,261 against 6,237 rows (executor), 6,222 Yes-asset trade rows (audit). The 24-39 row gap is untraced,
     as disclosed.
   - All of these are far from the 0.97 cap.
8. **Requests.** The executor's code uses User-Agent `research-probe/1.0`, at least 2.2 s spacing (2.5 s between archive files), a 90 s
   pause on 429 and a stop on 403. Raw archive hours are deleted (`raw/` is empty), and new files take 154 MB of the 1.5 GB cap.
   - All four hosts are on round2/COMMON's "allowed without a further check" list, and none of the never-requested hosts appears in the code.
   - Terms pages were not read. The executor took "without a further check" to exempt these hosts from the terms step. That is a plausible
     reading of COMMON, but COMMON's first bullet asks for the terms "where the site has them".
   - Request counts cannot be checked: no request log was kept.

## 4. Verdict order of round2/COMMON.md, applied by the audit

1. INCONCLUSIVE? The protocol states no sample condition beyond the perp history of 19 Nov, which is served (1,391 candles and the
   08:34 trade list), so the halved thresholds do not apply. Both tapes cover their windows, and A and B are computable. Not INCONCLUSIVE.
2. Kill: D = 4,300.45 >= 500, not fired. Loser share > 3%: **not fired pooled (2.38%, registered); fired per part ((b) 15.40%, or 31.51%
   with the window ended at the opening)**.
3. With the registered reading, CANDIDATE. The 2,000 USD pass line is met, by B alone.

The audit's verdict on the executor's verdict: **WEAKENED**. CANDIDATE follows from the registered reading. An equally literal per-part
reading gives KILL, and the number that saves CANDIDATE is diluted by purchases whose outcome was already known.

## 5. What is safe to say, and what is not

Safe to say:
- After the closing bell (21:00:30-23:07:43), no one bought the winning closing-cap bucket at 0.97 or less, and the recorded book never
  showed such an ask. The discount was gone before the bell.
- On 19 Nov, 4,300.45 USD of the winning opening-price bucket changed hands at 0.50 or less after 08:35:21. All of it is recorded in the
  archive. At non-look-ahead checkpoints the book displayed up to about 2,150 USD of such asks at once, mostly from 15:00 to 16:40, before
  the 16:49 opening cross.
- Taken alone, the opening-price ladder had a large share of confident losers: 15.4% by USD of purchases at 0.97 or more went to the
  winner's No token.

Not safe to say:
- That the perp's first print is a signal that captures these dollars. Nothing was bought for 47 min after it, and 86% came 7-8 h later.
- That the kill condition clearly passed. It passes only pooled.
- That a follower could have picked the winning bucket without hindsight.
- Anything beyond one event. The next step, as the clarification names it, is a live paper record at the next IPO. It should be read
  per part, with the window ending at the actual opening cross.
