# Slick PREP

One click lists everything that could go wrong with your assets before they reach Unity, Unreal or Substance, and fixes most of it on the spot.

Find it in the 3D Viewport sidebar (`N`) under the **Slick PREP** tab.

## How it works

1. Pick a **Scope**: the selection, everything visible, or the whole view layer.
2. Click **Check**.
3. Work through the list. Errors come first, then warnings, then notes.

Every result line shows how often the problem occurs and has buttons to:

- **Highlight** the affected faces, edges or vertices in the viewport (red for errors, orange for warnings, blue for notes)
- **Select the objects**
- **Select the exact elements** in Edit Mode
- **Fix** it, where an automatic fix makes sense

Open a line to see the objects one by one, each with the same buttons.

**Fix All Safe** fixes only what can't change how an asset looks: names, transforms, loose geometry and material slots. Merging vertices, triangulating or flipping normals always stays your call.

## Checks

| Check | Level | Fix |
|---|---|---|
| Mesh name differs from object name | Warning | Rename mesh ✓ |
| Duplicate suffix (`.001`) | Warning | Remove suffix if free ✓ |
| Default or import name (`Cube`, `Plane`, `pCube1`…) | Warning | – |
| Negative scale | Error | Apply scale ✓ |
| Non-uniform scale | Warning | Apply scale ✓ |
| Unapplied scale | Warning | Apply scale ✓ |
| Unapplied rotation | Warning | Apply rotation ✓ |
| Collapsed faces (no area) | Error | Dissolve |
| Overlapping vertices (closer than 0.1 mm) | Warning | Merge |
| Loose vertices | Warning | Delete ✓ |
| Loose edges | Warning | Delete ✓ |
| Edges with 3+ faces | Warning | – |
| N-gons | Warning | Triangulate |
| Inconsistent normals | Warning | Recalculate |
| No UV map | Error | – |
| No material | Warning | – |
| Empty material slots | Warning | Remove ✓ |
| Unused material slots | Note | Remove ✓ |

✓ = included in **Fix All Safe**.

## With Slick EXPORT

Slick EXPORT can run these checks on every export, stop on errors and apply *Fix All Safe* first. See the [Slick EXPORT readme](../slick_export#working-with-slick-prep).

## Good to know

- Shared meshes are never renamed or transformed, since that would change other objects too.
- Lights, cameras and empties are skipped in the transform checks; they are usually rotated on purpose.
- Results are not saved in the .blend. After editing, click **Check** again.
- A mesh with over half a million faces checks in about a second.
