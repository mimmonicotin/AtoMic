"""
pearl_orb.py — Micro-Perla nativa Win32 con vero Alpha Per-Pixel (UpdateLayeredWindow + PIL 4x).
ZERO contorni, ZERO bordi seghettati, ZERO quadrati: solo una sfera luminosa morbida 28px
con bagliore soffuso che sfuma a trasparenza totale sul desktop.
"""
import ctypes
import ctypes.wintypes as wt
import math
import threading
import time
from PIL import Image

u32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32
u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DefWindowProcW.restype = ctypes.c_longlong

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEMOVE = 0x0200
WM_DESTROY = 0x0002
WM_APP_UPDATE = 0x8001
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wt.LONG), ("cy", wt.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
    ]


# Palette unificata col Launch Film v2: Carbon / Atomic Ember / Cobalt
STATE_COLORS = {
    "listen":    ((255, 118, 72),  (255, 79, 31)),   # Atomic Ember (In ascolto)
    "busy":      ((255, 224, 150), (245, 158, 11)),  # Ambra (Parla / Esegue)
    "audiopc":   ((96, 165, 250),  (59, 130, 246)),  # Cobalt (Audio PC)
    "translate": ((147, 197, 253), (37, 99, 235)),   # Cobalt Chiaro (Traduttore Live)
    "dictate":   ((196, 165, 255), (139, 92, 246)),  # Viola (Dettatura Smart)
    "muted":     ((248, 128, 128), (185, 45, 58)),   # Rosso Rubino morbido (Muto)
}


def _render_pearl_bgra(size: int, state: str) -> bytes:
    """Genera una Micro-Perla RGBA anti-aliased senza alcun contorno netto (sfumatura morbida -> alpha 0)."""
    core_rgb, glow_rgb = STATE_COLORS.get(state, STATE_COLORS["listen"])
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = img.load()
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    r_orb = size * 0.28       # nucleo sferico morbido (~13px su canvas 46px)
    r_max = size * 0.49       # alone che sfuma dolcemente a 0

    for y in range(size):
        for x in range(size):
            dx = x - cx
            dy = y - cy
            dist = math.hypot(dx, dy)
            if dist >= r_max:
                continue

            if dist <= r_orb:
                # Sfera 3D morbida con riflesso speculare in alto a sinistra
                nx = (dx / r_orb)
                ny = (dy / r_orb)
                nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
                # Luce principale dall'alto-sinistra
                spec = max(0.0, (-0.45 * nx - 0.50 * ny + 0.74 * nz)) ** 6
                shade = 0.45 + 0.55 * nz
                r = int(min(255, core_rgb[0] * shade + 255 * spec * 0.72))
                g = int(min(255, core_rgb[1] * shade + 255 * spec * 0.72))
                b = int(min(255, core_rgb[2] * shade + 255 * spec * 0.72))
                # Bordo sfera anti-aliased morbidissimo (zero contorno duro)
                edge_a = 1.0 if dist < r_orb - 1.4 else max(0.0, (r_orb - dist) / 1.4)
                a = int(min(255, 240 * edge_a + 110 * (1.0 - edge_a)))
            else:
                # Bagliore esterno ultra-morbido che sfuma a trasparenza 0
                t = (dist - r_orb) / max(1.0, (r_max - r_orb))
                falloff = (1.0 - t) ** 2.6
                r, g, b = glow_rgb
                a = int(120 * falloff)

            # Premoltiplica alpha (richiesto da UpdateLayeredWindow AC_SRC_ALPHA)
            af = a / 255.0
            px[x, y] = (int(b * af), int(g * af), int(r * af), a)

    return img.tobytes()


class FloatingPearl:
    """Finestra Win32 pura UpdateLayeredWindow: Micro-Perla senza contorni, trascinabile e cliccabile."""

    def __init__(self, on_click, size: int = 44):
        self.on_click = on_click
        self.size = size
        self.state = "listen"
        self.stealth = True
        self.hwnd = None
        self._stop = threading.Event()
        self._cache = {k: _render_pearl_bgra(size, k) for k in STATE_COLORS}
        self._dragging = False
        self._moved = False
        self._down_pt = (0, 0)
        self._win_pos = (0, 0)
        threading.Thread(target=self._run, daemon=True).start()

    def set_state(self, state: str):
        if state not in STATE_COLORS:
            state = "listen"
        if state != self.state:
            self.state = state
            if self.hwnd:
                u32.PostMessageW(self.hwnd, WM_APP_UPDATE, 0, 0)

    def set_stealth(self, enabled: bool):
        self.stealth = enabled
        if self.hwnd:
            u32.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE)

    def show(self):
        if self.hwnd:
            u32.ShowWindow(self.hwnd, 5)  # SW_SHOW

    def hide(self):
        if self.hwnd:
            u32.ShowWindow(self.hwnd, 0)  # SW_HIDE

    def stop(self):
        self._stop.set()
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)

    def _paint(self):
        if not self.hwnd:
            return
        bgra = self._cache[self.state]
        s = self.size
        hdc_scr = u32.GetDC(0)
        hdc_mem = g32.CreateCompatibleDC(hdc_scr)
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = s
        bmi.biHeight = -s  # top-down
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bits = ctypes.c_void_p()
        hbmp = g32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        old = g32.SelectObject(hdc_mem, hbmp)
        ctypes.memmove(bits, bgra, len(bgra))

        pt_src = POINT(0, 0)
        sz = SIZE(s, s)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        u32.UpdateLayeredWindow(self.hwnd, hdc_scr, None, ctypes.byref(sz), hdc_mem, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA)

        g32.SelectObject(hdc_mem, old)
        g32.DeleteObject(hbmp)
        g32.DeleteDC(hdc_mem)
        u32.ReleaseDC(0, hdc_scr)

    def _run(self):
        hinst = k32.GetModuleHandleW(None)
        cls_name = f"AtoMicPearlCls_{id(self)}"

        def wndproc(hwnd, msg, wp, lp):
            if msg == WM_APP_UPDATE:
                self._paint()
                return 0
            if msg == WM_LBUTTONDOWN:
                self._dragging = True
                self._moved = False
                pt = POINT()
                u32.GetCursorPos(ctypes.byref(pt))
                self._down_pt = (pt.x, pt.y)
                r = wt.RECT()
                u32.GetWindowRect(hwnd, ctypes.byref(r))
                self._win_pos = (r.left, r.top)
                u32.SetCapture(hwnd)
                return 0
            if msg == WM_MOUSEMOVE and self._dragging:
                pt = POINT()
                u32.GetCursorPos(ctypes.byref(pt))
                dx = pt.x - self._down_pt[0]
                dy = pt.y - self._down_pt[1]
                if abs(dx) > 4 or abs(dy) > 4:
                    self._moved = True
                    u32.SetWindowPos(hwnd, -1, self._win_pos[0] + dx, self._win_pos[1] + dy, 0, 0, 0x0001)
                return 0
            if msg == WM_LBUTTONUP and self._dragging:
                self._dragging = False
                u32.ReleaseCapture()
                if not self._moved and callable(self.on_click):
                    threading.Thread(target=self.on_click, daemon=True).start()
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
            return u32.DefWindowProcW(hwnd, msg, wp, lp)

        self._proc_ref = WNDPROC(wndproc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc_ref
        wc.hInstance = hinst
        wc.hCursor = u32.LoadCursorW(None, 32649)  # IDC_HAND
        wc.lpszClassName = cls_name
        u32.RegisterClassW(ctypes.byref(wc))

        sw = u32.GetSystemMetrics(0)
        x = (sw - self.size) // 2
        y = 10
        self.hwnd = u32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
            cls_name,
            "AtoMicPearl",
            WS_POPUP,
            x, y, self.size, self.size,
            None, None, hinst, None,
        )
        self.set_stealth(self.stealth)
        self._paint()
        u32.ShowWindow(self.hwnd, 5)

        msg = wt.MSG()
        while not self._stop.is_set() and u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))
