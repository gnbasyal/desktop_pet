"""The cat's understanding of the desktop: floors (taskbar tops / screen
bottoms) and ledges (title bars of open windows) it can stand on."""
from PySide6.QtGui import QGuiApplication

from . import winapi


class Platform:
    __slots__ = ("kind", "y", "x1", "x2", "hwnd", "screen")

    def __init__(self, kind, y, x1, x2, hwnd=None, screen=None):
        self.kind, self.y, self.x1, self.x2, self.hwnd, self.screen = kind, y, x1, x2, hwnd, screen

    def contains(self, x):
        return self.x1 <= x <= self.x2

    def same(self, other):
        return (other is not None and self.kind == other.kind and self.hwnd == other.hwnd
                and (self.kind == "ledge" or (self.x1, self.x2) == (other.x1, other.x2)))

    def __repr__(self):
        return f"<{self.kind} y={self.y} {self.x1}..{self.x2}>"


class World:
    def __init__(self):
        self.floors = []
        self.ledges = []
        self.own = set()
        self.climbing = True
        self.refresh_floors()

    # -- floors ------------------------------------------------------------
    def refresh_floors(self):
        floors = []
        for scr in QGuiApplication.screens():
            ag = scr.availableGeometry()  # excludes the taskbar
            floors.append(Platform("floor", ag.y() + ag.height(), ag.x(), ag.x() + ag.width(), screen=scr.geometry()))
        floors.sort(key=lambda p: p.x1)
        sig = [(f.y, f.x1, f.x2) for f in floors]
        if sig != [(f.y, f.x1, f.x2) for f in self.floors]:  # keep objects stable if unchanged
            self.floors = floors

    def floor_at(self, x):
        for f in self.floors:
            if f.x1 <= x < f.x2:
                return f
        return None

    def nearest_floor(self, x):
        f = self.floor_at(x)
        if f:
            return f
        return min(self.floors, key=lambda p: min(abs(p.x1 - x), abs(p.x2 - x)))

    def screen_top(self, x):
        f = self.floor_at(x)
        return f.screen.y() if f else 0

    def x_bounds(self):
        return min(f.x1 for f in self.floors), max(f.x2 for f in self.floors)

    # -- window ledges -----------------------------------------------------
    def refresh_ledges(self):
        if not self.climbing:
            self.ledges = []
            return
        out = []
        try:
            raw = winapi.window_ledges(self.own)
        except OSError:
            raw = []
        for hwnd, y, x1, x2 in raw:
            f = self.floor_at((x1 + x2) / 2)
            if f is None or y < f.screen.y() + 70 or y > f.y - 60:
                continue  # no head-room, or practically on the floor
            out.append(Platform("ledge", y, x1, x2, hwnd=hwnd))
        self.ledges = out

    def ledge_for(self, hwnd, x):
        for p in self.ledges:
            if p.hwnd == hwnd and p.contains(x):
                return p
        return None

    def all_platforms(self):
        return self.ledges + self.floors

    def landing(self, x, y_prev, y_new):
        """First platform crossed while falling from y_prev to y_new at x."""
        best = None
        for p in self.all_platforms():
            if y_prev <= p.y + 1 and p.y <= y_new and p.contains(x):
                if best is None or p.y < best.y:
                    best = p
        return best
