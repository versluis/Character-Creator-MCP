from ..registry import tool
from ._common import NAME, check, find_character, undo_step


def _shaping(args):
    avatar = find_character(args)
    component = avatar.GetAvatarShapingComponent()
    if component is None:
        raise RuntimeError("%s has no morph sliders" % avatar.GetName())
    return avatar, component


def _describe(component, morph_id):
    limits = component.GetShapingMorphMinMax(morph_id)
    low, high = limits if isinstance(limits, (tuple, list)) else (limits.first, limits.second)
    return {"weight": component.GetShapingMorphWeight(morph_id), "min": low, "max": high}


def _all_sliders(component):
    """{id: name} for every slider; "" means all categories."""
    return dict(zip(component.GetShapingMorphIDs(""), component.GetShapingMorphDisplayNames("")))


@tool("Browse a character's morph slider categories, one level at a time, with the number of sliders in each.", {
    "name": NAME,
    "parent": {"type": "string", "description": "Category to look inside, from an earlier result. Default: top level."},
}, read_only=True)
def list_morph_categories(args):
    avatar, component = _shaping(args)
    categories = list(component.GetShapingMorphCatergoryNames())  # sic
    parent = args.get("parent", "").strip("/")
    if parent and parent not in categories:
        raise ValueError("Unknown category: %s" % parent)
    result = {"character": avatar.GetName(), "total_sliders": len(_all_sliders(component)), "categories": [
        {"category": category, "sliders": len(component.GetShapingMorphIDs(category))}
        for category in categories if category.rpartition("/")[0] == parent
    ]}
    if "Actor" not in categories:
        # Seen on CC 5.21 with the first character after a start; the same
        # character had every slider when loaded again later.
        result["note"] = "Head and body sliders are missing: Character Creator may not have loaded its slider library yet. Loading the character again can help."
    return result


@tool("Find morph sliders by text and/or category, with their current weight and range. Use the returned id with set_morph_sliders.", {
    "name": NAME,
    "search": {"type": "string", "description": "Text to find in the slider name or id."},
    "category": {"type": "string", "description": "Exact name from list_morph_categories."},
    "changed_only": {"type": "boolean", "description": "Only sliders whose weight is not 0."},
    "limit": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Default 50."},
}, read_only=True)
def list_morph_sliders(args):
    avatar, component = _shaping(args)
    sliders = _all_sliders(component)
    category = args.get("category")
    if category:
        categories = list(component.GetShapingMorphCatergoryNames())
        if category not in categories:
            raise ValueError("Unknown category. Choose from: %s" % ", ".join(categories))
        members = set(component.GetShapingMorphIDs(category))
        sliders = {morph_id: label for morph_id, label in sliders.items() if morph_id in members}
    search = args.get("search", "").lower()
    matches = [
        (morph_id, label) for morph_id, label in sliders.items()
        if (search in label.lower() or search in morph_id.lower())
        and not (args.get("changed_only") and component.GetShapingMorphWeight(morph_id) == 0)
    ]
    limit = max(1, min(500, int(args.get("limit", 50))))
    return {"character": avatar.GetName(), "total": len(matches), "sliders": [
        dict({"id": morph_id, "name": label}, **_describe(component, morph_id)) for morph_id, label in matches[:limit]
    ]}


@tool("Set one or more morph sliders as a single Undo step. Nothing changes if any id or weight is invalid.", {
    "name": NAME,
    "sliders": {"type": "object", "additionalProperties": {"type": "number"}, "minProperties": 1, "description": "{slider id: weight}, with ids and ranges from list_morph_sliders."},
}, ["sliders"])
def set_morph_sliders(args):
    avatar, component = _shaping(args)
    if not args["sliders"]:
        raise ValueError("sliders is empty")
    known = _all_sliders(component)
    for morph_id, weight in args["sliders"].items():
        if morph_id not in known:
            raise ValueError("Unknown slider id: %s" % morph_id)
        now = _describe(component, morph_id)
        if not now["min"] <= float(weight) <= now["max"]:
            raise ValueError("%s must be between %s and %s" % (morph_id, now["min"], now["max"]))
    with undo_step("MCP: morph sliders"):
        for morph_id, weight in args["sliders"].items():
            check(component.SetShapingMorphWeight(morph_id, float(weight)), "Could not set %s" % morph_id)
    return {"character": avatar.GetName(), "weights": {morph_id: component.GetShapingMorphWeight(morph_id) for morph_id in args["sliders"]}}
