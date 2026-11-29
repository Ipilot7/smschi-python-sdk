"""Synchronous urllib transport: no redirects, bounded streams, safe failures.

Timeouts apply to blocking network operations. DNS cannot be hard-cancelled;
monotonic checks detect budget overruns when control returns to Python.
"""
import socket
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Mapping, Protocol
from .errors import SmschiError, SmschiNetworkError, SmschiTimeoutError, SmschiProtocolError
from ._response import MAX_BODY

@dataclass
class TransportResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes

class Transport(Protocol):
    def request(self, method: str, url: str, *, headers: Mapping[str, str],
                body: bytes | None, timeout: float) -> TransportResponse: ...

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class UrllibTransport:
    """Default transport. Every HTTP response stream is closed before returning."""
    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(_NoRedirect())
        self._closed = False

    def close(self) -> None:
        self._closed = True

    def request(self, method: str, url: str, *, headers: Mapping[str, str],
                body: bytes | None, timeout: float) -> TransportResponse:
        if self._closed:
            raise ValueError('Transport is closed')
        deadline = time.monotonic() + timeout
        stream = None
        try:
            request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
            if time.monotonic() >= deadline:
                raise SmschiTimeoutError()
            try:
                stream = self._opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as error:
                stream = error
            if time.monotonic() >= deadline:
                raise SmschiTimeoutError()
            chunks, size = [], 0
            while True:
                if time.monotonic() >= deadline:
                    raise SmschiTimeoutError()
                # read1 performs at most one buffered/raw read, allowing checks
                # between chunks even when a peer trickles a multipart body.
                read = getattr(stream, 'read1', stream.read)
                chunk = read(min(65536, MAX_BODY + 1 - size))
                if time.monotonic() >= deadline:
                    raise SmschiTimeoutError()
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_BODY:
                    raise SmschiProtocolError()
                chunks.append(chunk)
            return TransportResponse(stream.code, dict(stream.headers.items()), b''.join(chunks))
        except SmschiError:
            raise
        except (TimeoutError, socket.timeout):
            raise SmschiTimeoutError() from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)) or time.monotonic() >= deadline:
                raise SmschiTimeoutError() from None
            raise SmschiNetworkError() from None
        except Exception:
            if time.monotonic() >= deadline:
                raise SmschiTimeoutError() from None
            raise SmschiNetworkError() from None
        finally:
            if stream is not None:
                failed = sys.exc_info()[0] is not None
                try:
                    stream.close()
                except Exception:
                    # A cleanup failure must not turn a timeout/protocol error
                    # into a retryable network error.
                    if not failed:
                        raise SmschiNetworkError() from None
