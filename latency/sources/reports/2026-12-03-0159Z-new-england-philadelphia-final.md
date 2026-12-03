# «Нью-Инглэнд» — «Филадельфия». Рынок изменил цены до сообщения о счёте 2:1

3 декабря Mac получил от табло Polymarket Sports счёт **2:1 в 01:59:22.660 UTC**. Победе «Нью-Инглэнда» соответствует YES в контракте этой команды и NO в контракте на победу «Филадельфии». До появления счёта лучшие предложения по этим исходам уже выросли с $0,52 до $0,89 и с $0,97 до $0,996 соответственно. В 02:05:47.763 табло передало окончание матча с тем же счётом. Это второй момент наблюдения и по-прежнему один матч. Точного времени гола и свистка в записях нет. Бумажных покупок по правилу 4.4 ни по одному сообщению не было. [Предыдущее изменение счёта на 1:1](2026-12-03-0044Z-new-england-philadelphia.md)

## Счёт 2:1

Предыдущее чтение табло было в 01:58:32.740, за 49,920 с. Прямые стаканы обоих исходов регистратор получил ещё в 01:57:19.571, за 73,169 с до начала этого интервала. В прежней записи гола при 1:0 такого покрытия в начале интервала не было. [Запись счёта 1:0](2026-12-03-0033Z-new-england-philadelphia.md)

| Наблюдение | «Нью-Инглэнд победит», YES | «Филадельфия победит», NO |
|---|---|---|
| Спрос / предложение при предыдущем чтении табло | $0,15 / $0,52, на предложении 6 долей | $0,95 / $0,97, глубина не подтверждена |
| Первое повышение цены в направлении сигнала | В 01:58:33.735 спрос / предложение выросли до $0,67 / $0,81, за **48,925 с** до сообщения | В 01:58:34.269 спрос восстановился с $0,87 до $0,92 при предложении $0,97, за **48,391 с**. До этого спрос снизился с $0,95 до $0,93 и затем до $0,87 |
| Первая публичная сделка после предыдущего чтения | В 01:58:33.812 купили **6 YES по $0,52**, за 48,848 с до сообщения | В 01:58:44.642 продали **5 NO по $0,991**, за 38,018 с до сообщения. Продавец действовал против направления сигнала |
| Спрос / предложение при получении счёта и через 1,250 с | $0,87 / $0,89. В обоих случаях предложение составляло 10 долей | $0,993 / $0,996. Объём доступного предложения неизвестен |

Между двумя чтениями прошли 9 сделок по прямому YES и 2 по прямому NO. Между получением нового счёта и модельным приходом заявки в 01:59:23.910 прямых сделок по этим исходам не было. В реконструкции по исходным рыночным сообщениям на стороне YES предложение в 10 долей по $0,89 стоило $8,90 плюс модельная комиссия $0,04895. Этот размер ограничивал и заявку на $20, и заявку на $50. Основной протокол оставил исполнение неизвестным из-за отсутствия времени события у источника. В дополнительном расчёте от момента приёма контроль исходной книги также вернул `unreconciled_book`. Для NO сохранилась лучшая цена без подтверждённого размера. Лаги в таблице отсчитаны от получения сообщения на Mac.

## Финальный счёт и перерыв в табло

В 02:00:30.693 спортивный канал зарегистрировал закрытие соединения `ConnectionClosedOK`. Его последняя подтверждённая активность была в 02:00:30.497, новое соединение началось в 02:00:34.011. Между этими двумя границами прошло 3,514 с. Внутри интервала отдельный рыночный канал сохранил **7 844 рыночных сообщения и один heartbeat**. В его архиве за весь сегмент 923 100 рыночных сообщений, 119 heartbeat и один начальный маркер.

При переподключении регистратор табло сбросил предыдущие значения. Первое чтение матча в новом соединении в 02:00:34.067 стало отправной точкой для финального сообщения. До 02:05:47.763 прошло **313,696 с** при допустимом интервале 60 с. Поэтому для финального счёта протокол оставил время реакции котировки и первой сделки неизвестным по обоим рынкам. Рыночная активность при этом наблюдалась. Между этими двумя чтениями прошли 25 прямых сделок по YES «Нью-Инглэнда» и 1 по NO «Филадельфии». В момент финального сообщения и через 1,250 с видимые лучшие цены спроса составляли $0,99 и $0,999, цены предложения отсутствовали. Финальный статус здесь относится к табло матча. Рыночную выплату эта квитанция не измеряет.

<details>
<summary>Проверка исходных записей</summary>

Сегмент `1796263038353`. SHA-256 исходных файлов — `7758f277eefb5c752308dac9de5c65b9857624e225fd83fdd640c4035f94e3bc` для списка контрактов, `56c519569891905779dde05aea8eb32cd14c2eac15fdae14e5cc9b26393a8998` для табло и `48e71f0b68ec3b7d095dbc3f213ad693943935d3980ff33c5c60d0190d7a8741` для рыночного канала. Из корня клона команда повторно проверяет четыре строки протокола, а также цены, размеры, первые прямые сделки и границы записи.

```sh
set -o pipefail
latency/.venv/bin/python - <<'PY' | shasum -a 256
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json

from latency.book_gate.part_b_net import DATA, transfer_lock
from latency.sources.analyze import top, update
from latency.sources.first_reaction import Tape, fact_id, reductions


segment = "1796263038353"
folder = DATA / "sources" / segment
receipt_file = folder.parent / "reduced" / f"{segment}.json"
sports_gap_start_ms = 1796263230497
sports_reconnect_ms = 1796263234011


def latest_at(history, cutoff_ms):
    for observed_ms, state in reversed(history):
        if observed_ms <= cutoff_ms:
            return state
    return None


with transfer_lock(DATA):
    receipt = json.loads(receipt_file.read_bytes())
    raw = {}
    for filename in ("manifest.json", "sports.jsonl.gz", "book.jsonl.gz"):
        raw[filename] = (folder / filename).read_bytes()
        digest = hashlib.sha256(raw[filename]).hexdigest()
        expected = (
            receipt["manifest_sha256"]
            if filename == "manifest.json"
            else receipt["files"][filename]
        )
        assert digest == expected
        print(filename, digest)

    sports_rows = [
        json.loads(line)
        for line in gzip.decompress(raw["sports.jsonl.gz"]).splitlines()
    ]
    facts = [row["f"] for row in sports_rows if row["t"] == "fact"]
    print("source", [
        (row["t"], row["ms"], row.get("uncertain_since"),
         row.get("gap_since"), row.get("reason"))
        for row in sports_rows
    ])

    markets = {
        market["condition_id"]: market
        for market in json.loads(raw["manifest.json"])["markets"]
    }
    bindings = {
        (fact["condition_id"], fact["source"]): markets[fact["condition_id"]]
        for fact in facts
    }
    tokens = {token for market in bindings.values() for token in market["tokens"].values()}

    tape = Tape(tokens)
    books = {}
    history = defaultdict(list)
    trades = defaultdict(list)
    frame_counts = Counter()
    frames_during_gap = Counter()
    markers = []
    first_for_token = {}
    first_kind = {}
    last_for_token = {}
    first_market_ms = None
    last_market_ms = None

    with gzip.GzipFile(fileobj=io.BytesIO(raw["book.jsonl.gz"])) as stream:
        for line in stream:
            row = json.loads(line)
            observed_ms = row["ms"]
            kind = row["t"]
            tape.accept(row)
            frame_counts[kind] += 1
            if kind in ("gap", "segment"):
                markers.append((kind, observed_ms, row.get("uncertain_since")))
                books.clear()
            if sports_gap_start_ms < observed_ms < sports_reconnect_ms:
                frames_during_gap[kind] += 1
            if kind != "market":
                continue

            if first_market_ms is None:
                first_market_ms = observed_ms
            last_market_ms = observed_ms
            event = row["e"]
            token = event["asset_id"]
            if token not in tokens:
                continue
            event_type = event["event_type"]
            first_for_token.setdefault(token, observed_ms)
            first_kind.setdefault(token, event_type)
            last_for_token[token] = observed_ms

            if event_type == "last_trade_price":
                trades[token].append((observed_ms, event["side"], event["price"], event["size"]))
            if event_type not in ("book", "price_change", "best_bid_ask"):
                continue
            if event_type == "book":
                books[token] = {"bid": {}, "ask": {}}
            if token in books and event_type != "best_bid_ask":
                update(books[token], event)

            best_prices = tape.previous.get(token)
            depth = None
            if (best_prices and token in tape.books and token in books
                    and top(books[token]) == best_prices):
                depth = tuple(
                    books[token][side].get(price)
                    for side, price in zip(("bid", "ask"), best_prices)
                )
            state = (best_prices, depth)
            if not history[token] or history[token][-1][1] != state:
                history[token].append((observed_ms, state))

assert not tape.clock_reversal
reactions = reductions(bindings, facts, tape, receipt["end"])
print("market wire", markers, first_market_ms, last_market_ms, sorted(frame_counts.items()),
      "other wire during sport gap", sorted(frames_during_gap.items()))

for fact in facts:
    market = markets[fact["condition_id"]]
    token = fact["token"]
    assert market["tokens"][fact["outcome"]] == token
    saved = next(row for row in receipt["facts"] if fact_id(row) == fact_id(fact))
    reaction = reactions[fact_id(fact)]
    assert reaction == saved["first_reaction"] and saved["paper"] is None

    previous_ms = fact["previous_ms"]
    signal_ms = fact["received_ms"]
    arrival_ms = signal_ms + int(1000 * market["delay_s"]) + 250
    earlier_trades = [trade for trade in trades[token] if previous_ms < trade[0] <= signal_ms]
    trades_at_arrival = sum(signal_ms <= trade[0] <= arrival_ms for trade in trades[token])
    direct_quotes = [
        (observed_ms, prices)
        for observed_ms, kind, prices in tape.rows[token]
        if kind == "quote" and previous_ms < observed_ms <= signal_ms
    ]
    print(market["slug"], fact["outcome"], fact["key"], previous_ms, signal_ms,
          arrival_ms, reaction["quote"], reaction["trade"])
    print("BBO/depth before,at,arrival", latest_at(history[token], previous_ms),
          latest_at(history[token], signal_ms), latest_at(history[token], arrival_ms))
    print("direct prints before receipt", len(earlier_trades), earlier_trades[:1],
          earlier_trades[-1:], "at/after", trades_at_arrival)
    print("first token row", first_for_token[token], first_kind[token], "last",
          last_for_token[token], "receipt diagnostic", saved["receipt_baseline_diagnostic"])
    print("first raw direct BBO after previous reading", direct_quotes[:2])
PY
# 091c4982a52c5f7bab420cc8f294adae7f299c0ed504f74d312bae895efbd64d  -
```

</details>
