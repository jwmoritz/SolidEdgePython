# pysolidedge

A Pythonic wrapper around the Siemens Solid Edge COM API (via pywin32).
It handles connecting to Solid Edge, documents, sketches and features, file properties,
variables, assemblies and drawings. The raw COM object is always one `.com` away.

Tested against Solid Edge 2025 with Python 3.13 on Windows 10.

## Install

From the built wheel (or share the `.whl` file with others):

```powershell
pip install dist\pysolidedge-0.1.0-py3-none-any.whl
```

For development (editable install with test and build tools):

```powershell
pip install -e ".[dev]"
```

Requires Windows, an installed and licensed Solid Edge, and `pywin32` (installed automatically).

To rebuild the wheel and source archive into `dist\`:

```powershell
python -m build
```

## Command line

Installing adds a `pysolidedge` command (also available as `python -m pysolidedge`):

```powershell
pysolidedge info                                  # library version, running Solid Edge and its open documents
pysolidedge export C:\models -f stp -o C:\step    # convert every .par/.psm/.asm/.dft in a folder
pysolidedge props bracket.par                     # file properties as JSON
```

`export` and `props` run in a separate hidden Solid Edge, so your open session is not touched.

## Quick start

```python
from pysolidedge import SolidEdge, Plane, Side, TopologyQuery
from pysolidedge.part import is_parallel_to_z
from pysolidedge.units import mm

with SolidEdge.connect() as se:          # attach to a running Solid Edge, or start one
    part = se.new_part()

    with part.sketch(Plane.TOP) as sk:   # the profile is validated when the block exits
        sk.rectangle((0, 0), (mm(100), mm(50)))
    part.extrude(sk, mm(20))

    with part.sketch(Plane.TOP) as hole:
        hole.circle((mm(50), mm(25)), mm(10))
    part.cut(hole)                       # no distance = through all, both directions

    corners = [e for e in part.edges(TopologyQuery.STRAIGHT) if is_parallel_to_z(e)]
    part.round(corners, mm(3))

    print(part.physical_properties(density=7850).mass, "kg")
    part.properties.custom["Customer"] = "ACME"
    part.save_as("block.par")
    part.export("block.stp")             # format from the extension: stp, igs, x_t, stl, ...
```

See [examples/bracket.py](examples/bracket.py) (part, assembly and drawing to PDF) and
[examples/batch_export.py](examples/batch_export.py) (convert a folder of models to STEP).

## Conventions

| | |
|---|---|
| Lengths | **meters**, as Solid Edge stores them. Use `units.mm()`, `units.inch()` to convert. |
| Angles | **degrees** in this library's API (Solid Edge itself uses radians). |
| Reference planes | `Plane.TOP` (XY), `Plane.RIGHT` (YZ), `Plane.FRONT` (XZ). |
| Direction | `Side.RIGHT` follows the sketch plane normal, `Side.LEFT` goes against it, `Side.SYMMETRIC` goes both ways. |
| Errors | Every COM failure is raised as `SolidEdgeError` (with `.hresult`). A feature that Solid Edge marks as failed raises `FeatureError` and is removed. |

## What's covered

| Module | Main API |
|---|---|
| `SolidEdge` | `connect()`, `attach()`, `launch()`, `new_part/sheet_metal/assembly/draft()`, `open()`, `documents`, `active_document`, `batch()`, `quit()` |
| `Document` (all types) | `save()`, `save_as()`, `export()`, `close()`, `properties`, `variables`, `dirty`, `full_name` |
| `PartDocument` | `sketch()`, `extrude()`, `cut()`, `revolve()`, `revolve_cut()`, `round()`, `chamfer()`, `offset_plane()`, `edges()`, `faces()`, `bounding_box()`, `physical_properties()`, `feature_names()` |
| `Sketch` | `line`, `circle`, `arc`, `rectangle`, `centered_rectangle`, `polyline`, `polygon`, `slot`, `axis_of_revolution`, `connect` |
| `AssemblyDocument` | `add(path, origin, angles)`, `occurrences`, `occurrence(name)`, `bill_of_materials()`; `Occurrence.transform`, `move_to()`, `visible`, `delete()` |
| `DraftDocument` | `add_view(model, orientation, scale, position)`, `sheets`, `add_sheet()`, `update_views()`, `save_pdf()` |
| `Properties` / `Variables` | dict-style access: `doc.properties.custom["Rev"] = "B"`, `doc.variables["Length"] = mm(50)` or `"Width * 2"` |

Anything else in the Solid Edge API is reachable via the raw object:

```python
part.com.Models.Item(1).Holes          # explicit
part.RefPlanes.Count                   # attributes the wrapper doesn't define fall through to .com
```

## Standard parts

Metric ISO screws, nuts, washers and pins, M2–M24 coarse thread:

```python
with SolidEdge.connect() as se:
    asm = se.open("C:/proj/frame.asm")
    std = se.standard_parts(project=asm)          # parts cached in C:/proj/stdparts/
    std.place(asm, "ISO4762 M8x30")               # socket head cap screw
    std.place(asm, "ISO4032 M8", origin=(0, 0, -0.03))
    path = std.get("ISO7089 M8")                  # just the .par path
```

| Standard | Part | Spec example |
|---|---|---|
| ISO 4762 | Socket head cap screw | `ISO4762 M8x30` |
| ISO 4017 | Hex head screw (fully threaded) | `ISO4017 M8x30` |
| ISO 4026 | Set screw, flat point | `ISO4026 M8x12` |
| ISO 4032 | Hex nut | `ISO4032 M8` |
| ISO 7089 | Plain washer | `ISO7089 M8` |
| ISO 8734 | Dowel pin | `ISO8734 6x20` |
| ISO 1234 | Split pin (simplified) | `ISO1234 3.2x20` |

Sizes and lengths are in millimeters in spec strings. pysolidedge first asks the Siemens Standard
Parts library. Library lookup isn't implemented yet, so today every part is modeled by pysolidedge,
with a true helical thread, and saved once per project. Pass `source="builtin"` or
`source="library"` to choose explicitly, and `rebuild=True` to rebuild a cached part.

## Things worth knowing

* **Ordered mode.** `new_part()` switches the document to ordered modeling, because the
  feature methods create ordered features. Pass `modeling_mode=None` to keep the template's mode.
* **Loop direction matters.** Solid Edge treats a clockwise loop as "keep the inside", so a cut
  through it removes everything else. The sketch helpers always draw loops counter-clockwise. If you
  build a loop yourself from `line()`/`arc()`, draw it counter-clockwise too.
* **Your own session.** `connect()` attaches to the Solid Edge you have open, and the `with` block
  leaves it running. `launch()` starts a separate process, which the `with` block quits. Use
  `launch(visible=False)` for unattended batch jobs. Calling `quit()` on an attached session closes
  your open documents without saving.
* **Speed.** Wrap bulk work in `with se.batch():` to delay recompute, freeze screen updates and
  suppress dialogs. Settings are restored afterwards.
* **Busy server.** Calls that Solid Edge rejects while it is busy (`RPC_E_CALL_REJECTED`) are
  retried for up to 30 seconds.
* **Threads.** From a worker thread, wrap the work in `with pysolidedge.com_thread():`.

## Tests

```powershell
python -m pytest
```

Unit tests use fake COM objects and need no Solid Edge. The integration tests start a hidden Solid
Edge, build real geometry, check volumes and bounding boxes, and export STEP and PDF files:

```powershell
$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_live.py
```
