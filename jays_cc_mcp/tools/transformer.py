"""Transformer has no Python API, so this works its dialogs.

Widgets are found by their internal names, never by position or label, except
for the BASIC and ADVANCED buttons, which have no names. Verified on CC 5.21.
"""
import ctypes
import os
import shutil
import sys
import tempfile
import threading
import time
from ctypes import wintypes

import RLPy

from .. import config, jobs, registry
from ..registry import tool
from ..transformer import run_import
from ._common import characters, check, existing_file, undo_step, worn_items
from .dialogs import _describe, _open_dialogs

_ACTIONS = {"CC5 HD": "qtTransformerG5HDAction", "CC3+": "qtTransformerG3PlusAction"}
_CHARACTER = ":/plugin/CCTransformer/SelectProfile.ui"
_ITEMS = ":/plugin/CCTransformer/AvatarPartList.ui"
_HIGH_POLY_WARNING = "high-poly source does not meet the requirements"  # other languages are left to the user
_BODY_FILES = {
    "high_poly_source": "qtHighLevelMeshDetailFileLineEdit",
    "texture_profile": "qtTextureProfileLineEdit",
    "texture_folder": "qtTextureFolderLineEdit",
    "high_mesh": "qtTargetLevelMeshLineEdit",
    "low_mesh": "qtSourceLevelMeshLineEdit",
}
_ONE_ONLY = {  # Character Creator refuses a second item of these types
    "Gloves": ("glove", "gauntlet", "mitten"),
    "Shoes": ("shoe", "boot", "sneaker", "heel", "sandal", "slipper", "loafer"),
}


def _later(function):
    """Run on the main thread once the current tool call has returned."""
    from PySide2 import QtCore
    QtCore.QTimer.singleShot(0, function)


def _menu_action(menu, name):
    """Find a command by its internal name. It is not a child of the main window."""
    for action in menu.actions():
        if action.objectName() == name:
            return action
        found = _menu_action(action.menu(), name) if action.menu() else None
        if found is not None:
            return found
    return None


def _kind(window):
    from PySide2 import QtWidgets
    name, kind = window.objectName(), window.metaObject().className()
    if kind == "CRLProgressDlg":
        return "progress"
    if isinstance(window, QtWidgets.QFileDialog):
        return "file"
    if name == _CHARACTER:
        return "character"
    if name == _ITEMS:
        return "items"
    if isinstance(window, QtWidgets.QMessageBox) and {"BASIC", "ADVANCED"} <= set(_describe(window)["buttons"]):
        return "textures"
    if isinstance(window, QtWidgets.QMessageBox) and _HIGH_POLY_WARNING in _describe(window)["text"]:
        return "high_poly_warning"
    return "other"


def _fill_file_dialog(path):
    """Type a path into the native Open dialog of this process and confirm it."""
    user32 = ctypes.WinDLL("user32")
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_wchar_p]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetDlgItem.restype = wintypes.HWND
    file_name, wm_settext, wm_command, ok = 0x47C, 0x000C, 0x0111, 1
    found = []

    def visit(window, _):
        owner, name = wintypes.DWORD(), ctypes.create_unicode_buffer(16)
        user32.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(owner))
        user32.GetClassNameW(wintypes.HWND(window), name, 16)
        if owner.value == os.getpid() and name.value == "#32770" and user32.IsWindowVisible(wintypes.HWND(window)):
            box = user32.GetDlgItem(window, file_name)
            if box:
                found.append((window, box))
        return True

    for _ in range(20):  # it appears a moment after Qt announces it
        user32.EnumWindows(callback(visit), 0)
        if found:
            break
        time.sleep(0.25)
    if len(found) != 1:
        raise RuntimeError("Could not find Transformer's file dialog")
    window, box = found[0]
    user32.SendMessageW(box, wm_settext, 0, os.path.normpath(path))
    time.sleep(0.2)
    user32.PostMessageW(window, wm_command, ok, 0)


def _fill_body(window, body):
    """Set the body fields of the Status Report and read them back."""
    from PySide2 import QtWidgets
    fields = {}
    for name, widget in _BODY_FILES.items():
        edit = window.findChild(QtWidgets.QLineEdit, widget)
        if body.get(name):
            if name != "high_poly_source":
                window.findChild(QtWidgets.QGroupBox, "qtBakeTextureCheckBox").setChecked(True)
            edit.setText(os.path.normpath(body[name]))
            edit.editingFinished.emit()
        fields[name] = edit.text()
    bake = window.findChild(QtWidgets.QGroupBox, "qtBakeTextureCheckBox")
    size = window.findChild(QtWidgets.QComboBox, "qtBakeTextureComboBoxEx")
    if body.get("bake_size"):
        bake.setChecked(True)
        size.setCurrentIndex(size.findText(body["bake_size"]))
    fields["bake_size"] = size.currentText() if bake.isChecked() else None
    return fields


class _Ui:
    """Called from the job's thread; each step runs on the main thread."""

    def __init__(self, before):
        self.before = before

    def has_new_character(self):
        return registry.run_on_main_thread(lambda: any(avatar.GetID() not in self.before for avatar in characters()))

    def look(self):
        return registry.run_on_main_thread(lambda: [dict(_describe(window), kind=_kind(window)) for window in _open_dialogs()])

    def _with(self, kind, function):
        def step():
            for window in _open_dialogs():
                if _kind(window) == kind:
                    return function(window)
            raise RuntimeError("The %s dialog has closed" % kind)
        return registry.run_on_main_thread(step)

    def open_transformer(self, target):
        def step():
            from PySide2 import QtWidgets
            from shiboken2 import wrapInstance
            main = wrapInstance(int(RLPy.RUi.GetMainWindow()), QtWidgets.QMainWindow)
            action = _menu_action(main.menuBar(), _ACTIONS[target])
            if action is None or not action.isEnabled():
                raise RuntimeError("Transformer's %s command is not available" % target)
            _later(action.trigger)
        registry.run_on_main_thread(step)

    def choose_file(self, path):
        _fill_file_dialog(path)
        return path

    def choose_character(self, wanted):
        def step(window):
            from PySide2 import QtWidgets
            combo = window.findChild(QtWidgets.QComboBox, "qtSelecteProfileComboBoxEx")  # sic
            index = combo.findText(wanted)
            if index < 0:
                raise ValueError("This file is not %s. Character Creator offers: %s" % (wanted, ", ".join(combo.itemText(i) for i in range(combo.count()))))
            combo.setCurrentIndex(index)
            _later(window.findChild(QtWidgets.QPushButton, "qtOkPushButton").click)
            return wanted
        return self._with("character", step)

    def choose_textures(self, mode):
        def step(window):
            from PySide2 import QtWidgets
            button = next(b for b in window.findChildren(QtWidgets.QAbstractButton) if b.text() == mode)
            _later(button.click)
            return mode
        return self._with("textures", step)

    def choose_items(self, size, skip, body):
        def step(window):
            from PySide2 import QtWidgets
            table = window.findChild(QtWidgets.QTableWidget, "qtClothTableWidget")
            column = {table.horizontalHeaderItem(c).text(): c for c in range(table.columnCount())}
            text = lambda row, head: table.item(row, column[head]).text() if table.item(row, column[head]) else ""
            rows = range(table.rowCount())
            names = {row: text(row, "Name") for row in rows}
            chosen = [row for row in rows if not any(word.lower() in names[row].lower() for word in skip)]
            for row in rows:
                table.cellWidget(row, column["Import"]).findChild(QtWidgets.QCheckBox).setChecked(row in chosen)
            kinds = {row: table.cellWidget(row, column["Type"]) for row in rows}
            for kind, words in _ONE_ONLY.items():
                same = [row for row in chosen if kinds[row].currentText() == kind]
                keep = next((row for row in same if any(word in names[row].lower() for word in words)), same[0] if same else None)
                for row in same:
                    if row != keep:
                        kinds[row].setCurrentIndex(kinds[row].findText("Cloth - Accessory"))
            for row in chosen:
                combo = table.cellWidget(row, column["Maximum Size"])
                combo.setCurrentIndex(combo.findText(size))
            fields = _fill_body(window, body) if body else None
            _later(window.findChild(QtWidgets.QPushButton, "qtOkPushButton").click)
            items = [{
                "name": names[row], "imported": row in chosen, "type": kinds[row].currentText(),
                "texture_size": table.cellWidget(row, column["Maximum Size"]).currentText(),
                "state": text(row, "State"), "message": text(row, "Error Message"),
            } for row in rows]
            return {"items": items, "body": fields}
        return self._with("items", step)

    def accept_warning(self):
        def step(window):
            from PySide2 import QtWidgets
            text = _describe(window)["text"]
            _later(window.button(QtWidgets.QMessageBox.Ok).click)
            return text
        return self._with("high_poly_warning", step)

    def cancel(self, kind):
        try:
            self._with(kind, lambda window: _later(window.reject))
        except Exception:
            pass  # already closed


def _remove(ids):
    old = [avatar for avatar in characters() if avatar.GetID() in ids]
    names = [avatar.GetName() for avatar in old]
    with undo_step("MCP: remove characters"):
        for avatar in old:
            check(RLPy.RScene.RemoveObject(avatar), "The import worked, but an old character could not be removed")
    return names


def _scene():
    return [{"character": avatar.GetName(), "items": [{"name": item.GetName(), "kind": kind} for kind, item in worn_items(avatar)]} for avatar in characters()]


@tool("Import a Daz FBX export (clothing or a full character) through Transformer, answering its dialogs. Returns the result, or a running job to follow with job_status. If the state is needs_user, a dialog is waiting for the user. Set body for a full character with skin; baking takes 10 to 30 minutes.", {
    "path": {"type": "string", "description": "Full path of the .fbx file."},
    "character_type": {"type": "string", "description": "Exactly as Transformer lists it, e.g. G9 Female or G9 Male. Transformer does not ask when only one type fits, as with Genesis 8 and 8.1; the result then has no character entry."},
    "target": {"type": "string", "enum": list(_ACTIONS), "description": "Default CC5 HD."},
    "textures": {"type": "string", "enum": ["BASIC", "ADVANCED"], "description": "Default BASIC. ADVANCED guesses extra maps by file name and can get them wrong."},
    "max_texture_size": {"type": "string", "enum": ["1024", "2048", "4096"], "description": "Default 4096."},
    "skip": {"type": "array", "items": {"type": "string"}, "description": "Leave out items whose name contains one of these words. Default: eyebrow."},
    "body": {"type": "object", "additionalProperties": False, "description": "For a full character. For an HD normal bake use BASIC with high_mesh and low_mesh; to use the figure's own maps, use ADVANCED with texture_profile and texture_folder.", "properties": {
        "bake_size": {"type": "string", "enum": ["1024", "2048", "4096", "8192"], "description": "Bake the body textures at this size."},
        "high_poly_source": {"type": "string", "description": "OBJ of the body only at subdivision 2, in the A-pose, for HD shape detail."},
        "texture_profile": {"type": "string", "description": "INI file that assigns the maps."},
        "texture_folder": {"type": "string"},
        "high_mesh": {"type": "string", "description": "High-poly OBJ in the UV Prep pose."},
        "low_mesh": {"type": "string", "description": "Low-poly OBJ in the UV Prep pose."},
        "accept_high_poly_warning": {"type": "boolean", "description": "Continue if Character Creator says the high-poly source does not meet the requirements. Default false: the user is asked. The warning suggests that the OBJ and the FBX do not match, for example because the OBJ has extra parts; the character then comes in at subdivision 1 instead of 2."},
    }},
    "existing_characters": {"type": "string", "enum": ["keep", "remove"], "description": "Required if the scene has a character, because Transformer adds another. remove deletes the old ones once the import has succeeded; ask the user first."},
}, ["path", "character_type"], main_thread=False)
def transformer_import(args):
    path = existing_file(args["path"])
    if not path.lower().endswith(".fbx"):
        raise ValueError("path must be an .fbx file")
    options = {"target": "CC5 HD", "textures": "BASIC", "max_texture_size": "4096", "skip": ["eyebrow"]}
    options.update(args, path=path)
    if options["target"] not in _ACTIONS or options["textures"] not in ("BASIC", "ADVANCED") or options["max_texture_size"] not in ("1024", "2048", "4096"):
        raise ValueError("Unknown target, textures or max_texture_size")
    body = options.get("body") or {}
    for name in _BODY_FILES:
        if body.get(name):
            exists = os.path.isdir if name == "texture_folder" else os.path.isfile
            if not exists(body[name]):
                raise FileNotFoundError("%s not found: %s" % (name, body[name]))
    if bool(body.get("high_mesh")) != bool(body.get("low_mesh")):
        raise ValueError("high_mesh and low_mesh go together")
    run = registry.run_on_main_thread
    if run(lambda: [_describe(window) for window in _open_dialogs()]):
        raise RuntimeError("A dialog is open in Character Creator; see list_dialogs")
    before = run(lambda: [avatar.GetID() for avatar in characters()])
    if before and args.get("existing_characters") not in ("keep", "remove"):
        raise ValueError("The scene has a character. Ask the user whether to keep or remove it, then set existing_characters")

    def work(job):
        report = run_import(_Ui(before), options, job)
        report.update(report.pop("items"))
        if before and args["existing_characters"] == "remove":
            report["removed"] = run(lambda: _remove(before))
        report["scene"] = run(_scene)
        return report

    jobs.start("transformer_import", work)
    return jobs.wait(100)


def _run_script(script, export_info):
    """Run the user's script unchanged, for one export, and collect its summary.

    The script reads CC_GlassMaterials.txt and writes its log next to itself,
    so it is told that it lives in a temporary folder holding the right files.
    """
    messages, outcome, finished = [], {}, threading.Event()
    with open(script, encoding="utf-8") as stream:
        code = compile(stream.read(), script, "exec")
    folder = tempfile.mkdtemp(prefix="jays-cc-mcp-")
    try:
        shutil.copyfile(export_info, os.path.join(folder, "CC_GlassMaterials.txt"))

        def go():
            show = RLPy.RUi.ShowMessageBox

            def collect(*args):
                # Only this script's closing message; other plugins keep theirs.
                if sys._getframe(1).f_code.co_filename != script:
                    return show(*args)
                messages.append(str(args[1]))
                return RLPy.EMsgButton_Ok

            RLPy.RUi.ShowMessageBox = staticmethod(collect)
            try:
                exec(code, {"__file__": os.path.join(folder, os.path.basename(script)), "__name__": "__main__"})
            except Exception as error:
                outcome["error"] = "%s: %s" % (type(error).__name__, error)
            finally:
                RLPy.RUi.ShowMessageBox = staticmethod(show)
                finished.set()

        registry.run_on_main_thread(lambda: _later(go))
        if not finished.wait(1800):
            raise TimeoutError("The script did not finish within 30 minutes")
        if outcome:
            raise RuntimeError("The script failed: " + outcome["error"])
        logs = [name for name in os.listdir(folder) if name.endswith(".log")]
        log = ""
        if logs:
            with open(os.path.join(folder, logs[0]), encoding="utf-8", errors="replace") as stream:
                log = stream.read()
        return {"summary": " ".join(messages).split("\n\nLog:")[0], "log": log.splitlines()}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@tool("Run the user's own clothing post-process script on the open character, for the export it came from. Returns the result, or a running job to follow with job_status.", {
    "path": {"type": "string", "description": "The .fbx file that was imported."},
}, ["path"], main_thread=False)
def clothing_postprocess(args):
    script = config.load().get("clothing_postprocess_script")
    if not script:
        raise RuntimeError("No script is set. Add clothing_postprocess_script with its full path to mcp_config.local.json")
    script, path = existing_file(script), existing_file(args["path"])
    info = path[:-len("_CC_A.fbx")] + "_glass.txt" if path.lower().endswith("_cc_a.fbx") else ""
    if not os.path.isfile(info):
        raise FileNotFoundError("The export has no _glass.txt file next to it, so the script cannot tell which outfit this is: %s" % path)
    with open(info, encoding="utf-8", errors="replace") as stream:
        source = stream.readline().strip().partition("\t")[2]
    if os.path.normcase(os.path.abspath(source)) != os.path.normcase(path):
        raise ValueError("The _glass.txt file names another export: %s" % source)
    count = len(registry.run_on_main_thread(characters))
    if count != 1:
        # Such a script changes every character, e.g. darkening all bodies.
        raise ValueError("The scene must have exactly one character, the imported one; it has %d" % count)
    jobs.start("clothing_postprocess", lambda job: _run_script(script, info))
    return jobs.wait(100)
