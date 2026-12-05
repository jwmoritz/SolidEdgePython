# Standard Parts — Design

Date: 2026-12-05
Status: Approved design, pending implementation plan

## Goal

Give pysolidedge one interface for metric ISO standard parts (screws and bolts,
nuts and washers, pins). Parts come from the Siemens Solid Edge Standard Parts
library when it has them; otherwise pysolidedge builds them, with modeled helical
threads, and caches them in the project folder.

## Decisions

| Topic | Decision |
|---|---|
| Sources | Both: Siemens Standard Parts library and a built-in builder, behind one API |
| Precedence | Library first; built-in fallback. `source="library"` / `"builtin"` forces one |
| Families (v1) | ISO 4762 socket head cap screw, ISO 4017 hex bolt (full thread), ISO 4026 set screw (flat point), ISO 4032 hex nut, ISO 7089 flat washer, ISO 8734 dowel pin, ISO 1234 cotter pin |
| Thread standard | Metric ISO coarse only, preferred sizes M2, M2.5, M3, M4, M5, M6, M8, M10, M12, M16, M20, M24. Dowel pins d 2–20 mm, cotter pins d 1.6–13 mm |
| Built-in geometry detail | Modeled helical thread (ISO 68-1 basic profile) |
| Storage | Per-project cache: `<project>\stdparts\<stem>.par` |
| Architecture | Spec objects + provider protocol + resolver (Approach 1) |

Out of scope for v1: inch/UNC/UNF, fine pitch, bearings, drawing callouts,
hole-feature matching.

## Structure

New subpackage `src/pysolidedge/stdparts/`:

| Module | Job | Depends on |
|---|---|---|
| `tables.py` | ISO dimension tables as plain dicts keyed by standard and size. No COM. | nothing |
| `specs.py` | `FastenerSpec` base and one subclass per standard (`ISO4762`, `ISO4017`, `ISO4026`, `ISO4032`, `ISO7089`, `ISO8734`, `ISO1234`). Validates size and length, exposes dimensions, `stem` (e.g. `ISO4762_M8x30`), `title`, and `parse(text)`. | `tables` |
| `providers.py` | `Provider` protocol; `LibraryProvider`; `BuiltinProvider`; ISO-to-library name map. | `specs`, `application` |
| `builders.py` | One build function per family, modeling the part with `PartDocument`. | `specs`, `part` |
| `__init__.py` | `StandardParts` resolver; re-exports spec classes. | all of the above |

Changes to existing modules:

- `part.py`: new `PartDocument.thread(start, end, pitch, major_diameter, *, internal=False)`
  creating a helical cutout with an ISO 68-1 profile. The thread axis is the
  part's Z axis; `start` and `end` are Z coordinates in meters.
- `constants.py`: `FeatureProperty.START = 29`, `FeatureProperty.END = 30`
  (read from the SE 2025 type library), used as the helix `AxisStart`.
- `application.py`: `SolidEdge.standard_parts(project=...) -> StandardParts`.
- `exceptions.py`: `UnknownStandardError`, `InvalidSizeError`, `StandardPartBuildError`.

## Public API

```python
with SolidEdge.connect() as se:
    asm = se.open("C:/proj/frame.asm")
    std = se.standard_parts(project=asm)          # cache = C:/proj/stdparts/
    occ = std.place(asm, "ISO4762 M8x30")         # resolve, then asm.add(path)
    path = std.get(ISO4032("M8"))                 # .par path only
    path = std.get("ISO4762 M8x30", source="builtin")
    path = std.get("ISO4762 M8x30", rebuild=True)
```

- A spec is given as a string (`"ISO4762 M8x30"`, `"ISO4032 M8"`, `"ISO8734 6x20"`)
  or as an object (`ISO4762("M8", 30)`). Lengths are in **millimeters** in specs
  and spec strings, because that is how the standards name sizes. All geometry
  passed to Solid Edge is converted to meters.
- `project=` accepts an open `Document` (its folder is used) or a folder path. The
  `stdparts\` subfolder is created on first build.
- `source` is one of `"auto"` (default), `"library"`, `"builtin"`.

### Resolution order (`source="auto"`)

1. `LibraryProvider.find(spec)`: an existing library `.par`, returned in place.
2. The cached `stdparts\<stem>.par`, if its builder version is current.
3. `BuiltinProvider.make(spec, folder)`: build, save, return.

## Provider protocol

```python
class Provider(Protocol):
    name: str
    def available(self) -> bool: ...
    def find(self, spec: FastenerSpec) -> Path | None: ...
    def make(self, spec: FastenerSpec, folder: Path) -> Path | None: ...
```

## Built-in builders

Geometry convention: the part axis is model Z. The top face of the part (screw
head top, nut top, pin top) lies on `Plane.TOP` at z = 0 and the part extends
toward -Z. Revolved profiles are drawn on `Plane.FRONT` with sketch x as radius
and sketch y as the axial coordinate; the first live task measures whether
sketch y on `Plane.FRONT` points along +Z or -Z and records it as `AXIAL_SIGN`.

Every builder follows these steps and saves `stdparts\<stem>.par`:

1. **Main body.** Draw a counter-clockwise half profile on `Plane.FRONT` and
   revolve it 360° (head, shank, end chamfers). Hex heads and nuts are an
   extruded `polygon(..., 6)` with a revolved cut for the 30° corner chamfer.
2. **Drive features.** ISO 4762 and ISO 4026 hex sockets are an extruded
   hexagon cut plus a revolved 118° cone at the bottom, sized from the table's
   `s` and `t` columns.
3. **Thread.** `PartDocument.thread()` sweeps an ISO 68-1 basic profile (60°,
   H = 0.866·P, flats at crest and root) along the table's thread length `b`, or
   along the full length for ISO 4017, ISO 4026 and short ISO 4762 sizes where
   `l ≤ b`. ISO 4032 uses `internal=True` in the drilled bore. Washers and pins
   have no thread.
4. **Metadata.** Title (e.g. `Socket head cap screw ISO 4762 M8x30`), custom
   properties `Standard`, `Size`, `Length`, `pysolidedge.stdparts.version`,
   material steel at 7850 kg/m³.

Pins: ISO 8734 is a revolve of one half profile with a chamfer at one end and
an arc (end radius) at the other. ISO 1234 is simplified: the two half-round
legs are one cylinder of the wire diameter, and the eye is a torus of outer
diameter `c` (head diameter from the table) and tube diameter `d/2`, revolved on
`Plane.RIGHT`.

On any feature failure the builder closes the document without saving and
raises `StandardPartBuildError(spec, feature)`. No partial file is left behind.

`HelixCutouts.AddFinite` on SE 2025 (read from the installed type library):
`AddFinite(HelixAxis, AxisStart, NumCrossSections, CrossSectionArray,
ProfileSide, Height, Pitch, NumberOfTurns, HelixDir, [optional taper args])`.
`AxisStart` takes `igStart = 29` / `igEnd = 30`. The value of `HelixDir` for a
right-hand thread is checked by a live test in the thread task.

## Library provider

**Findings (checked on the user's SE 2025 install, 2026-12-05):**

1. Standard Parts is installed (`Program\StdParts\StdParts.exe`) and exposes a
   COM class `CADTeam.SMAP.PFCOM.PFCOM` (type libraries `PFCOM.tlb` and
   `StdParts.tlb`). It has `LoadSettings(SMAPFolder)`, `Init(createDatabase)`,
   `SelectFromAppDB(SQL)`, `GetDocByID(id)`, `IsStandardPart(path)`,
   `GeneratePart(partID, CADVisible, cad, DisplayPropertyDialog)`, and the
   settings properties `DBServer`, `DBName`, `SMAPFolder`, `StandardFolder`.
2. No parts database is configured on this machine: `DBServer` is empty and
   `DBName`, `SMAPFolder` and `StandardFolder` are `None` (registry
   `HKLM\SOFTWARE\Siemens\Standard Parts` holds only `DBType = 3`). So the
   database schema needed to map an ISO spec to a `partID` cannot be read here.
3. Generating parts through COM *is* supported (`GeneratePart`), but needs a
   configured database.

Decision for v1: ship `LibraryProvider` with real availability detection (the
COM class can be created and `StandardFolder` is set after `LoadSettings`), and
`find`/`make` that return `None`. Implementing `find` (SQL lookup) and `make`
(`GeneratePart`) is a follow-up once a machine with a configured database is
available.

Behavior:

- `find(spec)` returns the existing library `.par`, never copied into
  `stdparts\`, so the part identity in the library or PDM stays intact.
- `make()` returns `None` unless the check shows a supported way to generate parts.
- If no configuration is found, `available()` is `False`. The resolver logs it
  once at debug level and skips the provider.
- If the check finds nothing usable, the provider ships as a stub (`find` → `None`)
  with the same interface.
- Follow-up, not v1: a provider-side table mapping each spec class to the
  library's naming (e.g. ISO 4762 ↔ "DIN 912 / ISO 4762") for the SQL lookup.

## Caching

- `BUILDER_VERSION` (an int in `builders.py`) starts at 1. Files built by
  version 1 are named `<stem>.par`, e.g. `ISO4762_M8x30.par`; files built by a
  later version N are named `<stem>_v<N>.par`. The cache check is just "does the
  file for the current version exist", so a builder change never overwrites a
  file that existing assemblies reference.
- The custom property `pysolidedge.stdparts.version` also records the version
  inside the file.
- `rebuild=True` rebuilds the current-version file in place.
- Builds use the caller's `SolidEdge` session. Unattended jobs pass a hidden
  session from `launch(visible=False)`. Nothing calls `quit()`.

## Errors

| Error | When |
|---|---|
| `UnknownStandardError` | Unrecognized standard in a spec string; lists supported standards |
| `InvalidSizeError` | Size or length not in the table; lists valid values. Raised before any COM call |
| `StandardPartBuildError(spec, feature)` | A builder feature failed; document closed unsaved |

If the library provider fails during lookup with `source="auto"`, the resolver
logs a warning and falls back to the built-in builder. With `source="library"` it
re-raises.

## Testing

Following the existing `tests/fakes.py` / `tests/test_live.py` split.

**Unit (no Solid Edge):**
- Table integrity: every size has every column; values increase with size.
- Spec parsing, validation, stems, titles; error messages list valid values.
- Resolver order and `source=` behavior with fake providers.
- Cache hit, version mismatch → versioned rebuild, `rebuild=True`, on a temp folder.
- `LibraryProvider` against a fake config and folder that match what the check finds.

**Live (`$env:PYSOLIDEDGE_LIVE = "1"`):**
- Build one size per family at M8 (or 8 mm), plus M2 for a fine-pitch thread.
- The bounding box matches the table envelope within 0.01 mm; the mass is within 3% of the
  analytic value.
- Place the parts into a new assembly; `bill_of_materials()` counts match.
- One library-provider test, skipped when no library is configured.
