# Live measurement of liquidity rewards: addendum 1 (2026-12-01)

Written by the coordinator before any live order. `protocol.md` of this folder is not changed: its markets, its
session, its money limits and its decision rule stay as they are. This addendum adds a second reading of the same
session's data and one check before the start. It needs no extra order and no extra money.

Reason: synthesis round 3 (registry RND3-02 and RND3-03) raised two points that the first text did not cover.

## 1. Second reading: how the venue splits a day's pool

The documentation normalises every minute's score among the makers present in that minute and then splits the day's
pool by each maker's sum over the day. If that is what the venue does, a maker who is alone in the band for part of
a day in which nobody else scores at all is credited more than "rate / 1440 x share" per minute: minutes in which
nobody scores do not count against him. The lab's models (the reward map, the paper quoter, R4-01, the program's
own estimate) all use the per-minute reading.

For every market-day of the session two estimates are computed from the recorded minutes:

- MINUTE: the sum over the program's quoted minutes of rate / 1440 x own share (the program's estimate).
- EPOCH: rate x (sum over minutes of own share) / (number of minutes of that UTC day in which anybody scored, own
  minutes included). The minutes outside the session are taken from the other window's record of the same market;
  where that record does not cover the whole UTC day, EPOCH is "unknown" for that market-day.

Deciding number of this reading: credited / MINUTE on the market-days where EPOCH is known and EPOCH / MINUTE is at
least 1.5.

| Reading | Condition |
|---|---|
| INCONCLUSIVE | no such market-day; or the credited amount cannot be read 24 hours after the day boundary |
| EPOCH | credited / MINUTE is at least 1.3 and the credited amount is within 20% of EPOCH |
| MINUTE | credited / MINUTE is between 0.70 and 1.15 |
| UNCLEAR | everything else |

The session is not run differently because of this reading: quotes stand as `protocol.md` says. A session built to
stand only for short windows is a different measurement; it needs its own rules and the owner's separate word. The
documentation says the programme discourages "blatantly exploitative" behaviour; the lab does not design a session
around a loophole.

## 2. Order format of the chosen markets

New markets outside sports are created in a newer order format (observed on 2026-12-01: 74 of the 100 newest
markets). Before the session:

- the format of every chosen market is read from its public record and written to the journal with the other
  launch facts;
- an offline check with a throwaway key must show that the program's client signs an order for that format the way
  the documentation specifies (no order is sent in this check);
- if the check fails for a format, markets of that format are not eligible: market A is then the youngest eligible
  market of a format the client signs, and the report says so.

A market whose quotes are accepted by the venue but credited nothing while the per-minute estimate is at least
3 USD is reported apart with its format: it counts toward the verdict of `protocol.md` as written.
