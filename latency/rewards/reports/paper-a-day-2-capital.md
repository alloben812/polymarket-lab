# Сколько осталось на счёте А и по какой цене можно было выйти

С 1 декабря 22:11 до 2 декабря 22:11 UTC каждый из 1 440 поминутных балансов совпал с балансом в начале периода по свободным деньгам, резерву, количеству долей каждого исхода, себестоимости и известным исполнениям. За сутки торговых проводок не было. Переоценка старых позиций зависит от цен на конец периода.

| На 22:11 UTC | P, сделка сквозь цену | O, сделка при касании |
|---|---:|---:|
| Свободно из начального банка $200 | $6,20 | $0,00 |
| Занято покупками и резервом | $193,60 | $200,00 |
| Себестоимость известных покупок | $173,60 | $180,00 |
| Резерв под неизвестное исполнение из первых суток | $20,00 | $20,00 |
| Долей с подтверждённым количеством | 320 | 360 |
| Из них полностью покрыто встречным спросом | 210 | 230 |
| Себестоимость этой части | $109,20 | $115,60 |
| Возможная выручка этой части до комиссии | $72,46 | $79,46 |
| Разница с покупкой этой части до комиссии | −$36,74 | −$36,14 |
| Себестоимость остальных известных покупок | $64,40 | $64,40 |

Выручка рассчитана по объёму заявок покупателей в последнюю минуту. Комиссия выхода в этих данных неизвестна. Продаж не было. Все суммы относятся к двум отдельным вариантам одного счёта. Свободные деньги ограничены правилами бумажного счёта. [Полная оценка каждой позиции](paper-a-day-2.md)

У обеих моделей 50 YES на продолжение перемирия США и Ирана стоили при покупке $26. В 22:10:18.809 UTC на прямом стакане стояла заявка на все 50 по $0,33, то есть на $16,50. В то же время из лучшего предложения NO по $0,68 следовала цена YES $0,32. Правило согласованности двух стаканов исключило этот рынок из итоговой оценки. У остальных известных позиций без оценки в последней минуте отсутствовали даже отдельные стаканы купленных токенов. Вместе у двух моделей это четыре рынка — температуры в Париже, Сеуле и Гонконге и участие Centomilacarie в Сан-Ремо.

Из 14 строк остатка P прямую оценку получили девять. Три остались без стакана, одна со спорной ценой и одна с неизвестным количеством. Для O соответствующие числа — 10, 4, 1 и 1 из 16 строк. Сообщения последней минуты были доступны до отсечки в 22:11. Адресная проба завершилась в 22:10:29.169, общий снимок в 22:10:59.403 UTC.

Проверка балансов и источника спорной цены из корня рабочей ветки на Mac

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.rewards.age_spread import read_only
from latency.rewards.capture import ROOT, records
from latency.rewards.quoter_store import unpack

start, end = 29936051, 29937491
keys = ("cid", "cost_usd", "yes_shares", "no_shares", "uncertain")

def balance(account):
    holdings = sorted(tuple(p[k] for k in keys) for p in account["open_inventory"])
    return account["free_usd"], account["locked_usd"], account["fills"], holdings

with closing(read_only(ROOT / "quoter/paper.sqlite")) as db:
    rows = db.execute("select minute,audit,records from accounted where minute "
                      "between ? and ? order by minute", (start - 1, end - 1))
    for minute in range(start - 1, end):
        tick, audit, entries = next(rows)
        assert tick == minute
        balances = {k: balance(v) for k, v in unpack(audit)["summary"].items()}
        if tick == start - 1:
            opening = balances
        else:
            assert balances == opening and unpack(entries) == []
    print(end - start, "minutes with unchanged balances and no ledger entries")

cid = "0xeed5013a4667c690e17cfd2101b8c42c55cd2fe2fcfa9f8bb27590293deb4a23"
with transfer_lock(DATA), records(ROOT / "minutes" / f"{end-1}.jsonl.zst") as packets:
    for packet in packets:
        if packet["type"] == "books":
            for book in packet["books"]:
                if book["market"] == cid:
                    bid = max((float(p), float(q)) for p, q in book["bids"])
                    ask = min((float(p), float(q)) for p, q in book["asks"])
                    print(packet["received_ms"], bid, ask)
PY
# 1440 minutes with unchanged balances and no ledger entries
# 1796249418809 (0.33, 50.0) (0.41, 70.56)
# 1796249418809 (0.59, 70.56) (0.68, 20.0)
```
