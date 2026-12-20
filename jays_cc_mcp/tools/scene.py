import RLPy

from ..registry import tool
from ._common import NAME, all_objects, check, enum_label, find_character, find_object, type_name, undo_step, worn_items


def _summary(obj):
    return {"id": str(obj.GetID()), "name": obj.GetName(), "type": type_name(obj)}


@tool("List characters, their clothes, hair and accessories, props, cameras and lights.", {
    "type": {"type": "string", "description": "Only this type, e.g. avatar, cloth, hair, accessory, prop."},
}, read_only=True)
def list_objects(args):
    objects = [_summary(obj) for obj in all_objects()]
    wanted = args.get("type")
    return {"objects": [obj for obj in objects if wanted is None or obj["type"] == wanted.lower()]}


@tool("List the selected objects.", read_only=True)
def get_selection(_args):
    return {"objects": [_summary(obj) for obj in RLPy.RScene.GetSelectedObjects()]}


@tool("Select one object by name or id, replacing the current selection.", {"name": NAME}, ["name"])
def select_object(args):
    obj = find_object(args)
    RLPy.RScene.ClearSelectObjects()
    RLPy.RScene.SelectObject(obj)
    return _summary(obj)


@tool("Show or hide an object.", {"name": NAME, "visible": {"type": "boolean"}}, ["name", "visible"])
def set_visibility(args):
    obj = find_object(args)
    with undo_step("MCP: visibility"):
        (RLPy.RScene.Show if args["visible"] else RLPy.RScene.Hide)(obj)
    return dict(_summary(obj), visible=args["visible"])


@tool("Describe a character: generation, height, subdivision level, and everything it wears.", {"name": NAME}, read_only=True)
def get_character(args):
    avatar = find_character(args)
    high, center, low = RLPy.RVector3(), RLPy.RVector3(), RLPy.RVector3()
    check(avatar.GetBounds(high, center, low), "Could not read the character's bounds")
    return dict(
        _summary(avatar),
        generation=enum_label("EAvatarGeneration_", avatar.GetGeneration()),
        bounds_height_cm=round(high.z - low.z, 2),
        subdivision_level=avatar.GetSubdivMeshLevel(),
        max_subdivision_level=avatar.GetMaxSubdivMeshLevel(),
        items=[dict(_summary(item), kind=kind) for kind, item in worn_items(avatar)],
    )


@tool("Set the subdivision level shown in the viewport for an HD character.", {
    "name": NAME, "level": {"type": "integer", "minimum": 0},
}, ["level"])
def set_subdivision(args):
    avatar = find_character(args)
    level, highest = int(args["level"]), avatar.GetMaxSubdivMeshLevel()
    if not 0 <= level <= highest:
        raise ValueError("This character supports levels 0 to %d" % highest)
    with undo_step("MCP: subdivision"):
        check(avatar.SwitchSubdivMeshLevel(level), "Character Creator refused the subdivision level")
    return {"name": avatar.GetName(), "subdivision_level": avatar.GetSubdivMeshLevel()}
