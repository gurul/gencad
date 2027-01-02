# Exploded views with Unbolt

[Unbolt](https://github.com/JosssphZhou/unbolt) (MIT) is an agent skill with a
browser viewer. The viewer takes an assembly apart with a slider and turns the
current view into labelled line art you can save as SVG or PNG. gencad uses it
in two ways:

- **On your own CAD.** The `unbolt_project` tool turns a `.FCStd` or STEP file
  into a viewer folder, with no research or remodelling.
- **On someone else's device.** The skill itself has an agent look up a
  product's open hardware files and rebuild it as an exploded model.

![models/storeybox.FCStd as an Unbolt line drawing](assets/unbolt-storeybox.png)

## Setup

```bash
git submodule update --init unbolt
```

The viewer needs a WebGL 2 browser and loads nothing from the network. The
bridge needs FreeCAD, found the same way as for the other gencad tools.

## The bridge: `unbolt_project`

It is an MCP tool on gencad's server and a command:

```bash
python3 tools/unbolt_project.py ~/views/storeybox --fcstd models/storeybox.FCStd \
    --object Enclosure --object InkBand --object Cap --object Dome \
    --object Halo --object Button --object Coin --object Driver
python3 -m http.server 8000 --bind 127.0.0.1 --directory ~/views/storeybox
```

Then open <http://127.0.0.1:8000/?lang=en>. Opening `index.html` as a file does
not work, because the viewer is made of JavaScript modules.

| MCP property | CLI | Meaning |
|---|---|---|
| `out_dir` | `OUT_DIR` | Viewer folder to create. Required. |
| `fcstd_path` or `step_path` | `--fcstd`, `--step` | The model. Give exactly one. |
| `objects` | `--object` (repeatable) | Show only these objects, by name or label. |
| `name` | `--name` | Title. Default: the file name. |
| `axis` | `--axis` | CAD axis the parts separate along: `x`, `y` or `z` (default). |
| `parts` | `--parts FILE.json` | Per-part overrides, below. |
| `overwrite` | `--overwrite` | Replace the viewer in `out_dir`. Other files there are kept. |

Without `objects`, the selection is the one
[`enclose_project`](enclose.md#the-bridge-enclose_project) makes: every visible
solid that no other visible solid is built from.

**How parts separate.** Parts are taken in the order they start along the axis.
Each moves just far enough to clear the earlier parts it overlaps, and never
less than they do, so a lid stays ahead of the board under it. Parts side by
side, such as four screws, move together. The model is turned so that the axis
points at the viewer, which is the layout Unbolt's camera and labels expect.

**Overrides** are keyed by part label. `explode` is the travel in CAD
millimetres and replaces the computed one:

```json
{
  "Dome": {"color": "#222831", "role": "Watch glass"},
  "Button": {"explode": [60, 0, 0]}
}
```

## The skill, for other devices

To let Claude Code use the skill in any project, link the submodule into your
skills folder:

```bash
ln -s "$(pwd)/unbolt" ~/.claude/skills/unbolt
```

Then ask for a device by name, link or photo. The full workflow is in
[the skill itself](https://github.com/JosssphZhou/unbolt/blob/main/SKILL.md).

## Limits

- FreeCAD colours are not carried over, since `freecadcmd` has no view objects.
  Parts get a default palette; set `color` to change one.
- The Info panel always says "Internal layout is approximate". That line is
  fixed in Unbolt's viewer and is about its researched models. Here the parts
  are meshes of your actual solids.
- Unbolt labels at most six parts, the largest on screen, and drops a label
  that has no free space. It shows at most 255 parts.
- A STEP file without part names gives parts with generic labels. Prefer the
  `.FCStd` in that case.
- A fused copy of the whole model, like `Assembly` in `models/storeybox.FCStd`,
  counts as a part. Leave it out with `objects`, as above.

## Submodule, not vendored

`unbolt/` is pinned at commit `bedc1c9` (v0.3.1) and used without patches. The
viewer files are copied into your folder when the tool runs, with Unbolt's
`LICENSE` and `NOTICE.md`; keep those if you publish the folder. To move the pin:

```bash
git -C unbolt fetch origin && git -C unbolt checkout origin/main
git add unbolt && git commit -m "Bump unbolt pin"
```
