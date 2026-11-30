#!/bin/bash
# Main run phase B: shard worker j builds days in order once all hours of a day are extracted.
# usage: driver_build.sh <shard>   (3 shards). Stop: pkill -f driver_build.sh; pkill -f s4_build.py. Resume: rerun
# (a day with qc_<day>.s<j>.json is skipped). Log: data/rewards_yield_map/build_s<j>.log
J=$1; R=/home/user/polymarket-lab/data/rewards_yield_map; H=/home/user/polymarket-lab/studies/gaps/rewards_yield_map
for D in 2026-11-26 2026-11-27 2026-11-28 2026-11-29 2026-11-30; do
  [ -f $R/build/qc_$D.s$J.json ] && [ $D != 2026-11-26 -o -f $R/build/full26.s$J ] && continue
  N=24; [ $D = 2026-11-30 ] && N=5
  while [ $(ls $R/ext/$D"T"*.done.json 2>/dev/null | wc -l) -lt $N ]; do sleep 10; done
  (cd /tmp && python3 -I $H/s4_build.py $J 3 $D >> $R/build_s$J.log 2>&1) || { echo "FAIL $D" >> $R/build_s$J.log; exit 1; }
  [ $D = 2026-11-26 ] && touch $R/build/full26.s$J
done
echo "END" >> $R/build_s$J.log
