# Slick BAKE

Everything between your finished low and high poly and the baker: find the pairs, pull apart what moves, and write one low and one high FBX for Marmoset Toolbag or Substance Painter.

Find it in the 3D Viewport sidebar (`N`) under the **Slick BAKE** tab.

## Pairs

Objects are paired by name:

- `Crate_low` ↔ `Crate_high`
- Several high parts for one low work too: `Crate_high`, `Crate_high_lid`, `Crate_high_screws`

**Find Pairs** lists every pair with its status:

- missing low or high
- low without a UV map (error)
- low and high that don't line up, usually because one of them was moved

With the scope set to *Selected*, selecting only the lows is enough: their highs are found anywhere in the scene. The arrow button marks a pair to explode, the cursor button selects it.

## Explode

Only the pairs you mark move. Everything else stays where it is, so ambient occlusion between static parts stays correct. Mark the parts that move in the game, like doors, lids or wheels.

**Explode** lines the marked pairs up next to the rest of the assembly, low and high together. **Restore** puts them back exactly, even after saving and reopening the file.

## Export

**Export Low + High** writes two files into the folder:

- `<Name>_low.fbx` with the low of every complete pair
- `<Name>_high.fbx` with every high

| Setting | What it does |
|---|---|
| Folder | `//bake/` puts the files next to the .blend |
| Name | File name; empty uses the name of the .blend |
| Triangulate low | Triangulates the low in the file, so the normal map matches the engine. Your scene stays as it is |
| Explode in file | Writes the marked pairs pulled apart without moving them in your scene |

Hidden high polys are exported too, and modifiers are applied in the file. Pairs that are missing a partner are left out.
