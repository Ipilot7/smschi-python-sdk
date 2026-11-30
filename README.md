# SMSchi SDK для Python

[![PyPI](https://img.shields.io/pypi/v/smschi-sdk)](https://pypi.org/project/smschi-sdk/)

**SDK SMSchi:** [JavaScript / TypeScript · npm](https://www.npmjs.com/package/@smschi/sdk) · [Python · PyPI](https://pypi.org/project/smschi-sdk/) · [Dart · pub.dev](https://pub.dev/packages/smschi_sdk)

**`smschi-sdk` 0.1.0**, импорт **`smschi`**, Python **≥3.10**. Синхронный клиент на стандартной библиотеке Python, без runtime-зависимостей. Лицензия MIT, полный текст — в `LICENSE`.

Пакет **опубликован в [PyPI](https://pypi.org/project/smschi-sdk/)**. Исходники доступны в [GitHub](https://github.com/Ipilot7/smschi-python-sdk). Публикация пакета не означает проверенную реальную доставку SMS.

## Установка из PyPI

```sh
python -m pip install smschi-sdk
```

Для фиксации этой версии: `python -m pip install smschi-sdk==0.1.0`. Импорт: `from smschi import SmschiClient`.

## Локальная установка

Получите локально собранный wheel у владельца SDK. В активированном виртуальном окружении, из каталога с этим файлом:

```sh
python -m pip install --no-index --no-deps ./smschi_sdk-0.1.0-py3-none-any.whl
```

Команда не обращается к реестру пакетов. Для установки готового wheel не нужны инструменты сборки SDK. Сборка из исходников — отдельный шаг: для неё нужны инструменты и build-зависимости, указанные в метаданных проекта. Здесь не предлагается устанавливать их из сети или выполнять установку из исходников вместо проверенного wheel.

## Ключ и безопасный запуск

Нужен API-ключ SMSchi, передаваемый как `X-API-Key`: **не JWT и не пароль кабинета**. Формат — `smk_`, затем хотя бы один печатный ASCII-символ без пробелов (`U+0021`–`U+007E`). Храните ключ только в доверенном серверном окружении; не помещайте его в URL, исходники, логи или сообщения об ошибках.

Пример использует переменные окружения; значения ниже специально непригодны для отправки:

```dotenv
SMSCHI_API_KEY=PRIVATE_API_KEY_PLACEHOLDER
SMSCHI_TO=PRIVATE_PHONE_PLACEHOLDER
```

Файл `.env` автоматически не загружается. Задайте реальные значения локально средствами своего окружения, не передавайте ключ и телефон в чат. Используйте только разрешённый получателем тестовый номер.

`examples/send.py` **не отправляет SMS без явного `--send`** и отказывается работать с отсутствующими значениями и очевидными плейсхолдерами:

```sh
python examples/send.py
# Реальная отправка, только после осознанной настройки окружения:
python examples/send.py --send
```

Каждый запуск с `--send` и настоящими данными создаёт **новую SMS**. Это не health-check и не проверка синтаксиса. Отказ от плейсхолдеров — дополнительная защита, а не доказательство согласия получателя или действительности ключа.

Минимальный код ниже также выполняет реальную отправку, если его запустить с настоящими переменными:

```python
import os
from smschi import SmschiClient

with SmschiClient(os.environ["SMSCHI_API_KEY"]) as client:
    response = client.sms.send(
        to=os.environ["SMSCHI_TO"],
        body="Тест интеграции SMSchi",
    )
    accepted = response["messages"][0]
    print({"id": accepted["id"], "status": accepted["status"]})
```

**202 Accepted означает только принятие в очередь, не отправку и не доставку.** Ответы — обычные `dict` и `list`; обращайтесь через `message["status"]`, а не `message.status`. Поля ответов сохраняют серверный `camelCase`, это не dataclass-модели.

## Настройки и жизненный цикл

```python
from smschi import SmschiClient

# api_key — ключ из защищённого окружения, не строка из примера.
with SmschiClient(
    api_key,
    base_url="https://smschi.uz",
    timeout=15.0,
    max_retries=0,
    retry_delay=0.25,
) as client:
    message = client.sms.get("message-id", timeout=5.0)
```

| Параметр | Значение |
| --- | --- |
| `api_key` | Обязательный валидный API-ключ с префиксом `smk_` |
| `base_url` | По умолчанию `https://smschi.uz`; origin с необязательным префиксом развёртывания, **без `/api/v1`** |
| `timeout` | По умолчанию `15.0` **секунд**; переопределяется у отдельной операции |
| `max_retries` | Целое от 0 до 3, по умолчанию 0; дополнительные попытки только безопасных GET |
| `retry_delay` | По умолчанию `0.25` **секунды**, базовая задержка повторов GET |
| `transport` | Необязательная подстановка транспорта для интеграции и автономных тестов; по умолчанию используется стандартная библиотека |

Сигнатура конструктора: `SmschiClient(api_key, *, base_url='https://smschi.uz', timeout=15.0, max_retries=0, retry_delay=0.25, transport=None)`.

Требуется HTTPS; HTTP допустим только для loopback, например `localhost`, `127.0.0.1`, `[::1]`. Не включайте в `base_url` query string, fragment или учётные данные. SDK сам добавляет API-пути; префикс `/api/v1` в настройках не нужен и недопустим.

Используйте контекстный менеджер либо вызывайте `client.close()` в `finally`. Клиент синхронный: async-методов и методов отмены нет. Пользовательский транспорт также не должен раскрывать ключи, заголовки, номера и тела запросов в диагностике. Детальный протокол реализации транспорта здесь не описывается.

## Доступные методы

Аргументы после `*` передаются только по имени. Все значения `timeout`, `poll_interval`, `retry_delay`, `retry_after` измеряются **в секундах**, не миллисекундах.

| Метод | HTTP | Форма результата |
| --- | --- | --- |
| `sms.send(*, to, body, sim_id=None, device_id=None, from_number=None, timeout=None)` | POST `/api/v1/sms` | `{"messages": [...]}` |
| `sms.send_batch(messages, *, timeout=None)` | POST `/api/v1/sms` | `{"messages": [...]}` |
| `sms.get(id, *, timeout=None)` | GET `/api/v1/sms/:id` | Словарь сообщения |
| `sms.wait(id, *, until='sent', poll_interval=1.0, timeout=60.0)` | Повторные GET `/api/v1/sms/:id` | Словарь сообщения, включая `failed` |
| `sims.list(*, timeout=None)` | GET `/api/v1/sims` | Список, без обёртки `items` |
| `devices.list(*, timeout=None)` | GET `/api/v1/devices` | Список, без обёртки `items` |
| `tariffs.list(*, timeout=None)` | GET `/api/v1/tariffs` | `{"items": [...]}` |

У тарифов публичный HTTP endpoint, но конструктору SDK всё равно нужен ключ. SDK не предоставляет методы JWT/login, кошелька, платежей, подписок, регистрации webhook, входящих SMS, WebSocket или административного кабинета.

### Одиночная и пакетная отправка

Одиночная отправка принимает Python-имена аргументов: `sim_id` → `simId`, `device_id` → `deviceId`, `from_number` → `from`. Обязательны `to` и `body`; необязательные поля допускают `None`, а переданные ID должны быть непустыми строками.

В пакет передаётся **список словарей уже с wire-ключами** `to`, `body`, `simId`, `deviceId`, `from`:

```python
# Альтернатива одиночной отправке, а не дополнительная отправка той же SMS.
response = client.sms.send_batch([
    {
        "to": recipient,
        "body": "Тест интеграции SMSchi",
        "simId": None,
        "deviceId": None,
        "from": None,
    },
])
```

Не передавайте `{"messages": [...]}` в `send` или `send_batch`: пакетную обёртку формирует SDK. Одиночный метод не принимает словарь позиционным аргументом.

- `body`: **1–1600 единиц UTF-16**, не `len(body)` в Python и не число тарифицируемых SMS-сегментов. Символ вне BMP, например многие emoji, занимает две единицы UTF-16.
- Телефон: 7–15 цифр с необязательным начальным `+`; при проверке допускаются пробелы, дефисы, точки и скобки. Префикс `+998` не навязывается. Для проверки используется нормализованная копия, исходное значение передаётся серверу.
- Пакет: **1–1000 сообщений**, один POST. Автоматического разбиения на части, частичных повторов и idempotency key нет.
- Даже допустимый по количеству пакет может превышать серверный лимит размера JSON, особенно при длинном Unicode-тексте. Не рассчитывайте на автоматическое разбиение.
- Элемент `response["messages"]`: `id`, `to`, `status`, `simId`, `deviceId`; последние два могут быть `None`. Принятие не возвращает тело и время доставки.

### Статусы и ожидание

```python
message = client.sms.wait(
    "message-id",
    until="delivered",
    poll_interval=2.0,
    timeout=60.0,
)
if message["status"] == "failed":
    # Не отправляйте повторно автоматически; сначала сверка причины и состояния.
    pass
```

Статусы: `queued`, `dispatched`, `sent`, `delivered`, `failed`.

- По умолчанию `until="sent"`: завершение на `sent`, `delivered` или `failed`.
- Для `until="delivered"`: завершение на `delivered` или `failed`.
- **`failed` возвращается как словарь сообщения, не как исключение.**
- `sent` не равно `delivered`; отчёт о доставке может не поступить.
- HTTP-ошибки polling не скрываются. Каждый GET расходует лимит API-запросов; увеличивайте интервал при ожидании нескольких сообщений.
- Тайм-аут ожидания вызывает `SmschiTimeoutError`, но не меняет серверный статус и не отзывает принятую SMS.

Тайм-ауты ограничивают отдельные блокирующие сетевые операции; дополнительно проверяется монотонный бюджет операции, для `wait` — бюджет всего ожидания, включая GET и паузы. Это **не точная гарантия жёсткого wall-clock дедлайна**: разрешение DNS и блокирующие операции не гарантированно прерываются ровно в заданный момент. Превышение времени не доказывает отказ сервера.

### Поля ответов

Полный словарь сообщения дополнительно содержит `body`, `source` (`dashboard`, `api`, `autoreply`), `simPhoneNumber`, `requestedSimId`, `requestedDeviceId`, `requestedFrom`, `apiKeyId`, `attempts`, `error`, `lastError`, `parts`, `createdAt`, `dispatchedAt`, `sentAt`, `deliveredAt`, `failedAt`. Времена — строки, а не `datetime`; времена кроме `createdAt` могут быть `None`. Необязательные ссылки, ошибки и `parts` также допускают `None`. Эти данные могут быть персональными: не логируйте ответ целиком.

```python
sims = client.sims.list()
devices = client.devices.list()
tariffs = client.tariffs.list()["items"]
```

- SIM: `id`, `phoneNumber`, `carrier`, `label`, `deviceId`, `deviceName`, `online`, `enabled`, `available`, `hourlyLimit`, `dailyLimit`, `usage` с `hour` и `day`. `phoneNumber` и `label` могут быть `None`. Это публичная модель, без dashboard-полей `slotIndex`, `subscriptionId`, `minIntervalSec`.
- Устройство: `id`, `name`, `status` (`online` / `offline`), `battery` (число либо `None`), `sims` (список словарей SIM).
- Тариф: `id`, `code`, локализованные `name` и `description` с ключами `uz`, `ru`; числовые `price`, `durationDays`, `includedSegments`, `maxPhones`, `overageRate`, `sortOrder`; булевы `isTrial`, `isPayg`. Чтение каталога не покупает тариф и не рассчитывает окончательную стоимость.

После проверки ответа SDK приводит целочисленные JSON-числа (включая запись `1.0`) к Python `int` **только** в известных полях DTO: `Message.attempts` и `parts`; SIM `hourlyLimit`, `dailyLimit`, `usage.hour`, `usage.day`; устройство `battery` и те же поля вложенных SIM; тариф `price`, `durationDays`, `includedSegments`, `maxPhones`, `overageRate`, `sortOrder`. Допустимые `None` и уже целые значения сохраняются. Неизвестные поля (включая целые и дробные `float`), остальные значения, ключи и структура `dict`/`list` не преобразуются; временные метки остаются строками. Булевы значения не принимаются за числа, проверки конечности, целочисленности и безопасного диапазона сохраняются.

## Ошибки, повторы и неизвестный исход

```python
from smschi import (
    SmschiClient,
    SmschiError,
    SmschiApiError,
    SmschiNetworkError,
    SmschiTimeoutError,
    SmschiProtocolError,
)
```

`SmschiError` — базовая ошибка SDK. `SmschiApiError` содержит `status`, `code`, `details`, `retry_after` (секунды либо `None`) и `rate_limit` (словарь с `limit` и `remaining`). Сообщения ошибок безопасные, но **`details` может содержать чувствительные данные**. Ошибки сети, тайм-аута и некорректного ответа представлены отдельными классами. Ошибки локальной валидации следует отличать от HTTP-ответа: это не подтверждение серверного отказа.

Не логируйте исключение целиком, `details`, тело SMS, телефон, ключ, заголовки или полный ответ. Для диагностики достаточно фиксированной категории ошибки и при необходимости числового HTTP-статуса; `retry_after` и `rate_limit` используйте для управления нагрузкой, не для повторной отправки.

**POST никогда не повторяется SDK**, даже при `max_retries=3`, 429, 5xx, тайм-ауте или сетевом сбое. Повторы GET по умолчанию также отключены. При включении допустимы не более трёх дополнительных попыток для временных сетевых ошибок и HTTP 429/500/502/503/504, с учётом `Retry-After` и бюджета операции. Большая задержка сервера **не сокращается**, чтобы повторить раньше: если ожидание не укладывается в допустимый бюджет, операция заканчивается ошибкой. `Retry-After` не разрешает автоматический повтор POST.

**Тайм-аут, потеря соединения или некорректный ответ после POST означают НЕИЗВЕСТНЫЙ ИСХОД (UNKNOWN OUTCOME), а не гарантированный отказ. Нельзя слепо отправлять SMS повторно.** Если получен ID — проверяйте его через `sms.get` / `sms.wait`. Если ID не получен — сверяйте состояние в кабинете или через оператора. SDK не предоставляет поиск по клиентскому idempotency key. Прекращение локального ожидания не отменяет отправку на сервере.

## Проверка примера без отправки

Из корня исходников можно проверить только синтаксис, без импорта SDK, запуска примера, сетевых запросов и создания `__pycache__`:

```sh
python -c 'from pathlib import Path; p = Path("examples/send.py"); compile(p.read_text(encoding="utf-8"), str(p), "exec"); print("syntax OK")'
```

Эта проверка не доказывает успешную авторизацию, доступность API, отправку, доставку, стоимость или совместимость с будущими изменениями сервера. Здесь не заявляются результаты production-проверок отправки или доставки SMS.
