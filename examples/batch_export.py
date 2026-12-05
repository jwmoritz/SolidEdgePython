"""Export every part and assembly in a folder to STEP, and list their custom properties.

Run:  python examples/batch_export.py <folder> [--format stp]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from pysolidedge import SolidEdge, SolidEdgeError

parser = argparse.ArgumentParser()
parser.add_argument("folder", type=Path)
parser.add_argument("--format", default="stp", help="stp, igs, x_t, stl, ...")
args = parser.parse_args()

files = sorted(p for ext in ("*.par", "*.psm", "*.asm") for p in args.folder.glob(ext))
if not files:
    raise SystemExit(f"No Solid Edge models in {args.folder}")

# launch() starts a separate hidden Solid Edge so your interactive session is untouched.
with SolidEdge.launch(visible=False) as se, se.batch():
    for file in files:
        try:
            doc = se.open(file)
        except SolidEdgeError as exc:
            print(f"SKIP {file.name}: {exc}")
            continue
        with doc:  # closes without saving
            target = doc.export(file.with_suffix("." + args.format))
            custom = dict(doc.properties.custom)
            print(f"{file.name} -> {target.name}  {custom}")
