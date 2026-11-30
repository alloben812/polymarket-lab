# Company numbers as a race (earnings EPS markets) — results

Study run 2026-11-30. Protocol: `protocol.md` (saved before any outcome statistic). Code: `fetch.py`, `analyze.py`
(protocol run), `live_feeds.py` + `live_summary.py` (live feed latency), `attack.py`, `l2fetch.py` + `l2check.py`,
`sens_L.py`, `dir_probe.py` (post-hoc attack and diagnostics, labelled as such). Outputs in `out/`: `report.txt`
(all 15 variants, both parts, fee 0.01 and 0.04), `report_familyB.txt`, `markets.csv`, `attack.txt`,
`l2check.txt`, `sens_L.txt`, `live.txt`. Data in `data/gaps_earnings/` (not in git).

## Verdict: NOTHING TO TEST WITH MONEY (on paper the protocol rule passes at d = 5 s; the attack removes it)

- **On paper the protocol rule is met, at d = 5 s only.** A prepared 50 USD buy of the winning side, active 5 s after
  the market's first reaction (`T0`), made +$341 in the late part (Oct-Nov, 257 markets; 95% CI $181..$538, 35 markets
  filled, $9.74 per filled market, $5.7 a day) and +$426 in the early part (Aug-Sep, 184 markets; CI $171..$724, 14
  filled). Taker fee included (0.01 or 0 today; at 0.04 the numbers move by 1-3%). This is an upper bound: perfect
  knowledge of the outcome, and every stale print taken away from the wallet that really took it.
- **The timing a simple program can actually reach fails the rule.** The fastest public EDGAR feed measured from here
  (Atom "current events" 8-K feed) shows a filing a median 28.9 s after acceptance (n = 14 today, range 20-108 s; the
  per-company submissions JSON and the company directory are slower, 30-500 s). Ordering at acceptance + 30.9 s gives
  +$134 in the late part (CI $44..$256) in only 14 markets (rule needs 20), $2.2 a day at 50 USD per event; early
  part +$273 in 7 markets.
- **Attack removes the d = 5 s result as something the owner could take.** (1) 12 of the 35 late d5 markets ($81) fill
  before the 8-K existed: that money needs the wire text within seconds, or is look-ahead from pre-release drift (one
  case buys 11-15 minutes before the 8-K, apparently before the press release). (2) The rest is almost entirely one print per market made by an
  incumbent 16-35 s after acceptance (exchange time, L2 archive); being 5 s after the filing means reading EDGAR about
  25 s faster than any public feed measured here. (3) All takers together took about $78 a day of stale profit in
  Oct-Nov (top three wallets 65%, the leader is the same release sniper 0x2f633efb as in the economics study).
- **Mechanical vs judgement:** GAAP EPS markets are mechanical once the release is read (0.7% still on the wrong side
  10 min later); non-GAAP markets need judgement (2.1%), and the fastest takers visibly disagree in the first seconds.
- **Bottom line:** a seconds window exists (stale offers last 15-35 s after the filing in ~16% of markets and 1-15
  minutes before it on the wire), but it is taken by wallets that are faster than any public feed a Mac in Serbia can
  poll. About 4 markets a day in season, about 0.2 reachable fills a day, $1-3 a day at 20-50 USD per event, $6 a day at
  200 USD: not worth money. No live micro-test.

## Question

Polymarket lists one binary market per company and quarter: "Will <company> beat quarterly earnings?" = will the
reported GAAP (or non-GAAP) EPS be strictly greater than the consensus strike written in the rules. The number appears
in a press release (wire) and an 8-K (Item 2.02) on EDGAR at a roughly known time. Is there a window of seconds to
minutes after publication in which a simple program on a Mac with a few seconds of reaction could still buy the
winning side at a stale price, after the taker fee? How many such events per month, and how many dollars per month at
order sizes of 20-50 USD (account ~200 EUR) and 200 USD (account ~2,000 USD)?

## Data

- Family A (decision): all 471 closed gamma events with tag `earnings` and `endDate` 2026-08-01 .. 2026-11-29
  (one market each: 354 non-GAAP EPS, 191 GAAP EPS in the whole tag listing; in the window 471 markets, 2 of them
  other titles). 30 have no 8-K with Item 2.02 within [endDate - 3 d, endDate + 45 d] (foreign filers with 6-K, odd
  tickers) and are left out of the timing analysis: 441 markets (early part Aug-Sep 184, late part Oct-Nov 257).
- Whole-market tapes (data-api `trades?condition=`, block time): complete (tape shares = gamma volume in every market
  checked). The markets are thin: median 41 fills and about $1-3K of notional over the market's whole life.
- Publication time: EDGAR `acceptanceDateTime` (UTC to the second; checked against the Atom feed's own stamp and the
  filing files' mtime) of the first 8-K with Item 2.02 (`T_edgar`); the market's first reaction print (`T_react`,
  defined in the protocol) as a stand-in for the wire time, which cannot be fetched at scale from here (BusinessWire
  and GlobeNewswire return 403; PR Newswire RSS has minute stamps and no history). Anchor `T0 = min(T_edgar, T_react)`.
- Fees: current gamma rate per market: 383 markets `economics_fees` 0.01, 88 `zero_fees` 0. Sensitivity at 0.04.
- Post-hoc check data: PendulumFlow V3.1 L2 archive, category `earnings` (HF `chitoyuuri/polymarket-l2-v3-1-archive`,
  CC BY-NC, research use only), 224 hour files around the releases; 337 of the 441 markets fall inside its coverage
  (2026-08-18 .. 2026-11-26).
- Family B (operating numbers: segment revenue, bookings, MAU ladders): 46 events, 227 markets, descriptive only.
- Live latency of public feeds measured from this sandbox on 2026-11-30 11:24-12:21 UTC.

## What was run

15 protocol variants on family A: prepared buy of the winner, limit 0.97, active from `T0 + d` (d = 1 s, 5 s, 30 s,
2 min) or from `T_edgar + L + 2 s` ("EDGAR poller", L = median Atom feed latency measured live = 28.9 s), times
S = 20 / 50 / 200 USD, each with the fee at the current rate and recomputed at 0.04 (not counted as variants).
Diagnostics (not variants, no decision): the same 15 on family B; EDGAR-poller timing for nine assumed latencies
(`sens_L.txt`); L2 book check of every simulated fill at d = 5 s and EDGAR timing, S = 50 (`l2check.txt`).
Count: 15 decision variants; 15 descriptive runs on family B; 9 latency points; one fee recomputation of all of them.
Nothing was tuned and no threshold was changed after the results.

## Headline numbers (family A, fee at the current rate; per-market errors, bootstrap over markets)

Prepared buy of the winner, limit 0.97, perfect knowledge of the direction, every print we take is taken away from the
taker who really got it (upper bound). "Filled" = markets where the order got anything. Early part = endDate
Aug-Sep 2026 (184 markets, 61 days), late part = Oct-Nov 2026 (257 markets, 60 days).

| timing | S | early: filled / sum net (95% CI) / $ per day | late: filled / sum net (95% CI) / $ per day | late: mean net per market (t) | late: net per filled market | late: sum without best 3 |
|---|---|---|---|---|---|---|
| T0 + 1 s | 20 | 16 / $197 (90..318) / 3.22 | 40 / $218 (114..348) / 3.64 | 0.85 (3.6) | $5.46 | $132 |
| T0 + 1 s | 50 | 16 / $477 (217..777) / 7.82 | 40 / $460 (248..717) / 7.66 | 1.79 (3.8) | $11.49 | $292 |
| T0 + 1 s | 200 | 16 / $1,271 (539..2,152) / 20.83 | 40 / $1,154 (534..2,005) / 19.23 | 4.49 (3.1) | $28.85 | $620 |
| T0 + 5 s | 20 | 14 / $174 (71..294) / 2.85 | 35 / $171 (86..288) / 2.85 | 0.67 (3.4) | $4.89 | $100 |
| T0 + 5 s | 50 | 14 / $426 (171..724) / 6.98 | 35 / $341 (181..538) / 5.68 | 1.33 (3.8) | $9.74 | $212 |
| T0 + 5 s | 200 | 14 / $1,169 (457..2,038) / 19.17 | 35 / $728 (365..1,209) / 12.13 | 2.83 (3.4) | $20.80 | $443 |
| T0 + 30 s | 20 | 11 / $128 (42..237) / 2.10 | 22 / $122 (46..230) / 2.04 | 0.48 (2.6) | $5.55 | $51 |
| T0 + 30 s | 50 | 11 / $312 (101..578) / 5.12 | 22 / $239 (100..423) / 3.98 | 0.93 (2.9) | $10.87 | $110 |
| T0 + 30 s | 200 | 11 / $945 (276..1,788) / 15.49 | 22 / $524 (195..991) / 8.74 | 2.04 (2.6) | $23.83 | $239 |
| T0 + 2 min | 20 | 7 / $71 (6..156) / 1.17 | 7 / $67 (10..165) / 1.12 | 0.26 (1.6) | $9.63 | $13 |
| T0 + 2 min | 50 | 7 / $174 (9..384) / 2.86 | 7 / $104 (19..234) / 1.73 | 0.40 (1.9) | $14.81 | $23 |
| T0 + 2 min | 200 | 7 / $644 (19..1,416) / 10.56 | 7 / $123 (23..266) / 2.06 | 0.48 (2.0) | $17.62 | $28 |
| EDGAR + 30.9 s (L = 28.9 s) | 20 | 7 / $111 (26..216) / 1.82 | 14 / $55 (19..104) / 0.91 | 0.21 (2.6) | $3.91 | $25 |
| EDGAR + 30.9 s (L = 28.9 s) | 50 | 7 / $273 (64..532) / 4.48 | 14 / $134 (44..256) / 2.23 | 0.52 (2.5) | $9.55 | $59 |
| EDGAR + 30.9 s (L = 28.9 s) | 200 | 7 / $815 (190..1,587) / 13.36 | 14 / $387 (99..828) / 6.45 | 1.51 (2.1) | $27.63 | $124 |

Sensitivity of the EDGAR timing to the assumed feed latency (diagnostic, S = 50, late part, `out/sens_L.txt`): L = 0-5 s
$266 in 25 markets; 10 s $265 / 24; 15 s $234 / 23; 20 s $225 / 21; 25 s $192 / 18; 30 s $134 / 14; 40 s $50 / 6;
60 s $49 / 5. The money disappears between 20 and 40 s after acceptance, exactly where the incumbent trades.

At a fee rate of 0.04 every number moves by 1-3% (late d5 S = 50: $333 instead of $341): the fee is not what decides
this question. Full table with standard errors in `out/report.txt`.

### What the stale money looks like (all takers, not our order)

- Late part: of 257 markets, 194 were uncertain 30 minutes before the filing (winner below 0.90). Prints at stale prices
  (winner bought below 0.95 or loser sold above 0.05) after `T0`: $10.0K traded / $2.3K taker profit net within 1 s,
  $11.1K / $3.3K within 5 s, $13.9K / $3.7K within 30 s, $15.8K / $4.6K within 2 min, $16.1K / $4.7K (95% CI 2.7K..7.4K)
  within 10 min, in 82 markets. That is about $78 a day of stale profit for ALL takers together. Early part: $6.9K in
  10 min (CI 3.4K..11.1K) in 48 markets, about $112 a day.
- 30 wallets took stale offers in the late part (24 early); the top three took 65% (81% early); the median market with
  any stale print had ONE stale taker. The largest is 0x2f633efb (+$2.8K early, +$1.2K late), the same wallet that
  appears among the top release snipers in `studies/gaps/econ_release_lag`.
- First print that already reflects the number (q >= 0.95), uncertain markets: median 98 s BEFORE the EDGAR acceptance in
  the late part (p10 -797 s, p90 +155 s; 133 of 182 before EDGAR, 141 within EDGAR + 30 s); early: median -150 s.
- The first reaction print (`T_react`) comes before the 8-K is accepted in 84% of markets (late median -155 s): the wire
  release usually crosses 1-15 minutes before the 8-K. In the other 16% (70 late markets, 36 with a reaction print)
  the filing is first or simultaneous.

### Mechanical versus judgement

- GAAP diluted EPS against a strike rounded to the cent ("greater than", ties lose) is mechanical once the press
  release is read. Non-GAAP EPS is the company's own adjusted figure, with SeekingAlpha as the fallback when the company
  prints none, so a program has to find the right line among several "adjusted" figures: judgement.
- Measured: price still on the wrong side (winner below 0.50) 10 minutes after `T0`: GAAP 1 of 149 markets (0.7%),
  non-GAAP 6 of 292 (2.1%); winner still below 0.90: GAAP 18 (12%), non-GAAP 29 (10%). In the late EDGAR-timing fills
  (L = 28.9 s) GAAP and non-GAAP markets carry about the same money ($64 and $70).
- The cleanest-looking cases are not clean in the tape: JPM (Oct 13, GAAP EPS vs 5.88, resolved No) traded No at 0.551,
  0.93, 0.99, 0.499, 0.77, 0.71 within 6 s of the first reaction, i.e. the fastest takers disagreed with each other.

## Attack on the positive numbers

1. **Look-ahead in the `T0`-anchored timings.** `T_react` is a tape-defined reaction; when the market drifts before
   the release it can fire early, and an order "5 s after T0" then buys before the number is public. In the late
   part 12 of the 35 d5 markets have their first fill BEFORE the 8-K was accepted ($81 of $341); some sit 10-15 minutes
   earlier (WEN: fills 930 s and 650 s before the 8-K at 0.24/0.39, apparently before the press release itself). The EDGAR-anchored timing
   has no such fills by construction.
2. **The money after the filing is a single incumbent print 16-35 s after acceptance.** Stale offer prints by 10 s
   bucket after `T_edgar` (match time, all markets): 2, 2, 11, 13, 2 in the buckets 0-10, 10-20, 20-30, 30-40, 40-50 s,
   then almost nothing. In the L2 archive the incumbent trades behind the late EDGAR-timing fills (diagnostic run at L = 10 s,
   which sees more of them) have exchange times of
   +15.8, 20.2, 20.7, 23.4, 24.2, 24.6, 26.8, 29.0, 29.7, 31.2, 32.2, 32.3, 32.5, 33.3, 33.7, 33.8, 33.9, 34.4, 35.2,
   41.1, 43.8, 51.2 s and then 111-484 s. Wallets in the +10..+60 s window: 14, led by 0xc4b5a673, 0x2f633efb,
   0x31fed1eb. Someone already polls EDGAR (or an equally fast source) and fires within 15-35 s.
3. **Were the offers really there when we would have arrived?** Yes, for most of the money: in the diagnostic run at L = 10 s,
   in 20 of the 28 late EDGAR-timing fills ($222 of $266) the L2 book of that market did not change at all between our start
   time and the incumbent's trade (book updates within 1 s before the trade, which belong to the same match, excluded),
   so the offer was resting. The remaining 8 ($44) had other book changes in between and stay unverified. The early
   part is barely covered by the archive (2 fills).
4. **Can a program read the 8-K before the incumbent?** Measured live from this sandbox today: the EDGAR Atom 8-K feed showed new filings 20.3, 21.3, 21.7, 22.8, 24.5, 28.3, 28.4, 29.4, 30.3, 39.3, 40.3, 47.4,
   51.3 and 108.3 s after acceptance (median 28.9 s, n = 14, 3 s poll after the first minutes); the per-company
   data.sec.gov submissions JSON had the filing at the first check in 3 of 14 cases (23, 29 and 50 s) and otherwise only 85-185 s
   after acceptance; the company directory listing (`Archives/edgar/data/<CIK>/index.json`) showed the new folder
   30-517 s after acceptance (median about 40 s, n = 12). The filing files themselves carry the acceptance second as mtime,
   but their URL is not known in advance. PR Newswire RSS produced no new earnings item in the window.
   The protocol fixes L at the median Atom latency, 28.9 s, so the EDGAR poller starts at T_edgar + 30.9 s:
   the late part keeps 14 filled markets and $134 (CI $44..$256), the early part 7 and $273; 12 of the 18 late fills
   ($99) pass the L2 check, 6 ($35) do not. At this latency we arrive together with the incumbent (its trades at
   +31-35 s are still in our window) and after it in most markets; the rule's 20-market minimum is not met.
5. **Concentration and size.** Late d5 S = 50 without its best three markets: $212; late EDGAR timing (L = 28.9 s) without its
   best three markets: $59. The order sizes are already larger than most stale prints: at
   S = 200 the late d5 result is only 2.1x the S = 50 result.
6. **Perfect direction.** Every fill assumes the program knew the winner. A wrong call costs the whole stake (about $45 at
   S = 50) against an average win of about $10: the parser must be right more than about 4 times in 5 just to break even,
   and the non-GAAP markets are exactly where the fastest humans disagreed.

## Opportunities per day and net per trade (5-20 USD size)

- Universe: 441 EPS markets with an 8-K in 121 days, 3.0 a day in Aug-Sep and 4.3 a day in Oct-Nov, strongly seasonal
  (most of them in the four peak weeks of each season; almost none between seasons).
- Stale prints exist after `T0` in 82 of 257 late markets (1.4 a day) but a program that is 5 s behind the first
  reaction gets a fill in 35 (0.6 a day), 30 s behind in 22 (0.4 a day), 2 min behind in 7 (0.1 a day).
- At S = 20 USD: late part, net per filled market $4.89 at d = 5 s ($2.85 a day), $5.55 at d = 30 s ($2.04 a day),
  $3.91 on 14 markets ($0.91 a day) at the EDGAR-poller timing.

## Capacity

- Account ~200 EUR (S = 20-50 USD per event): late part upper bound $2.9-5.7 a day at d = 5 s, i.e. $85-170 a month in
  the season and close to zero between seasons — before removing the look-ahead fills and before the race against the
  15-35 s incumbent. At the measured EDGAR feed latency: $0.9-2.2 a day ($27-67 a month in season, before competition).
- Account ~2,000 USD (S = 200 USD): late part upper bound $12.1 a day at d = 5 s ($365 a month in season), same
  caveats; at the EDGAR timing $6.5 a day ($190 a month in season, before competition).
- The whole pie for everybody within 10 minutes was about $78 a day (late) and $112 a day (early).

## Reaction time needed

To get the post-filing money a program must have its order in the book within about 15 s of the EDGAR acceptance (the
incumbent trades at +16-35 s, exchange time). For the larger, pre-filing part of the reaction the source is the wire,
and the first takers move 1-15 minutes before the 8-K; there a program needs the wire text within seconds. A Mac in
Serbia polling public feeds with a few seconds of reaction does not have either: the public EDGAR feeds measured here
lag by 20-108 s (median 29 s) for the Atom feed and more for the others, and the free wire feeds are blocked (BusinessWire, GlobeNewswire) or stamped to the minute (PR Newswire).

## Live micro-test

Nothing here deserves a test with money. The only timing a program with public feeds can reach (EDGAR Atom feed,
about 29 s after acceptance) fails the pre-set rule (14 markets in two months, $134 at 50 USD per event before
competition), and the part that passes on paper needs the 8-K or the wire text within about 5-15 s, against incumbents
already trading at +16-35 s. With about 0.2 reachable fills a day in season, 50-100 USD on a test account would take
months to show anything, and a single wrong parse of an EPS line costs as much as 4-5 winning fills.

If the owner wants to keep the idea alive, the next step costs no money: during the December reporters (Polymarket
lists MRVL, OKTA, MDB, CRM, AVGO, MU ... for Dec 1-17) record, for each company, the acceptance time, the first moment
the 8-K text is readable by the fastest channel available on the Mac (Atom feed at 1 s, guessed accession URL for
self-filers, company IR page), and the book at that moment. Only if the text is readable within about 10 s of
acceptance in most cases AND a stale offer is still resting then in at least a quarter of the markets is a money test
worth specifying.

## Family B (operating numbers, descriptive)

46 events / 227 markets (segment revenue, bookings, MAU; fees 0.05 `finance_prices_fees` or 0), 181 with an 8-K.
Late part (162 markets): stale profit for all takers within 10 min $734 (CI 401..1,144) in 31 markets, 10 wallets, top three
79%; prepared order d = 5 s, S = 50: 11 markets, $87 (CI 27..163); 30 s: 5 markets, $30. Early part: 19 markets, $37 of
stale profit in total. Nothing here either; it is smaller than family A.

## Limitations

- Wire timestamps are not available from this sandbox at scale; `T_react` (first reaction print) stands in for them and
  can fire on pre-release drift (attack 1). The EDGAR anchor is exact but later than the wire in 84% of markets.
- The fill rule assumes we displace the taker who really took each stale print: an upper bound. Perfect knowledge of the
  direction: an upper bound, worst for non-GAAP markets.
- Live latency was measured on one Monday morning outside the earnings season, with a 3 s poll (10 s for the first few
  minutes), on general 8-Ks, from a US sandbox, not from Serbia; n = 14 Atom sightings. The per-company directory channel was
  measured on 12 filing(s) only.
- L2 archive coverage starts 2026-08-18, so the early part is barely checked against the book; the archive is CC BY-NC
  (research use only) and its own mirroring rules (`mirror_dropped`) were taken at face value.
- 30 markets without an 8-K (foreign filers) are excluded; the two non-EPS titles in the tag are included.
- The fee history before 2026-11-20 is not reconstructed (current rates used, sensitivity at 0.04).

## Ideas, not tested

- Guessing the next accession number of self-filing companies (their accession numbers are sequential, e.g. News Corp
  0001564708-26-000270 then -000271) and polling that filing's index URL directly; the filing files carry the acceptance
  second as their mtime. Could read the 8-K within seconds — a no-money latency test on the next 10 scheduled reporters
  would settle it.
- Resting offers on the losing side are what the snipers eat; the mirror image (a maker who cancels stale quotes on the
  release) is the defensive side of the same race and may matter more for anyone quoting these markets.
- Company investor-relations pages often post the release at the same second as the wire; polling them for the ~10
  scheduled reporters of a day is cheap and was not measured.

