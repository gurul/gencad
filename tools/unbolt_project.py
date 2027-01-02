#!/usr/bin/env python3
"""Turn a FreeCAD document or STEP file into an Unbolt exploded-view viewer.

Unbolt (https://github.com/JosssphZhou/unbolt, MIT, pinned as the `unbolt/`
git submodule) is an agent skill with a browser viewer that takes an assembly
apart and draws it as annotated line art (SVG / PNG). Its own builder is for
devices reconstructed from research. Here the CAD already exists, so this
bridge meshes each solid with FreeCAD, works out how the parts separate, and
writes the GLB that Unbolt's viewer reads:

    OUT_DIR/
      device.glb               one named node per part, with its explode vector
      index.html, viewer.js,   copied at run time from <unbolt_root>
      live/, vendor/, LICENSE, NOTICE.md, assets/models/LICENSE

Stdlib only, Python 3.9+. Importable (make_viewer) and a CLI:

    python3 tools/unbolt_project.py OUT_DIR --fcstd model.FCStd [--object Base]
    python3 tools/unbolt_project.py OUT_DIR --step model.step
        [--name N] [--axis z] [--parts parts.json] [--overwrite]
"""
import argparse
import array
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import enclose_project as ep

REPO = ep.REPO
VIEWER_FILES = ("index.html", "viewer.js", "LICENSE", "NOTICE.md",
                "assets/models/LICENSE")
VIEWER_DIRS = ("live", "vendor")
MAIN_TAG = "<main>"
MODEL_FILE = "device.glb"
AXES = ("x", "y", "z")
PART_KEYS = ("color", "role", "explode")
MAX_PARTS = 255     # Unbolt's viewer limit
LAST_STAGE = 4      # Unbolt starts parts in stages 0-4
GAP = 0.08          # space between separated parts, as a share of the model
PALETTE = ("#d8d4cb", "#4f7cac", "#e07a5f", "#81b29a", "#f2cc8f", "#6d6875",
           "#9fc2cc", "#b56576")

MESH_SENTINEL = "gencad-unbolt-mesh-ok:"

MESH_SCRIPT = ep.SELECT_SCRIPT + r'''
import array
import sys
import MeshPart

# one file of little-endian float32 triangles per object, in document mm
for i, obj in enumerate(chosen):
    shape = global_shape(obj)
    size = shape.BoundBox.DiagonalLength
    mesh = MeshPart.meshFromShape(
        Shape=shape, LinearDeflection=max(size / 2000.0, 0.005),
        AngularDeflection=0.1, Relative=False)
    points, facets = mesh.Topology
    data = array.array("f")
    for facet in facets:
        for index in facet:
            data.extend(points[index])
    if not data:
        raise RuntimeError("object %%r meshed to nothing" %% obj.Label)
    if sys.byteorder == "big":
        data.byteswap()
    with open(os.path.join(CFG["out"], "%%d.f32" %% i), "wb") as f:
        f.write(data.tobytes())
print(%(sentinel)r + " " + json.dumps(
    {"labels": [o.Label for o in chosen], "consumed": consumed}))
'''


class UnboltProjectError(RuntimeError):
    """Raised for every input, setup or meshing failure."""


def resolve_unbolt_root(unbolt_root=None):
    root = os.path.abspath(unbolt_root or os.environ.get("GENCAD_UNBOLT_ROOT")
                           or os.path.join(REPO, "unbolt"))
    missing = [f for f in VIEWER_FILES + VIEWER_DIRS
               if not os.path.exists(os.path.join(root, f))]
    if missing:
        raise UnboltProjectError(
            "Unbolt viewer not found: %s is missing %s. The unbolt/ submodule "
            "is probably not checked out; run: git submodule update --init "
            "unbolt (or set GENCAD_UNBOLT_ROOT to an Unbolt checkout)"
            % (root, ", ".join(missing)))
    return root


def mesh_source(path, objects=None, freecadcmd=None,
                timeout_s=ep.FREECAD_TIMEOUT_S):
    """Mesh the document's solids. Returns ([(label, float32 array)], consumed),
    the triangles in document millimetres."""
    cmd = freecadcmd or ep.find_freecadcmd()
    if not cmd:
        raise UnboltProjectError(
            "freecadcmd not found - install FreeCAD or set GENCAD_FREECADCMD")
    with tempfile.TemporaryDirectory(prefix="gencad-unbolt-") as tmp:
        cfg = {"fcstd": path, "out": tmp, "objects": list(objects or [])}
        script = os.path.join(tmp, "mesh.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MESH_SCRIPT % {"cfg": repr(json.dumps(cfg)),
                                   "sentinel": MESH_SENTINEL})
        try:
            proc = subprocess.run([cmd, script], capture_output=True,
                                  text=True, errors="replace",
                                  timeout=timeout_s)
        except subprocess.TimeoutExpired:
            raise UnboltProjectError(
                "freecadcmd meshing timed out after %ds" % timeout_s)
        except OSError as e:
            raise UnboltProjectError("cannot run freecadcmd %s: %s" % (cmd, e))
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        done = [line for line in out.splitlines()
                if line.startswith(MESH_SENTINEL)]
        if proc.returncode != 0 or ep.FREECAD_EXCEPTION in out or not done:
            raise UnboltProjectError("FreeCAD meshing of %s failed (exit %d)\n%s"
                                     % (path, proc.returncode, ep._tail(out)))
        info = json.loads(done[-1][len(MESH_SENTINEL):])
        meshes = []
        for i, label in enumerate(info["labels"]):
            data = array.array("f")
            with open(os.path.join(tmp, "%d.f32" % i), "rb") as f:
                data.frombytes(f.read())
            if sys.byteorder == "big":
                data.byteswap()
            meshes.append((label, data))
    return meshes, [{"label": c[0], "inside": c[1]} for c in info["consumed"]]


def bounds(tris):
    return [(min(tris[k::3]), max(tris[k::3])) for k in range(3)]


def plan_explode(boxes, axis="z"):
    """Distance (mm) each part moves along +axis so that stacked parts clear
    each other. Parts are taken in the order they start along the axis; one
    moves only past the earlier parts whose footprint it overlaps, so four
    screws side by side travel together."""
    k = AXES.index(axis)
    across = [i for i in range(3) if i != k]
    gap = GAP * max(max(b[i][1] for b in boxes) - min(b[i][0] for b in boxes)
                    for i in range(3))
    moves = [0.0] * len(boxes)
    placed = []
    for n in sorted(range(len(boxes)), key=lambda n: boxes[n][k]):
        for j in placed:
            if all(boxes[n][i][0] < boxes[j][i][1]
                   and boxes[j][i][0] < boxes[n][i][1] for i in across):
                # never less than the part under it, which would otherwise
                # pass through this one on the way out
                moves[n] = max(moves[n], moves[j], boxes[j][k][1] + moves[j]
                               + gap - boxes[n][k][0])
        placed.append(n)
    return moves


# CAD axes -> viewer axes (X right, Y up, Z toward the viewer), as (source
# index, sign) per viewer axis. Unbolt's exploded camera and its labels, which
# run straight up or down from a part, expect parts to separate along viewer Z,
# so the separation axis always lands there. Each map is a pure rotation.
VIEW_AXES = {"z": ((0, 1), (1, 1), (2, 1)),
             "x": ((1, 1), (2, 1), (0, 1)),
             "y": ((0, -1), (2, 1), (1, 1))}


def to_viewer(v, axis="z"):
    """One CAD vector in mm -> viewer metres."""
    return [sign * v[i] / 1000.0 for i, sign in VIEW_AXES[axis]]


def check_parts(parts):
    """Validate the per-label overrides before FreeCAD runs."""
    if not isinstance(parts, dict):
        raise UnboltProjectError("parts must be an object keyed by part label")
    for label, spec in parts.items():
        if not isinstance(spec, dict) or set(spec) - set(PART_KEYS):
            raise UnboltProjectError("parts[%r] may only set %s"
                                     % (label, ", ".join(PART_KEYS)))
        if "color" in spec and not (
                isinstance(spec["color"], str)
                and re.fullmatch(r"#[0-9a-fA-F]{6}", spec["color"])):
            raise UnboltProjectError("parts[%r].color must be #rrggbb" % label)
        if "role" in spec and not isinstance(spec["role"], str):
            raise UnboltProjectError("parts[%r].role must be a string" % label)
        if "explode" in spec:
            v = spec["explode"]
            if not (isinstance(v, (list, tuple)) and len(v) == 3 and all(
                    isinstance(x, (int, float)) and not isinstance(x, bool)
                    and math.isfinite(x) for x in v)):
                raise UnboltProjectError(
                    "parts[%r].explode must be [x, y, z] in mm" % label)


def build_glb(meshes, title, source, axis="z", parts=None):
    """(GLB bytes, [{"label", "part_id", "explode"}]) for the viewer."""
    parts = parts or {}
    labels = [label for label, _ in meshes]
    unknown = [p for p in parts if p not in labels]
    if unknown:
        raise UnboltProjectError("parts names no exported part: %s (have: %s)"
                                 % (", ".join(unknown), ", ".join(labels)))
    if len(meshes) > MAX_PARTS:
        raise UnboltProjectError(
            "%d parts; Unbolt shows at most %d, so pass objects to choose"
            % (len(meshes), MAX_PARTS))
    moves = plan_explode([bounds(t) for _, t in meshes], axis)
    vectors = []
    for label, move in zip(labels, moves):
        auto = [move if a == axis else 0.0 for a in AXES]
        vectors.append(list(parts.get(label, {}).get("explode", auto)))
    # the part that travels furthest is outermost, so it leaves first
    lengths = [math.hypot(*v) for v in vectors]
    levels = sorted(set(round(d, 3) for d in lengths), reverse=True)

    doc = {"asset": {"version": "2.0", "generator": "gencad"}, "scene": 0,
           "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
           "materials": [], "accessors": [], "bufferViews": []}
    data = bytearray()
    ids, report = set(), []
    for n, (label, tris) in enumerate(meshes):
        spec = parts.get(label, {})
        base = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "part"
        pid, i = base, 1
        while pid in ids:
            i += 1
            pid = "%s-%d" % (base, i)
        ids.add(pid)
        level = levels.index(round(lengths[n], 3))
        color = spec.get("color", PALETTE[n % len(PALETTE)])
        rgb = bytes.fromhex(color[1:])
        # to_viewer, applied to the whole array at once
        xyz = array.array("f", bytes(4 * len(tris)))
        for k, (i, sign) in enumerate(VIEW_AXES[axis]):
            xyz[k::3] = array.array("f", [sign * v / 1000.0
                                          for v in tris[i::3]])
        box = bounds(xyz)
        if sys.byteorder == "big":
            xyz.byteswap()
        raw = xyz.tobytes()
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(data),
                                   "byteLength": len(raw), "target": 34962})
        data += raw
        doc["accessors"].append({
            "bufferView": n, "componentType": 5126, "count": len(xyz) // 3,
            "type": "VEC3", "min": [b[0] for b in box],
            "max": [b[1] for b in box]})
        doc["materials"].append({"pbrMetallicRoughness": {
            "baseColorFactor": [(c / 255.0) ** 2.2 for c in rgb] + [1],
            "metallicFactor": 0.12, "roughnessFactor": 0.52}})
        doc["meshes"].append({"primitives": [
            {"attributes": {"POSITION": n}, "material": n}]})
        doc["scenes"][0]["nodes"].append(len(doc["nodes"]))
        doc["nodes"].append({
            "name": pid, "children": [len(doc["nodes"]) + 1],
            "extras": {
                "partId": pid, "label": label, "device": title,
                "role": spec.get("role", "Part"), "displayOrder": n,
                "geometryEvidence": "CAD model",
                "geometryNote": "Meshed from %s" % os.path.basename(source),
                "stage": min(level, LAST_STAGE) if len(levels) <= LAST_STAGE + 1
                else level * LAST_STAGE // (len(levels) - 1),
                "explode": to_viewer(vectors[n], axis)}})
        doc["nodes"].append({"name": label, "mesh": n})
        report.append({"label": label, "part_id": pid, "explode": vectors[n]})
    doc["buffers"] = [{"byteLength": len(data)}]
    meta = json.dumps(doc, ensure_ascii=False, allow_nan=False).encode("utf-8")
    meta += b" " * (-len(meta) % 4)
    glb = (struct.pack("<4s4I", b"glTF", 2, 28 + len(meta) + len(data),
                       len(meta), 0x4E4F534A) + meta
           + struct.pack("<I4s", len(data), b"BIN\0") + bytes(data))
    return glb, report


def make_viewer(out_dir, fcstd_path=None, step_path=None, objects=None,
                name=None, axis="z", parts=None, overwrite=False,
                unbolt_root=None, freecadcmd=None):
    """Write an Unbolt viewer of one FreeCAD document or STEP file to
    `out_dir`. Returns a dict with out_dir, model, title, parts,
    consumed_objects and serve. Raises UnboltProjectError."""
    if bool(fcstd_path) == bool(step_path):
        raise UnboltProjectError(
            "give exactly one input: fcstd_path or step_path")
    source = os.path.abspath(fcstd_path or step_path)
    exts = (".fcstd",) if fcstd_path else ep.STEP_EXTS
    if not source.lower().endswith(exts):
        raise UnboltProjectError("not a %s file: %s" % ("/".join(exts), source))
    if not os.path.isfile(source):
        raise UnboltProjectError("no such file: %s" % source)
    if axis not in AXES:
        raise UnboltProjectError("axis must be one of %s, got %r"
                                 % (", ".join(AXES), axis))
    parts = {} if parts is None else parts
    check_parts(parts)
    root = resolve_unbolt_root(unbolt_root)
    with open(os.path.join(root, "index.html"), encoding="utf-8") as f:
        html = f.read()
    if MAIN_TAG not in html:
        raise UnboltProjectError("%s/index.html has no %s: this Unbolt version "
                                 "is not supported" % (root, MAIN_TAG))
    out_dir = os.path.abspath(out_dir)
    if os.path.exists(out_dir):
        if not os.path.isdir(out_dir):
            raise UnboltProjectError("out_dir is not a directory: %s" % out_dir)
        if os.listdir(out_dir):
            if not os.path.isfile(os.path.join(out_dir, MODEL_FILE)):
                raise UnboltProjectError("%s is not empty and not an Unbolt "
                                         "viewer; choose a new folder" % out_dir)
            if not overwrite:
                raise UnboltProjectError("%s already holds a viewer; pass "
                                         "overwrite to replace it" % out_dir)

    # everything that can fail on the input happens before out_dir is touched
    title = name or ep._title_from_stem(source)
    meshes, consumed = mesh_source(source, objects, freecadcmd)
    glb, report = build_glb(meshes, title, source, axis, parts)

    os.makedirs(os.path.join(out_dir, "assets", "models"), exist_ok=True)
    for d in VIEWER_DIRS:
        shutil.copytree(os.path.join(root, d), os.path.join(out_dir, d),
                        dirs_exist_ok=True)
    for f in VIEWER_FILES:
        ep._copy_file(os.path.join(root, f), os.path.join(out_dir, f))
    ep._write_text(os.path.join(out_dir, "index.html"),
                   html.replace(MAIN_TAG, "<main data-custom>"))
    model = os.path.join(out_dir, MODEL_FILE)
    ep._replace_file(model, lambda f: f.write(glb))
    return {"out_dir": out_dir, "model": model, "title": title,
            "parts": report, "consumed_objects": consumed,
            "serve": "python3 -m http.server 8000 --bind 127.0.0.1 "
                     "--directory %s" % ep.shlex.quote(out_dir)}


def summarize(result):
    lines = ["Unbolt viewer: %s" % result["out_dir"],
             "%d parts: %s" % (len(result["parts"]), ", ".join(
                 p["label"] for p in result["parts"])),
             "serve it with: %s" % result["serve"],
             "then open http://127.0.0.1:8000/?lang=en"]
    if result["consumed_objects"]:
        lines.append("left out because another visible solid holds them (pass "
                     "objects to choose): %s" % "; ".join(
                         "%s (inside %s)" % (c["label"], ", ".join(c["inside"]))
                         for c in result["consumed_objects"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Turn a FreeCAD document or STEP file into an Unbolt "
                    "exploded-view viewer.")
    ap.add_argument("out_dir", help="viewer folder to create")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--fcstd", metavar="F", help="FreeCAD document")
    src.add_argument("--step", metavar="F", help="STEP file")
    ap.add_argument("--object", action="append", metavar="NAME",
                    help="show only this object, by name or label (repeatable)")
    ap.add_argument("--name", help="title (default: input stem)")
    ap.add_argument("--axis", choices=AXES, default="z",
                    help="CAD axis the parts separate along (default z)")
    ap.add_argument("--parts", metavar="JSON",
                    help="file of per-part overrides: {label: {color, role, "
                         "explode}}, explode in CAD mm")
    ap.add_argument("--overwrite", action="store_true",
                    help="replace the viewer already in out_dir")
    a = ap.parse_args(argv)
    try:
        parts = None
        if a.parts:
            with open(a.parts, encoding="utf-8") as f:
                parts = json.load(f)
        result = make_viewer(a.out_dir, fcstd_path=a.fcstd, step_path=a.step,
                             objects=a.object, name=a.name, axis=a.axis,
                             parts=parts, overwrite=a.overwrite)
    except (UnboltProjectError, OSError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    print(summarize(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
