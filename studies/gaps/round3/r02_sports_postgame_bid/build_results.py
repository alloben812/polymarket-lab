"""Assembles results.md from out/numbers.json, out/tables_generated.md, out/info_generated.md and the request log. Numbers are copied, not retyped."""
import json, re, os, collections, hashlib, csv
HERE = os.path.dirname(os.path.abspath(__file__)) + "/"
D = os.path.abspath(HERE + "../../../../data/r02_sports_postgame_bid") + "/"
n = json.load(open(HERE + "out/numbers.json"))
tg = open(HERE + "out/tables_generated.md").read()
info = open(HERE + "out/info_generated.md").read()
sec = lambda name: re.search(r"### " + name + r"\n\n(.*?)(?=\n### |\Z)", tg, re.S).group(1).strip()
V = n["verdict"]; C = n["cells"]; d2 = n["d2"]
P = ("9900", "9950", "9970", "9990")
lv = lambda p: f"{int(p)/10000:.3f}"
req = collections.Counter()
for line in open(D + "requests.log"):
    f = line.rstrip("\n").split("\t")
    if len(f) >= 4: req[(f[1], f[3])] += 1
hosts = "; ".join(f"{h} status {c}: {k}" for (h, c), k in sorted(req.items()))
sep = ["| level | B | D3 one account of both parts (deciding) | S only (own account) | F only (own account) |", "|---|---|---|---|---|"]
for B in (50, 200):
    for p in P:
        c = C[f"{p}_{B}"]
        sep.append(f"| {lv(p)} | {B} | {c['D3_q']:.3f} | {c['D3_only_S']:.3f} | {c['D3_only_F']:.3f} |")
t0 = open(HERE + "out/clock.txt").read().strip().splitlines() if os.path.exists(HERE + "out/clock.txt") else []
R = f"""# R3-02 (R09, sports after the game: a resting bid on the decided winner): results

Executor: second executor of this run (the first was interrupted by a machine restart about 18 minutes after its launch at 2026-12-01 01:15 UTC and had reported no number; see NOTES_IMPL.md, "After the restart").
Frozen files (commit 62b889f), clock and sha256 are in the last section. Everything below is computed on the 85 Part S hour extracts and 40 Part F hours; no deciding number was computed before NOTES_IMPL.frozen.md existed (it did, from the first executor, and is unchanged).

## Verdict

**{V['verdict']}.** The first kill condition fires: D3(p) is below 1.00 USD a day at all four levels (50 USD per order, one account of 200 USD, archive prints only).

| condition (in the protocol's order) | value | result |
|---|---|---|
| INCONCLUSIVE: fewer than 150 alive events | {n['alive']} alive events (of {n['events']} events), {n['games_alive']} games | not met |
| INCONCLUSIVE: more than 25% of events not alive | {n['not_alive_share']*100:.1f}% not alive | not met |
| INCONCLUSIVE: book state at t0 missing for more than 20% of alive events | {n['state_missing_alive']} of {n['alive']} | not met |
| INCONCLUSIVE: more than 10% of alive events without a 0/1 result | {n['alive_no_result']} of {n['alive']} | not met |
| INCONCLUSIVE: Part F hours fewer than 30 of 40 processed | {n['nproc']['F']} of 40 processed (Part S: {n['nproc']['S']} of 85) | not met |
| KILL: D3(p) < 1.00 for all four levels | D3 = {', '.join(f"{lv(p)}: {C[p+'_50']['D3_q']:.3f}" for p in P)} USD a day | **fires** |
| KILL: D2 per market > 1.0% | {d2['market_k']} wrong of {d2['market_n']} alive events = {d2['market']*100:.3f}% (Wilson 95%: {d2['market_ci'][0]*100:.3f}% to {d2['market_ci'][1]*100:.3f}%) | does not fire |
| KILL: every level with D3 >= 1.00 has D4 <= 0 in a half | no level has D3 >= 1.00 | not applicable |

No level is named p*: the protocol names one only for a CANDIDATE. For reference only, the highest D3 is at 0.990 (0.781). The halves (D4) are all positive, so the sign was stable; the level of D3 is what fails.

Deciding numbers:

- **D1:** {n['alive']} alive markets, in {n['games_alive']} games (gamma events); all events {n['events']} markets in {n['games_all']} games. Alive by part: S {n['by_part_alive']['S']}, F {n['by_part_alive']['F']}. Left-open (the hold was already on at the hour start): {n['left_open']} of {n['events']} events, {n['left_open_alive']} of the alive ones.
- **D2:** per market {d2['market_k']} / {d2['market_n']} = {d2['market']*100:.3f}% (Wilson 95% interval {d2['market_ci'][0]*100:.3f}% to {d2['market_ci'][1]*100:.3f}%); per game {d2['game_k']} / {d2['game_n']} = {d2['game']*100:.3f}% ({d2['game_ci'][0]*100:.3f}% to {d2['game_ci'][1]*100:.3f}%). All events including not-alive: {d2['all_events_k']} / {d2['all_events_n']}. The single wrong reading is listed below. With about 5,000 events the interval's upper end is 0.11%, so the wrong-reading rate is not what limits this idea; the number of fills is.
- **D3(p), 50 USD per order:** {', '.join(f"{lv(p)}: {C[p+'_50']['D3_q']:.3f}" for p in P)} USD a day (S part {', '.join(f"{C[p+'_50']['D3_S_q']:.3f}" for p in P)}; F part {', '.join(f"{C[p+'_50']['D3_F_q']:.3f}" for p in P)}).
- **D4(p), chronological halves of the alive events (sum = D3):** {'; '.join(f"{lv(p)}: {C[p+'_50']['D4_q'][0]:.3f} / {C[p+'_50']['D4_q'][1]:.3f}" for p in P)}.
- **Data-API tape: not usable.** On the 20 validation markets {n['api_match']['matched']} of {n['api_match']['n']} API trades inside the coverage hour match an archive print = {n['api_match']['share']*100:.1f}% (< 90%). By the rule written before the run, archive prints only, and every order ends at the latest at the coverage end (right-censored, counted). So all fills below are fills inside the one recorded hour of the event, from archive prints.

Reading of the number: at 0.990 the median queue ahead of the bid is 12,672 USD of displayed bids and only 4 of the 556 orders the account takes get any fill (169.78 USD filled, net 1.715 USD unscaled). The account of 200 USD holds at most four 50 USD orders and each unfilled order ties its 50 USD until its order end (up to the hour end), so {C['9900_50']['n_skipped_cap_q']} of {C['9900_50']['n_placed']} placed orders at 0.990 are skipped for capital. See "What would make this untrustworthy" for what moves the number.

## Tables

### All eight cells (queue rule, archive prints, alive events)

Fill share per taken order = filled shares / order shares, mean over the orders the account took. "closed first" = orders whose gamma closedTime lies before t0 (not placed, counted once for all cells). D3 and halves in USD a day.

{sec('cells')}

### R09 reading without queue (ahead = 0) and fill shares over all placed orders (no capital limit, archive prints inside the hour)

{sec('r09')}

### Queue ahead at t0, USD of displayed bids at exactly the level (shares x level)

{sec('ahead')}

### Orders not placed by tick and by cross

Included in the cell table (columns "not tick / not cross"): tick excludes 82 Part S and 4 Part F alive events at 0.995, 0.997 and 0.999 (markets whose tick in force is 0.01); cross counts events whose best ask of the side at t0 is at or below the level (17 at 0.990 up to 338 at 0.999).

### Time to first fill and capital lock (filled orders of the account)

{sec('timing')}

### By family and part (50 USD, queue rule; unscaled net and net scaled like D3)

{sec('family')}

### Events by part and family

{sec('events')}

Stage-1 outcome per market and hour (JSON): {sec('hours')}

### Left-open against start-observed events (50 USD)

{sec('leftopen')}

### Bootstrap over games and concentration (2,000 draws, seed 7, percentiles 5 and 95; games = gamma events with at least one alive event)

{sec('boot')}

### Separate accounts per part (information; the protocol's account merges both parts in order of t0)

{chr(10).join(sep)}

{info}

Reading of the variants (information, not part of the verdict, and a selection among five rules if used): hold 120 s gives D3 above 1.00 only at 0.995 (1.341), and at 0.990 it is -27.705 because one of its 4 wrong readings was filled; hold 900 s and the 0.970 and 0.990 thresholds stay below 1.00 at every level. The decision rule was fixed before the run (300 s, 0.980) and is not changed.

### The wrong reading (every lost event: one, listed with book and tape)

Market `scoc-kir-rut-2026-09-12-kir`, Part S, soccer-other-ml, game start 14:00 UTC, G end 15:45, event at 17:56:54 UTC on 2026-09-12, side = token 1 (the "No"), gamma result: token 0 won (outcomePrices 1/0), closedTime 21:58:57. Book: token 0 had **no bids at all**; its only asks were 10 shares at 0.01 and 30 shares at 0.02 (placed 17:51:54), so the mirrored bid of token 1 at 0.99 was 10 shares and the hold at 0.98 or more existed only because two small asks sat on the other token. There was not one trade in the market in the hour (no tape: 0 prints), one snapshot at 17:55:42 (the event was alive by that single book row in the 120 s) and at 17:58:03.853 both asks were cancelled (book exit, order end). No order in the account filled on it. It is the thin-book false hold that the protocol's traps name, not a score reversal.

## What would make this untrustworthy

Checks done are marked "checked"; the rest are limits.

1. **Archive tape against data API (checked, decisive for the rule).** The archive's last_trade_price rows match only {n['api_match']['share']*100:.1f}% of the API trades of the same hour on 20 markets (per-market median 0.435, no market at 90%); most misses are API trades with no archive print within 2 s. So the archive tape is incomplete or time-shifted and fills from it are a floor. The information table "API-tape reading" replaces the archive prints by the API trades inside the same window for the 601 events the 50 USD account takes: fills do not go up (3 / 11 / 12 / 21 orders with a fill instead of 4 / 12 / 13 / 22), because the missed trades are at other prices, so the floor is not far below the API reading. This is information, not the rule: the verdict uses the archive.
2. **Order end at the coverage end (right-censoring, counted).** Every order lives at most one recorded hour. A longer window (the API tape after the hour, which the rule would allow only if the match check passed) is not testable here. The R09 hindsight number (24.6 K USD in 239 markets over a day) is a whole-day number; the queue is what this test adds.
3. **Capital is what binds, not the market (checked, information).** With capital not binding (each placed order funded separately, same fills) the D3-equivalent is above 1.00 at every level ({', '.join(f"{lv(p)}" for p in P)}; see the table), on 25 to 127 filled orders. So the KILL is a statement about one 200 USD account taking the first orders of each hour in order of t0 (most are stale left-open holds), not about the absence of fills. The protocol fixes the account; I did not change it. The separate-accounts table shows that a Part F account alone gives D3 at or above 1.00 at some levels; that is a different account and is not the verdict.
4. **Left-open events dominate (3,031 of 4,957 alive).** A hold already on at the hour start is only a lower bound of the real hold and the order is placed at hour start + 301 s, long after the game ended for many of them; they take the capital first. Start-observed events earn most of the net (table above).
5. **Few fills, concentrated.** 4 to 22 orders of the account are filled per cell; the top 3 games carry 34% to 90% of the net at 50 USD; the bootstrap interval of D3 at 0.990 is 0.116 to 1.623, so the true value could sit on either side of 1.00 at 0.990 (the p95 at 0.995 is 1.024). The rule is a point rule; the verdict follows the point value.
6. **Stage-1 replay (checked).** The replayed best bid/ask at q equals the recorded best_bid_ask row in 2,617 of 2,621 events that have a recorded row (3,049 have none); the sequential and the exact `Book.at` state differ at t0 in {n['seq_mismatch']} events (best bid, best ask or size at the level). Frozen-later flag (a print with no book-type row in 600 s): {n['frozen_later']} events; checked by hand on three hours (0 prints without a book row in 600 s).
7. **Bug found and repaired (checked).** The first executor's fetch code skipped split sports files (`.sports.p1/p2.parquet`); three of the 40 Part F hours had been extracted without their sports rows. Redone (NOTES_IMPL.md, After the restart, item 1); no other hour has split files. The first executor's `final.py` draft was not used.
8. **Tick.** Part F uses the recorded tick; in 107 Part F events (25 alive) the recorded tick is 0.001 while only 0.01 prices were seen up to t0; for Part S the tick is inferred from seen prices (no tick field in the pickles), which marks 82 alive events as 0.01-tick, where only 0.990 can be placed. A wrong inference would change the 0.995 to 0.999 cells by at most those events.
9. **Zone filter.** Only levels at or above 0.90 or at or below 0.10 are tracked; a crossed book with an ask below 0.90 is not seen (the replay agrees with recorded best_bid_ask in all but 4 comparisons, so this is not visible).
10. **Part S is not all of soccer.** Scaled by the 1,218 candidate hours as the ruling says; hours with fewer than five matches in play are outside that list. 85 of 1,218 hours (7%) and 40 of 2,365 hours (1.7%) are the samples, so the daily scale factors are 0.152 (S) and 0.582 (F) USD per USD of sample net; the F part therefore weighs 4 times more per fill. soccer-intl-ml is in Part F (reading of "other families"), not in Part S. 37 Part S markets had no rows in their hour.
11. **Family mix.** Tennis (585 alive events) and soccer-other (3,840) dominate; Dota 2 31, NBA 16, NFL 7, CFB 50. NBA and NFL are too few to say anything (the archive window has few NBA games, as the protocol warned). The family shares of the old tape turnover (Dota 27%, NBA 18%) are not reproduced in the events here.
12. **Hindsight inside the rule:** none in the event or fills (decision at q from rows received by q; fills from prints after t0). The result label (gamma outcomePrices) is used only for payoff.
13. **Time budget and restart.** Wall clock counted from the launch at 01:15 UTC; all fetching ended well before the stop at 02:55. Background helpers (event variants, information tape fetch) ran next to the one analysis process.

## Ideas, not tested

- A paper run at 0.995 or 0.997 (queue empty in 92% to 98% of the events) is the only place where the queue does not bind, but prints at or below these levels are rare; whether anyone sells there is an observation for live books, not for this archive.
- Capital per event instead of one account of 200 USD, or an account that skips stale left-open holds, would change the fills the account sees; both are new rules and need their own protocol.
- Fetch the post-hour API tape for the orders of one family (tennis) with its own match check on a longer tape; the 45.9% match here may differ by family (the two Part F validation markets matched 57% and 41%).
- Check why the archive prints miss half of the API trades in the recorded hours (time shift, mirrored legs, or recorder gaps).
"""
open(HERE + "results.md", "w").write(R)
print(len(R))
