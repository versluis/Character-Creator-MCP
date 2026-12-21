# Changelog

## 0.5.0 - 2026-12-20

- `skingen_daz_textures`: cover a CC3+ or CC5 character with a Daz Genesis character's skin through SkinGen Premium's UV Transfer tools, with base colour and normal maps.

### Findings

- The eight Genesis 8 Female UV Transfer tools together cover the CC3+ base without gaps. The back of the head and the shoulders need the Daz torso map; with the face map, the scalp is blotchy and the neck white.
- SkinGen accepts any tool on any material without a warning, so the material has to be chosen first.
- Loading your own textures into SkinGen needs SkinGen Premium. Without it, a notice appears and nothing loads.
- Changing SkinGen's layers while it still reads a dropped image crashed Character Creator once.
- Normal maps work at SkinGen's default strength of 0.5. Zelara 8's are subtle; a character with stronger normal maps shows clear relief.
- With normal maps, a faint line shows across the crown, where the Face layer meets the BackSkull layer.
- A full run with base colour and normal maps takes about 7 minutes; base colour alone takes under 4.

## 0.4.0 - 2026-12-20

- `transformer_import` handles full characters: the new `body` option sets the texture bake, high-poly source, texture profile and folder, and the high and low meshes.
- `accept_high_poly_warning` continues past Transformer's high-poly source warning. Without it, the question is left for the user.
- A long bake that blocks Character Creator no longer counts as a failure, and an import that ends without a new character is reported as one.

### Findings

- Tested unattended with six characters, two imports each, and a restart before every import. The five Genesis 8 and 8.1 characters came in at subdivision 2.
- One import with an HD bake took Character Creator from 2.5 GB to about 30 GB of memory, and to over 40 GB for the Genesis 9 character. Imports that use the figure's own maps stayed below 6 GB.
- The Genesis 9 character came in at subdivision 1 after the high-poly source warning. It was an early export whose OBJ and FBX may not match, so Genesis 9 still needs a test with a newer one.
- Transformer skips its character type dialog for Genesis 8 and 8.1, where only one type fits.

## 0.3.0 - 2026-12-20

- `transformer_import`: import a Daz FBX clothing export through Transformer without manual steps.
- `clothing_postprocess`: run your own script on the imported character.
- `job_status`: follow long jobs.
- `mcp_config.local.json` for settings that should stay out of Git.

### Findings

- Transformer adds a character and leaves the existing ones in the scene.
- Its character type dialog lists only the types that fit the file, with no sign that the selected one is the right one.

## 0.2.0 - 2026-12-20

- `restart_cc`: save or discard the scene, restart Character Creator and reopen the project. Also starts it when it is closed.
- `cc_status`: whether Character Creator is running and answering, its memory use, and open dialogs.
- `list_dialogs`: the dialogs and pop-ups open in Character Creator.

### Findings

- After a forced close with unsaved changes, Character Creator offers to recover them at the next start. `restart_cc` therefore answers its save question with No, and forces it closed only if it does not respond.

## 0.1.0 - 2026-12-20

First version, for Character Creator 5. Tested live on 5.21.2327 (Python API 0.8.4).

- Plugin with a local MCP server on port 8767 that starts with Character Creator.
- Stdio bridge for Claude Desktop and Claude Code.
- 24 tools for the app, scene, morph sliders, materials and files.

### Findings

- A character loaded right after Character Creator starts may list only its 90 eye sliders. The head and body sliders (over 3,000 with the content installed on the test machine) appear once the slider library has loaded.
- A promotional pop-up, sometimes shown on the first launch, holds up texture loading until it is closed. Tools still work meanwhile, but renders show white surfaces.
- Reading a material in the same call that changed it returns the old values. A separate call returns the new ones.

### Not yet tested

- The contents of exported FBX files in Unreal and Unity, and the `unity` preset.
- Textures in slots other than base colour through these tools.
- Character Creator 4.
