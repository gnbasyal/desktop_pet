"""Loads one pet's extracted frames and serves scaled / mirrored pixmaps."""
import json
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QTransform

# Front-facing sets whose pose still leans one way; mirror them to face the target
FACING_OVERRIDE = {"swat": "R", "yawn": "F"}


class Frame:
    __slots__ = ("pix", "ax", "ay", "w", "h")

    def __init__(self, pix, ax, ay):
        self.pix, self.ax, self.ay = pix, ax, ay
        self.w, self.h = pix.width(), pix.height()


class SpriteBank:
    def __init__(self, asset_dir):
        self.dir = asset_dir
        with open(os.path.join(asset_dir, "animations.json")) as fh:
            manifest = json.load(fh)
        self.src = {}
        self.facing = {}
        for name, spec in manifest.items():
            self.facing[name] = FACING_OVERRIDE.get(name, spec["facing"])
            self.src[name] = [
                (QImage(os.path.join(asset_dir, "frames", f["file"])), f["ax"], f["ay"])
                for f in spec["frames"]
            ]
        self.scale = None
        self.cache = {}
        self.max_w = self.max_h = 0

    def set_scale(self, s):
        if s == self.scale:
            return
        self.scale = s
        self.cache = {}
        mirror = QTransform().scale(-1, 1)
        mw = mh = 0
        for name, frames in self.src.items():
            plain, flipped = [], []
            for img, ax, ay in frames:
                w, h = max(1, round(img.width() * s)), max(1, round(img.height() * s))
                pix = QPixmap.fromImage(img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
                plain.append(Frame(pix, ax * s, ay * s))
                fp = pix.transformed(mirror)
                flipped.append(Frame(fp, w - ax * s, ay * s))
                mw, mh = max(mw, w), max(mh, h)
            self.cache[name] = (plain, flipped)
        self.max_w, self.max_h = mw, mh

    def count(self, name):
        return len(self.src[name])

    def needs_flip(self, name, direction):
        f = self.facing[name]
        return (f == "L" and direction > 0) or (f == "R" and direction < 0)

    def get(self, name, idx, flip):
        plain, flipped = self.cache[name]
        return (flipped if flip else plain)[idx % len(plain)]

    def icon_pixmap(self, size=64):
        ico = os.path.join(self.dir, "icon.ico")
        if os.path.isfile(ico):
            return QPixmap(ico).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        img = next(iter(self.src.values()))[0][0]  # first frame of the first animation
        return QPixmap.fromImage(img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
