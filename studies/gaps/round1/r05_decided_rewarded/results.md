# RND1-05. Decided by the rules but still quoted for rewards (taker leg): results

Run 2026-11-30, start 23:02:20 UTC, results written 23:30 UTC (`date -u`). Frozen rules `../COMMON.md` and `protocol.md` were
not edited: sha256 at the start (23:02:20 UTC) and at 23:27:37 UTC were identical, COMMON.md
1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38, protocol.md
920154f2570ad4ae2e68f9b9fd68785758b8dbb55e93c70d17e3d2ac1318bb8f (the final check is in the structured return).
Implementation choices: `NOTES_IMPL.md`, written before any deciding number. Numbers below come from `out/summary.json`,
`out/tables.txt` and the csv files named next to each block.

## Verdict: KILL (by the precedence written in NOTES_IMPL.md; the sample condition fails, so read the next paragraph)

Two readings of the frozen texts give different verdicts, because the protocol does not rank a fired kill condition against
the INCONCLUSIVE sample condition:

- Precedence written before any number (COMMON.md: "KILL: a kill condition of the protocol fired" is unconditional, CANDIDATE
  needs the sample conditions): **KILL**, D1 and D3 fire.
- If the sample condition "fewer than two of the families (i)-(iii) labelled" is read as ranking first: **INCONCLUSIVE**
  (only family (i), and only its US stations, could be labelled; (ii) and (iii) 0).

The KILL therefore holds for family (i), US daily highest temperature, in rewarded markets with a rate of 20 USD a day or
more. It says nothing about families (ii) and (iii), which could not be labelled.

| condition | value | fires |
|---|---|---|
| KILL: D1 net taken value under 10 USD a day | **0.00 USD a day** (0 takeable levels in 49 labelled scored market-days; fee 0.01) | yes |
| KILL: D2 over 30% | not computable: gross taken size of scored market-days is 0 USD (0 of 0) | cannot fire |
| KILL: D3 under 50 a month | **0 a month** on scored market-days; 45.0 a month (6 market-days x 30 / 4) if the 11 unscored old markets are added (see below) | yes, in both |
| INCONCLUSIVE: fewer than two of the families (i)-(iii) labelled | families labelled: 1 (US temperature); (ii) 0; (iii) 0 | **holds** |
| INCONCLUSIVE: order-level books missing for more than half of the labelled market-days | 16 of 93 labelled market-days without book rows (17.2%) | no |

Liveness (COMMON.md): with live evaluation times only, D1 = 0.00 USD a day and D3 = 0 a month in every set; same result, no
kill condition flips. Of the 12 takeable levels found anywhere (all in the unscored old markets), 0 are on a live evaluation
time.

Sensitivities that change the number but not the verdict of the pre-written reading (information, not variants):
- D3 counted as "takeable depth displayed at some evaluation time", ignoring the rule that a taken level counts again only after
  it disappeared: 24 market-days, 180 a month. All 24 are market-days of 6 old unscored markets with a frozen book
  (below), none is a scored market.
- The 6 unscored market-days valued at the label (assuming the label is right): 8,307.77 USD in total, 2,076.94 USD a day, gross
  taken size 124,968.05 USD, all of it on 26 November (first evaluation time). This is not a D1: no settlement exists, and
  the book that offers it is frozen (next section).

## What was labelled

Sample: 4,824 rewarded market-days of 26-29 November (1,399 markets with a rate of 20 USD a day or more on some day; rewarded
market-day = day in `params.json` and market still open that day). By the protocol's families:

| family | market-days labelled | markets labelled | note |
|---|---|---|---|
| (i) US daily highest temperature, station observations | 175 (93 with decided time inside the rewarded day and a non-empty window) | 61 (50 with gamma record, 11 old "polyv2" NYC markets) | Iowa Mesonet routine METAR, lab's station map, 9 US cities |
| (ii) economics numbers | 0 | 0 | the lab's calendars end 2026-11-25 13:30 and share no condition id with the 1,399 candidates |
| (iii) index or price at time T | 0 | 0 | CNN Fear and Greed: decided at the first CNN value of the next trading day, 30 Nov, after the last rewarded day and no dated archive; AAA gas 28 Nov: public archive copy at 15:13:34 UTC exists but the page was refused by the egress proxy (403, final), no other source tried |
| (iv) everything else | not labelled | | counted in `out/families_counted.csv` |

Counted, not labelled (market-days of 26-29 Nov, pool = USD a day averaged over four days, `out/families_counted.csv`):
ornn-gpu 1,870 md (51,841 USD a day), economics 483 (8,022), geopolitics 417 (4,703), weather non-US 326 (5,709), elections 284
(7,396), finance-other 279 (9,897), tech-ai 266 (4,560), counters 139, culture-other 113, politics 93, finance-earnings 65 and
smaller ones; 21 md of lowest-temperature markets (7 markets), 4 "unavailable" buckets.
Passed endDate before the day and still rewarded, not labelled by the protocol rule: 57 md, 1,904.75 USD a day (elections 31,
weather 17, geopolitics 7, economics 2; `out/enddate_passed_not_labelled.csv`).

Labels, 61 markets: `day_end` 44, `dead` 17 (first public time at which the running maximum exceeded the bucket). No
"certain_high" label arose. Against the settlement (gamma `outcomePrices`, scoring only): **50 of 50** markets that have a
gamma record agree with the label (34 day-end, 16 dead; `out/label_vs_settlement.csv`). The 11 old markets cannot be scored.

Labelled market-days that stay listed after the decided time (the base of the maker leg), `out/listed_after_decision.csv`:

| UTC day | labelled md listed after the decided time | pool USD a day | of which in the 200-USD universe of the yield map (md / pool) |
|---|---|---|---|
| 26 Nov | 11 | 640 | 7 / 400 |
| 27 Nov | 16 | 816 | 12 / 576 |
| 28 Nov | 36 | 1,714 | 15 / 681 |
| 29 Nov | 30 | 1,221 | 17 / 729 |
| mean a day | 23.25 | 1,097.75 | 12.75 / 596.5 |

Of the 93 market-days, 49 are US-station markets of 27-29 November (12.25 a day, 457.75 USD a day); their windows between the
decided time and the close are short: 0.98 to 17.0 hours, median 3.05, mean 4.16. The other 44 are the old "polyv2" markets,
rewarded at 160 USD a day for the 11 together and decided weeks earlier (below).

## Deciding numbers

| set | takes | net USD | D1 USD a day | gross taken USD | D2 | md with a takeable level | D3 a month |
|---|---|---|---|---|---|---|---|
| scored labelled md, all evaluation times (deciding) | 0 | 0.00 | **0.00** | 0.00 | n/a | 0 | **0.0** |
| scored, live evaluation times only | 0 | 0.00 | 0.00 | 0.00 | n/a | 0 | 0.0 |
| all labelled md including the unscored old markets, all times | 12 | not scored | n/a | 124,968.05 | n/a | 6 | **45.0** |
| all labelled md including unscored, live only | 0 | n/a | n/a | 0.00 | n/a | 0 | 0.0 |
| excluding the 11 old "polyv2" markets | 0 | 0.00 | 0.00 | 0.00 | n/a | 0 | 0.0 |

Chronological halves (UTC days 26-27 and 28-29): scored D1 0.00 and 0.00 USD a day, 0 and 0 market-days with a takeable
level; the 12 unscored takes are all in the first half (26 November 00:00:05 UTC).
Shares of the top 1, 3 and 10 clusters (cluster = event) of the gross size of the 12 unscored takes: 18.0%, 54.1%, 100%
(6 events). The scored sample has no take, so no cluster share exists. No bootstrap (the protocol asks for none).
Evaluation times: 75,593 in total (49 markets); 12,233 on 38 US markets of which 12,164 live, and **0 of the 12,233 US
evaluation times had any takeable depth**; 63,360 on the old markets, of which 34,560 had displayed depth (6 markets x 4 days x 1,440).
Book coverage of labelled market-days: US 49 of 49 with book rows; old markets 28 of 44 (4 of the 11 markets have no row at
all in the extract: 16 market-days).

## Also reported

By family: only family (i) has takes (12, all old markets). Size distribution of the 12 takeable levels (shares): minimum 20,
median 9,610, maximum 21,160; gross USD per level 19.50 to 19,911.56, median 8,954.10; one level under 20 shares,
11 above 1,000. In band against out of band: 12 in band (gross 124,968.05 USD), 0 out of band. How long a takeable level
lives: all 12 are censored, still displayed at the end of the recorded window; 13.8 to 18.8 days since the decided time
(median 15.8 days), because the book of these markets does not change (below). There is no lifetime for a level in the scored
sample: none appeared.

Diagnostic around the decided time, US markets (`out/diag_depth_around_decision.csv`, `out/diag_per_market.csv`; instant
state, without the 5 s rule; the label of pre-decision rows is known only with hindsight):

| label reason | window | markets | evaluation times | share with takeable depth | median shares when present |
|---|---|---|---|---|---|
| dead (16 scored US markets) | -30 to -15 min | 16 | 480 | 77.7% | 333 |
| dead | -15 to -5 min | 16 | 320 | 75.6% | 265 |
| dead | -5 to -1 min | 16 | 128 | 21.9% | 95 |
| dead | -1 min to decided time | 16 | 32 | 0% | 0 |
| dead | decided time to +10 min | 16 | 320 | 0% | 0 |
| day end (34 US markets) | -30 min to +10 min | 34 | 4,424 | 0% | 0 |

For the 16 dead buckets the YES bids (the NO asks at 0.985 or below) were gone a median of 265 s before the public time (13 of
16 had depth at some time in the 30 minutes before; 3 never). Buyers of the dead outcome are not left behind after the
public time in this sample; the quotes disappear when the observation is made, five minutes before the public time that the
lab assigns. For the 34 day-end markets no takeable depth exists at any evaluation time of the window (the reason was not analysed;
it is consistent with a winner priced above 0.985 and no bid at 0.015 or more on the losers).

## The old "polyv2" markets (what the 12 takes are)

Twelve markets with no gamma record in the extract (NYC "polyv2 atomic" daily highest temperature, observation dates 28 Oct to
12 Nov) stay on the reward list through 26-29 November. I labelled 11 of them with the same station rule (the rule text of
these markets cannot be read; one "unavailable" bucket is not labelled): 10 `day_end`, 1 `dead`; none could be scored (gamma lookup by condition id
returned nothing for all 12). Seven have a book in the extract; four have no row at all. In the 6 markets whose winner (by
label) is YES, the YES token is offered at 0.93 to 0.942 with 16,420 to 21,160 shares and a second level at 0.931 to 0.942, in band; the
levels never disappeared during the four days (all 12 taken levels stay displayed to the end). A bucket that the station observations say won two to four weeks ago should
trade near 1, so either the markets do not follow the rule I assumed, or the recording is a stale state of a dormant
market (the liveness gate flags all 12 takes: no row of any type in the preceding 30 minutes). I count them in D3 as the protocol says
(labelled, takeable) and leave them out of D1 and D2 as COMMON.md says (no 0/1 result). They are the only place where "decided, still quoted"
appears in this sample, and they are not evidence that a taker could have taken anything.

## What would make this untrustworthy

Checks done: (1) label against settlement 50 of 50 on markets with a record; (2) replay quality gate: the replayed top of book
equals the feed's best bid and ask on every evaluation time where a newer feed row exists (`rep_ok` = 1 on all 75,593); (3) the run was
repeated after adding diagnostic columns, same evaluation counts, same 12 takes (identical files); (4) the instant depth
diagnostic shows depth before the decided time and none after it, so the zero is not a code artefact of the 5 s rule (the
rule itself would have counted levels displayed for 5 s, and 77.7% of the dead-bucket evaluation times 30 to 15 minutes before the
decision show depth, so the replay does see levels where they exist); (5) fee 0.01 weather rate is irrelevant at zero depth.

Weaknesses that remain:
- One family out of three could be labelled, and only the nine US stations of the lab. 326 non-US weather market-days (5,709 USD a day), economics, F&G and
  gas are not labelled. The KILL is for family (i) only.
- The sample is rewarded markets with a rate of 20 USD a day or more (the extract). Markets with smaller pools, where
  quote withdrawal after a decision may be slower, were not examined; archive hours were not fetched.
- Label timing: public time = observation time + 300 s (the lab's convention); the earlier study measured receipt lags
  of 186-247 s, so the label is late by about a minute or two, and the books clear before it. A label at the observation time
  itself would be hindsight for a real taker; the diagnostic table shows the stale-quote window, if any, is before the
  public time and belongs to the weather observation study.
- IEM text was fetched on 30 November (corrections already applied), duplicate rows at the same observation time use the last one.
- Windows are short (median 3 hours) because these markets close a few hours after the local day ends and the reward configs
  of the yield map follow the market's life; a longer post-decision life exists only for the old markets.
- Old markets: rule text and settlement unread; the 11 labels there are assumed, the books are frozen, D3 = 45 depends on them.
- D2 could not be computed (no scored take), so its kill condition was not tested.
- The precedence rule between KILL and INCONCLUSIVE is mine (stated above); the coordinator may rank them the other way.
- One known disclosure: before NOTES_IMPL.md was written, the printouts that listed families also showed gamma `outcomePrices`
  for about nine markets (five weather, Fear and Greed, gas, a few economics). No label was drawn from them.

## Ideas, not tested

- The stale-quote window is the interval between the observation time and the public time of the report (the dead-bucket bids
  vanish a median 265 s before the lab's public time): a test that labels at the AWC receipt time and uses the same books belongs to
  the weather observation study, not to this one.
- Rewarded markets below 20 USD a day, where the maker leg's own pools are, would need archive hours (80-hour budget not used).
- Family (iii) with a reachable dated archive (CNN Fear and Greed timeline snapshots, AAA page copies) and family (ii) on
  the December US releases, when the live measurements of the lab produce time-stamped numbers.
- The "polyv2" ghost markets: a CLOB check of their state (closed, winner, last trade) would tell whether they are dormant; not
  a gamma lookup, so not allowed here.
- Maker leg (quoting around a known value) on the 457.75 USD a day of US pools that stay listed 1 to 17 hours after the decision:
  a separate protocol; rewards after the event ends need a funded check.
