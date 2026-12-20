"""Settings: mcp_config.json, overridden by an optional mcp_config.local.json."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    with open(os.path.join(ROOT, "mcp_config.json"), encoding="utf-8") as stream:
        settings = json.load(stream)
    local = os.path.join(ROOT, "mcp_config.local.json")
    if os.path.isfile(local):
        with open(local, encoding="utf-8") as stream:
            settings.update(json.load(stream))
    return settings
