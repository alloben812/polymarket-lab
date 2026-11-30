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
- NOTES_IMPL.md written ~20:59 UTC (before phase B).
- pilot: fetch+extract 32 s per hour (~500 MB), build shard 0 of 10 hours 75 s; gate valid 98%; print side ok.
- phase B started 21:00:07 UTC: driver_build.sh 0/1/2 (waits for each day's hours). Stop: pkill -f driver_build.sh;
  pkill -f s4_build.py. Resume: rerun ./driver_build.sh <j> for j=0,1,2 (done days skipped). Logs build_s<j>.log.
- 21:01 build OOM (memory limit); s4_build loads 4 sub-chunks per shard; restarted 21:02. Day 26 built (all 3 shards).
- s5_sim.py (variants, account, map, checks) written and code-tested on day 26 only (15 s). Run after all days built:
  cd /tmp && python3 -I /home/user/polymarket-lab/studies/gaps/rewards_yield_map/s5_sim.py > data/rewards_yield_map/sim.log
- s6_tapecheck.py fetch|compare (Data API check, run after all md files exist); s7_wallets.py (information line).
- 21:11 UTC: days 26, 27 built (3 shards each). s7_wallets.py running in background (data-api, 1 req / 2 s).
- 21:27 all builds done; 21:29 s5_sim.py main run; tape check fetched (41 requests) and compared; wallets done.
- results.md written. Verdict INCONCLUSIVE (recording-gap check fails under the pre-written rule; all other CANDIDATE
  conditions hold). No background process left running. End: Mon Nov 30 21:32:55 UTC 2026, protocol sha256 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb.
