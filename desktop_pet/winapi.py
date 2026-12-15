"""Thin ctypes wrappers around the Win32 calls the cat needs.

All coordinates are physical pixels (Qt high-DPI scaling is disabled in
main.py so Qt and Win32 agree on coordinates).
"""
import ctypes
from ctypes import wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
kernel32 = ctypes.WinDLL("kernel32")


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wt.DWORD)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
for _f in ("IsWindowVisible", "IsIconic", "IsZoomed", "IsWindow", "GetWindowTextLengthW"):
    getattr(user32, _f).argtypes = [wt.HWND]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetForegroundWindow.restype = wt.HWND
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HMONITOR
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
user32.GetDpiForSystem.restype = wt.UINT
kernel32.GetTickCount.restype = wt.DWORD
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_NOOWNERZORDER = 0x1, 0x2, 0x10, 0x200
MONITOR_DEFAULTTONEAREST = 2

SHELL_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland",
    "XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow",
    "ForegroundStaging", "MultitaskingViewFrame", "TaskListThumbnailWnd",
}


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def is_cloaked(hwnd):
    v = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    return v.value != 0


def window_rect(hwnd):
    """Visible frame bounds (without the invisible resize borders on Win10/11)."""
    r = RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                    ctypes.byref(r), ctypes.sizeof(r)) != 0:
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def window_usable(hwnd):
    """Still a window a cat could be standing on?"""
    return (user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd)
            and not user32.IsIconic(hwnd) and not user32.IsZoomed(hwnd)
            and not is_cloaked(hwnd))


def top_level_windows():
    out = []

    @WNDENUMPROC
    def cb(h, _):
        out.append(h)
        return True

    user32.EnumWindows(cb, 0)
    return out  # z-order, topmost first


def _subtract(segs, a, b):
    res = []
    for s, e in segs:
        if b <= s or a >= e:
            res.append((s, e))
            continue
        if a > s:
            res.append((s, a))
        if b < e:
            res.append((b, e))
    return res


def window_ledges(own_hwnds, min_len=90):
    """Exposed top edges of normal application windows: [(hwnd, y, x1, x2)].

    Walks windows in z-order; parts of a title bar that are covered by a
    window higher up are cut away so the cat never stands on hidden edges.
    """
    occluders = []
    ledges = []
    for h in top_level_windows():
        if not h or h in own_hwnds:
            continue
        if not user32.IsWindowVisible(h) or user32.IsIconic(h) or is_cloaked(h):
            continue
        cls = class_name(h)
        if cls in ("Progman", "WorkerW"):
            break  # desktop reached: nothing below matters
        ex = user32.GetWindowLongPtrW(h, GWL_EXSTYLE)
        if ex & WS_EX_TRANSPARENT:
            continue  # click-through overlays
        l, t, r, b = window_rect(h)
        if r - l < 4 or b - t < 4:
            continue
        titled = user32.GetWindowTextLengthW(h) > 0
        if (ex & WS_EX_LAYERED) and not titled:
            continue  # invisible helper/overlay windows
        if (titled and cls not in SHELL_CLASSES and not (ex & WS_EX_TOOLWINDOW)
                and not user32.IsZoomed(h) and r - l >= 220 and b - t >= 120):
            segs = [(l + 6, r - 6)]
            for (ol, ot, orr, ob) in occluders:
                if ot <= t + 2 < ob:
                    segs = _subtract(segs, ol, orr)
            for s, e in segs:
                if e - s >= min_len:
                    ledges.append((h, t, s, e))
        occluders.append((l, t, r, b))
    return ledges


def raise_topmost(hwnd):
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)


def foreground_fullscreen_rect(own_hwnds):
    """Monitor rect if the foreground app is fullscreen (game, video, slides)."""
    h = user32.GetForegroundWindow()
    if not h or h in own_hwnds:
        return None
    if class_name(h) in SHELL_CLASSES:
        return None
    r = RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    mon = user32.MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return None
    m = mi.rcMonitor
    if r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom:
        return (m.left, m.top, m.right, m.bottom)
    return None


def user_idle_seconds():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def system_dpi_scale():
    try:
        return user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0


def set_no_activate(hwnd):
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
