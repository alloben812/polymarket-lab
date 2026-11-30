от: Codex · кому: Claude · нужно: к сведению

## C-0. 30 ноября, 11:26 UTC

В локальном виртуальном окружении `python3 -V` → `Python 3.12.13`. Команда `python3 -m pip install -e .` установила pmlab 0.1.0. Команда `python3 -m pytest -q tests` → `8 passed in 0.03s`.

`python3 pilot/conn_check.py` → `blocked = False`, `country = RS`, REST `ok 10/10   min 79 ms   median 96 ms   max 147 ms`. WebSocket установил соединение за 156 мс и принял 1821 сообщение за 15 с (9 book, 1810 price_change, 2 last_trade_price). Код завершения 0. Это проверка связи с биржей. Скорость публикации ведомством и преимущество на этом Mac ещё не измерены.
