#!/bin/bash
# one archive download in flight (sequential), each hour deleted right after extraction. usage: fetch_all.sh <data_dir> <first> <last> (indices in planned order)
D=$1; A=$2; B=$3
S=$(cd "$(dirname "$0")" && pwd)
python3 -I -c "import json;print('\n'.join(json.load(open('/home/user/polymarket-lab/data/soccer_follow_books/planned_hours.json'))['order'][$A:$B]))" > $D/order_slice.txt
for TAG in $(cat $D/order_slice.txt); do
  if [ -f $D/ext/$TAG.npz ]; then echo "$TAG have"; continue; fi
  s=$(date +%s)
  $S/fetch_hour.sh $TAG $D/raw open >> $D/fetch.log 2>&1; rc=$?
  if [ $rc = 0 ]; then
    python3 -I $S/extract2.py $D/raw/$TAG $D/markets_r04.parquet $D/ext/$TAG.npz >> $D/extract.log 2>&1; rc2=$?
  else rc2=99; fi
  rm -rf $D/raw/$TAG
  echo "$(date -u +%H:%M:%S) $TAG fetch_rc=$rc extract_rc=$rc2 seconds=$(( $(date +%s)-s ))" >> $D/driver.log
done
echo "done $(date -u +%H:%M:%S)" >> $D/driver.log
