# RND2-05. IPO day: results

Executor: Sonnet agent. Started 2026-12-01 00:11:58 UTC, finished 2026-12-01 (times from `date -u` are in the hash block at the end).
Rules: `round2/COMMON.md`, `round1/COMMON.md`, `round2/r05_ipo_day/protocol.md` (frozen, not edited). Implementation decisions:
`NOTES_IMPL.md` (copy written before any trade row after a signal was read: `NOTES_IMPL.frozen.md`). Code: `code/`. Small tables: `out/`.

## 1. Verdict

**CANDIDATE** under the decision rule as pre-registered in `NOTES_IMPL.md` section 5 (one event, so this is evidence, not a verdict;
the next step named by the clarification is a live paper record at the next IPO). The verdict is fragile in three ways, stated first so
nobody reads the word without them:

1. Part (a), the closing market cap ladder, found **nothing**: 0.00 USD of winning-bucket purchases at 0.97 or less after 21:00:30,
   and no displayed ask at 0.97 or less in the archive at any moment of the window. The whole deciding number comes from part (b).
2. Part (b) is 4,300.45 USD because the specification's signal is the first perp print in the bucket, which was a one-minute wick at
   08:34:50 UTC; the window then runs about ten hours. All 128 fills are 30 minutes or more after the signal; 86% of the dollars are in
   the 16:00 hour, when the perp came back up to the bucket (its next in-bucket print after the wick is at 16:27). The first signal does not time those purchases.
3. The loser share passes only because the pooled denominator (the registered test) contains 472,781 USD of post-close purchases whose
   outcome was already known. In part (b) alone the share of losing purchases at 0.97 or more is **15.4% by USD (6.3% by count)**. Read per
   part, the kill condition would fire. The registered, pooled reading was written before any number and is the one applied.

| Condition (rule file) | Value | Result |
|---|---|---|
| Sample / data conditions (NOTES section 5): tape paged back past both window starts; perp history of 19 Nov served; archive hours 21-23 (a) and 08-18 (b) read | all met (tape C 10 pages, tape O 3 pages, no refused page; perp candles and trades served; 14 archive hours extracted) | holds |
| Deciding number D = A + B >= 2,000 USD, available after 30 s from each signal | A = 0.00, B = 4,300.45, **D = 4,300.45 USD** | pass line met |
| Kill: D < 500 USD | 4,300.45 | not fired |
| Kill: share of losing purchases at >= 0.97 above 3% (pooled over both windows, by USD) | 13,308.55 / 559,217.71 = **2.38%** (by count 66 / 6,903 = 0.96%) | not fired |
| Clarification: perp history served, so the halved thresholds do not apply | served (1,391 one-minute candles of 18-19 Nov, public trades) | n/a |
| Verdict order of round2/COMMON.md | no INCONCLUSIVE condition; no kill fired | CANDIDATE |

Variants of D (information, they do not decide): book-supported fills only 3,610.13 USD (97 of 128 fills); fills at live book moments only 4,300.45 USD
(128 of 128); both 3,610.13. All are above 2,000. Net of the taker fee (0.05 x p x (1 - p) per share) the part (b) purchases would have made
54,910.33 USD if held to resolution (gross 55,058.72, fees 148.39), with hindsight of the winner and of the resolution; the winner is not knowable at the signal.

Window facts: (a) signal 21:00:00 UTC (16:00 ET), window 21:00:30 to 23:07:43 UTC, Ladder C `$1.25-$1.5T` (Yes won). (b) signal 08:34:50.320 UTC (first perp trade in
[110, 120), price 110.0), window 08:35:21 to 18:52:44 UTC, Ladder O `$110 to $120` (Yes won).

## 2. Sample

| Item | Count |
|---|---|
| Events (IPO days) | 1 (19 Nov 2026); calendar days 1 |
| Ladders deciding | 2: closing market cap `higher-strikes` (10 markets) and opening share price (8 markets) = 18 markets, 18 market-days |
| Ladders in the sensitivity only | 3 (979: 7 markets, 119: 7, `above`: 16) |
| Tape rows read | Ladder C 10,000 (20:33:43 to 00:43:34 UTC); Ladder O 3,000 (17 Nov 21:43 to 19 Nov 18:30); sensitivity ladders 3 x 1,000; all taker rows, no duplicate rows |
| Fills in the deciding sets | A 0; B 128 (128 distinct orders) |
| Perp | ANT-USD instrument 97; 1,391 candles with trades from 18 Nov 00:00 to 20 Nov 00:00 UTC; 117 public trades of the 08:34 minute |
| Archive hours read | 19 Nov 21, 22, 23 (Ladder C) and 08 to 18 (Ladder O), file `ai` and `opening_state` of each; rows of the ladder markets extracted; raw files deleted |
| Not processed | archive hours 00-07 and 19-20 of 19 Nov (not needed by any window); the archive was not used for the sensitivity ladders |

Halves (chronological: each window cut at its middle second; a at 22:04:06, b at 13:44:02 UTC), `out/t_halves.csv`:

| Half | A (USD) | B (USD) | D (USD) | pooled loser share (USD) | loser denominator (USD) |
|---|---|---|---|---|---|
| first | 0.00 | 222.12 | 222.12 | 0.0% | 481,539.58 |
| second | 0.00 | 4,078.33 | 4,078.33 | 17.1% | 77,678.12 |

The first half alone is below the 500 USD kill line; the second half carries 94.8% of D and all of the loser share above 3%.
Clusters (cluster = order, transaction hash; `out/t_clusters.csv`): B has 128 orders; the top 1, 3, 10 orders carry 23.3%, 36.2%, 58.4% of B (and of D).
The largest order is 1,000.00 USD at 0.485 at 16:37:47. A has no orders. No bootstrap interval is given (one event; the protocol asks for none).

## 3. Tables

### 3.1 Part (a): winning bucket of the closing market cap ladder (tape, window 21:00:30 to 23:07:43)

Purchases of the Yes token of `$1.25-$1.5T` by price band (`out/t_price_bands_winner_buys.csv`):

| Price band | Fills | USD |
|---|---|---|
| below 0.97 | 0 | 0.00 |
| [0.97, 0.99) | 0 | 0.00 |
| [0.99, 1.00] | 3,068 | 254,489.09 |

Lowest price paid for the winner Yes in the window: 0.996 (3,068 fills). The 0-1 s, 1-5 s, 5-30 s, 30-60 s, 60-300 s, 300-1,800 s and later buckets after 21:00:00 hold
0 fills at 0.97 or less (`out/t_since_signal.csv`), so a zero-delay follower would also have found nothing. The convergence happened before the close print
(`out/t_winner_yes_price_before_after_close.csv`, purchases of the winner Yes by 5-minute bin, UTC):

| Bin start | Fills | USD | Lowest price | Highest price |
|---|---|---|---|---|
| 20:30 | 9 | 1,320.95 | 0.536 | 0.597 |
| 20:35 | 6 | 895.57 | 0.563 | 0.619 |
| 20:40 | 17 | 1,172.03 | 0.358 | 0.625 |
| 20:45 | 30 | 22,866.24 | 0.639 | 0.946 |
| 20:50 | 22 | 9,004.57 | 0.906 | 0.956 |
| 20:55 | 40 | 55,096.69 | 0.953 | 0.990 |
| 21:00 | 53 | 223,270.41 | 0.990 | 0.999 |
| 21:05 | 3,037 | 75,286.50 | 0.998 | 0.999 |

The rows before 21:00:30 are outside the rule and appear only to show where the discount went: it was gone before the signal.

### 3.2 Part (a): displayed asks in the archive (recorded book, receive clock; `out/book_numbers.json`)

| Measure | Value |
|---|---|
| Yes ask stock at 0.97 or less at 21:00:30 (sum of price x size) | 0 USD (best ask 0.997) |
| Seconds of the window (7,634 s) with any displayed Yes ask at 0.97 or less | 0 |
| Maximum stock at 0.97 or less in the window; sum of increases of such ask size | 0 USD; 0 USD |
| Replayed book states in the window / with an ask at 0.97 or less | 13,900 / 0 |
| Recorded `best_ask` rows in the window / with best ask at 0.97 or less / lowest | 6,280 / 0 / 0.995 |
| Replay check: replayed best bid and ask against recorded `best_bid_ask` rows at random rows | 609 of 609 equal |
| Liveness: messages of the market in the window; longest gap between messages | 20,627 (three hours); 56.4 s (no gap over 60 s) |

The tape and the archive agree: 6,261 tape rows against 6,237 archive `last_trade_price` rows for the winner market in the window (345,740 against 345,207 USD).
With A = 0 there is no fill to test for book support or liveness, so D_supported and D_live differ from D only through B.

### 3.3 Part (b): winning bucket of the opening price ladder (tape, window 08:35:21 to 18:52:44, price 0.50 or less)

By hour (`out/t_part_b_by_hour.csv`; support = a displayed Yes ask at or below the fill price within 3 s before the fill second; live = a message of the market in the 60 s before):

| Hour (UTC) | Fills | USD | USD book-supported | USD live | Max displayed Yes ask stock at 0.50 or less (USD) | Lowest best Yes ask seen |
|---|---|---|---|---|---|---|
| 08 | 0 | 0.00 | 0.00 | 0.00 | 732.86 | 0.035 |
| 09 | 3 | 74.56 | 74.56 | 74.56 | 873.81 | 0.031 |
| 10 | 6 | 28.41 | 24.88 | 28.41 | 869.94 | 0.070 |
| 11 | 1 | 61.74 | 61.74 | 61.74 | 506.87 | 0.057 |
| 12 | 7 | 57.40 | 45.72 | 57.40 | 597.41 | 0.058 |
| 13 | 0 | 0.00 | 0.00 | 0.00 | 860.68 | 0.164 |
| 14 | 9 | 61.08 | 54.91 | 61.08 | 1,367.90 | 0.008 |
| 15 | 27 | 331.24 | 306.77 | 331.24 | 3,071.58 | 0.001 |
| 16 | 75 | 3,686.01 | 3,041.54 | 3,686.01 | 3,705.71 | 0.015 |
| 17 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.997 |
| 18 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | none (no ask) |
| Total | 128 | 4,300.45 | 3,610.13 | 4,300.45 | | |

The first fill is at 09:21:47 (0.043, 69.63 USD), the last at 16:48:01 (0.498, 21.66 USD). Fills from 16:22 carry 2,949.11 USD (69%); fills from 16:27, the perp's next in-bucket
print after the wick, carry 2,368.41 USD (55%, 24 fills); the 16:00 hour carries 3,686.01 USD (86%). The archive stock at 0.50 or less at the window start was 457.86 USD (best ask 0.041).
Tape and archive agree for the winner market: 802 tape rows against 802 archive `last_trade_price` rows (69,246 against 69,241 USD).

Price path of the winner Yes around the opening (tape): about 0.5 at 16:44, 0.72 at 16:48:37, 0.905 at 16:49:01, 0.978 at 16:49:07 (10,560.89 USD in one fill), 0.99 or more from 16:49:56,
last trade 17:45:46 at 0.996. The ladder resolved only at 18:52:44 (gamma closedTime), and the archive `market_resolved` row of the winner is received at 18:53:12. The official opening therefore
fell at about 16:49 UTC, not at 18:52:44. The last fill at 0.50 or less is at 16:48:01, so the end of the window does not change B: any end between 16:48:02 and 18:52:44 gives 4,300.45 USD.
The perp candle of 16:49 (high 118.9, 455 trades) matches that moment.

Purchases by price band, winner Yes, in window (b) (`out/t_price_bands_winner_buys.csv`): below 0.50: 128 fills, 4,300.45 USD; 0.50-0.80: 30, 10,566.43; 0.80-0.90: 6, 2,292.33;
0.90-0.95: 1, 838.40; 0.95-0.97: 1, 568.83; 0.97-0.99: 25, 12,740.42; 0.99 or more: 306, 8,598.42.

### 3.4 Losing purchases at 0.97 or more (all markets of the ladder, both tokens, BUY rows, same windows; `out/t_buys_by_market.csv`)

| Part | Purchases at >= 0.97: fills | USD | Of which a token that resolved 0: fills | USD | Share by USD | Share by count |
|---|---|---|---|---|---|---|
| (a) Ladder C | 5,862 | 472,781.49 | 0 | 0.00 | 0.00% | 0.00% |
| (b) Ladder O | 1,041 | 86,436.22 | 66 | 13,308.55 | 15.40% | 6.34% |
| Pooled (the registered test) | 6,903 | 559,217.71 | 66 | 13,308.55 | **2.38%** | 0.96% |

All 66 losing fills in (b) are purchases of the No token of the winning bucket `$110 to $120` at 0.97 or more (13,308.55 USD): before the opening, traders paid 0.97 or more for "No" on the bucket that won.
Nothing at 0.97 or more lost in (a) because by 21:00 the outcome was priced as known.

### 3.5 Time since signal (the first 30 s are outside the rule; `out/t_since_signal.csv`)

Winner purchases at the part's price cap, from the signal: (a) 0 fills in every bucket from 0 s to beyond 1,800 s; (b) 0 fills before 1,800 s, all 128 fills (4,300.45 USD) after 1,800 s.
The trap about wallets with a 1 s matching delay does not arise: gamma `secondsDelay` is empty for both ladders and there is no fast race to lose.

### 3.6 Other closing market cap ladders, same window and price rule (sensitivity declared in NOTES, never decides; `out/t_sensitivity_other_cap_ladders.csv`)

| Ladder | Winning-side purchases in window: fills | USD | Fills at 0.97 or less | USD at 0.97 or less | Lowest price paid |
|---|---|---|---|---|---|
| `higher-strikes` (primary; winner 1.25-1.5T) | 5,862 | 472,781.49 | 0 | 0.00 | 0.993 |
| `979` (winner 1.2-1.5T) | 239 | 25,112.97 | 0 | 0.00 | 0.996 |
| `119` (winner 600B+) | 0 | 0.00 | 0 | 0.00 | none |
| `above` (threshold ladder, winning side per market) | 17 | 16,381.09 | 0 | 0.00 | 0.996 |

Ending window (a) at the winner's own gamma closedTime (00:44:13 on 20 Nov) instead of 23:07:43 also gives A = 0.00 USD. A is zero under every reading tried.

### 3.7 Context lines (not rules)

- The share-count trap is visible in the data. The perp price at the close was about 96.96 to 97.0 (candle of 21:00: open 97.005, close 96.957). Times the 18,012,993,379 fully diluted shares of the perp documentation that is about
  1.746T to 1.747T, which is the bucket `$1.5-$1.75T`; that bucket lost, and `$1.25-$1.5T` won. If the exchange closing price was near the perp price, the share count behind the winning bucket is between about 12.9 and 15.5 billion
  (1.25T / 96.96 and 1.5T / 96.96). This is an inference from two public numbers, not a reading of the exchange page.
- A follower that took the perp's share count to choose the bucket would have chosen the loser; the winning bucket in this table is known only from the resolution (hindsight, as in every table here).
- The last Ladder O tape row (any bucket) at or before 18:52:44 is at 18:30:16; there is no row between 18:30:16 and the window end.

## 4. What would make this untrustworthy

Checks done:
- Complete tape: pages were requested newest first with the opaque cursor until the oldest row was before the window start (a: oldest row 20:33:43, 20:59:00 needed; b: oldest row 17 Nov 21:43, 08:34:00 needed); no row duplicates; timestamps non-increasing.
  Tape against archive: 6,261 vs 6,237 rows (a, winner market) and 802 vs 802 (b); the 24-row difference in (a) (0.4%) was not traced; block time against match time at the window edges is a plausible cause, not verified.
- Book replay validated: 609 of 609 random `best_bid_ask` rows reproduced on the receive clock (part a hours).
- Boundary reading: the bucket is [low, high) from the market descriptions; the first in-bucket perp trade is at exactly 110.0 on the boundary, so it counts as in the `$110 to $120` bucket under the description's rule (a value exactly on a boundary goes to the higher bucket).
- Wallet fields were never stored; the tape files keep only second, side, outcome, token, condition, price, size and transaction hash. No wallet address, name or home path is in any file of this folder.

Weak points:
- One event. A single day, one winner per ladder; a CANDIDATE here cannot be a verdict.
- The loser-share test is read pooled over both windows (registered before computing). Per part, part (b) is 15.4% by USD and 6.3% by count; per part the kill would have fired. The pooled number is helped by 472,781 USD of known-outcome buys after the close.
- D = B only, and B is the product of the specification's "first print" signal being a transient wick (candle 08:34: open 102.6, high 111.2, close 103.6; 5 in-bucket trades in the last 10 s of the minute). Fills at or below 0.50 are not
  caused by the signal: all are 47 min to 8 h after it, and 55% of the dollars come after 16:27, the perp's next in-bucket print. A later, persistent signal would have been a different rule; none was tested (the protocol allows no variants).
- Tape time is the block second of settlement, which lags the match by seconds; the archive receive clock is matching time. The 30 s cut is therefore about right to within a few seconds, which is immaterial here (nothing sits near either window start).
- "Official opening" and "closedTime": the window ends are the gamma closedTimes named in the specification. The winner's own closedTimes differ (a: 00:44:13 on 20 Nov; b: the actual opening was about 16:49). Neither changes A or B (see 3.3, 3.6).
- Hindsight: the winning bucket, and "no discount in the winner" for (a), are read from the resolution. Part (b)'s purchases at 0.004 to 0.50 are the cheap tail of a bucket that won; the same rule applied to every bucket would have bought many losers. No ex-ante selection rule was tested.
- The perp's candles list only minutes with trades; the first in-bucket print time (08:34:50.320) comes from the public perp trade list, which was served for that minute; history before 18 Nov was not read (the 18 Nov maximum was 99.5, so 08:34:50 is also the first print since the 17 Nov rebase).
- Fees are today's schedule from gamma (0.05); fee-net profit is hindsight and ignores size limits against the displayed depth beyond the fill-by-fill support check.

## 5. Hosts

| Host | robots.txt / terms | Requests | 403 / 429 |
|---|---|---|---|
| `gamma-api.polymarket.com` | robots.txt: 404 (none). Allowed by round2/COMMON.md (Polymarket public read-only interface); terms page not fetched | 3 (robots, 2 event listings) | none |
| `data-api.polymarket.com` | robots.txt path: 410 (v1 retired, v2 is the documented route). Allowed by COMMON; terms not fetched | 17 (robots, 16 trade pages: 10 + 3 + 1 + 1 + 1) | none |
| `api.perpetuals.polymarket.com` | robots.txt: 404 (none). Allowed by COMMON (the documented public perps client); terms not fetched | 6 (robots, instruments, 2 candle pages, 2 trade pages) | none |
| `huggingface.co` (recorded-book dataset, CC BY-NC, research use) | robots.txt: `Allow: /`. Allowed by COMMON | 31 (robots GET and HEAD, one tree listing, 28 file downloads: 14 hours x `ai` and `opening_state`; downloads redirect to the host's own file storage) | none |

User-Agent `research-probe/1.0`, at least 2.2 s between requests to one host, one download in flight. No host of the never-requested list was touched. No login, key, or account.
Peak new files under `data/r05_ipo_day/`: about 160 MB (tapes and extracted rows; raw archive hours deleted right after extraction, the `raw/` folder is empty).

## 6. Ideas, not tested

- A persistent-signal version of (b): enter only after the perp has held inside the bucket for several minutes (the perp's candles are inside [110, 120) from 16:27 to 16:56, with dips). The first-print rule bought 86% of its dollars in the same hour anyway.
- A bucket-selection rule that needs no hindsight: take the closing print and the share count from the exchange page, and compare with the ladder's price. In this event the discount had already closed by 20:55, five minutes before the bell.
- For the next IPO: record the ladder books and the perp trades live from three hours before the open, so the first minutes of the opening cross (about 16:48-16:49 here, where the winner Yes went from 0.5 to 0.99 in 40 seconds) can be measured at order-book depth instead of from the tape.
- Share count as the actual edge: the spread between the perp's fully diluted cap and the exchange-page cap decided which bucket was right; a pre-close check of the two counts is a data question for the S-1 filings, not a book question.
- Part (b) for the buckets the opening ended in, using the pre-open indication of the exchange when it is published, instead of the perp.

## 7. Hashes of the frozen files (sha256, times from `date -u`)

| File | Start, Tue 2026-12-01 00:11:58 UTC | End, Tue 2026-12-01 00:32:06 UTC |
|---|---|---|
| `round2/COMMON.md` | 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 | 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 |
| `round2/r05_ipo_day/protocol.md` | dc01ced1e70219a8ddb5a0fb22248751882685fb9b672de1f37282aebb1015ad | dc01ced1e70219a8ddb5a0fb22248751882685fb9b672de1f37282aebb1015ad |
| `round1/COMMON.md` (read, applies through round 2) | 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 | 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 |
| `NOTES_IMPL.frozen.md` (written 00:19:00 UTC) | c5f10f1cdd17ab535fc3a0e6065c4070898950c7274193518075b203e6119bfd | same (sections 1-7 of `NOTES_IMPL.md` are byte-identical to it) |

Wall clock used: about 20 minutes of the 120 minute budget.
