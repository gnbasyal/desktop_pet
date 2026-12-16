"""Headless-ish smoke test: drive the cat through every behaviour with a fake
clock, exercise clicks/drag/throw/petting, and save rendered snapshots."""
import os
import random
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from desktop_pet.main import Settings, pet_dir  # noqa: E402
from desktop_pet.cat import Cat  # noqa: E402
from desktop_pet.sprites import SpriteBank  # noqa: E402
from desktop_pet.world import World  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
random.seed(3)
app = QApplication(sys.argv)
settings = Settings()
bank = SpriteBank(pet_dir("white_cat"))
world = World()
cat = Cat(bank, world, settings)
cat.world.own.add(int(cat.winId()))

fake_ms = [0]
cat.elapsed.elapsed = lambda: fake_ms[0]
cursor = [QPoint(500, 500)]
import desktop_pet.cat as catmod  # noqa: E402
catmod.QCursor.pos = staticmethod(lambda: cursor[0])

snaps = []


def step(n=1, ms=16):
    for _ in range(n):
        fake_ms[0] += ms
        cat.tick()


def snap(label):
    img = QImage(cat.W, cat.H, QImage.Format_ARGB32)
    img.fill(QColor(70, 110, 160))
    cat.render(img)
    snaps.append((label, img))


errors = 0


def run(label, fn, seconds):
    global errors
    try:
        fn()
        frames = int(seconds / 0.016)
        for i in range(frames):
            step()
            if i in (frames // 3, 2 * frames // 3):
                snap(f"{label} {cat.pose[0]}#{cat.pose[1]}")
        print(f"ok   {label:12s} mode={cat.mode} posture={cat.posture} task={cat.task_name} "
              f"pose={cat.pose} y={cat.y:.0f} plat={cat.platform}")
    except Exception:
        errors += 1
        print(f"FAIL {label}")
        traceback.print_exc()


print("floors:", world.floors)
run("drop-in", lambda: None, 2.5)
for name in ["sit", "wander", "turn_away", "stretch", "yawn", "meow", "swat", "roll", "hunt",
             "loaf", "zoomies", "sleep", "purr", "hop", "annoyed", "come", "chase", "climb", "jump_down"]:
    def go(name=name):
        if name == "sleep":
            cat.begin(cat.task_sleep(6), "sleep")
        elif name == "climb":
            from desktop_pet.world import Platform
            world.ledges = [Platform("ledge", cat.y - 300, cat.x - 200, cat.x + 300, hwnd=0)]
            world.refresh_ledges = lambda: None
            catmod.winapi.window_usable = lambda h: True
            catmod.winapi.window_rect = lambda h: (0, 0, 10, 10)
            cat.begin(cat.task_climb(), "climb")
        else:
            cat.begin(getattr(cat, "task_" + name)(), name)
    if name == "chase":
        cursor[0] = QPoint(int(cat.x + 400), int(cat.y - 20))
    run(name, go, 9 if name not in ("sleep", "annoyed", "chase") else 16)

# chase trigger by fast cursor motion
cat.begin(cat.task_sit(30), "sit")
cat.chase_cd = 0
for i in range(200):
    cursor[0] = QPoint(int(cat.x + 300 * ((i // 20) % 2 * 2 - 1)), int(cat.y - 30))
    step()
print("chase triggered by fast pointer:", cat.task_name)

# click reactions, rapid clicks, sleeping clicks, drag & throw, petting
for label, fn in [
    ("click", lambda: cat.on_click()),
    ("5 clicks", lambda: [cat.on_click() for _ in range(5)]),
    ("dblclick", lambda: cat.mouseDoubleClickEvent(type("E", (), {"button": lambda s: catmod.Qt.LeftButton})())),
]:
    cat.mode = "ground" if cat.mode != "air" else cat.mode
    step(60)
    run(label, fn, 6)

LEFT_DBL = type("E", (), {"button": lambda s: catmod.Qt.LeftButton})()


def rapid_clicks():
    # 5 fast real clicks arrive from Qt as click, double-click, click, double-click, click
    for k in range(5):
        cat.on_click() if k % 2 == 0 else cat.mouseDoubleClickEvent(LEFT_DBL)
        step(8)
    assert cat.task_name == "annoyed", f"5 fast clicks gave {cat.task_name!r}, not 'annoyed'"


cat.begin(cat.task_sit(30), "sit")
step(60)
run("5 fast clicks", rapid_clicks, 6)


def clicks_while_hopping():
    cat.begin(cat.task_hop(), "hop")
    step(12)
    assert cat.mode == "air", "hop should be airborne"
    rapid_clicks()
    while cat.mode != "ground":
        step()
    step(60)
    assert cat.task_name == "annoyed", f"after landing: {cat.task_name!r}"


cat.begin(cat.task_sit(30), "sit")
step(200)
run("5 clicks mid-hop", clicks_while_hopping, 6)


def fall_asleep():
    cat.begin(cat.task_sleep(30), "sleep")
    for _ in range(3000):
        if cat.sleeping:
            return
        step()
    raise AssertionError("cat never fell asleep")


step(200)
fall_asleep()
run("sleep-dblclick", lambda: cat.mouseDoubleClickEvent(LEFT_DBL), 0.1)  # 1st of the pair: stirs


def sleep_double():
    assert cat.task_name == "sleep" and cat.sleeping, "single click should not wake it"
    cat.mouseDoubleClickEvent(LEFT_DBL)  # 2nd of the pair: wakes
    assert cat.task_name == "wake", f"double-click on sleeper gave {cat.task_name!r}"


run("sleep-dbl-wakes", sleep_double, 8)

step(200)
fall_asleep()
step(200)  # let the clicks above expire (2.5 s window)
run("sleep-click1", cat.on_click, 1)
run("sleep-click2", cat.on_click, 8)


def drag():
    cat.start_drag()
    for i in range(40):
        cursor[0] = QPoint(int(cat.x + 25), int(cat.y - 400 - i * 6))
        step()
    snap("held")
    cat.end_drag()


run("drag+throw", drag, 4)


def rub(strokes, amp, steps_per_stroke=10, ms=16):
    """Move the fake pointer back and forth over the cat's middle."""
    cy = int(cat.y - cat.frame().h * 0.5)
    for k in range(strokes * steps_per_stroke):
        ph = (k % (2 * steps_per_stroke)) / steps_per_stroke  # 0..2: there and back
        off = amp * (ph if ph <= 1 else 2 - ph) - amp / 2
        cursor[0] = QPoint(int(cat.x + off), cy)
        step(1, ms)


def calm_sit():
    cursor[0] = QPoint(int(cat.x + 600), int(cat.y - 300))  # pointer well away
    step(300)  # petting cooldown expires
    cat.begin(cat.task_sit(30), "sit")
    step(80)


def pet():
    calm_sit()
    rub(5, 40)  # 5 strokes of 40 px, ~6 strokes/s
    assert cat.task_name == "purr", f"rubbing gave {cat.task_name!r}, not 'purr'"


def pet_slow():
    calm_sit()
    rub(5, 30, steps_per_stroke=8, ms=50)  # gentle: 30 px strokes, 2.5/s, at the idle 50 ms tick
    assert cat.task_name == "purr", f"gentle rubbing gave {cat.task_name!r}"


def pass_over():
    calm_sit()
    y = int(cat.y - cat.frame().h * 0.5)
    for k in range(60):  # one sweep across the cat, as when just moving the mouse past
        cursor[0] = QPoint(int(cat.x - 300 + k * 10), y)
        step()
    assert cat.task_name == "sit", f"a single pass gave {cat.task_name!r}"


def jitter():
    calm_sit()
    rub(12, 6)  # tiny 6 px wobble, e.g. a resting hand
    assert cat.task_name == "sit", f"jitter gave {cat.task_name!r}"


def pet_sleeping():
    calm_sit()
    fall_asleep()
    n_hearts = sum(p.kind == "heart" for p in cat.effects.items)
    rub(5, 50)
    hearts = sum(p.kind == "heart" for p in cat.effects.items)
    assert cat.sleeping and cat.task_name == "sleep", "rubbing should not wake it"
    assert hearts >= n_hearts + 3, "rubbing a sleeper should show hearts"


def chase_not_hijacked():
    calm_sit()
    cat.play_now()
    step(30)
    rub(6, 40)  # playing: wiggling the pointer near the cat must stay a chase
    assert cat.task_name == "chase", f"chase became {cat.task_name!r}"


for label, fn in [("petting", pet), ("pet-gentle", pet_slow), ("pass-over", pass_over), ("jitter", jitter),
                  ("pet-asleep", pet_sleeping), ("chase-kept", chase_not_hijacked)]:
    run(label, fn, 1)
cursor[0] = QPoint(int(cat.x + 600), int(cat.y - 300))

# free-running brain for a simulated 20 minutes
try:
    seen = set()
    for i in range(int(20 * 60 / 0.033)):
        fake_ms[0] += 33
        cat.tick()
        seen.add(cat.task_name)
    print("free-run tasks seen:", sorted(seen), "energy", round(cat.energy))
except Exception:
    errors += 1
    traceback.print_exc()

# contact sheet of snapshots
cols = 6
w, h = snaps[0][1].width(), snaps[0][1].height()
sheet = QImage(cols * w, ((len(snaps) + cols - 1) // cols) * (h + 14), QImage.Format_ARGB32)
sheet.fill(QColor(30, 30, 30))
p = QPainter(sheet)
for i, (label, img) in enumerate(snaps):
    x, y = (i % cols) * w, (i // cols) * (h + 14)
    p.drawImage(x, y + 14, img)
    p.setPen(QColor(255, 255, 0))
    p.drawText(x + 3, y + 11, label)
p.end()
sheet.save(os.path.join(OUT, "sim_snaps.png"))
print("errors:", errors)
sys.exit(1 if errors else 0)
