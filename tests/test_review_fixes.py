import traceback
import unittest

import smschi
import test_core as fixtures


PRIVATE_MARKER = 'synthetic-private-body-marker'


class FailingClose(fixtures.Fake):
    def __init__(self):
        super().__init__()
        self.close_calls = 0

    def close(self):
        self.close_calls += 1
        raise OSError(PRIVATE_MARKER)


class FailingCloseLookup(fixtures.Fake):
    @property
    def close(self):
        raise OSError(PRIVATE_MARKER)


class CleanupReviewTests(unittest.TestCase):
    def assert_safe_cleanup(self, action):
        try:
            action()
        except Exception as error:
            self.assertIsInstance(error, smschi.SmschiNetworkError)
            self.assertIsNone(error.__cause__)
            self.assertTrue(error.__suppress_context__)
            self.assertNotIn(PRIVATE_MARKER, ''.join(traceback.format_exception(
                type(error), error, error.__traceback__)))
        else:
            self.fail('Expected a safe cleanup error')

    def test_direct_close_scrubs_lookup_and_invocation_and_is_idempotent(self):
        for transport in (FailingClose(), FailingCloseLookup()):
            with self.subTest(transport=type(transport).__name__):
                client = smschi.SmschiClient(fixtures.KEY, transport=transport)
                self.assert_safe_cleanup(client.close)
                client.close()
                if isinstance(transport, FailingClose):
                    self.assertEqual(transport.close_calls, 1)

    def test_clean_body_exit_exposes_only_safe_cleanup_error(self):
        def run():
            with smschi.SmschiClient(fixtures.KEY, transport=FailingClose()):
                pass
        self.assert_safe_cleanup(run)

    def test_active_protocol_error_is_preserved_when_cleanup_fails(self):
        primary = smschi.SmschiProtocolError()
        try:
            with smschi.SmschiClient(fixtures.KEY, transport=FailingClose()):
                raise primary
        except Exception as error:
            self.assertIs(error, primary)
            self.assertNotIn(PRIVATE_MARKER, ''.join(traceback.format_exception(
                type(error), error, error.__traceback__)))
        else:
            self.fail('Expected the primary error')

    def test_cleanup_does_not_swallow_process_control_exceptions(self):
        for exception_type in (KeyboardInterrupt, SystemExit):
            for active_primary in (False, True):
                with self.subTest(exception=exception_type, active_primary=active_primary):
                    class Interrupted(fixtures.Fake):
                        def close(self):
                            raise exception_type()
                    with self.assertRaises(exception_type):
                        with smschi.SmschiClient(fixtures.KEY, transport=Interrupted()):
                            if active_primary:
                                raise smschi.SmschiProtocolError()
