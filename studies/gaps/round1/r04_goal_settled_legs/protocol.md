# RND1-04. Match lines settled by a goal

Common rules: `../COMMON.md`. Registry id RND1-04 (merges round-1 numbers 3 and 19).

## Question

After a goal settles a soccer line (total goals over k.5, both teams to score, a team to score), can the settled side
still be bought below 1 after the VAR window, in real size?

## Data

- Books. First the raw hour files that are still on disk from the football study
  (`data/soccer_follow_books/add2/extract/<tag>/raw/`, about 85 hours chosen by sha1 of the hour tag; third-party raw
  files, read only). If they hold fewer than 60 usable matches, further candidate hours of
  `data/soccer_follow_books/planned_hours.json` are fetched in its order under the common request rules, at most 40
  hour files, each deleted after extraction.
- Markets: gamma, closed markets included. Soccer markets whose question is a total goals line, both teams to score,
  or a team to score / team total line, linked to the match by the event. The executor writes the classification rule
  (slug and question patterns) into NOTES_IMPL.md before any book is read and lists what it could not classify.
- Goals, for the cross-check only: ESPN summaries the lab already has on disk (`data/gaps_sports_lag/`,
  `data/live_goals/`); for other matches the public ESPN endpoints and limits that `studies/gaps/sports_score_lag/`
  used, at most 40 matches.

## Rule (computable in real time from the book alone)

- Side: the side a goal can settle: "Over" of a total, "Yes" of both teams to score, "Yes"/"Over" of a team line.
- Event: the first moment t_b inside [scheduled start, scheduled start + 3 h] when the best bid of that side is 0.97
  or more. One event per market.
- Guard: at t_b + 180 s the best bid of the side must still be 0.97 or more; otherwise no trade (counted).
- Trade: at t_b + 180 s plus the 1 s sports delay, a taker buy of the side against displayed asks at or below 0.99,
  for 50 USD and for 500 USD. Second cap, for information: 0.995.
- Result: shares x [the side won at the official result] - cost - fee. Held to the result.
- Account of 200 USD: events in time order, 50 USD each, capital returns at the market's resolution time from gamma
  (scheduled start + 3.5 h when absent); an event is skipped while the capital is busy.

## Deciding numbers

- D1: the median best ask of the side at t_b + 180 s, over events that pass the guard and show any ask.
- D2: the median displayed depth in USD at asks at or below 0.99 at that moment.
- D3: the number of events that pass the guard.
- D4: the net result of the 50 USD rule over all events, losers included, with a bootstrap interval over matches.
- D5: USD a day for the 200 USD account, scaled from the processed hours to all candidate hours of the period.

KILL if D1 is 0.995 or more, or D2 is under 20 USD, or D4 is at or below 0, or D5 is under 5 USD a day.
CANDIDATE if none fires and D3 is at least 50. INCONCLUSIVE if D3 is under 50, or if in more than 20% of events the
book of the line shows no update in the 60 s around t_b + 180 s (the recording is too coarse to trust).

## Also reported

Asks and depth at t_b + 90, 300 and 600 s and their time-weighted mean until 5 minutes before the market closes; the
0.995 cap; the 500 USD order; every event where the side lost, with what happened; by line type; the share of events
matched to an ESPN goal that settles the line within 5 minutes of t_b, and the unmatched ones listed.

## What each outcome means

CANDIDATE: the rule runs on paper on live books for one weekend. KILL: the entry is closed.

## Traps

Line rules (90 minutes against extra time; abandoned or postponed matches). A line can trade at 0.97 without being
settled: every such case shows as a loser and stays in D4. A goal overturned after the guard is a full loss of the
ticket and stays in D4. A book recorded once a minute hides a short dip.
