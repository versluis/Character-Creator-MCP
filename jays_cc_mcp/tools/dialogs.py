from ..registry import tool


def _open_dialogs():
    from PySide2 import QtWidgets
    return [window for window in QtWidgets.QApplication.topLevelWidgets()
            if window.isVisible() and (window.isModal() or isinstance(window, QtWidgets.QMessageBox))]


def _describe(window):
    from PySide2 import QtWidgets
    labels = [label.text() for label in window.findChildren(QtWidgets.QLabel) if label.isVisible() and label.text()]
    buttons = [button.text().replace("&", "") for button in window.findChildren(QtWidgets.QAbstractButton) if button.isVisible() and button.text()]
    return {"title": window.windowTitle(), "text": " ".join(labels)[:500], "buttons": buttons}


@tool("List the dialogs and pop-ups open in Character Creator, with their text and buttons. An open one can hold up loading and other work. Only the user should close them.", read_only=True)
def list_dialogs(_args):
    return {"dialogs": [_describe(window) for window in _open_dialogs()]}


@tool("Answer No to the question whether to save before closing.", hidden=True)
def decline_save_prompt(_args):
    """Only for restart_cc, once the scene is saved or the user chose to discard it."""
    from PySide2 import QtCore, QtWidgets
    Box = QtWidgets.QMessageBox
    for window in _open_dialogs():
        # Found by role, not label, so it works in every language.
        if isinstance(window, Box) and window.button(Box.Yes) and window.button(Box.No):
            QtCore.QTimer.singleShot(0, window.button(Box.No).click)  # after this reply is sent
            return {"answered": _describe(window)["text"]}
    return {"answered": None}
