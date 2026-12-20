"""Checks the tools against the snapshot, the versions, and CC's real API file."""
import ast
import glob
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "bridge")]

import jays_cc_mcp
import make_snapshot

# CC's own Python sits next to RLPy.py; CC_BIN64 covers any other interpreter.
RLPY = os.path.join(os.environ.get("CC_BIN64") or os.path.dirname(sys.executable), "RLPy.py")


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


class Consistency(unittest.TestCase):
    def test_snapshot_is_current(self):
        self.assertEqual(json.loads(read(make_snapshot.TARGET)), make_snapshot.build())

    def test_required_arguments_exist(self):
        for tool in make_snapshot.build()["tools"]:
            schema = tool["inputSchema"]
            self.assertLessEqual(set(schema.get("required", ())), set(schema["properties"]), tool["name"])

    def test_bridge_version(self):
        self.assertIn('version: "%s"' % jays_cc_mcp.VERSION, read(os.path.join(ROOT, "bridge", "cc-bridge.mjs")))


@unittest.skipUnless(os.path.isfile(RLPY), "RLPy.py not found; run with CharacterCreatorpy.exe or set CC_BIN64")
class RealApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names, cls.classes = set(), {}
        for node in ast.parse(read(RLPY)).body:
            if isinstance(node, ast.ClassDef):
                cls.classes[node.name] = {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
            elif isinstance(node, ast.Assign):
                cls.names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        cls.methods = set().union(*cls.classes.values())

    def test_every_call_exists(self):
        checked = 0
        for path in glob.glob(os.path.join(ROOT, "jays_cc_mcp", "**", "*.py"), recursive=True):
            source = read(path)
            for dotted in set(re.findall(r"\bRLPy\.(\w+(?:\.\w+)?)", source)):
                owner, _, member = dotted.partition(".")
                with self.subTest(file=os.path.basename(path), api=dotted):
                    self.assertTrue(owner in self.classes or owner in self.names)
                    if member and dotted != "RStatus.Success":
                        self.assertIn(member, self.classes[owner])
                    checked += 1
            if os.path.basename(os.path.dirname(path)) == "tools":
                for method in set(re.findall(r"\b(?:avatar|obj|item|component|app|color)\.([A-Z]\w*)\(", source)):
                    with self.subTest(file=os.path.basename(path), method=method):
                        self.assertIn(method, self.methods)
                        checked += 1
        self.assertGreater(checked, 60)


if __name__ == "__main__":
    unittest.main()
