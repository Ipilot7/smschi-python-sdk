"""Contract matrix regressions for already-implemented validation branches."""
import copy
import json
import unittest
import smschi
import test_core as fixtures

class ContractTests(unittest.TestCase):
    def test_every_message_field_is_required(self):
        value = fixtures.message()
        for key in value:
            invalid = dict(value)
            del invalid[key]
            with self.subTest(key=key), self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(fixtures.response(invalid))).sms.get('m1')

    def test_every_sim_device_tariff_field_is_required(self):
        sim = dict(id='s',deviceId='d',deviceName='phone',phoneNumber=None,carrier='x',label=None,
                   online=True,enabled=True,available=False,hourlyLimit=0,dailyLimit=1,usage={'hour':0,'day':1})
        device = dict(id='d',name='phone',status='online',battery=None,sims=[sim])
        tariff = dict(id='t',code='trial',name={'uz':'x','ru':'x'},description={'uz':'x','ru':'x'},
                      price=0,durationDays=0,includedSegments=1,maxPhones=1,overageRate=0,sortOrder=-1,isTrial=True,isPayg=False)
        for resource,value in [('sims',sim),('devices',device),('tariffs',tariff)]:
            for key in value:
                invalid = copy.deepcopy(value)
                del invalid[key]
                wire = {'items':[invalid]} if resource == 'tariffs' else [invalid]
                with self.subTest(resource=resource,key=key), self.assertRaises(smschi.SmschiProtocolError):
                    getattr(smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(fixtures.response(wire))),resource).list()

    def test_batch_partial_duplicate_and_maximum_size(self):
        batch = [{'to':'1234567','body':'x'}]*2
        for values in [[fixtures.receipt()], [fixtures.receipt(),fixtures.receipt()]]:
            fake = fixtures.Fake(fixtures.response({'messages':values}))
            with self.subTest(values=values),self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(fixtures.KEY,transport=fake).sms.send_batch(batch)
            self.assertEqual(len(fake.calls),1)
        values = [fixtures.receipt(str(i)) for i in range(1000)]
        fake = fixtures.Fake(fixtures.response({'messages':values},202))
        result = smschi.SmschiClient(fixtures.KEY,transport=fake).sms.send_batch([batch[0]]*1000)
        self.assertEqual(result,{'messages':values})
        self.assertEqual(len(fake.calls),1)
        self.assertEqual(len(json.loads(fake.calls[0][2]['body'])['messages']),1000)

    def test_key_and_service_url_rejections_do_not_echo_values(self):
        for key in ['', 'smk_', 'smk_abc\n', 'smk_abc def', 'smk_é',None,True]:
            with self.subTest(key=key),self.assertRaises((ValueError,TypeError)) as caught:
                smschi.SmschiClient(key)
            if isinstance(key,str) and len(key)>4:
                self.assertNotIn(key,str(caught.exception))
        for url in [' https://secret.invalid','https://secret.invalid\n','https://secret.invalid/#',
                    'https://secret.invalid/?','http://secret.invalid','https://secret.invalid/api/v1',
                    'https://secret.invalid/api/v1///','https://secret@host.invalid',
                    'https://host.invalid:99999','https://host.invalid/\\secret','ftp://secret.invalid',None]:
            with self.subTest(url=url),self.assertRaises((ValueError,TypeError)) as caught:
                smschi.SmschiClient(fixtures.KEY,base_url=url)
            self.assertNotIn('secret',str(caught.exception))
        for url in ['https://host.invalid/prefix/','http://localhost:8000','http://127.0.0.1','http://[::1]:8000']:
            with smschi.SmschiClient(fixtures.KEY,base_url=url):
                pass

    def test_unknown_wire_fields_are_preserved(self):
        value = dict(fixtures.message(),future={'newField':[1,2,3]})
        result = smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(fixtures.response(value))).sms.get('m1')
        self.assertEqual(result,value)
        self.assertIs(type(result),dict)

    def test_nonfinite_nested_json_and_bad_utf8_are_rejected(self):
        for raw in [b'[{"x":NaN}]',b'[{"x":Infinity}]',b'[{"x":-Infinity}]',b'[{"x":1e999}]',b'["\xff"]']:
            with self.subTest(raw=raw),self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(smschi.TransportResponse(200,{},raw))).sims.list()

    def test_html_api_errors_use_safe_fallback_code(self):
        raw = ('<html>'+fixtures.KEY+'</html>').encode()
        with self.assertRaises(smschi.SmschiApiError) as caught:
            smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake(smschi.TransportResponse(502,{},raw))).sims.list()
        self.assertEqual(caught.exception.code,'HTTP_502')
        self.assertIsNone(caught.exception.details)
        self.assertNotIn(fixtures.KEY,repr(caught.exception))

    def test_status_timeout_and_protocol_failures_do_not_retry_get(self):
        for result in [TimeoutError('slow'),fixtures.response({}),smschi.TransportResponse(302,{},b'')]:
            with self.subTest(result=result):
                fake = fixtures.Fake(result)
                with self.assertRaises(smschi.SmschiError):
                    smschi.SmschiClient(fixtures.KEY,transport=fake,max_retries=3,retry_delay=0).sims.list()
                self.assertEqual(len(fake.calls),1)
