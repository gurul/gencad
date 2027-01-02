# What is in gencad

Every tool, submodule and vendored tree in the repository.

## What's here

- **`server/gencad_mcp.py`** — a zero-dependency MCP server (stdlib only,
  stdio transport) exposing four tools:
  - `freecad_run` — execute a parametric build script inside `freecadcmd`
  - `freecad_render_section` — slice any solid in a `.FCStd` with a plane and
    render a filled cross-section PNG (material vs. void by containment
    parity), so hole patterns, wall thicknesses and debossed text can be
    visually verified before anything is printed
  - `enclose_project` — scaffold an [Enclose](enclose.md) project from
    STEP files or a `.FCStd` (and optionally build it)
  - `unbolt_project` — make an interactive [exploded view](unbolt.md) with
    labelled line drawings from a `.FCStd` or STEP file
- **`tools/render_section.py`** — the renderer itself; also usable standalone
  inside `freecadcmd`
- **`tools/render_iso.py`** — shaded isometric renders: tessellates named
  solids from a `.FCStd` and paints them with matplotlib (lambert shading,
  global painter sort, back-face culling). Per-object `translate` offsets make
  exploded views a JSON edit. Driven by `$GENCAD_ISO_ARGS`, same pattern as
  the section renderer.
- **`pcbtools/`** — headless KiCad layout automation: dump a board to
  JSON, plan routes with a rasterized multi-layer A* gated by an
  independent clearance oracle, write only verified copper back, and
  loop against `kicad-cli` DRC until zero errors and zero unconnected.
  Closes the electrical half of the agent loop the way the render tools
  close the mechanical half: [pcbtools/README.md](../pcbtools/README.md)
- **`text-to-cad/`** — vendored from
  [earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad)
  (release 0.7.21, MIT), which gencad builds on as its base: a library of
  agent skills for CAD, CAE and CAM — generation with STEP/STL/3MF export, a
  local CAD Viewer, DXF drawings, robot descriptions, G-code slicing, part
  sourcing, and more. How the vendoring, upstream sync, and local patches
  work: [docs/vendoring.md](vendoring.md)
- **`scan2cad/`** — the scan side of the loop: a screen-reader-native
  describe-and-draft CLI. A phone-scanned mesh goes in; out come a
  plain-language geometry report, an editable build123d script with named,
  uncertainty-tagged dimensions, and STEP reference surfaces. The scan is the
  draft, the caliper is the truth. Own venv and own README:
  [scan2cad/](../scan2cad/)
- **`chili3d/`** — a git submodule pointing at
  [xiangechen/chili3d](https://github.com/xiangechen/chili3d) (AGPL-3.0): a
  full browser CAD app on TypeScript + a WebAssembly OpenCascade — the same
  kernel FreeCAD uses, so an exported `.step` opens as the *same* B-rep. The
  human's eyes at the end of the loop, where the render tools are the
  agent's. Hosted at [chili3d.com](https://chili3d.com); pinned here for
  offline or version-stable use: [docs/chili3d.md](chili3d.md)
- **`geofield-bracket/`** — a git submodule pointing at
  [connorkapoor/geofield-bracket](https://github.com/connorkapoor/geofield-bracket)
  (AGPL-3.0): give it a box and a load, get a solver-certified shelf bracket —
  an SE(3)-equivariant field model over a single latent encoding geometry,
  physics and manufacturability, with immersed FEA and a live 3D designer. It
  is the generative-design counterpart to gencad's scripted loop. Submodule,
  not vendored — how it is pinned and updated:
  [docs/geofield-bracket.md](geofield-bracket.md)
- **`enclose/`** — a git submodule pointing at
  [enclosedev/enclose](https://github.com/enclosedev/enclose) (AGPL-3.0): an
  Electron app (macOS) where a code-built CAD model — one build123d
  `model.py` per project folder — is inspected part by part in 3D and changed
  by asking Claude Code, which runs in that folder. gencad's bridge,
  `tools/enclose_project.py` (also the MCP tool `enclose_project`), turns a
  `.step` or `.FCStd` into an Enclose project and registers gencad's server
  in it, so Claude inside Enclose keeps the FreeCAD tools:
  [docs/enclose.md](enclose.md)
- **`unbolt/`** — a git submodule pointing at
  [JosssphZhou/unbolt](https://github.com/JosssphZhou/unbolt) (MIT): an agent
  skill and browser viewer for exploded 3D models and annotated SVG drawings.
  gencad's bridge, `tools/unbolt_project.py` (also the MCP tool
  `unbolt_project`), feeds it your own CAD: [docs/unbolt.md](unbolt.md)
- **`models/`** — example parts built with this loop. Each `build_*.py` writes
  its `.FCStd`/`.step` beside itself (outputs are gitignored, so run the
  script to regenerate them); `section_*.png` are sample section renders.
- **`scripts/`** — upkeep for the vendored `text-to-cad/` tree
  (`pull-text-to-cad.sh`, `apply-gencad-patches.sh`); see
  [docs/vendoring.md](vendoring.md); and `enclose.sh` — Enclose setup
  (build123d venv), launching the app, scaffolding projects and checking
  upstream; see [docs/enclose.md](enclose.md)
