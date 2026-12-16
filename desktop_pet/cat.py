"""The white cat: its window, its physics, and its little brain.

Behaviours are written as generator "scripts" (e.g. task_sleep) that yield once
per frame. Physics (falling, being carried) pauses the script; clicks, drags and
cursor-chasing replace it.
"""
import math
import random

from PySide6.QtCore import QElapsedTimer, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QPainter
from PySide6.QtWidgets import QWidget

from . import winapi
from .effects import Effects

GRAVITY = 3000.0
SIZES = {"small": 0.36, "medium": 0.48, "large": 0.66, "huge": 0.9}

# gait -> (animation, frames used, native stride px per cycle, native speed px/s)
GAITS = {
    "walk":  ("walk", list(range(8)), 125, 120),
    "trot":  ("walk", list(range(8)), 150, 210),
    "run":   ("run", list(range(7)), 340, 640),
    "dash":  ("run2", list(range(6)), 320, 600),
    "sneak": ("sneak", list(range(7)), 90, 48),
    "crawl": ("crawl", list(range(5)), 80, 40),
}

SAY_CLICK = ["Meow!", "Mrrp?", "Mew~", "Mrow!", "Prrt?"]

# petting: PET_STROKES direction changes of >= PET_MIN_STROKE px (× DPI) within PET_WINDOW s
PET_STROKES = 3
PET_MIN_STROKE = 12
PET_WINDOW = 2.0


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Cat(QWidget):
    menu_requested = Signal(object)

    def __init__(self, bank, world, settings, name="White Cat"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setWindowTitle(name)

        self.bank, self.world, self.settings = bank, world, settings
        self.effects = Effects()
        self.u = winapi.system_dpi_scale()
        self.apply_size(settings.get("size", "medium"))

        # physical state
        f = world.nearest_floor(0)
        self.x = random.uniform(f.x1 + 200, f.x2 - 200) if f.x2 - f.x1 > 500 else (f.x1 + f.x2) / 2
        self.y = f.screen.y() + 40
        self.vx = self.vy = 0.0
        self.mode = "air"
        self.air_style = "fall"
        self.platform = None
        self.ride = None
        self.dir = random.choice((-1, 1))
        self.posture = "stand"
        self.sleeping = False
        self.energy = random.uniform(60, 90)
        self.v_cur = 0.0
        self.phase = 0.0
        self.land_hold = 0.0
        self.squash_t, self.squash_amp = 10.0, 0.0
        self.swing = 0.0

        # animation state
        self.pose = ("pounce", 3, False)
        self.fade_from = None
        self.fade_t, self.fade_dur = 1.0, 0.0

        # brain
        self.task, self.task_name, self.interruptible = None, "", True
        self.last_task = ""
        self.clock = 0.0
        self.dt = 0.016
        self.chase_cd = 8.0
        self.clicks = []
        self.pet_cd = 0.0
        self.pet_strokes = []  # clock times of recent rubbing strokes
        self.rub_x, self.rub_dir = None, 0
        self.user_idle = 0.0

        # input
        self.press = None
        self.dragging = False
        self.grab_dy = 0.0
        self.cursor = QCursor.pos()
        self.cursor_speed = 0.0

        # timers
        self.hidden_fs = False
        self.sys_t = 10.0
        self.ledge_t = self.floor_t = self.top_t = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.elapsed = QElapsedTimer()
        self.elapsed.start()
        self.last_ms = 0
        self._sig = None

    # ------------------------------------------------------------------ setup
    def apply_size(self, size):
        self.size_name = size if size in SIZES else "medium"
        self.s = SIZES[self.size_name] * self.u
        self.bank.set_scale(self.s)
        self.effects.ui = self.u * math.sqrt(SIZES[self.size_name] / 0.48)
        self.W = int(self.bank.max_w * 1.25 + 110 * self.u)
        self.H = int(self.bank.max_h * 1.3 + 80 * self.u)
        self.pad = int(3 * self.u)
        self.setFixedSize(self.W, self.H)
        self._sig = None  # force a redraw at the new size

    def start(self):
        self.show()
        hwnd = int(self.winId())
        self.world.own.add(hwnd)
        winapi.set_no_activate(hwnd)
        winapi.raise_topmost(hwnd)
        self.timer.start(16)

    # ------------------------------------------------------------ animation
    def set_pose(self, name, idx=0, fade=None):
        flip = self.bank.needs_flip(name, self.dir)
        key = (name, idx % self.bank.count(name), flip)
        if key == self.pose:
            return
        # Hard cuts only: crisp flipbook-style frame changes, no crossfading.
        # (`fade` is accepted but ignored so behaviour scripts stay unchanged.)
        self.fade_from = None
        self.pose = key

    def frame(self):
        return self.bank.get(*self.pose)

    def head(self):
        """Approx. head position relative to the feet (for particles)."""
        fr = self.frame()
        name = self.pose[0]
        hx = 0.0 if self.bank.facing[name] == "F" else self.dir * fr.w * 0.28
        return hx, -fr.h * 0.92

    def squash(self, amp):
        self.squash_t, self.squash_amp = 0.0, amp

    # -------------------------------------------------------- script helpers
    def wait(self, t):
        end = self.clock + t
        while self.clock < end:
            yield

    def seq(self, name, steps, fade=0.08):
        for k, (idx, dur) in enumerate(steps):
            self.set_pose(name, idx, fade if k == 0 else 0)
            yield from self.wait(dur)

    def face(self, d):
        if d:
            self.dir = 1 if d > 0 else -1

    def face_cursor(self):
        self.face(self.cursor.x() - self.x)

    def to(self, target):
        """Change posture through natural in-between frames."""
        if self.posture == target:
            return
        if self.posture == "lie":
            self.set_pose("crawl", 4, fade=0.5)
            yield from self.wait(0.55)
            self.set_pose("sit_idle", 0, fade=0.35)
            yield from self.wait(0.35)
            self.posture = "sit"
        if self.posture == "sit" and target == "stand":
            self.set_pose("walk_to_sit", 1, fade=0.12)
            yield from self.wait(0.14)
            self.set_pose("walk_to_sit", 0, fade=0.12)
            yield from self.wait(0.14)
            self.posture = "stand"
        if self.posture == "stand" and target in ("sit", "lie"):
            self.set_pose("walk_to_sit", 0, fade=0.1)
            yield from self.wait(0.1)
            self.set_pose("walk_to_sit", 1, fade=0.14)
            yield from self.wait(0.2)
            self.set_pose("sit_idle", 0, fade=0.25)
            yield from self.wait(0.25)
            self.posture = "sit"
        if self.posture == "sit" and target == "lie":
            self.set_pose("crawl", 4, fade=0.45)
            yield from self.wait(0.7)
            self.set_pose("sleep2", 0, fade=0.9)
            yield from self.wait(0.9)
            self.posture = "lie"

    def stand_pose(self):
        self.set_pose("walk_to_sit", 0, fade=0.15)

    # ------------------------------------------------------------- movement
    def ground_move(self, dx):
        p = self.platform
        nx = self.x + dx
        if p.kind == "ledge":
            if p.contains(nx):
                self.x = nx
                return "ok"
            self.x = nx
            self.fall(math.copysign(max(self.v_cur, 80 * self.u), dx), -60 * self.u, keep_task=True)
            return "fell"
        lo, hi = self.world.x_bounds()
        m = 45 * self.s
        if nx < lo + m or nx > hi - m:
            self.x = clamp(nx, lo + m, hi - m)
            return "wall"
        f = self.world.floor_at(nx)
        if f is None:
            return "wall"
        if f is not p:
            self.platform = f
            if f.y > self.y + 2:
                self.x = nx
                self.fall(math.copysign(self.v_cur, dx), 0, keep_task=True)
                return "fell"
            self.y = f.y
        self.x = nx
        return "ok"

    def step_toward(self, tx, gait, arrive=4.0):
        anim, frames, stride, speed = GAITS[gait]
        dx = tx - self.x
        if abs(dx) <= arrive:
            self.v_cur = 0.0
            return "arrived"
        d = 1 if dx > 0 else -1
        if d != self.dir:
            self.dir = d
            self.v_cur *= 0.3
        vmax = speed * self.s
        acc = vmax * 3.5
        self.v_cur = min(vmax, self.v_cur + acc * self.dt, math.sqrt(2 * acc * abs(dx)) + 8 * self.u)
        step = min(abs(dx), self.v_cur * self.dt)
        res = self.ground_move(d * step)
        n = len(frames)
        self.phase = (self.phase + step / (stride * self.s) * n) % n
        if self.mode == "ground":
            self.set_pose(anim, frames[int(self.phase)])
        if gait in ("run", "dash"):
            self.energy -= 0.15 * self.dt
        return res

    def walk_to(self, tx, gait="walk", max_time=40.0, arrive=4.0):
        yield from self.to("stand")
        t0 = self.clock
        self.v_cur = 0.0
        while self.clock - t0 < max_time:
            res = self.step_toward(tx, gait, arrive)
            if res in ("arrived", "wall"):
                break
            yield
        self.v_cur = 0.0
        self.stand_pose()

    # --------------------------------------------------------------- physics
    def fall(self, vx=0.0, vy=0.0, style="fall", keep_task=False):
        if not keep_task:  # support vanished under us: drop whatever we were doing
            self.sleeping = False
            self.begin(None, "")
        self.mode = "air"
        self.air_style = style
        self.platform = None
        self.ride = None
        self.vx, self.vy = vx, vy
        self.posture = "stand"

    def launch(self, vx, vy, style="jump"):
        self.fall(vx, vy, style, keep_task=True)
        self.squash(-0.12)

    def air_pose(self):
        if abs(self.vx) > 40:
            self.dir = 1 if self.vx > 0 else -1
        vy = self.vy
        if self.air_style == "fall" and abs(self.vx) < 200:
            idx = 1 if vy < 0 else 3
        else:
            idx = 1 if vy < -300 else (2 if vy < 350 else 3)
        self.set_pose("pounce", idx, fade=0.08 if self.pose[0] != "pounce" else 0)

    def update_air(self, dt):
        self.vy = min(self.vy + GRAVITY * dt, 2600.0)
        nx, ny = self.x + self.vx * dt, self.y + self.vy * dt
        lo, hi = self.world.x_bounds()
        m = 30 * self.s
        if nx < lo + m:
            nx, self.vx = lo + m, abs(self.vx) * 0.35
        elif nx > hi - m:
            nx, self.vx = hi - m, -abs(self.vx) * 0.35
        top = self.world.screen_top(nx) + self.frame().h * 0.6
        if ny < top:
            ny, self.vy = top, max(self.vy, 0.0)
        if self.vy > 0:
            p = self.world.landing(nx, self.y, ny)
            if p:
                self.land(p, nx)
                return
            f = self.world.nearest_floor(nx)
            if ny >= f.y:
                self.land(f, clamp(nx, f.x1 + m, f.x2 - m))
                return
        self.x, self.y = nx, ny
        self.air_pose()

    def land(self, p, x):
        impact = self.vy
        self.mode = "ground"
        self.platform = p
        self.x, self.y = x, p.y
        if p.kind == "ledge":
            l, t, _, _ = winapi.window_rect(p.hwnd)
            self.ride = (l, t)
        self.vx = self.vy = 0.0
        self.v_cur = 0.0
        self.posture = "stand"
        self.squash(clamp(impact / 7000.0, 0.06, 0.28))
        self.set_pose("pounce", 4, fade=0.06)
        self.land_hold = 0.14 + min(0.3, impact / 7000.0)
        if impact > 2000:
            self.effects.mark(*self.head(), "!")

    def check_support(self):
        p = self.platform
        if p is None:
            self.fall()
            return
        if p.kind != "ledge":
            return
        if not winapi.window_usable(p.hwnd):
            self.world.ledges = [q for q in self.world.ledges if q.hwnd != p.hwnd]
            self.fall(0, -50 * self.u)
            return
        l, t, r, b = winapi.window_rect(p.hwnd)
        if self.ride and (l, t) != self.ride:  # window moved: ride along
            dx, dy = l - self.ride[0], t - self.ride[1]
            self.ride = (l, t)
            self.x += dx
            self.y += dy
            p.x1 += dx
            p.x2 += dx
            p.y += dy
        if not p.contains(self.x) or self.y < self.world.screen_top(self.x) + 30:
            self.fall(0, -40 * self.u)

    # ----------------------------------------------------------------- tick
    def tick(self):
        now = self.elapsed.elapsed()
        dt = clamp((now - self.last_ms) / 1000.0, 0.001, 0.05)
        self.last_ms = now
        self.sys_t += dt
        if self.sys_t > 0.25:
            self.system_checks(self.sys_t)
            self.sys_t = 0.0
        if self.hidden_fs:
            return
        self.dt = dt
        self.clock += dt
        self.update_cursor(dt)
        self.energy = clamp(self.energy - (0.0 if self.sleeping else 0.05) * dt, 0, 100)

        if self.mode == "held":
            self.update_held(dt)
        elif self.mode == "air":
            self.update_air(dt)
        else:
            if self.land_hold > 0:
                self.land_hold -= dt
                if self.land_hold <= 0:
                    self.stand_pose()
            else:
                self.check_support()
                if self.mode == "ground":
                    self.run_task()
            self.maybe_chase(dt)
        self.update_petting(dt)

        self.effects.update(dt)
        self.fade_t += dt
        self.squash_t += dt

        # adaptive frame rate: smooth when moving, frugal when lounging
        fading = self.fade_from is not None and self.fade_t < self.fade_dur
        busy = (self.mode != "ground" or self.v_cur > 0 or self.land_hold > 0 or fading
                or self.squash_t < 0.6 or self.task_name in ("chase", "zoomies", "hunt", "annoyed"))
        want = 16 if busy else 50
        if self.timer.interval() != want:
            self.timer.setInterval(want)
        sig = (self.pose, round(self.x), round(self.y), round(self.swing))
        if (sig != self._sig or fading or self.effects.active or self.squash_t < 0.6
                or (self.sleeping and self.posture == "lie")):
            self._sig = sig
            self.reposition()
            self.update()

    def system_checks(self, elapsed):
        hwnd = int(self.winId())
        self.ledge_t += elapsed
        self.floor_t += elapsed
        self.top_t += elapsed
        if self.top_t > 1.5:
            self.top_t = 0
            self.user_idle = winapi.user_idle_seconds()
            if self.settings.get("hide_fullscreen", True):
                r = winapi.foreground_fullscreen_rect(self.world.own)
                hide = bool(r and r[0] <= self.x < r[2])
                if hide != self.hidden_fs:
                    self.hidden_fs = hide
                    self.setVisible(not hide)
            elif self.hidden_fs:
                self.hidden_fs = False
                self.show()
            if not self.hidden_fs:
                winapi.raise_topmost(hwnd)
        if self.floor_t > 3:
            self.floor_t = 0
            self.world.refresh_floors()
            if self.platform is not None and self.platform.kind == "floor":
                f = self.world.floor_at(self.x) or self.world.nearest_floor(self.x)
                self.platform = f
                if self.mode == "ground" and abs(f.y - self.y) > 1:
                    if f.y > self.y:
                        self.fall()
                    else:
                        self.y = f.y
        if self.ledge_t > 0.8:
            self.ledge_t = 0
            self.world.climbing = self.settings.get("climb", True)
            self.world.refresh_ledges()
            p = self.platform
            if self.mode == "ground" and p is not None and p.kind == "ledge":
                q = self.world.ledge_for(p.hwnd, self.x)
                if q is None or abs(q.y - p.y) > 3:
                    self.fall(self.dir * 60 * self.u, -120 * self.u)  # covered up: hop off
                else:
                    self.platform = q

    def reposition(self):
        self.move(round(self.x - self.W / 2), round(self.y - self.H + self.pad))

    def update_cursor(self, dt):
        c = QCursor.pos()
        d = math.hypot(c.x() - self.cursor.x(), c.y() - self.cursor.y())
        self.cursor = c
        self.cursor_speed += (d / dt - self.cursor_speed) * min(1.0, dt * 8)

    # ------------------------------------------------------------ rendering
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        fx, fy = self.W / 2, self.H - self.pad

        sx = sy = 1.0
        if self.squash_t < 0.6:
            a = self.squash_amp * math.exp(-self.squash_t * 9) * math.cos(self.squash_t * 22)
            sy, sx = 1 - a, 1 + a * 0.6
        if self.sleeping and self.posture == "lie":
            b = math.sin(self.clock * math.tau / 3.6)
            sy *= 1 + 0.028 * b
            sx *= 1 - 0.010 * b

        def draw(key, opacity):
            fr = self.bank.get(*key)
            p.save()
            p.setOpacity(opacity)
            p.translate(fx, fy)
            if self.mode == "held":
                piv = -fr.ay * 0.78
                p.translate(0, piv)
                p.rotate(self.swing)
                p.translate(0, -piv)
            p.scale(sx, sy)
            p.drawPixmap(QPointF(-fr.ax, -fr.ay), fr.pix)
            p.restore()

        if self.fade_from is not None and self.fade_t < self.fade_dur:
            t = self.fade_t / self.fade_dur
            draw(self.fade_from, clamp(1.7 * (1 - t), 0, 1))
            draw(self.pose, clamp(1.7 * t, 0, 1))
        else:
            self.fade_from = None
            draw(self.pose, 1.0)
        self.effects.draw(p, fx, fy)
        p.end()

    # ---------------------------------------------------------------- tasks
    def begin(self, gen, name, interruptible=True):
        old = self.task
        self.task, self.task_name, self.interruptible = gen, name, interruptible
        if old is not None and not old.gi_running:
            old.close()

    def run_task(self):
        if self.task is None:
            self.choose_next()
        try:
            next(self.task)
        except StopIteration:
            self.last_task = self.task_name
            self.task = None

    def choose_next(self):
        calm = self.settings.get("calm", False)
        on_ledge = self.platform is not None and self.platform.kind == "ledge"
        e = self.energy
        w = {
            "sit": 24, "wander": 12 if calm else 24, "turn_away": 4, "stretch": 4, "yawn": 3,
            "meow": 2, "swat": 4, "roll": 3, "hunt": 5, "loaf": 4,
            "zoomies": 0 if (calm or e < 50) else 4,
            "climb": 9 if (self.settings.get("climb", True) and self.climb_targets()) else 0,
            "jump_down": 9 if on_ledge else 0,
            "sleep": 1 + max(0.0, 60 - e) * 0.7,
        }
        if on_ledge:
            w["zoomies"] = 0
            w["wander"] *= 0.5
        if self.user_idle > 120:
            w["sleep"] += 40
            w["zoomies"] = 0
        if e < 18:
            w = {"sleep": 1}
        if self.last_task in w and len(w) > 1:
            w[self.last_task] *= 0.3
        name = random.choices(list(w), weights=list(w.values()))[0]
        self.begin(getattr(self, "task_" + name)(), name)

    # -- idle behaviours ---------------------------------------------------
    def task_sit(self, dur=None):
        yield from self.to("sit")
        self.set_pose("sit_idle", 0, fade=0.25)
        end = self.clock + (dur or random.uniform(5, 14))
        while self.clock < end:
            yield from self.wait(random.uniform(1.2, 3.5))
            r = random.random()
            if r < 0.45:  # blink
                yield from self.seq("sit_idle", [(4, 0.13)], fade=0.05)
                self.set_pose("sit_idle", 0, fade=0.06)
            elif r < 0.62:  # look around
                for i in random.sample([0, 1, 3, 4, 5], random.randint(1, 3)):
                    self.set_pose("sit_look", i, fade=0.28)
                    yield from self.wait(random.uniform(0.8, 1.8))
                self.set_pose("sit_idle", 0, fade=0.28)
            elif r < 0.72:  # slow "I love you" blink
                self.set_pose("sit_blink", 0, fade=0.3)
                yield from self.wait(0.5)
                yield from self.seq("sit_blink", [(5, 0.9)], fade=0.2)
                self.set_pose("sit_blink", 0, fade=0.2)
                yield from self.wait(0.4)
                self.set_pose("sit_idle", 0, fade=0.3)
            elif r < 0.8:  # tiny posture shifts
                self.set_pose("sit_idle", random.choice([1, 2, 5, 6]), fade=0.3)
                yield from self.wait(random.uniform(0.8, 2))
                self.set_pose("sit_idle", 0, fade=0.3)
            elif r < 0.88:  # paw at something invisible
                self.face(random.choice((-1, 1)))
                yield from self.seq("swat", [(0, 0.2), (1, 0.16), (0, 0.2)], fade=0.15)
                self.set_pose("sit_idle", 0, fade=0.2)

    def task_loaf(self):
        """Lie down awake for a while, watching the world."""
        yield from self.to("sit")
        self.set_pose("crawl", 4, fade=0.4)
        self.posture = "lie"
        yield from self.wait(0.4)
        end = self.clock + random.uniform(6, 15)
        while self.clock < end:
            yield from self.wait(random.uniform(1.5, 3.5))
            self.set_pose("crawl", random.choice([0, 1, 4]), fade=0.4)
        yield from self.to("sit")

    def task_wander(self):
        p = self.platform
        m = 70 * self.s
        lo, hi = p.x1 + m, p.x2 - m
        if hi - lo < 40:
            yield from self.task_sit(3)
            return
        tx = self.x
        for _ in range(8):
            tx = clamp(self.x + random.choice((-1, 1)) * random.uniform(120, 650) * self.u, lo, hi)
            if abs(tx - self.x) > 60 * self.u:
                break
        gait = random.choices(["walk", "trot"], [5, 1])[0]
        yield from self.walk_to(tx, gait)
        if random.random() < 0.35:
            yield from self.wait(random.uniform(0.6, 1.6))

    def task_zoomies(self):
        lo, hi = self.platform.x1 + 80 * self.s, self.platform.x2 - 80 * self.s
        self.effects.mark(*self.head(), "!")
        for _ in range(random.randint(1, 3)):
            tx = clamp(self.x + random.choice((-1, 1)) * random.uniform(300, 900) * self.u, lo, hi)
            yield from self.walk_to(tx, random.choice(["run", "dash"]))
            self.set_pose("pounce", 4, fade=0.05)
            self.squash(0.1)
            yield from self.wait(random.uniform(0.25, 0.6))
        yield from self.task_sit(random.uniform(2, 4))

    def task_turn_away(self):
        """Turn around and gaze at your windows for a bit."""
        yield from self.to("sit")
        yield from self.seq("turn_away", [(1, 0.25), (2, 0.3), (3, 0.3)], fade=0.15)
        end = self.clock + random.uniform(4, 10)
        while self.clock < end:
            yield from self.wait(random.uniform(1.0, 2.5))
            self.set_pose("turn_away", random.choice([3, 4]), fade=0.3)
        yield from self.seq("turn_away", [(2, 0.3), (1, 0.25)], fade=0.15)
        self.set_pose("sit_idle", 0, fade=0.2)

    def task_stretch(self):
        yield from self.to("stand")
        self.face(random.choice((-1, 1)))
        yield from self.seq("stretch", [(0, 0.4), (1, 0.5), (2, 1.3), (1, 0.35), (3, 1.0)], fade=0.2)
        self.stand_pose()
        yield from self.wait(0.3)

    def task_yawn(self):
        yield from self.to("sit")
        yield from self.seq("yawn", [(0, 0.45), (2, 0.2), (1, 0.9), (2, 0.2), (3, 0.8), (4, 0.3)], fade=0.15)
        self.set_pose("sit_idle", 0, fade=0.25)
        yield from self.wait(0.4)

    def task_meow(self, text=None):
        yield from self.to("sit")
        self.effects.say(*self.head(), text or random.choice(SAY_CLICK))
        yield from self.seq("meow", [(0, 0.12), (1, 0.1), (2, 0.1), (3, 0.45), (2, 0.1), (1, 0.1), (0, 0.3)], fade=0.1)
        self.set_pose("sit_idle", 0, fade=0.2)
        yield from self.wait(0.5)

    def task_swat(self):
        yield from self.to("sit")
        self.face_cursor()
        for _ in range(random.randint(2, 4)):
            yield from self.seq("swat", [(0, 0.14), (1, 0.12), (2, 0.14), (3, 0.18), (2, 0.1)], fade=0.12)
        self.set_pose("sit_idle", 0, fade=0.2)
        yield from self.wait(0.5)

    def task_roll(self, hearts=False):
        yield from self.to("stand")
        self.set_pose("lie_tail", 0, fade=0.3)
        self.posture = "lie"
        yield from self.wait(0.45)
        end = self.clock + random.uniform(2.5, 5)
        k = 0
        while self.clock < end:
            self.set_pose("roll", [0, 1, 2, 1][k % 4], fade=0.18 if k == 0 else 0.12)
            k += 1
            if hearts or random.random() < 0.3:
                self.effects.heart(*self.head())
            yield from self.wait(0.32)
        self.set_pose("lie_tail", 0, fade=0.25)
        yield from self.wait(0.35)
        self.stand_pose()
        self.posture = "stand"
        yield from self.wait(0.3)

    def task_hunt(self):
        """Stalk an imaginary bug, wiggle, pounce."""
        p = self.platform
        bug = clamp(self.x + random.choice((-1, 1)) * random.uniform(180, 420) * self.u,
                    p.x1 + 60 * self.s, p.x2 - 60 * self.s)
        yield from self.hunt(lambda: bug)

    def hunt(self, target_fn, max_time=8.0):
        yield from self.to("stand")
        t0 = self.clock
        self.v_cur = 0
        while self.clock - t0 < max_time:
            tx = target_fn()
            dx = tx - self.x
            if abs(dx) < 120 * self.s:
                break
            if self.step_toward(tx - math.copysign(110 * self.s, dx), "sneak", 3) in ("arrived", "wall"):
                break
            yield
            if self.mode != "ground":
                return
        self.face(target_fn() - self.x)
        for k in range(random.randint(6, 10)):  # butt wiggle
            self.set_pose("wiggle", [0, 1, 2, 1][k % 4], fade=0.1 if k == 0 else 0)
            yield from self.wait(0.085)
        d = target_fn() - self.x
        T = 0.42
        self.launch(clamp(d / T, -900 * self.u, 900 * self.u), -GRAVITY * T / 2)
        while self.mode == "air":
            yield
        yield from self.wait(0.2)
        if random.random() < 0.5:
            yield from self.seq("swat", [(3, 0.15), (2, 0.12), (3, 0.15)], fade=0.15)
        self.stand_pose()

    def task_sleep(self, dur=None):
        yield from self.to("stand")
        # cats turn around a couple of times before settling
        for _ in range(2):
            self.dir *= -1
            yield from self.seq("walk", [(2, 0.16), (4, 0.16)], fade=0.12)
        yield from self.to("sit")
        if random.random() < 0.6:
            yield from self.task_yawn()
        self.face(random.choice((-1, 1)))
        yield from self.to("lie")
        self.sleeping = True
        try:
            idx = 0
            dur = dur or random.uniform(70, 240)
            end = self.clock + dur
            next_z = self.clock + 1.0
            next_shift = self.clock + random.uniform(35, 80)
            while self.clock < end or self.energy < 35 or (self.user_idle > 90 and self.clock < end + 900):
                if self.clock > next_z:
                    hx, hy = self.head()
                    self.effects.zzz(hx, hy * 0.75)
                    next_z = self.clock + random.uniform(1.5, 2.3)
                if self.clock > next_shift:  # shift position in sleep
                    idx = random.choice([i for i in range(6) if i != idx])
                    self.set_pose("sleep2", idx, fade=1.4)
                    next_shift = self.clock + random.uniform(35, 80)
                self.energy = min(100.0, self.energy + 0.45 * self.dt)
                yield
        finally:
            self.sleeping = False
        yield from self.wake_up()

    def wake_up(self, startled=False):
        self.sleeping = False
        if startled:
            self.effects.mark(*self.head(), "!")
            self.squash(0.12)
        yield from self.to("sit")
        yield from self.task_yawn()
        if random.random() < 0.8:
            yield from self.task_stretch()

    # -- climbing ----------------------------------------------------------
    def climb_targets(self):
        if self.platform is None:
            return []
        max_rise = 1100 * self.s
        out = []
        for p in self.world.ledges:
            rise = self.y - p.y
            if 50 * self.u < rise < max_rise:
                nearest = clamp(self.x, p.x1, p.x2)
                if abs(nearest - self.x) < 900 * self.u and p.x2 - p.x1 > 80 * self.s and not p.same(self.platform):
                    out.append(p)
        return out

    def task_climb(self):
        cands = self.climb_targets()
        if not cands:
            return
        p = random.choice(cands)
        m = 35 * self.s
        land_x = clamp(self.x + random.uniform(-200, 200) * self.u, p.x1 + m, p.x2 - m)
        side = random.choice((-1, 1))
        run_up = random.uniform(70, 160) * self.s
        lx = land_x - side * run_up
        here = self.platform
        lx = clamp(lx, here.x1 + 50 * self.s, here.x2 - 50 * self.s)
        if abs(lx - self.x) > 6:
            yield from self.walk_to(lx, "walk")
        if self.mode != "ground" or not here.same(self.platform):
            return
        # check the ledge is still there
        p = self.world.ledge_for(p.hwnd, land_x)
        if p is None:
            return
        self.face(land_x - self.x)
        self.set_pose("sit_idle", 0, fade=0.2)  # look up...
        self.posture = "sit"
        yield from self.wait(random.uniform(0.4, 0.9))
        for k in range(6):  # ...wiggle...
            self.set_pose("wiggle", [0, 1, 2, 1][k % 4], fade=0.12 if k == 0 else 0)
            yield from self.wait(0.09)
        self.set_pose("pounce", 0, fade=0.06)
        yield from self.wait(0.12)
        p = self.world.ledge_for(p.hwnd, land_x)
        if p is None:
            return
        rise = self.y - p.y
        apex = rise + random.uniform(35, 70) * self.s
        vy0 = -math.sqrt(2 * GRAVITY * apex)
        t = (-vy0 + math.sqrt(vy0 * vy0 - 2 * GRAVITY * rise)) / GRAVITY
        self.launch((land_x - self.x) / t, vy0)
        while self.mode == "air":
            yield
        yield from self.wait(0.3)
        if random.random() < 0.5:
            yield from self.task_sit(random.uniform(3, 8))

    def task_jump_down(self):
        p = self.platform
        if p is None or p.kind != "ledge":
            return
        edge_r = random.random() < 0.5
        tx = p.x2 - 12 * self.s if edge_r else p.x1 + 12 * self.s
        yield from self.walk_to(tx, "walk")
        if self.mode != "ground" or not p.same(self.platform):
            return
        self.face(1 if edge_r else -1)
        self.set_pose("pounce", 0, fade=0.15)  # peer down
        yield from self.wait(random.uniform(0.5, 1.2))
        self.launch(self.dir * random.uniform(160, 300) * self.u, -random.uniform(380, 520))
        while self.mode == "air":
            yield

    # -- interaction ---------------------------------------------------------
    def task_chase(self):
        hx, hy = self.head()
        self.effects.mark(hx, hy, "!")
        self.squash(0.1)
        yield from self.to("stand")
        end = self.clock + random.uniform(10, 20)
        last_move = self.clock
        while self.clock < end:
            c = self.cursor
            if self.cursor_speed > 150 * self.u:
                last_move = self.clock
            dx = c.x() - self.x
            above = self.y - c.y()
            if self.clock - last_move > 2.2:
                if abs(dx) < 500 * self.u and -40 < above < 110 * self.u:
                    yield from self.hunt(lambda: self.cursor.x())
                break
            if abs(dx) > 55 * self.s:
                gait = "run" if abs(dx) > 260 * self.s else "trot"
                if self.step_toward(c.x(), gait, 40 * self.s) == "wall":
                    self.stand_pose()
                yield
                continue
            self.v_cur = 0
            if 70 * self.u < above < 1000 * self.s and random.random() < 0.6:
                yield from self.jump_at(c.x(), c.y())
            else:
                self.posture = "sit"
                self.face(dx)
                yield from self.seq("swat", [(0, 0.11), (1, 0.09), (2, 0.11), (3, 0.13)], fade=0.1)
            if self.mode != "ground":
                return
        self.chase_cd = self.clock + random.uniform(20, 45)
        self.v_cur = 0
        yield from self.to("sit")
        self.set_pose("sit_idle", 0, fade=0.2)
        yield from self.wait(random.uniform(1, 2))

    def jump_at(self, cx, cy):
        self.face(cx - self.x)
        self.set_pose("pounce", 0, fade=0.06)
        yield from self.wait(0.14)
        reach = self.frame().h * 0.5
        rise = clamp(self.y - cy - reach, 40 * self.u, 1000 * self.s)
        self.launch(clamp((cx - self.x) * 2.2, -500, 500), -math.sqrt(2 * GRAVITY * rise))
        while self.mode == "air":
            yield
        yield from self.wait(0.15)

    def maybe_chase(self, dt):
        if (not self.settings.get("chase", True) or self.mode != "ground" or self.sleeping
                or not self.interruptible or self.task_name == "chase" or self.clock < self.chase_cd):
            return
        c = self.cursor
        above = self.y - c.y()
        if abs(c.x() - self.x) < 700 * self.u and -60 < above < 700 * self.u and self.cursor_speed > 1600 * self.u:
            prob = dt * 1.6 * (0.3 + self.energy / 100) * (0.4 if self.settings.get("calm") else 1.0)
            if random.random() < prob:
                self.begin(self.task_chase(), "chase")

    def task_purr(self):
        yield from self.to("sit")
        self.effects.say(*self.head(), "purr~", 1.6)
        self.set_pose("yawn", 3, fade=0.3)
        end = self.clock + random.uniform(2.2, 3.5)
        while self.clock < end:
            self.effects.heart(*self.head())
            yield from self.wait(0.38)
        self.set_pose("sit_blink", 5, fade=0.3)
        yield from self.wait(0.5)
        self.set_pose("sit_idle", 0, fade=0.3)
        yield from self.wait(0.6)

    def task_hop(self):
        hx, hy = self.head()
        self.effects.mark(hx, hy, "!")
        self.set_pose("pounce", 0, fade=0.05)
        yield from self.wait(0.08)
        self.launch(0, -random.uniform(600, 780) * math.sqrt(self.u))
        while self.mode == "air":
            yield
        yield from self.wait(0.3)
        yield from self.task_sit(random.uniform(2, 4))

    def task_annoyed(self):
        yield from self.to("stand")
        self.face(self.x - self.cursor.x())  # away from the pointer
        self.effects.say(*self.head(), "Hss!", 1.4)
        self.set_pose("wiggle", 2, fade=0.08)
        self.squash(0.12)
        yield from self.wait(0.6)
        p = self.platform
        tx = clamp(self.x + self.dir * random.uniform(400, 800) * self.u, p.x1 + 60 * self.s, p.x2 - 60 * self.s)
        yield from self.walk_to(tx, "run")
        yield from self.to("sit")
        yield from self.seq("turn_away", [(1, 0.2), (2, 0.25), (3, 4.0), (4, 3.0), (2, 0.3), (1, 0.2)], fade=0.15)
        self.set_pose("sit_idle", 0, fade=0.2)

    def task_wake(self, startled=True):
        yield from self.wake_up(startled)

    def task_come(self):
        """Tray 'Come here!': walk/run over to the pointer and say hi."""
        self.effects.say(*self.head(), "Mrrp!", 1.2)
        tx = self.cursor.x()
        if self.sleeping or self.posture == "lie":
            self.sleeping = False
            yield from self.to("sit")
        if self.platform is not None and self.platform.kind == "ledge":
            p = self.platform
            if not p.contains(tx):
                yield from self.walk_to(p.x2 + 20 if tx > self.x else p.x1 - 20, "trot")
                while self.mode == "air":
                    yield
        gait = "run" if abs(tx - self.x) > 400 * self.u else "trot"
        yield from self.walk_to(tx, gait, max_time=25, arrive=10)
        yield from self.task_meow("Meow!")
        yield from self.task_sit(random.uniform(3, 6))

    # public actions (tray menu)
    def call_over(self):
        if self.mode == "ground":
            self.begin(self.task_come(), "come")

    def play_now(self):
        if self.mode == "ground":
            self.chase_cd = 0
            self.sleeping = False
            self.begin(self.task_chase(), "chase")

    def nap_now(self):
        if self.mode == "ground" and not self.sleeping:
            self.begin(self.task_sleep(random.uniform(90, 200)), "sleep")

    def wake_now(self):
        if self.sleeping:
            self.begin(self.task_wake(False), "wake")

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = e.globalPosition()
            self.dragging = False
        elif e.button() == Qt.RightButton:
            self.menu_requested.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        gp = e.globalPosition()
        if self.press is not None and (e.buttons() & Qt.LeftButton):
            if not self.dragging and (gp - self.press).manhattanLength() > 7 * self.u:
                self.start_drag()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.dragging:
            self.end_drag()
        elif self.press is not None:
            self.on_click()
        self.press = None
        self.dragging = False

    def mouseDoubleClickEvent(self, e):
        # Qt turns the 2nd of two quick clicks into a double-click (instead of a
        # press). It still counts as a click, so rapid clicking reaches 5.
        if e.button() == Qt.LeftButton:
            self.press = None  # its release must not count a second time
            self.on_click(double=True)

    def start_drag(self):
        self.dragging = True
        self.begin(None, "held", False)
        self.sleeping = False
        self.mode = "held"
        self.platform = None
        self.ride = None
        self.posture = "stand"
        self.dir = self.dir or 1
        self.set_pose("pounce", 1, fade=0.1)
        fr = self.frame()
        self.grab_dy = fr.ay * 0.78
        self.vx = self.vy = 0.0
        self.swing = 0.0
        self.effects.say(*self.head(), random.choice(["Mrrp?!", "Mew!", "Hey!"]), 1.0)

    def update_held(self, dt):
        c = self.cursor
        tx, ty = float(c.x()), c.y() + self.grab_dy
        k = min(1.0, dt * 12)
        self.vx += ((tx - self.x) / dt - self.vx) * k
        self.vy += ((ty - self.y) / dt - self.vy) * k
        self.x, self.y = tx, ty
        target = clamp(-self.vx * 0.025, -38, 38)
        self.swing += (target - self.swing) * min(1.0, dt * 9)
        if abs(self.vx) > 150:
            new_dir = 1 if self.vx > 0 else -1
            if new_dir != self.dir:
                self.dir = new_dir
                self.set_pose("pounce", 1, fade=0.1)

    def end_drag(self):
        self.swing = 0.0
        vmax = 2400.0
        self.fall(clamp(self.vx, -vmax, vmax) * 0.8, clamp(self.vy, -vmax, vmax) * 0.8, "fall")
        self.task = None

    def on_click(self, double=False):
        if self.mode == "held":
            return
        now = self.clock
        self.clicks = [t for t in self.clicks if now - t < 2.5] + [now]
        n = len(self.clicks)
        if n >= 5:  # works mid-air too (e.g. a click made it hop); runs after landing
            self.clicks.clear()
            self.begin(self.task_annoyed(), "annoyed", interruptible=False)
            return
        if self.mode != "ground":
            return  # airborne clicks only count toward the 5
        if self.sleeping:
            if n == 1:  # stirs (small squash) with a "?", keeps snoozing
                self.squash(0.06)
                hx, hy = self.head()
                self.effects.mark(hx, hy, "?", None)
            else:
                self.begin(self.task_wake(True), "wake", interruptible=False)
            return
        if self.task_name in ("annoyed",):
            return
        if double:
            self.begin(self.task_roll(hearts=True), "roll", interruptible=False)
            return
        choice = random.choices(["purr", "meow", "swat", "hop", "roll", "blink"], [3, 3, 2, 1.5, 1.2, 2])[0]
        if choice == "blink":
            def blink():
                yield from self.to("sit")
                self.effects.heart(*self.head())
                yield from self.seq("sit_blink", [(0, 0.3), (5, 0.9), (0, 0.4)], fade=0.2)
                self.set_pose("sit_idle", 0, fade=0.25)
                yield from self.wait(0.5)
            self.begin(blink(), "blink", interruptible=False)
        else:
            self.begin(getattr(self, "task_" + choice)(), choice, interruptible=False)

    def update_petting(self, dt):
        """Rubbing = the pointer going back and forth over the cat.

        Uses the pointer position read every tick (not mouse events), so it also
        works over the cat's see-through pixels. A stroke is counted each time
        the pointer turns back after moving at least PET_MIN_STROKE.
        """
        self.pet_cd -= dt
        if (self.mode != "ground" or self.pet_cd > 0 or self.press is not None
                or self.task_name == "chase" or not self.pointer_over_cat()):
            self.rub_x, self.rub_dir = None, 0
            return
        x = self.cursor.x()
        if self.rub_x is None:
            self.rub_x = x
            return
        dx = x - self.rub_x
        if self.rub_dir == 0 or dx * self.rub_dir > 0:  # still going one way: track the far end
            if self.rub_dir == 0:
                if abs(dx) < PET_MIN_STROKE * self.u:
                    return
                self.rub_dir = 1 if dx > 0 else -1
            self.rub_x = x
            return
        if -dx * self.rub_dir < PET_MIN_STROKE * self.u:
            return  # small wobble back, not a stroke
        self.rub_dir, self.rub_x = -self.rub_dir, x
        self.pet_strokes = [t for t in self.pet_strokes if self.clock - t < PET_WINDOW] + [self.clock]
        if len(self.pet_strokes) < PET_STROKES:
            return
        self.pet_strokes = []
        self.pet_cd = 4.0
        if self.sleeping:
            for _ in range(3):
                self.effects.heart(*self.head())
        elif self.interruptible or self.task_name in ("sit", "blink"):
            self.begin(self.task_purr(), "purr", interruptible=False)

    def pointer_over_cat(self):
        """Is the pointer inside the cat's current frame box (plus a small margin)?"""
        fr = self.frame()
        m = 12 * self.u
        left = self.x - fr.ax - m
        top = self.y - fr.ay - m
        c = self.cursor
        return left <= c.x() <= left + fr.w + 2 * m and top <= c.y() <= self.y + m
