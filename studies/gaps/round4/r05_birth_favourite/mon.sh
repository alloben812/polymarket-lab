#!/bin/bash
# samples the resident memory of the extraction process every 30 s
D="$(cd "$(dirname "$0")/../../../../data/round4_r05_birth_favourite" && pwd)"
while kill -0 $(cat $D/extract.pid) 2>/dev/null; do
  echo "$(date -u +%H:%M:%S) $(ps -o rss= -p $(cat $D/extract.pid))" >> $D/rss.log; sleep 30; done
