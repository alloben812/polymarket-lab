#!/bin/bash
# fetch.sh <tag> <rawroot> <file names...>: one file at a time, UA research-probe/1.0, 3 attempts, 429 -> 90 s, 403 final.
TAG=$1; ROOT=$2; shift 2; DAY=${TAG:0:10}; HH=${TAG:11:2}; OUT=$ROOT/$TAG; mkdir -p $OUT
B=https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH
for n in "$@"; do
  [ -s "$OUT/$n" ] && continue
  for a in 1 2 3; do
    code=$(curl -s -L -A research-probe/1.0 --max-time 900 -w '%{http_code}' -o "$OUT/$n.part" "$B/$n")
    if [ "$code" = 200 ]; then mv "$OUT/$n.part" "$OUT/$n"; break; fi
    rm -f "$OUT/$n.part"; echo "$n http $code" >&2
    [ "$code" = 403 ] && exit 1; [ "$code" = 404 ] && break
    if [ "$code" = 429 ]; then sleep 90; else sleep 10; fi
  done
done
