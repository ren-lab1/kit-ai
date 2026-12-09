from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'client'))
import local_transport


class LocalTransport(unittest.TestCase):
    def test_local_cancel_and_no_redirect(self):
        received, release, cancelled = threading.Event(), threading.Event(), threading.Event()
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                calls.append(1)
                self.send_response(200)
                self.send_header('Content-Length','100')
                self.end_headers()
                self.wfile.write(b'{')
                self.wfile.flush()
                received.set()
                release.wait(3)
            def do_GET(self):
                self.send_response(302)
                self.send_header('Location','https://example.invalid/')
                self.end_headers()
            def log_message(self,*_):
                pass
        errors=[]
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            with patch.object(local_transport,'PORT',server.server_port):
                transport=local_transport.LocalModelTransport(cancelled.is_set,deadline=time.monotonic()+5)
                base=f'http://127.0.0.1:{server.server_port}'
                try:
                    with self.assertRaisesRegex(RuntimeError,'302'):
                        transport.open(base+'/api/tags')
                    with self.assertRaises(ValueError):
                        transport.open('https://example.invalid/api/chat')
                    def run():
                        try:
                            with transport.open(urllib.request.Request(base+'/api/chat',data=b'{}')) as response:
                                response.read(100)
                        except Exception as error:
                            errors.append(error)
                    request=threading.Thread(target=run)
                    request.start()
                    self.assertTrue(received.wait(2))
                    began=time.monotonic()
                    cancelled.set()
                    request.join(1)
                    self.assertFalse(request.is_alive())
                    self.assertLess(time.monotonic()-began,1)
                    self.assertIsInstance(errors[0],local_transport.ModelCancelled)
                    self.assertEqual(calls,[1])
                finally:
                    release.set()
                    server.shutdown()
                    worker.join(2)
