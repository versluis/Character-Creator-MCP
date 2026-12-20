"""MCP JSON-RPC handling, independent of HTTP and of Character Creator."""
import base64
import json

from . import SERVER_NAME, TITLE, VERSION
from .registry import Image, describe

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


class RpcError(Exception):
    def __init__(self, code, message):
        Exception.__init__(self, message)
        self.code = code


def _check_arguments(schema, arguments):
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")
    missing = [name for name in schema.get("required", ()) if name not in arguments]
    if missing:
        raise ValueError("Missing argument(s): %s" % ", ".join(missing))
    unknown = sorted(set(arguments) - set(schema["properties"]))
    if unknown:
        raise ValueError("Unknown argument(s): %s" % ", ".join(unknown))


class Handler:
    def __init__(self, tools, run_on_main_thread):
        self.tools = tools
        self.run = run_on_main_thread

    def __call__(self, body):
        """JSON text in, JSON text out; None when no reply is due."""
        request_id = None
        try:
            try:
                request = json.loads(body)
            except ValueError:
                raise RpcError(-32700, "Parse error")
            if not isinstance(request, dict) or not isinstance(request.get("method"), str):
                raise RpcError(-32600, "Invalid request")
            if "id" not in request:
                return None
            request_id = request["id"]
            result = self._dispatch(request["method"], request.get("params") or {})
            reply = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except RpcError as error:
            reply = {"jsonrpc": "2.0", "id": request_id, "error": {"code": error.code, "message": str(error)}}
        except Exception as error:
            reply = {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32603, "message": str(error)}}
        return json.dumps(reply, ensure_ascii=False)

    def _dispatch(self, method, params):
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {
                "protocolVersion": wanted if wanted in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "title": TITLE, "version": VERSION},
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": describe(self.tools)}
        if method == "tools/call":
            return self._call(params)
        raise RpcError(-32601, "Unsupported method: %s" % method)

    def _call(self, params):
        name = params.get("name")
        if name not in self.tools:
            raise RpcError(-32602, "Unknown tool: %s" % name)
        meta = self.tools[name]
        try:
            arguments = params.get("arguments") or {}
            _check_arguments(meta["inputSchema"], arguments)
            if meta["main_thread"]:
                value = self.run(lambda: meta["handler"](arguments))
            else:
                value = meta["handler"](arguments)
            content = []
            if isinstance(value, Image):
                content.append({"type": "image", "data": base64.b64encode(value.data).decode("ascii"), "mimeType": value.mime_type})
                value = value.info
            content.append({"type": "text", "text": json.dumps(value, ensure_ascii=False)})
            return {"content": content}
        except Exception as error:
            # A failed tool is a result the model can read and act on.
            return {"content": [{"type": "text", "text": "%s: %s" % (type(error).__name__, error)}], "isError": True}
