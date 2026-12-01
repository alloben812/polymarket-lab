# RND2-03 audit: earthquakes already decided by the catalogue

Independent auditor, 2026-12-01. Start 00:45:17 UTC, end about 01:00 UTC (`date -u`). Own code in this folder (`a1`..`a8`). I imported
none of the executor's functions. I used the executor's intermediate files as data: `labels.csv`, `events.csv`, `gamma/events_all.json`,
`tapes/`, `ex/*.pkl` (rows extracted from the archive), `windows*.csv`, `requests.log`.

## Verdict: WEAKENED (the registry verdict KILL stands)

I applied the verdict order of `round2/COMMON.md` myself. The verdict that follows is **KILL**, and it now has a second basis that
the executor did not compute:

- **On the executor's sample (T + N + D, fixed in NOTES_IMPL before computing).** The sample conditions are met: 203 labelled
  windows, and 171 of them have a book. D2 = 0. D1 = 2.09 USD a month (2.48 scaled), against a threshold of 30. KILL.
- **On the specified class alone, under the literal rule of the specification.** The executor wrote "T alone is INCONCLUSIVE
  (12 < 15)". That result comes from its own stricter country rule: any region-name event at or above T - 0.2, such as "Balleny
  Islands region" or "southern East Pacific Rise", blocks the No label of every country. The specification says a No is decided
  "if the catalogue has no event at or above T - 0.2", and an event counts for a country only when its place names that country.
  Read literally, 10 more country windows get a No label: September (Japan, Chile, Mexico, Philippines, Peru) and October
  (Indonesia, Chile, Mexico, United States, Peru). All 10 settled No. That gives T 22 windows, which meets the minimum of 15.
  - I fetched the opening books of those 10 windows. Their decision moment is exactly the hour start, so the opening state is
    the book at the decision. All 10 have a book, so 19 of 22 T windows have one, which meets the half-of-windows rule.
  - None of the 10 has an ask at or below 0.985.
  - D1 for T is at most 5.60 USD a month. That bound counts every new 0.97 bid as fully filled and ignores the capital rule.
    D2 = 0. KILL.

**Why WEAKENED and not HOLDS.** Every deciding number reproduces exactly. Two problems remain:

1. The D1 kill rests on one implementation choice that NOTES_IMPL fixed before computing: the taker sweeps once, at the decision
   moment. The specification asks for the taker "after the catalogue label and before settlement". The tapes show cheap trades
   of the decided side later in the windows.
   - Taker liquidity at or below 0.985 after the decision, up to 50 USD a window: 58.2 USD a month over 203 windows. One print
     carries 114.39 USD of that, and its price is doubtful. Without that one window the figure is 25.0 USD a month.
   - These figures are what other takers got. They are not D1, and they show the kill is not robust to the whole-window reading.
2. The robustness argument in results.md is wrong as an upper bound. It says "the most one window can earn is 2.30 USD", the
   missing windows add at most "23.4 USD a month", and T "could earn at most 8.0 USD a month". But 2.30 USD is the largest net
   that was observed, not a maximum. A taker who buys 50 USD below 0.985 earns more: at 0.95 it earns 2.63 USD, at 0.80 it earns
   12.5 USD. So none of those three numbers is a bound.

## Frozen files

`git diff cb84c0d -- <file>` is empty for all three files, and the sha256 of each equals that of its `git show cb84c0d:` copy.

| File | sha256 |
|---|---|
| `round2/COMMON.md` | `127c04a6…bbe8` |
| `round1/COMMON.md` | `1751e693…1f38` |
| `round2/r03_decided_earthquakes/protocol.md` | `15c3f538…7e4f` |

NOTES_IMPL.md and NOTES_IMPL.frozen.md are byte-identical (sha256 `ef6b3907…b260`, mtime 00:20:30). That is before the first
market extract (00:22) and the first archive hour (00:23). The order on disk is consistent with "written before computing".

## What I recomputed and what matched

| Item | My code | Result |
|---|---|---|
| D2 and settlement, all 328 labels, read directly from gamma `outcomePrices` | a1 | D2 = 0. All 328 are settled 0/1. 203 windows (N 78, D 113, Tw 7, Tc 5). The late flag matches in 0 mismatches of 328. The fee rate matches in 0 mismatches of 328. |
| T labels and decision times (own catalogue parse) | a5 | 12 of 12 T windows: same labels, decision times identical to the second. The strict rule reproduces the executor in 36 of 37 T markets; the other one is the megaquake market, which neither of us labels. The literal rule gives 22 windows and 0 disagreements with settlement. |
| `events.csv` against the FDSN XML (hash-fixed sample of 20 events) | a5 | 20 of 20 match on preferred magnitude and place. |
| N and D decision times (hash-fixed sample, first 12 of each class by sha256 of the market id) | a7 | 24 of 24 reproduced. |
| Step 0 (own XML parse) | a8 | 12, 7 and 16 events of 621; median 539.8 h, max 2064.2 h. All identical to results.md. |
| Book at the decision moment (own replay of `ex/*.pkl`) | a2 | 166 windows have state. Best ask, best bid and queue at 0.97: 0 mismatches. Depth: 3 rounding differences, at most 0.003 USD. 4 windows have depth, 832.02 USD in all; the median is 0. |
| Taker and maker legs without the capital rule | a3 | Identical to `windows_nocap.csv`: net 22.1254 USD, 6.41 USD a month, maker 611.01 shares. |
| Account with the 200 USD rule (own simulation from the NOTES_IMPL text) | a3 | Identical per window to `windows.csv`. Taker: 2 fills, 101.78 shares, 100.00 USD cost, 1.7643 USD net. Maker: 72 bids placed, 6 filled, 181.13 shares, 5.4339 USD net; R09 reading 200.41 shares. D1 = 7.1982 USD over 3.449 months = 2.087 a month, 2.477 scaled. |
| Halves and clusters | a3 | Halves 4.8571 and 2.3411 USD (86 and 85 windows). Top 1, 3 and 10 events: 32.0 %, 67.5 % and 100 %. 6 events carry all of the net. |
| Liveness (own gate) and the two variants | a8 | 165 live windows, the same flags on all 171 windows. D1 live 2.087 a month (scaled 2.567). Live and checked: 1.420 (scaled 1.758). |
| Tapes | a1 | All 203 are complete. No trade falls after `closedTime`. No token mismatch. |

## Findings, with size

1. **"T alone is INCONCLUSIVE" is an artefact of the executor's stricter-than-literal country rule.** Size: 10 windows (T goes
   from 12 to 22). Under the literal rule the specified class meets both sample conditions and is killed on D1 (at most 5.60 USD a
   month). This finding supports the verdict; it corrects the caveat repeated twice in results.md.

2. **N and D are added labelling rules, not the specification's rule.** Size: 191 of the 203 windows in the executor's sample.
   - COMMON says "no added variants". The critic's rule covers thresholds and countries. The critic's trap note even expects that
     weekly ladders have no long window.
   - The extension was declared in NOTES_IMPL before any label was computed, and D2 = 0 on these labels.
   - The verdict does not depend on it, because of finding 1.

3. **The taker leg is one sweep at the decision moment.** It is fixed in NOTES_IMPL, but it is narrower than "after the label and
   before settlement".
   - Liquidity that other takers found at or below 0.985 after the decision, read from the tapes:
     - 50 USD per window: 200.71 USD, 58.2 USD a month (203 windows, ignoring overlap). Without the largest window (114.39 USD) it
       is 25.0 USD a month.
     - 200 USD per window: 85.7 USD a month.
     - T only, 50 USD per window: 10.9 USD a month.
   - The largest window is a single print, a No bought at 0.05 at 23:55:43 on 7 Nov, three seconds after a Yes was bought at
     0.905 in the same market. That price pair looks implausible, and the window has no book.
   - The second-largest is the September United States 6.0+ market: the decided Yes traded at 0.78 to 0.80 on 9-10 September, a
     week after the M6.3 event. A whole-window taker capped at 200 USD of open positions could have earned roughly 30 to 90 USD
     there.
   - So under the whole-window reading, D1 < 30 is not established by these data. Under the pre-registered reading it is
     established with a wide margin (2.09 against 30).

4. **The "maximum per window 2.30 USD" and the bounds derived from it are not bounds.** This affects results.md lines 36-39 and
   136, and the "untrustworthy" item on the hour cap. These are information lines; no verdict uses them. The sound statement is the
   computed D1 on the windows with a book, which is what the coordinator's rule asks for (missing windows are counted as missing,
   not imputed).

5. **5 windows counted "with a book" had no book state at the decision moment.** These are daily brackets of 16 Oct opened at
   04:07:12, after their bracket was already decided; neither the opening state nor any snapshot comes before q.
   - The executor treats them as empty books: no asks, so a bid is placed with no queue.
   - Their net is 0, so D1 does not change. Counting them as missing gives 166 of 203 windows with a book (81.8 %), and D1 scaled
     becomes 2.55 instead of 2.48.

6. **The capital rule counts resting-bid reserve as "open positions".** The coordinator's text says "at most 200 USD in open
   positions". With the reserve counted, 99 of 171 bids were blocked.
   - Without the rule: 6.41 USD a month.
   - Tape-only maker bound over all 203 windows, with no queue, no capital limit and no size limit: 99.74 USD, 28.9 USD a month.
     With a 200 USD bid per window it is 14.6 USD a month.
   - So the maker leg alone cannot reach 30 under any of these readings.

7. **Look-ahead: labels use the final catalogue.**
   - Step 0 reproduces exactly. 16 of 621 events crossed a market threshold, weeks after their first value.
   - No book or fill uses data after its moment: books use receive time at or before q, and fills use tape trades after q, in
     second resolution.
   - With hindsight labels, the decision moment of origin + 30 min can come before the market could know. The 7 Nov window above
     looks like such a case.
   - This makes any taker gain an optimistic estimate. It cannot rescue a kill.

8. **Requests.** No breach of `round2/COMMON.md` found.
   - Each host is on the "allowed without a further check" list.
   - The helper waits at least 2.05 s between request starts per host and uses the UA `research-probe/1.0`.
   - Of the gaps in the log, 20 are 1 s on huggingface.co and 1 is 1 s on data-api. The log is written at completion, and in each
     case the next request followed a large download, so the request starts were still at least 2 s apart.
   - Downloads ran one at a time. There was no 403 or 429.
   - The counts are as reported: 7, 4, 205 and 108 requests; 40 distinct hours; 53 hour downloads.
   - No raw archive hour is left under `data/r03_decided_earthquakes/`.

9. **results.md against the tables.** Every number I checked matches `numbers.json` and my own recomputation: sample sizes, D1 and
   its variants, the legs, the halves, the clusters, depth, Step 0 and the request counts. The only exceptions are the bound wording
   (finding 4) and the T caveat (finding 1).

My own requests: 2 files from huggingface.co (the opening states of `2026-10-02T04` and `2026-11-02T04`, 45 MB and 75 MB), 3 s
apart, UA `research-probe/1.0`, logged in `requests_audit.log`. Both were deleted right after use.

## What is safe to say

- At the decision moment the decided side is almost never offered at or below 0.985.
  - Executor's sample: 4 of 171 windows, and the median depth is 0.
  - The 10 literal T windows I added: 0 of 10.
- The 0.97 resting bid collects a few dollars over 3.4 months.
- D1 on the pre-registered definition is about 2 USD a month, and D2 = 0.
- KILL holds on the executor's declared sample, and on the specified class read literally (22 windows).

## What is not safe to say

- "No money in this idea whatever the window set" is not supported, and the per-window maximum and the bounds of 23.4 and 8.0
  USD a month are not upper bounds.
- The tapes show cheap trades of the decided side later in some windows. A taker that sweeps more than once was not tested. Its
  tape bound runs from 25 to 58 USD a month, depending on one doubtful print.
- The scaled D1 assumes the 32 windows without a book behave like the 171 with one. That is untested, and they cannot be bounded
  from these data.
