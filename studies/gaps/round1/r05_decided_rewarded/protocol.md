# RND1-05. Decided by the rules but still quoted for rewards (taker leg)

Common rules: `../COMMON.md`. Registry id RND1-05 (merges round-1 numbers 12 and 18).

## Question

How often does a rewarded market keep resting quotes after its deciding number is public, and how much could a taker
take from the quotes left on the losing side?

## Data

- Reward snapshots and minute tables of 26-29 November (`data/rewards_yield_map/`).
- Order-level books of the labelled markets after their decided time: the extracts on disk if they hold full depth;
  otherwise hours fetched again under the common request rules, rewarded categories only, at most 80 hour files, each
  deleted after extraction.
- Gamma: `endDate`, `eventStartTime`, `resolutionSource`, `umaResolutionStatus` and the rules text.
- Decided time, by family, from a public source as of that minute:
  (i) daily temperature at a station: the observation series the lab used in `studies/gaps/weather_observation_gap/`;
  decided when an observation makes the bucket impossible or certain by the market's own rule, or the local day ends;
  (ii) economics numbers: the release second from the lab's calendars, decided at release + 60 s, only where the
  published number is on disk in the lab's studies;
  (iii) index or price "at time T" markets: decided at the publication time named in the rules, only where the
  published value can be read from a public archive without a login;
  (iv) every other family is not labelled (counted). A passed `endDate` alone is not a label.
- The label never uses the settlement. `outcomePrices` is used only afterwards, to score.

## Rule

- For a labelled market, from the decided time until the market closes or leaves the reward list: the takeable depth
  is the displayed ask depth of the labelled winner at prices at or below 0.985 (the stored token's book, mirrored
  where needed), in the band or outside it (flagged).
- Evaluation times: the decided time + 5 s (6 s where the market has the 1 s delay), then every 60 s. Depth counts
  only if it was displayed continuously for the preceding 5 s. A price level that was taken counts again only after it
  disappeared and came back.
- Taken value of a level: size x (1 - price) - fee if the label agrees with the settlement, and - size x price - fee
  if it does not.

## Deciding numbers

- D1: the net taken value in USD a day over 26-29 November.
- D2: the share of the gross taken size (USD) that sits in markets where the label disagreed with the settlement.
- D3: the number of rewarded market-days with a label and at least one takeable level, scaled to a month (x 30 / 4).

KILL if D1 is under 10 USD a day, or D2 is over 30%, or D3 is under 50 a month. CANDIDATE if none fires.
INCONCLUSIVE if fewer than two of the families (i)-(iii) could be labelled, or order-level books are missing for more
than half of the labelled market-days.

## Also reported

By family; the size distribution of takeable levels; in-band against out-of-band; how long a takeable level lives;
the number of rewarded market-days that stay listed after the decided time and their pool in USD a day (the base of
the maker leg, which is not run here).

## What each outcome means

CANDIDATE: a paper taker on live books for the labelled families. The maker leg (quoting around the known value) is
a separate protocol and needs a funded check that rewards are paid after the event ends.

## Traps

Look-ahead in the label. Time zones of stations and releases. Index revisions. Tiny depth. The model's own Fear and
Greed loss is one case, not a sample.
