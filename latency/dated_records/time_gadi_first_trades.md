# Первые наблюдавшиеся сделки по Гади Айзенкоту в событии TIME

2 декабря в 23:37 UTC лента стаканов получила две покупки YES. Независимая публичная лента C13 подтвердила у обеих тот же рынок, токен, направление и объём. Для первой покупки источники дают немного разную точность цены. Обе цены остаются ниже порога $0,90 для сигнала. Контракт был открыт. [Первые стаканы и начало записи](time_gadi_dec02.md)

| Получено на Mac, UTC | Метка WebSocket площадки, UTC | Секунда публичной сделки, UTC | Объём, долей | Цена WS | Цена в публичной ленте |
|---|---|---|---:|---:|---:|
| 23:37:21.287930 | 23:37:21.356 | 23:37:22 | 75,99 | $0,051 | $0,0509211738 |
| 23:37:23.159669 | 23:37:22.544 | 23:37:23 | 20 | $0,057 | $0,057 |

С 23:05 до 23:40 UTC в 35 полных минутах C13 насчитывается 30 462 строки с установленным рынком и ещё 583 без него. Только две строки с установленным рынком относятся к этому контракту. Минуту 23:37 лента запечатала в 23:44:02.391 UTC. Обе записи описывают наблюдавшиеся покупки других участников. Ни по одному источнику нельзя определить, когда TIME опубликует результат.

```sh
latency/.venv/bin/python - <<'PY'
from decimal import Decimal
from latency.book_gate.part_b_net import transfer_lock
from latency.dated_records.annual_coverage import digest
from latency.dated_records.annual_signals import extract
from latency.dated_records.spotify_gap_0832 import HOME, path
from latency.rewards.capture import ROOT
from latency.rewards.quoter_account import print_receipt
from latency.run import DATA

cid = "0x1e62810533179b65db752c5b75d2b3767531edc0764457e2f9d08530cb1e4649"
segment = path("01796254500010740000")
with transfer_lock(DATA):
    checksum = digest(segment)
    assert checksum == "223ca4cdc310f275be2939dc797582555be87f662cb2808b11df3ed88e30f32a"
    ws = [r for r in extract(HOME, segment, checksum)["prints"] if r["cid"] == cid]
receipts = [print_receipt(ROOT, minute) for minute in range(29937545, 29937580)]
assert all(r and r["complete"] for r in receipts)
public = sorted(t for r in receipts for t in r["rewarded_prints"] if t[1] == cid)
assert sum(r["counts"].get(cid, 0) for r in receipts) == len(public) == len(ws) == 2
print(len(receipts), sum(sum(r["counts"].values()) for r in receipts),
      sum(r["unresolved_other_rows"] for r in receipts))
for w, (sec, _, token, side, price, size) in zip(ws, public, strict=True):
    assert (w["asset"], w["outcome"], w["side"]) == (token, "yes", side)
    assert Decimal(w["size"]) == Decimal(str(size))
    print(w["recv_ns"], w["venue_ms"], sec, size, w["price"], price)
PY
# 35 30462 583
# 1796254641287930000 1796254641356 1796254642 75.99 0.051 0.0509211738
# 1796254643159669000 1796254642544 1796254643 20.0 0.057 0.057
```
