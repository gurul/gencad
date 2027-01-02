<p align="center">
  <img src="docs/assets/hero.png" alt="gencad: parametric CAD from a prompt" width="100%">
</p>

<h1 align="center">gencad</h1>

<p align="center">
  <b>Parametric CAD from a prompt.</b><br>
  Headless FreeCAD wired to a coding agent, so it can see what it modeled and fix it.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Shell-4EAA25?style=flat-square&logo=gnubash&logoColor=white" alt="Shell">
  <img src="https://img.shields.io/badge/MCP%20server-000000?style=flat-square&logo=modelcontextprotocol&logoColor=white" alt="MCP server">
  <img src="https://img.shields.io/badge/FreeCAD-CB333B?style=flat-square&logo=freecad&logoColor=white" alt="FreeCAD">
  <img src="https://img.shields.io/badge/KiCad-314CB0?style=flat-square&logo=kicad&logoColor=white" alt="KiCad">
  <img src="https://img.shields.io/badge/Matplotlib-11557C?style=flat-square" alt="Matplotlib">
  <br>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2EA44F?style=flat-square" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="#getting-started">Getting started</a> ·
  <a href="docs/prompting.md">Prompting guide</a> ·
  <a href="docs/components.md">What is inside</a>
</p>

## Overview

An LLM can write solid FreeCAD Python, but generated CAD only converges when the loop is closed: build the
part, render it, look at the render, fix the script, repeat. gencad packages that loop as an MCP server
that any coding agent can use.

```mermaid
flowchart LR
    A[Coding agent] -->|MCP| B[gencad server]
    B --> C[FreeCAD, headless]
    C -->|cross-section PNG| A
    C --> D[.FCStd / .step]
```

## Features

- **Build:** `freecad_run` runs a parametric script in headless FreeCAD.
- **See:** `freecad_render_section` slices any solid and renders material against void, so hole patterns and
  wall thicknesses can be checked before anything is printed.
- **Hand off:** `enclose_project` turns a STEP or FreeCAD file into an [Enclose](docs/enclose.md) project.
- **Take apart:** `unbolt_project` turns the same files into an interactive
  [exploded view](docs/unbolt.md) with labelled line drawings.
- **Circuit boards too.** [`pcbtools/`](pcbtools/README.md) routes KiCad boards without the GUI, and checks
  them against KiCad's design rules until there are no errors and no unconnected nets.
- **Scans to CAD.** [`scan2cad/`](scan2cad/README.md) turns a phone scan into a described, editable draft.
- **No pip installs for the server.** It uses the Python standard library over stdio.

## Tech stack

| Area | Built with |
|---|---|
| MCP server | Python standard library, stdio transport |
| Modeling | FreeCAD (`freecadcmd`), build123d in `scan2cad` |
| Rendering | NumPy, Matplotlib |
| Circuit boards | KiCad, `kicad-cli`, a multi-layer A* router |
| Agent skills | Vendored [text-to-cad](https://github.com/earthtojake/text-to-cad) |

## Getting started

1. Install [FreeCAD](https://www.freecad.org). It bundles Python, NumPy and Matplotlib.
2. Clone the repository:

   ```bash
   git clone https://github.com/gurul/gencad.git
   ```

3. Register the server with your agent. For Claude Code, add to `.mcp.json`:

   ```json
   {
     "mcpServers": {
       "gencad": {
         "command": "python3",
         "args": ["/path/to/gencad/server/gencad_mcp.py"]
       }
     }
   }
   ```

If `freecadcmd` is not at the macOS default path, set `GENCAD_FREECADCMD`. The optional viewers are in
[docs/setup.md](docs/setup.md). How to describe a part so the loop converges is in
[docs/prompting.md](docs/prompting.md).

## Built with this loop: the claude-pet case

The case for [claude-pet](https://github.com/gurul/claude-pet), an ESP32-S3 desk buddy, was written and
iterated this way. The scripts are in that repository's
[`case/`](https://github.com/gurul/claude-pet/tree/main/case) folder.

![claude-pet shell render](https://raw.githubusercontent.com/gurul/claude-pet/main/docs/assets/shell-render.png)

The loop carried real fit details: bosses set 0.3 mm short of the board for preload, blind bores for M3
heat-set inserts, screws guided through the board's holes, and a 1.2 mm gauge plate that tests the hole
grid against the real board before a full print.

## Project structure

| Path | What it is |
|---|---|
| `server/` | The MCP server |
| `tools/` | Section and isometric renderers, and the Enclose and Unbolt bridges |
| `pcbtools/` | Headless KiCad layout automation |
| `scan2cad/` | Mesh scan to editable CAD draft |
| `models/` | Example parts. Run a `build_*.py` to generate its files |
| `text-to-cad/` | Vendored agent skills ([how it is synced](docs/vendoring.md)) |
| `chili3d/`, `geofield-bracket/`, `enclose/`, `unbolt/` | Git submodules of other projects |

## Documentation

[Components](docs/components.md) · [Setup](docs/setup.md) · [Prompting](docs/prompting.md) ·
[PCB and Zener](docs/pcb.md) · [chili3d](docs/chili3d.md) · [geofield-bracket](docs/geofield-bracket.md) ·
[Enclose](docs/enclose.md) · [Unbolt](docs/unbolt.md) · [Vendoring](docs/vendoring.md)

## Credits and license

gencad is [MIT](LICENSE). It builds on [text-to-cad](https://github.com/earthtojake/text-to-cad) (MIT,
vendored) and links [Unbolt](https://github.com/JosssphZhou/unbolt) (MIT)
as a submodule. Three other submodules are under AGPL-3.0:
[chili3d](https://github.com/xiangechen/chili3d),
[geofield-bracket](https://github.com/connorkapoor/geofield-bracket) and
[Enclose](https://github.com/enclosedev/enclose).
