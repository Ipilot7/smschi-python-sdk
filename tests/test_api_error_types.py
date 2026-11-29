import inspect
import typing
import unittest

import smschi
from smschi.models import RateLimit


class ApiErrorTypeTests(unittest.TestCase):
    def test_api_error_public_metadata_annotations(self):
        self.assertEqual(typing.get_type_hints(smschi.SmschiApiError), {
            'status': int, 'code': str, 'details': typing.Any,
            'retry_after': float | None, 'rate_limit': RateLimit,
        })

    def test_api_error_constructor_annotations_and_positional_signature(self):
        self.assertEqual(typing.get_type_hints(smschi.SmschiApiError.__init__), {
            'status': int, 'code': str, 'details': typing.Any,
            'retry_after': float | None, 'rate_limit': RateLimit | None,
            'return': type(None),
        })
        params = inspect.signature(smschi.SmschiApiError).parameters
        self.assertEqual(list(params), ['status', 'code', 'details', 'retry_after', 'rate_limit'])
        for param in params.values():
            self.assertEqual(param.kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        for name in ('status', 'code'):
            self.assertIs(params[name].default, inspect.Parameter.empty)
        for name in ('details', 'retry_after', 'rate_limit'):
            self.assertIsNone(params[name].default)
        details = {'private': 'not in message'}
        limits = {'limit': 100, 'remaining': 0}
        error = smschi.SmschiApiError(429, 'RATE_LIMIT', details, 2.5, limits)
        self.assertEqual((error.status, error.code, error.retry_after), (429, 'RATE_LIMIT', 2.5))
        self.assertIs(error.details, details)
        self.assertIs(error.rate_limit, limits)
        self.assertEqual(smschi.SmschiApiError(500, 'HTTP_500').rate_limit,
                         {'limit': None, 'remaining': None})
