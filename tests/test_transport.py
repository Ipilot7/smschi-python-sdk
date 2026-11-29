import io
import unittest
from unittest.mock import patch
import urllib.error
import smschi
import test_core as fixtures

class TrackingStream(io.BytesIO):
    code = 200
    headers = {}
    def __init__(self, body=b'[]', fail_read=False, fail_close=False):
        super().__init__(body)
        self.fail_read,self.fail_close = fail_read,fail_close
        self.close_count = 0
    def read1(self, n=-1):
        if self.fail_read:
            raise OSError(fixtures.KEY)
        return super().read1(n)
    def close(self):
        self.close_count += 1
        super().close()
        if self.fail_close:
            raise OSError(fixtures.KEY)

class TransportTests(unittest.TestCase):
    def test_all_streams_close_on_success_body_error_and_bound(self):
        for stream, expected in [(TrackingStream(),None),(TrackingStream(fail_read=True),smschi.SmschiNetworkError),
                                 (TrackingStream(b' '*1048577),smschi.SmschiProtocolError)]:
            transport = smschi.UrllibTransport()
            with patch.object(transport._opener,'open',return_value=stream):
                if expected:
                    with self.assertRaises(expected):
                        transport.request('GET','https://example.com',headers={},body=None,timeout=1)
                else:
                    self.assertEqual(transport.request('GET','https://example.com',headers={},body=None,timeout=1).body,b'[]')
            self.assertTrue(stream.closed)
            self.assertEqual(stream.close_count,1)

    def test_stream_close_error_never_leaks_raw_exception(self):
        transport = smschi.UrllibTransport()
        stream = TrackingStream(fail_close=True)
        with patch.object(transport._opener,'open',return_value=stream):
            with self.assertRaises(smschi.SmschiNetworkError) as caught:
                transport.request('GET','https://example.com',headers={},body=None,timeout=1)
        self.assertNotIn(fixtures.KEY,str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertTrue(stream.closed)

    def test_stream_close_does_not_replace_primary_protocol_error(self):
        transport = smschi.UrllibTransport()
        stream = TrackingStream(b' ' * 1048577,fail_close=True)
        with patch.object(transport._opener,'open',return_value=stream):
            with self.assertRaises(smschi.SmschiProtocolError):
                transport.request('GET','https://example.com',headers={},body=None,timeout=1)
        self.assertTrue(stream.closed)

    def test_http_error_stream_is_read_and_closed(self):
        transport = smschi.UrllibTransport()
        stream = TrackingStream(b'{"error":{}}')
        error = urllib.error.HTTPError('https://example.com',403,fixtures.KEY,{},stream)
        with patch.object(transport._opener,'open',side_effect=error):
            response = transport.request('GET','https://example.com',headers={},body=None,timeout=1)
        self.assertEqual(response.status,403)
        self.assertEqual(response.body,b'{"error":{}}')
        self.assertTrue(stream.closed)

    def test_transport_close_and_client_close_are_idempotent(self):
        transport = smschi.UrllibTransport()
        transport.close()
        transport.close()
        with self.assertRaises(ValueError):
            transport.request('GET','https://example.com',headers={},body=None,timeout=1)
        fake = fixtures.Fake()
        with self.assertRaises(RuntimeError):
            with smschi.SmschiClient(fixtures.KEY,transport=fake):
                raise RuntimeError('external')
        self.assertTrue(fake.closed)
