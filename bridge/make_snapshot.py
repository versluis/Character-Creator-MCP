"""Regenerate tools-snapshot.json, the tool list shown while CC is closed.

Runs outside Character Creator with a stand-in for RLPy. With CC's own Python:
    "<CC folder>/Bin64/CharacterCreatorpy.exe" bridge/make_snapshot.py
"""
import json
import os
import sys
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, "bridge", "tools-snapshot.json")


def build():
    sys.path.insert(0, ROOT)
    with mock.patch.dict(sys.modules, {"RLPy": mock.MagicMock()}):
        from jays_cc_mcp.registry import describe, load_tools
        return {"tools": describe(load_tools())}


if __name__ == "__main__":
    snapshot = build()
    with open(TARGET, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(snapshot, stream, ensure_ascii=False, indent=1)
        stream.write("\n")
    print("Wrote %d tools" % len(snapshot["tools"]))
