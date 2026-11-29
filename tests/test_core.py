import json
import unittest
import smschi

KEY = 'smk_test-secret'

def receipt(id='m1', status='queued'):
    return dict(id=id, to='+998901234567', status=status, simId=None, deviceId=None)

def message(id='m1', status='sent'):
    return dict(receipt(id, status), body='hello', source='api', attempts=0, parts=None,
                createdAt='today', **dict.fromkeys(('simPhoneNumber','requestedSimId',
                'requestedDeviceId','requestedFrom','apiKeyId','error','lastError',
                'dispatchedAt','sentAt','deliveredAt','failedAt')))

class Fake:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []
        self.closed = False
    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result
    def close(self):
        self.closed = True

def response(value, status=200, headers=None):
    return smschi.TransportResponse(status, headers or {}, json.dumps(value).encode())

class ClientTests(unittest.TestCase):
    def test_wait_terminal_states_and_overall_budget(self):
        import time
        for until, statuses in [('sent',['queued','dispatched','sent']),('sent',['delivered']),
                                 ('delivered',['sent','delivered']),('delivered',['failed'])]:
            with self.subTest(until=until,statuses=statuses):
                fake = Fake(*(response(message(status=s)) for s in statuses))
                result = smschi.SmschiClient(KEY,transport=fake).sms.wait('m1',until=until,poll_interval=.001,timeout=.5)
                self.assertEqual(result['status'],statuses[-1])
                self.assertEqual(len(fake.calls),len(statuses))
                self.assertLessEqual(fake.calls[0][2]['timeout'],.5)
        fake = Fake(response(message(status='queued')))
        client = smschi.SmschiClient(KEY,transport=fake)
        start = time.monotonic()
        with self.assertRaises(smschi.SmschiTimeoutError):
            client.sms.wait('m1',poll_interval=1,timeout=.01)
        self.assertLess(time.monotonic()-start,.3)
        self.assertEqual(len(fake.calls),1)
        for kwargs in [dict(until='queued'),dict(poll_interval=0),dict(timeout=float('inf'))]:
            with self.assertRaises((ValueError,TypeError)):
                client.sms.wait('m1',**kwargs)

    def test_errors_are_scrubbed_and_metadata_preserved(self):
        fake = Fake(response({'error':{'code':'RATE_LIMIT','message':KEY,'details':{'secret':KEY}}}, 429,
            {'rEtRy-AfTeR':'2.5','x-ratelimit-limit':'100','X-RATELIMIT-REMAINING':'0'}))
        with self.assertRaises(smschi.SmschiApiError) as caught:
            smschi.SmschiClient(KEY, transport=fake).sims.list()
        error = caught.exception
        self.assertIsInstance(error, smschi.SmschiError)
        self.assertEqual((error.status,error.code,error.retry_after), (429,'RATE_LIMIT',2.5))
        self.assertEqual(error.rate_limit, {'limit':100,'remaining':0})
        self.assertEqual(error.details, {'secret':KEY})
        self.assertNotIn(KEY, str(error))
        self.assertNotIn(KEY, repr(error))
        for raw, cls in [(OSError(KEY), smschi.SmschiNetworkError), (TimeoutError(KEY), smschi.SmschiTimeoutError)]:
            with self.assertRaises(cls) as caught:
                smschi.SmschiClient(KEY, transport=Fake(raw)).sims.list()
            self.assertNotIn(KEY, str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)

    def test_strict_response_schemas_and_json(self):
        bad = [b'NaN', b'{}', b'[]', b'\xff', b'{', b'x'*(1048576+1)]
        for body in bad:
            with self.subTest(body_size=len(body)), self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(KEY, transport=Fake(smschi.TransportResponse(200, {}, body))).sms.get('m1')
        for value in [message('wrong'), dict(message(), attempts=True), dict(message(), source='bad'), receipt()]:
            with self.subTest(value=value), self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(KEY, transport=Fake(response(value))).sms.get('m1')
        for items in [[], [receipt(),receipt()], [dict(receipt(),deviceId=1)]]:
            with self.subTest(items=items), self.assertRaises(smschi.SmschiProtocolError):
                smschi.SmschiClient(KEY, transport=Fake(response({'messages':items}))).sms.send(to='1234567',body='x')
        valid = message('a/b ?')
        fake = Fake(response(valid))
        self.assertEqual(smschi.SmschiClient(KEY, transport=fake).sms.get('a/b ?'), valid)
        self.assertTrue(fake.calls[0][1].endswith('/sms/a%2Fb%20%3F'))

    def test_list_full_dtos(self):
        sim = dict(id='s',deviceId='d',deviceName='phone',phoneNumber=None,carrier='x',label=None,
                   online=True,enabled=True,available=False,hourlyLimit=0,dailyLimit=1,usage={'hour':0,'day':1})
        device = dict(id='d',name='phone',status='online',battery=99,sims=[sim])
        tariff = dict(id='t',code='trial',name={'uz':'x','ru':'x'},description={'uz':'x','ru':'x'},
                      price=0,durationDays=0,includedSegments=1,maxPhones=1,overageRate=0,sortOrder=-1,isTrial=True,isPayg=False)
        for path, valid, invalid in [('sims',[sim],[dict(sim,hourlyLimit=True)]),
                ('devices',[device],[dict(device,sims=[dict(sim,usage={'hour':True,'day':0})])]),
                ('tariffs',{'items':[tariff]},{'items':[dict(tariff,maxPhones=0)]})]:
            fake = Fake(response(valid),response(invalid))
            resource = getattr(smschi.SmschiClient(KEY,transport=fake),path)
            self.assertEqual(resource.list(),valid)
            with self.assertRaises(smschi.SmschiProtocolError):
                resource.list()

    def test_local_validation_and_batch(self):
        for options in [dict(api_key='bad'), dict(api_key=KEY, base_url='http://example.com'),
                        dict(api_key=KEY, base_url='https://x/api/v1/'),
                        dict(api_key=KEY, base_url='https://x/?a=b'),
                        dict(api_key=KEY, base_url='https://u:p@x'),
                        dict(api_key=KEY, base_url='https://x/\\\\evil'),
                        dict(api_key=KEY, timeout=float('nan')), dict(api_key=KEY, timeout=True),
                        dict(api_key=KEY, max_retries=True), dict(api_key=KEY, max_retries=4),
                        dict(api_key=KEY, retry_delay=61)]:
            with self.subTest(options=options), self.assertRaises((TypeError, ValueError)):
                smschi.SmschiClient(**options)
        fake = Fake(response({'messages':[receipt('a'),receipt('b')]}))
        client = smschi.SmschiClient(KEY, transport=fake)
        for to, body in [('123','hello'), ('１２３４５６７','hello'), ('1234567',''),
                         ('1234567','😀'*801), ('1234567','\ud800')]:
            with self.subTest(to=to), self.assertRaises((TypeError, ValueError)):
                client.sms.send(to=to, body=body)
        for batch in [[], [{}], [{'to':'1234567','body':'x','extra':1}],
                      [{'to':'1234567','body':'x','simId':''}], [{}]*1001, 'bad']:
            with self.subTest(batch_type=type(batch)), self.assertRaises((TypeError, ValueError)):
                client.sms.send_batch(batch)
        batch = ({'to':'1234567','body':'😀'*800}, {'to':'1234567','body':'x','simId':None})
        self.assertEqual(len(client.sms.send_batch(batch)['messages']), 2)
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(json.loads(fake.calls[0][2]['body']), {'messages':list(batch)})
        for id in ['', '.', '..', '\ud800', None]:
            with self.assertRaises((TypeError, ValueError)):
                client.sms.get(id)

    def test_single_send_wire_context_and_public_tariffs(self):
        fake = Fake(response({'messages':[receipt()]}, 202), response({'items':[]}))
        with smschi.SmschiClient(KEY, transport=fake, base_url='https://example.com/prefix/') as client:
            self.assertNotIn(KEY, repr(client))
            result = client.sms.send(to='+998 (90) 123-45-67', body='hello', sim_id='s', device_id='d', from_number='+998901234567')
            self.assertEqual(result['messages'][0]['status'], 'queued')
            self.assertEqual(client.tariffs.list(), {'items':[]})
        method, url, options = fake.calls[0]
        self.assertEqual((method,url), ('POST','https://example.com/prefix/api/v1/sms'))
        self.assertEqual(options['headers']['X-API-Key'], KEY)
        self.assertEqual(json.loads(options['body']), {'to':'+998 (90) 123-45-67','body':'hello','simId':'s','deviceId':'d','from':'+998901234567'})
        self.assertNotIn('X-API-Key', fake.calls[1][2]['headers'])
        self.assertTrue(fake.closed)
        with self.assertRaises(ValueError):
            client.tariffs.list()
