import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import smschi
import test_core as fixtures

class EdgeTests(unittest.TestCase):
    def test_phone_format_whitespace_matches_javascript(self):
        fake = fixtures.Fake(fixtures.response({'messages':[fixtures.receipt()]}))
        client = smschi.SmschiClient(fixtures.KEY,transport=fake)
        original = '\ufeff+998\u00a0(90)\u2028 123-45-67'
        client.sms.send(to=original,body='x')
        import json
        self.assertEqual(json.loads(fake.calls[0][2]['body'])['to'],original)
        with self.assertRaises((TypeError,ValueError)):
            client.sms.send(to='123\x1c4567',body='x')

    def test_rate_headers_with_leading_zeroes(self):
        fake = fixtures.Fake(fixtures.response({},429,{'X-RateLimit-Limit':'0'*100+'42','X-RateLimit-Remaining':'9'*100}))
        with self.assertRaises(smschi.SmschiApiError) as caught:
            smschi.SmschiClient(fixtures.KEY,transport=fake).sims.list()
        self.assertEqual(caught.exception.rate_limit,{'limit':42,'remaining':None})

    def test_malformed_transport_responses_are_protocol_errors(self):
        for value in [None, SimpleNamespace(status=200), SimpleNamespace(status=True,headers={},body=b'[]'),
                      SimpleNamespace(status=200,headers=None,body=b'[]'),
                      SimpleNamespace(status=200,headers={},body='[]')]:
            with self.subTest(value=value), self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(value)).sims.list()

    def test_invalid_unicode_anywhere_is_protocol_error(self):
        for value in [dict(fixtures.message(),unknown='\ud800'), dict(fixtures.message(),**{'\ud800':1})]:
            with self.subTest(value=value), self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(fixtures.response(value))).sms.get('m1')

    def test_integer_valued_json_numbers_follow_javascript_contract(self):
        value = dict(fixtures.message(),attempts=1.0,parts=0.0)
        self.assertEqual(smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(fixtures.response(value))).sms.get('m1'),value)

    def test_never_retries_post_any_failure(self):
        for result in [OSError('lost'),TimeoutError('slow'),fixtures.response({'error':{}},429),fixtures.response({'error':{}},503)]:
            with self.subTest(result=result):
                fake = fixtures.Fake(result)
                with self.assertRaises(smschi.SmschiError):
                    smschi.SmschiClient(fixtures.KEY,transport=fake,max_retries=3,retry_delay=0).sms.send(to='1234567',body='x')
                self.assertEqual(len(fake.calls),1)

    def test_get_retry_status_allowlist_and_limit(self):
        for status in [400,401,403,404,408,409,422,429,500,501,502,503,504]:
            with self.subTest(status=status):
                fake = fixtures.Fake(*(fixtures.response({'error':{}},status) for _ in range(4)))
                with self.assertRaises(smschi.SmschiApiError):
                    smschi.SmschiClient(fixtures.KEY,transport=fake,max_retries=3,retry_delay=0).sims.list()
                self.assertEqual(len(fake.calls),4 if status in (429,500,502,503,504) else 1)
        fake = fixtures.Fake(OSError('lost'),fixtures.response([]))
        self.assertEqual(smschi.SmschiClient(fixtures.KEY,transport=fake,max_retries=1,retry_delay=0).sims.list(),[])
        self.assertEqual(len(fake.calls),2)

    def test_retry_after_never_shortened_and_backoff_is_bounded(self):
        for value in ['9'*5000, '61', '5']:
            with self.subTest(value_size=len(value)):
                fake = fixtures.Fake(fixtures.response({'error':{}},429,{'Retry-After':value}))
                with self.assertRaises(smschi.SmschiApiError) as caught:
                    smschi.SmschiClient(fixtures.KEY,transport=fake,max_retries=3,retry_delay=0,timeout=.1).sims.list()
                self.assertGreaterEqual(caught.exception.retry_after,5)
                self.assertEqual(len(fake.calls),1)
        fake = fixtures.Fake(fixtures.response({},503),fixtures.response({},503),fixtures.response([]))
        with patch('smschi.time.sleep') as sleep:
            self.assertEqual(smschi.SmschiClient(fixtures.KEY,transport=fake,max_retries=2,retry_delay=.25).sims.list(),[])
        self.assertEqual([c.args[0] for c in sleep.call_args_list],[.25,.5])

    def test_overrun_injected_transport_returns_timeout_not_success_or_retry(self):
        class Slow:
            def request(self,*args,**kwargs):
                time.sleep(.02)
                return fixtures.response([])
        with self.assertRaises(smschi.SmschiTimeoutError):
            smschi.SmschiClient(fixtures.KEY,transport=Slow(),timeout=.005,max_retries=3).sims.list()

    def test_invalid_request_timeout_is_local_without_transport_call(self):
        fake = fixtures.Fake()
        client = smschi.SmschiClient(fixtures.KEY,transport=fake)
        for value in [0,-1,True,float('nan'),'secret']:
            with self.subTest(value=value), self.assertRaises((TypeError,ValueError)):
                client.sims.list(timeout=value)
        self.assertEqual(fake.calls,[])
