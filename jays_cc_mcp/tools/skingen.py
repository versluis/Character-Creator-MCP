"""Paint Daz Genesis skin textures onto a CC character with SkinGen's UV Transfer tools.

SkinGen has no Python API, so this works its panel: tools and images are
dropped onto the viewport and the texture slots as files, the way a user
drags them in. Loading textures needs SkinGen Premium. Verified on CC 5.21
with Genesis 8 Female textures on the CC3+ base.
"""
import os
import time

import RLPy

from .. import jobs, registry
from ..registry import tool
from ._common import existing_file, find_character
from .dialogs import _describe, _open_dialogs

_MAPS = ("face", "torso", "arms", "legs")
# SkinGen tool, the CC material it goes on, and which Daz map fills it. The
# back of the head and the shoulders take the torso map: that is where the
# Daz UVs keep the skin around the face and the arms.
_LAYERS = (
    ("Face", "Head", "face"),
    ("BackSkull", "Head", "torso"),
    ("Body", "Body", "torso"),
    ("Arm", "Arm", "arms"),
    ("Shoulder", "Arm", "torso"),
    ("Leg", "Leg", "legs"),
    ("Fingernails", "Nails", "arms"),
    ("Toenails", "Nails", "legs"),
)
_FIGURES = ("G8_F", "G8_M", "G3_F", "G3_M")
_SLOTS = {"base_color": "Base Color", "normal": "Normal"}
_ADD_WAIT = 20      # seconds for a dropped tool to show up as a layer
_PANEL_WAIT = 4     # the slot panel rebuilds after a layer is selected
_IMAGE_WAIT = 20    # touching SkinGen while it reads an image can crash CC

_MAP_SET = {"type": "object", "properties": {name: {"type": "string"} for name in _MAPS},
            "required": list(_MAPS), "additionalProperties": False}


def _tool_folder(figure):
    root = os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "Reallusion",
                        "Reallusion Templates", "Skin", "SkinGen Tools", "UV Transfer", "Daz " + figure)
    if not os.path.isdir(root):
        raise FileNotFoundError("SkinGen's UV Transfer tools are not installed: %s" % root)
    return root


def _tool_file(folder, part):
    matches = [name for name in os.listdir(folder) if name.endswith("_%s.ccSkinGenTool" % part)]
    if len(matches) != 1:
        raise FileNotFoundError("No single %s tool in %s" % (part, folder))
    return os.path.join(folder, matches[0])


def _main():
    from PySide2 import QtWidgets
    from shiboken2 import wrapInstance
    return wrapInstance(int(RLPy.RUi.GetMainWindow()), QtWidgets.QMainWindow)


def _panel():
    """The Appearance page of the Modify panel, which holds SkinGen."""
    from PySide2 import QtWidgets
    tabs = _main().findChild(QtWidgets.QTabWidget, "qtAttributeRootTab")
    for index in range(tabs.count() if tabs else 0):
        if tabs.widget(index).findChild(QtWidgets.QCheckBox, "qtModeSwitchPushButton"):
            return tabs, index
    raise RuntimeError("SkinGen's panel was not found; is SkinGen installed?")


def _page():
    tabs, index = _panel()
    return tabs.widget(index)


def _drop(widget, path):
    """Drop a file onto a widget the way a drag from Explorer does."""
    from PySide2 import QtCore, QtGui, QtWidgets
    data = QtCore.QMimeData()
    data.setUrls([QtCore.QUrl.fromLocalFile(path)])
    point = QtCore.QPoint(widget.width() // 2, int(widget.height() * 0.4))
    actions = QtCore.Qt.CopyAction | QtCore.Qt.MoveAction | QtCore.Qt.LinkAction
    for event in (QtGui.QDragEnterEvent(point, actions, data, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier),
                  QtGui.QDragMoveEvent(point, actions, data, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)):
        QtWidgets.QApplication.sendEvent(widget, event)
    event = QtGui.QDropEvent(QtCore.QPointF(point), actions, data, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, event)
    return event.isAccepted()


def _start_editor(avatar_id):
    from PySide2 import QtWidgets
    avatar = next(a for a in RLPy.RScene.GetAvatars() if a.GetID() == avatar_id)
    RLPy.RScene.SelectObject(avatar)
    tabs, index = _panel()
    tabs.setCurrentIndex(index)
    switch = tabs.widget(index).findChild(QtWidgets.QCheckBox, "qtModeSwitchPushButton")
    if not switch.isChecked():
        switch.click()


def _material(name):
    from PySide2 import QtWidgets
    combo = _page().findChild(QtWidgets.QComboBox, "qtMaterialComboBox")
    index = combo.findText(name)
    if index < 0:
        raise RuntimeError("SkinGen has no %s material for this character" % name)
    combo.setCurrentIndex(index)
    QtWidgets.QApplication.processEvents()


def _layers():
    """Layer names of the current material, top row first."""
    from PySide2 import QtWidgets
    table = _page().findChild(QtWidgets.QTableWidget, "qtFeatureTableWidget")
    names = []
    for row in range(table.rowCount()):
        cell = table.cellWidget(row, 0)
        texts = [label.text() for label in cell.findChildren(QtWidgets.QLabel) if label.text()] if cell else []
        names.append(texts[-1] if texts else "")
    return names


def _select(row):
    from PySide2 import QtWidgets
    table = _page().findChild(QtWidgets.QTableWidget, "qtFeatureTableWidget")
    table.selectRow(row)
    table.setCurrentCell(row, 0)
    QtWidgets.QApplication.processEvents()


def _drop_tool(path):
    from PySide2 import QtWidgets
    viewports = [widget for widget in _main().findChildren(QtWidgets.QWidget)
                 if widget.metaObject().className() == "CACCoreWnd" and widget.isVisible()]
    if not viewports:
        raise RuntimeError("The 3D view was not found")
    _drop(viewports[0], path)


def _slot(label):
    """The visible texture slot with this label, such as Base Color."""
    from PySide2 import QtWidgets
    for widget in _page().findChildren(QtWidgets.QWidget):
        if widget.metaObject().className() == "QSbsImageWidget" and widget.isVisible():
            texts = [text.text() for text in widget.findChildren(QtWidgets.QLabel) if text.text()]
            if texts and texts[0] == label:
                return widget
    return None


class _Steps:
    def __init__(self, job):
        self.job = job

    def run(self, step):
        return registry.run_on_main_thread(step)

    def settle(self):
        """Wait out progress windows; stop while a message is open, for the user to answer."""
        for _ in range(600):
            dialogs = self.run(lambda: [_describe(window) for window in _open_dialogs()])
            if not dialogs or any(dialog["buttons"] for dialog in dialogs):
                break
            time.sleep(1)  # only "Please wait" windows, which close by themselves
        dialogs = [dialog for dialog in dialogs if dialog["buttons"]]
        if not dialogs:
            return
        self.job.need_user(dialogs[0])
        text = dialogs[0]["text"]
        while self.run(_open_dialogs):
            time.sleep(1)
        self.job.resume()
        if "Premium" in text:
            raise RuntimeError("SkinGen Premium is needed to load textures: " + text[:200])

    def layer(self, part, material, tool_path):
        """Select this tool's layer on its material, adding it if it is missing."""
        self.run(lambda: _material(material))
        before = self.run(_layers)
        wanted = [row for row, name in enumerate(before) if name.endswith("_" + part)]
        if not wanted:
            self.run(lambda: _drop_tool(tool_path))  # the 3D view takes it without saying so
            for _ in range(_ADD_WAIT * 2):
                time.sleep(0.5)
                after = self.run(_layers)
                wanted = [row for row, name in enumerate(after) if name.endswith("_" + part)]
                if wanted:
                    break
            self.settle()
            if not wanted:
                raise RuntimeError("The %s tool did not add a layer to %s" % (part, material))
        self.run(lambda: _select(wanted[0]))
        time.sleep(_PANEL_WAIT)

    def image(self, label, path):
        for _ in range(10):
            accepted = self.run(lambda: (lambda slot: slot is not None and _drop(slot, path))(_slot(label)))
            if accepted:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Could not load %s into the %s slot" % (os.path.basename(path), label))
        time.sleep(_IMAGE_WAIT)
        self.settle()


def _work(job, avatar_id, figure, maps):
    folder = _tool_folder(figure)
    steps = _Steps(job)
    steps.run(lambda: _start_editor(avatar_id))
    time.sleep(8)  # the editor builds its layers when it is switched on
    done = []
    for part, material, source in _LAYERS:
        job.progress = "%s layer (%d of %d)" % (part, len(done) + 1, len(_LAYERS))
        steps.layer(part, material, _tool_file(folder, part))
        loaded = []
        for kind, label in _SLOTS.items():
            if maps.get(kind):
                steps.image(label, maps[kind][source])
                loaded.append(kind)
        done.append({"layer": part, "material": material, "map": source, "loaded": loaded})
    return {"figure": figure, "layers": done,
            "note": "Not saved. SkinGen keeps the layers in the scene; save the project to keep them."}


@tool("Cover a CC3+ or CC5 character with a Daz Genesis character's skin, using SkinGen Premium's UV Transfer tools. "
      "Give the Face, Torso, Arms and Legs maps (Daz tiles 1001, 1002, 1004 and 1003) for base_color, normal or both. "
      "Adds the eight layers (Face, BackSkull, Body, Arm, Shoulder, Leg, Fingernails, Toenails), reusing ones already there. "
      "Takes about half a minute per map and layer, so it runs as a job to follow with job_status. Leave Character Creator alone meanwhile.", {
    "base_color": dict(_MAP_SET, description="Diffuse maps."),
    "normal": dict(_MAP_SET, description="Normal maps."),
    "figure": {"type": "string", "enum": list(_FIGURES), "description": "The Daz figure the textures were made for. Default G8_F. Tested with G8_F."},
    "name": {"type": "string", "description": "Character name or id. Defaults to the selected or only character."},
}, main_thread=False)
def skingen_daz_textures(args):
    maps = {kind: {part: existing_file(path) for part, path in args[kind].items()}
            for kind in _SLOTS if args.get(kind)}
    if not maps:
        raise ValueError("Give base_color, normal or both")
    figure = args.get("figure", "G8_F")
    folder = _tool_folder(figure)
    for part, _material_name, _source in _LAYERS:
        _tool_file(folder, part)
    avatar_id = registry.run_on_main_thread(lambda: find_character(args).GetID())
    if registry.run_on_main_thread(_open_dialogs):
        raise RuntimeError("Close the open dialog in Character Creator first; see list_dialogs")
    jobs.start("skingen_daz_textures", lambda job: _work(job, avatar_id, figure, maps))
    return jobs.wait(100)
