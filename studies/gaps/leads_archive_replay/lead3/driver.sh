#!/bin/bash
# usage: driver.sh <hours.txt> <markets.parquet>
# Hour by hour in time order: one download in flight (fetch_hour.sh), extraction of the previous hour in the
# background (one python process), raw files deleted right after extraction. A refused hour gets <tag>.fail and is
# retried once at the end (fetch_hour.sh already makes 3 attempts with 90 s pauses on 429).
# Stop: touch $D/STOP.
set -u
L3=/home/user/polymarket-lab/studies/gaps/leads_archive_replay/lead3
D=/home/user/polymarket-lab/data/leads_archive_replay/lead3
HOURS=$1; MK=$2
mkdir -p $D/raw $D/ext $D/cids
python3 -I $L3/hour_cids.py $MK $HOURS $D/cids
EXPID=""
do_hour() {
  local tag=$1
  [ -f $D/ext/$tag.pkl ] && return 0
  if $L3/fetch_hour.sh $tag $D/raw 2>>$D/fetch.err; then
    [ -n "$EXPID" ] && wait $EXPID
    ( python3 -I $L3/extract.py $D/raw/$tag $D/cids/$tag.txt $D/ext/$tag.pkl >>$D/extract.log 2>&1 || touch $D/ext/$tag.extract_fail; rm -rf $D/raw/$tag ) &
    EXPID=$!
    rm -f $D/ext/$tag.fail
  else
    echo "$(date -u +%FT%T) fetch failed $tag" >>$D/driver.log
    rm -rf $D/raw/$tag
    touch $D/ext/$tag.fail
  fi
}
for tag in $(cat $HOURS); do
  [ -f $D/STOP ] && { echo "STOP" >>$D/driver.log; break; }
  do_hour $tag
done
[ -n "$EXPID" ] && wait $EXPID
for f in $D/ext/*.fail; do
  [ -e "$f" ] || continue
  [ -f $D/STOP ] && break
  tag=$(basename $f .fail)
  sleep 30
  rm -f $f
  do_hour $tag
done
[ -n "$EXPID" ] && wait $EXPID
echo "$(date -u +%FT%T) driver done" >>$D/driver.log
