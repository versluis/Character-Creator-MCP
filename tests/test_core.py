"""Transport, protocol and dispatcher tests. No Character Creator needed."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jays_cc_mcp.dispatch import Dispatcher
from jays_cc_mcp.protocol import Handler
from jays_cc_mcp.registry import Image
from jays_cc_mcp.server import Server


def meta(handler, properties=None, required=()):
    return {"handler": handler, "description": "", "main_thread": False, "read_only": True,
            "inputSchema": {"type": "object", "properties": properties or {}, "required": list(required)}}


def fail(_args):
    raise ValueError("bad input")


TOOLS = {
    "echo": meta(lambda args: args, {"text": {"type": "string"}}, ["text"]),
    "fail": meta(fail),
    "picture": meta(lambda _args: Image(b"abc", "image/png", {"width": 1})),
}


class Protocol(unittest.TestCase):
    def setUp(self):
        self.handler = Handler(TOOLS, lambda function: function())

    def rpc(self, method, params=None):
        return json.loads(self.handler(json.dumps({"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}})))

    def call(self, name, arguments=None):
        return self.rpc("tools/call", {"name": name, "arguments": arguments or {}})["result"]

    def test_initialize_negotiates_version(self):
        self.assertEqual(self.rpc("initialize", {"protocolVersion": "2025-03-26"})["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(self.rpc("initialize", {"protocolVersion": "x"})["result"]["protocolVersion"], "2025-06-18")

    def test_notification_gets_no_reply(self):
        self.assertIsNone(self.handler('{"jsonrpc":"2.0","method":"notifications/initialized"}'))

    def test_protocol_errors(self):
        self.assertEqual(json.loads(self.handler("{"))["error"]["code"], -32700)
        self.assertEqual(json.loads(self.handler("[]"))["error"]["code"], -32600)
        self.assertEqual(self.rpc("nope")["error"]["code"], -32601)
        self.assertEqual(self.rpc("nope")["id"], 7)
        self.assertEqual(self.rpc("tools/call", {"name": "nope"})["error"]["code"], -32602)

    def test_call(self):
        self.assertEqual(json.loads(self.call("echo", {"text": "Zoë"})["content"][0]["text"]), {"text": "Zoë"})

    def test_tool_errors_are_results(self):
        for result in (self.call("fail"), self.call("echo"), self.call("echo", {"text": "", "extra": 1})):
            self.assertTrue(result["isError"])

    def test_image(self):
        content = self.call("picture")["content"]
        self.assertEqual((content[0]["type"], content[0]["data"]), ("image", "YWJj"))


class Transport(unittest.TestCase):
    def setUp(self):
        self.server = Server(Handler(TOOLS, lambda function: function()), "127.0.0.1", 0)
        self.addCleanup(self.server.stop)
        self.port = self.server.httpd.server_address[1]

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(method, path, body, headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_routes(self):
        ping = '{"jsonrpc":"2.0","id":1,"method":"ping"}'
        self.assertEqual(self.request("GET", "/health")[0], 200)
        self.assertEqual(self.request("GET", "/mcp")[0], 405)
        self.assertEqual(self.request("POST", "/other", "{}")[0], 404)
        self.assertEqual(json.loads(self.request("POST", "/mcp", ping)[1])["result"], {})
        self.assertEqual(self.request("POST", "/mcp", '{"method":"notifications/initialized"}'), (202, b""))

    def test_web_pages_are_refused(self):
        self.assertEqual(self.request("POST", "/mcp", "{}", {"Origin": "https://example.com"})[0], 403)
        self.assertEqual(self.request("POST", "/mcp", "{}", {"Host": "example.com"})[0], 403)

    def test_port_is_exclusive(self):
        with self.assertRaises(OSError):
            Server(None, "127.0.0.1", self.port)

    def test_only_local_hosts(self):
        with self.assertRaises(ValueError):
            Server(None, "0.0.0.0", 0)


class Dispatch(unittest.TestCase):
    def test_runs_on_pumping_thread(self):
        dispatcher, results = Dispatcher(), []
        worker = threading.Thread(target=lambda: results.append(dispatcher.run(threading.get_ident, 5)))
        worker.start()
        while worker.is_alive():
            dispatcher.pump()
            time.sleep(0.005)
        self.assertEqual(results, [threading.get_ident()])

    def test_timed_out_queued_job_never_runs(self):
        dispatcher, ran = Dispatcher(), []
        with self.assertRaisesRegex(TimeoutError, "did not run"):
            dispatcher.run(lambda: ran.append(1), 0.05)
        dispatcher.pump()
        self.assertEqual(ran, [])

    def test_no_nested_jobs(self):
        dispatcher, order = Dispatcher(), []

        def outer():
            dispatcher.pump()  # what the timer does while a dialog is open
            order.append("outer")

        workers = []
        for job in (outer, lambda: order.append("inner")):
            workers.append(threading.Thread(target=dispatcher.run, args=(job, 5)))
            workers[-1].start()
            while dispatcher._jobs.qsize() < len(workers):
                time.sleep(0.005)
        dispatcher.pump()
        self.assertEqual(order, ["outer"])
        dispatcher.pump()
        for worker in workers:
            worker.join(5)
        self.assertEqual(order, ["outer", "inner"])


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class Bridge(unittest.TestCase):
    def talk(self, url, messages):
        lines = "".join(json.dumps(dict(message, jsonrpc="2.0")) + "\n" for message in messages)
        process = subprocess.Popen(["node", os.path.join(ROOT, "bridge", "cc-bridge.mjs"), url], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.kill)
        process.stdin.write(lines)
        process.stdin.flush()
        replies = {}
        while len(replies) < len(messages):
            reply = json.loads(process.stdout.readline())
            if "id" in reply:
                replies[reply["id"]] = reply["result"]
        process.stdin.close()
        process.wait(5)
        return replies

    MESSAGES = [
        {"id": 1, "method": "initialize", "params": {}},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "echo", "arguments": {"text": "hi"}}},
    ]

    def test_online(self):
        server = Server(Handler(TOOLS, lambda function: function()), "127.0.0.1", 0)
        self.addCleanup(server.stop)
        replies = self.talk(server.url, self.MESSAGES)
        self.assertEqual([tool["name"] for tool in replies[2]["tools"]], list(TOOLS) + ["cc_status", "restart_cc"])
        self.assertIn("hi", replies[3]["content"][0]["text"])

    def test_offline(self):
        server = Server(None, "127.0.0.1", 0)
        server.stop()
        replies = self.talk(server.url, self.MESSAGES)
        self.assertEqual(replies[1]["serverInfo"]["name"], "jays-cc-mcp")
        self.assertLessEqual({"look", "restart_cc"}, {tool["name"] for tool in replies[2]["tools"]})
        self.assertTrue(replies[3]["isError"])


if __name__ == "__main__":
    unittest.main()
