"""Extract a pet's animation frames from its AI-generated sprite sheets.

Usage:  python tools/extract_sprites.py <folder with the sprite sheets> [pet_id]

Outputs  assets/pets/<pet_id>/frames/<anim>_<n>.png, animations.json and icon.ico
Each frame gets an anchor = point between the feet (bottom centre of the cat),
registered across frames of the same animation so the body doesn't jitter.
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from segment import load, sprite_mask, components, group_rows

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# name: (sheet, row, [columns], native facing, register-frames?)
#   facing: 'L' / 'R' = profile direction; 'F' = facing viewer
WHITE_CAT_ANIMS = {
    "sit_idle":     ("A", 0, list(range(8)), "F", True),
    "sit_blink":    ("B", 0, list(range(6)), "F", True),
    "walk":         ("A", 1, list(range(8)), "L", True),
    "walk2":        ("B", 1, list(range(7)), "L", True),
    "walk_to_sit":  ("B", 1, [6, 7], "L", True),
    "run":          ("A", 2, list(range(7)), "L", True),
    "run2":         ("B", 2, list(range(7)), "R", True),
    "turn_away":    ("A", 3, [0, 1, 2, 3, 4], "F", True),
    "sleep":        ("A", 3, [5, 6, 7, 8], "L", True),
    "sleep2":       ("B", 4, list(range(6)), "L", True),
    "pounce":       ("A", 4, [0, 1, 2, 3, 4], "R", False),
    "swat":         ("A", 4, [5, 6, 7, 8], "F", True),
    "stretch":      ("A", 5, [0, 1, 2, 3], "R", True),
    "yawn":         ("A", 5, [4, 5, 6, 7, 8], "F", True),
    "sneak":        ("A", 6, list(range(7)), "R", True),
    "sit_look":     ("B", 3, list(range(6)), "F", True),
    "leap":         ("B", 5, list(range(7)), "R", False),
    "roll":         ("B", 6, [0, 1, 2], "R", True),
    "lie_tail":     ("B", 6, [3], "R", True),
    "butt_up":      ("B", 6, [4], "L", True),
    "wiggle":       ("B", 6, [5, 6, 7], "L", True),
    "meow":         ("B", 7, [0, 1, 2, 3], "F", True),
    "crawl":        ("B", 7, [4, 5, 6, 7, 8], "L", True),
}

# One entry per pet. "sheets" are file names inside the folder given on the
# command line; "scale_ref" is the (sheet, row) used to equalise sheet scales.
PETS = {
    "white_cat": {
        "sheets": {
            "A": "White Cat Pixel Art Sprite Sheet-1.png",
            "B": "Pixel Art White Cat Animation Sprite Sheet-2.png",
        },
        "scale_ref": 0,
        "icon": "sit_idle",
        "anims": WHITE_CAT_ANIMS,
    },
}


def cut_frames(path):
    rgb = load(path)
    mask, bg = sprite_mask(rgb)
    lab, boxes = components(mask)
    rows = group_rows(boxes)
    lum = rgb.mean(axis=2)
    frames = []
    for row in rows:
        out_row = []
        for b in row:
            x0, y0, x1, y1, labels = b
            x0, y0 = max(x0 - 2, 0), max(y0 - 2, 0)
            x1, y1 = min(x1 + 2, rgb.shape[1]), min(y1 + 2, rgb.shape[0])
            m = np.isin(lab[y0:y1, x0:x1], labels)
            m = ndi.binary_fill_holes(m)
            # drop the background-coloured fringe that sits outside the outline
            edge = m & ~ndi.binary_erosion(m)
            bgish = np.abs(lum[y0:y1, x0:x1] - bg[y0:y1, x0:x1]) < 18
            m &= ~(edge & bgish)
            alpha = (m * 255).astype(np.uint8)
            # soft 1px fade on the remaining outer ring for nicer scaling
            ring = m & ~ndi.binary_erosion(m)
            alpha[ring] = 200
            rgba = np.dstack([rgb[y0:y1, x0:x1].astype(np.uint8), alpha])
            out_row.append(rgba)
        frames.append(out_row)
    return frames


def trim(rgba):
    a = rgba[..., 3] > 0
    ys, xs = np.nonzero(a)
    return rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def register(ref, img, search=40):
    """Horizontal offset (bottom-aligned) that best overlaps img's mask onto ref's."""
    ra, ia = ref[..., 3] > 0, img[..., 3] > 0
    h = max(ra.shape[0], ia.shape[0])
    W = max(ra.shape[1], ia.shape[1]) + 2 * search

    def canvas(m, dx):
        c = np.zeros((h, W), bool)
        ox = search + dx + (W - 2 * search - m.shape[1]) // 2
        c[h - m.shape[0]:, ox:ox + m.shape[1]] = m
        return c

    rc = canvas(ra, 0)
    best, bdx = -1, 0
    for dx in range(-search, search + 1, 2):
        s = (rc & canvas(ia, dx)).sum()
        if s > best:
            best, bdx = s, dx
    return bdx


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    sheet_dir = sys.argv[1]
    pet_id = sys.argv[2] if len(sys.argv) > 2 else "white_cat"
    spec = PETS[pet_id]
    pet_out = os.path.join(ROOT, "assets", "pets", pet_id)
    out = os.path.join(pet_out, "frames")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    sheets = {k: cut_frames(os.path.join(sheet_dir, fn)) for k, fn in spec["sheets"].items()}

    # normalise scale between sheets using the same pose row on each sheet
    def med_h(sheet, row):
        return np.median([fr.shape[0] for fr in sheets[sheet][row]])
    ref_row = spec["scale_ref"]
    first = next(iter(sheets))
    scale = {k: med_h(first, ref_row) / med_h(k, ref_row) for k in sheets}
    print("sheet scale", scale)

    manifest = {}
    for name, (sh, row, cols, facing, reg) in spec["anims"].items():
        imgs = []
        for c in cols:
            im = trim(sheets[sh][row][c])
            s = scale[sh]
            if abs(s - 1) > 1e-3:
                pil = Image.fromarray(im).resize(
                    (round(im.shape[1] * s), round(im.shape[0] * s)), Image.LANCZOS)
                im = np.asarray(pil)
            imgs.append(im)
        # anchors: x registered against first frame, y = bottom (feet)
        offs = [0] + [register(imgs[0], im) if reg else 0 for im in imgs[1:]]
        mean_off = np.mean(offs)
        entries = []
        for i, (im, dx) in enumerate(zip(imgs, offs)):
            fn = f"{name}_{i}.png"
            Image.fromarray(im).save(os.path.join(out, fn))
            ax = im.shape[1] / 2 - (dx - mean_off)
            entries.append({"file": fn, "ax": round(float(ax), 1), "ay": int(im.shape[0]),
                            "w": int(im.shape[1]), "h": int(im.shape[0])})
        manifest[name] = {"facing": facing, "frames": entries}
        print(f"{name:12s} {len(entries)} frames  offs={offs}")
    with open(os.path.join(pet_out, "animations.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)

    # tray / exe icon from the pet's first idle frame, centred on a square
    icon = Image.open(os.path.join(out, f"{spec['icon']}_0.png")).convert("RGBA")
    w, h = icon.size
    sq = Image.new("RGBA", (max(w, h),) * 2, (0, 0, 0, 0))
    sq.paste(icon, ((sq.width - w) // 2, sq.height - h), icon)
    sq.save(os.path.join(pet_out, "icon.ico"),
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    sys.exit(main())
