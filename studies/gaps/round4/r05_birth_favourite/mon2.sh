#!/bin/bash
# samples the resident memory of the extraction process every 0.5 s; writes a line only when it exceeds 1500 MB, and the running maximum every minute
D="$(cd "$(dirname "$0")/../../../../data/round4_r05_birth_favourite" && pwd)"
P=$(cat $D/extract.pid); mx=0; n=0
while kill -0 $P 2>/dev/null; do
  r=$(awk '/VmRSS/{print $2}' /proc/$P/status 2>/dev/null); r=${r:-0}
  [ "$r" -gt "$mx" ] && mx=$r
  [ "$r" -gt 1500000 ] && echo "$(date -u +%H:%M:%S) $r" >> $D/rss_hi.log
  n=$((n+1)); if [ $n -ge 120 ]; then echo "$(date -u +%H:%M:%S) max_last_min $mx" >> $D/rss_max.log; mx=0; n=0; fi
  sleep 0.5
done
