# RND2-02. December annual lists: results

Run 2026-12-01 (UTC), executor Sonnet, rules frozen in `round2/COMMON.md`, `round1/COMMON.md` and `protocol.md` (hashes at the end).
Implementation decisions: `NOTES_IMPL.md` (frozen copy `NOTES_IMPL.frozen.md`, written before any trade row was read).

The rule buys the leg that later won, so whatever it shows is a ceiling for a reader of the published list, not a blind rule.
Tapes are from the public data API only; no page of Google, Spotify or TIME was requested.

## Verdict: INCONCLUSIVE

Order of round2/COMMON.md: an uncomputable deciding number outranks every kill condition. It applies here, so the verdict is INCONCLUSIVE.
It is also the verdict if the one doubtful completeness flag is lifted (second line of the table), and no reading of the data gives KILL or CANDIDATE.

| condition | Google YIS 2025 | Spotify Wrapped 2025 | TIME POY 2025 |
|---|---|---|---|
| Headline tape complete around A | yes (oldest row 2025-12-02 04:23:26 UTC, window start S 07:25:53; 5,000 rows = 97.5% of the leg's lifetime shares) | yes (to S - 1 h by design; oldest row 2025-11-30 02:11 UTC) | frozen proxy says NO (oldest row 2025-12-10 21:13:02 > S 2025-12-09 16:17:49); but sum of row sizes 3,992,555.05 = gamma leg volume 3,992,555 (ratio 1.0000), so the tape is the whole history of that leg: proxy false positive, reported as sensitivity |
| Headline pre-priced (A is an information event) | no (last print before S: 0.086) | YES (last print before S: 0.982; first in-window print 0.982) | no (no print before S; first in-window print 0.03) |
| A (first headline-winner print >= 0.90 in [C - 48 h, C + 1 h]) | 2025-12-04 03:17:33 | 2025-12-01 16:41:56 (non-binding: pre-priced) | 2025-12-10 22:04:12 |
| Usable side events (>= 3 needed) | 7 of 9 (2 "Other" winner legs have no trade at all) | 6 of 6 | 3 of 3 |
| Deciding number 1: median lag of first informed print (print >= 0.90) after A | 206 s | 2,655 s (non-binding) | -82,900 s |
| Deciding number 2: pool in [A+5 s, A+35 s] at limit 0.95, USD | 0.00 | 0.00 (non-binding) | 34.80 |
| 50 USD cell (sum over events of min(50, available)) | 0.00 | 0.00 (non-binding) | 34.80 |
| Pass: median lag >= 10 s AND cell >= 50 USD | no (lag 206 ok; cell 0.00) | not computable | no (lag -82,900; cell 34.80) |
| K1: median abs. lag <= 2 s | no (324 s) | no (2,655 s) | no (82,900 s) |
| K2: >= half of winners at >= 0.95 before A | no (0 of 7; the highest is 0.94) | yes, non-binding (5 of 6) | no (1 of 3) |
| Deciding numbers computable | yes | NO | yes if the proxy flag is lifted; NO under the frozen proxy |

Kill rule (K1 or K2 in 2 of 3 publications): 0 of 3 on the computable publications; 1 of 3 even if the non-binding Spotify numbers are counted. Not fired.
Pass rule (all three): not met (Google cell 0.00, TIME median lag negative and cell 34.80, Spotify not computable). Not a CANDIDATE.

| verdict reading | result |
|---|---|
| Frozen rules as written (proxy completeness, pre-priced = uncomputable) | INCONCLUSIVE (Spotify headline pre-priced, TIME headline flagged truncated) |
| Completeness accepted by shares ratio (sensitivity, `analyze.py`) | INCONCLUSIVE (Spotify headline pre-priced) |
| Ignore both flags and use the Spotify numbers anyway (sensitivity) | INCONCLUSIVE (no kill: K1 or K2 in 1 of 3; no pass) |

What the numbers say, within the limits below: the Google side events do trail the headline (42 to 370 s to the first print at 0.90 or more, median 206 s, no
leak), but in the 30 s window the rule allows there is almost nothing to buy: seven side tapes together have one print in [A+5 s, A+35 s] (a 12-share
sale at 0.82, not a buy), so the 50 USD cell is 0.00. Where the liquidity is: after A+35 s up to C+6 h the same seven tapes show 9,104 USD of lifted asks at
0.95 or less (not the rule, not deciding). Spotify's winners were mostly priced as favourites (0.97 to 0.99) two days before the first leg closed. TIME's headline reached 0.90 about 17 hours before
the cover came out.

## Sample

- 3 publications, 21 events used: 3 headlines + 18 side events; 16 side events are usable (7 + 6 + 3). 21 winner legs, 21 tapes (19 with rows), 26,605 rows read, 35 data-API requests, no 429, no 403.
- Event days: 2025-12-01..04 (Spotify and Google), 2025-12-09..11 (TIME). Calendar days with an anchor: 3.
- Not processed: Google TV show (id 63206) and Google song (id 63212), whose winner leg is "Other" and has no trade (gamma volume 0, tape empty): listed, left out.
  Excluded by D1 before any trade row: "Top 5" people and actors (five winners each), TIME shortlist (every leg No), TIME "leaked" and "Jensen flip" (resolved from the headline's price path).
  Not in gamma: any "#1 in the US" Year in Search event, any 2025 series or movies-US split. Loser legs were not fetched (no rule uses them).
- Fees: gamma `feesEnabled` is False on every leg used; fee 0.
- Chronological halves (usable side events sorted by the time of their informed print, 8 + 8): first half median lag 1,851 s, pool 0.00, cell 0.00; second half median lag 157 s, pool 34.80, cell 34.80.
- Concentration: the whole 34.80 USD pool comes from one event (TIME "human"): top 1, 3, 10 shares are 100%, 100%, 100% (of a pool that is almost zero).
- Bootstrap: the protocol does not ask for one; none computed.

## Tables

Files: `out/publications.csv`, `out/side_events.csv`, `out/tapes.csv`, `out/events_legs.csv`.

### Per publication

| publication | headline winner | C (first leg closed) | A | usable | median lag s | median abs lag s | pool 0.95 [A+5,A+35] USD | cell 50 USD | winners >= 0.95 before A | pool at <= 0.95 in (A+35 s, C+6 h] USD (not the rule) | any-direction prints <= 0.95 in window USD (sensitivity) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Google YIS | d4vd | 2025-12-04 07:25:53 | 2025-12-04 03:17:33 | 7 | 206 | 324 | 0.00 | 0.00 | 0 of 7 | 9,104.17 | 9.84 |
| Spotify | Bad Bunny | 2025-12-03 16:39:31 | 2025-12-01 16:41:56 (pre-priced) | 6 | 2,655 | 2,655 | 0.00 | 0.00 | 5 of 6 | 33,722.05 | 0.00 |
| TIME | Architects of AI / Other | 2025-12-11 16:17:49 | 2025-12-10 22:04:12 | 3 | -82,900 | 82,900 | 34.80 | 34.80 | 1 of 3 | 287,943.66 | 40.80 |

### Side events (`out/side_events.csv`; lag in seconds, negative = before A; p_pre = last winner print before A within 24 h)

| publication | event | winner leg | status | lag s | p_pre | first winner print after A | pool 0.95 window USD | pool after A+35 s USD |
|---|---|---|---|---|---|---|---|---|
| Google | #2 person | Kendrick Lamar | usable | 108 | 0.17 | 0.64 | 0 | 3,511 |
| Google | actor | Mikey Madison | usable | 206 | 0.86 | 0.82 | 0 | 897 |
| Google | passings | Charlie Kirk | usable | -157,133 | 0.94 | 0.97 | 0 | 190 |
| Google | movie | Anora | usable | 324 | 0.78 | 0.80 | 0 | 168 |
| Google | TV show | Other | no tape | | | | | |
| Google | athlete | Terence Crawford | usable | 370 | 0.56 | 0.75 | 0 | 1,718 |
| Google | song | Other | no tape | | | | | |
| Google | news | Charlie Kirk assassination | usable | 42 | 0.88 | 0.85 | 0 | 2,291 |
| Google | game | ARC Raiders | usable | 356 | 0.50 | 0.53 | 0 | 329 |
| Spotify | album | DeBI TiRAR MaS FOToS | usable | 1,444 | 0.98 | 0.98 | 0 | 0 |
| Spotify | song | Die With a Smile | usable | 2,258 | 0.99 | 0.99 | 0 | 0 |
| Spotify | #2 artist | Taylor Swift | usable | 426 | 0.98 | 0.98 | 0 | 0 |
| Spotify | #3 artist | The Weeknd | usable | 12,146 | 0.03 | 0.03 | 0 | 33,722 |
| Spotify | 2nd song | BIRDS OF A FEATHER | usable | 12,008 | 0.97 | 0.97 | 0 | 0 |
| Spotify | 3rd song | APT. | usable | 3,052 | 0.99 | 0.99 | 0 | 0 |
| TIME | woman (No won) | No | usable | -102,242 | 0.25 | 0.30 | 0 | 279,862 |
| TIME | human (Yes won) | Yes | usable | -300 | 0.87 | 0.87 | 34.80 | 3,964 |
| TIME | release day | December 11 | usable | -82,900 | 0.98 | 0.99 | 0 | 4,118 |

### Tape completeness (`out/tapes.csv`, headline rows)

| publication | rows | walk ended | oldest row | newest row | shares over gamma leg volume |
|---|---|---|---|---|---|
| Google d4vd | 5,000 | stopped at S - 1 h | 2025-12-02 04:23:26 | 2025-12-08 01:16:01 | 0.9747 |
| Spotify Bad Bunny | 2,000 | stopped at S - 1 h | 2025-11-30 02:11:37 | 2025-12-03 16:41:47 | 0.3063 (stopped early by design) |
| TIME Architects of AI / Other | 5,375 | cursor exhausted | 2025-12-10 21:13:02 | 2025-12-11 16:48:19 | 1.0000 |

Largest gap between consecutive headline rows inside [S, C]: Google 4,730 s, Spotify 2,524 s, TIME 768 s. Of the 16 usable side tapes, 9 were exhausted with row sizes equal to gamma's leg volume (ratio 1.0000), and 7 were stopped at S - 1 h
after reading 54% to 99.6% of the lifetime shares (all rows newer than S - 1 h are present).

## What would make this untrustworthy

- The anchor is a forced reading. "First block ever at 0.90+" is meaningless for a favourite that stood at 0.98 for months (Spotify), so A was searched only in [C - 48 h, C + 1 h]
  with C = the earliest closedTime of any leg of the headline event. C is a late proxy: for Google, gamma closes legs about 4 h after the market moved (the move started about 03:00 UTC
  on 2025-12-04, d4vd printed between 0.10 and 0.39 from 03:00, its highest print in the 03:10-03:20 bucket was 0.989, and it printed 0.90+ first at 03:17:33). The side events had already moved at A (first print after A between 0.53 and 0.97),
  so "lag" is the lag to a 0.90 print, not to the first move; the 0.90 threshold on a noisy, thin print decides it.
- Informed print is a price threshold (0.90), the same on every leg, with no look at depth. One print decides it; 0.95 limits and 0.90 anchors mean that a winner sitting at 0.93 for hours has a lag
  of minus hours but is not counted as leaked (K2 needs 0.95). Google passings (0.94 before A) is the case.
- The 30 s window is empty almost everywhere: 1 print in 7 Google side tapes, 0 in Spotify, 4 in TIME. A zero pool therefore says "no prints", which on thin tapes is as much a statement
  about volume (these legs trade 60k to 600k shares in total) as about reaction time. Nothing was tested at other windows or limits; the 9,104 USD figure after A+35 s is a count of rows, not a fill.
- Buyable liquidity counts a tape row as ask liquidity when the taker bought the winner token or sold the other token; the winner-only variant gives the same totals (0.00, 0.00, 34.80).
- Spotify: the headline stood at 0.982 before the window, so A does not mark the release. K2 would hold (5 of 6 at 0.97 to 0.99) but the verdict order puts INCONCLUSIVE above it.
  Counting it anyway still gives one publication of three, not two.
- TIME: the headline leg "Architects of AI / Other" first traded on 2025-12-10 21:13 UTC, so the data API holds its whole history, but the frozen proxy cannot tell that from truncation.
  Its three side events are not a ladder of a single page: two are single binary markets and one is the release-day ladder; their lags are negative because they traded at or above 0.90 before A.
  The "leaked" market of the same event resolved Yes (per its rules, the headline option was above 0.90 for most minutes of an hour that ended at least 4 h before the reveal), and A is 17 h before the human and woman legs closed (2025-12-11 14:59 UTC): the leak the specification warned about.
- Tape depth: 7 of the 16 usable side tapes and two headline tapes were walked only back to S - 1 h, so any trade before that was not read; nothing inside [S, C] is missing.
  Gamma `volume` is in shares; tape row sizes equal it to the share wherever the walk was exhausted. The data API drops fills smaller than 0.01 token by default and serves each fill once on its taker side.
- Winner knowledge is hindsight by construction (the leg that later won). Two of nine Google events and the Spotify headline cannot be tested because of "Other" legs without trades and a pre-priced headline.
- Three publications and 16 side events: evidence, not a verdict, as the specification says. No independent audit has been run.
- Requests: 35 data-API requests at >= 2.05 s spacing; the gamma event search (about 150 requests, metadata only) went through the lab's helper with 0.04 s spacing, before the 2 s limit was coded; no 429 or 403.

## Ideas, not tested

- An anchor on the first sizeable move of the headline (for example 0.30) instead of 0.90, and a lag measured to the first move of each side event, would separate "the page moves everything at once" from a noisy threshold. Not run: it would be a variant.
- The liquidity in this family sits after A+35 s (Google 9,104 USD, TIME 287,944 USD at 0.95 or less in the six hours after, Spotify 33,722 USD on the #3 artist, which climbed from 0.03 to 0.90 on the evening of 2025-12-01, two days before the release); a rule with a later window and a limit would need its own protocol and a look at what those rows cost against the later price path.
- Pre-priced lists (Spotify) have the opposite structure: winners at 0.97 to 0.99 for days. A sell-side or "buy the 0.97 hold" test belongs to the resolution-bond family, which is already closed elsewhere.
- Gamma has no 2025 "in the US" and series/movies splits; the 2026 lists have them (`#1 Searched ... in the US 2026`). A live record of the 2026 releases, with page reading only after the owner has read the terms of Google, Spotify and TIME, is the next step the protocol names.

## Reproduction and hashes

Scripts in this folder: `find_events.py` (gamma search, metadata), `build_events.py` (events, legs, winners), `fetch_tapes.py` (21 tapes, data API, 2.05 s spacing), `analyze.py` (every number and table).
Raw tapes (without wallets or transaction ids) are in `data/r02_annual_lists/` (git-ignored). Run `python3 -I analyze.py` in this folder to rebuild `out/`.

sha256 at start 2026-12-01 00:11:58 UTC and at end 2026-12-01 00:27 UTC (identical):
- `round2/COMMON.md` 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8
- `round2/r02_annual_lists/protocol.md` 88770b391116fa625a4c7c89deef170d91cc0087bd7ca3ca7c40a6e27d209bb2
- `round1/COMMON.md` 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38
- `NOTES_IMPL.frozen.md` 14508578e0e3fe6e3e99bd1fcfdfbeb1d8e910be68fe27d1114a706bc1ed4f40
