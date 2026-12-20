# Changelog

## 0.1.0 (unreleased)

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
