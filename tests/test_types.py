import importlib
import pathlib
import typing
import unittest
import smschi
import test_core as fixtures

class TypeTests(unittest.TestCase):
    def test_public_resource_methods_have_typed_returns(self):
        client = smschi.SmschiClient(fixtures.KEY,transport=fixtures.Fake())
        for method in (client.sms.send,client.sms.send_batch,client.sms.get,client.sms.wait,
                       client.sims.list,client.devices.list,client.tariffs.list):
            with self.subTest(method=method.__name__):
                self.assertIn('return',typing.get_type_hints(method))
        self.assertEqual(typing.get_type_hints(client.sms.get)['return'].__name__,'Message')

    def test_required_dto_fields_and_pep561_marker(self):
        models = importlib.import_module('smschi.models')
        self.assertEqual(set(models.Message.__required_keys__),set(fixtures.message()))
        expected = {
            'AcceptedMessage': {'id','to','status','simId','deviceId'},
            'Sim': {'id','phoneNumber','carrier','label','deviceId','deviceName','online','enabled','available','hourlyLimit','dailyLimit','usage'},
            'Device': {'id','name','status','battery','sims'},
            'Tariff': {'id','code','name','description','price','durationDays','includedSegments','maxPhones','overageRate','sortOrder','isTrial','isPayg'},
            'TariffListResponse': {'items'}, 'SendSmsResponse': {'messages'},
            'LocalizedText': {'uz','ru'}, 'SimUsage': {'hour','day'},
        }
        for name, keys in expected.items():
            with self.subTest(name=name):
                self.assertEqual(set(getattr(models,name).__required_keys__),keys)
        self.assertEqual(set(models.SendSmsInput.__required_keys__),{'to','body'})
        self.assertEqual(set(models.SendSmsInput.__optional_keys__),{'simId','deviceId','from'})
        self.assertTrue(pathlib.Path(smschi.__file__).with_name('py.typed').is_file())
        hints = typing.get_type_hints(smschi.SmschiClient.sms.fget) if isinstance(getattr(smschi.SmschiClient,'sms',None),property) else typing.get_type_hints(smschi.SmschiClient)
        self.assertIn('sms', hints)
