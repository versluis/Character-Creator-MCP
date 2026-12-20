"""Local HTTP transport: POST /mcp and GET /health."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import SERVER_NAME, VERSION

MAX_BODY = 4 * 1024 * 1024
LOCAL_HOSTS = ("127.0.0.1", "localhost")


class _RequestHandler(BaseHTTPRequestHandler):
    server_version = SERVER_NAME + "/" + VERSION

    def log_message(self, *_args):
        pass

    def _reply(self, status, body=b"", headers=()):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        if body:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _is_local_client(self):
        # MCP clients send no Origin header; browsers do. Refusing it, and any
        # foreign Host (DNS rebinding), keeps web pages from driving CC.
        host = urlsplit("//" + self.headers.get("Host", "")).hostname
        return self.headers.get("Origin") is None and host in LOCAL_HOSTS

    def do_GET(self):
        if not self._is_local_client():
            self._reply(403)
        elif self.path == "/health":
            self._reply(200, json.dumps({"status": "ok", "server": SERVER_NAME, "version": VERSION}).encode("utf-8"))
        elif self.path == "/mcp":
            self._reply(405, headers=[("Allow", "POST")])  # no server-sent event stream
        else:
            self._reply(404)

    def do_POST(self):
        self.close_connection = True
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._reply(411)
            return
        if not 0 <= length <= MAX_BODY:
            self._reply(413)
            return
        try:
            # Read the body even when refusing: closing a socket with unread
            # data makes Windows reset it, and the client never sees the reply.
            body = self.rfile.read(length)
            if not self._is_local_client():
                self._reply(403)
            elif self.path != "/mcp":
                self._reply(404)
            else:
                result = self.server.mcp_handler(body.decode("utf-8", "replace"))
                if result is None:
                    self._reply(202)
                else:
                    self._reply(200, result.encode("utf-8"))
        except OSError:
            pass  # the client went away


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    # On Windows, address reuse lets two programs share a port silently. CC4
    # and CC5 use the same port, so a second one must fail with a clear error.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        ThreadingHTTPServer.server_bind(self)


class Server:
    def __init__(self, handler, host, port):
        if host not in LOCAL_HOSTS:
            raise ValueError("host must be one of: %s" % ", ".join(LOCAL_HOSTS))
        self.httpd = _HTTPServer((host, port), _RequestHandler)
        self.httpd.mcp_handler = handler
        self.url = "http://%s:%d/mcp" % (host, self.httpd.server_address[1])
        self.thread = threading.Thread(target=self.httpd.serve_forever, name=SERVER_NAME, daemon=True)
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
