"""Dependency-free synchronous SMSchi client. Wire dictionaries are preserved."""
from __future__ import annotations

import json
import re
import time
from typing import Any, Generic, Literal, TypeVar, cast

from ._validation import base_url as validate_base, seconds, sms_input, identifier
from .errors import (
    SmschiError, SmschiApiError, SmschiNetworkError, SmschiTimeoutError,
    SmschiProtocolError,
)
from ._response import parse
from .models import Message, SendSmsInput, SendSmsResponse, Sim, Device, TariffListResponse
from .transport import TransportResponse, Transport, UrllibTransport

__all__ = [
    'SmschiClient', 'SmschiError', 'SmschiApiError', 'SmschiNetworkError',
    'SmschiTimeoutError', 'SmschiProtocolError', 'TransportResponse',
    'Transport', 'UrllibTransport',
]

_Result = TypeVar('_Result')
_RETRY_STATUSES = (429, 500, 502, 503, 504)


class _Sms:
    def __init__(self, client: SmschiClient) -> None:
        self._client = client

    def send(self, *, to: str, body: str, sim_id: str | None = None,
             device_id: str | None = None, from_number: str | None = None,
             timeout: float | None = None) -> SendSmsResponse:
        """Submit once. HTTP 202/queued does not mean sent or delivered."""
        data: dict[str, Any] = {'to': to, 'body': body}
        for key, value in [('simId', sim_id), ('deviceId', device_id), ('from', from_number)]:
            if value is not None:
                data[key] = value
        return cast(SendSmsResponse, self._client._request('POST', '/sms', sms_input(data), timeout))

    def send_batch(self, messages: list[SendSmsInput] | tuple[SendSmsInput, ...], *,
                   timeout: float | None = None) -> SendSmsResponse:
        """Submit 1..1000 wire-key dictionaries in exactly one POST, without retry."""
        if not isinstance(messages, (list, tuple)) or not 1 <= len(messages) <= 1000:
            raise ValueError('Batch must contain 1..1000 messages')
        data = {'messages': [sms_input(item) for item in messages]}
        return cast(SendSmsResponse, self._client._request('POST', '/sms', data, timeout))

    def get(self, message_id: str, *, timeout: float | None = None) -> Message:
        return cast(Message, self._client._request('GET', '/sms/' + identifier(message_id), None, timeout))

    def wait(self, message_id: str, *, until: Literal['sent', 'delivered'] = 'sent',
             poll_interval: float = 1.0, timeout: float = 60.0) -> Message:
        """Poll until sent/delivered/failed. A timeout does not cancel the SMS."""
        path = '/sms/' + identifier(message_id)
        if until not in ('sent', 'delivered'):
            raise ValueError('Invalid terminal status')
        interval = seconds(poll_interval)
        deadline = time.monotonic() + seconds(timeout)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SmschiTimeoutError() from None
            result = cast(Message, self._client._request(
                'GET', path, None, min(self._client._timeout, remaining)))
            if time.monotonic() >= deadline:
                raise SmschiTimeoutError() from None
            if result['status'] in ('failed', 'delivered') or (until == 'sent' and result['status'] == 'sent'):
                return result
            time.sleep(min(interval, max(0.0, deadline - time.monotonic())))


class _List(Generic[_Result]):
    def __init__(self, client: SmschiClient, path: str) -> None:
        self._client, self._path = client, path

    def list(self, *, timeout: float | None = None) -> _Result:
        return cast(_Result, self._client._request('GET', self._path, None, timeout))


class SmschiClient:
    """Synchronous client. Timeout units are seconds, not milliseconds.

    Budgets are checked with a monotonic clock around blocking operations.
    DNS cannot be hard-cancelled; no hard wall-clock interrupt is promised.
    Closing the client also closes an injected transport if it has close().
    """
    sms: _Sms
    sims: _List[list[Sim]]
    devices: _List[list[Device]]
    tariffs: _List[TariffListResponse]

    def __init__(self, api_key: str, *, base_url: str = 'https://smschi.uz',
                 timeout: float = 15.0, max_retries: int = 0, retry_delay: float = 0.25,
                 transport: Transport | None = None) -> None:
        if not isinstance(api_key, str) or re.fullmatch(r'smk_[\x21-\x7e]+', api_key) is None:
            raise ValueError('A valid smk_ API key is required')
        if type(max_retries) is not int or not 0 <= max_retries <= 3:
            raise ValueError('Invalid retry count')
        if transport is not None and not callable(getattr(transport, 'request', None)):
            raise TypeError('Invalid transport')
        self._key, self._base, self._timeout = api_key, validate_base(base_url), seconds(timeout)
        self._max_retries = max_retries
        self._retry_delay = seconds(retry_delay, zero=True, maximum=60)
        self._transport = transport if transport is not None else UrllibTransport()
        self._closed = False
        self.sms = _Sms(self)
        self.sims = _List(self, '/sims')
        self.devices = _List(self, '/devices')
        self.tariffs = _List(self, '/tariffs')

    def __repr__(self) -> str:
        return '<SmschiClient>'

    def __enter__(self) -> SmschiClient:
        if self._closed:
            raise ValueError('Client is closed')
        return self

    def __exit__(self, *args: Any) -> None:
        try:
            self.close()
        except SmschiNetworkError:
            if not args or args[0] is None:
                raise
            # Cleanup must not replace an already-active primary exception.

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                close = getattr(self._transport, 'close', None)
                if close:
                    close()
            except Exception:
                raise SmschiNetworkError() from None

    def _request(self, method: str, path: str, data: Any, timeout: float | None) -> Any:
        if self._closed:
            raise ValueError('Client is closed')
        headers = {'Accept': 'application/json'}
        if path != '/tariffs':
            headers['X-API-Key'] = self._key
        if data is not None:
            headers['Content-Type'] = 'application/json'
        budget = self._timeout if timeout is None else seconds(timeout)
        deadline = time.monotonic() + budget
        body = None if data is None else json.dumps(data).encode()
        for attempt in range(self._max_retries + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SmschiTimeoutError() from None
            try:
                try:
                    result = self._transport.request(method, self._base + '/api/v1' + path,
                        headers=dict(headers), body=body, timeout=remaining)
                except SmschiError:
                    raise
                except TimeoutError:
                    raise SmschiTimeoutError() from None
                except Exception:
                    if time.monotonic() >= deadline:
                        raise SmschiTimeoutError() from None
                    raise SmschiNetworkError() from None
                if time.monotonic() >= deadline:
                    raise SmschiTimeoutError() from None
                value = parse(result, method, path, data)
                if time.monotonic() >= deadline:
                    raise SmschiTimeoutError() from None
                return value
            except SmschiError as error:
                if time.monotonic() >= deadline:
                    raise SmschiTimeoutError() from None
                transient = isinstance(error, SmschiNetworkError) or (
                    isinstance(error, SmschiApiError) and error.status in _RETRY_STATUSES)
                if method != 'GET' or not transient or attempt >= self._max_retries:
                    raise
                delay = max(self._retry_delay * 2 ** attempt, getattr(error, 'retry_after', None) or 0)
                if delay > 60 or delay >= deadline - time.monotonic():
                    raise
                time.sleep(delay)
