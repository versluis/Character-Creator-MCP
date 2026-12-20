"""Character Creator side: menu, window, main-thread timer and server lifetime."""
import json
import os

import RLPy
from PySide2 import QtWidgets
from shiboken2 import wrapInstance

from . import TITLE
from .dispatch import Dispatcher
from .protocol import Handler
from .registry import load_tools
from .server import Server

_MENU = "jays_cc_mcp_menu"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_dispatcher = Dispatcher()
_server = None
_timer = None
_window = None
_status_label = None
_keep = []  # RLPy does not keep Python callbacks alive


class _TimerCallback(RLPy.RPyTimerCallback):
    def __init__(self):
        RLPy.RPyTimerCallback.__init__(self)

    def Timeout(self):
        _dispatcher.pump()


def _config():
    with open(os.path.join(_ROOT, "mcp_config.json"), encoding="utf-8") as stream:
        return json.load(stream)


def _start_timer():
    global _timer
    if _timer is None:
        callback = _TimerCallback()
        _keep.append(callback)
        _timer = RLPy.RPyTimer()
        _timer.SetInterval(50)
        _timer.SetSingleShot(False)
        _timer.RegisterPyTimerCallback(callback)
        _timer.Start()


def start_server():
    global _server
    if _server is None:
        config = _config()
        _start_timer()
        _server = Server(Handler(load_tools(), _dispatcher.run), config["host"], config["port"])
    return _server.url


def stop_server():
    global _server
    server, _server = _server, None
    if server is not None:
        server.stop()


def _status():
    return "Status: listening on " + _server.url if _server else "Status: stopped"


def _show_window():
    global _window, _status_label
    if _window is None:
        _window = RLPy.RUi.CreateRDialog()
        _window.SetWindowTitle(TITLE)
        layout = wrapInstance(int(_window.GetWindow()), QtWidgets.QDialog).layout()
        layout.addWidget(QtWidgets.QLabel("MCP server for Character Creator (this computer only).\nClosing this window leaves the server running."))
        status = _status_label = QtWidgets.QLabel()
        start, stop = QtWidgets.QPushButton("Start"), QtWidgets.QPushButton("Stop")
        for widget in (status, start, stop):
            layout.addWidget(widget)

        def act(action):
            try:
                action()
                status.setText(_status())
            except Exception as error:
                status.setText("Status: error - %s" % error)

        start.clicked.connect(lambda: act(start_server))
        stop.clicked.connect(lambda: act(stop_server))
    _status_label.setText(_status())
    _window.Show()


def initialize():
    main_window = wrapInstance(int(RLPy.RUi.GetMainWindow()), QtWidgets.QMainWindow)
    if main_window.menuBar().findChild(QtWidgets.QMenu, _MENU) is None:
        menu = wrapInstance(int(RLPy.RUi.AddMenu(TITLE, RLPy.EMenu_Plugins)), QtWidgets.QMenu)
        menu.setObjectName(_MENU)
        menu.addAction("Open MCP server").triggered.connect(lambda *_: _show_window())
    try:
        if _config().get("autostart", True):
            print("%s: listening on %s" % (TITLE, start_server()))
    except Exception as error:
        print("%s: could not start - %s" % (TITLE, error))
