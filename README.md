# Slick Tools

Small Blender add-ons that take the busywork out of an asset pipeline. Install once, and every workstation stays up to date on its own.

Works with Blender 4.2 and newer, tested on 5.3.

## Tools

| Tool | What it does |
|---|---|
| [Slick EXPORT](addons/slick_export) | Exports every selected asset to its own file at the world origin, using your own export presets |
| [Slick CLEAN](addons/slick_clean) | One safe button for cleaner meshes, plus a short list of what's worth a look |
| [Slick BAKE](addons/slick_bake) | Finds low/high pairs, explodes the parts that move and writes one low and one high FBX for Marmoset or Substance |
| [Slick RIZOM](addons/slick_rizom) | Free bridge to RizomUV 2027+: send meshes, unwrap, bring only the UVs back |

## Install

Do this once per machine:

1. In Blender, open **Edit › Preferences › Get Extensions**.
2. Open the **Repositories** dropdown in the top right, click **+** and choose **Add Remote Repository**.
3. Paste this URL:
   ```
   https://github.com/timborabora/slick-tools/releases/download/extensions/index.json
   ```
4. Tick **Check for Updates on Startup**.
5. Install any Slick tool from the list.

New versions show up in Blender automatically from then on.

## Shared presets

Blender keeps export presets per machine. To have the same presets everywhere, either:

- **Ship them with the add-on.** Put preset files in `addons/slick_export/presets/<operator>/`, for example `presets/export_scene.fbx/Unreal.py`, then release a new version.
- **Use a synced folder.** Set *Shared preset folder* in the add-on preferences. Presets found there take priority over local ones.

Blender's own preset folders:

- Windows: `%APPDATA%\Blender Foundation\Blender\5.3\scripts\presets\operator\`
- Linux: `~/.config/blender/5.3/scripts/presets/operator/`
- macOS: `~/Library/Application Support/Blender/5.3/scripts/presets/operator/`

## Releasing

1. Raise `version` in the add-on's `blender_manifest.toml`, e.g. `1.0.0` → `1.0.1`.
2. Push to `main`.

GitHub Actions runs the tests in Blender, publishes a release and updates the extension index. Pushes without a version change are only tested.

## Development

```
pip install -r requirements-test.txt
python tests/test_slick_export.py
python tests/test_slick_clean.py
python tests/test_slick_bake.py
python tests/test_slick_rizom.py
python tests/test_integration.py
```

Build the archives and index locally:

```
python tools/build.py zips
python tools/build.py index --base-url https://github.com/timborabora/slick-tools/releases/download
```

## License

GPL-3.0-or-later, same as Blender.
