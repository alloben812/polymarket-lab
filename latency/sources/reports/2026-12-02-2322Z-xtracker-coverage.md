# 4.4. Два недельных счётчика XTracker остались без наблюдений более шести минут

2 декабря 2026 года в 23:22:40.094 UTC XTracker записал вторую ошибку `URLError` в сегменте `1796253464188`. Это последняя строка этого потока до начала следующего сегмента `1796254119155`. После первой ошибки в 23:20:03.884 повтор успел получить исходные значения обоих счётчиков в 23:20:08.995 и 23:20:10.489.

| Окно счётчика публикаций Илона Маска | Последний успешный ответ, UTC | Следующий успешный ответ, UTC | Между ответами | Значение до и после | Контракты |
|---|---|---|---:|---:|---:|
| 27 ноября — 4 декабря | 23:22:29.834 | 23:28:44.474 | 374,640 с | 278 | 17 |
| 1–8 декабря | 23:22:27.107 | 23:28:53.038 | 385,931 с | 47 | 23 |

Все четыре граничных ответа имели `counter_complete=false`. Значения внутри промежутков и время возможного изменения неизвестны. В обоих сегментах сохранено ноль событий источников для расчёта реакции рынка.

В том же первом сегменте METAR записал `TimeoutError` в **23:22:13.405** и **23:23:23.022 UTC**. Успешные ответы по обе стороны получены в 23:21:02.767 и 23:24:29.025. Точное совпадение причины ошибок двух сервисов по этим записям установить невозможно.

<details>
<summary>Воспроизведение по двум сегментам и четырём контрольным суммам</summary>

Команда из корня клона сверяет SHA-256 каждого сжатого файла с его записью в `reduced/<segment>.json` и печатает отдельные границы для каждого счётчика. SHA-256 вывода `22c101e07eee62c40834b543630ed4dad31235e6770d0d2c099fb1d7be7a59cf`.

```sh
latency/.venv/bin/python - <<'PY'
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
import gzip, json
from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA

base=DATA/'sources'
segments=(1796253464188,1796254119155)
time=lambda ms:datetime.fromtimestamp(ms/1000,UTC).strftime('%H:%M:%S.%f')[:12]
def rows(data):return [json.loads(line) for line in gzip.decompress(data).splitlines()]
xstreams=[]
with transfer_lock(DATA):
    for sid in segments:
        folder=base/str(sid)
        sealed=json.loads((base/'reduced'/f'{sid}.json').read_bytes())
        print('segment',sid,time(sealed['start']),time(sealed['end']))
        for feed in ('xtracker','metar'):
            name=feed+'.jsonl.gz'
            data=(folder/name).read_bytes()
            digest=sha256(data).hexdigest()
            assert digest==sealed['files'][name]
            stream=rows(data)
            counts=Counter(r['t'] for r in stream)
            expected=sealed['source_activity']['2026-12-02'][feed]
            assert counts==expected['counts']
            assert Counter(r['reason'] for r in stream if r['t']=='gap')==expected['reasons']
            print(feed,digest,dict(counts))
            for i,r in enumerate(stream):
                if r['t']=='gap':
                    print('gap',i+1,time(r['ms']),r['reason'],r.get('recovery'),r.get('network_timeout'))
            if feed=='xtracker':
                xstreams.append(stream)
                for r in stream:
                    if r.get('baseline_after_gap'): print('rebaseline',time(r['ms']),r['event'])
            elif sid==segments[0]:
                failed=[i for i,r in enumerate(stream) if r['t']=='gap']
                print('METAR bracketing successes',time(stream[min(failed)-1]['ms']),time(stream[max(failed)+1]['ms']))
        print('source facts',len(sealed['facts']))
one,two=xstreams
marker=one[-1]
assert marker['t']=='gap' and not any(r['t']=='gap' for r in two)
for event in sorted({r['event'] for r in two}):
    left=next(r for r in reversed(one) if r.get('event')==event and r['t']=='source_poll')
    right=next(r for r in two if r.get('event')==event and r['t']=='source_poll')
    assert all(left[k]==right[k] for k in ('total','contracts','counter_complete'))
    print(event,time(left['ms']),time(right['ms']),right['ms']-left['ms'],left['total'],left['contracts'],left['counter_complete'])
PY
```

</details>
