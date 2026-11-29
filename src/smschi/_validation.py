"""Input validation; messages deliberately never include supplied values."""
import math
import re
from urllib.parse import quote, urlsplit, urlunsplit


def seconds(value, *, zero=False, maximum=None):
    if type(value) not in (int, float):
        raise TypeError('Invalid duration')
    try:
        valid = math.isfinite(value) and (value >= 0 if zero else value > 0)
    except OverflowError:
        valid = False
    if not valid or (maximum is not None and value > maximum):
        raise ValueError('Invalid duration')
    return float(value)


def valid_unicode(value):
    if not isinstance(value, str):
        return False
    try:
        value.encode('utf-8')
        return True
    except UnicodeError:
        return False


def phone(value):
    # ECMAScript whitespace differs from Python's \s (notably BOM and U+001C).
    formatting = r'[\u0009-\u000d\u0020\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\-().]'
    return valid_unicode(value) and re.fullmatch(r'\+?[0-9]{7,15}', re.sub(formatting, '', value)) is not None


def sms_input(data):
    if not isinstance(data, dict) or set(data) - {'to','body','simId','deviceId','from'}:
        raise TypeError('Invalid SMS input')
    body = data.get('body')
    if not phone(data.get('to')) or not valid_unicode(body) or not 1 <= len(body.encode('utf-16-le')) // 2 <= 1600:
        raise ValueError('Invalid SMS phone or body')
    for key in ('simId','deviceId'):
        value = data.get(key)
        if value is not None and (not valid_unicode(value) or not value):
            raise ValueError('Invalid routing identifier')
    if data.get('from') is not None and not phone(data['from']):
        raise ValueError('Invalid sender phone')
    return dict(data)


def identifier(value):
    if not valid_unicode(value) or value in ('', '.', '..'):
        raise ValueError('Invalid message identifier')
    return quote(value, safe='')


def base_url(value):
    if not valid_unicode(value) or any(ord(c) <= 32 or ord(c) == 127 for c in value) or '\\' in value or '?' in value or '#' in value:
        raise ValueError('Invalid service URL')
    try:
        url = urlsplit(value)
        port = url.port
        valid = bool(url.hostname) and not url.username and not url.password and '@' not in url.netloc
        valid = valid and (url.scheme == 'https' or (url.scheme == 'http' and url.hostname in ('localhost','127.0.0.1','::1')))
        path = url.path.rstrip('/')
        valid = valid and not path.endswith('/api/v1')
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('Invalid service URL') from None
    return urlunsplit((url.scheme, url.netloc, path, '', ''))
