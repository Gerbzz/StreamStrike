"""Real Windows x64 live GUI end-to-end smoke test & visual verification suite for StreamStrike.

Exercises the actual staged/built StreamStrike.exe -> bin/64bit/obs64.exe + obs.dll
(with Rust streamstrike_fader.lib linked) in a completely isolated NTFS-junction sandbox
so %APPDATA%\\obs-studio and %APPDATA%\\StreamStrike are never touched.

Coverage:
  1. Binary brand hygiene (zero obsproject.com Help/About/Discord/log-upload/patreon/analyzer
     endpoints in obs64.exe, zero leftover .pdb files, build-manifest.json SHA-256 parity)
  2. Launcher readiness check (--streamstrike-launcher-check) & CLI CRUD + export-obs round-trip
  3. Real `.streamstrike` file-association import (--streamstrike-import-check + negative error test)
     AND STREAMSTRIKE_CONFIG_DIR precedence over portable_mode.txt
  4. Live GUI launch -> clean "StreamStrike 33.0.7" titlebar (zero "OBS" leak), native Windows 11
     dark titlebar check, PWDS Dark Studio auto-seeding, empty-state capture
  5. Live Scene/Source CRUD + Rust fader audio sweep (IEC/dB volume, mute, monitor) + VU meter capture
  6. Keyboard-only Tab focus ring sweep capture
  7. Live Help Menu, About StreamStrike dialog, and Settings -> Appearance dialog captures
  8. Studio Mode dual Preview/Program + transition duration + Transition-to-Program capture
  9. Bounded local recording round-trip (3.5s active capture + finalized MKV verified via ffprobe)
 10. Direct GUI launch with `.streamstrike` argument verifying live Game/Monitor/Voice import
 11. PWDS Light Studio theme launch, light titlebar verification, and "PWDS LIGHT STUDIO" capture
 12. Clean exit code 0 & zero stock OBS profile contamination check
"""
from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import wave
import zlib

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = Path(r"C:\Dev\apps\StreamStrike")

# --- Win32 interop for real window inspection, keyboard/mouse input, and screenshot capture ---
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
dwmapi = getattr(ctypes.windll, "dwmapi", None)
shcore = getattr(ctypes.windll, "shcore", None)

if shcore is not None:
    try:
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        pass

SW_RESTORE = 9
WM_CLOSE = 0x0010
SRCCOPY = 0x00CC0020
BI_RGB = 0
DIB_RGB_COLORS = 0
DWMWA_EXTENDED_FRAME_BOUNDS = 9
PW_RENDERFULLCONTENT = 2
ASFW_ANY = 0xFFFFFFFF
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_MENU = 0x12
VK_DOWN = 0x28

user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
user32.AllowSetForegroundWindow.restype = wintypes.BOOL
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


def send_vk(vk: int, hold_s: float = 0.04) -> None:
    down = INPUT(type=INPUT_KEYBOARD)
    down.u.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
    up = INPUT(type=INPUT_KEYBOARD)
    up.u.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold_s)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def send_alt_key(vk: int, hold_s: float = 0.05) -> None:
    alt_down = INPUT(type=INPUT_KEYBOARD)
    alt_down.u.ki = KEYBDINPUT(wVk=VK_MENU, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
    k_down = INPUT(type=INPUT_KEYBOARD)
    k_down.u.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
    k_up = INPUT(type=INPUT_KEYBOARD)
    k_up.u.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    alt_up = INPUT(type=INPUT_KEYBOARD)
    alt_up.u.ki = KEYBDINPUT(wVk=VK_MENU, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(alt_down), ctypes.sizeof(INPUT))
    time.sleep(0.03)
    user32.SendInput(1, ctypes.byref(k_down), ctypes.sizeof(INPUT))
    time.sleep(hold_s)
    user32.SendInput(1, ctypes.byref(k_up), ctypes.sizeof(INPUT))
    time.sleep(0.03)
    user32.SendInput(1, ctypes.byref(alt_up), ctypes.sizeof(INPUT))


def click_screen_pos(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    down = INPUT(type=INPUT_MOUSE)
    down.u.ki = KEYBDINPUT()
    down.u.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=0)
    up = INPUT(type=INPUT_MOUSE)
    up.u.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(0.04)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def find_window_by_pid(pid: int) -> tuple[int | None, str]:
    found: list[tuple[int, str]] = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        win_pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        if win_pid.value == pid:
            title = get_window_title(hwnd)
            if title:
                rect = RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                if (rect.right - rect.left) >= 600 and (rect.bottom - rect.top) >= 400:
                    found.append((hwnd, title))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    if found:
        return found[0]
    return None, ""


def find_dialog_for_pid(pid: int, exclude_hwnd: int, timeout_s: float = 5.0) -> tuple[int | None, str]:
    deadline = time.time() + timeout_s
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    while time.time() < deadline:
        found: list[tuple[int, str]] = []

        def callback(hwnd, _lparam):
            if hwnd == exclude_hwnd or not user32.IsWindowVisible(hwnd):
                return True
            win_pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
            if win_pid.value == pid:
                title = get_window_title(hwnd)
                rect = RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                if title and (rect.right - rect.left) >= 260 and (rect.bottom - rect.top) >= 180:
                    found.append((hwnd, title))
            return True

        user32.EnumWindows(EnumWindowsProc(callback), 0)
        if found:
            return found[0]
        time.sleep(0.15)
    return None, ""


def find_child_obs_pid(launcher_pid: int) -> int | None:
    """Locate the running obs64.exe child process spawned directly by our StreamStrike.exe launcher."""
    ps_cmd = (
        f"Get-CimInstance Win32_Process -Filter \"Name='obs64.exe' AND ParentProcessId={launcher_pid}\" | "
        "Select-Object -First 1 -ExpandProperty ProcessId"
    )
    out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_cmd], text=True, stderr=subprocess.DEVNULL).strip()
    return int(out) if out.isdigit() else None


def get_visible_window_rect(hwnd: int, *, min_w: int = 240, min_h: int = 160) -> RECT:
    rect = RECT()
    if dwmapi is not None:
        try:
            hr = dwmapi.DwmGetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(DWMWA_EXTENDED_FRAME_BOUNDS),
                ctypes.byref(rect),
                ctypes.sizeof(rect),
            )
            if hr == 0 and (rect.right - rect.left) >= min_w and (rect.bottom - rect.top) >= min_h:
                return rect
        except Exception:
            pass
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect


def force_focus_window(hwnd: int, *, topmost: bool = True) -> None:
    """Deterministically bring a StreamStrike window to the foreground even when another app has focus."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    fg_hwnd = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
    tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
    user32.AllowSetForegroundWindow(ASFW_ANY)
    attached_fg = bool(fg_tid and fg_tid != cur_tid and user32.AttachThreadInput(cur_tid, fg_tid, True))
    attached_tgt = bool(
        tgt_tid and tgt_tid != cur_tid and tgt_tid != fg_tid and user32.AttachThreadInput(cur_tid, tgt_tid, True)
    )
    try:
        if topmost:
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetActiveWindow(hwnd)
    finally:
        if attached_tgt:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)


def park_cursor_neutral(hwnd: int) -> None:
    """Move mouse cursor away from titlebar window buttons so captures never show stray caption hover."""
    r = get_visible_window_rect(hwnd, min_w=240, min_h=160)
    user32.SetCursorPos(int(r.left + 8), int(r.bottom - 8))


def position_and_focus_window(hwnd: int, width: int = 1440, height: int = 900) -> None:
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.MoveWindow(hwnd, 60, 40, width, height, True)
    force_focus_window(hwnd, topmost=True)
    park_cursor_neutral(hwnd)


def find_visible_popups_for_pid(pid: int, main_hwnd: int, main_rect: RECT) -> list[tuple[int, RECT]]:
    """Find visible Qt popup menus/overlays belonging to the same StreamStrike process."""
    found: list[tuple[int, RECT]] = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if hwnd == main_hwnd or not user32.IsWindowVisible(hwnd):
            return True
        win_pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        if win_pid.value != pid:
            return True
        r = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        pw = r.right - r.left
        ph = r.bottom - r.top
        if pw < 40 or ph < 24:
            return True
        if r.right <= main_rect.left or r.left >= main_rect.right or r.bottom <= main_rect.top or r.top >= main_rect.bottom:
            return True
        found.append((hwnd, r))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    # EnumWindows returns top-to-bottom Z-order; composite bottom-to-top
    found.reverse()
    return found


def encode_png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")


def _print_window_to_dc(screen_dc: int, hwnd: int, width: int, height: int) -> tuple[int, int, int, bool]:
    dc = gdi32.CreateCompatibleDC(screen_dc)
    bmp = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    old_bmp = gdi32.SelectObject(dc, bmp)
    ok = bool(user32.PrintWindow(hwnd, dc, PW_RENDERFULLCONTENT))
    return dc, bmp, old_bmp, ok


def capture_window_png(
    hwnd: int,
    out_path: Path,
    *,
    min_w: int = 640,
    min_h: int = 400,
    keep_topmost: bool = False,
    promote_focus: bool = True,
    composite_pid: int | None = None,
) -> tuple[int, int]:
    """Capture the exact visible DWM frame via occlusion-resistant PrintWindow(PW_RENDERFULLCONTENT)."""
    if promote_focus:
        force_focus_window(hwnd, topmost=True)
    elif user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    time.sleep(0.24)

    full_rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(full_rect))
    vis_rect = get_visible_window_rect(hwnd, min_w=min_w, min_h=min_h)
    fw = full_rect.right - full_rect.left
    fh = full_rect.bottom - full_rect.top
    width = vis_rect.right - vis_rect.left
    height = vis_rect.bottom - vis_rect.top
    if width < min_w or height < min_h or fw < min_w or fh < min_h:
        # Recover if the window was transiently minimized or mid-restore after closing a modal dialog
        user32.ShowWindow(hwnd, SW_RESTORE)
        if min_w >= 640:
            user32.MoveWindow(hwnd, 60, 40, 1440, 900, True)
        force_focus_window(hwnd, topmost=True)
        time.sleep(0.45)
        user32.GetWindowRect(hwnd, ctypes.byref(full_rect))
        vis_rect = get_visible_window_rect(hwnd, min_w=min_w, min_h=min_h)
        fw = full_rect.right - full_rect.left
        fh = full_rect.bottom - full_rect.top
        width = vis_rect.right - vis_rect.left
        height = vis_rect.bottom - vis_rect.top
    if width < min_w or height < min_h or fw < min_w or fh < min_h:
        raise RuntimeError(f"Window dimensions unexpectedly small: vis={width}x{height}, full={fw}x{fh}")

    crop_x = max(0, min(fw - width, vis_rect.left - full_rect.left))
    crop_y = max(0, min(fh - height, vis_rect.top - full_rect.top))

    screen_dc = user32.GetDC(0)
    full_dc = None
    full_bmp = None
    full_old = None
    out_dc = gdi32.CreateCompatibleDC(screen_dc)
    out_bmp = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    out_old = gdi32.SelectObject(out_dc, out_bmp)
    try:
        full_dc, full_bmp, full_old, pw_ok = _print_window_to_dc(screen_dc, hwnd, fw, fh)
        if pw_ok:
            gdi32.BitBlt(out_dc, 0, 0, width, height, full_dc, crop_x, crop_y, SRCCOPY)
        else:
            gdi32.BitBlt(out_dc, 0, 0, width, height, screen_dc, vis_rect.left, vis_rect.top, SRCCOPY)

        if composite_pid is not None:
            for pop_hwnd, pop_rect in find_visible_popups_for_pid(composite_pid, hwnd, vis_rect):
                pw = pop_rect.right - pop_rect.left
                ph = pop_rect.bottom - pop_rect.top
                pdc, pbmp, pold, pok = _print_window_to_dc(screen_dc, pop_hwnd, pw, ph)
                try:
                    if pok:
                        dx = pop_rect.left - vis_rect.left
                        dy = pop_rect.top - vis_rect.top
                        gdi32.BitBlt(out_dc, dx, dy, pw, ph, pdc, 0, 0, SRCCOPY)
                finally:
                    gdi32.SelectObject(pdc, pold)
                    gdi32.DeleteObject(pbmp)
                    gdi32.DeleteDC(pdc)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        buf = ctypes.create_string_buffer(width * height * 4)
        got = gdi32.GetDIBits(out_dc, out_bmp, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        if got == 0:
            raise RuntimeError("GetDIBits failed during screenshot capture")

        bgra = buf.raw
        rgba = bytearray(len(bgra))
        rgba[0::4] = bgra[2::4]
        rgba[1::4] = bgra[1::4]
        rgba[2::4] = bgra[0::4]
        rgba[3::4] = b"\xff" * (width * height)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(encode_png(width, height, bytes(rgba)))
        return width, height
    finally:
        if full_dc is not None:
            gdi32.SelectObject(full_dc, full_old)
            gdi32.DeleteObject(full_bmp)
            gdi32.DeleteDC(full_dc)
        gdi32.SelectObject(out_dc, out_old)
        gdi32.DeleteObject(out_bmp)
        gdi32.DeleteDC(out_dc)
        user32.ReleaseDC(0, screen_dc)
        if promote_focus and not keep_topmost:
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)


# --- Minimal zero-dependency RFC 6455 obs-websocket v5 client ---
class ObsWebSocketClient:
    def __init__(self, host: str, port: int, timeout: float = 10.0) -> None:
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET / HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed unexpectedly")
            resp += chunk
        if b" 101 " not in resp.split(b"\r\n", 1)[0]:
            raise RuntimeError(f"WebSocket handshake rejected: {resp[:120]!r}")
        self._buf = resp.split(b"\r\n\r\n", 1)[1]
        self._req_id = 0

        hello = self._recv_json()
        if hello.get("op") != 0:
            raise RuntimeError(f"Expected OBS WebSocket Hello (op 0), got {hello}")
        self._send_json({"op": 1, "d": {"rpcVersion": 1, "eventSubscriptions": 0}})
        ident = self._recv_json()
        if ident.get("op") != 2:
            raise RuntimeError(f"Expected OBS WebSocket Identified (op 2), got {ident}")

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("WebSocket connection closed while reading")
            self._buf += chunk
        data = self._buf[:n]
        self._buf = self._buf[n:]
        return data

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _send_json(self, obj: dict) -> None:
        self._send_frame(0x1, json.dumps(obj).encode("utf-8"))

    def _recv_json(self) -> dict:
        while True:
            b0, b1 = self._read_exact(2)
            opcode = b0 & 0x0F
            masked = (b1 & 0x80) != 0
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if masked else None
            payload = self._read_exact(length)
            if mask:
                payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0x8:
                raise RuntimeError("OBS WebSocket closed by server")
            if opcode == 0x1:
                return json.loads(payload.decode("utf-8"))

    def call(self, request_type: str, data: dict | None = None) -> dict:
        self._req_id += 1
        rid = f"ss-{self._req_id}"
        payload: dict = {"requestType": request_type, "requestId": rid}
        if data is not None:
            payload["requestData"] = data
        self._send_json({"op": 6, "d": payload})
        while True:
            msg = self._recv_json()
            if msg.get("op") == 7 and msg.get("d", {}).get("requestId") == rid:
                d = msg["d"]
                status = d.get("requestStatus", {})
                if not status.get("result"):
                    raise RuntimeError(f"OBS RPC {request_type} failed: {status}")
                return d.get("responseData", {})

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def generate_stereo_test_wav(path: Path, seconds: float = 8.0, sr: int = 48000) -> None:
    frames = int(seconds * sr)
    buf = bytearray()
    for i in range(frames):
        t = i / sr
        env = 0.38 + 0.30 * math.sin(2.0 * math.pi * 1.4 * t)
        left = env * (0.55 * math.sin(2.0 * math.pi * 220.0 * t) + 0.45 * math.sin(2.0 * math.pi * 440.0 * t))
        right = env * (0.55 * math.sin(2.0 * math.pi * 330.0 * t) + 0.45 * math.sin(2.0 * math.pi * 440.0 * t))
        l16 = max(-32767, min(32767, int(left * 32767)))
        r16 = max(-32767, min(32767, int(right * 32767)))
        buf.extend(struct.pack("<hh", l16, r16))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))


def create_isolated_sandbox(bundle_dir: Path, sandbox_dir: Path) -> None:
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("bin", "core", "data"):
        src = bundle_dir / sub
        dst = sandbox_dir / sub
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    for fname in ("StreamStrike.exe", "streamstrike-cli.exe", "portable_mode.txt", "disable_updater.txt", "COPYING", "strike-app.json"):
        src = bundle_dir / fname
        if src.is_file():
            shutil.copyfile(src, sandbox_dir / fname)
    (sandbox_dir / "config").mkdir(exist_ok=True)


def seed_isolated_config(sandbox_dir: Path, ws_port: int, *, theme_id: str | None = None, profile: str = "StreamStrike Studio") -> None:
    obs_cfg = sandbox_dir / "config/obs-studio"
    obs_cfg.mkdir(parents=True, exist_ok=True)
    user_ini = obs_cfg / "user.ini"
    lines = [
        "[General]",
        "FirstRun=true",
        "ConfirmOnExit=false",
        "",
        "[Basic]",
        f"Profile={profile}",
        f"ProfileDir={profile}",
        "SceneCollection=StreamStrike Studio",
        "SceneCollectionFile=StreamStrike_Studio",
        "",
        "[BasicWindow]",
        "SysTrayEnabled=true",
        "SysTrayWhenStarted=false",
        "PreviewEnabled=true",
        "ShowContextToolbars=true",
        "ShowStatusBar=true",
    ]
    if theme_id:
        lines += ["", "[Appearance]", f"Theme={theme_id}"]
    user_ini.write_text("\n".join(lines) + "\n", encoding="utf-8")

    prof_dir = obs_cfg / "basic/profiles" / profile
    prof_dir.mkdir(parents=True, exist_ok=True)
    rec_dir = (sandbox_dir / "recordings").resolve()
    rec_dir.mkdir(parents=True, exist_ok=True)
    basic_ini = prof_dir / "basic.ini"
    basic_ini.write_text(
        "\n".join(
            [
                "[General]",
                f"Name={profile}",
                "",
                "[Video]",
                "BaseCX=1280",
                "BaseCY=720",
                "OutputCX=1280",
                "OutputCY=720",
                "FPSCommon=30",
                "",
                "[SimpleOutput]",
                f"FilePath={rec_dir.as_posix()}",
                "RecFormat2=mkv",
                "RecEncoder=x264",
                "RecQuality=Small",
                "ABitrate=128",
                "",
                "[Output]",
                "Mode=Simple",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    ws_dir = obs_cfg / "plugin_config/obs-websocket"
    ws_dir.mkdir(parents=True, exist_ok=True)
    (ws_dir / "config.json").write_text(
        json.dumps(
            {
                "alerts_enabled": False,
                "auth_required": False,
                "first_load": False,
                "server_enabled": True,
                "server_password": "",
                "server_port": ws_port,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def launch_and_connect(
    sandbox_dir: Path,
    ws_port: int,
    extra_args: list[str] | None = None,
    timeout_s: float = 35.0,
) -> tuple[subprocess.Popen, int, int, str, ObsWebSocketClient]:
    launcher = sandbox_dir / "StreamStrike.exe"
    args = [str(launcher), "--streamstrike-wait", "--multi", "--disable-updater", "--disable-missing-files-check"]
    if extra_args:
        args.extend(extra_args)
    env = dict(os.environ)
    env.pop("STREAMSTRIKE_CONFIG_DIR", None)
    proc = subprocess.Popen(args, cwd=str(sandbox_dir), env=env)

    deadline = time.time() + timeout_s
    ws: ObsWebSocketClient | None = None
    obs_pid: int | None = None
    hwnd: int | None = None
    title = ""

    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"StreamStrike.exe exited prematurely with code {proc.returncode}")
        if obs_pid is None:
            obs_pid = find_child_obs_pid(proc.pid)
        if obs_pid is not None and hwnd is None:
            hwnd, title = find_window_by_pid(obs_pid)
        if ws is None:
            try:
                ws = ObsWebSocketClient("127.0.0.1", ws_port, timeout=5.0)
            except Exception:
                ws = None
        if ws is not None and hwnd is not None:
            return proc, obs_pid, hwnd, title, ws
        time.sleep(0.35)

    if ws is not None:
        ws.close()
    if obs_pid is not None:
        subprocess.run(["taskkill", "/PID", str(obs_pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    raise RuntimeError(f"Timed out waiting for StreamStrike GUI + obs-websocket (pid={obs_pid}, hwnd={hwnd}, ws={ws is not None})")


def close_gracefully(proc: subprocess.Popen, obs_pid: int, hwnd: int, ws: ObsWebSocketClient | None, timeout_s: float = 20.0) -> int:
    if ws is not None:
        ws.close()
    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    try:
        return proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/PID", str(obs_pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        proc.kill()
        raise RuntimeError("StreamStrike did not shut down cleanly after WM_CLOSE")


def verify_binary_brand_and_pdb_hygiene(bundle_dir: Path) -> dict:
    """Confirm staged obs64.exe was genuinely rebuilt from overlay.json with zero upstream leaks & zero PDB bloat."""
    obs_exe = bundle_dir / "bin/64bit/obs64.exe"
    raw = obs_exe.read_bytes()
    forbidden_endpoints = [
        b"https://obsproject.com/help",
        b"https://obsproject.com/discord",
        b"https://obsproject.com/logs/upload",
        b"https://obsproject.com/patreon/about-box.json",
        b"https://obsproject.com/tools/analyzer",
        b"https://obsproject.com/contribute",
        b"https://obsproject.com/developer-contributing",
        b"StreamStrike - OBS ",
    ]
    leaked = [tok.decode("ascii") for tok in forbidden_endpoints if tok in raw]
    if leaked:
        raise AssertionError(f"obs64.exe still contains forbidden upstream OBS strings/endpoints: {leaked}")

    # Confirm obs64.exe was rebuilt from neutral StreamStrikeWinTheme.hpp (no stale navy/cool COLORREFs)
    stale_dark_caption = struct.pack("<I", 0x0017100D)   # RGB(0x0D, 0x10, 0x17)
    stale_light_caption = struct.pack("<I", 0x00F4ECE8)  # RGB(0xE8, 0xEC, 0xF4)
    neutral_light_caption = struct.pack("<I", 0x00F2F2F2)  # RGB(0xF2, 0xF2, 0xF2)
    if stale_dark_caption in raw or stale_light_caption in raw:
        raise AssertionError(
            "obs64.exe still contains stale navy/cool DWM titlebar COLORREF constants (#0D1017 / #E8ECF4)"
        )
    if neutral_light_caption not in raw:
        raise AssertionError(
            "obs64.exe missing updated neutral Light DWM titlebar COLORREF (0x00F2F2F2)"
        )

    locale_ini = bundle_dir / "data/obs-studio/locale/en-US.ini"
    if locale_ini.is_file():
        ini_text = locale_ini.read_text(encoding="utf-8", errors="replace")
        if "obsproject.com/kb" in ini_text:
            raise AssertionError("Staged en-US.ini still contains upstream obsproject.com/kb link")

    pdbs = [str(p.relative_to(bundle_dir)) for p in bundle_dir.rglob("*.pdb") if p.is_file()]
    if pdbs:
        raise AssertionError(f"Leftover .pdb debug symbol files found in staged bundle ({len(pdbs)}): {pdbs[:5]}")

    manifest_path = bundle_dir / "build-manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        actual_launcher = hashlib.sha256((bundle_dir / "StreamStrike.exe").read_bytes()).hexdigest()
        actual_obs = hashlib.sha256(raw).hexdigest()
        actual_cli = hashlib.sha256((bundle_dir / "streamstrike-cli.exe").read_bytes()).hexdigest()
        assert manifest["sha256"] == actual_launcher, "build-manifest.json launcher sha256 mismatch"
        assert manifest["engine_sha256"] == actual_obs, "build-manifest.json engine_sha256 mismatch"
        assert manifest["cli_sha256"] == actual_cli, "build-manifest.json cli_sha256 mismatch"

    return {
        "status": "PASS",
        "obs64_sha256": hashlib.sha256(raw).hexdigest()[:16],
        "obs64_size_bytes": len(raw),
        "pdb_count": 0,
    }


def verify_theme_log_health(sandbox_dir: Path, theme_id: str) -> None:
    logs = sorted((sandbox_dir / "config/obs-studio/logs").glob("*.txt"))
    if not logs:
        raise AssertionError("Expected OBS log file inside isolated sandbox")
    log_text = logs[-1].read_text(encoding="utf-8", errors="replace")
    if f'Loading theme "{theme_id}" failed' in log_text or "falling back to default theme" in log_text:
        raise AssertionError(f"OBS failed to load theme {theme_id}; see log:\n{log_text[-1200:]}")
    if "falling back to system theme" in log_text:
        raise AssertionError(f"OBS fell back to system theme instead of {theme_id}")


def verify_rendered_palette_pixels(png_path: Path, expected_rgb_samples: list[tuple[str, tuple[int, int, int], int]]) -> dict:
    sys.path.insert(0, str(ROOT / "tools"))
    import verify_obs_capture

    w, h, rgba = verify_obs_capture.decode_png(png_path.read_bytes())
    counts: dict[str, int] = {label: 0 for label, _, _ in expected_rgb_samples}
    for y in range(0, h, 2):
        row_off = y * w * 4
        for x in range(0, w, 2):
            off = row_off + x * 4
            r, g, b = rgba[off], rgba[off + 1], rgba[off + 2]
            for label, (er, eg, eb), tol in expected_rgb_samples:
                if abs(r - er) <= tol and abs(g - eg) <= tol and abs(b - eb) <= tol:
                    counts[label] += 1
    for label, rgb, _ in expected_rgb_samples:
        if counts[label] < 40:
            raise AssertionError(
                f"Live capture {png_path.name} missing expected theme color {label} RGB{rgb} (matched only {counts[label]} sampled pixels)"
            )
    return counts


def verify_titlebar_tone(png_path: Path, *, expect_dark: bool) -> dict:
    """Confirm Windows 11 native titlebar color matches pure neutral Dark (#000000) or Light (#F2F2F2)."""
    sys.path.insert(0, str(ROOT / "tools"))
    import verify_obs_capture

    w, h, rgba = verify_obs_capture.decode_png(png_path.read_bytes())
    x_start = min(w - 1, max(40, int(w * 0.35)))
    x_end = max(x_start + 10, min(w - 180, int(w * 0.72)))
    sum_r = 0.0
    sum_g = 0.0
    sum_b = 0.0
    n = 0
    for y in range(6, min(24, h)):
        row_off = y * w * 4
        for x in range(x_start, x_end, 2):
            off = row_off + x * 4
            sum_r += rgba[off]
            sum_g += rgba[off + 1]
            sum_b += rgba[off + 2]
            n += 1
    mean_r = sum_r / max(1, n)
    mean_g = sum_g / max(1, n)
    mean_b = sum_b / max(1, n)
    mean_luma = 0.2126 * mean_r + 0.7152 * mean_g + 0.0722 * mean_b
    chroma_spread = max(abs(mean_r - mean_g), abs(mean_g - mean_b), abs(mean_r - mean_b))

    if chroma_spread > 3.0:
        raise AssertionError(
            f"Titlebar in {png_path.name} has non-neutral color cast "
            f"(mean RGB=({mean_r:.1f}, {mean_g:.1f}, {mean_b:.1f}), chroma_spread={chroma_spread:.1f} > 3.0)"
        )
    if expect_dark and mean_luma > 18.0:
        raise AssertionError(
            f"Dark Studio screenshot {png_path.name} titlebar too bright for neutral #000000 "
            f"(mean RGB=({mean_r:.1f}, {mean_g:.1f}, {mean_b:.1f}), luma={mean_luma:.1f}; expected <= 18)"
        )
    if not expect_dark and not (228.0 <= mean_luma <= 252.0):
        raise AssertionError(
            f"Light Studio screenshot {png_path.name} titlebar outside neutral #F2F2F2 range "
            f"(mean RGB=({mean_r:.1f}, {mean_g:.1f}, {mean_b:.1f}), luma={mean_luma:.1f}; expected 228..252)"
        )
    return {
        "mean_rgb": [round(mean_r, 1), round(mean_g, 1), round(mean_b, 1)],
        "mean_luma": round(mean_luma, 1),
        "chroma_spread": round(chroma_spread, 1),
    }


def verify_video_file_with_ffprobe(media_path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {"ffprobe": "unavailable", "size_bytes": media_path.stat().st_size}
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height", "-show_entries", "format=duration,size", "-of", "json", str(media_path)],
        text=True,
    )
    info = json.loads(out)
    streams = info.get("streams", [])
    types = {s.get("codec_type") for s in streams}
    if "video" not in types or "audio" not in types:
        raise AssertionError(f"Recorded file missing video or audio stream: {info}")
    duration = float(info.get("format", {}).get("duration", 0.0))
    if duration < 1.0:
        raise AssertionError(f"Recorded file duration too short ({duration}s): {media_path}")
    return {"ffprobe": "verified", "streams": streams, "duration_s": round(duration, 2), "size_bytes": media_path.stat().st_size}


def snapshot_stock_obs_appdata() -> dict[str, int]:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return {}
    stock = Path(appdata) / "obs-studio"
    if not stock.exists():
        return {}
    return {str(p.relative_to(stock)): p.stat().st_mtime_ns for p in stock.rglob("*") if p.is_file()}


def run_e2e_suite(bundle_dir: Path, screenshot_dir: Path | None) -> dict:
    if sys.platform != "win32":
        raise RuntimeError("Windows E2E smoke test must run on Windows")
    if not (bundle_dir / "StreamStrike.exe").is_file():
        raise FileNotFoundError(f"Missing StreamStrike.exe in {bundle_dir}")

    stock_before = snapshot_stock_obs_appdata()
    results: dict = {"bundle_dir": str(bundle_dir), "checks": {}, "screenshots": []}

    # 1. Binary brand hygiene, PDB stripping & manifest digest check
    results["checks"]["binary_brand_and_pdb_hygiene"] = verify_binary_brand_and_pdb_hygiene(bundle_dir)

    with tempfile.TemporaryDirectory(prefix="streamstrike-e2e-") as tmp:
        tmp_root = Path(tmp)
        sandbox = tmp_root / "sandbox"
        create_isolated_sandbox(bundle_dir, sandbox)
        launcher = sandbox / "StreamStrike.exe"
        cli = sandbox / "streamstrike-cli.exe"

        # 2. Headless launcher check + CLI CRUD + export-obs
        rc = subprocess.run([str(launcher), "--streamstrike-launcher-check"], check=False).returncode
        if rc != 0:
            raise AssertionError(f"--streamstrike-launcher-check failed with {rc}")

        cli_proj = tmp_root / "cli_smoke.streamstrike"
        for cmd in (
            [str(cli), "new", str(cli_proj)],
            [str(cli), "add-scene", str(cli_proj), "Main Stage"],
            [str(cli), "select-scene", str(cli_proj), "2"],
            [str(cli), "add-source", str(cli_proj), "2", "Primary Display", "display", "primary"],
            [str(cli), "add-source", str(cli_proj), "2", "Host Mic", "microphone", "default"],
            [str(cli), "set-audio", str(cli_proj), "4", "false", "-4.5"],
        ):
            r = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if r.returncode != 0:
                raise AssertionError(f"CLI command failed ({cmd}): {r.stderr}")
        exported_json = tmp_root / "exported.json"
        r = subprocess.run([str(cli), "export-obs", str(cli_proj), str(exported_json), "--json"], capture_output=True, text=True, check=False)
        if r.returncode != 0:
            raise AssertionError(f"CLI export-obs failed: {r.stderr}")
        export_summary = json.loads(r.stdout)
        assert export_summary["active_scene"] == "Main Stage"
        assert export_summary["audio_source_count"] == 1
        results["checks"]["launcher_and_cli_crud"] = "PASS"

        # 3. `.streamstrike` association import check + STREAMSTRIKE_CONFIG_DIR precedence over portable_mode.txt
        demo_copy = tmp_root / "demo.streamstrike"
        demo_bytes = (ROOT / "docs/evidence/demo.streamstrike").read_bytes()
        demo_copy.write_bytes(demo_bytes)

        # 3a. Verify STREAMSTRIKE_CONFIG_DIR overrides portable_mode.txt (matching OBSApp.cpp)
        env_override_dir = tmp_root / "env_override_cfg"
        env_with_override = dict(os.environ)
        env_with_override["STREAMSTRIKE_CONFIG_DIR"] = str(env_override_dir)
        rc_env = subprocess.run(
            [str(launcher), "--streamstrike-import-check", str(demo_copy)],
            env=env_with_override,
            check=False,
        ).returncode
        if rc_env != 0:
            raise AssertionError(f"--streamstrike-import-check with STREAMSTRIKE_CONFIG_DIR failed (rc={rc_env})")
        assert (env_override_dir / "obs-studio/basic/scenes/demo.json").is_file(), (
            "STREAMSTRIKE_CONFIG_DIR did not receive imported demo.json on portable bundle"
        )
        assert not (sandbox / "config/obs-studio/basic/scenes/demo.json").exists(), (
            "portable_mode.txt unexpectedly took precedence over STREAMSTRIKE_CONFIG_DIR"
        )
        results["checks"]["config_dir_env_precedence_on_portable"] = "PASS"

        # 3b. Standard portable import (without STREAMSTRIKE_CONFIG_DIR) + negative corrupt-file check
        clean_env = dict(os.environ)
        clean_env.pop("STREAMSTRIKE_CONFIG_DIR", None)
        rc_ok = subprocess.run([str(launcher), "--streamstrike-import-check", str(demo_copy)], env=clean_env, check=False).returncode
        if rc_ok != 0:
            raise AssertionError(f"--streamstrike-import-check failed on valid demo.streamstrike (rc={rc_ok})")
        assert demo_copy.read_bytes() == demo_bytes, "Original .streamstrike file was modified during import!"
        imported_scene_json = sandbox / "config/obs-studio/basic/scenes/demo.json"
        assert imported_scene_json.is_file(), "Imported demo.json missing from isolated OBS scenes directory"
        imported_doc = json.loads(imported_scene_json.read_text(encoding="utf-8"))
        assert imported_doc["current_scene"] == "Game"

        bad_proj = tmp_root / "corrupt.streamstrike"
        bad_proj.write_text("{not valid json", encoding="utf-8")
        rc_bad = subprocess.run([str(launcher), "--streamstrike-import-check", str(bad_proj)], env=clean_env, check=False).returncode
        if rc_bad == 0:
            raise AssertionError("Corrupt .streamstrike file unexpectedly succeeded import check")
        results["checks"]["streamstrike_file_association"] = "PASS"

        # 4. Real GUI launch — Empty Workspace + clean StreamStrike titlebar + Dark Win11 Titlebar
        ws_port = pick_free_port()
        seed_isolated_config(sandbox, ws_port, theme_id=None)
        proc, obs_pid, hwnd, title, ws = launch_and_connect(sandbox, ws_port)
        try:
            assert title.startswith("StreamStrike"), f"Unexpected main window title: {title!r}"
            assert "OBS" not in title, f"Upstream 'OBS' leaked into main window title: {title!r}"
            user_ini_text = (sandbox / "config/obs-studio/user.ini").read_text(encoding="utf-8")
            assert "Theme=com.pwds.StreamStrike.DarkStudio" in user_ini_text, "Launcher did not seed PWDS Dark Studio default theme"
            verify_theme_log_health(sandbox, "com.pwds.StreamStrike.DarkStudio")
            position_and_focus_window(hwnd, 1440, 900)
            time.sleep(1.2)
            p_empty = (screenshot_dir / "streamstrike-dark-studio-empty.png") if screenshot_dir else (tmp_root / "dark-empty.png")
            w, h = capture_window_png(hwnd, p_empty)
            dark_pixels = verify_rendered_palette_pixels(
                p_empty,
                [
                    ("spotify_neutral_void", (0x00, 0x00, 0x00), 4),
                    ("spotify_neutral_base", (0x12, 0x12, 0x12), 4),
                    ("spotify_neutral_panel", (0x18, 0x18, 0x18), 4),
                    ("pwds_strike_orange_cta", (0xF9, 0x73, 0x16), 10),
                ],
            )
            dark_titlebar_luma = verify_titlebar_tone(p_empty, expect_dark=True)
            if screenshot_dir:
                results["screenshots"].append({"path": str(p_empty), "size": [w, h], "state": "dark-empty"})
            results["checks"]["dark_studio_theme_and_empty_launch"] = {
                "status": "PASS",
                "title": title,
                "dark_titlebar_luma": dark_titlebar_luma,
                "sampled_pixels": dark_pixels,
            }

            # 5. Scene & Source CRUD + Live Audio Mixer + Rust Fader Sweep
            wav_path = tmp_root / "studio_tone.wav"
            generate_stereo_test_wav(wav_path, seconds=8.0)

            ws.call("CreateScene", {"sceneName": "StreamStrike Live"})
            ws.call("CreateScene", {"sceneName": "BRB Intermission"})
            ws.call("SetCurrentProgramScene", {"sceneName": "StreamStrike Live"})

            backdrop = ws.call(
                "CreateInput",
                {
                    "sceneName": "StreamStrike Live",
                    "inputName": "Studio Backdrop",
                    "inputKind": "color_source_v3",
                    "inputSettings": {"color": 0xFF181818, "width": 1280, "height": 720},
                    "sceneItemEnabled": True,
                },
            )
            banner = ws.call(
                "CreateInput",
                {
                    "sceneName": "StreamStrike Live",
                    "inputName": "Broadcast Lower Third",
                    "inputKind": "color_source_v3",
                    "inputSettings": {"color": 0xFF1673F9, "width": 1160, "height": 116},
                    "sceneItemEnabled": True,
                },
            )
            ws.call(
                "SetSceneItemTransform",
                {
                    "sceneName": "StreamStrike Live",
                    "sceneItemId": banner["sceneItemId"],
                    "sceneItemTransform": {"positionX": 60.0, "positionY": 556.0},
                },
            )
            title_item = ws.call(
                "CreateInput",
                {
                    "sceneName": "StreamStrike Live",
                    "inputName": "Program Title",
                    "inputKind": "text_gdiplus_v3",
                    "inputSettings": {
                        "text": "STREAMSTRIKE 33.0.7  ·  PWDS DARK STUDIO",
                        "font": {"face": "Segoe UI", "size": 46, "style": "Bold", "flags": 1},
                        "color": 0xFF000000,
                    },
                    "sceneItemEnabled": True,
                },
            )
            ws.call(
                "SetSceneItemTransform",
                {
                    "sceneName": "StreamStrike Live",
                    "sceneItemId": title_item["sceneItemId"],
                    "sceneItemTransform": {"positionX": 92.0, "positionY": 572.0},
                },
            )
            sub_item = ws.call(
                "CreateInput",
                {
                    "sceneName": "StreamStrike Live",
                    "inputName": "Studio Telemetry Overlay",
                    "inputKind": "text_gdiplus_v3",
                    "inputSettings": {
                        "text": "1280x720 @ 30 FPS  |  Rust #![no_std] Audio Faders  |  Isolated StreamStrike Profile",
                        "font": {"face": "Segoe UI", "size": 26, "style": "Bold", "flags": 1},
                        "color": 0xFF000000,
                    },
                    "sceneItemEnabled": True,
                },
            )
            ws.call(
                "SetSceneItemTransform",
                {
                    "sceneName": "StreamStrike Live",
                    "sceneItemId": sub_item["sceneItemId"],
                    "sceneItemTransform": {"positionX": 92.0, "positionY": 626.0},
                },
            )

            ws.call(
                "CreateInput",
                {
                    "sceneName": "BRB Intermission",
                    "inputName": "BRB Matte",
                    "inputKind": "color_source_v3",
                    "inputSettings": {"color": 0xFF181818, "width": 1280, "height": 720},
                    "sceneItemEnabled": True,
                },
            )
            brb_txt = ws.call(
                "CreateInput",
                {
                    "sceneName": "BRB Intermission",
                    "inputName": "BRB Headline",
                    "inputKind": "text_gdiplus_v3",
                    "inputSettings": {
                        "text": "BE RIGHT BACK — STANDBY STAGE",
                        "font": {"face": "Segoe UI", "size": 48, "style": "Bold", "flags": 1},
                        "color": 0xFFFFFFFF,
                    },
                    "sceneItemEnabled": True,
                },
            )
            ws.call(
                "SetSceneItemTransform",
                {
                    "sceneName": "BRB Intermission",
                    "sceneItemId": brb_txt["sceneItemId"],
                    "sceneItemTransform": {"positionX": 180.0, "positionY": 320.0},
                },
            )
            ws.call(
                "SetSceneItemLocked",
                {
                    "sceneName": "BRB Intermission",
                    "sceneItemId": brb_txt["sceneItemId"],
                    "sceneItemLocked": True,
                },
            )

            ws.call(
                "CreateInput",
                {
                    "sceneName": "StreamStrike Live",
                    "inputName": "Studio Synth",
                    "inputKind": "ffmpeg_source",
                    "inputSettings": {"local_file": str(wav_path), "is_local_file": True, "looping": True},
                    "sceneItemEnabled": True,
                },
            )
            ws.call(
                "CreateInput",
                {
                    "sceneName": "StreamStrike Live",
                    "inputName": "Host Mic",
                    "inputKind": "wasapi_input_capture",
                    "inputSettings": {"device_id": "default"},
                    "sceneItemEnabled": True,
                },
            )

            for target_db in (-60.0, -24.0, -12.0, -6.0, 0.0, -4.5):
                ws.call("SetInputVolume", {"inputName": "Studio Synth", "inputVolumeDb": target_db})
                got = ws.call("GetInputVolume", {"inputName": "Studio Synth"})
                assert abs(got["inputVolumeDb"] - target_db) < 0.25, f"Fader mismatch: want {target_db}, got {got}"

            ws.call("SetInputMute", {"inputName": "Studio Synth", "inputMuted": True})
            assert ws.call("GetInputMute", {"inputName": "Studio Synth"})["inputMuted"] is True
            ws.call("SetInputMute", {"inputName": "Studio Synth", "inputMuted": False})
            assert ws.call("GetInputMute", {"inputName": "Studio Synth"})["inputMuted"] is False

            ws.call("SetInputAudioMonitorType", {"inputName": "Studio Synth", "monitorType": "OBS_MONITORING_TYPE_MONITOR_ONLY"})
            ws.call("SetInputAudioMonitorType", {"inputName": "Studio Synth", "monitorType": "OBS_MONITORING_TYPE_NONE"})

            bid = backdrop["sceneItemId"]
            ws.call("SetSceneItemEnabled", {"sceneName": "StreamStrike Live", "sceneItemId": bid, "sceneItemEnabled": False})
            ws.call("SetSceneItemEnabled", {"sceneName": "StreamStrike Live", "sceneItemId": bid, "sceneItemEnabled": True})
            ws.call("SetSceneItemLocked", {"sceneName": "StreamStrike Live", "sceneItemId": bid, "sceneItemLocked": True})
            ws.call("SetSceneItemLocked", {"sceneName": "StreamStrike Live", "sceneItemId": bid, "sceneItemLocked": False})

            position_and_focus_window(hwnd, 1440, 900)
            time.sleep(1.2)
            if screenshot_dir:
                p_pop = screenshot_dir / "streamstrike-dark-studio-populated.png"
                w, h = capture_window_png(hwnd, p_pop)
                results["screenshots"].append({"path": str(p_pop), "size": [w, h], "state": "dark-populated"})
            results["checks"]["scene_source_crud_and_rust_fader_audio"] = "PASS"

            # 6. Keyboard Focus Sweep (Tab traversal verifying visible 2px #FDBA74 focus rings)
            position_and_focus_window(hwnd, 1440, 900)
            time.sleep(0.35)
            p_focus = (screenshot_dir / "streamstrike-dark-studio-focus.png") if screenshot_dir else (tmp_root / "dark-focus.png")
            focus_ring_pixels = 0
            tabs_pressed = 0
            for step in range(1, 9):
                send_vk(VK_TAB, 0.03)
                tabs_pressed = step
                time.sleep(0.18)
                # Land on a prominent control after multiple Tab steps (skip initial zoom-out button)
                if step >= 2:
                    w, h = capture_window_png(hwnd, p_focus, keep_topmost=True, promote_focus=False)
                    # Count visible 2px #FDBA74 focus-ring pixels in the control/toolbar/dock regions (y >= 420, excluding zoom-out box x < 332 & y < 485)
                    sys.path.insert(0, str(ROOT / "tools"))
                    import verify_obs_capture
                    fw, fh, frgba = verify_obs_capture.decode_png(p_focus.read_bytes())
                    ring_hits = 0
                    for fy in range(420, min(fh, 860)):
                        fro = fy * fw * 4
                        for fx in range(16, fw - 16):
                            if fx < 336 and fy < 486:
                                continue
                            fo = fro + fx * 4
                            if (
                                abs(frgba[fo] - 0xFD) <= 6
                                and abs(frgba[fo + 1] - 0xBA) <= 6
                                and abs(frgba[fo + 2] - 0x74) <= 6
                            ):
                                ring_hits += 1
                    focus_ring_pixels = ring_hits
                    if ring_hits >= 220:
                        break
            assert focus_ring_pixels >= 220, (
                f"Keyboard Tab sweep did not render a visible 2px #FDBA74 focus ring after {tabs_pressed} tabs "
                f"(matched {focus_ring_pixels} pixels)"
            )
            if screenshot_dir:
                results["screenshots"].append({"path": str(p_focus), "size": [w, h], "state": "dark-keyboard-focus"})
            send_vk(VK_ESCAPE, 0.03)
            results["checks"]["keyboard_focus_sweep"] = {
                "status": "PASS",
                "tabs_pressed": tabs_pressed,
                "focus_ring_pixels": focus_ring_pixels,
            }

            # 7. Brand-safe Help Menu, About StreamStrike dialog, and Settings dialog verification
            position_and_focus_window(hwnd, 1440, 900)
            time.sleep(0.35)
            vis_main = get_visible_window_rect(hwnd, min_w=640, min_h=400)
            send_alt_key(ord("H"))
            time.sleep(0.45)
            help_popups = find_visible_popups_for_pid(obs_pid, hwnd, vis_main)
            if not help_popups:
                # Directly click the Help menu item in the top menu bar if Windows ignored synthetic Alt+H
                click_screen_pos(vis_main.left + 460, vis_main.top + 47)
                time.sleep(0.45)
                help_popups = find_visible_popups_for_pid(obs_pid, hwnd, vis_main)
            assert help_popups, "Help menu popup did not open for verification capture"
            p_help = (screenshot_dir / "streamstrike-help-menu.png") if screenshot_dir else (tmp_root / "help-menu.png")
            w, h = capture_window_png(hwnd, p_help, keep_topmost=True, promote_focus=False, composite_pid=obs_pid)
            if screenshot_dir:
                results["screenshots"].append({"path": str(p_help), "size": [w, h], "state": "help-menu"})

            # Open About StreamStrike from the open Help menu (mnemonic 'A', or direct click on last item)
            send_vk(ord("A"), 0.05)
            about_hwnd, about_title = find_dialog_for_pid(obs_pid, hwnd, timeout_s=2.5)
            if about_hwnd is None:
                pop_rect = help_popups[-1][1]
                click_screen_pos((pop_rect.left + pop_rect.right) // 2, pop_rect.bottom - 20)
                about_hwnd, about_title = find_dialog_for_pid(obs_pid, hwnd, timeout_s=4.5)
            assert about_hwnd is not None, "About StreamStrike dialog did not open from Help -> About StreamStrike"
            assert "OBS" not in about_title, f"Upstream 'OBS' leaked into About dialog title: {about_title!r}"
            park_cursor_neutral(about_hwnd)
            time.sleep(0.45)
            p_about = (screenshot_dir / "streamstrike-about-dialog.png") if screenshot_dir else (tmp_root / "about-dialog.png")
            aw, ah = capture_window_png(about_hwnd, p_about, min_w=320, min_h=240)
            about_luma = verify_titlebar_tone(p_about, expect_dark=True)
            if screenshot_dir:
                results["screenshots"].append({"path": str(p_about), "size": [aw, ah], "state": "about-dialog"})
            user32.PostMessageW(about_hwnd, WM_CLOSE, 0, 0)
            time.sleep(0.45)

            # Open Settings via File -> Settings (or Controls -> Settings button) and navigate to Appearance
            position_and_focus_window(hwnd, 1440, 900)
            time.sleep(0.4)
            send_alt_key(ord("F"))
            time.sleep(0.45)
            send_vk(ord("S"), 0.05)
            settings_hwnd, settings_title = find_dialog_for_pid(obs_pid, hwnd, timeout_s=3.0)
            if settings_hwnd is None:
                send_vk(VK_ESCAPE, 0.03)
                time.sleep(0.25)
                mrect = get_visible_window_rect(hwnd, min_w=640, min_h=400)
                # Click Settings button in Controls dock (bottom-right)
                click_screen_pos(mrect.right - 120, mrect.bottom - 140)
                settings_hwnd, settings_title = find_dialog_for_pid(obs_pid, hwnd, timeout_s=5.0)
            assert settings_hwnd is not None, "Settings dialog did not open from File -> Settings"
            assert "OBS" not in settings_title, f"Upstream 'OBS' leaked into Settings title: {settings_title!r}"
            time.sleep(0.5)
            # Select Appearance tab (second row in Settings sidebar) deterministically via General click + Down arrow
            force_focus_window(settings_hwnd, topmost=True)
            time.sleep(0.25)
            srect = get_visible_window_rect(settings_hwnd, min_w=400, min_h=300)
            click_screen_pos(srect.left + 88, srect.top + 65)
            time.sleep(0.2)
            send_vk(VK_DOWN, 0.04)
            park_cursor_neutral(settings_hwnd)
            time.sleep(0.45)
            p_settings = (screenshot_dir / "streamstrike-settings-dialog.png") if screenshot_dir else (tmp_root / "settings-dialog.png")
            sw, sh = capture_window_png(settings_hwnd, p_settings, min_w=400, min_h=300)
            settings_luma = verify_titlebar_tone(p_settings, expect_dark=True)
            if screenshot_dir:
                results["screenshots"].append({"path": str(p_settings), "size": [sw, sh], "state": "settings-dialog"})
            user32.PostMessageW(settings_hwnd, WM_CLOSE, 0, 0)
            time.sleep(0.4)
            results["checks"]["help_about_and_settings_dialogs"] = {
                "status": "PASS",
                "about_title": about_title,
                "about_titlebar_luma": about_luma,
                "settings_title": settings_title,
                "settings_titlebar_luma": settings_luma,
            }

            # 8. Studio Mode + Transition Flow
            position_and_focus_window(hwnd, 1440, 900)
            ws.call("SetStudioModeEnabled", {"studioModeEnabled": True})
            ws.call("SetCurrentPreviewScene", {"sceneName": "BRB Intermission"})
            ws.call("SetCurrentSceneTransitionDuration", {"transitionDuration": 450})
            time.sleep(0.9)
            studio_title = get_window_title(hwnd)
            assert studio_title.startswith("StreamStrike Studio") and "OBS" not in studio_title, (
                f"Unexpected Studio Mode window title: {studio_title!r}"
            )
            if screenshot_dir:
                p_studio = screenshot_dir / "streamstrike-dark-studio-mode.png"
                w, h = capture_window_png(hwnd, p_studio)
                results["screenshots"].append({"path": str(p_studio), "size": [w, h], "state": "dark-studio-mode"})
            ws.call("TriggerStudioModeTransition")
            time.sleep(0.75)
            prog = ws.call("GetCurrentProgramScene")["currentProgramSceneName"]
            assert prog == "BRB Intermission", f"Studio Mode transition did not switch Program scene: got {prog!r}"
            ws.call("SetCurrentPreviewScene", {"sceneName": "StreamStrike Live"})
            ws.call("TriggerStudioModeTransition")
            time.sleep(0.75)
            ws.call("SetStudioModeEnabled", {"studioModeEnabled": False})
            time.sleep(0.5)
            results["checks"]["studio_mode_and_transition"] = {"status": "PASS", "studio_title": studio_title}

            # 9. Bounded Local Recording Round-Trip (3.5s active capture + ffprobe check)
            position_and_focus_window(hwnd, 1440, 900)
            ws.call("StartRecord")
            time.sleep(3.5)
            rec_status = ws.call("GetRecordStatus")
            assert rec_status["outputActive"] is True, f"Recording not active: {rec_status}"
            if screenshot_dir:
                p_rec = screenshot_dir / "streamstrike-dark-studio-recording.png"
                w, h = capture_window_png(hwnd, p_rec)
                results["screenshots"].append({"path": str(p_rec), "size": [w, h], "state": "dark-recording"})
            stop_resp = ws.call("StopRecord")
            output_path = Path(stop_resp["outputPath"])
            for _ in range(30):
                st = ws.call("GetRecordStatus")
                if not st["outputActive"] and output_path.is_file() and output_path.stat().st_size > 4096:
                    break
                time.sleep(0.25)
            assert output_path.is_file() and output_path.stat().st_size > 4096, f"Recording file missing or empty: {output_path}"
            probe_info = verify_video_file_with_ffprobe(output_path)
            results["checks"]["bounded_local_recording"] = probe_info
        finally:
            exit_code = close_gracefully(proc, obs_pid, hwnd, ws)
        assert exit_code == 0, f"Primary StreamStrike session exited with {exit_code}"

        logs = sorted((sandbox / "config/obs-studio/logs").glob("*.txt"))
        assert logs, "No OBS runtime log written inside isolated sandbox"
        log_text = logs[-1].read_text(encoding="utf-8", errors="replace")
        assert "Portable mode: true" in log_text
        results["checks"]["clean_shutdown_and_log_health"] = "PASS"

        # 10. Direct GUI launch opening `.streamstrike` project via file-association path
        ws_port2 = pick_free_port()
        seed_isolated_config(sandbox, ws_port2, theme_id="com.pwds.StreamStrike.DarkStudio")
        proc2, _pid2, hwnd2, title2, ws2 = launch_and_connect(sandbox, ws_port2, extra_args=[str(demo_copy)])
        try:
            assert title2.startswith("StreamStrike") and "OBS" not in title2, f"Unexpected .streamstrike open title: {title2!r}"
            col = ws2.call("GetSceneCollectionList")
            cur_scene = ws2.call("GetCurrentProgramScene")["currentProgramSceneName"]
            items = ws2.call("GetSceneItemList", {"sceneName": "Game"})["sceneItems"]
            item_names = {it["sourceName"] for it in items}
            assert col["currentSceneCollectionName"] == "demo", f"Expected demo collection, got {col}"
            assert cur_scene == "Game", f"Expected active scene Game, got {cur_scene}"
            assert {"Monitor", "Voice"}.issubset(item_names), f"Missing imported sources: {item_names}"
            results["checks"]["live_gui_streamstrike_open"] = "PASS"
        finally:
            rc2 = close_gracefully(proc2, _pid2, hwnd2, ws2)
        assert rc2 == 0, f".streamstrike launch session exited with {rc2}"

        # 11. PWDS Light Studio Theme Launch + Light Titlebar + Truthful "PWDS LIGHT STUDIO" Canvas Capture
        ws_port3 = pick_free_port()
        seed_isolated_config(sandbox, ws_port3, theme_id="com.pwds.StreamStrike.LightStudio")
        proc3, _pid3, hwnd3, title3, ws3 = launch_and_connect(sandbox, ws_port3)
        try:
            assert title3.startswith("StreamStrike") and "OBS" not in title3, f"Unexpected Light Studio title: {title3!r}"
            verify_theme_log_health(sandbox, "com.pwds.StreamStrike.LightStudio")
            ws3.call("SetCurrentProgramScene", {"sceneName": "StreamStrike Live"})
            ws3.call(
                "SetInputSettings",
                {
                    "inputName": "Program Title",
                    "inputSettings": {"text": "STREAMSTRIKE 33.0.7  ·  PWDS LIGHT STUDIO"},
                    "overlay": True,
                },
            )
            position_and_focus_window(hwnd3, 1440, 900)
            time.sleep(1.2)
            p_light = (screenshot_dir / "streamstrike-light-studio.png") if screenshot_dir else (tmp_root / "light-studio.png")
            w, h = capture_window_png(hwnd3, p_light)
            light_pixels = verify_rendered_palette_pixels(
                p_light,
                [
                    ("neutral_daylight_base", (0xFA, 0xFA, 0xFA), 6),
                    ("light_strike_orange_cta", (0xC2, 0x41, 0x0C), 10),
                ],
            )
            light_titlebar_luma = verify_titlebar_tone(p_light, expect_dark=False)
            if screenshot_dir:
                results["screenshots"].append({"path": str(p_light), "size": [w, h], "state": "light-studio"})
            results["checks"]["pwds_light_studio_theme"] = {
                "status": "PASS",
                "title": title3,
                "light_titlebar_luma": light_titlebar_luma,
                "sampled_pixels": light_pixels,
            }
        finally:
            rc3 = close_gracefully(proc3, _pid3, hwnd3, ws3)
        assert rc3 == 0, f"Light Studio session exited with {rc3}"

    # 12. Confirm zero contamination of stock OBS Studio %APPDATA%\obs-studio
    stock_after = snapshot_stock_obs_appdata()
    assert stock_before == stock_after, "Stock %APPDATA%\\obs-studio was modified!"
    results["checks"]["zero_stock_obs_contamination"] = "PASS"
    results["status"] = "ALL_PASS"
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-dir", type=Path, default=DEFAULT_BUNDLE, help="Staged StreamStrike directory")
    parser.add_argument("--screenshot-dir", type=Path, default=None, help="Optional directory to save fresh live screenshots")
    args = parser.parse_args()
    summary = run_e2e_suite(args.bundle_dir, args.screenshot_dir)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
