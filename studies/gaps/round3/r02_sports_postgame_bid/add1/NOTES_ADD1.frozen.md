# R3-02 addendum 1: implementation decisions (written before any number for an account above 200 USD)

Executor: one agent, started 2026-12-01 02:51:56 UTC (`date -u`). Budget 45 minutes (to 03:36:56), computing stops at 03:26:56 at the latest.
Frozen and not edited: `addendum_1.md` sha256 `82dec01001e30372f09a79f2f27fe7e95da88add9d6c64f8dc5b01279d9ac842`, `protocol.md` sha256
`cd01a3dd5b14c4b7dac770ce2bb0ba01555b06828aa6f9e29a8725979e2fd31f` (both at 02:51:56 and again at 02:53:37; the end time and hashes are in results_add1.md).
Nothing is fetched. A copy of this file is `NOTES_ADD1.frozen.md`; later deviations go to "Deviations" in results_add1.md.

## 1. What is reused unchanged from the main run (imported, not copied, not edited)

- Stage-1 event records `data/r02_sports_postgame_bid/ev/*.pkl.gz` (events, side, left-open flag, alive flag, best ask at t0, queue ahead at the four levels,
  archive prints of the hour, tick, book exit, resolved row, closedTime, result). One event per market (earliest q), alive events only decide, as in the main run
  (4,957 alive events, 2,612 games, 3,031 left-open). No event is recomputed; no hour extract is read.
- `sim2.event_sim` (order end, eligible archive items, API items, pair rule, tick and cross checks, ahead, per-level eligible size) and `lib.order_end`.
  The only change: its tape lookup (`sim2.get_tape`) is replaced at run time by a lookup that reads both `tapes/` (37, first executor) and
  `tapes_info/` (601), because the main run's final state used only the first folder. A tape file with `rows` null counts as no tape.
- Scaling: Part S x 1,218 / 85 processed hours / S days, Part F x 2,365 / 40 / F days (factors 0.15157 and 0.58227 USD a day per USD of sample net).
- Taken orders are alive events only; closed-before-t0 orders are not placed (counted); tick and cross are the main run's.

## 2. Cells and accounts

- Accounts 1,000, 5,000, 20,000 USD and "unlimited"; sizes 50 and 200; levels 0.990, 0.995, 0.997, 0.999: 32 cells per reading. The 200 USD account (8 cells) is rerun
  as the check. Each cell has its own capital and its own pass over all placed orders of Parts S and F in order of (t0, q, cid), as in the main run.
- Cash model = the main run's: cash starts at the account size; an order reserves B at t0; at its end B minus the cost of the filled part returns; at max(closedTime, end)
  (q + 6 h if there is no closedTime) the payout returns (filled shares if the side won, 0 if lost). Free capital = cash, so realised gains and losses are
  reusable (as in the main run: required for the check to reproduce). An order is taken only if cash >= B.
- Committed capital at time t = reserved B of open orders + cost of filled shares between the order end and the return time, computed by an exact sweep over the taken orders (releases at a time
  are processed before reservations at the same time). Peak capital = the maximum of committed over the sample. It does not include realised gains.
  For the unlimited account every placed order is taken (cash never binds) and its peak is the same sweep.
- Share skipped for capital = orders skipped / placed orders (placed = passes tick and cross and not closed first).
- Yield in percent a day = 100 x D3 / account size; unlimited: 100 x D3 / peak capital (the sample peak, as the addendum defines it).
  Each yield is also printed with the bootstrap 5th and 95th percentile of D3 divided the same way.
- A1 = USD a day (D3) and yield. A2 = orders taken, taken orders with a fill, filled USD (cost, sum of filled shares x level), peak capital, share skipped for capital.
  A3 = number of taken orders whose side lost with a fill, and their cost (shares x level; the sum of these is already in A1).
  A4 = D3 in the chronological halves of the alive events: alive events sorted by q, first ceil(n/2) vs the rest; each taken order's net is scaled like D3 and
  attributed to the half of its event, from one account run (the main run's reading of D4); the two halves sum to D3.

## 3. The two readings

- T1: `sim2.event_sim(e, False)`: archive prints only, every order ends at the latest at h1 (end of its recorded hour) and it is the main run's reading.
  Check first: the 200 USD, 50 USD cells must give 0.781 / 0.601 / 0.434 / 0.254; if not, stop and report.
- T2: `sim2.event_sim(e, True)`: archive prints inside the hour (receive time > t0, <= order end) and data-API trades with block time > max(t0, h1) after it, up to the order end
  (earliest of book exit / resolved row inside the hour, closedTime, q + 6 h); pair rule on both; same queue (ahead at t0 from the book, cumulative eligible size over archive then API items).
  An order whose end lies after h1 and has no usable tape on disk is NOT censored in its capital lock (its end is the long end, as the protocol writes) but its fills are archive prints only
  (a floor). The number of such orders is printed for every cell, together with orders with a tape that does not reach h1 (partial). Nothing is fetched to close this gap.
- Match check at 5 s: same 20 validation markets as the main run (the first 20 alive events with at least 5 archive prints, in sha1 order of the condition id),
  same rule as `sim2.match_check` with the tolerance changed from 2 s to 5 s: an API trade inside [h0, h1] matches if the archive has a print on the venue `timestamp` within 5 s with the same
  token and price (or the other token at 1 - price) and size within 1e-3 relative. Share = matched / API trades inside the coverage, pooled over the 20 markets, as in the rule. At 2 s the
  same code is run first and must give 482 of 1,051. Receive-time clock and the side-field agreement are printed as information. T2 holds if the pooled 5 s share is >= 90%; then T2 decides, else T1 decides.
  Both readings are always computed and printed; the deciding one is named at the head of each table.
- Trades of the API tape within 5 s after h1 may duplicate archive prints of the hour (the ~2 s offset; archive prints after h1 by receive time are not used). The protocol says "block time after the end of the hour"; that is kept.
  The count of filled orders whose fill depends on API trades within 5 s after h1 is printed as a diagnostic, not as a variant.

## 4. Other numbers

- Left-open against start-observed: scaled net per cell by the left-open flag of the event (deciding reading), plus the counts.
- Family and part: scaled net by part (S, F) and by family per cell (deciding reading); yield = USD a day / account size (unlimited: / that cell's peak capital). Part and family yield are not an account of their own.
- Time from order to first fill: t0 to the receive time (archive) or block time (API) of the print at which cumulative eligible size passes ahead (sim `tfirst_q`), over taken orders with a fill.
  Return of capital: t0 to the order end (unfilled part) and t0 to max(closedTime, end) (filled part), over taken orders; median and 90th percentile.
- Cost of one wrong reading: a filled order on the wrong side loses shares x level (50 USD size: about 49.5 USD at 0.990). Scaled like D3 it is 0.1516 x that for a Part S order and
  0.5823 x that for a Part F order, per USD a day; it is expressed against the cell's D3 (days of the result erased) and against the actual wrong reading in the data
  (1 of 4,957, no fill in the main run; the cells say whether any size of any account filled it).
- Top 1, 3 and 10 games' share of the net (net share and absolute-contribution share, as in the main run); bootstrap over games (gamma events with at least one alive event) of D3 of each cell: 2,000 draws,
  `numpy.random.default_rng(7)`, one draw of the game index array per replicate (the main run's code), 5th and 95th percentile. Games with no taken order count as 0.
- The 200 USD check also prints the main run's bootstrap at 50 USD (0.116 / 1.623 at 0.990) as a test of the code.

## 5. Label (as written; applied to the deciding reading)

"WORTH A PAPER RUN" if some cell with an account of 1,000 USD or more (unlimited counts as an account with its yield on peak capital) has yield >= 0.10% a day, >= 30 taken orders with a fill and both halves > 0.
"NOT WORTH IT" if no cell of the addendum's grid (accounts 1,000, 5,000, 20,000 and unlimited; the 200 USD cells are the main run's check and are not part of the grid) reaches 0.05% a day; if the 200 USD cells were counted that clause could not hold, and the result file says so. "UNCLEAR" otherwise, or if every cell has fewer than 30 orders with a fill
(addendum: "if fewer than 30 orders with a fill exist in every cell"). Order of evaluation: WORTH first if its conditions hold; else the "fewer than 30 in every cell" rule gives UNCLEAR; else NOT WORTH IT if no cell reaches 0.05%; else UNCLEAR.
If T2 decides and orders lack tapes (floor), the label text says so: a WORTH label would stand, a NOT WORTH IT label would be a statement about the floor only.

## 6. Files

`add1/` : scripts `a1_common.py` (loading, cash model, sweep, stats), `a2_check200.py` (T1 200 USD check and the 5 s match check), `a3_cells.py` (all cells, both readings), `a4_report.py` (tables, label);
`NOTES_ADD1.md`, `NOTES_ADD1.frozen.md`, `results_add1.md`; `out/`: `cells_T1.csv`, `cells_T2.csv` (one row per cell with every number), `events_add1.csv` (event index, part, family, game, q, t0, result, left-open),
`orders_<reading>_<account>_B<size>_<n>.csv` (one row per placed order per cell: event index, level, taken, filled shares, net USD, first-fill seconds; split under 1 MB), `match_check_5s.csv`.
No wallet addresses (tapes keep none), no personal data, no home paths. Run each script with `python3 -I`.
