# Slick CLEAN

One button that makes your meshes cleaner without changing how they look. Press it as often as you like. Below it, a short list of things only you can decide.

Find it in the 3D Viewport sidebar (`N`) under the **Slick CLEAN** tab.

## The Clean button

Pick a **Scope** (selected, visible or all) and press **Clean**. It only does what is always right:

- **Normals:** faces that point the wrong way are turned to match their neighbours. Closed parts point outward; open parts like cards keep the direction most of their faces already have.
- **Interior faces:** walls inside a mesh are removed.
- **Hidden faces:** faces that sit completely inside another closed part of the same mesh are removed, like the back of a small box pushed into a bigger one. Only when the outer part is closed and not see-through, and never across separate objects.
- **Faces lying on each other:** copies are removed, and two faces pressed together (like two boxes touching) disappear. A two-sided card keeps one side.
- **Overlapping vertices** closer than 0.1 mm are merged.
- **Collapsed faces** without any area are removed.
- **Loose vertices and edges** are removed.
- **Extra vertices on straight edges** that hold nothing are removed.
- **Mesh names** are set to the object name.

After each Clean, a **Last Clean** card shows what happened: faces, triangles and vertices before and after, and how often each step kicked in.

UV seams, sharp edges and UV maps are never bent or broken. Shared meshes are cleaned once and not renamed. Pressing Clean a second time changes nothing.

## Worth a look

After every Clean or **Check Only**, the panel lists what is left:

| Item | Level | Single fix |
|---|---|---|
| No UV map | Error | – |
| Negative scale | Error | Apply scale |
| No material | Warning | – |
| Edges with 3+ faces | Warning | – |
| Partly hidden faces (stick halfway into another part) | Note | – |
| Non-uniform or unapplied scale | Note | Apply scale |
| Unapplied rotation | Note | Apply rotation |
| N-gons | Note | Triangulate |
| Duplicate suffix (`.001`) | Note | Remove suffix |
| Default or import name | Note | – |
| Empty or unused material slots | Note | Remove |

Scale and rotation are listed, never changed on their own, because instances and rigs often need them.

Each line can highlight the affected faces, edges or vertices in the viewport, select the objects, select the exact elements in Edit Mode, and apply its single fix. Open a line to see every object on its own.

## With Slick EXPORT

Slick EXPORT can press Clean for you before every export and stop when errors are left. See the [Slick EXPORT readme](../slick_export#working-with-slick-clean).

## Good to know

- Results are not saved in the .blend.
- Linked meshes from other files are skipped.
- A mesh with over 100,000 faces cleans in about a second and a half.
