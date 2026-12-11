import sys


def position_is_visible(left: int, top: int) -> bool:
    """True if a window placed at (left, top) would have its title bar on a
    connected screen. Rough check; on non-Windows systems it always says yes."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        metric = ctypes.windll.user32.GetSystemMetrics
        x, y = metric(76), metric(77)   # top-left of the virtual desktop
        w, h = metric(78), metric(79)   # size of the virtual desktop
    except Exception:
        return True
    px, py = left + 100, top + 15       # a point on the title bar
    return x <= px < x + w and y <= py < y + h

def get_window_bounds(title: str) -> dict | None:
    """Windows only: the real position/size of the window with this title, in the
    same logical units Flet uses. Returns None if it can't be read."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsZoomed.argtypes = [wintypes.HWND]

        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return None
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None

        # If this process is DPI-aware, Windows reports physical pixels while
        # Flet uses logical ones, so convert. (Unaware processes already get
        # logical values.)
        scale = 1.0
        try:
            awareness = ctypes.c_int()
            ctypes.windll.shcore.GetProcessDpiAwareness(0, ctypes.byref(awareness))
            if awareness.value != 0:
                user32.GetDpiForWindow.argtypes = [wintypes.HWND]
                scale = user32.GetDpiForWindow(hwnd) / 96.0
        except Exception:
            pass

        return {
            "left": round(rect.left / scale),
            "top": round(rect.top / scale),
            "width": round((rect.right - rect.left) / scale),
            "height": round((rect.bottom - rect.top) / scale),
            "maximized": bool(user32.IsZoomed(hwnd)),
            "minimized": bool(user32.IsIconic(hwnd)),
        }
    except Exception:
        return None