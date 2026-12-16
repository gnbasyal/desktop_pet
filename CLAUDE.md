# CLAUDE.md: Desktop Pet

This file is the project's memory. Read it fully before changing anything. It records what the project is, how it works, every decision the user made, and what is left to do.
All paths here are relative to the folder that contains this file, so the project can be moved anywhere.
**Keep this file up to date when you change the project.**

---

## 1. What this is

**Desktop Pet** is a Windows desktop companion. An animated pixel-art pet lives on the user's screen.
The only pet so far is a **White Cat**. It walks, runs, jumps, sleeps on the taskbar, stretches, plays, climbs onto window title bars, chases the mouse pointer, and reacts to clicks, dragging, and petting.

- It always stays on top, has a transparent background, no visible app window, and no taskbar button.
- It never takes keyboard focus. Clicks on its transparent pixels pass through to whatever is underneath.
- The deliverable is **`dist/DesktopPet.exe`**, a single file that needs no Python. The user intends to **give it to someone as a gift**; the folder was originally called `secret_santa`.
  Verified: the exe runs from an empty folder with Python removed from PATH. It bundles Python 3.12, PySide6/Qt, the VC++ runtime DLLs, all 115 frames, and the icon.
- Stack: **Python 3.12 + PySide6 (Qt 6.12)**. Win32 calls go through `ctypes`. The exe is packaged with **PyInstaller** (onefile, windowed).

## 2. User decisions and preferences (follow these)

1. **No crossfading between frames.** This is an explicit user request.
   - The user found blended transitions weird and dizzying, and prefers a crisp, low-fps, old-flipbook look.
   - `Cat.set_pose()` always hard-cuts. It still accepts a `fade=` argument, but ignores it, so the behaviour scripts didn't need changing.
   - Do not reintroduce crossfades.
   - Posture changes still go through real in-between frames (see §6). Screen movement, the landing squash, sleep breathing, and the particles stay smooth.
   - I offered to also make screen movement step at about 12 fps for a fuller retro feel. The user hasn't answered; don't do it unless asked.
2. **No "Smudge" anywhere in the code.**
   - The original cat is the user's real cat, Smudge, but the app must stay pet-agnostic.
   - The app is called **"Desktop Pet"** and the current pet **"White Cat"**.
   - Future pets (other cats, dogs, …) are planned, so keep the code generic and per-pet.
   - **Do not rename or edit the user's own folders**: `smude_cat_sprite_sheet/` (sic), `smudge_cat_pictures/`, `prompts/`. They are source material, not code.
3. **Never interrupt the user's work.** No focus stealing, no sounds, and low CPU (about 1% of one core when idle). The pet hides during fullscreen apps. Calm mode reduces activity.
4. **Before handing over anything meant for another person** (the exe), verify it standalone.
5. **The pet's name is cosmetic only.** The user can name the pet (tray menu → "Give me a name…" / "Rename …").
   - The name must have **no effect on the pet itself**. It only replaces the title line at the top of the right-click/tray menu.
   - The tooltip, window title, speech bubbles and behaviour keep using the pet type name from `pet.json` ("White Cat").
   - Names are stored per pet (`names` in settings), at most 24 characters, whitespace collapsed; an empty name removes it.
6. **Hand pointer is on hold.** Don't re-add a custom pointer unless the user asks. They may find or make their own hand art (see §9.12).

## 3. Quick commands

Run from the project root (Windows; both Git Bash and PowerShell were available).

| Task | Command |
|---|---|
| Run from source (no console) | double-click `DesktopPet.pyw`, or `pythonw DesktopPet.pyw` |
| Run from source (see errors) | `python -X faulthandler -m desktop_pet` |
| Smoke test (all behaviours, fake clock) | `python tools/simulate.py <output dir>`. Must print `errors: 0`; writes `sim_snaps.png` |
| Live climb, ride and fall test (real window) | `python tools/live_climb_test.py <output dir>`. Stop any running pet first (single-instance lock) |
| Re-extract white-cat frames | `python tools/extract_sprites.py smude_cat_sprite_sheet white_cat` |
| Debug segmentation of a sheet | `python tools/debug_overlay.py <sheet.png> <out.png>` (run from `tools/`) |
| Build the exe | `build_exe.bat` → `dist/DesktopPet.exe` (about 46 MB). It deletes `build/` afterwards; `DesktopPet.spec` is regenerated output and can be deleted |
| Stop the running pet | tray menu → "Say goodbye (quit)", or `taskkill /IM DesktopPet.exe /F` (exe) |

**Dependencies.**
- The app needs `pip install pyside6`.
- The tools also need `pillow numpy scipy`.
- Building needs `pyinstaller`.
- Versions used: PySide6 6.12.1, Python 3.12.2. On the original machine Python was at `C:\Python312`.

**Rebuilding.** After changing app code, rebuild the exe, because the user runs the exe.
A running instance holds a single-instance lock (`%TEMP%/desktop_pet.lock`), so kill it before launching the new one.

## 4. Project layout

```
CLAUDE.md                 this file
README.md                 user-facing readme (run / interact / rebuild)
DesktopPet.pyw            source launcher (adds root to sys.path, calls desktop_pet.main.main)
build_exe.bat             PyInstaller onefile build; bundles assets/pets/** ; icon = white_cat icon
dist/DesktopPet.exe       the shippable single-file app
desktop_pet/              the application package
  main.py                 entry: QApplication, single-instance lock, Settings, tray menu, autostart, pet loading
  cat.py                  class Cat(QWidget): window, rendering, physics, behaviour "brain", input handling
  world.py                Platform + World: floors (taskbar tops / screen bottoms) and window ledges
  sprites.py              SpriteBank: loads a pet's frames, caches scaled + mirrored QPixmaps, icon
  effects.py              particles: hearts, Zzz, "!"/"?" marks, music notes, speech bubbles
  winapi.py               ctypes Win32: window enumeration/ledges, topmost, fullscreen detection, idle time, DPI
  __main__.py             `python -m desktop_pet`
assets/pets/<pet_id>/     one folder per pet (currently only white_cat)
  frames/<anim>_<n>.png   extracted RGBA frames (115 for white_cat)
  animations.json         {anim: {facing: L|R|F, frames: [{file, ax, ay, w, h}]}}
  icon.ico                tray/exe icon (generated by the extractor)
  pet.json                {"name": "White Cat"} (display name for tray, menu, window title)
tools/
  segment.py              sprite-sheet background removal + frame boxes (shared)
  extract_sprites.py      PETS table (sheet files + frame→animation mapping) → assets/pets/<id>/
  debug_overlay.py        draws detected frame boxes / mask on a sheet
  simulate.py             headless behaviour smoke test with fake clock + fake cursor
  live_climb_test.py      opens a real window, makes the pet climb, ride and fall
smude_cat_sprite_sheet/   USER'S source sprite sheets (2 PNGs, 1536×1024). Don't rename
smudge_cat_pictures/      USER'S photos of their real cat (1–4.jpg); not used by code
prompts/                  USER'S prompts: how the sheets were generated (ChatGPT) and the original build request
```

Generated settings live at `%APPDATA%/DesktopPet/settings.json`.
The keys are `pet` (default `white_cat`), `size` (small/medium/large/huge), `chase`, `climb`, `calm`, `hide_fullscreen`, and `names` (`{pet_id: name}`, only present once the user names a pet). The user picked **large**.
Start-with-Windows writes `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\DesktopPet`, and is off unless the user ticks it in the tray.

## 5. Architecture

### Coordinates and DPI
- `main.py` sets `QT_ENABLE_HIGHDPI_SCALING=0` before Qt loads. Qt therefore works in **physical pixels**, which match Win32 rects and `QCursor.pos()`.
- The sprite scale is `SIZES[size] * system_dpi_scale()` (`GetDpiForSystem()/96`). `SIZES = small .36, medium .48, large .66, huge .9` of the native sheet pixels.
- Mixed-DPI multi-monitor setups are not specially handled.

### The pet window (`Cat` in cat.py)
- Window flags: frameless, `WindowStaysOnTopHint`, `Qt.Tool` (no taskbar button), `WindowDoesNotAcceptFocus`, `WA_TranslucentBackground`, `WA_ShowWithoutActivating`.
- After `show()`, `winapi.set_no_activate()` adds `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`.
- Qt translucent windows are layered, so **transparent pixels are click-through**. This was verified with `WindowFromPoint`.
- The window is small, about `1.25*max_frame_w + 110u` by `1.3*max_frame_h + 80u`, and **moves with the pet**. The pet's feet sit at window `(W/2, H - pad)`. `reposition()` maps the pet's `(x, y)` (feet, in global pixels) to the window position.
- `raise_topmost()` re-asserts `HWND_TOPMOST` every ~1.5 s, so the pet stays above the taskbar.
- **Adaptive frame rate:** the timer runs at 16 ms while busy (moving, airborne, held, squashing, or in chase/zoomies/hunt/annoyed) and at 50 ms otherwise.
  It repaints only when the pose, position or swing changes, or while particles are active or the cat is sleep-breathing. CPU went from 7.5% to about 1% with this.
- Rendering: `paintEvent` draws the current frame at its anchor `(ax, ay)` (feet), applying squash/stretch, sleep breathing (y ±2.8%), and the swing rotation while held (pivot at about 78% of the height). Particles are drawn relative to the feet.

### World and platforms (world.py, winapi.py)
- **Floors:** one per screen. Each floor sits at `availableGeometry().bottom`, which is the top edge of the taskbar ("sleeping on the taskbar").
  Floors are refreshed every 3 s, **keeping the same objects if the geometry is unchanged**. This matters: tasks compare platforms. Use `Platform.same()`, never `is`, for ledges.
- Walking across adjacent screens moves onto the next floor; the outer edges of the whole desktop act as walls.
- **Ledges:** the exposed top edges of normal app windows.
  - `winapi.window_ledges()` walks `EnumWindows` in z-order. It keeps titled, non-tool, non-maximized windows at least 220×120 in size, uses the DWM extended frame bounds, and subtracts the parts covered by windows above.
  - It skips cloaked, minimized, `WS_EX_TRANSPARENT`, and untitled layered windows, and stops at Progman/WorkerW.
  - `World.refresh_ledges()` also requires about 70 px of head-room below the screen top. It runs every 0.8 s.
- **Riding:** while on a ledge, each tick re-reads that window's rect. If the window moved, the pet moves with it. If the window becomes unusable (minimized, maximized, closed, cloaked), the ledge is removed from the cache and the pet falls. If the refresh finds the ledge covered, the pet hops off.

### Physics
- Gravity is 3000 px/s² and terminal speed is 2600.
- `mode` is one of `ground`, `air`, or `held`.
- **Landing** (`World.landing`) checks only while descending, using the first platform crossed. If the pet is below all platforms it snaps to the nearest floor. The pet bounces off the desktop edges and can't go above the screen top.
- On landing: `pounce` frame 4 (crouch), a squash, a `land_hold` of about 0.14–0.44 s, then posture `stand`.
- **`fall(..., keep_task=False)`** is the subtle part:
  - When support vanishes externally (ledge gone, floor changed, start of a drag), the current behaviour is dropped and sleeping is cleared. Otherwise a cat might stand up "asleep".
  - Falls initiated by a behaviour (`launch()`, walking off an edge in `ground_move`) pass `keep_task=True`. The script pauses while airborne and resumes after landing.
- **Held:** the pet follows the cursor and swings by horizontal velocity. On release it's thrown with the smoothed velocity × 0.8.

### Behaviour "brain" (generator scripts)
- Each behaviour is a generator method `task_*` that `yield`s once per tick. Helpers: `wait(t)`, `seq(anim, [(idx, dur), ...])`, `to(posture)`, `walk_to(x, gait)`, `step_toward()`, `hunt(target_fn)`, `jump_at()`, `wake_up()`.
- `begin(gen, name, interruptible)` swaps the script and `close()`s the old one, so its `finally` runs. For example, `task_sleep` clears `self.sleeping`.
- `run_task()` runs only when grounded and not in a landing hold. When a script ends, `choose_next()` picks the next behaviour by weighted random choice:
  - Weights: sit 24, wander 24 (12 in calm), turn_away 4, stretch 4, yawn 3, meow 2, swat 4, roll 3, hunt 5, loaf 4.
  - zoomies 4 only if energy > 50 and not calm; climb 9 if climbing is enabled and targets exist; jump_down 9 when on a ledge; sleep `1 + 0.7·max(0, 60 − energy)`.
  - On a ledge: no zoomies and half wander.
  - User idle more than 120 s (`GetLastInputInfo`): sleep +40 and no zoomies. Energy below 18 forces sleep.
  - The last task's weight ×0.3.
- **Energy:** drains at 0.05/s awake, plus extra while running; sleep regains 0.45/s.
  A sleep lasts 70–240 s, longer while energy is below 35, and up to +15 min while the user is away.
- **Postures:** `stand`, `sit`, `lie`. `to()` steps through in-between frames:
  - stand ↔ sit via `walk_to_sit` 0/1 then `sit_idle` 0.
  - sit → lie via `crawl` 4 then `sleep2`.
  - lie → sit via `crawl` 4 then `sit_idle`.
- **Gaits** (anim, frames, native stride/cycle, native speed): walk (walk, 120 px/s), trot (walk, 210), run (run, 640), dash (run2 frames 0–5, 600), sneak (48), crawl (40). Speeds are multiplied by the sprite scale.
  The animation phase advances by **distance travelled / stride**, so the feet stay in sync with the movement. Acceleration and deceleration are eased.
- **Behaviours:**
  - `sit`: blinks, looks around, slow "love blink", small shifts, invisible paw swats.
  - `loaf`, `wander`, `zoomies`, `turn_away` (stares at your windows), `stretch`, `yawn`, `meow` (speech bubble), `swat`, `roll` (belly-up, hearts).
  - `hunt`: sneak, butt-wiggle, pounce.
  - `sleep`: circles twice, maybe yawns, lies down, breathes, shows Zzz, shifts its sleep pose every 35–80 s, then wakes with a yawn and usually a stretch.
  - `climb`: walks to a run-up spot, wiggles, crouches, then makes a ballistic jump onto a ledge, aiming slightly above the ledge's height.
  - `jump_down`, `chase`, `purr`, `hop`, `annoyed`, `wake`, `come`.
- **Mouse chase trigger:** awake, interruptible, chase cooldown over, cursor within 700 px horizontally and up to 700 px above, and cursor speed over 1600 px/s. Random chance per tick.
  - Chase lasts 10–20 s: run or trot to the pointer, swat it or jump at it.
  - If the pointer rests for 2.2 s near floor level, the cat stalks and pounces on it.
  - Cooldown is 20–45 s afterwards.
- **Input** (only on the pet's opaque pixels):
  - Click: a random choice of purr, meow, swat, hop, roll, or love-blink.
  - 5 clicks within 2.5 s: `annoyed` ("Hss!", runs away, sulks with its back turned).
    - Clicks count even while airborne (a click may make it hop); airborne clicks do nothing else, and the annoyed script runs after landing.
    - **Qt delivers the 2nd of two quick clicks as `mouseDoubleClickEvent`, not a press.** So 5 fast clicks arrive as click, double, click, double, click. `mouseDoubleClickEvent` therefore calls `on_click(double=True)`, which counts toward the 5 (and toward waking a sleeper) and only rolls if nothing else applies.
  - Click while asleep: the 1st click makes it stir (a small procedural squash, no ear frames exist) with a "?", the 2nd wakes it startled.
  - Double-click: roll with hearts (unless it's asleep, annoyed, or the click completes a 5-click burst).
  - Drag more than 7 px: pick up. (Mouse tracking is off; move events only matter while the left button is held.)
  - Right-click: the tray menu.
  - Rubbing (`update_petting`, called every tick): the pointer going **back and forth horizontally** over the cat's frame box (+12 px margin). It uses the polled `QCursor.pos()`, not mouse events, so it works over see-through pixels. A stroke = the pointer turning back after moving ≥ `PET_MIN_STROKE` (12 px × DPI); `PET_STROKES` (3) strokes within `PET_WINDOW` (2 s) → purr with hearts (only hearts if asleep; it doesn't wake). 4 s cooldown. Ignored while held, airborne, mid-click, or during `chase` (so wiggling the pointer while playing stays a chase). A single pass across the cat or a tiny wobble doesn't count.
- **Tray menu:** title line (the user's name for the pet, else the pet type name), Come here!, Play with me (chase), Nap time / Wake up, Give me a name… / Rename …, Size ▸, the toggles (chase, climb, calm, hide during fullscreen, start with Windows), and quit. A left-click on the tray icon means "Come here!".

### Sprites (sprites.py)
- `SpriteBank(pet_dir)` loads `animations.json`. `set_scale(s)` pre-scales every frame with smooth transformation and builds mirrored copies (with the anchor mirrored too).
- `needs_flip(anim, dir)`: native facing `L` flips when moving right, `R` flips when moving left, and `F` never flips.
- `FACING_OVERRIDE = {"swat": "R"}` because the swat poses lean right.

## 6. Sprite extraction pipeline (tools/)

The source sheets are **AI-generated** by ChatGPT (see `prompts/`). Despite the prompt, they are **not** grid-aligned and **not** transparent.
They have a grey gradient background (lum about 100–190) with a dark vignette in sheet 2's top-right, frames of varying size, and a 2 px dark outline (lum below about 90) around white fur.

**segment.py: `sprite_mask(rgb)`**
1. Local background estimate: a normalized Gaussian blur (σ 18) of the luminance, ignoring pixels within 10 px of bright fur. The background residual std is only about 3–4.
2. Barriers = fur (`lum > max(bg+30, 190)`, or pinkish ears/nose) **or** outline (`lum < bg − 28`), followed by a **binary closing (3×3, 2 iterations) to seal outline gaps**. Without the closing, the flood leaked into grey far-legs and collars.
3. Flood-fill the background from the image border through non-barrier pixels. The mask is the complement, opened once, with holes filled.

**`components()` and `group_rows()`:**
- Components of at least 1500 px are frames. Small bits within 14 px attach to the nearest frame.
- Pieces that overlap horizontally by more than 60% with a vertical gap under 12 px are **merged** (a head split from its body at the collar), **but only if the merged height is under 175 px**. Without that cap, a sitting cat was merged with the sleeping cat below it.
- Frames are grouped into rows by vertical centre (tolerance 60) and sorted by x.
- Verified frame counts per row: sheet A 8,8,7,9,9,9,7; sheet B 6,8,7,6,6,7,8,9.

**extract_sprites.py:**
- Crops each frame using only its own component labels.
- Removes background-coloured pixels on the outer ring and gives the remaining outer ring alpha 200.
- **Normalizes sheet scale**: sheet B ×1.1498, from the median idle-sit height.
- **Registers frames within each animation**: horizontal offset by maximum mask overlap against frame 0, bottom-aligned. That sets the anchor `ax`; `ay` is the bottom (feet).
- Writes the frames, `animations.json`, and `icon.ico` (from `sit_idle_0`).
- It is deterministic. Re-running it reproduced all 115 frames byte for byte.

**White-cat animation table** (`PETS["white_cat"]["anims"]`; sheet A = "White Cat Pixel Art Sprite Sheet-1.png", B = "Pixel Art White Cat Animation Sprite Sheet-2.png").

| anim | src (sheet,row,cols) | facing | notes / how the app uses it |
|---|---|---|---|
| sit_idle | A0, 0–7 | F | base sitting pose = frame 0; **frame 4 = blink**; 1,2,5,6 small shifts |
| sit_blink | B0, 0–5 | F | frame 5 = eyes closed (slow "love blink", after purr) |
| walk | A1, 0–7 | L | walk/trot cycle |
| walk2 | B1, 0–6 | L | unused alternative walk |
| walk_to_sit | B1, 6–7 | L | 0 = standing pose ("stand_pose"), 1 = sitting profile; posture transition |
| run | A2, 0–6 | L | gallop loop (run gait) |
| run2 | B2, 0–6 | R | dash gait uses frames 0–5 only; frame 6 is a landing crouch |
| turn_away | A3, 0–4 | F | front → ¾ → back views (3,4 back view, tail differs) |
| sleep | A3, 5–8 | L | unused (inconsistent sizes); sleep2 is used instead |
| sleep2 | B4, 0–5 | L | sleeping curled; shifts between frames rarely, breathing done procedurally |
| pounce | A4, 0–4 | R | 0 crouch, 1 rising (also the **held/dangling** pose), 2 flight, 3 descending, 4 landing crouch |
| swat | A4, 5–8 | F→R | sitting paw swats (play) |
| stretch | A5, 0–3 | R | front stretch, deeper, eyes-closed bliss, rear stretch |
| yawn | A5, 4–8 | F | 0 look down, 1 big yawn, 2 yawn, **3 eyes closed content (purr face)**, 4 sit |
| sneak | A6, 0–6 | R | stalking walk |
| sit_look | B3, 0–5 | F | looking around while sitting (2 = paw raised) |
| leap | B5, 0–6 | R | unused alternative pounce |
| roll | B6, 0–2 | R | belly-up rolling |
| lie_tail | B6, 3 | R | lying, tail up (into/out of roll) |
| butt_up | B6, 4 | L | unused |
| wiggle | B6, 5–7 | L | crouched butt-wiggle before pounce / jump |
| meow | B7, 0–3 | F | mouth opening |
| crawl | B7, 4–8 | L | low lying "loaf"; **frame 4 = lie-down transition** |

## 7. Adding a new pet (planned future work)

1. Put the sheets in some folder. Add an entry to `PETS` in `tools/extract_sprites.py`: sheet file names, `scale_ref` row, `icon` anim, and the anim table. Use `debug_overlay.py` to read the row/col indices.
2. Run `python tools/extract_sprites.py <sheet folder> <pet_id>`. Then add `assets/pets/<pet_id>/pet.json` with `{"name": "..."}`.
3. Select the pet with the `"pet"` key in settings. A tray "Pet" picker doesn't exist yet.
4. **Caveat:** `desktop_pet/cat.py` is still **cat-specific**. It uses cat animation names (`sit_idle`, `pounce`, `walk_to_sit`, `sleep2`, `crawl`, …) and cat sounds ("Meow!", "Mrrp?", "Hss!", "purr~").
   A different pet needs either its own behaviour module, or a refactor that moves the anim-name mapping, sounds, and gaits into `pet.json` / the manifest.
   This refactor was suggested to the user but not done.

## 8. Verification done (and gaps)

**Verified:**
- `simulate.py`: every task, click, 5-click, double-click, sleeping clicks, drag and throw, petting, the fast-pointer chase trigger, and a simulated 20-minute free run, with `errors: 0`.
- Live on the user's machine:
  - Window styles: topmost, layered, noactivate, toolwindow. The pet window never becomes the foreground window, and transparent pixels are click-through.
  - The cat lands, sits, and sleeps on the taskbar.
  - `live_climb_test.py`: it jumped onto a window, rode it when the window moved, and fell when the window was minimized.
- CPU is about 1% while idle.
- The exe runs standalone from an empty folder with no Python on PATH.

**Not verified:**
- Real physical mouse dragging of the live pet. Clicks were verified once by posting window messages (5-click fix); dragging only through the simulation, to avoid hijacking the user's cursor.
- Walking across monitors live. The machine has 2 monitors: a secondary at x −1920..0 and the primary at 0..1920, with the taskbar on the primary.
- Mixed-DPI setups.
- How the unsigned exe behaves on other PCs (SmartScreen warning; possible antivirus false positives).

## 9. History (what was built, in order)

1. Analysed the two sprite sheets. Built the segmentation (fixing outline-gap leaks and head/body splits) and the frame extraction with scale normalization and anchor registration. 115 frames, 23 animations.
2. Built the PySide6 app: the always-on-top click-through pet window, the floor and window-ledge world, physics, generator-based behaviours, particles, the tray menu, settings, start-with-Windows, single instance, and fullscreen hiding.
3. Fixed a climb bug (platform identity broken by the floor refresh), a stale-ledge re-landing after minimize, and the dark-glyph particles. Added the adaptive frame rate (7.5% → 1% CPU).
4. Packaged the single-file exe with PyInstaller.
5. **User request:** removed all crossfading, for the flipbook look.
6. **User request:** removed all "Smudge" naming. Renamed the package `smudge/` to `desktop_pet/` and the launcher and exe to `DesktopPet`. Moved the assets to per-pet `assets/pets/white_cat/` with `pet.json`. The extractor now takes the sheet folder as an argument and has a `PETS` table. Migrated the settings folder to `%APPDATA%/DesktopPet`.
7. **User question:** is the exe alone enough to give away? Yes. Verified standalone, and documented the SmartScreen, keep-in-a-permanent-folder, and Windows 10/11 64-bit caveats.
8. **User report:** a Slack screen share loaded forever while the pet was running, and worked after quitting it (starting the pet after the share began was fine). The code was reviewed and **no obvious bug was found**: the pet only reads other windows' info, re-asserts its own topmost, and uses no capture APIs, hooks or blocking calls. Cause not established; nothing was changed. Next step if it recurs: reproduce, then isolate (chase/climb off, asleep, window vs whole-screen share).
9. **User request:** pet naming (see §2.5), in `main.py` (`ask_name`, `custom_name`, `menu_title`). Tested with a scripted dialog against a scratch `APPDATA`; exe rebuilt and verified standalone.
10. **User report:** "click 5 times" never worked. Cause: each double-click cleared the click counter (and a hop made later clicks not count). Fixed as described in §5 Input. `simulate.py` now feeds the real Qt sequence (click/double alternating), clicks mid-hop, and double-clicks on a sleeper; it also waits until the cat is really asleep before the sleeping-click tests (they used to run before it lay down). Also verified by posting real `WM_LBUTTONDOWN/UP` messages to a test window (no cursor movement).
11. **User report:** rubbing never worked. The old rule (450 px of hover motion, decaying 1.5/s, only counted over opaque pixels) needed ~675 px/s sustained over a sprite only 54 px wide (sitting, medium), and the old sim test never asserted the purr (it peaked at 318/450). Replaced with back-and-forth stroke detection (§5 Input). `simulate.py` now asserts: rubbing → purr (also gentle rubbing at the real 50 ms idle tick), a single pass and jitter → nothing, rubbing a sleeper → hearts without waking, rubbing during chase → still chase. Idle CPU unchanged (old vs new measured the same; sitting varies 0.2–2.7% with blinks).
12. **Tried and reverted:** a hand pointer while interacting (poke on click, grab while dragging, open hand while rubbing). First Qt's built-in hands, then Kenney's CC0 Cursor Pixel Pack (side-view tiles #0178/#0175/#0177). The user found neither coherent with the cat, so it was reverted to commit `409c9aa`; they may provide their own art later. Notes for a redo: `QWidget.setCursor` only applies over the cat's opaque pixels (layered window), so the petting hand flickers over gaps unless the cat's box is painted with alpha 1/255 while petting (verified with `WindowFromPoint`); `Cat.cursor` is the pointer position and shadows `QWidget.cursor()`; ship images via `--add-data` in `build_exe.bat`.

## 10. Working notes for the next Claude

- This is a git repository (branch `main`). Don't commit unless asked.
- After code changes: run `simulate.py` (expect `errors: 0`), then rebuild with `build_exe.bat`. Kill the running `DesktopPet.exe` first, and relaunch it afterwards if the user had it running.
- Write test output to a scratch/temp directory, not the project.
- Keep the user's preferences in §2. When something new is decided, add it to §2 and §9.
