#!/usr/bin/env python3
"""Tell the client why a model did not start.

llama-swap answers every failed start with "upstream command exited prematurely" (HTTP 500), which
hides the reason and makes clients retry. A launcher that refuses to start runs this in its place:

  exec refuse-start-server.py --port PORT --message TEXT

It passes llama-swap's health check once, answers every later request with HTTP 400 and TEXT
(clients do not retry a 400), then exits so that the next request runs the launcher's check again."""
import argparse, json, os, signal, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('--port', type=int, required=True)
p.add_argument('--message', required=True)
p.add_argument('--linger', type=float, default=1, help='seconds to stay after the first answer')
p.add_argument('--max-wait', type=float, default=30, help='seconds to stay when no request comes')
a = p.parse_args()
BODY = json.dumps({'error': {'message': a.message, 'type': 'invalid_request_error', 'param': None, 'code': 'insufficient_memory'}}).encode()
lock, healthy, stop_at = threading.Lock(), False, time.monotonic() + a.max_wait


class Handler(BaseHTTPRequestHandler):
    def answer(self):
        global healthy, stop_at
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        with lock:
            check = self.path == '/health' and not healthy
            if check: healthy = True
            # Not reset by later requests. llama-swap asks for /v1/models by itself, that is not a client.
            elif self.path != '/v1/models': stop_at = min(stop_at, time.monotonic() + a.linger)
        body = b'{"status":"ok"}' if check else BODY
        self.send_response(200 if check else 400)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        if self.command != 'HEAD': self.wfile.write(body)

    do_GET = do_POST = do_HEAD = answer
    def log_message(self, *args): pass


signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
server = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
while time.monotonic() < stop_at: time.sleep(0.2)
