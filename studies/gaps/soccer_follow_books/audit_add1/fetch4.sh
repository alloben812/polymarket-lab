#!/bin/bash
# fetch + extract the 4th audit hour (and its next hour) with the main study's fetch_hour.sh / extract.py; one download machine-wide via dl.lock
set -u
D=/home/user/polymarket-lab/data/soccer_follow_books; S=/home/user/polymarket-lab/studies/gaps/soccer_follow_books
W=$D/audit_add1/extract/2026-08-29T23; mkdir -p $W/raw
for spec in "2026-08-29T23 open cur" "2026-08-30T00 noopen next"; do
  set -- $spec
  ( flock 9; $S/fetch_hour.sh $1 $W/raw $2 ) 9>$D/dl.lock || { echo "fetch $1 failed"; exit 1; }
  python3 -I $S/extract.py $W/raw/$1 $D/markets_base.parquet $W/$1.$3.pkl $3 || exit 1
  rm -rf $W/raw/$1
done
echo done
