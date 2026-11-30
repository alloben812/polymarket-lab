#!/bin/bash
# repeat the gamma metadata fetch for traded/event markets of finished hours until the main run is done, then once more
D=/home/user/polymarket-lab/data/exchange_sweep_books
S=/home/user/polymarket-lab/studies/gaps/exchange_sweep_books
while [ ! -f $D/logs/main.done ]; do
  python3 -I $S/gamma_meta.py $D/hours traded >> $D/gamma_loop.log 2>&1 || break
  sleep 240
done
python3 -I $S/gamma_meta.py $D/hours traded >> $D/gamma_loop.log 2>&1
echo LOOPDONE >> $D/gamma_loop.log
