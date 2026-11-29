"""Явно разрешённая отправка одной SMS; по умолчанию отправки нет.

Переменные SMSCHI_API_KEY и SMSCHI_TO задаются только локально.
Пример не загружает .env и никогда не выводит ключ, телефон или текст SMS.
"""

import argparse
import json
import os
import re
import sys


_PLACEHOLDER = re.compile(
    r"placeholder|example|your|replace|change|dummy|demo|test|private|<|>",
    re.IGNORECASE,
)


def _credentials():
    key = os.environ.get("SMSCHI_API_KEY", "")
    recipient = os.environ.get("SMSCHI_TO", "")
    if (
        not re.fullmatch(r"smk_[\x21-\x7e]+", key)
        or _PLACEHOLDER.search(key)
        or len(set(key[4:])) < 2
    ):
        raise ValueError("Настройте SMSCHI_API_KEY без плейсхолдеров.")
    normalized = re.sub(r"[\s.()\-]", "", recipient)
    digits = normalized.lstrip("+")
    if (
        _PLACEHOLDER.search(recipient)
        or not re.fullmatch(r"\+?[0-9]{7,15}", normalized)
        or len(set(digits)) < 2
        or digits in {"1234567", "12345678", "123456789", "1234567890", "0123456789"}
    ):
        raise ValueError("Настройте SMSCHI_TO: разрешённый номер без плейсхолдеров.")
    return key, recipient


def main():
    parser = argparse.ArgumentParser(
        description="Отправка одной реальной SMS только с явным --send."
    )
    parser.add_argument("--send", action="store_true", help="Разрешить одну реальную SMS")
    args = parser.parse_args()
    if not args.send:
        print("Отправка отключена. Для осознанной реальной отправки нужен --send.")
        return 0

    try:
        key, recipient = _credentials()
    except ValueError:
        print("Отправка отключена: проверьте SMSCHI_API_KEY и SMSCHI_TO локально.", file=sys.stderr)
        return 2

    try:
        from smschi import (
            SmschiApiError,
            SmschiClient,
            SmschiError,
            SmschiNetworkError,
            SmschiProtocolError,
            SmschiTimeoutError,
        )
    except ImportError:
        print("SDK недоступен: установите проверенный локальный wheel.", file=sys.stderr)
        return 2

    try:
        with SmschiClient(key, max_retries=0) as client:
            response = client.sms.send(to=recipient, body="Тест интеграции SMSchi")
            accepted = response["messages"][0]
            print(json.dumps(
                {"id": accepted["id"], "status": accepted["status"]},
                ensure_ascii=True,
            ))
        return 0
    except SmschiApiError as error:
        # Не печатать error, details или серверный текст: они могут содержать ПДн.
        status = error.status if type(error.status) is int else None
        print(json.dumps({"error": "API_ERROR", "status": status}), file=sys.stderr)
        print("Не повторяйте отправку автоматически; сначала сверьте состояние.", file=sys.stderr)
    except (SmschiTimeoutError, SmschiNetworkError, SmschiProtocolError):
        print("UNKNOWN OUTCOME: исход отправки неизвестен. Не отправляйте повторно без сверки.", file=sys.stderr)
    except SmschiError:
        print("Ошибка SDK. Не повторяйте отправку без сверки состояния.", file=sys.stderr)
    except Exception:
        # Включает непредвиденный ответ после POST: traceback может раскрыть данные.
        print("Не удалось завершить операцию; возможен UNKNOWN OUTCOME. Нужна сверка, не повтор.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
