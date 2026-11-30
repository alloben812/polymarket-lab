# PROGRESS

Start (date -u): Mon Nov 30 20:48:50 UTC 2026
Protocol sha256 at start: 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb (matches)

## Done
- step 1 hashes

## Running in background
(none)
- step 2: new reward snapshot 2026-11-30T20:49:19Z..20:53:52Z (61 pages x 500, last page all rate 0), saved
  data/rewards_yield_map/reward_markets_2026-11-30T204919Z.json (+ reward_markets_new.json copy, .meta.json).
  s1_universe.py -> params.json, candidates.json (1,399 markets with rate >= 20 on some day).
- step 3: s2_gamma.py running/ran -> gamma.json
- step 4/6 phase A (download + extract): driver_fetch.py started 20:54:55 UTC (date -u), 2 hours in flight.
  Stop: pkill -f driver_fetch.py ; resume: cd studies/gaps/rewards_yield_map && nohup python3 -I driver_fetch.py &
  Done hours: data/rewards_yield_map/ext/<tag>.done.json ; log data/rewards_yield_map/fetch.log
