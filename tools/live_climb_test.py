"""Live test: open a window, make the pet jump onto it, move it, minimise it."""
import ctypes
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
from PIL import ImageGrab  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from desktop_pet.main import DesktopPetApp  # noqa: E402

OUT = sys.argv[1]
app = QApplication(sys.argv)
sm = DesktopPetApp(app)
cat = sm.cat
import traceback
_orig_fall = cat.fall
_orig_land = cat.land


def dbg_fall(*a, **k):
    st = traceback.extract_stack(limit=3)[0]
    print(f"  FALL from {st.name}:{st.lineno} args={a} {k} plat={cat.platform} x={cat.x:.0f} y={cat.y:.0f}", flush=True)
    return _orig_fall(*a, **k)


def dbg_land(p, x):
    print(f"  LAND on {p} x={x:.0f}", flush=True)
    return _orig_land(p, x)


cat.fall = dbg_fall
cat.land = dbg_land
win = QLabel("  Ledge test window  ")
win.setWindowTitle("Ledge test")
win.setGeometry(650, 620, 800, 300)
win.show()
user32 = ctypes.windll.user32


def state(tag):
    print(f"{tag:10s} mode={cat.mode:6s} task={cat.task_name:10s} plat={cat.platform} "
          f"x={cat.x:.0f} y={cat.y:.0f} pose={cat.pose[:2]}", flush=True)


def shot(tag):
    state(tag)
    ImageGrab.grab(bbox=(300, 380, 1800, 1080)).save(os.path.join(OUT, f"climb_{tag}.png"))


def climb():
    cat.world.refresh_ledges()
    print("ledges:", cat.world.ledges)
    cat.x = 600.0
    cat.begin(cat.task_climb(), "climb", interruptible=False)


def move_win():
    win.move(win.x() + 200, win.y() - 120)


def minimise():
    user32.ShowWindow(int(win.winId()), 6)


plan = [(2500, climb), (3500, lambda: state("t3.5")), (5000, lambda: shot("on")),
        (6500, lambda: cat.begin(cat.task_sit(20), "sit", False)),
        (7000, move_win), (7600, lambda: shot("moved")),
        (8500, minimise), (8750, lambda: shot("falling")), (10500, lambda: shot("landed")),
        (11000, app.quit)]
for ms, fn in plan:
    QTimer.singleShot(ms, fn)
app.exec()
