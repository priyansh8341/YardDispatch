"""Serve the local YardDispatch demo with Python's standard library."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from intake import EXAMPLE, suggest
from planner import BASE, BASELINE, EXTRA, TRUCKS, plan, read_orders


ASSETS = Path(__file__).resolve().parent / 'web'
STATIC = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
    '/style.css': ('style.css', 'text/css; charset=utf-8'),
}


class Handler(BaseHTTPRequestHandler):
    def send(self, data: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def reply(self, data, status=200):
        self.send(json.dumps(data, ensure_ascii=False).encode(), 'application/json; charset=utf-8', status)

    def do_GET(self):
        route = self.path.split('?', 1)[0]
        if route in STATIC:
            filename, content_type = STATIC[route]
            self.send((ASSETS / filename).read_bytes(), content_type)
        elif route == '/api/demo':
            self.reply({'orders': [order.as_dict() for order in BASE], 'urgentOrder': EXTRA.as_dict(),
                        'trucks': [{'name': name, 'capacity': size} for name, size in TRUCKS], 'example': EXAMPLE})
        else:
            self.reply({'error': 'Page unavailable.'}, 404)

    def do_POST(self):
        if self.path not in ('/api/plan', '/api/suggest'):
            self.reply({'error': 'Page unavailable.'}, 404)
            return
        if self.headers.get_content_type() != 'application/json':
            self.reply({'error': 'Use a JSON request.'}, 415)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 1 <= length <= 16_000:
                raise ValueError('The request is empty or too large.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Use a JSON object.')
            if self.path == '/api/suggest':
                self.reply(suggest(data.get('text')))
                return
            orders = read_orders(data.get('orders'))
            active = data.get('active')
            if not isinstance(active, list) or len(active) != 2 or not all(type(flag) is bool for flag in active):
                raise ValueError('Select which trucks are available.')
        except ValueError as exc:
            self.reply({'error': str(exc)}, 400)
            return
        except RuntimeError as exc:
            self.reply({'error': str(exc)}, 503)
            return
        self.reply(plan(orders, tuple(active), BASELINE))


if __name__ == '__main__':
    port = int(os.getenv('YARD_DISPATCH_PORT', '8070'))
    with ThreadingHTTPServer(('127.0.0.1', port), Handler) as server:
        print(f'YardDispatch is ready at http://127.0.0.1:{port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
