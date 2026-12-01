# Первый ноябрьский CLM Центрального парка. Срез 1 декабря 2026, 13:51 UTC

**Месячный бюллетень NWS для Central Park NY сообщил 5,70″.** Исследовательская метка YES попала в уже выигравшую корзину 4,25–5,75″. Последняя из шести корзин закрылась в 12:15:22.295491 UTC. Бюллетень вышел через 1 ч 32 мин 37,704509 с после закрытия, а Mac получил его ещё через 2 мин 13,852983 с. Открытых корзин к получению документа — 0. Причинных входов и покупок по правилу первого CLM — 0.

| Событие | UTC |
|---|---|
| Gamma впервые вернула полную лестницу с одним YES и пятью NO | 12:40:18.715 |
| Прямой ответ Gamma подтвердил все выплаты | 12:40:42.654 |
| Последний ответ IEM без документа | 13:45:13.014676 |
| Время выпуска на бюллетене NWS | 13:48 |
| Запрос с Mac и первый полученный ответ с текстом | 13:50:13.291035 → 13:50:13.852983 |
| Предусмотренный протоколом такт «выпуск + 10 минут» | 13:58 |

От закрытия выигравшей корзины до получения текста прошло **1 ч 34 мин 51,557492 с**. На момент среза 13:58 ещё не наступило. Предшествующие CLI и CF6 Центрального парка также дали 5,70″. Контракт требует окончательного значения осадков в разделе NOAA *Monthly summarized data* для ряда Central Park NY. В бюллетене NWS подтверждены станция, месяц и число. Статус финализации значения в указанной контрактом таблице остаётся непроверенным. [Первичный ответ IEM с текстом NWS](nyc-clm-first-response-1350.json.gz) · [Подтверждение шести выплат](nyc_final_1240.md) · [Предшествующий CF6](nyc_cf6_1022.md)

Повтор из корня клона на Mac проверяет хеши распакованного HTTP-ответа и текста, состав предыдущего опроса, первый ноябрьский CLM в локальной базе, шесть закрытий и обе исходные квитанции Gamma. Время появления текста в сети между опросами неизвестно.

```sh
latency/.venv/bin/python - <<'PY'
import gzip, json, re
from contextlib import closing
from decimal import Decimal
from hashlib import sha256

from latency.dated_records.nyc_final_1240 import FINAL, EID, ns_iso, report, settlement_rows
from latency.dated_records.seattle_cli_window import ROOT, publications, readonly

product = "202612011348-KOKX-CXUS51-CLMNYC"
response = gzip.decompress(FINAL.with_name("nyc-clm-first-response-1350.json.gz").read_bytes())
history, received = publications([], product)
previous, first = history["polls"]
row = history["target"]
assert previous["count"] == 0 and first["count"] == 1
assert first["body_sha256"] == sha256(response).hexdigest() == "05199d62235b084ad3f9b5f1c60210b354ea5a293b3a41e993d9512a0e2f626e"
item, = json.loads(response)["results"]
text = item["data"]
assert first["target_sha256"] == sha256(text.encode()).hexdigest() == "70cd8d26b018f22aedf0d7300c2b11e76c87e4d133442ef96fc58a0aab9c67e5"
assert "CENTRAL PARK NY CLIMATE SUMMARY FOR THE MONTH OF NOVEMBER 2026" in text
amount = Decimal(re.search(r"^TOTALS\s+([0-9.]+)", text.split("PRECIPITATION (INCHES)", 1)[1], re.M)[1])
assert amount == Decimal("5.70") and row["official_finalization_confirmed"] is False
with closing(readonly(ROOT / "iem/evidence.sqlite")) as db:
    observed = [pid for pid, info in db.execute(
        "SELECT product_id,info FROM products WHERE pil='CLMNYC' AND seen<=?",
        (ns_iso("2026-12-01T13:51:00+00:00") / 10**9,)) if json.loads(info)["november"]]
assert observed == [product]

bundle = json.loads(gzip.decompress(FINAL.read_bytes()))
city = next(e for e in report(bundle, bundle["numeric_sources"])["events"] if e["event_id"] == EID)
legs = {m["condition_id"]: m for m in city["markets"]}
gamma = settlement_rows(legs)
winner = legs[gamma["first_direct"]["cid"]]
assert city["publication_required"] == "finalized" and city["exact_settlement_value"] is None
assert Decimal(winner["lower_inclusive"]) <= amount < Decimal(winner["upper_exclusive"])
payouts = [leg["latest"]["binary_settlement"] for leg in legs.values()]
close = max(ns_iso(leg["latest"]["closed_time"]) for leg in legs.values())
assert payouts.count("Yes") == 1 and payouts.count("No") == 5 and winner["latest"]["binary_settlement"] == "Yes"
assert close == ns_iso(gamma["first_list"]["market_close"])
issue = ns_iso(item["utcvalid"].replace("Z", "+00:00"))
tick = ns_iso(row["decision_protocol_utc"])
assert close < ns_iso(gamma["first_list"]["received_utc"]) < ns_iso(gamma["first_direct"]["received_utc"]) < issue < received < tick
assert tick == issue + 600 * 10**9
print("previous_received_ns, first_received_ns", previous["received_ns"], received)
print("prior_response_sha256", previous["body_sha256"])
print("CLM, winning market, counts", amount, winner["market_id"], payouts.count("Yes"), payouts.count("No"))
print("seconds after last close (issue, receipt, scheduled tick)", *(Decimal(t-close) / 10**9 for t in (issue, received, tick)))
print("first Gamma list/direct SHA-256", *(gamma[k]["response_sha256"] for k in ("first_list", "first_direct")))
PY
```

```text
previous_received_ns, first_received_ns 1796132713014676000 1796133013852983000
prior_response_sha256 48c8f1811c89c5c1adc2c762cd82fe1cde55e046ba20548ad021e31169fe4061
CLM, winning market, counts 5.70 6422709 1 5
seconds after last close (issue, receipt, scheduled tick) 5557.704509 5691.557492 6157.704509
first Gamma list/direct SHA-256 3a34467d2ef06213312a06e9260d96b44e612c33262b30c3a5293259cccb1d9e 11a7897b711c17cbbde8bac7f14f1d83bc3d4f5c60ca3d931d87a7c2137b2a04
```
