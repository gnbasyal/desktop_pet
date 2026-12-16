"""Desktop Pet: app entry point, tray menu, settings, autostart."""
import json
import os
import sys

# Work in physical pixels so Qt and Win32 window coordinates agree.
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"

from PySide6.QtCore import QDir, QLockFile, Qt  # noqa: E402
from PySide6.QtGui import QAction, QActionGroup, QCursor, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu, QSystemTrayIcon  # noqa: E402

from .cat import Cat, SIZES  # noqa: E402
from .sprites import SpriteBank  # noqa: E402
from .world import World  # noqa: E402

APP_NAME = "DesktopPet"
DEFAULT_PET = "white_cat"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULTS = {"pet": DEFAULT_PET, "size": "medium", "chase": True, "climb": True, "calm": False, "hide_fullscreen": True}
NAME_MAX = 24  # longest name the user can give their pet


def resource_dir():
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets")


def pet_dir(pet_id):
    """Folder holding one pet's frames, animations.json, icon.ico and pet.json."""
    d = os.path.join(resource_dir(), "pets", pet_id)
    if not os.path.isfile(os.path.join(d, "animations.json")):
        d = os.path.join(resource_dir(), "pets", DEFAULT_PET)
    return d


def pet_info(directory):
    try:
        with open(os.path.join(directory, "pet.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def settings_path():
    d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DesktopPet")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "settings.json")


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            with open(settings_path()) as fh:
                self.update(json.load(fh))
        except (OSError, ValueError):
            pass

    def set(self, k, v):
        self[k] = v
        try:
            with open(settings_path(), "w") as fh:
                json.dump(dict(self), fh, indent=1)
        except OSError:
            pass


# -- start with Windows -----------------------------------------------------
def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "DesktopPet.pyw")
    return f'"{pyw}" "{script}"'


def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


class DesktopPetApp:
    def __init__(self, app):
        self.app = app
        self.settings = Settings()
        self.pet_dir = pet_dir(self.settings.get("pet", DEFAULT_PET))
        self.pet_id = os.path.basename(self.pet_dir)
        self.pet_name = pet_info(self.pet_dir).get("name", "Pet")
        self._naming = False
        self.bank = SpriteBank(self.pet_dir)
        self.world = World()
        self.cat = Cat(self.bank, self.world, self.settings, self.pet_name)

        self.icon = QIcon(self.bank.icon_pixmap(64))
        app.setWindowIcon(self.icon)
        self.menu = self.build_menu()
        self.tray = QSystemTrayIcon(self.icon)
        self.tray.setToolTip(f"{self.pet_name} 🐾")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_tray)
        self.tray.show()
        self.cat.menu_requested.connect(lambda pos: self.menu.popup(pos))
        self.cat.start()

    def build_menu(self):
        m = QMenu()
        self.title_action = m.addAction(self.menu_title())
        self.title_action.setEnabled(False)
        m.addSeparator()
        m.addAction("Come here!", self.cat.call_over)
        m.addAction("Play with me (chase the pointer)", self.cat.play_now)
        self.nap_action = m.addAction("Nap time", self.toggle_nap)
        m.addSeparator()
        self.name_action = m.addAction(self.name_action_text(), self.ask_name)

        size_menu = m.addMenu("Size")
        grp = QActionGroup(size_menu)
        for name in SIZES:
            a = QAction(name.capitalize(), size_menu, checkable=True)
            a.setChecked(self.settings["size"] == name)
            a.triggered.connect(lambda _=False, n=name: self.set_size(n))
            grp.addAction(a)
            size_menu.addAction(a)

        def toggle(label, key):
            a = QAction(label, m, checkable=True)
            a.setChecked(bool(self.settings.get(key)))
            a.toggled.connect(lambda v: self.settings.set(key, v))
            m.addAction(a)

        toggle("Chase my mouse pointer", "chase")
        toggle("Climb onto windows", "climb")
        toggle("Calm mode (less zooming around)", "calm")
        toggle("Hide during fullscreen apps", "hide_fullscreen")
        self.auto_action = QAction("Start with Windows", m, checkable=True)
        self.auto_action.setChecked(autostart_enabled())
        self.auto_action.toggled.connect(set_autostart)
        m.addAction(self.auto_action)
        m.addSeparator()
        m.addAction("Say goodbye (quit)", self.app.quit)
        m.aboutToShow.connect(self.refresh_menu)
        return m

    def refresh_menu(self):
        self.nap_action.setText("Wake up" if self.cat.sleeping else "Nap time")
        self.title_action.setText(self.menu_title())
        self.name_action.setText(self.name_action_text())

    # -- the name the user gave their pet (only shown in the menu) -----------
    def custom_name(self):
        names = self.settings.get("names")
        name = names.get(self.pet_id) if isinstance(names, dict) else None
        return " ".join(name.split())[:NAME_MAX] if isinstance(name, str) else ""

    @staticmethod
    def menu_text(text):
        return text.replace("&", "&&")  # a lone '&' would become a keyboard shortcut

    def menu_title(self):
        return self.menu_text(f"{self.custom_name() or self.pet_name} 🐾")

    def name_action_text(self):
        name = self.custom_name()
        return self.menu_text(f"Rename {name}…") if name else "Give me a name…"

    def ask_name(self):
        if self._naming:
            return
        self._naming = True
        try:
            dlg = QInputDialog()
            dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            dlg.setWindowIcon(self.icon)
            dlg.setWindowTitle(f"Name your {self.pet_name}")
            dlg.setLabelText(f"Name (up to {NAME_MAX} characters, leave empty to remove):")
            dlg.setTextValue(self.custom_name())
            edit = dlg.findChild(QLineEdit)
            if edit is not None:
                edit.setMaxLength(NAME_MAX)
            if not dlg.exec():
                return
            name = " ".join(dlg.textValue().split())[:NAME_MAX]
            old = self.settings.get("names")
            names = dict(old) if isinstance(old, dict) else {}
            if name:
                names[self.pet_id] = name
            else:
                names.pop(self.pet_id, None)
            self.settings.set("names", names)
            self.refresh_menu()
        finally:
            self._naming = False

    def toggle_nap(self):
        if self.cat.sleeping:
            self.cat.wake_now()
        else:
            self.cat.nap_now()

    def set_size(self, name):
        self.settings.set("size", name)
        self.cat.apply_size(name)

    def on_tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.cat.call_over()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Desktop Pet")
    lock = QLockFile(QDir.temp().absoluteFilePath("desktop_pet.lock"))
    if not lock.tryLock(100):
        return 0  # already running
    _ = DesktopPetApp(app)
    rc = app.exec()
    lock.unlock()
    return rc


if __name__ == "__main__":
    sys.exit(main())
