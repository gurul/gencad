# Setup

Registering the MCP server, and the optional viewers.

1. Install [FreeCAD](https://www.freecad.org) (the app bundles Python with
   numpy + matplotlib — no pip installs needed).
2. Register the server with your agent. For Claude Code, add to `.mcp.json`:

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

If `freecadcmd` isn't at the macOS default path, set `GENCAD_FREECADCMD`.

### CAD Viewer

The vendored text-to-cad release ships its Viewer inside the `cadgen` wheel:
browser previews of STEP/STL/GLB/URDF and friends on port 3245. Install the
cadgen version that matches the vendored tree, turn telemetry off (cadgen 0.5+
sends usage stats by default), then launch:

```bash
uv venv --python 3.12 .venv-viewer
uv pip install --python .venv-viewer/bin/python "cadgen==$(cat text-to-cad/VERSION)"
.venv-viewer/bin/cadgen telemetry off
.venv-viewer/bin/cadgen viewer --host 127.0.0.1    # cadgen viewer stop to quit
```

Then open a model by absolute path, e.g.
`http://127.0.0.1:3245/?file=/Users/you/gencad/models/part.step`.
`CADGEN_TELEMETRY=0` or `DO_NOT_TRACK=1` also turns telemetry off for a single
process.

### chili3d

For a zero-install human inspection stop, open the exported `.step` in the
hosted app at [chili3d.com](https://chili3d.com) (New Document → Import). The
pinned `chili3d/` submodule, the local build and an agent-driven import recipe
are in [docs/chili3d.md](chili3d.md).

### pcb / Zener — the electrical side

[diodeinc/pcb](https://github.com/diodeinc/pcb) (MIT) scripts the circuit
board the way gencad scripts the enclosure: Zener schematics are code that
`pcb build` validates headlessly and `pcb layout` turns into KiCad files. It
is an installed CLI with its own toolchain manager, not a submodule. Install,
quick start and command reference: [docs/pcb.md](pcb.md).
