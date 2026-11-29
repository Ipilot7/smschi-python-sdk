"""Safe exceptions: details are intentionally not included in messages or repr."""
from typing import Any
from .models import RateLimit

class SmschiError(Exception):
    """Base for SDK runtime failures (not local input validation)."""

class SmschiApiError(SmschiError):
    status: int
    code: str
    details: Any
    retry_after: float | None
    rate_limit: RateLimit

    def __init__(self, status: int, code: str, details: Any = None,
                 retry_after: float | None = None, rate_limit: RateLimit | None = None) -> None:
        self.status, self.code, self.details = status, code, details
        self.retry_after = retry_after
        self.rate_limit = rate_limit or {'limit': None, 'remaining': None}
        super().__init__('SMSchi API error: ' + code + ' (HTTP ' + str(status) + ')')

class SmschiNetworkError(SmschiError):
    code = 'NETWORK_ERROR'
    def __init__(self):
        super().__init__('Network request failed; the outcome of an SMS submission may be unknown')

class SmschiTimeoutError(SmschiError):
    code = 'TIMEOUT'
    def __init__(self):
        super().__init__('SMSchi operation timed out; this does not cancel a queued SMS')

class SmschiProtocolError(SmschiError):
    code = 'INVALID_RESPONSE'
    def __init__(self):
        super().__init__('SMSchi returned an invalid or unexpected response')
