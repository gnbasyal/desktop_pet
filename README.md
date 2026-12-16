# Desktop Pet 🐾

A little animated pet that lives on your Windows screen. The current pet is a **white cat**.

The white cat walks, trots, and gets the zoomies.
It also stretches, yawns, meows, rolls over, stalks invisible bugs, and naps on your taskbar.
It chases your mouse pointer and jumps onto the title bars of your open windows.
The pet always stays on top, has no window or taskbar button, never takes keyboard focus, and clicks pass straight through the transparent parts.

## Run

* **Without Python:** double-click `dist\DesktopPet.exe`. It's a single file, so you can copy it anywhere or give it to someone.
* **With Python** (needs `pip install pyside6`): double-click `DesktopPet.pyw`.

The menu opens from the tray icon or by right-clicking the pet.
From there you can call the pet over, start a play session, put it down for a nap, give it a name (shown at the top of that menu), change the size, toggle the cursor chasing, window climbing, calm mode, and hiding during fullscreen apps, set it to start with Windows, or quit.

## Interacting (white cat)

| You do | The cat does |
|---|---|
| Click | Purrs with hearts, meows, swats at you, hops in surprise, or rolls over |
| Double-click | Rolls onto its back |
| Click while it sleeps | One click and it stirs in its sleep with a little “?”. Click again and it wakes, yawns, and stretches |
| Click 5× quickly | “Hss!”: it storms off and sulks with its back to you |
| Rub the mouse back and forth over it | Purrs, with hearts |
| Drag | It gets picked up, dangles and swings, and you can throw it |
| Whip the mouse around nearby | It chases the pointer, swats, jumps at it, and when it stops, stalks it, wiggles, and pounces |
| Move a window it's sitting on | It rides along. Minimize or close the window and it drops down |
| Leave the PC | It gets sleepy and naps until you're back |

## Project layout

| Path | What it is |
|---|---|
| `desktop_pet/` | The app: window and behaviours (`cat.py`), physics world (`world.py`), sprites, effects, Win32 helpers, tray (`main.py`) |
| `assets/pets/<pet_id>/` | One folder per pet: `frames/`, `animations.json`, `icon.ico`, `pet.json` (display name) |
| `tools/extract_sprites.py` | Cuts a pet's frames out of its sprite sheets |
| `tools/simulate.py` | Smoke test: runs every behaviour against a fake clock |

## Rebuilding

* **Re-extract the white cat's frames** (needs `pillow numpy scipy`):
  `python tools\extract_sprites.py "<folder with the sprite sheets>" white_cat`.
  The sheet file names and the frame-to-animation mapping live in the `PETS` table at the top of the script.
* **Rebuild the exe:** run `build_exe.bat`.
* **Smoke test:** `python tools\simulate.py <output folder>`.

Settings are stored in `%APPDATA%\DesktopPet\settings.json`. The `"pet"` key selects which pet folder to load, and defaults to `white_cat`.
