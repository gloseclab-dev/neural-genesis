"""Assemble real browser captures into a sampled GIF. Requires Pillow."""
import argparse
from pathlib import Path
from PIL import Image

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("frames", type=Path, help="Directory of sequential JPEG browser captures")
parser.add_argument("output", type=Path)
args = parser.parse_args()
paths = sorted(args.frames.glob("*.jpg"))
if not paths:
    raise SystemExit("No JPEG frames found.")
frames = []
for path in paths:
    with Image.open(path) as image:
        frames.append(image.convert("RGB").resize((800, 450), Image.Resampling.LANCZOS)
                      .quantize(colors=192, method=Image.Quantize.MEDIANCUT))
args.output.parent.mkdir(parents=True, exist_ok=True)
frames[0].save(args.output, save_all=True, append_images=frames[1:], duration=550, loop=0, optimize=True)
