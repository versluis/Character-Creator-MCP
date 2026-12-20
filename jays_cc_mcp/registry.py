"""Tool registration and discovery."""
import importlib
import pkgutil
import sys

TOOLS = {}
run_on_main_thread = None  # set by the plugin; for tools that run off the main thread


class Image:
    """Return this from a tool to send a picture to the client."""

    def __init__(self, data, mime_type, info=None):
        self.data = data
        self.mime_type = mime_type
        self.info = info or {}


def tool(description, properties=None, required=(), main_thread=True, read_only=False, hidden=False):
    """Register a function taking one dict of arguments. Its name is the tool name.

    Hidden tools can be called but are not listed; the bridge uses them.
    """
    def decorate(function):
        if function.__name__ in TOOLS:
            raise RuntimeError("Duplicate tool: %s" % function.__name__)
        schema = {"type": "object", "properties": properties or {}, "additionalProperties": False}
        if required:
            schema["required"] = list(required)
        TOOLS[function.__name__] = {
            "handler": function,
            "description": description,
            "inputSchema": schema,
            "main_thread": main_thread,
            "read_only": read_only,
            "hidden": hidden,
        }
        return function
    return decorate


def load_tools():
    """(Re)import every module in tools/, so edits need no restart."""
    package = __package__ + ".tools"
    for name in [n for n in sys.modules if n == package or n.startswith(package + ".")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    previous = dict(TOOLS)
    TOOLS.clear()
    try:
        root = importlib.import_module(package)
        for info in sorted(pkgutil.iter_modules(root.__path__), key=lambda item: item.name):
            importlib.import_module(package + "." + info.name)
    except Exception:
        TOOLS.clear()
        TOOLS.update(previous)
        raise
    return TOOLS


def describe(tools):
    return [{
        "name": name,
        "description": meta["description"],
        "inputSchema": meta["inputSchema"],
        "annotations": {"readOnlyHint": meta["read_only"]},
    } for name, meta in tools.items() if not meta.get("hidden")]
