"""Win32 SendInput wrapper for ordinary desktop input."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
# Declare pointer-sized Win32 signatures explicitly for 64-bit HWND safety.
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
_last_game_hwnd = None
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYUP = 0x0002
MOUSE_MOVE = 0x0001
RIGHTDOWN = 0x0008
RIGHTUP = 0x0010
VK_W = 0x57
VK_CTRL = 0x11
VK_SPACE = 0x20
VK_S = 0x53
ULONG_PTR = wintypes.WPARAM


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", U)]


def _send(event):
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def key_down(vk):
    _send(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk)))


def key_up(vk):
    _send(INPUT(type=INPUT_KEYBOARD,
                ki=KEYBDINPUT(wVk=vk, dwFlags=KEYUP)))


def mouse_move_relative(dx, dy=0):
    if dx or dy:
        _send(INPUT(type=INPUT_MOUSE,
                    mi=MOUSEINPUT(dx, dy, dwFlags=MOUSE_MOVE)))


def right_click():
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dwFlags=RIGHTDOWN)))
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dwFlags=RIGHTUP)))


def release_all():
    for vk in (VK_W, VK_CTRL, VK_SPACE, VK_S):
        try:
            key_up(vk)
        except Exception:
            pass
    try:
        _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dwFlags=RIGHTUP)))
    except Exception:
        pass


def _window_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value.lower()


def _is_supported_game_title(title):
    """Match common Minecraft Java and supported client window titles."""
    normalized = (title or "").strip().casefold()
    return (
        "minecraft" in normalized
        or "lwjgl" in normalized
        or "lunar client" in normalized
    )


def _is_game_window(hwnd):
    if not hwnd or not user32.IsWindowVisible(hwnd):
        return False
    return _is_supported_game_title(_window_title(hwnd))


def list_minecraft_windows():
    """Return visible Minecraft/LWJGL windows with stable HWND handles."""
    matches = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if _is_game_window(hwnd):
            title = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, title, len(title))
            matches.append({"hwnd": hwnd, "title": title.value})
        return True

    user32.EnumWindows(visit, 0)
    return matches


def _find_minecraft_window():
    matches = list_minecraft_windows()
    return matches[0]["hwnd"] if matches else None


def connect_minecraft_window(hwnd=None):
    """Remember and focus a selected Minecraft window; no process injection."""
    global _last_game_hwnd
    if hwnd is None:
        hwnd = _find_minecraft_window()
    if not hwnd or not user32.IsWindow(hwnd) or not _is_game_window(hwnd):
        return False
    _last_game_hwnd = hwnd
    user32.ShowWindow(hwnd, 5)
    user32.SetForegroundWindow(hwnd)
    return minecraft_is_foreground()


def minecraft_window_info():
    """Describe the currently foreground Minecraft window, if any."""
    hwnd = user32.GetForegroundWindow()
    if not _is_game_window(hwnd):
        return None
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, len(buf))
    return {"hwnd": hwnd, "title": buf.value}


def minecraft_is_foreground():
    global _last_game_hwnd
    hwnd = user32.GetForegroundWindow()
    if _is_game_window(hwnd):
        _last_game_hwnd = hwnd
        return True
    return False


def focus_last_minecraft_window():
    """Focus the last known game window, or discover it if not cached yet."""
    global _last_game_hwnd
    if not _last_game_hwnd or not user32.IsWindow(_last_game_hwnd):
        _last_game_hwnd = _find_minecraft_window()
    if not _last_game_hwnd:
        return False
    user32.ShowWindow(_last_game_hwnd, 5)  # SW_SHOW
    user32.SetForegroundWindow(_last_game_hwnd)
    return minecraft_is_foreground()
