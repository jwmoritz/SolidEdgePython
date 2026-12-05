# Changelog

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
