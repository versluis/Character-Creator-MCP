import os
import tempfile

import RLPy

from .. import SERVER_NAME, VERSION
from ..registry import Image, load_tools, tool
from ._common import check


@tool("Check that the server answers. Does not touch Character Creator, so it works even while CC is busy.", main_thread=False, read_only=True)
def ping_cc(_args):
    return {"status": "ok", "server": SERVER_NAME, "version": VERSION}


@tool("For developers: load the tool files again after editing them. Clients may need to refresh their tool list.")
def reload_tools(_args):
    return {"status": "ok", "tools": len(load_tools())}


@tool("Character Creator version, Python API version, and current project path.", read_only=True)
def get_app_info(_args):
    app = RLPy.RApplication
    return {
        "product": str(app.GetProductName()),
        "version": str(app.GetProductVersion()),
        "api_version": str(app.GetApiVersion()),
        "program_path": str(app.GetProgramPath()),
        "project_path": str(app.GetCurrentProjectPath()),
    }


@tool("Undo the last step in Character Creator.")
def undo(_args):
    RLPy.RGlobal.Undo()
    return {"status": "ok"}


@tool("Redo the last undone step in Character Creator.")
def redo(_args):
    RLPy.RGlobal.Redo()
    return {"status": "ok"}


@tool("Render the current view and return it as an image, to check the scene visually. If surfaces look plain white, their textures have not loaded: a pop-up in Character Creator may be holding them up, so ask the user to close it, then look again.", {
    "max_size": {"type": "integer", "minimum": 256, "maximum": 2048, "description": "Longest side in pixels (default 1024)."},
}, read_only=True)
def look(args):
    from PySide2 import QtCore, QtGui
    size = max(256, min(2048, int(args.get("max_size", 1024))))
    with tempfile.TemporaryDirectory(prefix="jays-cc-mcp-") as folder:
        path = os.path.join(folder, "view.png")
        check(RLPy.RGlobal.RenderImage(path), "Character Creator could not render the view")
        with open(path, "rb") as stream:
            picture = QtGui.QImage.fromData(stream.read())
    if picture.isNull():
        raise RuntimeError("Character Creator wrote an unreadable image")
    if max(picture.width(), picture.height()) > size:
        picture = picture.scaled(size, size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
    data = QtCore.QByteArray()
    target = QtCore.QBuffer(data)
    target.open(QtCore.QIODevice.WriteOnly)
    picture.save(target, "PNG")
    return Image(bytes(data), "image/png", {"width": picture.width(), "height": picture.height()})
