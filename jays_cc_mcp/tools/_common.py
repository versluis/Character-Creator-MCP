"""Helpers shared by the tool modules."""
import contextlib
import os

import RLPy

NAME = {"type": "string", "description": "Object name or id. Defaults to the selected object, or the only character in the scene."}


def check(status, message):
    if status != RLPy.RStatus.Success:
        raise RuntimeError(message)


def enum_names(prefix):
    """{'lowercase name': value} for an RLPy enum such as 'EObjectType_'."""
    return {name[len(prefix):].strip("_").lower(): getattr(RLPy, name) for name in dir(RLPy) if name.startswith(prefix)}


def enum_label(prefix, value):
    for name, candidate in enum_names(prefix).items():
        if candidate == value:
            return name
    return str(value)


def type_name(obj):
    return enum_label("EObjectType_", obj.GetType())


def characters():
    return list(RLPy.RScene.GetAvatars())


def worn_items(avatar):
    return [(kind, item) for kind, items in (
        ("cloth", avatar.GetClothes()),
        ("accessory", avatar.GetAccessories()),
        ("hair", avatar.GetHairs()),
    ) for item in items]


def all_objects():
    """Characters, what they wear, props, cameras and lights, without repeats."""
    found = {}
    for avatar in characters():
        found[avatar.GetID()] = avatar
        for _kind, item in worn_items(avatar):
            found.setdefault(item.GetID(), item)
    # EObjectType_Object is not a catch-all filter, so ask for each type.
    for object_type in (RLPy.EObjectType_Prop, RLPy.EObjectType_Camera, RLPy.EObjectType_Light):
        for obj in RLPy.RScene.FindObjects(object_type):
            found.setdefault(obj.GetID(), obj)
    return list(found.values())


def _pick(candidates, args, what):
    wanted = args.get("name")
    if wanted is not None:
        matches = [obj for obj in candidates if wanted in (obj.GetName(), str(obj.GetID()))]
        if len(matches) > 1:
            raise ValueError("Several objects are named %r; use an id: %s" % (wanted, ", ".join(str(obj.GetID()) for obj in matches)))
        if not matches:
            raise ValueError("No %s named %r" % (what, wanted))
        return matches[0]
    ids = [obj.GetID() for obj in RLPy.RScene.GetSelectedObjects()]
    selected = [obj for obj in candidates if obj.GetID() in ids]
    return selected[0] if len(selected) == 1 else None


def find_object(args):
    obj = _pick(all_objects(), args, "object")
    return obj if obj is not None else find_character({})


def find_character(args):
    avatars = characters()
    avatar = _pick(avatars, args, "character")
    if avatar is None and len(avatars) == 1:
        avatar = avatars[0]
    if avatar is None:
        raise ValueError("The scene has no character" if not avatars else "name is required: the scene has several characters")
    return avatar


@contextlib.contextmanager
def undo_step(label):
    """Group changes into one Undo step and redraw afterwards."""
    RLPy.RGlobal.BeginAction(label)
    try:
        yield
    finally:
        RLPy.RGlobal.EndAction()
        RLPy.RGlobal.ForceViewportUpdate()


def existing_file(path):
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("File not found: %s" % path)
    return path


def output_file(args, extensions):
    path = os.path.abspath(args["path"])
    if os.path.splitext(path)[1].lower() not in extensions:
        raise ValueError("path must end in %s" % " or ".join(extensions))
    if not os.path.isdir(os.path.dirname(path)):
        raise FileNotFoundError("Folder not found: %s" % os.path.dirname(path))
    if os.path.exists(path) and not args.get("overwrite"):
        raise FileExistsError("File exists; set overwrite to true to replace it: %s" % path)
    return path
