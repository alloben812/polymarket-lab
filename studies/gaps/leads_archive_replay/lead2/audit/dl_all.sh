#!/bin/bash
# Download the audit hours one after another (one file in flight).
A=/home/user/polymarket-lab/studies/gaps/leads_archive_replay/lead2/audit; D=/home/user/polymarket-lab/data/leads_archive_replay/lead2/audit
for T in $(python3 -I -c "import json;print(' '.join(json.load(open('$D/hours.json'))))"); do
  DAY=${T:0:10}; HH=${T:11:2}; mkdir -p $D/raw/$T
  [ -f $D/raw/$T/DONE ] && continue
  curl -s -A research-probe/1.0 "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000" > $D/raw/$T/listing.json
  X=$(python3 -I -c "import json,sys;print([x['path'].split('/')[-1] for x in json.load(open(sys.argv[1])) if 'x_market_index' in x['path']][0])" $D/raw/$T/listing.json)
  $A/fetch.sh $T $D/raw $X
  F=$(python3 -I $A/needfiles.py $D/raw/$T/$X $D/hours.json $T 2>>$D/dl.log)
  echo "$T files: $F" >> $D/dl.log
  $A/fetch.sh $T $D/raw $T.opening_state.parquet $F
  touch $D/raw/$T/DONE; echo "$T done $(date -u +%T)" >> $D/dl.log
  sleep 3
done
