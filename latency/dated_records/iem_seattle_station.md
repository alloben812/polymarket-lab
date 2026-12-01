# Станция для ноябрьских осадков в Сиэтле

На 1 декабря 2026 года, 00:39:24 UTC, соответствие пункта NOAA **Seattle City Area** одной из наблюдаемых станций остаётся неизвестным. Для проверки нужны идентификатор ряда за этим точным пунктом меню и станция, поставлявшая в него осадки с 1 по 30 ноября 2026 года. Для окончательного исхода рынок также требует финализированное значение за месяц.

Правило контракта задаёт `Monthly summarized data → Seattle City Area → Precipitation`, офис SEW, и точность 0,01 дюйма. В тексте отсутствует идентификатор станции или ThreadEx. У исходного HTTP-ответа Gamma SHA-256 `fe48fa83cda112a9b59ca3bfe09a8697183b58704e319ebba879d487e0603033`; хеш пути запроса в имени нормализованной копии — `a3666add2a3790292fe939a0d1349a97c409500d7059e7a2ef5f31e6b9f81136`. [Каталог ноябрьских рынков](catalog-20261201.md)

1. У станции IEM `WATSEA` точное название **Seattle Area**. На её странице в таблице *Station Threading* указан `SEATTLE TACOMA AP (WA7473)` с 1945-01-01 без конечной даты. Страница устанавливает соответствие для ряда `WATSEA`. Она не содержит привязки названия `Seattle City Area` из контракта. Получено в 00:39:06.915 UTC, 72 051 байт, SHA-256 `3b9b079767c3ab516120ceae0ed86038ebce56be17e354e677a01db109c7de02`. [Страница станции и история ряда IEM](https://mesonet.agron.iastate.edu/sites/site.php?station=WATSEA&network=WACLIMATE)
2. В полных метаданных IEM `WACLIMATE` есть отдельные записи **Seattle Sand Pt WSFO** (`WA7470`, с 1986-10-01, `TRACKS_STATION=SEW|WA_COOP`, `ncei91=USW00094290`) и **Seattle Tacoma AP** (`WA7473`, с 1945-01-01, `TRACKS_STATION=SEA|WA_ASOS`, `ncei91=USW00024233`). Обе без конечной даты. Среди 541 записи отсутствуют строки `Seattle City Area`, `SEAthr` и `SEWthr`. Получено в 00:38:49.062 UTC, 328 603 байта, SHA-256 `0ee679ebbe6f1a5597ab65b9dcc6b2e1177937d9e5e183b8964cb4add8156aac`. [Справочник климатических станций IEM](https://mesonet.agron.iastate.edu/geojson/network.py?network=WACLIMATE)
3. В наблюдательной сети IEM станция `SEW` имеет `climate_site=WA7470`, `ncei91=USW00094290` и архив с 2004-07-28 без конечной даты. Среди 143 записей той же сети также отсутствуют три искомых обозначения. Получено в 00:39:24.040 UTC, 80 930 байт, SHA-256 `a639252f20c743ea3ce932f26045d33f976573f98a427a8c12e8b2de50b18f28`. [Справочник сети WA_COOP](https://mesonet.agron.iastate.edu/geojson/network.py?network=WA_COOP)

Станции SEW и SEA остаются раздельными в наблюдении и расчётах. Сверка выполнена по метаданным и тексту правил. Значения осадков не использовались для выбора станции.

Оригинальные ответы и квитанции времени приёма сохранены на Mac. Для повторения проверки достаточно локальных файлов:

```sh
cd latency/data/dated-records/iem/station-lookup
shasum -a 256 watsea.raw waclimate.raw wacoop.raw
jq '.features[] | select(.id=="WA7470" or .id=="WA7473" or .id=="WATSEA") | [.id,.properties.sname,.properties.archive_begin,.properties.archive_end,.properties.attributes]' waclimate.raw
jq '.features[] | select(.id=="SEW") | .properties' wacoop.raw
rg -i 'Seattle City Area|SEAthr|SEWthr' waclimate.raw wacoop.raw
```

У последней команды проверенный результат — пустой вывод и код 1.
