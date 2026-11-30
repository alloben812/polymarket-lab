## Deep dive: the ten families with the most stale money standing after 5 s

Numbers are per week unless stated; "UB" = upper bound of one 50 USD order at 5 s (+ taker delay); "ref60" = the same
with the 60 s reference; "rule" = real-time rule, 50 USD, 5 s, both halves together. Clusters = independent events.

1. **Tennis match winner** (`sports_tennis_moneyline`; ATP/Challenger/ITF in play). Information: points, breaks and
   sets during the match, read from slugs and questions of the top clusters (e.g. Maxted vs Mitsui, Roncadelli vs La
   Serna, ITF matches). A public real-time source of every point does not exist for these tournaments at the needed
   speed (the lab measured free score feeds 15-113 s behind the market). 2,186 clusters a week; the largest cluster
   carries 1.5% of the stale stock, the top two 3.0%, so it is not one event. UB 11,401 USD (5.17 USD per event),
   ref60 2,406 USD. Stale stock at 2 s is 52% above t0 (grows). Rule +216 USD, intervals cover zero in both halves.
2. **BTC 5-minute up/down** (`crypto_updown_5m_btc`). Information: the BTC price inside the window. Public source:
   exchange feeds (Binance) in real time, but the lab's earlier studies found the book absorbs a Binance move in about
   0.5-2 s and the settlement average is about 5 s behind. 364 clusters; top cluster 1.5%. Reference is the
   resolution for 100% of events (the window ends within 10 minutes), so every ask on the winning side counts as
   "stale": UB 7,497 USD (20.53 USD per event), ref60 1,917 USD; rule -221 USD.
3. **Alt-coin 5-minute up/down** (ETH, SOL, XRP, DOGE, BNB, HYPE). Same mechanism, thinner books. 822 clusters, top
   cluster 0.6%. UB 13,435 USD, ref60 2,291 USD; rule -1,234 USD (early -1,124 with interval below zero).
4. **Football (soccer) match result** (`sports_soccer_other_moneyline`, all leagues other than the US ones; win/draw
   markets of the same match move together). Information: goals, red cards, game time. Earlier lab work: free goal
   sources are 5-15 s behind the market. 4,293 clusters; top cluster 4.6% (Kocaelispor vs Fenerbahce 21 Nov). UB
   22,075 USD (3.75 USD per event), ref60 2,192 USD; 44% of the stale stock is gone in 1 s, 53% in 2 s; rule
   -1,364 USD (early interval below zero).
5. **Counter-Strike 2** (`esports_cs2`, PGL Major Singapore week). Information: rounds and maps in play; official
   streams run with a delay, so no public source is faster than the book. 1,737 clusters, top cluster 5.4%. UB
   11,848 USD, ref60 2,478 USD (largest ref60 family); 19% gone in 1 s; rule -609 USD.
6. **US college basketball winner** (`sports_cbb_moneyline`). In-play scoring. 1,120 clusters, top 2.2%. UB 6,095 USD,
   ref60 1,250 USD; stock grows with delay; rule -80 USD.
7. **NFL winner** (`sports_nfl_moneyline`). Touchdowns and turnovers; 124 clusters a week (one Thanksgiving and one
   Sunday slate), top cluster 20%, top two 39% (Bears vs Lions 26 Nov, Giants vs Colts 29 Nov). UB 387 USD; rule
   +184 USD with intervals covering zero (late [-283, 1,583]).
8. **Dota 2** (`esports_dota2`, game winner and handicap markets). Information: kills and objectives in play. 415
   clusters, top cluster 12%, top two 22%. UB 3,207 USD, ref60 518 USD. Rule: early +27 USD [-733, 785], late
   +1,272 USD [243, 2,460] with 97 fills; the late result holds at every delay and is largest at 30 s (+1,720 USD),
   median P&L per fill +0.89 USD, wins 48%, five fills carry 76% of the late profit, and the 9 late triggers whose
   market resolved inside the hour lose 17 USD at resolution. This is a trend-following result in live Dota, not stale
   orders, and with about 112 delay-family tests a single positive interval is expected by chance. Weak.
9. **US college football winner** (`sports_cfb_moneyline`). 493 clusters, top 29%, top two 40% (Rice vs Temple 19 Nov).
   UB 1,247 USD; rule -4 USD.
10. **Football totals** (`sports_soccer_other_total`, over/under goals). Goals move the line at once. 1,500 clusters,
    top 7.5% (Arsenal vs Manchester City O/U 3.5). UB 8,967 USD, ref60 812 USD; rule -1,726 USD, interval below zero
    in both halves.

Common pattern: all ten are markets with continuous in-play information; none has a public real-time source that is
faster than the book; the upper bound is spread over thousands of small events (2-20 USD per event for a 50 USD
order even with perfect hindsight), and the only rule that does not use hindsight loses or is indistinguishable from
zero.

Single-shot information families, for contrast (stale profit gone in 1 s / 2 s; UB 50 USD at 5 s per week; rule):
weather highest temperature 98% / 99%, 548 USD, -984 USD; weather lowest temperature 97% / 98%, 39 USD, -61 USD; AI
(leaderboard and release markets) 96% / 97%, 204 USD, -541 USD; geopolitics 79% / 78%, 34 USD, -328 USD; elections
66% / 66%, 70 USD, -216 USD; world 63% / 70%, 40 USD, -146 USD; mentions 66% / 62%, 4 USD, -38 USD; macro economy
38% / 58%, 168 USD, -69 USD; Fed 90% / 95%, 1 USD. Post counts (tweets) 24% / 22%, 476 USD, +23 USD (98 triggers,
interval covers zero).

## Data quality

- Hours: 240 of 240, files 4,661, failed 0. Receive lag (receive time minus venue time) median of file medians 4 ms,
  median p99 50 ms, worst file p99 397 ms. Gaps between consecutive best-price messages longer than 10 s in the big
  categories (sports, crypto, esports, weather, elections): 66 in 240 hours, longer than 60 s: 12.
- Book replay vs recorded best prices: full match at t0 and t0 + 5 s on 98.4% of 73,765 checked events.
- Cross-check with the Data API tape (`trades?condition=`), 20 markets drawn with seed 20261130 among markets with at
  least 20 recorded prints: 13 markets overlap in time and all 13 match to within 0.3% on notional (median ratio
  1.000) and print counts are equal; 7 markets have no overlap (the API tape of those markets has no rows in the
  sample hours although the recording shows prints; one of the seven ids ends in 30 zero digits, which points to a
  malformed market id in the recording). Output: `out/crosscheck.json`.
- Metadata: every market with an event or trigger has a slug; split categories (`.p1/.p2`) were merged before use.

## Live micro-test

Nothing here deserves a live test with money. The single formal pass (Dota 2 follower, late part) is not a stale-order
effect and does not hold in the early part. If the coordinator wants a zero-money forward check, the rule is fixed
here and must not be tuned: on Dota 2 game-winner markets, when two trade prints within 3 s are both at least 0.05
away from a mid that was stable (range <= 0.02) for the 30 s before, wait 5 s after the second print, then buy up to
50 USD of the outcome in the move direction at or below the trigger price + 0.01 with a fill-and-kill taker order;
mark at the mid 10 minutes later. Paper-log at least 150 filled triggers (about one week: the sample had 360 triggers and 213 fills in ten days) and
stop at the first of: 150 filled triggers, or a cumulative paper result below -150 USD. Pass only if the result is
positive with a cluster-bootstrap interval above zero.

## Extension (labelled; not pooled with the main table)

EXTENSION_PLACEHOLDER
