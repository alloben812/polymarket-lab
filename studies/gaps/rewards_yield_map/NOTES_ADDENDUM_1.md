# Addendum 1: implementation notes

Written by the executing agent on 2026-11-30 at 22:02 UTC (`date -u`; start of the task 21:55:02 UTC), after the
reproduction of the 200-USD account of the main run and the partial-fill check at m = 1, and BEFORE any account of
1,000, 5,000 or 20,000 USD, any 200-USD account under the addendum's size rule, and any stress variant was run or looked at.
`addendum_1.md` (sha256 bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5) is not edited; protocol.md,
results.md, audit.md, audit/ are not edited.

## Code and data
- `add1_sim.py` (one file; `python3 -I add1_sim.py <proc> <nproc> <jobset>`, two processes). It reads the main run's
  per-minute tables `data/rewards_yield_map/build/min_<day>.s<j>.parquet` (half band only: columns `qbh qah in_*h sh_*h sh0_h`),
  the prints `build/prints_<day>.s<j>.parquet` (the main run keeps them there: venue time in ms, YES price in 0.001, size in
  shares, `bidside`), the mids, gamma, the universe file of the main run (family, competitors' median per market-day).
  Results per run: `data/rewards_yield_map/add1/job_<name>.json`.
- Placement = half band, excluded families = mentions, ornn-gpu, soccer-other-futures: read from `out/verdict.json` of the main
  run (fixed on the choice period; they do not depend on the account size, as the addendum says).
- Nothing of the main run is recomputed: no replay, no new books.

## Reproduction of the 200-USD account of the main run (done before this file was written)
Extended code, rule "main" (m = 1, reserve = minimum size x 1 USD, no 2-USD rule, no 20% cap), full fills:
report period P +163.649 USD a day (reward 189.594, fills -25.945, 48 fills, 10 markets, 16 market-days), O +162.049;
choice period P +103.120, O +101.320. These equal `out/account.json` of the main run to the cent (163.65 / 162.05 / 103.12 / 101.32).
The print reconstruction (my per-half-minute index from the print file) agrees with the main run's per-half extremes
`minbid0/1` in all 7,312,320 (report) and 6,042,240 (choice) market-minute halves (0 mismatches).
With partial fills at m = 1 (rule "main"): report P +159.42 / O +165.81, choice P +103.90 / O +102.10. These two runs are the
only partial-fill numbers seen before this file was written.

## Choices (where addendum_1.md leaves room)
1. Share at a larger size. The stored share s (at the minimum size) is Q_us / (Q_us + C). C does not depend on our size
   (it is computed on the book without our quotes; the size cutoff of the adjusted midpoint is the market's minimum size, which
   our quote meets at any m), and Q_us is linear in our size. So the odds scale by the multiple: share(x) = x s / (x s + 1 - s),
   x = quote size in minimum sizes. This is exact for the "both sides", "bid only" and "ask only" shares alike, so no replay is needed.
2. The 2-USD rule: at the minute the account considers entering a market, m = smallest integer >= 1 with
   R x share(m) >= 2, share(m) from `sh0_h` (share at t_m with both quotes in); allowed only if m x msz x 1 USD <= 20% of the account;
   otherwise the market is skipped at that minute (it may qualify at another minute). m is kept while the market stays in its slot
   (a market with stashed unpaired inventory keeps its m when it comes back). The rule applies to all four sizes including 200 USD
   ("200 under the addendum rule"); the frozen main account (m = 1, no cap) is kept as a separate column ("200, main rule").
3. Ranking: unpaired inventory first, then R x share(m) / (m x msz) from the same minute; reserve m x msz; used capital =
   reserves of held markets + locked cost of stashed inventory; free capital filled greedily, as in the main run.
4. Partial fills. A quote of size S = m x msz per side is posted at the start of each minute and refreshed every minute (as the
   main run). Within a minute each qualifying print (P: bid-side print strictly below our YES bid / ask-side print strictly above
   our YES ask; O: also at our price) takes min(remaining quote, print size), in two halves of the minute as in the main run (half 0
   fills before the reward sample). A side with remaining size > 0 after half 0 still scores and can fill in half 1.
   Fills are taken at our price. Inventory: after a fill the account holds the unpaired quantity; the next minute it quotes only the
   closing side, of size min(S, unpaired quantity) (reduce-only; the main run had exactly this, the inventory always being one full
   size). The side that was filled stops being quoted from the next minute, even if part of it was still resting (a deviation from
   keeping it, chosen to keep the main run's rule "one side to close the pair"). Pairs = shares matched against opposite inventory.
5. Share for partial remainders. With both sides live at different remaining sizes the Q_us is the main run's rule
   (inner midpoint: max(min, max/3); outside [0.10, 0.90]: min) on the remaining sizes; the split of Q between the two sides is not
   stored, so the two quotes are taken as equal in weight (half band is symmetric about the adjusted midpoint). Inner is taken from
   the raw best prices of the minute. This approximation only enters minutes with a partly filled side next to a live other side.
   With full-size live quotes the stored share is used without any approximation.
6. Fill valuation, marks, settlement, end mark, 1-dollar rule per market per UTC day, mid-day drops, family exclusion: the code of
   `s5_sim.py` (copied, not imported; the file runs its whole study at import).
7. Reported shares of the in-band score: over every market-minute in which the account has a live quote with positive share
   (minute basis, not market-day basis): the largest, the median and the 90th percentile. Capital in use = mean over every minute of
   the period of reserves + locked inventory cost; peak = largest minute.
8. Verdict: addendum wording on the account's reward and net under both fill models (partial fills), reporting period; the universe
   condition (t above 2 by event, at least 100 market-days, model P) is taken from the main run (t 3.65, 2,539 market-days).
   The main run's own verdict is INCONCLUSIVE because of the recording-gap check, which the addendum does not change; the
   addendum's wording is applied as written and this is said in the results next to it.
9. Stress variants (separate table, marked as defined by the audit, not part of the frozen addendum), for all four sizes under the
   addendum rule, partial fills, reporting period, both models:
   (a) "thin": a market-day whose median competitors' score (`comp_med` of the main run's universe file, over valid sample
       minutes) is below 10 or missing is not eligible (rows removed, as in the audit);
   (b) "adv" pick-off: when the account is flat and quotes both sides in a market, the first time in that market-day, the side
       with the larger loss judged at settlement or the end mark is filled once, in full (S), at our price, at once; no reward in
       that minute (audit finding 11, `audit/a8_account.py` mode `adverse`); the 120-minute-mid judgement (`adv120`) is run as a second
       version;
   (c) both (a) and (b);
   (d) "inlist": only markets present in the reward snapshot of 2026-11-30 (`reward_markets_2026-11-30T204919Z.json`; audit finding 12, mode `in_new`).
   Test of my pick-off code: the 200-USD main account (m = 1, full fills) with the same stresses must give the audit's figures
   (thin P +66.2 / O +54.4; adverse P +15.2 / O +16.1; both P -6.6 / O -4.5; in list P +115.4 / O +112.9).
10. Exploratory, not in the frozen addendum and labelled so: accounts of 50,000 / 100,000 / 250,000 USD (same rule) to find where the
    percent a day halves, if the clock allows.
11. Processes: two worker processes, each loading one period at a time (about 0.7 GB); no network.
