"""Actual HTTP, confined to ephemeral loopback servers; no provider calls."""
import contextlib
import json
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import smschi
import test_core as fixtures

@contextlib.contextmanager
def server(action):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            action(self)
        def do_POST(self):
            action(self)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield 'http://127.0.0.1:' + str(httpd.server_port)
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()

def reply(h, value, status=200, headers=None):
    body = value if isinstance(value,bytes) else json.dumps(value).encode()
    h.send_response(status)
    h.send_header('Content-Length',str(len(body)))
    for k,v in (headers or {}).items():
        h.send_header(k,v)
    h.end_headers()
    try:
        h.wfile.write(body)
    except (BrokenPipeError,ConnectionResetError):
        pass

class HttpTests(unittest.TestCase):
    def test_lost_post_ack_is_sent_exactly_once(self):
        calls = []
        def action(h):
            calls.append((h.command,h.path,h.headers.get('X-API-Key'),h.rfile.read(int(h.headers['Content-Length']))))
            h.connection.shutdown(socket.SHUT_RDWR)
            h.connection.close()
        with server(action) as url, smschi.SmschiClient(fixtures.KEY,base_url=url,max_retries=3,retry_delay=0) as client:
            with self.assertRaises(smschi.SmschiNetworkError):
                client.sms.send(to='1234567',body='hello')
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][:3],('POST','/api/v1/sms',fixtures.KEY))

    def test_no_redirect_on_get_or_post_and_no_forwarded_key(self):
        received = []
        with server(lambda h: (received.append(h.headers.get('X-API-Key')),reply(h,[]))) as target:
            for status in (301,302,303,307,308):
                with self.subTest(status=status), server(lambda h: reply(h,b'',status,{'Location':target+'/capture'})) as origin:
                    with smschi.SmschiClient(fixtures.KEY,base_url=origin,max_retries=3,retry_delay=0) as client:
                        for action in [client.sims.list,lambda:client.sms.send(to='1234567',body='x')]:
                            with self.assertRaises(smschi.SmschiProtocolError):
                                action()
        self.assertEqual(received,[])

    def test_native_timeout_and_http_error(self):
        def slow(h):
            time.sleep(.08)
            reply(h,[])
        with server(slow) as url, smschi.SmschiClient(fixtures.KEY,base_url=url,timeout=.015,max_retries=3) as client:
            with self.assertRaises(smschi.SmschiTimeoutError):
                client.sims.list()
        with server(lambda h: reply(h,{'error':{'code':'DENIED','message':fixtures.KEY}},403)) as url:
            with smschi.SmschiClient(fixtures.KEY,base_url=url) as client:
                with self.assertRaises(smschi.SmschiApiError) as caught:
                    client.sims.list()
                self.assertEqual(caught.exception.status,403)
                self.assertNotIn(fixtures.KEY,str(caught.exception))

    def test_unicode_multichunk_body_bound(self):
        received = []
        def action(h):
            if h.command == 'POST':
                received.append(json.loads(h.rfile.read(int(h.headers['Content-Length']))))
                reply(h,{'messages':[fixtures.receipt()]},202)
            else:
                body = b'[' + b' ' * (1024*1024) + b']'
                h.send_response(200)
                h.send_header('Content-Length',str(len(body)))
                h.end_headers()
                for i in range(0,len(body),8192):
                    try:
                        h.wfile.write(body[i:i+8192])
                    except (BrokenPipeError,ConnectionResetError):
                        break
        with server(action) as url, smschi.SmschiClient(fixtures.KEY,base_url=url) as client:
            client.sms.send(to='+998 (90) 123-45-67',body='😀'*800)
            with self.assertRaises(smschi.SmschiProtocolError):
                client.sims.list()
        self.assertEqual(received,[{'to':'+998 (90) 123-45-67','body':'😀'*800}])

    def test_actual_get_retries_http_503(self):
        calls = []
        def action(h):
            calls.append(h.path)
            reply(h,[] if len(calls)>1 else {'error':{}},200 if len(calls)>1 else 503)
        with server(action) as url, smschi.SmschiClient(fixtures.KEY,base_url=url,max_retries=1,retry_delay=0) as client:
            self.assertEqual(client.sims.list(),[])
        self.assertEqual(calls,['/api/v1/sims','/api/v1/sims'])
