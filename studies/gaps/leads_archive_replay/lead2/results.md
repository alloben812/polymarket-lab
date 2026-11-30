# Lead 2 (mentions, buy "No" within 6 h before the event) replayed on recorded order books

Decision: **ARCHIVE-FAIL** — the checkpoint at the first 210 filled tickets fired (mean -3.28 USD a ticket, which is
not above zero). Under protocol.md this closes the lead: its forward paper stage stops and no money goes to it.

| # | condition (protocol.md, "Decision rule", lead 2) | value | threshold | holds |
|---|---|---|---|---|
| 1 | checkpoint, first 210 filled tickets with known outcome: mean <= 0 stops (ARCHIVE-FAIL) | -3.275 USD (ticket 210 polled 2026-08-28 09:00 UTC) | <= 0 | **true** (stop fired) |
| 2 | volume: filled tickets | 210 at the stop (1,549 with known outcome in the whole archive) | >= 420 | false at the stop |
| 3 | volume: events (clusters) | 29 at the stop (217 in all) | >= 100 | false at the stop |
| 4 | volume: calendar days from 2026-08-18 | 11 at the stop (94 in all) | >= 42 | false at the stop |
| 5 | pass: mean result a ticket | -3.275 USD (n = 210) | >= +0.344 | false |
| 6 | pass: lower 90% bound, `ratio_cluster`, cluster = event | -3.991 USD (n = 210, 29 events) | > 0 | false |
| 7 | pause rule (not a verdict): fewer than 150 tickets in the first 60 days | 1,133 tickets | < 150 pauses | false |
| 8 | replay gate: replayed best bid and ask equal the recorded `best_bid_ask` row at decision moments | 0.996 (745 decisions with a recorded row) | >= 0.97 | true |

The stop fires in the order the protocol gives (checkpoint before volume), so the volume and pass conditions are
not reached. All 911 planned hours were processed. Over the whole archive (1,549 filled tickets with known outcome,
217 events, Aug 18 - Nov 19) the rule lost 2,911.60 USD, -1.88 USD a ticket (se 0.21, lower 90% -2.15, t -8.9).

## Hashes

| file | expected sha256 | at start (18:11 UTC) | at end (19:18 UTC) |
|---|---|---|---|
| studies/gaps/leads_archive_replay/protocol.md | e214b0801823597dc03f7be4a12ab9d6756ae1bbf4cf67b17cc1f1ab082658a2 | match | match |
| pmlab/fair.py | 1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e | match | match |
| pmlab/stats.py | 7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9 | match | match |

protocol.md and docs/forward-tests.md were not edited.

## Data

- Markets (gamma, closed and open events, tag `mention-markets`, filters of the rule, entry window inside the archive):
  **2,743 markets in 235 events** (2,159 "live", 584 earnings); 1,405 events read, 196 period events, 189 with
  startTime less than 1 h after creation, 785 with the window outside the archive. Event starts 2026-08-18 12:30 ..
  2026-11-19 13:00 UTC (gamma shows no qualifying event with a start after Nov 19). 40 markets belong to events whose
  startTime is after the close of their first market (flagged, kept). List: `out/markets.csv`.
- Hours planned: **911** (every archive hour touched by an entry window). Processed: **911** (100%), in time order,
  of which 38 needed no download (no undecided market left). The run was stopped by the clock at 19:10 UTC after 838
  hours and the analysis written; time was left, so the last 73 hours (2026-11-05T21..11-19T12) were run with the same
  code at 19:13-19:17 and every number below was recomputed (the decision did not change). Hours that could not be
  downloaded: none (one hour failed silently in a first start and was redone, see NOTES_IMPL.md).
- Decisions by status (grid 0 s, all 2,743 markets): filled 1,550; missed 3; below minimum 3; not by price (never a
  No ask in [0.50, 0.95] in the window) 982; no book in the window 198; resolved before any trigger 7.
- Replay match at decision moments: 0.996 on the 745 decisions whose reference is a recorded `best_bid_ask` row
  received by the decision time; 0.9968 on all 1,556 decisions (the others compare against the start state of the
  hour); on the side that decides (the No ask) the match is 1.000.
- Markets without a 0/1 result: 1 (Caedrel "My ace" on stream, outcomePrices 0.4205 / 0.5795); it was filled
  (2026-11-14 13:00 UTC) and is left out of every result; 1,549 filled tickets have a 0/1 outcome.
- Fee rate 0.01 on every fill (protocol), no rebates.

## Verdict sample (tickets in poll-time order from 2026-08-18 until the checkpoint)

210 filled tickets, 29 events, 11 calendar days (2026-08-18..08-28, tickets on all 11 days); **losing 99**;
total **-687.79 USD**; mean **-3.275 USD a ticket**, se 0.558, lower 90% bound -3.991, t -5.87. No won in 52.9% of
tickets; mean entry price 0.7915 against a mean best No ask at the trigger of 0.7899. Without the three best events:
178 tickets, mean -4.06. The largest single-event losses: Zoom earnings -68.6, Scott Bessent press conference -54.4,
"President Curtis" episode 5 -52.3, Big Brother episodes 25 and 24 -48.0 and -46.5 USD: no event carries the result.
The 99 losing tickets (market, poll time, prices, result) are in `out/losing.csv`; they come from 27 of the 29 events.

## Whole archive (for information)

1,549 filled tickets, 217 events, 94 calendar days (82 with tickets); losing 602; total -2,911.60 USD; mean -1.880 USD
a ticket, se 0.210, lower 90% -2.149, t -8.94; No won 61.1%; mean entry 0.764 vs trigger ask 0.765.

- Tickets a day: 16.5 (1,549 over 94 days), against 6.6 a day in the tape measurement the lead came from.
- Fill rate: 1,550 of 1,556 decisions (99.6%); 3 missed, 3 below minimum. The 3 missed tickets at an assumed fill of
  10 USD at the limit 0.95 would have made -19.49 USD in total. Fill rate by outcome: 602 of 604 where Yes won, 947
  of 951 where No won: the fill does not depend on the outcome.
- Mean entry vs trigger: 0.764 vs 0.765 (all), 0.7915 vs 0.7899 (verdict sample): in 2 s the book hardly moves; the
  loss is not slippage.

## For-information variants of the mapping

| variant | filled | events | total USD | mean USD | se | lower 90% |
|---|---|---|---|---|---|---|
| verdict mapping: grid t = 0 mod 60 s, fee 0.01 | 1,549 | 217 | -2,911.60 | -1.880 | 0.210 | -2.149 |
| grid shifted by 30 s | 1,546 | 217 | -2,817.93 | -1.823 | 0.207 | -2.088 |
| fee rate shown by gamma (0 on 129 zero_fees markets, 0.01 otherwise) | 1,549 | 217 | -2,909.23 | -1.878 | | |

Statuses on the shifted grid: filled 1,547, missed 6, below minimum 2, not by price 983, no book 198, resolved before 7.

## Tables (full set, both samples, in `out/tables.md`)

By month (poll time), whole archive:

| month | tickets | events | total USD | mean USD | se | lower 90% | losing | mean entry |
|---|---|---|---|---|---|---|---|---|
| 2026-08 | 241 | 32 | -692.87 | -2.875 | 0.585 | -3.625 | 106 | 0.795 |
| 2026-09 | 588 | 84 | -810.23 | -1.378 | 0.340 | -1.814 | 199 | 0.769 |
| 2026-10 | 570 | 78 | -1,079.50 | -1.894 | 0.347 | -2.339 | 234 | 0.741 |
| 2026-11 | 150 | 23 | -329.00 | -2.193 | 0.442 | -2.760 | 63 | 0.784 |

Weekday / weekend of the event start (UTC):

| sample | group | tickets | events | total USD | mean USD | se | losing |
|---|---|---|---|---|---|---|---|
| verdict | weekday | 183 | 26 | -628.78 | -3.436 | 0.592 | 91 |
| verdict | weekend | 27 | 3 | -59.02 | -2.186 | 1.934 | 8 |
| all | weekday | 1,280 | 181 | -2,335.27 | -1.824 | 0.244 | 508 |
| all | weekend | 269 | 36 | -576.33 | -2.143 | 0.341 | 94 |

Discovery period. The lead's own study used events starting 2026-08-01..2026-11-27 (studies/gaps/mentions_model/
protocol.md, "Sample": "valid start in [2026-08-01, 2026-11-28)"; the audit's `audit/timing.py` `run2(win_h=6)` runs on
those tapes; the rules file names Aug - Nov 19). The archive window lies entirely inside it: before 0 tickets,
inside 1,549 (verdict sample 210), after 0. So this replay is not out of sample in time: it is the same events the lead
was found on, now priced on the book instead of the tape.

Price at the trigger (rules file, for information), whole archive: 0.50-0.70: 519 tickets, -2.15 a ticket;
0.70-0.85: 416, -1.38; 0.85-0.95: 614, -1.99. Events with startTime after the first market's close and event type are
in `out/tables.md`.

## The losing tickets, looked at

99 losing tickets in the verdict sample (602 in the whole archive); each lost its cost (about -10.0 USD) because the word was said
(the market resolved Yes). Row-by-row checks on the first ones against the trade tapes cached by the mentions study
(`data/mentions_tapes/`) and the recorded book rows:
- Klarna "Profitability" (Aug 18 06:30, No ask 0.50) and "Sweden" (0.62, tape trades at 0.61-0.62 at the same time):
  fair entries that simply lost; the tape price agrees with the book.
- Home Depot "Storm" (12:20, 40 min before the call, No ask 0.93) and "Tariff" (12:36, No ask 0.95): at window start
  the No ask was 0.32 and 0.12 (the word was expected). The trigger fired when the Yes bids were pulled before the
  call: the recorded best_bid_ask rows show Yes 0.07 / 0.78 and 0.05 / 0.98 (spreads of 0.71 and 0.93), so "No" was
  offered at 0.93-0.95 while the last trades were at No 0.31 and 0.07. The replay reproduces those recorded rows
  exactly; this is what the live rule would have bought.
- Klarna "Banking License" (No ask 0.54 after starting at 0.42) won, but shows the same mechanism.

Diagnostic of this mechanism (not a variant, not used for the decision; spread = best ask - best bid of the stored
token at the trigger), whole archive: spread above 0.20: 747 tickets, No won 44.4%, -4.03 USD a ticket;
spread 0.05-0.20: 338, -0.33; spread up to 0.05: 464, No won 78.9%, +0.45. Triggers at the first poll of the window:
1,082 tickets, -1.13; triggers later in the window (the No ask entered [0.50, 0.95] from outside): 467 tickets, No
won 45.4%, -3.62. In the verdict sample 64% of tickets had a
spread above 0.20. The rule's "first snapshot with the best No ask in [0.50, 0.95]" mostly buys empty books, where
the ask is far from the value; the tape measurement only saw prices at which somebody actually traded.

What happened in the underlying: for a mention market the underlying is the speech itself; every losing ticket is a
market where the word was said. The book after entry was not replayed (the run stops reading a market once its ticket
is decided).

## Attacks on the result

- Look-ahead: decisions use only messages received (timestamp + recv_lag_ms) by the poll; fills only those received by
  poll + 2 s. Outcomes only from gamma `outcomePrices`, used after the list is built.
- Replay errors: replayed best prices match the recorded rows in 99.6% of decisions, and the No ask side in 100%.
  The losses come from trades at prices that the recording itself shows (see Home Depot).
- Market list: the rule's filters only; no outcome used; one market without a 0/1 result, none filled.
- One event carrying the total: no (largest event -68.6 of -687.8; without the best three events the mean is worse).
- Fill rate depending on outcome: no (99.7% vs 99.6%).
- Difference to the tape result of the audit (+0.69 a ticket, 786 trades): the book rule takes 16.5 tickets a day
  instead of 6.6, and the extra tickets are the wide-book ones.

## Limitations

- The whole archive is the lead's own discovery period (same events); it tests executability, not new time.
- `startTime` is today's gamma value, not the value at decision time (protocol mapping 6).
- The receive clock is the recorder's, not the Mac's; the fill uses the recorded book at poll + 2 s with no queue
  effects; no taker delay on these markets.
- For markets without a recorded row in an hour the book is the opening state (first hour) or the book carried from
  the previous hour (NOTES_IMPL.md 4); category files were chosen per market (NOTES_IMPL.md 15), so a market stored in
  an unexpected category would look quiet.
- Real mentions fees were 0.04 for most of the period (NOTES.md); the protocol's 0.01 is used, which flatters the rule.
- The rules file's tape variant ("вариант по ленте") was not run: the protocol does not list it.
- No independent audit yet (audit.md is not part of this task).

## Ideas, not tested

- Buy "No" only when the book is two-sided and tight at the trigger (spread at most a few cents) — the diagnostic above
  is post hoc on these very events; it would need a new protocol and new data, and does not reopen this lead.
- Use the last traded price or mid instead of the best ask as the trigger.
- Count the real 0.04 fee for the months before Nov 21.

## Counts of what was run

One replay of the rule (grid 0 s, the verdict), the grid shifted by 30 s, the gamma fee variant, the assumed fill at
the limit for missed tickets: the protocol's list. One diagnostic split by spread and by poll position for the losing
ticket review. Files: code `gamma_list.py`, `where.py`, `fetch_hour.sh`, `compute_hour.py`, `driver.py`,
`analyze.py`, `render.py`; outputs `out/summary.json`, `out/tickets.csv` (all 1,556 decisions of the verdict grid with status
filled/missed/below minimum), `out/losing.csv`, `out/tables.md`, `out/markets.csv`; all decisions with book
levels in `data/leads_archive_replay/lead2/decisions_all.csv`; per-hour raw results `hours.jsonl`.
