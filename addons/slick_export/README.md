# Slick EXPORT

Select your assets, click once, and each one lands in its own file, centred at the world origin. Your scene stays exactly as it was.

Find it in the 3D Viewport sidebar (`N`) under the **Slick EXPORT** tab.

## Features

- **Any format:** FBX, glTF, OBJ, USD, STL, PLY and Alembic.
- **Your presets:** pick any export preset you already have. No need to set the same options twice.
- **Hierarchies stay together:** a parent and all its children become one file. Select a child and the whole asset comes along.
- **Clean pivots:** move the object origin or the bottom centre of the asset to 0,0,0, or keep the world position.
- **Only what changed:** unchanged assets are skipped, so large batches finish in seconds.
- **One-click re-export:** sends the last batch again, whatever is selected right now.
- **Works on every machine:** settings are saved in the .blend, and `//export/` paths are relative to it.
- **One-click updates:** the globe button next to the version checks for a new release and installs it, no restart needed.

## Settings

| Setting | Description |
|---|---|
| Format | File type to export |
| Preset | Export preset for that format, or the exporter's defaults |
| Folder | Where files go. `//` means next to the .blend file |
| Group | **Hierarchy:** one file per top parent. **Objects:** one file per object. **Collection:** one file per collection |
| Pivot | **Keep position** (default), **Object origin** or **Bottom center** |
| Only changed | Skip assets that haven't changed since their last export |
| Expand to top parent | Export the whole hierarchy when only a child is selected |
| Include hidden children | Also export hidden children, such as `UCX_` collision meshes. Off by default |

## Working with Slick PREP

With [Slick PREP](../slick_prep) installed, a **Slick PREP** card appears in the panel:

| Setting | What it does |
|---|---|
| Check | **Block on errors** (default): stop the export when PREP finds errors, let warnings through. **Warn only**: export and list the problems in the report. **Off**: no check |
| Fix safe issues first | Runs PREP's *Fix All Safe* on the assets before exporting: mesh names, transforms, loose geometry, material slots |

Below that, a status line shows the result for the assets you're about to export. The magnifier checks again, the window button checks and jumps to the PREP tab with the full list. If an export is blocked, **Export Anyway** skips the check once.

Without Slick PREP, none of this shows up and Slick EXPORT works on its own.

## How change detection works

Each export writes a `slick_manifest.json` into the export folder. It holds a fingerprint per asset, built from the final geometry including modifiers, UVs and attributes, material names, bones, keyframes and the export settings.

If any of that changes, or the file is missing, the asset is exported again. Moving an asset around the scene does not count as a change, since it is placed at the origin anyway.

Untick *Only changed* to force a full export.

## Good to know

- Presets are read, never run as code. The file path and the "selected only" option are always set by Slick EXPORT.
- Assets with an animated position are exported where they are, with a note in the report.
- Objects in excluded collections can't be exported and are listed in the report.
