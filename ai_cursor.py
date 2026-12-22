"""
ai_cursor.py — Cursore AI virtuale fluido a 60fps stile OpenAI Skydive (Win32 UpdateLayeredWindow).
Scivola dolcemente con curva ease-out cubica verso ogni bersaglio, mostra un ripple luminoso al clic
ed è 100% click-through (non interferisce mai col tuo mouse fisico).
"""
import ctypes
import ctypes.wintypes as wt
import math
import threading
import time
from PIL import Image, ImageDraw

u32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32
u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DefWindowProcW.restype = ctypes.c_longlong
u32.GetDC.argtypes = [wt.HWND]
u32.GetDC.restype = wt.HDC
u32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
u32.ReleaseDC.restype = ctypes.c_int
g32.CreateCompatibleDC.argtypes = [wt.HDC]
g32.CreateCompatibleDC.restype = wt.HDC
g32.DeleteDC.argtypes = [wt.HDC]
g32.DeleteDC.restype = wt.BOOL
g32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
g32.SelectObject.restype = wt.HGDIOBJ
g32.DeleteObject.argtypes = [wt.HGDIOBJ]
g32.DeleteObject.restype = wt.BOOL
g32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
g32.CreateDIBSection.restype = wt.HBITMAP
u32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.c_void_p, ctypes.c_void_p, wt.HDC, ctypes.c_void_p, wt.COLORREF, ctypes.c_void_p, wt.DWORD]
u32.UpdateLayeredWindow.restype = wt.BOOL
u32.CreateWindowExW.restype = wt.HWND
u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
u32.ShowWindow.restype = wt.BOOL
u32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
u32.SetWindowDisplayAffinity.restype = wt.BOOL

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
WDA_EXCLUDEFROMCAPTURE = 0x00000011

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wt.LONG), ("cy", wt.LONG)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
    ]


def _premul_bgra(img: Image.Image) -> bytes:
    rgba = img.load()
    w, h = img.size
    out = bytearray(w * h * 4)
    idx = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = rgba[x, y]
            af = a / 255.0
            out[idx] = int(b * af)
            out[idx + 1] = int(g * af)
            out[idx + 2] = int(r * af)
            out[idx + 3] = a
            idx += 4
    return bytes(out)


def _render_cursor_sprite(size: int = 56, ripple: float = 0.0) -> bytes:
    """Disegna freccia AI teal luminosa con glow morbido + eventuale onda ripple (0..1)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tip = (20, 18)

    if ripple > 0.0:
        r = 6 + ripple * 18
        alpha = int(max(0, (1.0 - ripple) * 210))
        d.ellipse([tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r], outline=(34, 229, 184, alpha), width=3)

    # Alone morbido dietro la punta
    d.ellipse([tip[0] - 9, tip[1] - 9, tip[0] + 9, tip[1] + 9], fill=(34, 229, 184, 52))
    # Freccia vettoriale pulita stile Skydive
    poly = [
        (tip[0], tip[1]),
        (tip[0] + 2, tip[1] + 22),
        (tip[0] + 8, tip[1] + 17),
        (tip[0] + 13, tip[1] + 25),
        (tip[0] + 17, tip[1] + 23),
        (tip[0] + 12, tip[1] + 15),
        (tip[0] + 19, tip[1] + 14),
    ]
    d.polygon(poly, fill=(34, 229, 184, 240), outline=(255, 255, 255, 245))
    return _premul_bgra(img)


class SmoothAICursor:
    """Overlay Win32 a 60fps per il cursore dedicato di AtoMic."""

    def __init__(self, size: int = 56):
        self.size = size
        self._tip_x, self._tip_y = 20, 18
        self._hwnd = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._hide_timer: threading.Timer | None = None
        self._cur_x = 960.0
        self._cur_y = 540.0
        self._base_sprite = _render_cursor_sprite(size, 0.0)
        self._ripples = [_render_cursor_sprite(size, i / 10.0) for i in range(1, 11)]
        threading.Thread(target=self._win_thread, daemon=True).start()

    def _win_thread(self):
        hinst = k32.GetModuleHandleW(None)
        cls_name = f"AtoMicCursorCls_{id(self)}"

        def wndproc(hwnd, msg, wp, lp):
            return u32.DefWindowProcW(hwnd, msg, wp, lp)

        self._proc = WNDPROC(wndproc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        u32.RegisterClassW(ctypes.byref(wc))

        self._hwnd = u32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            cls_name,
            "AtoMicCursor",
            WS_POPUP,
            -100, -100, self.size, self.size,
            None, None, hinst, None,
        )
        try:
            u32.SetWindowDisplayAffinity(self._hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            pass
        self._ready.set()

        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

    def _draw_at(self, x: float, y: float, bgra: bytes) -> bool:
        if not self._hwnd:
            return False
        s = self.size
        hdc_scr = u32.GetDC(None)
        hdc_mem = g32.CreateCompatibleDC(hdc_scr)
        if not hdc_mem:
            u32.ReleaseDC(None, hdc_scr)
            return False
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = s
        bmi.biHeight = -s
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bits = ctypes.c_void_p()
        hbmp = g32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not hbmp or not bits.value:
            g32.DeleteDC(hdc_mem)
            u32.ReleaseDC(None, hdc_scr)
            return False
        old = g32.SelectObject(hdc_mem, hbmp)
        ctypes.memmove(bits, bgra, len(bgra))
        pt_dst = POINT(int(round(x)) - self._tip_x, int(round(y)) - self._tip_y)
        pt_src = POINT(0, 0)
        sz = SIZE(s, s)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        ok = bool(u32.UpdateLayeredWindow(
            self._hwnd, hdc_scr, ctypes.byref(pt_dst), ctypes.byref(sz),
            hdc_mem, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA,
        ))
        g32.SelectObject(hdc_mem, old)
        g32.DeleteObject(hbmp)
        g32.DeleteDC(hdc_mem)
        u32.ReleaseDC(None, hdc_scr)
        return ok

    def glide_to(self, target_x: int, target_y: int, duration_ms: int = 260, click_ripple: bool = True):
        """Fa scivolare fluidamente a 60fps il cursore AI fino a (target_x, target_y)."""
        if not self._ready.wait(timeout=1.5) or not self._hwnd:
            return
        with self._lock:
            if self._hide_timer is not None:
                self._hide_timer.cancel()
                self._hide_timer = None
            sx, sy = self._cur_x, self._cur_y
            tx, ty = float(target_x), float(target_y)
            # Disegna PRIMA di mostrare la finestra: ZERO flash/box neri!
            if not self._draw_at(sx, sy, self._base_sprite):
                return
            u32.ShowWindow(self._hwnd, 8)  # SW_SHOWNA (non ruba mai il focus!)
            steps = max(6, int(round(duration_ms / 16.0)))
            for i in range(1, steps + 1):
                t = i / steps
                ease = 1.0 - (1.0 - t) ** 3
                cx = sx + (tx - sx) * ease
                cy = sy + (ty - sy) * ease
                self._draw_at(cx, cy, self._base_sprite)
                time.sleep(0.016)
            self._cur_x, self._cur_y = tx, ty
            if click_ripple:
                for spr in self._ripples:
                    self._draw_at(tx, ty, spr)
                    time.sleep(0.020)
            self._hide_timer = threading.Timer(0.85, self._hide_if_idle)
            self._hide_timer.daemon = True
            self._hide_timer.start()

    def _hide_if_idle(self):
        if self._hwnd:
            u32.ShowWindow(self._hwnd, 0)  # SW_HIDE


_cursor_singleton: SmoothAICursor | None = None


def get_cursor() -> SmoothAICursor:
    global _cursor_singleton
    if _cursor_singleton is None:
        _cursor_singleton = SmoothAICursor()
    return _cursor_singleton
