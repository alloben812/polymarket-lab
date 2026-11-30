# Занятость в США за ноябрь 2026 года

Публикация 4 декабря в 13:30 UTC (08:30 EST). По состоянию на 2026-11-30 открыты два события на сам ноябрьский отчёт, семь рынков по изменению числа рабочих мест и девять по безработице. Один отчёт даёт по одному выигравшему Yes в каждой группе. Точные вопросы, исходные правила, численные границы, conditionId и полные идентификаторы пар токенов каждого рынка сохранены в [employment.json](employment.json).

## Прирост рабочих мест

Из первого абзаца Employment Situation Summary берётся месячное изменение общего числа рабочих мест вне сельского хозяйства (total nonfarm payroll employment). Это оценка опроса предприятий с сезонной корректировкой. В файле границы выражены в **рабочих местах**. Если источник показывает тысячи в таблице B-1, 25 означает 25 000 рабочих мест. При вычитании уровней обе цифры должны относиться к одному выпуску. Пересмотр за прошлый месяц, опубликованный в том же выпуске, относится к другой дате. [Правила семи рынков](https://gamma-api.polymarket.com/events/slug/how-many-jobs-added-in-november-2026)

Точное совпадение с границей относится к верхнему интервалу. Например, +24 000 даёт «<25k», а +25 000 даёт «25k to 50k». Дополнительного округления до ближайших 25 000 нет. Выбор первого ноябрьского числа и сезонной корректировки опирается на названный показатель BLS. В тексте правил по рабочим местам отдельной оговорки о сезонности или последующих пересмотрах нет.

| Значение, рабочие места | Вариант Gamma | ID рынка |
|---|---|---|
| < 25000 | <25k | [6937523](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-less-than-25k-jobs-in-november-2026) |
| [25000, 50000) | 25k to 50k | [6937526](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-between-25k-and-50k-jobs-in-november-2026) |
| [50000, 75000) | 50k to 75k | [6937529](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-between-50k-and-75k-jobs-in-november-2026) |
| [75000, 100000) | 75k to 100k | [6937533](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-between-75k-and-100k-jobs-in-november-2026) |
| [100000, 125000) | 100k to 125k | [6937537](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-between-100k-and-125k-jobs-in-november-2026) |
| [125000, 150000) | 125k to 150k | [6937543](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-between-125k-and-150k-jobs-in-november-2026) |
| ≥ 150000 | 150k+ | [6937546](https://polymarket.com/event/how-many-jobs-added-in-november-2026/will-the-us-add-at-least-150k-jobs-in-november-2026) |

## Уровень безработицы

Берётся U-3 за ноябрь в таблице A-15, колонка с сезонной корректировкой. Единица — процент гражданской рабочей силы. Используется значение первого выпуска с одним десятичным знаком. BLS сообщает 4,1 как 4,1%, в JSON это число 4.1. Ноябрьские правила прямо исключают последующие пересмотры. Для обеих месячных серий, если ноябрьские данные не выйдут к назначенной дате следующего месячного отчёта, применяется значение последнего доступного месяца. [Правила девяти рынков](https://gamma-api.polymarket.com/events/slug/november-unemployment-rate-2026)

| Значение, % | Вариант Gamma | ID рынка |
|---|---|---|
| ≤ 3.8 | ≤3.8% | [6937472](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-3pt8) |
| = 3.9 | 3.9% | [6937474](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-3pt9) |
| = 4 | 4.0% | [6937478](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt0) |
| = 4.1 | 4.1% | [6937481](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt1) |
| = 4.2 | 4.2% | [6937485](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt2) |
| = 4.3 | 4.3% | [6937488](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt3) |
| = 4.4 | 4.4% | [6937494](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt4) |
| = 4.5 | 4.5% | [6937499](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt5) |
| ≥ 4.6 | ≥4.6% | [6937503](https://polymarket.com/event/november-unemployment-rate-2026/will-the-november-2026-unemployment-rate-be-4pt6) |

## Проверка по трём прошлым выпускам

Для каждого значения из первого архива BLS использованы границы именно того месяца. Победитель Gamma подтверждён закрытым рынком со статусом `resolved` и конечной ценой Yes 1, No 0. Полные идентификаторы рассчитанного и фактически выигравшего Yes совпали в шести проверках из шести.

| Месяц данных | Показатель | Первая публикация BLS | Выигравший интервал Gamma | Вычисленный / фактический ID рынка |
|---|---|---:|---|---|
| 2026-08 | Рабочие места | [162 000](https://www.bls.gov/news.release/archives/empsit_09042026.htm) | [150k+](https://gamma-api.polymarket.com/events/slug/how-many-jobs-added-in-august-1786116586124) | 3403945 / 3403945 |
| 2026-08 | Безработица | [4,1%](https://www.bls.gov/news.release/archives/empsit_09042026.htm) | [4.1%](https://gamma-api.polymarket.com/events/slug/august-unemployment-rate-1786116586124) | 3402366 / 3402366 |
| 2026-09 | Рабочие места | [29 000](https://www.bls.gov/news.release/archives/empsit_10022026.htm) | [0 to 50k](https://gamma-api.polymarket.com/events/slug/how-many-jobs-added-in-september-2026) | 4217186 / 4217186 |
| 2026-09 | Безработица | [4,2%](https://www.bls.gov/news.release/archives/empsit_10022026.htm) | [4.2%](https://gamma-api.polymarket.com/events/slug/september-unemployment-rate-2026) | 4217157 / 4217157 |
| 2026-10 | Рабочие места | [165 000](https://www.bls.gov/news.release/archives/empsit_11062026.htm) | [100k+](https://gamma-api.polymarket.com/events/slug/how-many-jobs-added-in-october-2026) | 5211630 / 5211630 |
| 2026-10 | Безработица | [4,1%](https://www.bls.gov/news.release/archives/empsit_11062026.htm) | [4.1%](https://gamma-api.polymarket.com/events/slug/october-unemployment-rate-2026) | 5211634 / 5211634 |

Границы ноябрьских рынков также проверены отдельно. Для рабочих мест проверены 20 значений, включая соседние опубликованные тысячи по обе стороны каждой границы, границы и два крайних значения. Для U-3 проверены все 1001 значения от 0 до 100% с шагом 0,1 п. п. На каждом значении найден ровно один рынок соответствующего события. В каждой паре токены сопоставлены по порядку полей Gamma `outcomes` и `clobTokenIds`.

## Связанные рынки

Отдельное годовое событие содержит пять вложенных порогов U-3 — ≥5,0%, ≥5,5%, ≥6,0%, ≥7,0% и ≥10,0%. Ноябрь может дать Yes сразу нескольким порогам. Значение ниже порога оставляет возможность его достижения в декабре. Исход No определяется после декабрьского отчёта или, если его не выпустят, по данным на 31 марта 2027 года, 23:59 ET. Пять пар токенов и точные правила сохранены в `related_events`. [Годовые пороги U-3](https://gamma-api.polymarket.com/events/slug/how-high-will-us-unemployment-go-in-2026)

Проверены открытые события экономики (275) и макропоказателей (77), теги jobs-report, jobs, unemployment, nfp, nonfarm-payroll, bls и текстовый поиск Gamma. В теге jobs-report найдены два указанных месячных события. [Открытые события jobs-report](https://gamma-api.polymarket.com/events?active=true&closed=false&tag_id=102548&limit=50)

Канадский ноябрьский опрос рабочей силы выходит в тот же день. Его источник — Statistics Canada. Годовой канадский максимум, ноябрьский показатель Южной Кореи, октябрьские вакансии JOLTS, годовые увольнения в американском секторе информации и составное событие по декабрьским U-3 и CPI используют другие данные или периоды. Их ссылки и основания исключения приведены в [employment.json](employment.json).
