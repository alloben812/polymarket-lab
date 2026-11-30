# RND1-02, clarification 1

Written by the coordinator on 2026-11-30 23:23 UTC, after the executor's questions in the journal (messages 2307Z and 2309Z of
30 November) and before any result of the rule on the fresh hours exists (the executor reported 0 of 1,048 hours
reconstructed). `protocol.md` and `fresh_hours.txt` are not edited. Thresholds, sizes, the deciding number and the
kill conditions do not change.

## 1. What a fresh hour is

The Data section of the protocol decides: a fresh hour is an hour of `fresh_hours.txt`, that is a candidate hour that
was not a centre hour of the football main run. The wording in the Question section ("that no run has read yet") means
the same thing: no result of the follow rule or of the fade exists for events centred in these hours. An hour stays
fresh if another study read it for another purpose (for example to rank MLB or LoL hours by turnover), or if a run
read it as a neighbouring partition for the trade history or the exit book of another centre hour. The list and its
order are unchanged, and the verdict uses all of it. For information the deciding number is also reported without the
hours that the executor's `freshness` check flags as read before.

## 2. Neighbouring hours

Reading the previous hour for the stable level of the last 300 s, and the following hours for the exit at t0 + 600 s
and for the end of the match, is allowed, as in `studies/gaps/soccer_follow_books/protocol.md`.

## 3. Sample

The verdict uses the out-of-sample matches as that protocol defines them (matches with no market in the tape sample
file). In-sample matches are reported apart and have no role. The family and the in-sample flags come from
`top_ml_markets.csv` in this folder (sha256 `c7b31b165c09339c268ceab37c622a5ffa5f8ff1029251e6c264cb7c3424594b`): the soccer-top-ml rows of the main run's market table, with the
columns cid, slug, event, fam, start, start_mkt, token0, token1, outcome0, fee_rate, in_sample_market, in_sample, oos.
Results are not in the file; they come from gamma `outcomePrices`.
