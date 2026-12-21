# Jay's CC MCP

An MCP server that lets Claude and other MCP clients work in Reallusion **Character Creator**: inspect the scene, shape characters, edit materials, load content, and export.

**Status: 0.5.0, early.** Tested with Character Creator 5.21 on Windows. Character Creator 4 support is planned.

## How it works

A plugin inside Character Creator serves MCP at `http://127.0.0.1:8767/mcp` and runs each call on the app's main thread. Clients that launch a local command, such as Claude Desktop, connect through `bridge/cc-bridge.mjs`, which keeps working while Character Creator is closed.

It can run next to [Jay's iClone MCP](https://github.com/versluis/iClone8-MCP), which uses port 8766. The port here can be changed in `mcp_config.json`; pass the new URL to the bridge as an argument.

## Install

1. Clone this repository.
2. Link it into Character Creator's plugin folder. In a Command Prompt (as administrator if Character Creator is under Program Files):

   ```bat
   mklink /J "<Character Creator folder>\Bin64\OpenPlugin\Character-Creator-MCP" "<your clone>"
   ```

3. Restart Character Creator. The server starts with it. **Plugins > Jay's CC MCP > Open MCP server** shows its status.

### Connect Claude Desktop

Requires Node.js 18 or later. Add this to `claude_desktop_config.json`, then restart Claude Desktop:

```json
{
  "mcpServers": {
    "character-creator": {
      "command": "node",
      "args": ["<your clone>\\bridge\\cc-bridge.mjs"]
    }
  }
}
```

### Connect Claude Code

```
claude mcp add -s user character-creator -- node "<your clone>\bridge\cc-bridge.mjs"
```

## Tools

| Area | Tools |
| --- | --- |
| App | `ping_cc`, `get_app_info`, `look`, `undo`, `redo`, `list_dialogs`, `reload_tools` |
| Scene | `list_objects`, `get_selection`, `select_object`, `set_visibility`, `get_character`, `set_subdivision` |
| Morphs | `list_morph_categories`, `list_morph_sliders`, `set_morph_sliders` |
| Materials | `list_materials`, `get_material`, `set_material`, `load_texture` |
| Files | `list_content`, `load_content`, `open_project`, `save_project`, `export_fbx` |
| Transformer | `transformer_import`, `clothing_postprocess`, `job_status` |
| SkinGen | `skingen_daz_textures` |
| Process (bridge only) | `cc_status`, `restart_cc` |

Saving and exporting never replace a file unless `overwrite` is true.

### Importing from Daz

`transformer_import` takes an FBX through Transformer by answering its dialogs, because Transformer has no Python API. It is verified on Character Creator 5.21 for Genesis 9 clothing and for full Genesis 8 and 8.1 characters. If a dialog appears that it does not know, it leaves it open for the user and goes on once it has been answered. Long imports continue in the background; `job_status` follows them.

For a full character with skin, set `body`. Two recipes have worked:

| | Detail baked from the HD mesh | The figure's own normal maps |
| --- | --- | --- |
| `textures` | `BASIC` | `ADVANCED` |
| `bake_size` | `4096` | `4096` |
| `high_poly_source` | body-only OBJ at subdivision 2, in the A-pose | the same |
| `high_mesh`, `low_mesh` | OBJs in the UV Prep pose, at subdivision 4 and 2 | leave out |
| `texture_profile`, `texture_folder` | leave out | the INI file and its folder |
| Time | about 18 minutes | 14 to 19 minutes |
| Memory afterwards | about 30 GB | 4 to 6 GB |

After a good import, the character is at subdivision 2. To queue several, call `restart_cc` before each one to free the memory.

`clothing_postprocess` runs a Python script of your own on the imported character. The script is not part of this project. Set its path in `mcp_config.local.json`, next to `mcp_config.json`:

```json
{ "clothing_postprocess_script": "C:/path/to/script.py" }
```

For an export named `<name>_CC_A.fbx`, the script finds `<name>_glass.txt` as `CC_GlassMaterials.txt` in its own folder. The first line of that file must be `# FBX`, a tab, and the path of the FBX.

### Daz skin textures through SkinGen

`skingen_daz_textures` paints a Daz Genesis character's skin onto a CC3+ or CC5 character, without Transformer. It needs SkinGen Premium, whose UV Transfer tools map the Daz UVs onto the CC skin. Give the Face, Torso, Arms and Legs maps (Daz tiles 1001, 1002, 1004 and 1003) for `base_color`, `normal` or both. It works SkinGen's panel the way a user drags files in, because SkinGen has no Python API.

| SkinGen layer | CC material | Daz map |
| --- | --- | --- |
| Face | Head | Face |
| BackSkull | Head | Torso |
| Body | Body | Torso |
| Arm | Arm | Arms |
| Shoulder | Arm | Torso |
| Leg | Leg | Legs |
| Fingernails | Nails | Arms |
| Toenails | Nails | Legs |

The back of the head and the shoulders take the torso map, not the face or arms map: that is where Genesis UVs keep the skin around them. Layers that already exist are reused, so a second run can add normal maps. Each map takes about 20 seconds per layer, because changing SkinGen while it reads an image can crash Character Creator. The tool runs as a job; leave Character Creator alone until it ends. The eyes, mouth and teeth keep their CC textures, and the shape does not change. Save the project afterwards.

Verified on Character Creator 5.21 with Genesis 8 Female textures (Zelara 8 and a character based on her) on the CC3+ base. Genesis 3 and 8 Male use the same eight tools but are untested. Genesis 8.1 has three more tools and is not supported yet.

### Restarting Character Creator

`restart_cc` saves or discards the open scene, closes Character Creator, starts it again and reopens the saved project. It can also start Character Creator when it is closed. It closes nothing unless the scene was saved or the caller chose `discard`. `cc_status` reports memory use, so a long session can restart before Character Creator becomes unstable.

Both tools run in the bridge, so clients that connect straight to the HTTP address do not have them. The program is found through the Windows registry; set the `CC_EXE` environment variable to use another one.

## Security

The server accepts connections from this computer only and refuses requests from web pages. It has no password, so any program running on the computer can use it.

## Development

Use Character Creator's own Python, so the tests also check every call against its `RLPy.py`:

```
"<Character Creator folder>\Bin64\CharacterCreatorpy.exe" -B tests\test_core.py
"<Character Creator folder>\Bin64\CharacterCreatorpy.exe" -B tests\test_tools.py
"<Character Creator folder>\Bin64\CharacterCreatorpy.exe" -B tests\test_transformer.py
node --test tests/restart.test.mjs
```

Add a tool by decorating a function in `jays_cc_mcp/tools/`. Then run `bridge/make_snapshot.py` with the same Python. Changes in `tools/` need only a `reload_tools` call, or **Stop** and **Start** in the plugin window; other Python changes need a restart of Character Creator.

## Credits and licence

Apache-2.0. The bridge and several API findings come from Jay's iClone MCP, a fork of [gorbabor/mc-iclone8-mcp](https://github.com/gorbabor/mc-iclone8-mcp).
