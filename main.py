"""Character Creator entry point. CC loads this file from its OpenPlugin folder."""
import os
import sys

rl_plugin_info = {"ap": "Any"}

_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def initialize_plugin():
    from jays_cc_mcp import plugin
    plugin.initialize()


def uninitialize_plugin():
    from jays_cc_mcp import plugin
    plugin.stop_server()


def run_script():
    initialize_plugin()
