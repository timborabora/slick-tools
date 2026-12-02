# Slick RIZOM

A free bridge between Blender and RizomUV. Send your meshes over, unwrap, and bring only the UVs back. Modifiers, materials, names and everything else stay exactly as they were.

Needs **RizomUV 2027 or newer**. It talks to RizomUV through RizomUVLink, the open Python module that ships with RizomUV.

Find it in the 3D Viewport sidebar (`N`) under the **Slick RIZOM** tab.

## How it works

1. Select your meshes and press **Send**. RizomUV starts if it isn't running yet and loads them with their current UVs.
2. Unwrap in RizomUV.
3. Press **Get** in Blender. The UVs land on the meshes you sent, even if they are hidden or no longer selected.

Turn on **Live sync** to skip step 3: the UVs come back on their own a moment after they stop changing in RizomUV.

| Button | What it does |
|---|---|
| Send | Sends the selected meshes (without modifiers) to RizomUV |
| Get | Brings the UVs back |
| Reopen Last | Loads the last sent file into RizomUV again |
| Close RizomUV | Closes the RizomUV that Slick RIZOM started |

| Setting | What it does |
|---|---|
| UV Map | The UV map that goes over and gets the result. Created on the mesh if it doesn't exist |
| On send | *Nothing* or *Unfold* right after loading |
| Mark seams from UV islands | Marks island borders as seams (on by default) |
| Mark sharp from UV islands | Marks island borders as sharp edges |
| Close RizomUV after getting | Closes RizomUV once the UVs are back |

## Safe by design

UVs are matched by the position of each face in the world, not by vertex numbers. If RizomUV reorders the mesh, the UVs still land in the right place. If the mesh was changed in RizomUV (faces deleted, vertices welded), that mesh is skipped with a message instead of getting broken UVs.

## Setup

Slick RIZOM starts its own RizomUV on the first **Send**, so it can talk to it. A RizomUV you opened yourself isn't connected; you can close it.


RizomUV is found automatically on Windows and macOS. If not, set the **RizomUV folder** in the add-on preferences: the folder that contains `RizomUVLink` (on macOS, the RizomUV .app).
