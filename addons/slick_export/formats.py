"""Exporter definitions for every supported file format.

Each entry knows its operator, the preset folder Blender uses for it,
and which operator settings Slick EXPORT has to control itself.
"""

import bpy


class Format:
    def __init__(self, key, label, op_path, selection_kw, ext, forced=None, ext_from=None):
        self.key = key
        self.label = label
        self.op_path = op_path              # e.g. "export_scene.fbx"
        self.selection_kw = selection_kw    # name of the "selected only" option
        self.ext = ext
        self.forced = forced or {}          # options that would break per-asset export
        self.ext_from = ext_from            # (option, {value: ext}) for formats with variants

    @property
    def preset_subdir(self):
        return "operator/" + self.op_path

    def operator(self):
        module, name = self.op_path.split(".")
        return getattr(getattr(bpy.ops, module), name)

    def available(self):
        try:
            self.operator().get_rna_type()
            return True
        except (KeyError, AttributeError):
            return False

    def property_names(self):
        rna = self.operator().get_rna_type()
        return {p.identifier for p in rna.properties if p.identifier != "rna_type"}

    def extension(self, settings):
        if self.ext_from:
            option, mapping = self.ext_from
            return mapping.get(settings.get(option), self.ext)
        return self.ext


FORMATS = {
    "FBX": Format(
        "FBX", "FBX", "export_scene.fbx", "use_selection", ".fbx",
        forced={"use_visible": False, "use_active_collection": False, "batch_mode": "OFF"},
    ),
    "GLTF": Format(
        "GLTF", "glTF", "export_scene.gltf", "use_selection", ".glb",
        forced={"use_visible": False, "use_active_collection": False, "use_active_scene": False},
        ext_from=("export_format", {"GLB": ".glb", "GLTF_SEPARATE": ".gltf", "GLTF_EMBEDDED": ".gltf"}),
    ),
    "OBJ": Format("OBJ", "OBJ", "wm.obj_export", "export_selected_objects", ".obj"),
    "USD": Format(
        "USD", "USD", "wm.usd_export", "selected_objects_only", ".usdc",
        forced={"visible_objects_only": False},
    ),
    "STL": Format("STL", "STL", "wm.stl_export", "export_selected_objects", ".stl",
                  forced={"use_batch": False}),
    "PLY": Format("PLY", "PLY", "wm.ply_export", "export_selected_objects", ".ply"),
    "ABC": Format("ABC", "Alembic", "wm.alembic_export", "selected", ".abc",
                  forced={"visible_objects_only": False}),
}

# Options a preset must never override: Slick EXPORT sets them per asset.
NEVER_FROM_PRESET = {"filepath", "check_existing", "filter_glob", "directory", "filename"}


def enum_items():
    return [(f.key, f.label, "Export as " + f.label) for f in FORMATS.values()]
