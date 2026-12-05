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
| Thread standard | Metric ISO coarse only, M2–M24 (pins and washers by nominal diameter) |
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

- `part.py`: new `PartDocument.thread(axis_start, axis_end, pitch, major_d, *, internal=False)`
  creating a helical cutout with an ISO 68-1 profile.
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

Pins: ISO 8734 is a revolve with a chamfer on one end and a radius on the other.
ISO 1234 is simplified: a half-round wire swept along the bent path, with no eye
loop.

On any feature failure the builder closes the document without saving and
raises `StandardPartBuildError(spec, feature)`. No partial file is left behind.

Known risk: the exact `HelixCutouts.AddFinite` signature on SE 2025 is not yet
confirmed. The first builder task checks it on the user's install, using the
`solidedge` MCP server's `create_helix_cutout` as a working example.

## Library provider

**Check first (task 1 of the plan).** On the user's SE 2025 install, find out:

1. Where the Standard Parts configuration is (config file pointing at the parts
   database and the library `.par` folder).
2. How to map an ISO spec to a database entry (standard, size, length).
3. Whether a supported COM entry point can *generate* a part that the library
   folder does not have yet.

Record the answers in this spec before implementing the provider.

Behavior, whatever the check finds:

- `find(spec)` returns the existing library `.par`, never copied into
  `stdparts\`, so the part identity in the library or PDM stays intact.
- `make()` returns `None` unless the check shows a supported way to generate parts.
- If no configuration is found, `available()` is `False`. The resolver logs it
  once at debug level and skips the provider.
- If the check finds nothing usable, the provider ships as a stub (`find` → `None`)
  with the same interface.
- A provider-side table maps each spec class to the library's naming (e.g. ISO
  4762 ↔ "DIN 912 / ISO 4762").

## Caching

- The file name is `<stem>.par`, e.g. `ISO4762_M8x30.par`.
- The custom property `pysolidedge.stdparts.version` holds the builder version.
  A cached file with an older version is not overwritten: the new build is saved
  as `<stem>_v<N>.par`, so existing assembly references keep working.
- `rebuild=True` forces a new build under that versioned name.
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
