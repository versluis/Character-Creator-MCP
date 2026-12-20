import os

import RLPy

from ..registry import tool
from ._common import NAME, check, enum_names, existing_file, find_character, output_file

_OVERWRITE = {"type": "boolean", "description": "Replace an existing file (default false)."}
_PRESETS = {
    "none": RLPy.EExportFbxOptions2__None,
    "unreal": RLPy.EExportFbxOptions2_UnrealPreset,
    "unity": RLPy.EExportFbxOptions2_UnityPreset,
}
_TEXTURE_SIZES = {
    "original": RLPy.EExportTextureSize_Original,
    "1024": RLPy.EExportTextureSize_Size_1024,
    "2048": RLPy.EExportTextureSize_Size_2048,
    "4096": RLPy.EExportTextureSize_Size_4096,
}


@tool("Browse Character Creator content on disk. Give a category (e.g. character, project) or a folder from an earlier result.", {
    "category": {"type": "string"},
    "folder": {"type": "string"},
    "custom": {"type": "boolean", "description": "With category: the user's own content instead of the default content."},
}, read_only=True)
def list_content(args):
    folder = args.get("folder")
    if not folder:
        categories = enum_names("ETemplateRootFolder_")
        category = args.get("category", "").lower()
        if category not in categories:
            raise ValueError("Give a folder, or a category from: %s" % ", ".join(sorted(categories)))
        app = RLPy.RApplication
        folder = (app.GetCustomContentFolder if args.get("custom") else app.GetDefaultContentFolder)(categories[category])
    return {
        "folder": folder,
        "folders": [str(item) for item in RLPy.RApplication.GetContentFoldersInFolder(folder)],
        "files": [str(item) for item in RLPy.RApplication.GetContentFilesInFolder(folder)],
    }


@tool("Load a content file (character, clothing, hair, prop and so on) into the scene. Loading a character may replace the current one.", {
    "path": {"type": "string"},
}, ["path"])
def load_content(args):
    path = existing_file(args["path"])
    check(RLPy.RFileIO.LoadFile(path), "Character Creator could not load the file")
    return {"status": "ok", "path": path}


@tool("Open a project. This replaces the current scene and loses unsaved changes, so ask the user first.", {
    "path": {"type": "string"},
    "discard_current_scene": {"type": "boolean", "description": "Must be true."},
}, ["path", "discard_current_scene"])
def open_project(args):
    path = existing_file(args["path"])
    if args["discard_current_scene"] is not True:
        raise ValueError("Set discard_current_scene to true once the user agrees")
    check(RLPy.RFileIO.LoadProject(path), "Character Creator could not open the project")
    return {"status": "ok", "path": path}


@tool("Save the scene as a Character Creator project (.ccProject).", {"path": {"type": "string"}, "overwrite": _OVERWRITE}, ["path"])
def save_project(args):
    path = output_file(args, (".ccproject",))
    check(RLPy.RFileIO.SaveProject(path), "Character Creator could not save the project")
    return {"status": "ok", "path": path, "bytes": os.path.getsize(path)}


@tool("Export a character as FBX. Needs a Character Creator export licence for the content.", {
    "name": NAME,
    "path": {"type": "string"},
    "preset": {"type": "string", "enum": list(_PRESETS), "description": "Default none."},
    "texture_size": {"type": "string", "enum": list(_TEXTURE_SIZES), "description": "Maximum texture size (default original)."},
    "overwrite": _OVERWRITE,
}, ["path"])
def export_fbx(args):
    avatar = find_character(args)
    path = output_file(args, (".fbx",))
    preset, size = args.get("preset", "none"), args.get("texture_size", "original")
    if preset not in _PRESETS or size not in _TEXTURE_SIZES:
        raise ValueError("Unknown preset or texture_size")
    check(RLPy.RFileIO.ExportFbxFile(
        avatar, path, RLPy.EExportFbxOptions__None, _PRESETS[preset], RLPy.EExportFbxOptions3__None,
        _TEXTURE_SIZES[size], RLPy.EExportTextureFormat_Default, "",
    ), "Character Creator could not export the FBX (the content may need an export licence)")
    return {"status": "ok", "name": avatar.GetName(), "path": path, "bytes": os.path.getsize(path)}
