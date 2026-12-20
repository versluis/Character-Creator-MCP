import RLPy

from ..registry import tool
from ._common import NAME, check, existing_file, find_object, undo_step

# Verified on CC 5.21 PBR materials. The channels that are actually called
# Normal and Roughness load into the base colour instead.
_TEXTURES = {
    "base_color": RLPy.EMaterialTextureChannel_Diffuse,
    "normal": RLPy.EMaterialTextureChannel_Bump,
    "roughness": RLPy.EMaterialTextureChannel_Shininess,
    "metallic": RLPy.EMaterialTextureChannel_Metallic,
    "opacity": RLPy.EMaterialTextureChannel_Opacity,
}
# Reading a material in the same call that changed it returns the old values.
_DONE = {"status": "ok", "note": "Use get_material to read the new values."}
_TARGET = {
    "name": NAME,
    "mesh": {"type": "string", "description": "Mesh name from list_materials."},
    "material": {"type": "string", "description": "Material name from list_materials."},
}


def _component(args):
    obj = find_object(args)
    component = obj.GetMaterialComponent()
    if component is None:
        raise RuntimeError("%s has no materials" % obj.GetName())
    return obj, component


def _target(args):
    obj, component = _component(args)
    mesh, material = args["mesh"], args["material"]
    if mesh not in list(obj.GetMeshNames()):
        raise ValueError("%s has no mesh named %r" % (obj.GetName(), mesh))
    if material not in list(component.GetMaterialNames(mesh)):
        raise ValueError("%s has no material named %r" % (mesh, material))
    return component, mesh, material


def _key():
    key = RLPy.RKey()
    key.SetTime(RLPy.RGlobal.GetTime())
    return key


def _describe(component, mesh, material):
    color = component.GetDiffuseColor(mesh, material)
    return {
        "mesh": mesh,
        "material": material,
        "shader": component.GetShader(mesh, material),
        "color": {"r": color.R(), "g": color.G(), "b": color.B()},
        "opacity": component.GetOpacity(mesh, material),
        "textures": [slot for slot, channel in _TEXTURES.items() if component.HasImage(mesh, material, channel)],
    }


@tool("List the meshes and materials of an object with their shaders. A character's list includes what it wears.", {"name": NAME}, read_only=True)
def list_materials(args):
    obj, component = _component(args)
    return {"object": obj.GetName(), "materials": [
        {"mesh": mesh, "material": material, "shader": component.GetShader(mesh, material)}
        for mesh in obj.GetMeshNames() for material in component.GetMaterialNames(mesh)
    ]}


@tool("Read one material: colour, opacity, loaded textures, and the shader's own parameters.", _TARGET, ["mesh", "material"], read_only=True)
def get_material(args):
    component, mesh, material = _target(args)
    return dict(_describe(component, mesh, material), shader_parameters={
        name: list(component.GetShaderParameter(mesh, material, name))
        for name in component.GetShaderParameterNames(mesh, material)
    })


@tool("Change a material in one Undo step. Only the given settings change.", dict(
    _TARGET,
    color={"type": "object", "description": "Diffuse colour, each channel 0 to 1.", "properties": {c: {"type": "number", "minimum": 0, "maximum": 1} for c in "rgb"}, "required": ["r", "g", "b"]},
    opacity={"type": "number", "minimum": 0, "maximum": 100, "description": "0 (invisible) to 100 (solid)."},
    shader={"type": "string", "description": "Shader name, e.g. PBR or Traditional."},
    shader_parameters={"type": "object", "description": "{parameter: [numbers]}, as returned by get_material.", "additionalProperties": {"type": "array", "items": {"type": "number"}}},
), ["mesh", "material"])
def set_material(args):
    component, mesh, material = _target(args)
    color, opacity, shader = args.get("color"), args.get("opacity"), args.get("shader")
    if color is not None:
        color = [float(color[channel]) for channel in "rgb"]
        if not all(0 <= value <= 1 for value in color):
            raise ValueError("Colour channels go from 0 to 1")
    if opacity is not None and not 0 <= opacity <= 100:
        raise ValueError("opacity goes from 0 to 100")
    if shader is not None and shader not in list(component.GetShaderNames()):
        raise ValueError("Unknown shader. Choose from: %s" % ", ".join(component.GetShaderNames()))
    with undo_step("MCP: material"):
        if shader is not None:
            check(component.SetShader(mesh, material, shader), "Could not set the shader")
        if color is not None:
            check(component.AddDiffuseKey(_key(), mesh, material, RLPy.RRgb(*color)), "Could not set the colour")
        if opacity is not None:
            check(component.AddOpacityKey(_key(), mesh, material, float(opacity)), "Could not set the opacity")
        for name, values in args.get("shader_parameters", {}).items():
            if name not in list(component.GetShaderParameterNames(mesh, material)):
                raise ValueError("The shader has no parameter named %r" % name)
            check(component.SetShaderParameter(mesh, material, name, [float(value) for value in values]), "Could not set %s" % name)
    return dict(_DONE, mesh=mesh, material=material)


@tool("Load an image file into a texture slot of a PBR material.", dict(
    _TARGET, slot={"type": "string", "enum": list(_TEXTURES)}, path={"type": "string", "description": "Full path of the image."},
), ["mesh", "material", "slot", "path"])
def load_texture(args):
    component, mesh, material = _target(args)
    path = existing_file(args["path"])
    if args["slot"] not in _TEXTURES:
        raise ValueError("slot must be one of: %s" % ", ".join(_TEXTURES))
    if component.GetShader(mesh, material) != "PBR":
        raise ValueError("Slots are only verified for the PBR shader; this material uses %s" % component.GetShader(mesh, material))
    with undo_step("MCP: texture"):
        check(component.LoadImageToTexture(mesh, material, _TEXTURES[args["slot"]], path), "Could not load the texture")
    return dict(_DONE, mesh=mesh, material=material)
