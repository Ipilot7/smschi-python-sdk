import copy
import typing
import unittest

import smschi
from smschi import models
import test_core as fixtures


SIM_INTEGERS = ('hourlyLimit', 'dailyLimit')
TARIFF_INTEGERS = ('price', 'durationDays', 'includedSegments', 'maxPhones', 'overageRate', 'sortOrder')


def sim():
    return dict(id='s', deviceId='d', deviceName='phone', phoneNumber=None,
                carrier='x', label=None, online=True, enabled=True, available=False,
                hourlyLimit=3, dailyLimit=4, usage={'hour': 1, 'day': 2})


def tariff():
    return dict(id='t', code='trial', name={'uz': 'x', 'ru': 'x'},
                description={'uz': 'x', 'ru': 'x'}, price=0, durationDays=30,
                includedSegments=100, maxPhones=1, overageRate=2, sortOrder=-1,
                isTrial=True, isPayg=False)


def unknown_values():
    # Field names that are integers in another DTO must not be normalized here.
    return {'attempts': 9.0, 'battery': 8.0, 'fraction': 1.25,
            'list': [2.0, 3.5, {'hour': 4.0}], 'null': None, 'bool': True,
            'text': '1.0', 'empty': {}, 'keys': {'0': 0.0}}


class NumericNormalizationTests(unittest.TestCase):
    def fetch(self, family, value):
        client = smschi.SmschiClient(fixtures.KEY, transport=fixtures.Fake(fixtures.response(value)))
        return client.sms.get('m1') if family == 'message' else getattr(client, family).list()

    def assert_wire_equal(self, actual, expected):
        self.assertIs(type(actual), type(expected))
        if isinstance(expected, dict):
            self.assertEqual(list(actual), list(expected))
            for key in expected:
                self.assert_wire_equal(actual[key], expected[key])
        elif isinstance(expected, list):
            self.assertEqual(len(actual), len(expected))
            for a, e in zip(actual, expected):
                self.assert_wire_equal(a, e)
        else:
            self.assertEqual(actual, expected)

    def check_normalized(self, family, value, targets):
        expected = copy.deepcopy(value)
        for target, fields in targets:
            for field in fields:
                target[field] = float(target[field])
        # The expected object retains int values at exactly the known DTO paths.
        self.assert_wire_equal(self.fetch(family, value), expected)

    def test_message_integers_are_normalized_and_unknown_values_preserved(self):
        value = dict(fixtures.message(), attempts=1, parts=2, unknown=unknown_values())
        self.check_normalized('message', value, [(value, ('attempts', 'parts'))])
        self.assertIs(typing.get_type_hints(models.Message)['attempts'], int)
        self.assertEqual(typing.get_type_hints(models.Message)['parts'], int | None)

    def test_sim_integers_and_usage_are_normalized(self):
        value = [dict(sim(), unknown=unknown_values())]
        value[0]['usage']['unknown'] = unknown_values()
        self.check_normalized('sims', value, [(value[0], SIM_INTEGERS), (value[0]['usage'], ('hour', 'day'))])
        for model, fields in ((models.Sim, SIM_INTEGERS), (models.SimUsage, ('hour', 'day'))):
            for field in fields:
                self.assertIs(typing.get_type_hints(model)[field], int)

    def test_device_battery_and_nested_sims_are_normalized(self):
        value = [dict(id='d', name='phone', status='online', battery=99,
                      sims=[dict(sim(), unknown=unknown_values())], unknown=unknown_values())]
        nested_sim = value[0]['sims'][0]
        self.check_normalized('devices', value, [(value[0], ('battery',)),
                              (nested_sim, SIM_INTEGERS), (nested_sim['usage'], ('hour', 'day'))])
        self.assertEqual(typing.get_type_hints(models.Device)['battery'], int | None)

    def test_tariff_integers_are_normalized_and_wrapper_preserved(self):
        value = {'items': [dict(tariff(), unknown=unknown_values())], 'unknown': unknown_values()}
        value['items'][0]['name']['unknown'] = 2.0
        self.check_normalized('tariffs', value, [(value['items'][0], TARIFF_INTEGERS)])
        for field in TARIFF_INTEGERS:
            self.assertIs(typing.get_type_hints(models.Tariff)[field], int)

    def test_actual_integers_and_nullable_fields_remain_unchanged(self):
        values = [('message', fixtures.message()), ('sims', [sim()]),
                  ('devices', [dict(id='d', name='phone', status='offline', battery=None, sims=[sim()])]),
                  ('tariffs', {'items': [tariff()]})]
        for family, value in values:
            with self.subTest(family=family):
                self.assert_wire_equal(self.fetch(family, value), value)

    def test_invalid_known_integer_values_still_raise_protocol_errors(self):
        for invalid in (True, 1.5, float('inf'), float('nan'), 9007199254740992):
            values = [('message', dict(fixtures.message(), attempts=invalid)),
                      ('sims', [dict(sim(), hourlyLimit=invalid)]),
                      ('sims', [dict(sim(), usage={'hour': invalid, 'day': 0})]),
                      ('devices', [dict(id='d', name='phone', status='online', battery=invalid, sims=[])]),
                      ('tariffs', {'items': [dict(tariff(), price=invalid)]})]
            for family, value in values:
                with self.subTest(family=family, invalid=invalid), self.assertRaises(smschi.SmschiProtocolError):
                    self.fetch(family, value)

    def test_send_receipt_unknown_numeric_fields_are_not_normalized(self):
        value = {'messages': [dict(fixtures.receipt(), attempts=1.0, unknown=unknown_values())]}
        client = smschi.SmschiClient(fixtures.KEY, transport=fixtures.Fake(fixtures.response(value, 202)))
        self.assert_wire_equal(client.sms.send(to='1234567', body='x'), value)
