"""Floating hearts, Zzz's, exclamation marks and tiny speech bubbles."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainterPath, QPen, QBrush

OUTLINE = QColor(60, 45, 50)


class Particle:
    __slots__ = ("kind", "x", "y", "vx", "vy", "age", "life", "text", "size", "color", "wob")

    def __init__(self, kind, x, y, vx=0.0, vy=-30.0, life=1.6, text="", size=1.0, color=None):
        self.kind, self.x, self.y, self.vx, self.vy = kind, x, y, vx, vy
        self.age, self.life, self.text, self.size = 0.0, life, text, size
        self.color = color or QColor(255, 120, 160)
        self.wob = random.uniform(0, math.tau)


def heart_path(s):
    p = QPainterPath()
    p.moveTo(0, s * 0.35)
    p.cubicTo(-s * 0.05, s * 0.25, -s * 0.5, 0, -s * 0.5, -s * 0.2)
    p.cubicTo(-s * 0.5, -s * 0.45, -s * 0.15, -s * 0.55, 0, -s * 0.3)
    p.cubicTo(s * 0.15, -s * 0.55, s * 0.5, -s * 0.45, s * 0.5, -s * 0.2)
    p.cubicTo(s * 0.5, 0, s * 0.05, s * 0.25, 0, s * 0.35)
    return p


class Effects:
    def __init__(self):
        self.items = []
        self.ui = 1.0  # UI scale (DPI / cat size)

    def clear(self):
        self.items.clear()

    def heart(self, x, y):
        self.items.append(Particle("heart", x + random.uniform(-10, 10) * self.ui, y,
                                   random.uniform(-12, 12), random.uniform(-45, -30), 1.7,
                                   size=random.uniform(0.8, 1.2)))

    def zzz(self, x, y):
        self.items.append(Particle("z", x, y, random.uniform(8, 16), -22, 2.6,
                                   text=random.choice(["z", "Z", "z"]), size=random.uniform(0.8, 1.2)))

    def mark(self, x, y, text="!", color=None):
        self.items.append(Particle("mark", x, y, 0, -25, 1.0, text=text,
                                   color=color or QColor(255, 200, 60)))

    def say(self, x, y, text, life=1.8):
        # one bubble at a time
        self.items = [p for p in self.items if p.kind != "bubble"]
        self.items.append(Particle("bubble", x, y, 0, -6, life, text=text))

    def note(self, x, y):
        self.items.append(Particle("mark", x + random.uniform(-6, 6), y, random.uniform(-15, 15), -35, 1.4,
                                   text=random.choice(["♪", "♫"]), color=QColor(150, 190, 255)))

    def update(self, dt):
        alive = []
        for p in self.items:
            p.age += dt
            if p.age >= p.life:
                continue
            p.x += (p.vx + math.sin(p.age * 3 + p.wob) * 10) * dt * self.ui
            p.y += p.vy * dt * self.ui
            alive.append(p)
        self.items = alive

    @property
    def active(self):
        return bool(self.items)

    def draw(self, painter, ox, oy):
        u = self.ui
        for p in self.items:
            t = p.age / p.life
            alpha = min(1.0, (1 - t) * 3, p.age * 6)
            painter.save()
            painter.translate(ox + p.x, oy + p.y)
            painter.setOpacity(max(0.0, alpha))
            if p.kind == "heart":
                s = 13 * u * p.size * (0.7 + 0.3 * min(1, p.age * 5))
                painter.setPen(QPen(OUTLINE, max(1.0, 1.2 * u)))
                painter.setBrush(p.color)
                painter.drawPath(heart_path(s))
            elif p.kind in ("z", "mark"):
                f = QFont("Segoe UI", 1)
                f.setBold(True)
                f.setPixelSize(int((15 if p.kind == "z" else 20) * u * p.size * (1 + 0.4 * t * (p.kind == "z"))))
                path = QPainterPath()
                path.addText(-f.pixelSize() * 0.25, 0, f, p.text)
                # outline underneath, then the fill on top so small glyphs stay bright
                painter.strokePath(path, QPen(OUTLINE, max(2.0, 3.0 * u), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.fillPath(path, QColor(235, 240, 255) if p.kind == "z" else p.color)
            elif p.kind == "bubble":
                f = QFont("Segoe UI", 1)
                f.setBold(True)
                f.setPixelSize(int(11 * u))
                painter.setFont(f)
                fm = painter.fontMetrics()
                w = fm.horizontalAdvance(p.text) + 12 * u
                h = fm.height() + 4 * u
                pop = 0.6 + 0.4 * min(1.0, p.age * 8)
                painter.scale(pop, pop)
                r = QRectF(-w / 2, -h, w, h)
                path = QPainterPath()
                path.addRoundedRect(r, 7 * u, 7 * u)
                tail = QPainterPath()
                tail.moveTo(-4 * u, -1)
                tail.lineTo(0, 6 * u)
                tail.lineTo(5 * u, -1)
                path = path.united(tail)
                painter.setPen(QPen(OUTLINE, max(1.0, 1.3 * u)))
                painter.setBrush(QBrush(QColor(255, 255, 255, 240)))
                painter.drawPath(path)
                painter.setPen(OUTLINE)
                painter.drawText(r, Qt.AlignCenter, p.text)
            painter.restore()
