# Live measurement of liquidity rewards (plan item 6.4)

Rules written by the coordinator on 2026-12-01 before any live order and before the reworked program was accepted.
They are frozen by the commit that adds this file. A change is a new version with a date and a reason; the old text stays.

## What is measured

Three questions that public data and the paper quoter cannot answer:

1. Does the venue credit the listed daily reward to a small new account that keeps a minimum two-sided quote in the band?
2. How does the credited amount compare with the per-minute estimate by the formula of the documentation?
3. How often is a visible minimum quote filled, and what does a fill cost at the exit price?

This is a measurement of the venue's behaviour. It is not a test of a strategy and its result is not a profit claim.

## Preconditions (all of them)

- The owner's explicit word for this measurement, and the owner's number for the loss limit.
- The account is funded and the connection check of plan item 6.1 has passed (at most 3 USD).
- `pilot/exp_rewards.py` in the version that enforces the worst-case cap, with an independent review that ends in PASS
  and the coordinator's acceptance recorded in HANDOFF.
- Live orders are sent only from the owner's computer. No other live program runs on the account.
- Key handling as in `pilot/OPERATOR.md`: the key stays in its local file; it is never shown, logged or committed.

## Money

- Worst case of the session: at most 30 pUSD, enforced by the program as a constant (sum over markets of the larger
  side's cost). If the owner names a smaller number, the session is planned to that number. A larger number needs a new
  program version and a new version of these rules.
- The limit of the whole experiment (60 EUR) is unchanged and includes this measurement.
- The program does not sell. Positions left at the end are reported with their exit prices; what to do with them is
  the owner's decision. A sale needs the owner's separate word (a sell order may need an on-chain approval).

## Which markets (chosen by the lab at the launch minute T0, not by the operator)

- Source: the current paper basket of the other window (`latency/codex-status.json`, block `reward_candidates.basket`)
  in its last snapshot before T0, not older than 15 minutes, and the creation time of each market from public data.
- Eligible: the market passes every check of the program in a dry run at T0 (on the reward list with a rate of at
  least 50 USD a day; ends 7 or more days later; not sports, esports or temperature; adjusted spread at most two
  bands; the minimum quote fits the caps).
- Market A (the phenomenon): the youngest eligible market whose others' in-band score is zero at T0. If none is
  younger than 24 hours, the youngest eligible one is taken and the report says so.
- Market B (the control): an eligible market older than 72 hours with others' score above 10, the one with the
  largest reward rate.
- Market C: only if the worst case of A and B leaves room: the next eligible market by the basket's
  reward per collateral.
- At most one market per event. At most 3 markets. The sum of worst cases at the dry-run prices stays within the cap.
- Before the first live order the journal gets: T0, the condition ids, the snapshot commit, each market's age, rate,
  band, minimum size, others' score, and the dry-run output. Markets are not replaced during the session.

## Session

- One session. It covers the rest of the UTC day of T0 and the whole next UTC day, then stops (at most 48 hours;
  the program's own limit is 50).
- The other window is asked to keep its paper estimate for the same markets and minutes (models P and O).
- Credited amounts are read with the program's report at about 01:00 UTC and 13:00 UTC after each UTC day boundary,
  and once more 24 hours after the last boundary.

## Stop (besides the program's own stops)

The owner's word; the operator cannot confirm cancels; two failed reads of open orders in a row; the venue changes
the reward rules during the session.

## Decision rule (written before any data)

Unit: a market-day with at least 60 quoted minutes in band and a formula estimate of at least 1 USD (the venue's
minimum payout). Ratio = credited by the venue / the program's per-minute formula estimate, pooled over the units.
INCONCLUSIVE conditions are applied first.

| Verdict | Condition |
|---|---|
| INCONCLUSIVE | the pooled estimate is under 3 USD; or the credited amount cannot be read; or the session ran under 2 hours |
| CONFIRMED | pooled ratio at least 0.70, and for market A alone at least 0.50 |
| REFUTED | pooled ratio under 0.30 in the reading taken 24 hours after the last day boundary |
| PARTIAL | everything else |

Reported without a verdict: every fill (time, side, price, size, minutes since the quote was placed); its value at
+5, +30 and +120 minutes by the best bid of the bought side for the position's size and, separately, by the
midpoint; fills per quoted market-hour next to the paper fills of the other window for the same markets and hours;
minutes in band on both sides, one side, none; the others' score minute by minute for market A (how long the band
stayed empty after a visible quote appeared).

## What the measurement does not decide

Whether quoting new markets is profitable; how it scales; whether to watch market creation automatically. After
CONFIRMED the next step is a week of paper against live on the same markets and the risk matrix with the owner.
After REFUTED the reward lines of the registry (R01, R02, R15) are closed for a small account.
