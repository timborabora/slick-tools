"""Build Blender extension ZIPs and the repository index for Slick Addons.

    python tools/build.py zips
    python tools/build.py index --base-url https://github.com/<user>/slick-tools/releases/download

The ZIPs are reproducible: same source in, byte-identical archive out.
"""

import argparse
import fnmatch
import hashlib
import json
import os
import sys
import tomllib
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDONS = os.path.join(ROOT, "addons")
DIST = os.path.join(ROOT, "dist")

# Fields copied from blender_manifest.toml into index.json.
INDEX_FIELDS = ("id", "schema_version", "name", "version", "tagline", "maintainer", "type",
                "website", "tags", "blender_version_min", "blender_version_max", "license",
                "permissions", "platforms")


def manifests():
    for name in sorted(os.listdir(ADDONS)):
        path = os.path.join(ADDONS, name, "blender_manifest.toml")
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                yield os.path.join(ADDONS, name), tomllib.load(fh)


def zip_name(manifest):
    return f"{manifest['id']}-{manifest['version']}.zip"


def release_tag(manifest):
    return f"{manifest['id']}-v{manifest['version']}"


def _excluded(rel, patterns):
    parts = rel.split("/")
    for pattern in patterns:
        if pattern.endswith("/"):
            if pattern.rstrip("/") in parts[:-1]:
                return True
        elif pattern == ".*":
            if any(p.startswith(".") for p in parts):
                return True
        elif fnmatch.fnmatch(parts[-1], pattern):
            return True
    return False


def build_zip(folder, manifest):
    patterns = manifest.get("build", {}).get("paths_exclude_pattern", ["__pycache__/", ".*"])
    files = []
    for dirpath, _dirs, names in os.walk(folder):
        for name in names:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, folder).replace(os.sep, "/")
            if not _excluded(rel, patterns):
                files.append((rel, full))
    files.sort()

    os.makedirs(DIST, exist_ok=True)
    target = os.path.join(DIST, zip_name(manifest))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel, full in files:
            info = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(full, "rb") as fh:
                zf.writestr(info, fh.read())
    return target


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_zips(_args):
    lines = []
    for folder, manifest in manifests():
        path = build_zip(folder, manifest)
        print(f"built {os.path.relpath(path, ROOT)}")
        lines.append("\t".join([manifest["id"], manifest["version"], release_tag(manifest),
                                os.path.basename(path), manifest["name"]]))
    with open(os.path.join(DIST, "builds.tsv"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def cmd_index(args):
    base = args.base_url.rstrip("/")
    data = []
    for _folder, manifest in manifests():
        archive = os.path.join(DIST, zip_name(manifest))
        if not os.path.isfile(archive):
            sys.exit(f"missing {archive}, run 'zips' first")
        entry = {k: manifest[k] for k in INDEX_FIELDS if k in manifest}
        entry["archive_url"] = f"{base}/{release_tag(manifest)}/{zip_name(manifest)}"
        entry["archive_size"] = os.path.getsize(archive)
        entry["archive_hash"] = "sha256:" + sha256(archive)
        data.append(entry)
    index = {"version": "v1", "blocklist": [], "data": data}
    with open(os.path.join(DIST, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=2)
    print(f"index.json with {len(data)} extension(s)")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("zips")
    p = sub.add_parser("index")
    p.add_argument("--base-url", required=True)
    args = parser.parse_args()
    {"zips": cmd_zips, "index": cmd_index}[args.cmd](args)


if __name__ == "__main__":
    main()
