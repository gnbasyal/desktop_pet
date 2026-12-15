"""Debug helper: render the extracted mask and labelled frame boxes."""
import sys
import numpy as np
from PIL import Image, ImageDraw
from segment import load, sprite_mask, components, group_rows

src, out = sys.argv[1], sys.argv[2]
rgb = load(src)
mask, _ = sprite_mask(rgb)
lab, boxes = components(mask)
rows = group_rows(boxes)

vis = rgb.copy()
vis[~mask] = [40, 160, 60]  # background shown green
im = Image.fromarray(vis.astype(np.uint8))
d = ImageDraw.Draw(im)
for r, row in enumerate(rows):
    for c, b in enumerate(row):
        d.rectangle(b[:4], outline=(255, 0, 0))
        d.text((b[0] + 2, b[1] + 2), f"{r},{c}", fill=(255, 0, 0))
        print(r, c, b[:4], b[2] - b[0], b[3] - b[1], len(b[4]))
im.save(out)
