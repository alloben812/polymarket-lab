# R3-01 (R08 + RND1-14). Late resting bid on the leading side of BTC 5-minute markets, on recorded books

DRAFT, written 2026-12-01 ~01:10 UTC (`date -u`) before any book row of the sample was read. It becomes frozen only when the coordinator commits it as `protocol.md`. Common rules: `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` through it, except where noted here: fills come from the tape with a queue (round 1 "fills only against displayed depth" does not apply to resting orders). Registry ids `R08-late-resting-bid-btc5m` and `RND1-14` in `catalog/pool.json`.

## Question
What does a newcomer's resting bid on the leading outcome of a BTC 5-minute up/down market collect, net of losing fills, at 0.990 / 0.991 / 0.995 / 0.999, placed 30 s or 10 s before the window ends or 2 s after it, when it fills only from tape trades after the displayed queue ahead of it at that price has traded?

## What is already known
- Tapes, whole market (`studies/wallets/crypto/README.md`, "Population check", `late_pool.py`, 5,388 tapes 21-26 Nov): resting buyers at >= 0.99 on BTC 5m earned +0.525 / +0.450 c/share in the last 30 s (tune / report halves; 1 losing market in 1,619 with fills) and +0.324 / +0.432 c/share after the end (0 in 1,343). The same bid with 60-120 s left: -0.81 c/share, 7 losing markets. Markets resolve on chain 17-21 s after the end. This is the average over everybody filled, with their queue place; the tape cannot show a newcomer's place.
- Pool size disagrees by 20x: 2.4-3.0K USD a day (last 30 s) plus 1.1-1.2K (after the end) in the README, against about 150 USD a day for all bidders in `catalog/raw/x3_time_gap.md` item 4 (50 sells, VWAP 0.9966, none below 0.99). Recorded in `catalog/pool.json`, R08 `files_disagree`.
- The decided side is not sold below 1 (`docs/strategy-pool.md`, "Итоги проверок раунда 1/2"): RND1-04 KILL, 95.1% of 863 decided events without asks, median ask 0.999; RND1-05M KILL, book pinned at 0.001/0.999 in 98.6% of 12,178 minutes; RND2-03 KILL, nothing at <= 0.985 in 167 of 171 windows.
- `studies/gaps/leads_archive_replay/lead1/results.md` and `audit.md` (ARCHIVE-FAIL, BTC 5m taker in the last minute, 432 hours): replay match 0.99988 with the venue-timestamp replay (NOTES_IMPL item 8); receive lag p50 8 ms, recorder stalls up to 97 s; August books often frozen (0 trades within 10 s at 9 of 9 cheap fills checked); at 0.90-0.98 -17.24 USD on 54 tickets with 4 losses, each a real reversal against a live book; losing decisions filled 4 of 4, winning ones 70.7% (adverse selection).

## Data
- Market list and outcomes: `data/leads_archive_replay/lead1/markets.jsonl` (gamma, all 30,155 windows of 2026-08-18..11-30; slug `btc-updown-5m-<t0>`, endDate, orderMinSize, outcomePrices). Outcomes are read only after all orders and fills of the sample are computed. `eventMetadata.priceToBeat/finalPrice` are never inputs of the rule.
- Binance 1 s closes: `data/leads_archive_replay/lead1/btc1s.npz` (2026-08-17..11-29) and `btc1s_1130.npz`, built from `data/binance_1s` by `binance_cache.py`; read through `pmlab/px.py` semantics.
- Books and trades: nothing usable is on disk (lead1 deleted its extracts; `ext/` holds only gamma metadata, `dec/` lead1 decisions). Fetch with `studies/gaps/leads_archive_replay/lead1/fetch_hour.sh` (opening_state plus every `<tag>.crypto.*parquet` incl. `crypto.bitcoin`), extract with its `extract.py` (keep `last_trade_price` rows with `side`, `size`), delete each raw hour after extraction. Output under `data/r3_01_btc5m_late_bid/`.
- Sample: the 2,520 tags of `lead1/hours.py`, `ordered_tags()` (sha1 of the tag). The first 433 are lead1's and are skipped; the sample is ranks 434-473 (40 hours, 480 windows), written into NOTES_IMPL.md before the first download. At most 40 archive hours (all files of one hour count as one) per executor run; an hour missing or failing is listed, not replaced.

## Rule (per window; t0 from the slug, t1 = t0 + 300 s; all times on the archive receive clock, `timestamp + recv_lag_ms`, assumed equal to Binance time as in lead1)
- Order times T: (a) t1 - 30.000 s, (b) t1 - 10.000 s, (c) t1 + 2.000 s. Each (T, price, size) is a separate cell with its own account; 3 x 4 x 2 = 24 cells.
- Information at T: Binance second s* = floor(T - 1.15) (close of the 1 s kline opening at s*, delivered 1.15 s after s*, as lead1). Book state at T = lead1 venue-timestamp replay of all rows received at or before T.
- Leading side at T: K = mean of closes of seconds (t0 - 60, t0] (`px.twap(t0, 60)`). E = expected settlement average at s*: `fair.py` mean (S below t1 - 60; (e/60) x mean_between(t1 - 60, s*) + (r/60) x S inside the last 60 s; `px.twap(t1, 60)` once s* >= t1). G = (E - K) / K x 10,000 bp; z = `fair.gap_in_sigmas(px, s*, t0)` (sigma_mult 1.3; returns +-8 after t1). Up leads if G >= +5.0 bp and z >= +3.0; Down leads if G <= -5.0 bp and z <= -3.0; else the window is a close call and nothing is placed. A NaN input is a close call.
- Placement checks at T, in this order; the first that fails names the window's status: (1) market rows exist in the hour; (2) `market_resolved` not received by T; (3) liveness: the stored token has a `price_change` or `book` row received in [T - 10 s, T] and a `last_trade_price` row in [T - 60 s, T]; (4) leading side defined; (5) tick: 0.991 / 0.995 / 0.999 are placed only if the tick is proven 0.001 by rows received by T (a tick-size-change row to 0.001, or any price level or trade of this market in the hour not a multiple of 0.01); gamma `tick` is not used; (6) no cross: an Up bid at p is not placed if the Up best ask <= p; a Down bid at p (= Up ask at 1 - p, the archive stores Up) is not placed if the Up best bid >= 1 - p; no taker substitute; (7) capital (below).
- Order: shares = floor(100 x USD / p) / 100 with USD in {50, 200}; buy order resting at p, maker fee 0 (gamma `takerOnly`).
- Queue: Q = displayed size (shares) at our price on our side in the book at T; we join behind it. Cancels and size decreases ahead of us never move us forward (main).
- Fills, from `last_trade_price` rows of the stored token received strictly after T, in receive order (ties: venue timestamp, then row_ordinal), counting only trades whose taker hit our side (Up bid: taker sold Up; Down bid: taker bought Up). The meaning of `side` is taken from the archive notes and checked on the first hour before computing: >= 95% of trades so marked must sit at the replayed best bid (resp. ask). At our price: the trade first reduces Q, the remainder fills us. Through our price (Up trade < p, resp. > 1 - p): Q = 0 and the whole trade size fills us. Fill = min(remainder, our unfilled shares).
- Cancellation: at full fill, or at the receive time of `market_resolved`, or at t1 + 120 s if no such row arrives (status counted). No cancel on Binance moves in the main rule.
- Result of a filled share: 1 - p if the bought side wins by gamma `outcomePrices`, -p if it loses. A losing 200 USD order at 0.990 costs 200 USD (202.02 shares) against +2.02 USD for a win: one loss = 99 wins; break-even losing share of filled shares = 1 - p (1.0% at 0.990, 0.1% at 0.999).
- Capital (200 USD account per cell, windows in time order): committed = notional of resting orders + cost of filled, unredeemed shares. An order is placed only if 200 - committed >= its notional. The unfilled part returns at cancellation; filled shares are paid at `market_resolved` receive time + 60 s (redeem allowance; observed median 34 s after the end), or t1 + 600 s if no resolved row.

## Deciding numbers (per cell; pooled over windows; one order per window per cell)
- D1: net USD a day = sum of fill results / (processed hours / 24), only orders placed under check (3).
- D2: filled markets, losing filled markets, losing shares / filled shares.
- D3: reach = placed orders with any fill / placed orders; filled shares / ordered shares.

## Kill conditions (applied only when no INCONCLUSIVE condition holds; that order decides)
A cell is killed if D1 < 1.00 USD a day (about 30 USD a month, as RND2-03), or its total result <= 0, or, for a (c) cell, any losing filled market (after the end the label must not miss). KILL if all 24 cells are killed.

## INCONCLUSIVE conditions (rank above every kill condition)
Fewer than 30 processed hours; fewer than 300 windows passing checks (1)-(4) at T = (b); replay match (replayed best bid/ask against the last `best_bid_ask` row at T) below 97%; the `side` check below 95%; fewer than 30 placed orders in every 0.990 cell.

## Also reported
Status counts per check; queue ahead Q at 0.990 vs 0.991 (shares and USD, median, p90; the RND1-14 question); share of T where the leader's best ask is 0.999 or the bid would cross; time from T to first fill; all deciding numbers without liveness (3) and with an in-life check (no 10 s gap without rows of the market between T and cancellation); optimistic queue (size decreases at our level shrink Q); a cancel variant (cancel when G or z fails half the margin at a later Binance second, effective 1.15 + 0.5 s after it); margins 2 and 10 bp; Binance K vs official priceToBeat in bp at every losing fill; by month and chronological halves; top 1/3/10 markets' share of the total; bootstrap over markets (2,000, seed 7, p5/p95); Wilson interval of the loss share; hours not processed and why.

## What each outcome means
KILL: R08 and RND1-14 close with the numbers; a positive subset does not reopen them. CANDIDATE: no money. The cell with the highest bootstrap p5 of D1 is named in results.md and rerun alone, unchanged, on ranks 474-513 of the sha1 order; then a live paper record. 480 windows cannot measure a 1-in-1,600 loss rate: CANDIDATE means "reachable and not losing on this sample", not "safe". INCONCLUSIVE: the missing piece is named; the next 40 hours of the order may be fetched in a new run.

## Traps
Hindsight in the side (only s* <= T - 1.15, never the outcome or priceToBeat). Frozen August books (lead1). Fills against displayed depth are forbidden for a resting order. The archive stores Up only: Down bids are Up asks at 1 - p. The tick 0.001 is assumed nowhere. `row_ordinal` is per event type (lead1 item 8). Late-November BTC rows are in `<tag>.crypto.bitcoin.parquet`. Proxy vs Chainlink misses sit below ~1 bp (`pmlab/fair.py`); a reversal costs ~99-999 wins. Adverse selection: losers fill more (lead1 4 of 4). The matching engine change in mid-December alters queues. No wallet addresses in any file.

## Coordinator's rulings (frozen with this file on 2026-12-01 01:14 UTC; they decide where they differ from the text above)

- "At most 40 archive hour files" means 40 hours; all files of one hour count as one.
- The sample is ranks 434-473 of the sha1 order, as written.
- The margin of 5 bp and z >= 3 on the Binance proxy stands; `priceToBeat` and `finalPrice` are never inputs.
- The main rule has no cancellation on Binance moves; the cancel variant is information only.
- No format note for the `side` field exists; the executor establishes it as written, and the 95% check decides.
- Confirmation. If the verdict of the 40 hours is CANDIDATE, a second run by a fresh executor applies the unchanged rule
  to ranks 474-513 for one cell only: the cell with the highest bootstrap p5 of D1 in the first run. The cell is
  CONFIRMED if on the second sample its D1 is at least 1.00 USD a day, its total is above 0 and, for a (c) cell, it has
  no losing filled market; otherwise the result is "CANDIDATE, not confirmed". The INCONCLUSIVE conditions apply to the
  second sample as written (with 30 placed orders in that cell).
- Requests follow `studies/gaps/round2/COMMON.md`. Another run may download from the archive at the same time: on a
  429 pause 90 s and continue.
