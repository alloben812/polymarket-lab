#!/bin/bash
# usage: fetch_hour.sh <YYYY-MM-DDTHH> <raw_root>
# Downloads the hour's opening_state and every crypto data file (crypto.parquet, crypto.bitcoin.parquet, split parts; not provenance)
# into <raw_root>/<tag>/. One file at a time. UA research-probe/1.0. 3 attempts, 429 -> 90 s, 403 final.
# R3-01 copy of lead1: sleep 2 s after every request (one request per 2 s per host); records the final host of each file in <OUT>/hosts.txt.
# Exit 0 ok, 1 failed, 3 hour not in the archive (listing 404 / empty).
set -u
TAG=$1; ROOT=$2
DAY=${TAG:0:10}; HH=${TAG:11:2}
OUT=$ROOT/$TAG
mkdir -p "$OUT"
UA="research-probe/1.0"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
ok=0
for a in 1 2 3; do
  code=$(curl -s -A "$UA" --max-time 60 -w '%{http_code}' "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000" -o "$OUT/list.json")
  sleep 2
  [ "$code" = "200" ] && { ok=1; break; }
  echo "list $TAG http $code attempt $a" >&2
  [ "$code" = "403" ] && exit 1
  [ "$code" = "404" ] && exit 3
  if [ "$code" = "429" ]; then sleep 90; else sleep 10; fi
done
[ $ok = 1 ] || exit 1
NAMES=$(python3 -I -c "import json,sys; print('\n'.join(x['path'].split('/')[-1] for x in json.load(open(sys.argv[1])) if isinstance(x,dict) and 'path' in x))" "$OUT/list.json")
[ -z "$NAMES" ] && exit 3
fail=0
for n in $NAMES; do
  if [[ $n == "$TAG.opening_state.parquet" || ( $n == "$TAG".crypto.*parquet && $n != *provenance* ) ]]; then
    got=0
    for a in 1 2 3; do
      res=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code} %{url_effective}' -o "$OUT/$n.part" "$BASE/$n")
      code=${res%% *}; echo "$res" | sed -E 's#^[0-9]+ https?://([^/]+)/.*#\1#' >> "$OUT/hosts.txt"
      sleep 2
      if [ "$code" = "200" ] && [ -s "$OUT/$n.part" ]; then mv "$OUT/$n.part" "$OUT/$n"; got=1; break; fi
      echo "get $n http $code attempt $a" >&2
      rm -f "$OUT/$n.part"
      [ "$code" = "403" ] && break
      if [ "$code" = "429" ]; then sleep 90; else sleep 10; fi
    done
    [ $got = 1 ] || fail=1
  fi
done
ls "$OUT"/*.crypto*.parquet >/dev/null 2>&1 || fail=1
ls "$OUT"/*.opening_state.parquet >/dev/null 2>&1 || fail=1
exit $fail
