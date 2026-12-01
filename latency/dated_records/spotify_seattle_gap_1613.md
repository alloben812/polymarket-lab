# Смена соединения в 16:13 UTC, 1 декабря 2026

На Mac последний кадр старого соединения датированных рынков пришёл в **16:13:11.721794**, первый кадр нового — в **16:13:32.476309**. Между ними 20,754515 с. Рекордер обнаружил отсутствие данных в 16:13:27.894380. У запечатанного сегмента причина закрытия `stream_no_receipts`. После этого закрытия локальная сводка показала `gap` с пустыми датами в обеих группах. После первой ротации нового соединения, на срезе 16:15:00.050733, она показала следующие числа.

| Spotify | В каталоге | Книги к 16:14 | Книги на срезе | Наиболее ранние возможные 48 часов для всех наблюдаемых |
|---|---:|---:|---:|---|
| Основные | 46 | 5 | 10 | 3 декабря 16:14:41.095856 UTC |
| Дополнительные | 526 | 57 | 131 | 3 декабря 16:14:41.095856 UTC |

В обеих группах первая пара прямых показаний появилась в 16:13:34.875439. У каждой из 141 пары прямой снимок YES и фактический лучший уровень NO с объёмом поступили одновременно. У 431 рынка начального снимка не было. Срок предполагает дальнейшую непрерывную запись.

**Сиэтл.** Перед обрывом в обеих корзинах, соответствующих месячным бюллетеням, прямой стакан YES был валиден с пустой стороной продажи. В новом соединении рекордер подписался на все 14 токенов семи корзин. По ним до среза не поступило ни одного обновления или сообщения о сделке. У обоих стаканов на тактах 16:14 и 16:15 цена покупки неизвестна. Последняя сохранённая прямая карточка Gamma показывала семь открытых корзин; подтверждённых выплат по Сиэтлу на срезе не было. IEM сохранял 286 документов. Последняя проверка прошла в 16:11:30.804 UTC.

В отдельной рыночной записи 4.4 после последнего кадра датированного соединения сохранились ещё четыре записи в 16:13:11.901–16:13:11.910. В том же закрытом файле XTracker зарегистрировал `URLError` в 16:13:24.892. Сегмент 4.4 завершился в 16:13:24.898, до восстановления датированного соединения, поэтому его правая граница здесь не измерена.

## Повтор по запечатанным данным

Команда из корня клона проверяет две записи датированных рынков, журнал разрывов, снимки IEM и Gamma и закрытый источник 4.4. Суммарный SHA-256 перечисленных в команде исходных файлов — `094f7c1d97cf6296f1ef4b47055e0dc790fbea1b3c71794e71d1b4f6eac9f710`. Повтор публикации использует временную папку и только две исходные записи.

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
import gzip, json, sqlite3
from hashlib import sha256
from latency.dated_records.protected_gap_1510 import CATALOG, CLM, HOME, ROOT, S, audit_session, digest, direct_yes, entries, replay, stamp, summarize, universe
from latency.dated_records.settlement_history import versions
from latency.dated_records.spotify_continuity import publish
from tempfile import TemporaryDirectory
from pathlib import Path

old, new = [HOME / "segments" / (n + ".jsonl.zst") for n in ("01796141400000628000", "01796141612377922000")]
last = max(t for k,t,_,_ in entries(old) if k in ("frame","heartbeat"))
first = next(t for k,t,_,_ in entries(new) if k in ("frame","heartbeat"))
reason = next(v["reason"] for k,t,_,v in entries(old) if k == "end")
log = [json.loads(line) for line in (HOME / "gaps.jsonl").read_text().splitlines()]
start, end = [r for r in log if r["since_ns"] == last]
assert (start["kind"], end["kind"], end["end_ns"], start["reason"]) == ("gap_start", "gap_end", first, reason)
print("wire", stamp(last), stamp(start["detected_ns"]), stamp(first), first-last, reason)
roster = json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
spotify = {m["condition_id"]: m for m in roster if m["family"] == "spotify_wrapped"}
books = audit_session([new.name.split(".")[0]], spotify)
assert all(books.first_yes[c] == books.first_no[c] for c in books.first_yes) and not books.losses and not books.open_losses
print("cutoff", stamp(books.confirmed))
for role, group in summarize(books, spotify).items():
    on_tick = sum(spotify[c]["role"] == role and t <= 1796141640*S for c,t in books.first_yes.items())
    print(role, group["registered"], on_tick, group["valid"], group["first_at"], group["all_48h"])
city = {m["condition_id"] for m in roster if m["family"] == "precip_seattle"}
subs, count = set(), 0
for k,t,_,v in entries(new):
    if k == "header":
        ids = {r["i"] for r in universe(HOME, v).tokens.values() if r["condition_id"] in city}
    elif k == "subscribe":
        subs.update(ids & set(v))
    elif k == "frame":
        count += sum(r[1] in ids for r in v)
print("Seattle tokens / received updates",len(subs),count)
for name,m in json.loads(CLM.read_bytes())["sources"].items():
    states = [replay(HOME,m["yes_token"],t*S)["state"] for t in (1796141640,1796141700)]
    print(name, direct_yes(m,last)["asks"][:1], states)
for listing in (True,False):
    r = [r for r in versions(ROOT,"1283558",listing=listing,changes_only=False) if r["received_ms"]*10**6 <= books.confirmed][-1]
    print("Gamma",listing,r["received_ms"],sum(m["closed"] is False for m in r["event"]["markets"]),r["response_sha256"])
with closing(sqlite3.connect((ROOT/"iem/evidence.sqlite").resolve().as_uri()+"?mode=ro",uri=True)) as db:
    cut = books.confirmed / S
    print("IEM", db.execute("select count(*) from products where seen<=?",(cut,)).fetchone(),
          db.execute("select pil,received,body_sha from polls where received<=? order by received desc limit 1",(cut,)).fetchone())
folder = ROOT.parent/"sources/1796141003275"
src = [folder/"book.jsonl.gz",folder/"xtracker.jsonl.gz",folder/"done.json"]
for p in src[:2]:
    with gzip.open(p,"rt") as stream:
        rows = [r for line in stream if last < (r:=json.loads(line))["ms"]*10**6 < first]
        print(p.name,[(r["t"],r["ms"],r.get("reason")) for r in rows])
print("4.4 closed",json.loads(src[2].read_bytes())["end"])
with TemporaryDirectory(dir=ROOT) as scratch:
    tmp = Path(scratch)
    (tmp/"recorder").mkdir()
    for name in ("segments","universes"):
        (tmp/"recorder"/name).symlink_to(HOME/name, target_is_directory=True)
    (tmp/"recorder/gaps.jsonl").write_text("\n".join(json.dumps(r) for r in (start,end))+"\n")
    scans = [json.loads((ROOT/"annual-index-v1"/(digest(p)+".json")).read_bytes()) for p in (old,new)]
    for n in (1,2):
        state = publish(tmp,scans[:n])
        print("panel",state["state"],stamp(state["sealed_through_ns"]),
              {role:(g["valid"],stamp(g["all_48h_ns"])) for role,g in state["groups"].items()})
manifest = "".join(f"{p.name} {digest(p)}\n" for p in [CATALOG,CLM,old,new,*src])
print("manifest SHA-256", sha256(manifest.encode()).hexdigest())
PY
```
