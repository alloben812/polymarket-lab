# RND2-04. Monthly precipitation: results

Run on 2026-12-01 (start 00:32:40Z, end of computation about 00:51Z by `date -u`). Frozen rules: `../COMMON.md`, `../../round1/COMMON.md`, `protocol.md`; rules of the run
for the open points: `NOTES_IMPL.md` (frozen copy `NOTES_IMPL.frozen.md`, written before any deciding number) and `NOTES_ADDENDUM.md` (hour plan, written before any hour was fetched).
All money in USD. All numbers below are copied from `out/*.csv` and `out/numbers.json`.

## Verdict: INCONCLUSIVE

INCONCLUSIVE ranks above every kill condition (round2/COMMON.md, verdict order). Three reasons, each sufficient:

| Condition | Value | Result |
|---|---|---|
| Specification: INCONCLUSIVE if there are no books for more than 3 of the 9 events (read as: events with a readable label source and a book in an open window must be at least 6) | 3 of 9 events usable (NYC Sep, Seattle Sep, Seattle Oct) | not met |
| ... of the 6 events not usable | London x3 (Sep, Oct, Nov): the Met Office terms forbid automated reading, `heathrowdata.txt` was not requested; Nov NYC and Nov Seattle: the November CLM is not in the archive yet (checked again at 00:49Z); NYC Oct: the market closed (2026-11-02 01:13Z) before the first October CLM (2026-11-02 15:33Z by the IEM listing), so there is no window | |
| Specification: INCONCLUSIVE if there is no CLI archive | CLI archive readable: 59 to 64 CLI products per US event (CLINYC, CLISEA); CLM for 4 events, CF6 for 4 events | met (not a reason) |
| round2/COMMON.md: a deciding number that cannot be computed on all nine events | the total net value over 9 events cannot be computed (London 3 events, November 2 events, and no winner window for NYC Oct) | not met |

Deciding numbers on the part that could be computed (information only, never the verdict; "would have fired if the sample had been complete"):

| Kill condition (protocol) | Value on the computable part | Would fire? |
|---|---|---|
| D: total net available value < 50 USD | D = -12,612.20 USD (all evaluation times); -12,612.20 USD (live evaluation times only); 0.00 USD from the dead-leg NO takes; 0.00 USD from the correctly labelled winner legs; -12,612.20 USD from one wrongly labelled winner leg (Seattle Sep "1-1.5"), 114 takes, gross 12,599.82 USD | yes |
| M: median winner ask 10 min after the CLM >= 0.99 | M = 0.995 (events: NYC Sep no ask displayed, counted as 1.00; Seattle Sep 0.007; Seattle Oct 0.995). Excluding the event with no ask: 0.501 | yes with the empty ask counted as 1.00 (the reading of the notes); no with it excluded |
| L: any label differs from the calculation | 1 of 4 settled events: Seattle Sep, the CLM total 1.46 puts the winner in "1-1.5"" while gamma settled "1.5-2""; dead-leg labels wrong: 0 of 5 | yes |

If the sample had been complete the result would have been KILL (three conditions fired on the computable part). It is not stated as a verdict. The one piece of
value that exists (D = -12,612.20) comes entirely from one event with a label from the wrong station (below); without that event D = 0.00 and the first condition still fires.

What a live log on 1-2 December (November events) and 1-2 January (December events: gamma ids 1484379 NYC, 1484372 Seattle, 1484366 London) would have to record to settle this test:
- Text products with their IEM `entered` time to the minute: every CLI, CLM and CF6 of CLINYC, CLISEA, CLMNYC, CLMSEA, CF6NYC, CF6SEA from 2026-12-01 00:00Z until the first CLM of November is out and any correction (RRA, COR) of it is out. From this run the first CLM came out at 14:00Z on 1 Oct (NYC), 10:44Z on 1 Oct (Seattle), 15:33Z on 2 Nov (NYC) and 11:35Z on 1 Nov (Seattle); so poll the IEM listing from 06:00Z on the 1st until the CLM and its corrections are in (about 36 hours).
- For the 13 US November legs (NYC 1283559 legs 6422698-6422710, Seattle 1283558 legs 6422691-6422697), from 2026-12-01 00:00Z until each leg's gamma `closedTime`: every book snapshot, price change and best bid/ask row with the receive time, so that the book at CLM + 10 min and every minute after it is known. The 7 London legs the same, if a label is available.
- Gamma `closedTime` and `outcomePrices` of the legs, polled until settled, with the settlement time.
- The monthly figure that the settlement used for Seattle ("Seattle City Area" on the WRH climate page; read by a person, with the time of reading) next to the Sea-Tac CLM total, so that the station question below is answered.
- London: the Met Office provisional figure for the month with the time of its first appearance, read by a person (the site terms forbid reading by program; a permission or an open-data route would be needed for a program).
- State at the end of 30 Nov for the November legs: NYC month-to-date 5.70 in (CLI of 21:54Z on 30 Nov), Seattle 5.63 in (CLI of 09:26Z on 30 Nov, through 29 Nov; the Seattle CLIs of 30 Nov were not out yet). NYC is 0.05 in below the 5.75 edge of the top two brackets.

## Sample sizes

| Item | Count |
|---|---|
| Events found through gamma | 9 (NYC, Seattle, London x Sep, Oct, Nov) |
| Legs | 60 (NYC 6 per month, Seattle 7, London 7); US legs 39, London legs 21 (left out) |
| Events with a CLM | 4 (NYC Sep, Seattle Sep, NYC Oct, Seattle Oct); settled in gamma: the same 4 |
| Events with a winner window (market open at CLM + 10 min) | 3 (NYC Oct has none) |
| Windows (one per dead leg and per winner leg) | 16: 15 evaluated, 1 closed before the decision time; dead-leg windows 12 (Sep 5, Nov 7), winner windows 4 |
| Scored windows (Sep, Oct: 9 windows, 1 closed before the decision) | 8 evaluated and settled: dead 5, winner 3; the 7 November windows are evaluated but unscored (not settled) |
| Archive hours | 40 planned, 40 downloaded and extracted, 0 failed, raw files deleted at once; 15 of them hold no row of any leg (all November hours of 13, 26, 27 Nov; the opening state alone was used) |
| Evaluation times | 7,435 (live 6,089) |
| Takes (taken levels) | 160: 114 scored, 46 unscored (November) |
| Calendar span of the hours | 2026-09-20 to 2026-11-27 |
| Archive requests | 81 (all 200), see "Hosts" |

## Tables

### Events and labels (`out/events.csv`)

| Event | Settled in gamma | First CLM (UTC) | CLM total (in) | CLM bracket | Gamma winner | Agree | Dead legs by rule | Dead labels wrong | Last CLI month-to-date (in) | CLI products | CLM versions |
|---|---|---|---|---|---|---|---|---|---|---|---|
| NYC Sep | yes | 2026-10-01 14:00 | 5.31 | 5-6" | 5-6" | yes | 4 | 0 | 5.31 | 64 | 1 |
| Seattle Sep | yes | 2026-10-01 10:44 | 1.46 | 1-1.5" | 1.5-2" | NO | 1 | 0 | 1.46 | 60 | 1 |
| NYC Oct | yes | 2026-11-02 15:40 header (15:33 listing) | 2.22 | <3" | <3" | yes | 0 | 0 | 2.22 | 62 | 1 |
| Seattle Oct | yes | 2026-11-01 11:35 | 1.29 | <1.75" | <1.75" | yes | 0 | 0 | 1.29 | 62 | 1 |
| NYC Nov | no | none yet | | | | | 4 | not settled | 5.70 | 59 | 0 |
| Seattle Nov | no | none yet | | | | | 3 | not settled | 5.63 | 58 | 0 |

No bracket was within 0.05 in of a boundary above the final CLI figure (column `edge_not_dead` of `out/labels_by_leg.csv` is false for every leg), so the +0.05 margin never decided a label.
Dead times of every leg: `out/labels_by_leg.csv`. The CLI archive timestamps of every decision were checked against the IEM listing (`out/timestamp_check.csv`): 13 of 14 equal to the minute; the 14th, the NYC October CLM, was entered at 15:33 while its header says 15:40 (no effect: the market was closed).

### Windows (`out/windows.csv`)

| Window | Decision (UTC) | Market close (UTC) | Eval times (live) | Share of window evaluated | Takes | Label right | Net USD |
|---|---|---|---|---|---|---|---|
| NYC Sep dead "<2" | 09-20 21:24 | 10-01 15:51 | 1,228 (1,228) | 0.079 | 0 | yes | 0.00 |
| NYC Sep dead "2-3" | 09-27 06:28 | 10-01 15:51 | 864 (864) | 0.137 | 0 | yes | 0.00 |
| NYC Sep dead "3-4" | 09-27 21:11 | 10-01 15:51 | 701 (692) | 0.129 | 0 | yes | 0.00 |
| NYC Sep dead "4-5" | 09-29 01:51 | 10-01 15:51 | 481 (481) | 0.129 | 0 | yes | 0.00 |
| NYC Sep winner "5-6" | 10-01 14:10 | 10-01 15:51 | 102 (102) | 1.000 | 0 | yes | 0.00 |
| Seattle Sep dead "<1" | 09-25 08:40 | 10-01 15:25 | 1,006 (1,006) | 0.111 | 0 | yes | 0.00 |
| Seattle Sep winner "1-1.5" | 10-01 10:54 | 10-01 15:25 | 272 (272) | 1.004 | 114 | NO | -12,612.20 |
| NYC Oct winner "<3" | 11-02 15:50 | 11-02 01:13 | none | | | | closed before the decision |
| Seattle Oct winner "<1.75" | 11-01 11:45 | 11-02 04:34 | 195 (165) | 0.193 | 0 | yes | 0.00 |

The winner windows of NYC Sep and Seattle Sep are covered in full (every minute from the decision to the close); the dead-leg windows are covered at 8 to 14 % (only the minutes inside the 40 fetched hours), the Seattle Oct winner window at 19 %. So the dead-leg zeros are zeros on the fetched minutes, not on the whole life of the legs.
November windows (unscored, 7 dead legs, `out/windows.csv` rows 9 to 15): 46 takes, gross 1,709.33 USD, value at the label (every label taken as right) +254.58 USD, of which Seattle "3-4.5"" +108.43 and "4.5-5"" +137.23. Not used in D or in any condition.

### First quote at the winner decision time (CLM + 10 min)

| Event | Time (UTC) | Best YES bid | Best YES ask | Asks displayed | Evals with best ask <= 0.985 | Lowest best ask in the window |
|---|---|---|---|---|---|---|
| NYC Sep "5-6" | 10-01 14:10 | 0.999 | none | 0 | 0 of 102 | 1.000 |
| Seattle Sep "1-1.5" (wrong label) | 10-01 10:54 | 0.000 | 0.007 | 40 | 272 of 272 | 0.001 |
| Seattle Oct "<1.75" | 11-01 11:45 | 0.990 | 0.995 | 2 | 0 of 195 | 0.995 |

Every correctly labelled winner was already at 0.99 or above at CLM + 10 min and never showed an ask at or below 0.985 afterwards. The only winner leg with takeable asks was the one with the wrong label, where the book itself priced the label at 0.007.

### Deciding numbers: halves, clusters (`out/decisive.csv`, `out/numbers.json`)

| Item | Value |
|---|---|
| D, all evaluation times | -12,612.20 |
| D, live evaluation times | -12,612.20 |
| D if every label were right (information; scored takes) | +6,497.58 |
| Chronological halves by decision time (8 scored windows, 4 and 4); cut between 09-27 21:11 and 09-29 01:51 | first half 0.00; second half -12,612.20 |
| Share of D in the top 1, 3, 10 clusters (cluster = event) | 1.00, 1.00, 1.00 (one event carries all of it); share of gross taken the same |
| Bootstrap | not asked by the protocol, not run |

### CLI, CF6 and CLM agree (`out/cli_cf6_clm_consistency.csv`)

| Event | Last CLI month-to-date | CF6 monthly sum (first of next month) | First CLM total |
|---|---|---|---|
| NYC Sep | 5.31 | 5.31 | 5.31 |
| Seattle Sep | 1.46 | 1.46 | 1.46 |
| NYC Oct | 2.22 | 2.22 | 2.22 |
| Seattle Oct | 1.29 | 1.29 | 1.29 |

The three NWS products never disagree for these stations, no trace or missing-day correction moved a figure across a boundary, and no CLM was re-issued with a different total (the "RRA" headers are delayed transmissions of the same figure).
The disagreement is therefore not inside the NWS products; it is between the Sea-Tac figure and what the market settled on.

### Quotes at the Seattle September decision time (hindsight, named so; `out/quotes_at_decision_hindsight.csv`)

At 10:54Z on 1 Oct, 10 minutes after the Seattle CLM: "1.5-2"" (the bracket gamma later settled) quoted 0.94 bid / 0.989 ask, "1-1.5"" (the CLM bracket) 0 bid / 0.007 ask, "2-2.5"" 0.003 / 0.01. The market knew the settling figure and it was not the Sea-Tac CLM figure.
Same file, November: the hours of 26 and 27 Nov hold no row of any leg, so the books at the decision time are the hour-opening books. At CLI + 10 min the two NYC legs that were rule-dead then ("2-3"", "3-3.5"") showed YES bids of 0.011 and 0.02, and the two Seattle legs ("3-4.5"", "4.5-5"") YES bids of 0.16 and 0.35; Seattle is again the station where a rule-dead bracket is still quoted well above zero.

### Hosts

| Host | Read before use | Requests | Status |
|---|---|---|---|
| mesonet.agron.iastate.edu | robots.txt (forbids /usage/, /tmp/, /archive/nexrad/, /archive/raw/; `/cgi-bin/afos/` and `/api/1/nws/afos/` not forbidden); disclaimer page: public domain, free use | 29 (26 x 200, 3 x 422 for malformed query strings of mine) | used |
| gamma-api.polymarket.com | allowed without a check | 46 (43 x 200, 3 x 422 for malformed search query strings of mine) | used |
| huggingface.co (recorded-book archive) | allowed without a check | 81 (1 listing of one hour, 80 file downloads = 40 hours x opening_state + weather) | used |
| www.metoffice.gov.uk | robots.txt (does not forbid `/pub/data/`); website terms of use say no robot, spider, deep-link, page-scrape or other automated device may be used to copy content | 12 (7 x 200: robots.txt and legal pages, 5 x 404: guessed legal URLs) | NOT used for data; `heathrowdata.txt` never requested; London events left out |

No 403 and no 429 on any host. Never requested: ESPN, LiveScore, 365Scores, BBC, SofaScore, FotMob, Flashscore, data.giss.nasa.gov, api.weather.gov, bls.gov, api.bls.gov. The first request to every host was a robots.txt or a gamma/archive call under the standing permission; at most one request per 2.05 s per host, User-Agent `research-probe/1.0`.

## What would make this untrustworthy

Checks done and what they showed:
- Label station for Seattle. The market names "Seattle City Area" on the WRH climate page; the IEM archive only holds the Sea-Tac products (CLISEA, CLMSEA, CF6SEA). On Seattle Sep the Sea-Tac CLM bracket is not the settled bracket, and the order book at CLM + 10 min priced the settled bracket at 0.94/0.989. So the single wrong label is a label-source failure, not a rule failure; whether the station difference also affects the November Seattle dead legs is not testable now (they are unsettled), but their quotes at the dead time (0.16 to 0.35 bid) suggest it does. NYC (Central Park, CLINYC/CLMNYC) agreed with every settled event (3 of 3).
- Hindsight on labels. The settled winners of Sep and Oct were seen in a printout before the notes were frozen (disclosed in NOTES_IMPL.md); no label was built from them; they are used only to score. The rule parameters were written without a change for the Seattle September finding, which was known before the notes.
- Archive timestamps: parsed times equal the IEM listing for 13 of 14 decision products; the one difference (NYC Oct CLM, 15:33 vs 15:40) does not touch a window.
- Replay vs recorded best bid/ask: wherever a best_bid_ask row newer than the last snapshot existed at an evaluation time (948 evaluation times), the replayed best bid and best ask equalled it in all 948. Liveness (a row in the preceding 30 minutes): 6,089 of 7,435 evaluation times are live; the 1,346 that are not are 1,307 in the November hours (no row of any kind in those hours, the opening state only) and 39 in Sep and Oct; D is identical with and without the filter.
- Coverage. Only 40 hours were fetched (the cap); the dead-leg windows are evaluated on 8 to 14 % of their minutes, so a zero for a dead leg means no takeable NO level in the fetched minutes. A larger archive pull could change the dead-leg part but not the winner part for NYC Sep and Seattle Sep (full coverage).
- Fees and size: fee 0.01 x q x (1 - q) per share as in the earlier tests, all depth taken at once without price impact; part of the displayed depth may be liquidity-reward quoting (the legs carry reward fields, min size 20, max spread 4.5 cents; farmers' quotes are not separated from other depth, a 5 s persistence test is applied).
- Structure of the window. In 1 of 4 settled events (NYC Oct) the market closed 14 hours before the first CLM, so "decision = CLM + 10 min" has no window; in the others the window is 102 min, 271 min and 17 h. The rule as written targets the interval between the CLM and gamma's `closedTime`, which is short or absent.
- Sample is 4 settled events (3 with windows); no statistical statement is possible. The conditions "would have fired" read is a description of those numbers only.

## Ideas, not tested

- Use the IEM text of the Seattle WRH series or NOWData "Seattle Area" (the series the market names) as the label source instead of Sea-Tac; the Sea-Tac figure fails the settlement check once in two settled Seattle events.
- For the November events, the label at the end of 30 Nov: NYC is 5.70 in against the 5.75 edge, so the final CLI (about 06:20Z on 1 Dec) and the CLM decide between "4.25-5.75"" and ">5.75""; a log of the book around those releases would test whether the market leads the products.
- The first CLI of the next month (about 06:20Z NYC, 08:30Z Seattle) is out about 5 to 8 hours before the CLM and agreed with the CLM in every case here (CLI, CF6, CLM all equal); a rule that acts on the last CLI instead of the CLM, with its own window before the CLM, was not part of the protocol.
- Dead-leg windows over the whole life of the leg (all archive hours between the dead time and the close, a few hundred hours per leg) instead of 40 hours.
- Compare the time the dead brackets were priced out in the book with the time of the first rule-dead CLI (lead or lag of the market against the product), using the 40 hours already extracted.
