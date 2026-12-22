"""
visual_overlay.py — Overlay grafici leggerissimi (zero dipendenze extra, solo Tkinter + Win32):
1. show_spotlight(): cerchio luminoso click-through sullo schermo per indicare un punto esatto.
2. SnipSelector: cattura ritaglio schermo in alta definizione (Ctrl+Shift+S -> Snip-to-Ask).
"""
import ctypes
import io
import tkinter as tk

import mss
from PIL import Image

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020


def _make_click_through(hwnd: int):
    try:
        u32 = ctypes.windll.user32
        style = u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)
    except Exception:
        pass


def show_spotlight(root: tk.Tk, x: int, y: int, label: str = "", duration_ms: int = 3200):
    """Disegna un anello luminoso pulsante + etichetta sopra (x, y) senza bloccare il mouse."""
    size = 130
    lbl_h = 34 if label else 0
    w = max(size, min(360, len(label) * 9 + 44)) if label else size
    h = size + lbl_h
    left = max(0, x - w // 2)
    top = max(0, y - size // 2)

    key_color = "#010203"
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.attributes("-transparentcolor", key_color)
    win.configure(bg=key_color)
    win.geometry(f"{w}x{h}+{left}+{top}")

    cv = tk.Canvas(win, width=w, height=h, bg=key_color, highlightthickness=0)
    cv.pack(fill="both", expand=True)

    cx, cy = w // 2, size // 2
    outer = cv.create_oval(cx - 46, cy - 46, cx + 46, cy + 46, outline="#19C3A8", width=4)
    inner = cv.create_oval(cx - 28, cy - 28, cx + 28, cy + 28, outline="#7CEBD9", width=2)
    cv.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#F4B266", outline="")

    if label:
        cv.create_rectangle(6, size + 2, w - 6, h - 2, fill="#0F1720", outline="#19C3A8", width=2)
        cv.create_text(w // 2, size + lbl_h // 2 + 1, text=label[:42], fill="#F2F6F9", font=("Segoe UI", 9, "bold"))

    win.update_idletasks()
    _make_click_through(win.winfo_id())

    state = {"step": 0}

    def _pulse():
        if not win.winfo_exists():
            return
        s = state["step"]
        r1 = 42 + (s % 8) * 2
        r2 = 24 + ((s + 4) % 8) * 1.5
        cv.coords(outer, cx - r1, cy - r1, cx + r1, cy + r1)
        cv.coords(inner, cx - r2, cy - r2, cx + r2, cy + r2)
        state["step"] = s + 1
        win.after(70, _pulse)

    _pulse()
    win.after(duration_ms, lambda: win.destroy() if win.winfo_exists() else None)


_active_annotations: list[tk.Toplevel] = []

_ANNOT_COLORS = {
    "teal":   ("#22E5B8", "#0B161A"),
    "amber":  ("#F5B74F", "#1A140A"),
    "violet": ("#A78BFA", "#141020"),
    "blue":   ("#38BDF8", "#0B1520"),
    "red":    ("#F87171", "#1D0E12"),
}


def clear_annotations():
    """Rimuove subito tutte le annotazioni flottanti sullo schermo."""
    for w in list(_active_annotations):
        try:
            if w.winfo_exists():
                w.destroy()
        except Exception:
            pass
    _active_annotations.clear()


def show_annotation(root: tk.Tk, x: int, y: int, text: str, duration_ms: int = 14000, color: str = "teal"):
    """Scrive una nota/spiegazione flottante stile Skydive direttamente sopra un punto dello schermo (click-through)."""
    msg = (text or "").strip()
    if not msg:
        return
    accent, bg_fill = _ANNOT_COLORS.get((color or "teal").lower(), _ANNOT_COLORS["teal"])

    # Calcola dimensioni pulite con wrapping
    max_chars = 38
    words = msg.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= max_chars:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:5]
    wrapped = "\n".join(lines)

    box_w = max(160, min(340, max(len(ln) for ln in lines) * 8 + 30))
    box_h = len(lines) * 20 + 20
    pad_l = 22  # spazio per il pallino luminoso puntatore a sinistra
    total_w = box_w + pad_l + 6
    total_h = max(36, box_h + 6)

    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    left = max(8, min(sw - total_w - 8, x - 10))
    top = max(8, min(sh - total_h - 8, y - total_h // 2))

    key_color = "#010203"
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.attributes("-transparentcolor", key_color)
    win.configure(bg=key_color)
    win.geometry(f"{total_w}x{total_h}+{left}+{top}")

    cv = tk.Canvas(win, width=total_w, height=total_h, bg=key_color, highlightthickness=0)
    cv.pack(fill="both", expand=True)

    # Pallino puntatore luminoso + linea di collegamento
    py = total_h // 2
    cv.create_oval(2, py - 6, 14, py + 6, fill=accent, outline="#FFFFFF", width=1.5)
    cv.create_line(14, py, pad_l, py, fill=accent, width=2)

    # Card scura con bordo accent
    cv.create_rectangle(pad_l, 3, pad_l + box_w, 3 + box_h, fill=bg_fill, outline=accent, width=2)
    cv.create_text(
        pad_l + 12, 3 + box_h // 2,
        text=wrapped,
        fill="#F4F7FB",
        font=("Segoe UI", 10, "bold"),
        anchor="w",
        justify="left",
    )

    win.update_idletasks()
    _make_click_through(win.winfo_id())
    _active_annotations.append(win)

    def _close():
        if win in _active_annotations:
            _active_annotations.remove(win)
        if win.winfo_exists():
            win.destroy()

    win.after(max(3000, min(30000, duration_ms)), _close)


_hints_win: tk.Toplevel | None = None


def clear_number_hints():
    """Chiude subito l'overlay numerico (stile Opensky / Vimium)."""
    global _hints_win
    if _hints_win is not None:
        try:
            if _hints_win.winfo_exists():
                _hints_win.destroy()
        except Exception:
            pass
        _hints_win = None


def show_number_hints(root: tk.Tk, items: list[dict], duration_ms: int = 18000):
    """Mostra badge numerati [1], [2], [3]... sopra tutti gli elementi UI reali (click-through)."""
    global _hints_win
    clear_number_hints()
    if not items:
        return

    u32 = ctypes.windll.user32
    sw = u32.GetSystemMetrics(0)
    sh = u32.GetSystemMetrics(1)

    key_color = "#010203"
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.attributes("-transparentcolor", key_color)
    win.configure(bg=key_color)
    win.geometry(f"{sw}x{sh}+0+0")

    cv = tk.Canvas(win, width=sw, height=sh, bg=key_color, highlightthickness=0)
    cv.pack(fill="both", expand=True)

    for idx, it in enumerate(items, 1):
        cx = int(it.get("x", 0))
        cy = int(it.get("y", 0))
        if cx < 0 or cy < 0 or cx > sw or cy > sh:
            continue
        lbl = str(idx)
        hw = 11 if idx < 10 else 15
        hh = 10
        x1, y1 = max(2, cx - hw), max(2, cy - hh)
        x2, y2 = min(sw - 2, cx + hw), min(sh - 2, cy + hh)
        cv.create_rectangle(x1, y1, x2, y2, fill="#0B161A", outline="#22E5B8", width=2)
        cv.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=lbl, fill="#22E5B8", font=("Segoe UI", 9, "bold"))

    win.update_idletasks()
    _make_click_through(win.winfo_id())
    _hints_win = win
    win.after(max(4000, min(35000, duration_ms)), clear_number_hints)


_toast_win: tk.Toplevel | None = None


def show_toast(root: tk.Tk, text: str, duration_ms: int = 2300, color: str = "teal"):
    """Piccolo toast traslucido di 1 riga sotto la Micro-Perla (click-through, zero disturbo)."""
    global _toast_win
    if _toast_win is not None:
        try:
            if _toast_win.winfo_exists():
                _toast_win.destroy()
        except Exception:
            pass
        _toast_win = None

    msg = " ".join(str(text or "").split())[:58]
    if not msg:
        return
    accent, bg_fill = _ANNOT_COLORS.get((color or "teal").lower(), _ANNOT_COLORS["teal"])

    u32 = ctypes.windll.user32
    sw = u32.GetSystemMetrics(0)
    w = max(140, min(420, len(msg) * 7 + 34))
    h = 28
    left = max(8, (sw - w) // 2)
    top = 56

    key_color = "#010203"
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.attributes("-transparentcolor", key_color)
    win.configure(bg=key_color)
    win.geometry(f"{w}x{h}+{left}+{top}")

    cv = tk.Canvas(win, width=w, height=h, bg=key_color, highlightthickness=0)
    cv.pack(fill="both", expand=True)
    cv.create_rectangle(1, 1, w - 1, h - 1, fill=bg_fill, outline=accent, width=1.5)
    cv.create_text(w // 2, h // 2, text=msg, fill="#F4F7FB", font=("Segoe UI", 9, "bold"))

    win.update_idletasks()
    _make_click_through(win.winfo_id())
    _toast_win = win
    win.after(max(1000, min(6000, duration_ms)), lambda: win.destroy() if win.winfo_exists() else None)


class SnipSelector:
    """Selettore rettangolare fullscreen leggero per catturare un'area precisa in alta risoluzione."""

    def __init__(self, root: tk.Tk, on_captured):
        self.root = root
        self.on_captured = on_captured
        self.start_x = 0
        self.start_y = 0
        self.rect_id = None

        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.24)
        self.win.configure(bg="#09131C", cursor="crosshair")
        self.win.geometry(f"{sw}x{sh}+0+0")

        self.cv = tk.Canvas(self.win, bg="#09131C", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.create_text(
            sw // 2, 42,
            text="Trascina per ritagliare la zona da far vedere a AtoMic · ESC per annullare",
            fill="#7CEBD9",
            font=("Segoe UI", 12, "bold"),
        )

        self.cv.bind("<ButtonPress-1>", self._on_down)
        self.cv.bind("<B1-Motion>", self._on_drag)
        self.cv.bind("<ButtonRelease-1>", self._on_up)
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        self.win.focus_force()

    def _on_down(self, ev):
        self.start_x, self.start_y = ev.x_root, ev.y_root
        if self.rect_id:
            self.cv.delete(self.rect_id)
        self.rect_id = self.cv.create_rectangle(
            self.start_x, self.start_y, self.start_x, self.start_y,
            outline="#19C3A8", width=3, fill="#19C3A8", stipple="gray25",
        )

    def _on_drag(self, ev):
        if self.rect_id:
            self.cv.coords(self.rect_id, self.start_x, self.start_y, ev.x_root, ev.y_root)

    def _on_up(self, ev):
        x1, y1 = min(self.start_x, ev.x_root), min(self.start_y, ev.y_root)
        x2, y2 = max(self.start_x, ev.x_root), max(self.start_y, ev.y_root)
        self.win.destroy()
        if (x2 - x1) < 20 or (y2 - y1) < 20:
            return
        self.root.after(120, lambda: self._capture(x1, y1, x2, y2))

    def _capture(self, x1: int, y1: int, x2: int, y2: int):
        try:
            with mss.mss() as sct:
                raw = sct.grab({"left": x1, "top": y1, "width": x2 - x1, "height": y2 - y1})
                img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=88, optimize=True)
                self.on_captured(buf.getvalue(), (x1, y1, x2, y2))
        except Exception:
            pass
