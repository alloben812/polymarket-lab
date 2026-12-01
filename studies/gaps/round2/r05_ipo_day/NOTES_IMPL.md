# RND2-05 implementation notes (written before any deciding number was computed)

Executor: Sonnet agent, started 2026-12-01 00:11:58 UTC (`date -u`). The three frozen rule files are read-only and are not
edited: `round2/COMMON.md`, `round1/COMMON.md`, `round2/r05_ipo_day/protocol.md` (sha256 at start and at end are in results.md).
This file is copied to `NOTES_IMPL.frozen.md` at the moment the market list, winners and signal times below were written;
no trade row after either signal had been read at that moment (see "Order of reading").

## 1. What was looked at before this file was written (data about markets and the perp, not trade rows of the ladders)

- gamma `events?tag_slug=anthropic-ipo` (closed and open), 2 requests. This gave the ladders, their markets, token ids,
  `closedTime`, `outcomePrices` (winners), fee schedule, descriptions.
- Perp ANT-USD (instrument id 97, from `/v1/info/instruments`): 1-minute candles of 18-19 Nov (served, 1,391 candles
  with trades) and, for one minute (19 Nov 08:34), the public perp trades (served). Nothing else of the perp was read.
- No row of the Polymarket data API trade feed had been read. No archive hour had been downloaded.

## 2. The two ladders (primary, they decide)

Both ladders are bucket ladders (mutually exclusive buckets, neg-risk), category `ai` in the recorded-book archive,
taker fee rate 0.05 (gamma `feeSchedule.rate`), `secondsDelay` empty (no matching delay).

### Ladder C: closing market cap on IPO day
Event `anthropic-ipo-closing-market-cap-higher-strikes` (gamma event id 548858), 10 markets. It is the only closing
market cap ladder that carries the closedTime 23:07:43 named in the specification (markets `<$1.25T` and `$2.5-2.75T`).
Boundary rule (description): a value exactly on a boundary resolves to the higher bracket.
Winning bucket: `$1.25-$1.5T`, market id 2412745, condition id
`0x67644dafb1cb9f5dda7cc1b5666e93c1ca539da38cafb17b4ebca6493a04e25b`, Yes token wins (outcomePrices ["1","0"]).

| market id | bucket | result | gamma closedTime (UTC) |
|---|---|---|---|
| 2412744 | <$1.25T | No | 23:07:43.56 |
| 2412745 | $1.25-$1.5T | Yes (winner) | 00:44:13.54 (20 Nov) |
| 2412746 | $1.5-$1.75T | No | 23:12:44.89 |
| 2412747 | $1.75-$2.0T | No | 23:10:43.05 |
| 2412748 | $2.0-$2.25T | No | 23:09:46.06 |
| 2412749 | $2.25-$2.5T | No | 23:08:43.30 |
| 2412750 | $2.5-$2.75T | No | 23:07:43.56 |
| 2412751 | $2.75-$3.0T | No | 23:06:43.92 |
| 2412752 | $3.0T+ | No | 23:05:46.42 |
| 2412753 | No IPO by 31 Dec 2027 | No | 20:55:43.10 (before the window) |

### Ladder O: opening share price on IPO day
Event `anthropic-opening-share-price-on-ipo-day` (gamma event id 1384925), 8 markets, all with gamma closedTime
18:52:44 (18:52:44.83-.87). Boundary rule: exactly on a boundary resolves to the higher bucket, so a bucket is [low, high).
Winning bucket: `$110 to $120`, market id 7032230, condition id
`0x7a1fcc4001764956c775022cc99a2a3a3013f30052df4f281f1a7eee785b79c8`, Yes token wins.
Other buckets (all No): `<$70`, `$70-80`, `$80-90`, `$90-100`, `$100-110`, `$120+`, `No IPO by 31 Dec 2027`.

The full table (condition ids, token ids, results, closedTimes) is `data/r05_ipo_day/ladders.json` (git-ignored copy of gamma).

### Other closing market cap ladders of the same day (secondary, sensitivity only, never decide)
`anthropic-ipo-closing-market-cap-979` (winner 1.2-1.5T), `anthropic-ipo-closing-market-cap-119` (winner 600B+),
`anthropic-ipo-closing-market-cap-above` (threshold ladder, 16 markets; the winning side is Yes for 1.0T-1.25T and No
for 1.3T and above). They are different strike sets of the same quantity. The specification says "ladder" and gives the
closedTime of Ladder C, so Ladder C alone decides; the others appear in one sensitivity table with the same window and
price rule. This choice is made now and is not changed after seeing numbers.

## 3. The two signal times

- Signal (a): the closing print, 21:00:00 UTC (16:00:00 ET on 19 Nov 2026; New York is on standard time, UTC-5). The
  window of the specification starts at 21:00:30, which is signal + 30 s, consistent with the clarification that a
  30 s delay applies after each signal. Window (a): block-second timestamp in [21:00:30, 23:07:43] inclusive.
  The end is the closedTime named in the specification (23:07:43); the winner's own gamma closedTime is 00:44:13 (20 Nov)
  and appears only as a sensitivity.
- Signal (b): the first perp ANT-USD trade with price in the winning bucket [110, 120) on 19 Nov 2026 (UTC, from 00:00; the
  highest perp candle of 18 Nov was 99.5, so it is also the first print since the per-share rebase). From the perp's public
  trade list for the minute of the first candle that touched the bucket (08:34, candle high 111.2): the first trade in
  the bucket is **2026-11-19 08:34:50.320 UTC** (long, price 110.0). Candle-only alternative (end of the candle) 08:35:00;
  the exact trade time is used because the same documented public client serves it, and it does not look ahead.
  Window (b) starts at signal + 30 s = 08:35:20.32; the data API stamps whole seconds, so the first admitted second is
  **08:35:21** (a row stamped 08:35:20 may have happened before the cut). The end is the gamma closedTime of Ladder O,
  18:52:44 (inclusive), taken as the official opening.
  Share count: the perp is per share since the rebase of 17 Nov, so no share-count conversion enters (b). The 18,012,993,379
  fully diluted shares of the perp documentation are not used by any rule here; they are used only in one context
  line of results.md (implied cap from the perp price at the close, against the winning bucket).

## 4. Definitions (fixed now)

- Tape: Polymarket data API v2 `/v2/trades` (v1 is retired, HTTP 410), `event_id` filter, `taker_only=true` (default; each
  fill once, on its taker side), newest first by cursor, until the rows are older than the window start. Fields kept:
  second timestamp, side, outcome index, token id, price, size, condition id, transaction hash (only to group fills of
  one order). No wallet, name or profile field is stored anywhere.
- Purchase = a tape row with side BUY. A purchase of the winning bucket = BUY of the Yes token of the winning market.
  USD = size x price. A taker SELL of the No token is not a purchase of the bucket.
- Part (a): A = USD of purchases of the winning bucket of Ladder C at price <= 0.97 in window (a).
- Part (b): B = USD of purchases of the winning bucket of Ladder O at price <= 0.50 in window (b).
- Deciding number D = A + B (gross USD, no fee deducted; fee-adjusted figures are shown next to it as information).
- The displayed ask in the archive (specification (a)): reported as a second measure and as a consistency check, not
  added to A (adding stock to realised fills would double count the same dollars). Measures: the Yes-ask stock
  (sum of price x size of Yes ask levels <= 0.97, Yes asks of a No-token book = 1 - No bids) at 21:00:30 on the
  receive clock, its minimum/median/maximum over the window, and the sum of increases of ask size at levels <= 0.97
  (upper bound of what was shown). A tape purchase is "book-supported" when the replayed book showed a Yes ask <= the
  fill price within 3 s before the fill second plus the fill second (the tape is stamped with the block second, which
  lags the match). Variant D_supported = A restricted to supported fills + B (the book check is made only for part (a),
  because the specification names the archive only in (a); (b) is tape only). D_supported is reported, it does not decide
  unless it is the only way the number can be computed (it is not expected to be).
- Liveness (round 1 rule): the recorded book of the market is live at time t when some message (book, price_change,
  best_bid_ask) of the market was received in the 60 s up to t. Deciding numbers are reported with and without
  restricting fills to live moments.
- Losing purchases at 0.97 or more: among all purchases (BUY, both tokens, all markets of the ladder) in the window with
  price >= 0.97, the share by USD that bought a token that resolved to 0 (token value from gamma outcomePrices).
  Computed on the same windows as the winners: for part (a) in window (a) on Ladder C, for part (b) in window (b) on Ladder O;
  the kill test uses the two parts pooled; each part and the share by count are reported next to it. If there is no purchase at
  >= 0.97 the share is 0 and is flagged (denominator 0).
- Halves: window (a) and window (b) are each cut at the middle of their time span (a: 22:04:06, b: 13:44:02, UTC, to the second);
  D and the pooled loser share are shown for each half. Clusters: transaction hash (one order); top 1, 3, 10 orders'
  share of A, B and D. No bootstrap is run (one event; the protocol does not ask for one).

## 5. Verdict rule as applied (verdict order of round2/COMMON.md)

1. INCONCLUSIVE if a deciding number cannot be computed or a sample condition fails. Sample conditions (the protocol states
   none, so these are the data conditions I apply): the tape for each window is paged back until rows are older than the window start
   without a refused or truncated page; the perp history of 19 Nov is served (it is, so the halved thresholds of the clarification
   do not apply); the archive hours 21, 22 and 23 of 19 Nov are read for the book check of (a). A failure of the archive hours alone makes
   only the displayed-ask measure and D_supported "not computed" and is listed; it does not make D incomputable, because D is defined on the tape.
2. KILL if D < 500 USD, or the pooled loser share at >= 0.97 is above 3% (strictly above).
3. Otherwise CANDIDATE (round 1 definition: no kill fired and the sample holds). If 500 <= D < 2,000 the verdict is still CANDIDATE
   by that definition and the table flags "below the 2,000 pass line"; this is written now because the protocol leaves the band open.
   One event: a CANDIDATE is evidence, the next step is a live paper record at the next IPO (clarification).

## 6. Order of reading (look-ahead discipline)

1. This file with Sections 1-5 was written, then copied to `NOTES_IMPL.frozen.md`.
2. Only then the tape pages were requested. The tape is served newest first, so rows after the signals are the first rows to arrive;
   the market list, the winners and both signal times above were fixed before the first tape request.
3. Winners are known only from the resolution (hindsight) and every table says so.

## 7. Hosts and request discipline

- `gamma-api.polymarket.com`: robots.txt 404 (none). `data-api.polymarket.com`: robots.txt path answers 410 (v1 retired; no 403).
  `api.perpetuals.polymarket.com`: robots.txt 404 (none). `huggingface.co`: robots.txt `Allow: /`. These four are the hosts
  that round2/COMMON.md allows without a further check (Polymarket public read-only interfaces, the recorded-book archive on Hugging
  Face, whose dataset is CC BY-NC research use, as in round 1). Terms pages were not fetched because COMMON allows these without a
  further check; the dataset licence is the one already recorded in round1/COMMON.md.
- User-Agent `research-probe/1.0`, at least 2.2 s between requests to one host, one archive download at a time, 429 means pause 90 s,
  403 is final for the host. No logins, no keys.
- Archive hours: `v3.1/2026-11-19/{21,22,23}` files `<tag>.ai.parquet` and `<tag>.opening_state.parquet` only; each hour is deleted right after the rows of the
  winning market (and the whole Ladder C) are extracted. Raw files go to `data/r05_ipo_day/raw/` and are removed.

## 8. Run notes (added after the numbers were computed; sections 1-7 above are unchanged and equal NOTES_IMPL.frozen.md)

- Deviation 1 (declared scope widened, no definition changed): section 4 said the book check is made only for part (a). Because section 4 also promises
  the deciding numbers "with and without" the liveness restriction, the archive hours 08-18 of Ladder O were read as well and the book-support and liveness
  variants of B were computed (`code/analyze_book_O.py`). They are information; D is the tape number as defined.
- Deviation 2: none of the protocol's thresholds, windows or price caps was touched. The official opening turned out to be about 16:49 UTC (the winner Yes
  repriced from 0.5 to 0.99 within 40 s), earlier than the gamma closedTime 18:52:44 used as the window end; the end of window (b) stays 18:52:44 as registered,
  and B is the same for any end after 16:48:01 (reported in results.md).
- The tape files and extracted archive rows are in `data/r05_ipo_day/` (git-ignored); no wallet, name or profile field was stored.
