"""Bounded JSON parsing and safe HTTP error metadata."""
import json
import math
import re
import time
from email.utils import parsedate_to_datetime
from collections.abc import Mapping
from .errors import SmschiApiError, SmschiProtocolError
from ._schemas import success, normalize_success, SAFE
from ._validation import valid_unicode

MAX_BODY = 1024 * 1024

def header_integer(value):
    if isinstance(value,str) and re.fullmatch('[0-9]+',value):
        significant = value.lstrip('0') or '0'
        if len(significant) > 16:
            return None
        n = int(significant)
        return n if n <= SAFE else None
    return None

def retry_after(value):
    if not isinstance(value,str):
        return None
    if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',value):
        # Saturation is metadata only: its large value still prevents early retries.
        try:
            return min(float(value), float(SAFE))
        except (ValueError, OverflowError):
            return float(SAFE)
    try:
        n = parsedate_to_datetime(value).timestamp() - time.time()
        return min(max(0.0,n),float(SAFE)) if math.isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None

def _constant(value):
    raise ValueError('Nonfinite JSON')

def _finite(v):
    if isinstance(v,float):
        return math.isfinite(v)
    if isinstance(v,str):
        return valid_unicode(v)
    if isinstance(v,dict):
        return all(valid_unicode(k) and _finite(x) for k,x in v.items())
    if isinstance(v,list):
        return all(_finite(x) for x in v)
    return True

def parse(response, method, path, data):
    if (type(getattr(response,'status',None)) is not int or not 100 <= response.status <= 599
        or not isinstance(getattr(response,'headers',None),Mapping) or not isinstance(getattr(response,'body',None),bytes)
        or len(response.body) > MAX_BODY or 300 <= response.status < 400):
        raise SmschiProtocolError() from None
    value = None
    try:
        value = json.loads(response.body.decode('utf-8'),parse_constant=_constant)
        if not _finite(value):
            raise ValueError('Nonfinite JSON')
    except (ValueError, UnicodeError, RecursionError):
        if 200 <= response.status < 300:
            raise SmschiProtocolError() from None
    if not 200 <= response.status < 300:
        headers = {k.lower():v for k,v in response.headers.items() if isinstance(k,str)}
        raw = value.get('error',{}) if isinstance(value,dict) else {}
        raw = raw if isinstance(raw,dict) else {}
        code = raw.get('code')
        if not isinstance(code,str) or re.fullmatch('[A-Z][A-Z0-9_]{0,63}',code) is None:
            code = 'HTTP_' + str(response.status)
        details = raw.get('details') if isinstance(raw.get('details'),dict) else None
        raise SmschiApiError(response.status,code,details,retry_after(headers.get('retry-after')),
            {'limit':header_integer(headers.get('x-ratelimit-limit')),
             'remaining':header_integer(headers.get('x-ratelimit-remaining'))}) from None
    if not success(value,method,path,data):
        raise SmschiProtocolError() from None
    normalize_success(value,method,path)
    return value
