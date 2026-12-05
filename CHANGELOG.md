# Changelog

## Unreleased

- Standard parts: `SolidEdge.standard_parts(project)` resolves metric ISO 4762, 4017, 4026, 4032,
  7089, 8734 and 1234 parts, M2–M24 coarse, built with modeled ISO 68-1 threads and cached in the
  project's `stdparts\` folder. Detects the Siemens Standard Parts library (lookup is a follow-up).
- `PartDocument.thread()`: helical ISO 68-1 thread cutout, external or internal.
- `PartDocument.bounding_box()` is now exact (`GetExactRange`). `GetRange` overestimated it by
  up to half a millimeter around spline faces such as threads.

## 0.1.0 (2026-12-05)

First release.

- Connect to Solid Edge (`connect`, `attach`, `launch`) with busy-call retry and `batch()` mode.
- Part modeling: sketches (lines, arcs, circles, rectangles, polygons, slots), extrude, cut,
  revolve, revolved cut, round, chamfer, offset planes, bounding box, physical properties.
- Failed features raise `FeatureError` and are removed; closed loops are drawn counter-clockwise.
- Assemblies: place, move and list occurrences, bill of materials.
- Drafts: part and assembly views, sheets, PDF output.
- Dict-style file properties and variables; export to any format Solid Edge supports.
- `pysolidedge` command: `info`, `export`, `props`.
