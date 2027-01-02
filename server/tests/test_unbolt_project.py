"""tools/unbolt_project.py: FreeCAD / STEP -> Unbolt exploded-view viewer.

No FreeCAD or Unbolt checkout needed: a fake freecadcmd writes box meshes in
the generated script's output format, and `fake_unbolt` stands in for the
submodule.

Run: uvx --with pytest pytest server/tests -q
"""
import json
import os
import stat
import struct
import sys
import textwrap

import pytest

from test_mcp import call, serve

REPO = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))
import unbolt_project as up  # noqa: E402

# label -> (min corner, max corner) in CAD mm
BOXES = {"Base": ((0, 0, 0), (40, 30, 10)),
         "Board": ((5, 5, 2), (35, 25, 4)),
         "Lid": ((0, 0, 10), (40, 30, 13))}

FAKE_FREECADCMD = textwrap.dedent('''\
    #!{python}
    import array, json, os, re, sys
    if os.environ.get("FAKE_FC_MODE") == "raise":
        print("Exception while processing file: x [no object named 'Nope']")
        sys.exit(0)
    src = open(sys.argv[1]).read()
    cfg = json.loads(eval(re.search(r"CFG = json.loads\\((.*)\\)", src).group(1)))
    compile(src, "mesh.py", "exec")
    boxes = json.loads({boxes!r})
    labels = cfg["objects"] or list(boxes)
    for i, label in enumerate(labels):
        (a, b, c), (d, e, f) = boxes[label]
        # two triangles that span the box are enough to carry its bounds
        pts = [(a, b, c), (d, b, c), (d, e, f), (a, b, c), (d, e, f), (a, e, f)]
        data = array.array("f", [v for p in pts for v in p])
        with open(os.path.join(cfg["out"], "%d.f32" % i), "wb") as out:
            out.write(data.tobytes())
    print("gencad-unbolt-mesh-ok: " + json.dumps(
        {{"labels": labels, "consumed": [["Tool", ["Base"]]]}}))
''')


@pytest.fixture
def fake_fc(tmp_path, monkeypatch):
    fake = tmp_path / "freecadcmd"
    fake.write_text(FAKE_FREECADCMD.format(python=sys.executable,
                                           boxes=json.dumps(BOXES)))
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.delenv("FAKE_FC_MODE", raising=False)
    return str(fake)


@pytest.fixture
def fake_unbolt(tmp_path):
    root = tmp_path / "fake-unbolt"
    for rel in up.VIEWER_FILES + ("live/a.js", "vendor/three/b.js"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("stub " + rel)
    (root / "index.html").write_text("<body><main></main></body>")
    return root


@pytest.fixture
def fcstd(tmp_path):
    p = tmp_path / "sensor_case.FCStd"
    p.write_bytes(b"PK fake")
    return str(p)


@pytest.fixture
def make(tmp_path, fake_fc, fake_unbolt, fcstd):
    def run(**kw):
        kw.setdefault("fcstd_path", fcstd)
        return up.make_viewer(str(tmp_path / "view"), freecadcmd=fake_fc,
                              unbolt_root=str(fake_unbolt), **kw)
    return run


def read_glb(path):
    raw = open(path, "rb").read()
    magic, version, total, size, kind = struct.unpack_from("<4s4I", raw)
    assert (magic, version, total, kind) == (b"glTF", 2, len(raw), 0x4E4F534A)
    doc = json.loads(raw[20:20 + size])
    blen, btag = struct.unpack_from("<I4s", raw, 20 + size)
    assert btag == b"BIN\0" and blen == doc["buffers"][0]["byteLength"]
    assert len(raw) == 28 + size + blen
    return doc


# --- explode plan ------------------------------------------------------------

def test_stacked_parts_clear_each_other_and_neighbours_travel_together():
    boxes = [[(0, 40), (0, 30), (0, 10)],     # base
             [(5, 35), (5, 25), (2, 4)],      # board inside it
             [(1, 3), (1, 3), (9, 20)],       # two screws, side by side
             [(37, 39), (1, 3), (9, 20)]]
    moves = up.plan_explode(boxes, "z")
    assert moves[0] == 0
    assert 2 + moves[1] > 10
    assert moves[2] == moves[3] > 0


def test_lid_never_travels_less_than_the_board_under_it():
    # far less would be enough to clear the board's final place, but the
    # board would pass through the lid to get there
    boxes = [[(0, 40), (0, 30), (0, 30)], [(5, 35), (5, 25), (2, 4)],
             [(0, 40), (0, 30), (30, 33)]]
    _, board, lid = up.plan_explode(boxes, "z")
    assert lid >= board


def test_parts_that_do_not_overlap_stay_put():
    boxes = [[(0, 10), (0, 10), (0, 5)], [(20, 30), (0, 10), (0, 5)]]
    assert up.plan_explode(boxes, "z") == [0, 0]
    assert up.plan_explode(boxes, "x")[1] == 0  # already clear along x


@pytest.mark.parametrize("axis", up.AXES)
def test_view_axes_are_rotations_with_the_axis_toward_the_viewer(axis):
    rows = [[sign if k == i else 0 for k in range(3)]
            for i, sign in up.VIEW_AXES[axis]]
    (a, b, c), (d, e, f), (g, h, i) = rows
    assert a*(e*i - f*h) - b*(d*i - f*g) + c*(d*h - e*g) == 1
    unit = [1000 if a == axis else 0 for a in up.AXES]
    assert up.to_viewer(unit, axis) == [0, 0, 1]


# --- viewer folder -------------------------------------------------------------

def test_viewer_folder_and_model(tmp_path, make):
    res = make(parts={"Lid": {"color": "#ffffff", "role": "Cover"}})
    out = tmp_path / "view"
    assert "<main data-custom>" in (out / "index.html").read_text()
    for rel in ("viewer.js", "LICENSE", "NOTICE.md", "assets/models/LICENSE",
                "live/a.js", "vendor/three/b.js"):
        assert (out / rel).is_file(), rel
    assert res["title"] == "Sensor Case"
    assert res["consumed_objects"] == [{"label": "Tool", "inside": ["Base"]}]

    doc = read_glb(res["model"])
    groups = [doc["nodes"][i] for i in doc["scenes"][0]["nodes"]]
    extras = {g["extras"]["label"]: g["extras"] for g in groups}
    assert list(extras) == ["Base", "Board", "Lid"]
    assert extras["Lid"]["role"] == "Cover"
    assert doc["materials"][2]["pbrMetallicRoughness"]["baseColorFactor"] == \
        [1, 1, 1, 1]
    # outermost first, along viewer Z, in metres
    assert extras["Lid"]["stage"] == 0 < extras["Base"]["stage"] <= 4
    assert extras["Base"]["explode"] == [0, 0, 0]
    assert extras["Lid"]["explode"][2] >= extras["Board"]["explode"][2] > 0
    base = doc["accessors"][0]
    assert base["min"] == [0, 0, 0]
    assert base["max"] == pytest.approx([.04, .03, .01])


def test_explode_override_is_in_cad_axes(make):
    res = make(parts={"Lid": {"explode": [0, -50, 0]}}, axis="x")
    doc = read_glb(res["model"])
    lid = [n for n in doc["nodes"] if n["name"] == "lid"][0]
    assert lid["extras"]["explode"] == pytest.approx([-.05, 0, 0])


def test_same_slug_labels_get_unique_part_ids():
    tri = up.array.array("f", [0, 0, 0, 1, 0, 0, 0, 1, 1])
    _, report = up.build_glb([("M3 screw", tri), ("M3-Screw", tri)], "T", "a.step")
    assert [p["part_id"] for p in report] == ["m3-screw", "m3-screw-2"]


# --- refusals --------------------------------------------------------------------

def test_overwrite_rules(tmp_path, make):
    out = tmp_path / "view"
    out.mkdir()
    (out / "index.html").write_text("my site")
    for overwrite in (False, True):  # never into someone else's folder
        with pytest.raises(up.UnboltProjectError, match="not an Unbolt viewer"):
            make(overwrite=overwrite)
    assert (out / "index.html").read_text() == "my site"
    (out / "index.html").unlink()
    make()
    (out / "drawing.svg").write_text("keep")
    with pytest.raises(up.UnboltProjectError, match="overwrite"):
        make()
    make(overwrite=True, objects=["Lid"])
    assert (out / "drawing.svg").read_text() == "keep"


def test_freecad_failure_leaves_nothing_behind(tmp_path, make, monkeypatch):
    monkeypatch.setenv("FAKE_FC_MODE", "raise")  # exits 0, like the real one
    with pytest.raises(up.UnboltProjectError, match="Nope"):
        make(objects=["Nope"])
    assert not (tmp_path / "view").exists()


@pytest.mark.parametrize("kw,match", [
    ({"fcstd_path": None}, "exactly one"),
    ({"step_path": "/a.step"}, "exactly one"),
    ({"fcstd_path": "/nope/a.FCStd"}, "no such file"),
    ({"fcstd_path": "/nope/a.stl"}, "not a"),
    ({"axis": "w"}, "axis"),
    ({"parts": []}, "keyed by part label"),
    ({"parts": {"Lid": {"colour": "#fff"}}}, "may only set"),
    ({"parts": {"Lid": {"color": "red"}}}, "#rrggbb"),
    ({"parts": {"Lid": {"explode": [1, 2]}}}, "explode"),
    ({"parts": {"Lod": {}}}, "have: Base, Board, Lid"),
])
def test_bad_input(tmp_path, make, kw, match):
    with pytest.raises(up.UnboltProjectError, match=match):
        make(**kw)
    assert not (tmp_path / "view").exists()


def test_missing_submodule_says_how_to_get_it(tmp_path, make, fcstd):
    with pytest.raises(up.UnboltProjectError, match="submodule update --init"):
        up.make_viewer(str(tmp_path / "v"), fcstd_path=fcstd,
                       unbolt_root=str(tmp_path / "empty"))


# --- MCP -------------------------------------------------------------------------

def test_mcp_tool(tmp_path, fake_fc, fake_unbolt, fcstd):
    env = dict(os.environ, GENCAD_FREECADCMD=fake_fc,
               GENCAD_UNBOLT_ROOT=str(fake_unbolt))
    out = str(tmp_path / "view")
    args = {"out_dir": out, "fcstd_path": fcstd}
    resp, rc, err = serve([
        call(1, "unbolt_project", args),
        call(2, "unbolt_project", args),
        call(3, "unbolt_project", dict(args, out_dir="view")),
        call(4, "unbolt_project", dict(args, overwrite="yes"))], env)
    assert rc == 0, err
    text = resp[1]["result"]["content"][0]["text"]
    assert not resp[1]["result"].get("isError"), text
    assert "3 parts: Base, Board, Lid" in text and "http.server" in text
    for i, word in ((2, "overwrite"), (3, "absolute"), (4, "boolean")):
        assert resp[i]["result"]["isError"] is True
        assert word in resp[i]["result"]["content"][0]["text"]
