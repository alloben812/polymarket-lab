# А/P три минуты не мог выставить встречную заявку по открытой позиции

3 декабря 2026 года в **00:11, 00:12 и 00:18 UTC** счёт А/P не выставил бумажную заявку купить 20 YES на температуру 30 °C в Буэнос-Айресе 4 декабря. Он уже держал 20 NO с себестоимостью $10,80. До обоих перерывов и сразу после них модель выставляла только покупку YES по $0,42. В каждой паузе свободные средства возрастали с $1,60 до $10,80, а при восстановлении возвращались к $1,60. Позиция в NO всё это время сохранялась.

| Минута решения | Цены в корзине А | Адресная проба, принято / запрошено | Покупка YES | Свободно у А/P |
|---|---:|---:|---|---:|
| 00:10 | 10 / 10 | 0 / 10 | $0,42 (награда неизвестна) | $1,60 |
| 00:11 и 00:12 | 0 / 10 | 0 / 0 | отсутствует | $10,80 |
| 00:13 | 10 / 10 | 10 / 10 | $0,42 | $1,60 |
| 00:17 | 10 / 10 | 10 / 10 | $0,42 | $1,60 |
| 00:18 | 6 / 10 | 6 / 6 | отсутствует | $10,80 |
| 00:19 | 10 / 10 | 10 / 10 | $0,42 | $1,60 |

В 00:10:10.532 UTC запрос первого списка наград прервался после 1 000 рынков, до получения стаканов. Для решений на 00:11 и 00:12 был доступен именно этот снимок. Следующий обход нашёл 3 360 пар стаканов и закрылся в 00:12:00.427. Для решения на 00:18 использован другой снимок с 1 920 парами и тремя тайм-аутами при чтении стаканов. В корзине А в тот момент удалось получить цены по шести рынкам, среди которых Буэнос-Айреса не было.

В трёх минутах без заявки запечатанная публичная лента не зарегистрировала ни одной сделки по десяти выбранным рынкам. Выявить пропущенное исполнение по этим данным не удалось. Условия возможной продажи имевшихся 20 NO видны в адресных пробах по обе стороны пауз. В 00:09:29.718, 00:13:29.234, 00:17:29.162 и 00:19:29.219 лучшая цена покупки NO равнялась $0,53 на объёмах от 664,45 до 735,45 доли. Наблюдаемая валовая стоимость 20 NO в эти четыре момента — $10,60, на $0,20 ниже себестоимости. В самой паузе адресной котировки по этому рынку нет. Бумажной продажи не проводилось.

<details>
<summary>Проверка решений, учёта, запечатанных сделок и адресных стаканов</summary>

SHA-256 воспроизводимого вывода из корня рабочего клона — `2c0b6be2dc9899e0413e854b851c9157128ad48cb5bc2fc5e6184ab9da023efc`.

```sh
latency/.venv/bin/python - <<'PY'
from contextlib import closing
from datetime import datetime,UTC
from decimal import Decimal as D
import json
from latency.rewards.age_spread import read_only
from latency.rewards.quoter_receipt import HOME,unpack,account_home
from latency.rewards.quoter_variants import verify_decision
from latency.rewards.quoter_account import print_receipt
from latency.rewards.quoter_probe import read_receipt,read_sample

base=29937600
utc=lambda t:datetime.fromtimestamp(t/1000,UTC).strftime('%H:%M:%S.%f')[:12]
with closing(read_only(account_home(HOME,'A')/'paper.sqlite')) as db:
    def decision(t):
        rec=db.execute('select payload,observed_ms,reason from decisions where minute=?',(t,)).fetchone()
        return verify_decision(db,t,*rec,'A')
    cid=next(r['cid'] for r in decision(base)['rows'] if r['slug']=='highest-temperature-in-buenos-aires-on-december-4-2026-30c')
    for k in (10,11,16,17):
        raw=json.loads((HOME.parent/'slots'/f'{base+k}.json').read_bytes())
        print('source',k,utc(raw['finished_ms']),raw['eligible'],raw['both_books'],[(x['stage'],x['reason']) for x in raw['errors']])
    for k in (9,10,11,12,13,17,18,19):
        t=base+k;d=decision(t)
        a,r=db.execute('select audit,records from accounted where minute=?',(t,)).fetchone()
        a=unpack(a);r=unpack(r)
        p=a['summary']['P'];pos=next(x for x in p['open_inventory'] if x['cid']==cid)
        assert a['public_prints_available'] and not a['unmatched_markets']
        assert (pos['no_shares'],pos['yes_shares'],pos['cost_usd'],pos['uncertain'])==(20,0,10.8,False)
        tape=print_receipt(HOME.parent,t); assert tape['complete']
        nr=tape['counts'].get(cid,0)
        assert len([x for x in tape['rewarded_prints'] if x[1]==cid])==nr
        other=sum(tape['counts'].get(c,0) for c in set(d['roster'])-{cid})
        reserve=[(x['live'],x['prices'][0]) for x in r if x['kind']=='quote' and x['cid']==cid and x['model']=='P']
        samples=[(x['status'],x['reward_usd']) for x in r if x['kind']=='sample' and x['cid']==cid and x['model']=='P']
        probe=read_receipt(HOME,t);z=(read_sample(HOME,t) or {}).get(cid)
        if z:
            top=sorted([(D(str(px)),D(str(size))) for px,size in z['no_book']['bids']],reverse=True)[0]
            quote=(utc(z['book_ms']),*map(str,top))
        else: quote=None
        print(k,'source',d['source_minute']-base,'prices',sum(x['mid'] is not None for x in d['rows']),'of',len(d['roster']),'target',probe['valid_pairs'],probe['requested_markets'],'orders',reserve,'samples',samples,'cash',round(p['free_usd'],2),'locked',round(p['locked_usd'],2),'market prints',nr,'other selected',other,'NO bid',quote)
PY
```

</details>
