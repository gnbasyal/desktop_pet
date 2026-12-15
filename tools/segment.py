"""Shared sprite-sheet segmentation: turns an AI-made sprite sheet with a
gradient/noisy background into a clean alpha mask, then into frame boxes."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def load(path):
    im = Image.open(path).convert("RGB")
    return np.asarray(im).astype(np.float32)


def normalized_blur(values, weights, sigma):
    num = ndi.gaussian_filter(values * weights, sigma)
    den = ndi.gaussian_filter(weights, sigma)
    return num / np.maximum(den, 1e-4)


def sprite_mask(rgb):
    lum = rgb.mean(axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)

    # 1. local background estimate (ignores anything near bright cat fur)
    bright0 = lum > 200
    not_sprite = ~ndi.binary_dilation(bright0, iterations=10)
    bg = normalized_blur(lum, not_sprite.astype(np.float32), 18)

    # 2. barriers: bright fur / pink ears, or outline darker than local bg
    fur = (lum > np.maximum(bg + 30, 190)) | ((lum > bg + 20) & (sat > 25) & (rgb[..., 0] > rgb[..., 2] + 15))
    outline = lum < bg - 28
    barrier = fur | outline
    # seal small gaps in the hand-drawn outline so the flood can't leak inside
    barrier = ndi.binary_closing(barrier, structure=np.ones((3, 3)), iterations=2)

    # 3. flood background from image border through non-barrier pixels
    free = ~barrier
    lab, _ = ndi.label(free)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    background = np.isin(lab, border[border > 0])

    mask = ~background
    # 4. clean: remove isolated outline specks on bg, fill interior holes
    mask = ndi.binary_opening(mask, iterations=1)
    mask = ndi.binary_fill_holes(mask)
    return mask, bg


def components(mask, min_area=1500, attach_dist=14):
    lab, n = ndi.label(mask)
    objs = ndi.find_objects(lab)
    areas = ndi.sum(mask, lab, index=np.arange(1, n + 1))
    big = [i for i in range(n) if areas[i] >= min_area]
    small = [i for i in range(n) if 60 <= areas[i] < min_area]
    boxes = {}
    for i in big:
        sl = objs[i]
        boxes[i] = [sl[1].start, sl[0].start, sl[1].stop, sl[0].stop, [i + 1]]
    # attach small detached bits (e.g. a separated paw/tail tip) to nearest big box
    for j in small:
        sl = objs[j]
        x0, y0, x1, y1 = sl[1].start, sl[0].start, sl[1].stop, sl[0].stop
        best, bd = None, 1e9
        for i, b in boxes.items():
            dx = max(b[0] - x1, x0 - b[2], 0)
            dy = max(b[1] - y1, y0 - b[3], 0)
            d = max(dx, dy)
            if d < bd:
                best, bd = i, d
        if best is not None and bd <= attach_dist:
            b = boxes[best]
            b[0], b[1], b[2], b[3] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)
            b[4].append(j + 1)
    out = list(boxes.values())
    # merge pieces of one sprite that got split vertically (head / body)
    merged = True
    while merged:
        merged = False
        for a in range(len(out)):
            for b in range(a + 1, len(out)):
                A, B = out[a], out[b]
                ov = min(A[2], B[2]) - max(A[0], B[0])
                narrow = min(A[2] - A[0], B[2] - B[0])
                vgap = max(A[1] - B[3], B[1] - A[3])
                tall = max(A[3], B[3]) - min(A[1], B[1])
                if ov > 0.6 * narrow and vgap < 12 and tall < 175:
                    A[:4] = [min(A[0], B[0]), min(A[1], B[1]), max(A[2], B[2]), max(A[3], B[3])]
                    A[4] += B[4]
                    out.pop(b)
                    merged = True
                    break
            if merged:
                break
    return lab, out


def group_rows(boxes, tol=60):
    """Cluster boxes into rows by vertical center, then sort by x."""
    boxes = sorted(boxes, key=lambda b: (b[1] + b[3]) / 2)
    rows = []
    for b in boxes:
        cy = (b[1] + b[3]) / 2
        if rows and abs(cy - rows[-1]["cy"]) < tol:
            rows[-1]["items"].append(b)
            rows[-1]["cy"] = np.mean([(c[1] + c[3]) / 2 for c in rows[-1]["items"]])
        else:
            rows.append({"cy": cy, "items": [b]})
    return [sorted(r["items"], key=lambda b: b[0]) for r in rows]
