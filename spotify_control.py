"""Tiny Windows remote for Spotify. No login, no API key, no dependencies."""

import ctypes
import math
import random
import subprocess
import sys
import tkinter as tk
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

KEYS = {"prev": 0xB1, "play_pause": 0xB3, "next": 0xB0}
KEY_UP = 0x0002

# Spectacular-theme palette (dark, Spotify-green accent)
BG = "#07070d"
CARD = "#14141f"
CARD_HI = "#232333"
ACCENT = "#1db954"
ACCENT_HI = "#1ed760"
FG = "#f4f4f8"
MUTED = "#8a8a9e"
TRANSPARENT = "#ff00ff"  # color key for rounded corners on Windows
WIDTH, HEIGHT, PAD, RADIUS = 200, 300, 6, 14
COVER = 64


def press(action):
    vk = KEYS[action]
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, KEY_UP, 0)


# --- Windows system volume via Core Audio COM (stdlib only) ---
class _GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


def _guid(text):
    import uuid
    g = _GUID()
    ctypes.memmove(g.b, uuid.UUID(text).bytes_le, 16)
    return g


_CLSID_MMDEVICE_ENUMERATOR = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
_IID_IMMDEVICE_ENUMERATOR = _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
_IID_IAUDIO_ENDPOINT_VOLUME = _guid("5CDF2C82-841E-4546-9722-0CF74078229A")
_CLSCTX_ALL = 23
_ole32 = ctypes.windll.ole32
_ole32.CoInitialize(None)


def _com(obj, index, restype, argtypes, *args):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0]
    fn = ctypes.cast(vtbl + index * ctypes.sizeof(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p))[0]
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(fn)(obj, *args)


def _endpoint_volume():
    """IAudioEndpointVolume for the default render device, or None. Caller releases."""
    try:
        enum = ctypes.c_void_p()
        if _ole32.CoCreateInstance(ctypes.byref(_CLSID_MMDEVICE_ENUMERATOR), None, _CLSCTX_ALL,
                                   ctypes.byref(_IID_IMMDEVICE_ENUMERATOR), ctypes.byref(enum)) != 0 or not enum:
            return None
        device = ctypes.c_void_p()
        try:
            # eRender=0, eMultimedia=1
            if _com(enum, 4, ctypes.HRESULT,
                    [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)], 0, 1,
                    ctypes.byref(device)) != 0 or not device:
                return None
            vol = ctypes.c_void_p()
            try:
                if _com(device, 3, ctypes.HRESULT,
                        [ctypes.POINTER(_GUID), ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
                        ctypes.byref(_IID_IAUDIO_ENDPOINT_VOLUME), _CLSCTX_ALL, None, ctypes.byref(vol)) != 0 or not vol:
                    return None
                return vol
            finally:
                _com(device, 2, ctypes.c_ulong, [])
        finally:
            _com(enum, 2, ctypes.c_ulong, [])
    except (OSError, ValueError, AttributeError):
        return None


def system_volume():
    """Master volume 0.0-1.0, or None if unavailable."""
    vol = _endpoint_volume()
    if not vol:
        return None
    try:
        level = ctypes.c_float()
        if _com(vol, 9, ctypes.HRESULT, [ctypes.POINTER(ctypes.c_float)], ctypes.byref(level)) != 0:
            return None
        return min(1.0, max(0.0, float(level.value)))
    except (OSError, ValueError):
        return None
    finally:
        _com(vol, 2, ctypes.c_ulong, [])


def set_system_volume(level):
    """Set master volume 0.0-1.0. Returns True on success."""
    vol = _endpoint_volume()
    if not vol:
        return False
    try:
        level = min(1.0, max(0.0, float(level)))
        return _com(vol, 7, ctypes.HRESULT, [ctypes.c_float, ctypes.c_void_p], level, None) == 0
    except (OSError, ValueError):
        return False
    finally:
        _com(vol, 2, ctypes.c_ulong, [])


def spotify_title():
    """Spotify's window title, which shows the current track while playing."""
    titles = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if buf.value.lower().endswith("spotify"):
                    titles.append(buf.value)
        return True

    user32.EnumWindows(proc_type(visit), 0)
    return " | ".join(titles).removesuffix(" - Spotify") if titles else "Playing track will show here"


_COVER_PS = r'''
$ErrorActionPreference = 'SilentlyContinue'
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  Add-Type -AssemblyName System.Drawing
  $asTaskGeneric = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
  } | Select-Object -First 1
  function Await($operation, $resultType) {
    $netTask = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($operation))
    if (-not $netTask.Wait(3000)) { return $null }
    return $netTask.Result
  }
  $managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
  $manager = Await ($managerType::RequestAsync()) $managerType
  if ($null -eq $manager) { return }
  $session = $manager.GetCurrentSession()
  if ($null -eq $session) { return }
  $propertiesType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
  $properties = Await ($session.TryGetMediaPropertiesAsync()) $propertiesType
  if ($null -eq $properties -or $null -eq $properties.Thumbnail) { return }
  $streamType = [Windows.Storage.Streams.IRandomAccessStreamWithContentType,Windows.Storage.Streams,ContentType=WindowsRuntime]
  $stream = Await ($properties.Thumbnail.OpenReadAsync()) $streamType
  if ($null -eq $stream) { return }
  $netStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStream($stream)
  $image = [System.Drawing.Image]::FromStream($netStream)
  $out = [System.IO.MemoryStream]::new()
  $image.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
  [Convert]::ToBase64String($out.ToArray())
} catch { }
'''


def music_cover():
    """Base64 PNG of the current Windows media-session thumbnail, or None."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _COVER_PS],
            capture_output=True, text=True, encoding="utf-8", timeout=5, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = result.stdout.strip()
    if not output:
        return None
    return output.splitlines()[-1].strip() or None


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    """Rounded rectangle on a canvas (smooth polygon approximation)."""
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class RoundButton(tk.Canvas):
    """Flat rounded button with hover/press states; drawn vector icon or text."""

    def __init__(self, parent, text, command, size=76, accent=False, font=("Segoe UI", 10, "bold"), icon=None):
        super().__init__(parent, width=size, height=size, bg=CARD, highlightthickness=0, bd=0, cursor="hand2")
        self._text, self._command, self._size, self._font, self._icon = text, command, size, font, icon
        self._fill = ACCENT if accent else CARD_HI
        self._fill_hi = ACCENT_HI if accent else "#2e2e42"
        self._fg = "#000000" if accent else FG
        self._active = False
        self._draw()
        self.bind("<Enter>", lambda e: self._draw(hover=True))
        self.bind("<Leave>", lambda e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def _draw(self, hover=False, inset=0):
        self.delete("all")
        fill = self._fill_hi if hover or self._active else self._fill
        round_rect(self, inset, inset, self._size - inset, self._size - inset,
                   max(4, self._size // 2 - inset), fill=fill, outline="")
        if self._icon:
            self._draw_icon(self._icon, self._size / 2, self._size / 2, self._size * 0.22 - inset)
        else:
            self.create_text(self._size / 2, self._size / 2, text=self._text, fill=self._fg, font=self._font)

    def _draw_icon(self, kind, cx, cy, s):
        color = self._fg
        if kind == "prev":  # bar + triangle pointing left
            self.create_rectangle(cx - s, cy - s, cx - s + 3, cy + s, fill=color, outline="")
            self.create_polygon(cx - s + 5, cy - s * 1.05, cx - s + 5, cy + s * 1.05, cx + s, cy, fill=color, outline="")
        elif kind == "next":  # bar + triangle pointing right
            self.create_rectangle(cx + s - 3, cy - s, cx + s, cy + s, fill=color, outline="")
            self.create_polygon(cx + s - 5, cy - s * 1.05, cx + s - 5, cy + s * 1.05, cx - s, cy, fill=color, outline="")
        else:  # play/pause toggle: play triangle
            self.create_polygon(cx - s * 0.8, cy - s * 1.15, cx - s * 0.8, cy + s * 1.15, cx + s * 1.1, cy,
                                fill=color, outline="")

    def _press(self, _):
        self._active = True
        self._draw(hover=True, inset=2)

    def _release(self, event):
        self._active = False
        hover = 0 <= event.x <= self._size and 0 <= event.y <= self._size
        self._draw(hover=hover)
        if hover and self._command:
            self._command()


class VolumeSlider(tk.Canvas):
    """Modern rounded slider, 0-100; programmatic set() never fires command."""

    def __init__(self, parent, command=None, height=26, **kw):
        super().__init__(parent, height=height, bg=CARD, highlightthickness=0, bd=0, cursor="hand2", **kw)
        self._command = command
        self._value = 0.0
        self._dragging = False
        self._knob_r = 6
        self._track_h = 3
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)

    @property
    def dragging(self):
        return self._dragging

    def get(self):
        return self._value

    def set(self, value):
        self._value = min(100.0, max(0.0, float(value)))
        self._draw()

    def _geometry(self):
        pad = self._knob_r + 2
        width = max(self.winfo_width(), 2 * pad + 1)
        return pad, width - pad, self.winfo_height() / 2

    def _draw(self):
        self.delete("all")
        left, right, cy = self._geometry()
        self.create_line(left, cy, right, cy, fill=CARD_HI, width=self._track_h, capstyle="round")
        knob_x = left + (right - left) * self._value / 100.0
        self.create_line(left, cy, knob_x, cy, fill=ACCENT, width=self._track_h, capstyle="round")
        r = self._knob_r
        self.create_oval(knob_x - r, cy - r, knob_x + r, cy + r,
                         fill=ACCENT_HI if self._dragging else ACCENT, outline=CARD, width=2)

    def _press(self, event):
        self._dragging = True
        self._update_from_x(event.x)

    def _motion(self, event):
        if self._dragging:
            self._update_from_x(event.x)

    def _release(self, event):
        self._dragging = False
        self._update_from_x(event.x)

    def _update_from_x(self, x):
        left, right, _ = self._geometry()
        self._value = min(100.0, max(0.0, (x - left) / max(1.0, right - left) * 100.0))
        self._draw()
        if self._command:
            self._command(self._value)


class Equalizer(tk.Canvas):
    """Decorative animated equalizer (no audio tap; it just looks alive)."""

    BARS = 10

    def __init__(self, parent, width, height=34):
        super().__init__(parent, width=width, height=height, bg=CARD, highlightthickness=0, bd=0)
        self._ew, self._eh = width, height
        self._phase = [random.uniform(0, math.tau) for _ in range(self.BARS)]
        self._levels = [0.3] * self.BARS
        self._alive = True
        self.bind("<Destroy>", lambda e: setattr(self, "_alive", False))
        self._tick()

    def _tick(self):
        if not self._alive:
            return
        self.delete("all")
        bar_w = self._ew / self.BARS
        for i, phase in enumerate(self._phase):
            phase += 0.18
            self._phase[i] = phase
            target = 0.25 + 0.7 * abs(math.sin(phase)) * random.uniform(0.5, 1.0)
            self._levels[i] += (target - self._levels[i]) * 0.35
            h = max(2, self._levels[i] * (self._eh - 4))
            x = i * bar_w + bar_w * 0.18
            w = bar_w * 0.64
            color = ACCENT if i % 3 else ACCENT_HI
            round_rect(self, x, self._eh - h, x + w, self._eh - 2, min(w / 2, h / 2), fill=color, outline="")
        self.after(60, self._tick)


def main():
    root = tk.Tk()
    root.title("Spotify Controller")
    root.overrideredirect(True)          # frameless: we draw our own chrome
    root.resizable(False, False)
    root.attributes("-topmost", True)    # always on top
    root.attributes("-transparentcolor", TRANSPARENT)
    root.configure(bg=TRANSPARENT)
    root.geometry(f"{WIDTH}x{HEIGHT}")

    # Rounded card shell with transparent corners
    shell = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg=TRANSPARENT, highlightthickness=0, bd=0)
    shell.pack(fill="both", expand=True)
    round_rect(shell, 1, 1, WIDTH - 1, HEIGHT - 1, RADIUS, fill=CARD, outline="#2a2a3d")
    card = tk.Frame(shell, bg=CARD)
    shell.create_window(WIDTH // 2, HEIGHT // 2, window=card,
                        width=WIDTH - 2 * PAD, height=HEIGHT - 2 * PAD)

    # --- custom title bar: drag to move, Esc / ✕ to close ---
    bar = tk.Frame(card, bg=CARD, height=24)
    bar.pack(fill="x")
    bar.pack_propagate(False)
    title = tk.Label(bar, text="Spotify Controller", fg=FG, bg=CARD, font=("Segoe UI Semibold", 9))
    title.pack(side="left", padx=8)
    close = tk.Label(bar, text="✕", fg=MUTED, bg=CARD, font=("Segoe UI", 10), cursor="hand2", padx=8)
    close.pack(side="right")
    close.bind("<Button-1>", lambda e: root.destroy())
    close.bind("<Enter>", lambda e: close.config(fg="#ff5555"))
    close.bind("<Leave>", lambda e: close.config(fg=MUTED))

    def start_move(event):
        root._drag_x, root._drag_y = event.x, event.y

    def do_move(event):
        x = root.winfo_x() + event.x - root._drag_x
        y = root.winfo_y() + event.y - root._drag_y
        root.geometry(f"+{x}+{y}")

    for widget in (bar, title):
        widget.bind("<ButtonPress-1>", start_move)
        widget.bind("<B1-Motion>", do_move)
    root.bind("<Escape>", lambda e: root.destroy())

    # accent underline
    tk.Frame(card, bg=ACCENT, height=2).pack(fill="x")

    # --- now playing ---
    now = tk.Frame(card, bg=CARD)
    now.pack(pady=(8, 2), padx=8, fill="x")
    cover = tk.Canvas(now, width=COVER, height=COVER, bg=CARD_HI, highlightthickness=0, bd=0)
    cover.pack(side="left", padx=(0, 8))
    status = tk.Label(now, text="", fg=FG, bg=CARD, font=("Segoe UI", 9, "bold"),
                      wraplength=WIDTH - 2 * PAD - COVER - 24, justify="left", anchor="w")
    status.pack(side="left", fill="both", expand=True, pady=(2, 0))
    Equalizer(card, width=WIDTH - 2 * PAD - 24, height=18).pack(pady=(0, 6))

    def draw_cover(title):
        cover.delete("all")
        round_rect(cover, 0, 0, COVER, COVER, 12, fill=CARD_HI, outline="#2a2a3d")
        cover.create_rectangle(6, COVER - 24, COVER - 6, COVER - 6, fill=ACCENT, outline="")
        cover.create_oval(COVER // 2 - 10, COVER // 2 - 18, COVER // 2 + 10, COVER // 2 + 2,
                          fill=ACCENT_HI, outline="")
        cover.create_rectangle(COVER // 2 - 2, COVER // 2 - 18, COVER // 2, COVER // 2 - 6,
                               fill=FG, outline="")
        initial = (title.strip()[:1] or "♪").upper()
        cover.create_text(COVER // 2, COVER // 2 - 6, text=initial, fill=FG, font=("Segoe UI Semibold", 16))
        cover.create_text(COVER // 2, COVER - 14, text="no cover yet", fill="#0b1f10",
                          font=("Segoe UI", 6, "bold"))

    def refresh():
        title = spotify_title()
        status.config(text=title)
        try:
            data = music_cover()
            if data:
                photo = tk.PhotoImage(data=data)
                factor = max(1, max(photo.width(), photo.height()) // COVER)
                if factor > 1:
                    photo = photo.subsample(factor, factor)
                cover.delete("all")
                cover.create_image(COVER // 2, COVER // 2, image=photo)
                cover._photo = photo  # keep the image referenced while displayed
                return
        except tk.TclError:
            pass
        draw_cover(title)

    def command(action):
        press(action)
        root.after(400, refresh)

    # --- transport controls ---
    row = tk.Frame(card, bg=CARD)
    row.pack(pady=(2, 4))
    RoundButton(row, "Prev", lambda: command("prev"), size=42, icon="prev").pack(side="left", padx=3)
    RoundButton(row, "Play / Pause", lambda: command("play_pause"), size=54, accent=True, icon="play_pause").pack(side="left", padx=3)
    RoundButton(row, "Next", lambda: command("next"), size=42, icon="next").pack(side="left", padx=3)

    # --- volume slider (Windows system volume) ---
    vol = tk.Frame(card, bg=CARD)
    vol.pack(pady=(4, 0), padx=8, fill="x")
    tk.Label(vol, text="system volume", fg=MUTED, bg=CARD, font=("Segoe UI", 7)).pack(side="left", padx=(0, 4))

    def on_vol_change(value):
        set_system_volume(value / 100.0)

    vol_scale = VolumeSlider(vol, command=on_vol_change, height=18)
    vol_scale.pack(side="left", fill="x", expand=True, pady=3)

    def sync_volume():
        if not vol_scale.dragging:
            current = system_volume()
            if current is not None:
                target = int(round(current * 100))
                if int(round(vol_scale.get())) != target:
                    vol_scale.set(target)

    tk.Label(card, text="Windows media keys · open Spotify first", fg=MUTED, bg=CARD,
             font=("Segoe UI", 7), wraplength=WIDTH - 2 * PAD).pack(pady=(4, 0))

    def poll():
        refresh()
        sync_volume()
        root.after(2000, poll)

    poll()
    root.mainloop()


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        print(spotify_title())
    else:
        main()
