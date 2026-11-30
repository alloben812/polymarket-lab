# Addendum 1 to the rewards yield map: larger accounts

Written by the coordinator session on 2026-11-30 at 21:26 UTC, while the main run was still computing and before the
coordinator had seen any reward share, fill, markout or account number of this study (only download and build
progress lines). `protocol.md` is not changed (sha256 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb).
From the commit that carries this file the addendum is frozen.

## Why

The owner asked whether the size of the account limits what the study can find: the main protocol decides for a
200-dollar account, and that size was taken from the first plan, not from the market. In this program size matters in
three ways. Each market has a minimum quote size, so 200 USD holds one to ten markets at a time. A market-day that
earns less than 1 USD is paid nothing, and a small quote in a small pool is usually below that line. And the reward
is a share of the in-band score, so while the account is small against the resting depth, dollars grow with capital.

## What is added

Three more accounts: 1,000, 5,000 and 20,000 USD. Same data, same universe, same choice and reporting periods, same
placement and the same excluded families as the main protocol fixes on the choice period (they do not depend on the
account size). Nothing of the main run is recomputed or changed.

- Universe: unchanged (rate at least 20 USD a day, minimum two-sided quote at most 200 USD). On the 27 November
  snapshot it holds 8,791 of the 8,802 rewarded markets and 141,067 of 144,132 USD a day of pools; the 11 markets with
  larger minimums are not added.
- Size in a market: the minimum size times an integer m >= 1, chosen when the account enters the market as the
  smallest m at which the estimated reward of a full day at that size (rate x share at that minute with our quotes
  in, by the main protocol's formula) is at least 2 USD. m may not make the reserve of one market exceed 20% of the
  account. If the largest allowed m does not reach 2 USD, the market is skipped. m is kept while the market stays in
  its slot.
- Filling free capital: as in the main protocol, greedily by estimated reward per reserved dollar at the chosen m,
  markets with unpaired inventory first; reserve per market = m x minimum size x 1 USD; no compounding.
- Fills: partial. A qualifying print (model P: strictly through our price; model O: also at our price) fills
  min(remaining quote size on that side, size of the print). Inventory, pairs, marks, settlement and the end mark per
  share, as in the main protocol. The 1-dollar rule per market per UTC day.
- Share: Q_us / (Q_us + C) with our full size, so the account dilutes its own yield where it becomes a visible part
  of the in-band score; the largest share of a market's score held by the account is reported.

## Verdict (one per account size, same wording as the main protocol)

CANDIDATE: reporting-period net positive under both fill models and reward after the 1-dollar rule at least 1 USD a
day. NO EDGE: net negative under both fill models, or reward below 1 USD a day. INCONCLUSIVE: anything else. The
universe-wide test of the main protocol (t above 2 by event on at least 100 market-days under model P) is taken from
the main run and must hold for a CANDIDATE.

## Reported for each account size

Dollars a day and percent a day on the account, reward and fill result separately, capital in use (mean and peak),
markets and market-days quoted, share of market-days under 1 USD, fills and pairs, worst day, the largest and the
median share of a market's in-band score held by the account, the same on the choice period for reference. One
table that puts the four account sizes side by side.

## What this cannot tell

Everything the main protocol lists, and one thing more: a larger resting quote is more visible, and how other makers
and takers react to it is not in recorded data. The larger the account, the more this matters.
