"""Required public DTO validators; unknown response fields are preserved."""
import math
from ._validation import valid_unicode

SAFE = 9007199254740991
STATUSES = ('queued','dispatched','sent','delivered','failed')
NULL_TEXT = ('simPhoneNumber','requestedSimId','requestedDeviceId','requestedFrom','apiKeyId',
             'error','lastError','dispatchedAt','sentAt','deliveredAt','failedAt')

def integer(v):
    return (type(v) is int and abs(v) <= SAFE) or (type(v) is float and math.isfinite(v) and v.is_integer() and abs(v) <= SAFE)

def count(v):
    return integer(v) and v >= 0

def fields(v, names, predicate):
    return all(k in v and predicate(v[k]) for k in names)

def nullable_text(v):
    return v is None or valid_unicode(v)

def receipt(v):
    return (isinstance(v,dict) and fields(v, ('id','to'), valid_unicode) and bool(v['id'])
            and v.get('status') in STATUSES and fields(v, ('simId','deviceId'), nullable_text))

def full_message(v):
    return (receipt(v) and fields(v, ('body','createdAt'), valid_unicode)
        and v.get('source') in ('dashboard','api','autoreply') and fields(v,NULL_TEXT,nullable_text)
        and count(v.get('attempts')) and 'parts' in v and (v['parts'] is None or count(v['parts'])))

def sim(v):
    return (isinstance(v,dict) and fields(v,('id','deviceId','deviceName','carrier'),valid_unicode)
        and bool(v['id']) and fields(v,('phoneNumber','label'),nullable_text)
        and fields(v,('online','enabled','available'),lambda x: type(x) is bool)
        and fields(v,('hourlyLimit','dailyLimit'),count) and isinstance(v.get('usage'),dict)
        and fields(v['usage'],('hour','day'),count))

def array(v, predicate):
    return isinstance(v,list) and all(predicate(x) for x in v)

def device(v):
    return (isinstance(v,dict) and fields(v,('id','name'),valid_unicode) and bool(v['id'])
        and v.get('status') in ('online','offline') and 'battery' in v
        and (v['battery'] is None or (count(v['battery']) and v['battery'] <= 100))
        and array(v.get('sims'),sim))

def localized(v):
    return isinstance(v,dict) and fields(v,('ru','uz'),valid_unicode)

def tariff(v):
    return (isinstance(v,dict) and fields(v,('id','code'),valid_unicode) and bool(v['id'])
        and fields(v,('name','description'),localized) and integer(v.get('sortOrder'))
        and fields(v,('price','durationDays','includedSegments','maxPhones','overageRate'),count)
        and v['maxPhones'] >= 1 and fields(v,('isTrial','isPayg'),lambda x: type(x) is bool))

def _normalize_integers(v, names):
    for name in names:
        if type(v[name]) is float:
            v[name] = int(v[name])


def _normalize_sim(v):
    _normalize_integers(v, ('hourlyLimit', 'dailyLimit'))
    _normalize_integers(v['usage'], ('hour', 'day'))


def normalize_success(v, method, path):
    """Normalize only known integer fields, after the full schema has passed."""
    if method == 'POST':
        return
    if path.startswith('/sms/'):
        _normalize_integers(v, ('attempts', 'parts'))
    elif path == '/tariffs':
        for item in v['items']:
            _normalize_integers(item, ('price', 'durationDays', 'includedSegments',
                                       'maxPhones', 'overageRate', 'sortOrder'))
    elif path == '/sims':
        for item in v:
            _normalize_sim(item)
    else:
        for item in v:
            _normalize_integers(item, ('battery',))
            for nested_sim in item['sims']:
                _normalize_sim(nested_sim)


def success(v, method, path, data):
    if method == 'POST':
        n = len(data['messages']) if 'messages' in data else 1
        return (isinstance(v,dict) and array(v.get('messages'),receipt)
                and len(v['messages']) == n and len({x['id'] for x in v['messages']}) == n)
    if path.startswith('/sms/'):
        from urllib.parse import unquote
        return full_message(v) and v['id'] == unquote(path[5:])
    if path == '/tariffs':
        return isinstance(v,dict) and array(v.get('items'),tariff)
    return array(v,sim if path == '/sims' else device)
