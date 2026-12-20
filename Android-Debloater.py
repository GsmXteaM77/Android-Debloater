#!/data/data/com.termux/files/usr/bin/env python3
# -*- coding: utf-8 -*-
# Android-Debloater v1.7 by GsmXteaM
# Build tanpa obfuscation untuk Termux (Root + Shizuku).
# Jalankan: python Android-Debloater.py

import colorsys
import html
import os
import re
import urllib.parse
import urllib.request
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

HOME = Path.home()
PREFIX = Path(os.environ.get("PREFIX", "/data/data/com.termux/files/usr"))
BACKUP_FILE = HOME / "debloat-disabled.txt"
BACKUP_SD = Path("/sdcard/Debloater/debloat-disabled-backup.txt")
KEEP_FILE = HOME / "debloat-keep.txt"
KEEP_SD = Path("/sdcard/Debloater/debloat-keep.txt")
SESSION_DIR = HOME / "debloat-sessions"
LOG_FILE = HOME / "debloat-log.txt"
LOG_SD = Path("/sdcard/Debloater/debloat-log.txt")
PROFILE_FILE = HOME / "debloat-profile.txt"
PROFILE_SD = Path("/sdcard/Debloater/debloat-profile.txt")
REPORT_FILE = HOME / "debloat-report.txt"
REPORT_SD = Path("/sdcard/Debloater/debloat-report.txt")
EXCLUDE_FILE = HOME / "debloat-exclude-counts.txt"
LABEL_CACHE_FILE = HOME / "debloat-label-cache.txt"
UNKNOWN_FILE = HOME / "debloat-unknown-system-apps.txt"
UNKNOWN_SD = Path("/sdcard/Debloater/debloat-unknown-system-apps.txt")
PERMISSION_FILE = HOME / "debloat-permission-audit.txt"
PERMISSION_SD = Path("/sdcard/Debloater/debloat-permission-audit.txt")
SCAN_FILE = HOME / "debloat-scan.txt"
SCAN_SD = Path("/sdcard/Debloater/debloat-scan.txt")
RESULT_CARD_SD = Path("/sdcard/Debloater/debloat-result-card.txt")
UNINSTALLED_FILE = HOME / "debloat-uninstalled.txt"
UNINSTALLED_SD = Path("/sdcard/Debloater/debloat-uninstalled.txt")
UI_CONFIG_FILE = HOME / "debloat-ui.txt"
VERSION = "1.7"
CLI_MODE = False
YES_MODE = False
CLEAR_DATA_MODE = False
BACKEND_MODE = os.environ.get("DEBLOAT_MODE", "auto").strip().lower()
if BACKEND_MODE not in ("auto", "root", "shizuku"):
    BACKEND_MODE = "auto"

def _saved_theme():
    env_theme = os.environ.get("DEBLOAT_THEME", "").strip().lower()
    if env_theme:
        return env_theme
    try:
        for line in UI_CONFIG_FILE.read_text(
                encoding="utf-8-sig", errors="replace").splitlines():
            key, _, value = line.partition("=")
            if key.strip().lstrip("\ufeff") == "theme":
                return value.strip().lower()
    except Exception:
        pass
    return ""


USE_COLOR = (sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
             and "--no-color" not in sys.argv
             and _saved_theme() != "mono")


class C:
    RESET = "\033[0m" if USE_COLOR else ""
    BOLD = "\033[1m" if USE_COLOR else ""
    DIM = ""
    CYAN = "\033[38;2;45;230;180m" if USE_COLOR else ""
    BLUE = "\033[38;2;56;189;248m" if USE_COLOR else ""
    PURPLE = "\033[38;2;167;139;250m" if USE_COLOR else ""
    GREEN = "\033[38;2;74;222;128m" if USE_COLOR else ""
    YELLOW = "\033[38;2;250;204;21m" if USE_COLOR else ""
    RED = "\033[38;2;248;113;113m" if USE_COLOR else ""
    WHITE = "\033[38;2;241;245;249m" if USE_COLOR else ""
    GRAY = "\033[38;2;175;190;205m" if USE_COLOR else ""


def _term_metrics():
    if not sys.stdout.isatty():
        return 52, 0
    try:
        cols = shutil.get_terminal_size().columns
    except Exception:
        cols = 52
    width = max(30, min(52, cols - 1))
    margin = max(0, (cols - width) // 2)
    return width, margin


WIDTH, MARGIN = _term_metrics()


def refresh_width():
    global WIDTH, MARGIN
    if sys.stdout.isatty():
        WIDTH, MARGIN = _term_metrics()
    return WIDTH


class _CenteredStdout:

    _CSI_RE = re.compile(r"\033\[[0-9;?]*[A-Za-z]")
    _HOME_SEQS = ("\033[2J", "\033[3J", "\033[H", "\033[1;1H")

    def __init__(self, stream):
        self._stream = stream
        self._at_line_start = True

    def write(self, text):
        if not text:
            return 0
        out = []
        i = 0
        while i < len(text):
            ch = text[i]
            if ch in "\n\r":
                out.append(ch)
                self._at_line_start = True
                i += 1
                continue
            if ch == "\033":
                m = self._CSI_RE.match(text, i)
                if m:
                    seq = m.group(0)
                    if seq in self._HOME_SEQS:
                        out.append(seq)
                        self._at_line_start = True
                        i = m.end()
                        continue
                    if seq[-1] in "JKAB":
                        out.append(seq)
                        i = m.end()
                        continue
                    if self._at_line_start:
                        out.append(" " * MARGIN)
                        self._at_line_start = False
                    out.append(seq)
                    i = m.end()
                    continue
            if self._at_line_start:
                out.append(" " * MARGIN)
                self._at_line_start = False
            j = i
            while j < len(text) and text[j] not in "\n\r\033":
                j += 1
            out.append(text[i:j])
            i = j
        self._stream.write("".join(out))
        return len(text)

    def flush(self):
        self._stream.flush()

    def isatty(self):
        return self._stream.isatty()

    def __getattr__(self, name):
        return getattr(self._stream, name)


if sys.stdout.isatty():
    sys.stdout = _CenteredStdout(sys.stdout)


class _ResizeInterrupt(Exception):
    pass


_current_redraw = None
_progress_open = False


def _end_progress():
    global _progress_open
    if _progress_open:
        print()
        _progress_open = False
_pending_bytes = bytearray()
_in_prompt = False
_resize_pending = False
_resize_installed = False


def _on_resize(signum, frame):
    global _resize_pending
    if _in_prompt:
        raise _ResizeInterrupt()
    _resize_pending = True


def install_resize_handler():
    global _resize_installed
    if _resize_installed or not hasattr(signal, "SIGWINCH"):
        return
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return
    try:
        signal.signal(signal.SIGWINCH, _on_resize)
        _resize_installed = True
    except (ValueError, OSError, AttributeError):
        pass


def set_redraw(fn):
    global _current_redraw
    previous = _current_redraw
    _current_redraw = fn
    return previous


def _read_line(initial=""):
    global _in_prompt
    if not sys.stdin.isatty():
        _in_prompt = True
        try:
            return input()
        finally:
            _in_prompt = False
    try:
        import termios
        fd = sys.stdin.fileno()
        saved = termios.tcgetattr(fd)
    except Exception:
        _in_prompt = True
        try:
            return input()
        finally:
            _in_prompt = False
    chars = list(initial)
    raw = bytearray()
    mode = termios.tcgetattr(fd)
    mode[3] &= ~(termios.ICANON | termios.ECHO)
    mode[6][termios.VMIN] = 1
    mode[6][termios.VTIME] = 0
    _in_prompt = True
    try:
        termios.tcsetattr(fd, termios.TCSANOW, mode)
        while True:
            if _pending_bytes:
                data = bytes([_pending_bytes.pop(0)])
            else:
                data = os.read(fd, 1)
            if not data:
                raise EOFError
            byte = data[0]
            if byte in (10, 13):
                sys.stdout.write("\n")
                sys.stdout.flush()
                if isinstance(sys.stdout, _CenteredStdout):
                    sys.stdout._at_line_start = True
                return "".join(chars)
            if byte == 3:
                sys.stdout.write("^C\n")
                sys.stdout.flush()
                raise KeyboardInterrupt
            if byte == 4 and not chars:
                raise EOFError
            if byte in (8, 127):
                if chars:
                    chars.pop()
                    sys.stdout.write("\b \b")
                    sys.stdout.flush()
                continue
            if byte == 27:
                try:
                    import select
                    for _ in range(8):
                        ready, _, _ = select.select([fd], [], [], 0.05)
                        if not ready:
                            break
                        nxt = os.read(fd, 1)
                        if not nxt:
                            break
                        if nxt == b"[":
                            continue
                        if 64 <= nxt[0] <= 126:
                            break
                except Exception:
                    pass
                continue
            if byte < 32:
                continue
            raw += data
            try:
                ch = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            raw = bytearray()
            chars.append(ch)
            sys.stdout.write(ch)
            sys.stdout.flush()
    except _ResizeInterrupt:
        raise _ResizeInterrupt("".join(chars))
    finally:
        _in_prompt = False
        try:
            termios.tcsetattr(fd, termios.TCSANOW, saved)
        except Exception:
            pass


def prompt(text=""):
    global _resize_pending, _current_redraw
    _end_progress()
    install_resize_handler()
    typed = ""
    printed = None
    while True:
        reprint = False
        if _resize_pending:
            while _resize_pending:
                _resize_pending = False
                time.sleep(0.12)
            refresh_width()
            callback = _current_redraw
            if callback is not None:
                clear()
                try:
                    callback()
                except Exception:
                    pass
                finally:
                    _current_redraw = callback
                printed = None
            elif printed is not None and sys.stdout.isatty():
                label_len, printed_margin = printed
                cols = max(1, shutil.get_terminal_size().columns)
                total = printed_margin + label_len + _visible(typed)
                rows = max(1, -(-total // cols))
                sys.stdout.write("\033[1A" * (rows - 1) + "\r\033[J")
                sys.stdout.flush()
                reprint = True
        label = text() if callable(text) else text
        if reprint:
            label = label.lstrip("\n")
        if ">>" in label[:40]:
            label = label.replace(">>", _pill(">>", C.CYAN, filled=True), 1)
        if _visible(label) > WIDTH:
            label = "\n".join(_wrap_ansi(label, WIDTH)) + " "
        print(_ensure_color(label, C.WHITE) + f"{C.WHITE}{C.BOLD}" + typed, end="", flush=True)
        printed = (_visible(label.rsplit("\n", 1)[-1]), MARGIN)
        try:
            answer = _read_line(typed)
            sys.stdout.write(C.RESET)
            sys.stdout.flush()
            return answer
        except _ResizeInterrupt as exc:
            typed = exc.args[0] if exc.args else typed
            _resize_pending = True


def menu_prompt(text, render):
    previous = set_redraw(render)
    try:
        return prompt(text)
    finally:
        set_redraw(previous)

ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def _rgb(r, g, b):
    return f"\033[38;2;{r};{g};{b}m" if USE_COLOR else ""


THEMES = {
    "default": ((45, 230, 180), (56, 189, 248), (167, 139, 250)),
    "matrix": ((52, 255, 150), (34, 197, 94), (190, 242, 100)),
    "amber": ((255, 170, 80), (251, 113, 133), (192, 132, 252)),
    "ocean": ((45, 212, 191), (59, 130, 246), (99, 102, 241)),
    "mono": ((241, 245, 249), (203, 213, 225), (148, 163, 184)),
    "vanilla": ((255, 236, 190), (245, 197, 120), (255, 205, 160)),
    "strawberry": ((255, 150, 180), (255, 110, 160), (255, 190, 205)),
    "mint-choco": ((150, 245, 200), (110, 220, 180), (215, 165, 125)),
    "matcha": ((190, 230, 150), (140, 215, 130), (240, 240, 200)),
    "taro": ((205, 180, 255), (180, 150, 250), (240, 200, 240)),
    "mango": ((255, 200, 90), (255, 165, 80), (255, 225, 140)),
    "bubblegum": ((140, 220, 255), (255, 160, 220), (200, 180, 255)),
    "cookies": ((245, 230, 205), (225, 185, 135), (195, 155, 115)),
    "sunset": ((255, 170, 90), (255, 120, 130), (195, 145, 255)),
    "sakura": ((255, 190, 215), (255, 160, 200), (240, 220, 255)),
    "cyberpunk": ((255, 240, 80), (255, 90, 205), (80, 240, 255)),
    "tron": ((120, 240, 255), (90, 215, 255), (185, 250, 255)),
    "vaporwave": ((255, 150, 230), (185, 165, 255), (130, 240, 240)),
    "synthwave": ((255, 125, 205), (255, 175, 95), (195, 145, 255)),
    "nebula": ((215, 165, 255), (255, 155, 215), (145, 205, 255)),
    "lava": ((255, 195, 85), (255, 135, 75), (255, 225, 135)),
    "frost": ((200, 245, 255), (155, 228, 255), (235, 255, 250)),
    "hologram": ((165, 255, 230), (175, 215, 255), (255, 195, 255)),
    "tokyo-night": ((157, 170, 255), (255, 130, 200), (125, 230, 255)),
    "shibuya": ((255, 110, 200), (90, 230, 255), (255, 200, 240)),
    "akihabara": ((120, 255, 190), (255, 120, 255), (255, 230, 90)),
    "shinjuku": ((255, 120, 160), (255, 210, 90), (140, 190, 255)),
    "asakusa": ((255, 130, 90), (255, 205, 100), (255, 235, 200)),
    "ginza": ((255, 215, 130), (225, 232, 245), (255, 240, 210)),
    "harajuku": ((255, 175, 220), (175, 230, 255), (255, 240, 180)),
    "sumida": ((120, 200, 255), (255, 190, 110), (170, 240, 230)),
    "midnight": ((140, 175, 255), (190, 210, 255), (230, 238, 255)),
    "moonlight": ((220, 232, 255), (180, 205, 255), (245, 248, 255)),
    "starlight": ((255, 240, 200), (255, 220, 150), (200, 225, 255)),
    "aurora": ((130, 255, 195), (110, 240, 230), (190, 160, 255)),
    "eclipse": ((255, 205, 130), (240, 240, 250), (200, 180, 255)),
    "twilight": ((255, 180, 130), (255, 150, 190), (180, 175, 255)),
    "night-drive": ((255, 205, 110), (120, 235, 220), (255, 170, 120)),
    "firefly": ((230, 255, 150), (180, 255, 170), (255, 240, 170)),
    "rgb-rainbow": ((255, 80, 80), (80, 255, 140), (200, 120, 255)),
    "rgb-wave": ((70, 225, 255), (110, 140, 255), (255, 110, 230)),
    "rgb-neon": ((255, 70, 200), (70, 255, 220), (255, 240, 90)),
    "rgb-fire": ((255, 90, 60), (255, 160, 50), (255, 220, 90)),
    "rgb-ice": ((150, 235, 255), (110, 200, 255), (200, 250, 255)),
    "rgb-sunset": ((255, 140, 90), (255, 100, 150), (190, 130, 255)),
    "rgb-galaxy": ((190, 140, 255), (120, 170, 255), (255, 150, 230)),
    "rgb-candy": ((255, 150, 210), (140, 230, 255), (255, 235, 150)),
    "rgb-toxic": ((170, 255, 70), (80, 255, 160), (240, 255, 110)),
    "rgb-royal": ((255, 210, 110), (190, 140, 255), (255, 150, 190)),
    "rgb-prism": ((255, 170, 200), (170, 255, 220), (170, 200, 255)),
    "rgb-laser": ((255, 60, 90), (60, 255, 170), (90, 150, 255)),
    "sakura-milk": ((255, 183, 213), (255, 205, 225), (205, 190, 255)),
    "peach-soda": ((255, 190, 150), (255, 170, 190), (255, 225, 170)),
    "lavender-milk": ((205, 190, 255), (225, 205, 255), (255, 205, 230)),
    "mint-candy": ((165, 255, 210), (150, 240, 230), (255, 205, 225)),
    "strawberry-milk": ((255, 170, 195), (255, 190, 205), (255, 230, 220)),
    "blueberry": ((165, 190, 255), (190, 170, 255), (160, 230, 255)),
    "honey": ((255, 215, 130), (255, 195, 110), (255, 240, 190)),
    "marshmallow": ((255, 225, 235), (225, 215, 255), (200, 240, 255)),
    "shonen": ((255, 170, 80), (255, 110, 110), (120, 210, 255)),
    "shojo": ((255, 170, 220), (255, 200, 235), (190, 180, 255)),
    "mecha": ((140, 230, 255), (255, 120, 120), (255, 220, 120)),
    "magical-girl": ((255, 150, 225), (190, 160, 255), (150, 240, 255)),
    "cyber-idol": ((120, 255, 230), (255, 130, 220), (190, 160, 255)),
    "retro-anime": ((255, 205, 140), (255, 160, 170), (150, 220, 200)),
    "forest": ((140, 255, 170), (110, 230, 150), (220, 255, 170)),
    "ocean-depth": ((110, 220, 255), (120, 170, 255), (150, 255, 230)),
    "desert": ((255, 215, 150), (255, 185, 120), (255, 240, 200)),
    "volcano": ((255, 140, 90), (255, 100, 90), (255, 210, 110)),
    "glacier": ((200, 245, 255), (160, 220, 255), (235, 255, 250)),
    "thunderstorm": ((190, 200, 255), (255, 240, 150), (150, 220, 255)),
    "spring": ((255, 190, 220), (170, 255, 190), (255, 240, 180)),
    "summer": ((255, 225, 120), (120, 235, 255), (140, 255, 190)),
    "autumn": ((255, 180, 110), (255, 140, 100), (240, 210, 140)),
    "winter": ((210, 240, 255), (190, 210, 255), (245, 250, 255)),
}
THEME_STOPS = {
    "rgb-rainbow": ((255, 80, 80), (255, 170, 60), (255, 240, 90),
                    (80, 255, 140), (70, 220, 255), (110, 140, 255),
                    (200, 120, 255)),
    "rgb-wave": ((70, 225, 255), (90, 180, 255), (110, 140, 255),
                 (170, 120, 255), (255, 110, 230), (255, 140, 200)),
    "rgb-neon": ((255, 70, 200), (190, 90, 255), (90, 160, 255),
                 (70, 255, 220), (120, 255, 110), (255, 240, 90)),
    "rgb-fire": ((255, 70, 60), (255, 110, 50), (255, 160, 50),
                 (255, 195, 70), (255, 220, 90), (255, 245, 180)),
    "rgb-ice": ((220, 250, 255), (150, 235, 255), (110, 200, 255),
                (120, 160, 255), (190, 170, 255), (160, 255, 230)),
    "rgb-sunset": ((255, 215, 110), (255, 170, 80), (255, 140, 90),
                   (255, 110, 140), (255, 100, 190), (190, 130, 255)),
    "rgb-galaxy": ((190, 140, 255), (150, 150, 255), (120, 170, 255),
                   (110, 225, 255), (255, 150, 230), (220, 190, 255)),
    "rgb-candy": ((255, 150, 210), (255, 190, 160), (255, 235, 150),
                  (170, 255, 200), (140, 230, 255), (205, 180, 255)),
    "rgb-toxic": ((170, 255, 70), (110, 255, 110), (80, 255, 160),
                  (150, 255, 90), (210, 255, 80), (240, 255, 110)),
    "rgb-royal": ((255, 210, 110), (255, 180, 100), (255, 150, 190),
                  (220, 130, 255), (190, 140, 255), (225, 195, 255)),
    "rgb-prism": ((255, 170, 200), (255, 205, 160), (255, 245, 175),
                  (170, 255, 220), (170, 220, 255), (205, 185, 255)),
    "rgb-laser": ((255, 60, 90), (255, 80, 255), (185, 110, 255),
                  (90, 150, 255), (70, 230, 255), (60, 255, 170)),
    "sakura-milk": ((255, 183, 213), (255, 205, 225), (255, 240, 235),
                    (225, 205, 255), (205, 190, 255)),
    "peach-soda": ((255, 190, 150), (255, 180, 170), (255, 170, 190),
                   (255, 205, 180), (255, 225, 170)),
    "lavender-milk": ((205, 190, 255), (225, 205, 255), (245, 220, 255),
                      (255, 205, 230), (255, 225, 240)),
    "mint-candy": ((165, 255, 210), (150, 245, 225), (190, 250, 240),
                   (255, 225, 235), (255, 205, 225)),
    "strawberry-milk": ((255, 170, 195), (255, 190, 205), (255, 215, 220),
                        (255, 230, 220), (255, 245, 235)),
    "blueberry": ((165, 190, 255), (180, 180, 255), (190, 170, 255),
                  (170, 205, 255), (160, 230, 255)),
    "honey": ((255, 215, 130), (255, 205, 115), (255, 195, 110),
              (255, 225, 150), (255, 240, 190)),
    "marshmallow": ((255, 225, 235), (245, 220, 255), (225, 215, 255),
                    (210, 230, 255), (200, 240, 255)),
    "shonen": ((255, 170, 80), (255, 140, 90), (255, 110, 110),
               (255, 180, 140), (120, 210, 255)),
    "shojo": ((255, 170, 220), (255, 190, 230), (255, 200, 235),
              (225, 195, 255), (190, 180, 255)),
    "mecha": ((140, 230, 255), (160, 200, 255), (255, 120, 120),
              (255, 180, 110), (255, 220, 120)),
    "magical-girl": ((255, 150, 225), (230, 155, 255), (190, 160, 255),
                     (165, 200, 255), (150, 240, 255)),
    "cyber-idol": ((120, 255, 230), (150, 220, 255), (190, 160, 255),
                   (255, 130, 220), (255, 190, 210)),
    "retro-anime": ((255, 205, 140), (255, 185, 150), (255, 160, 170),
                    (220, 200, 190), (150, 220, 200)),
    "forest": ((140, 255, 170), (120, 240, 155), (110, 230, 150),
               (170, 245, 160), (220, 255, 170)),
    "ocean-depth": ((110, 220, 255), (110, 195, 255), (120, 170, 255),
                    (130, 210, 255), (150, 255, 230)),
    "desert": ((255, 215, 150), (255, 200, 135), (255, 185, 120),
               (255, 220, 165), (255, 240, 200)),
    "volcano": ((255, 140, 90), (255, 120, 85), (255, 100, 90),
                (255, 160, 95), (255, 210, 110)),
    "glacier": ((200, 245, 255), (180, 232, 255), (160, 220, 255),
                (205, 245, 250), (235, 255, 250)),
    "thunderstorm": ((190, 200, 255), (200, 205, 255), (255, 240, 150),
                     (190, 225, 255), (150, 220, 255)),
    "spring": ((255, 190, 220), (255, 215, 200), (255, 240, 180),
               (205, 250, 200), (170, 255, 190)),
    "summer": ((255, 225, 120), (255, 240, 150), (170, 250, 210),
               (140, 255, 190), (120, 235, 255)),
    "autumn": ((255, 180, 110), (255, 160, 100), (255, 140, 100),
               (250, 185, 120), (240, 210, 140)),
    "winter": ((210, 240, 255), (200, 225, 255), (190, 210, 255),
               (225, 240, 255), (245, 250, 255)),
}
THEME_GROUPS = (
    ("theme_classic",
     ("default", "matrix", "amber", "ocean", "mono")),
    ("theme_icecream",
     ("vanilla", "strawberry", "mint-choco", "matcha", "taro", "mango",
      "bubblegum", "cookies")),
    ("theme_extra", ("sunset", "sakura")),
    ("theme_neon",
     ("cyberpunk", "tron", "vaporwave", "synthwave", "nebula", "lava",
      "frost", "hologram")),
    ("theme_tokyo",
     ("tokyo-night", "shibuya", "akihabara", "shinjuku", "asakusa",
      "ginza", "harajuku", "sumida")),
    ("theme_night",
     ("midnight", "moonlight", "starlight", "aurora", "eclipse",
      "twilight", "night-drive", "firefly")),
    ("theme_rgb",
     ("rgb-rainbow", "rgb-wave", "rgb-neon", "rgb-fire", "rgb-ice",
      "rgb-sunset", "rgb-galaxy", "rgb-candy", "rgb-toxic",
      "rgb-royal", "rgb-prism", "rgb-laser")),
    ("theme_kawaii",
     ("sakura-milk", "peach-soda", "lavender-milk", "mint-candy",
      "strawberry-milk", "blueberry", "honey", "marshmallow")),
    ("theme_anime",
     ("shonen", "shojo", "mecha", "magical-girl", "cyber-idol",
      "retro-anime")),
    ("theme_nature",
     ("forest", "ocean-depth", "desert", "volcano", "glacier",
      "thunderstorm")),
    ("theme_seasons", ("spring", "summer", "autumn", "winter")),
)
GRADIENT_PAIR = (THEMES["default"][0], THEMES["default"][2])
CURRENT_THEME = "default"


def read_ui_config():
    config = {}
    try:
        for line in UI_CONFIG_FILE.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            key, _, value = line.partition("=")
            key = key.strip().lstrip("\ufeff")
            if key and value.strip():
                config[key] = value.strip()
    except Exception:
        pass
    return config


def write_ui_config(**updates):
    config = read_ui_config()
    config.update({k: str(v) for k, v in updates.items()})
    try:
        UI_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        UI_CONFIG_FILE.write_text(
            "".join(f"{k}={v}\n" for k, v in sorted(config.items())))
        return True
    except Exception:
        return False

STRINGS = {
    "en": {
        "perm_single": "Permanently delete one package", "perm_single_hint": "pick from list",
        "perm_pick": "Type the package number to permanently delete:",
        "rb_title": "Reboot Menu", "rb_soft": "Soft Reboot", "rb_soft_hint": "restart framework only, root stays active",
        "rb_normal": "Reboot Device", "rb_normal_hint": "normal restart",
        "rb_recovery": "Reboot Recovery", "rb_recovery_hint": "recovery mode",
        "rb_bootloader": "Reboot Bootloader", "rb_bootloader_hint": "bootloader mode",
        "rb_download": "Reboot Download Mode", "rb_download_hint": "Samsung Odin mode",
        "rb_fastboot": "Reboot Fastboot", "rb_fastboot_hint": "fastbootd mode",
        "perm_menu": "Permanent Delete", "perm_menu_hint": "Root Mode",
        "perm_title_del": "Permanently delete bloatware (Root Mode)",
        "perm_root_only": "This feature is Root Mode only (Devices Root).",
        "perm_shizuku_note": "In Shizuku mode use the regular Disable/Uninstall menus, restorable via Restore.",
        "perm_warn": "WARNING: permanent deletion removes system APK files.",
        "perm_note1": "- Cannot be restored via the Restore menu.",
        "perm_note2": "- APKs are backed up first to /sdcard/Debloater/permanent-backup/",
        "perm_note3": "- OTA updates may fail after system files are removed.",
        "perm_note4": "- Reboot is recommended afterwards.",
        "perm_safe": "Permanently delete SAFE list", "perm_recommended": "recommended",
        "perm_caution": "Permanently delete CAUTION list", "perm_features": "features may stop",
        "perm_reinstall": "Reinstall from backup", "perm_restore_hint": "restore APK",
        "perm_none_del": "No installed packages from this list.",
        "perm_count": "{n} packages will be permanently deleted",
        "perm_more": "... and {n} more packages",
        "perm_confirm": "Type DELETE PERMANENT to continue:",
        "perm_confirm_word": "DELETE PERMANENT",
        "perm_done": "Done: {done}/{total} packages permanently deleted.",
        "perm_backup_at": "APK backup: /sdcard/Debloater/permanent-backup/",
        "perm_path_missing": "(path not found)",
        "perm_failed_ro": "(failed, partition may be read-only)",
        "perm_backup_failed": "(backup failed, deletion cancelled)",
        "perm_files_remain": "(APK files still exist, not recorded as permanent)",
        "reinstall_title": "Reinstall from Backup",
        "reinstall_section": "Reinstall apps from permanent backup",
        "reinstall_empty": "Backup folder is empty or not found.",
        "reinstall_all": "Reinstall ALL", "reinstall_pkgs": "{n} packages",
        "reinstall_user": "As a regular app", "reinstall_easy": "easiest",
        "reinstall_system": "As a system app", "reinstall_reboot": "needs reboot",
        "reinstall_done": "Done: {done}/{total} packages reinstalled.",
        "reinstall_reboot_note": "Reboot so the system app is picked up again.",
        "reinstall_failed": "(failed)",
        'enable_one_q': 'Enable {pkg} again? (y/n) ',
        'keep_exists': 'Keep list already exists: {path}',
        'keep_created': 'Keep list template created: {path}',
        'keep_edit_hint': 'Edit it in Termux, one package per line.',
        'keep_sd_hint': 'You can also put debloat-keep.txt in /sdcard/Debloater/.',
        'exclude_repeat_q': 'You excluded {pkg} {n} times. Add it to the keep list? (y/n) ',
        "action_uninstall": "uninstall + delete data", "action_disable": "disable only",
        "will_uninstall_label": "Will uninstall", "will_disable_only": "Will disable",
        "uninstalled_label": "Uninstalled", "uninstall_warn": "Uninstall deletes the app and all its data. Restore cannot bring it back; reinstall it from the store if needed.",
        "uninstall_note": "Non-system apps (SAFE or CAUTION) are uninstalled silently via Shizuku with their data, no installer popup. System apps are disable only.",
        "type_uninstall": "Type UNINSTALL to continue: ",
        "uninstall_caution_warn": "CAUTION uninstall deletes account, data and progress too. Restore cannot bring it back; reinstall from the store and sign in again.", "uninstall_fallback_q": "Uninstall failed. Disable it instead? [y/N]: ", "reversible_disable_only": "disable only, uninstall is final", "uninstalled_pkg": "Uninstalled {pkg} (app + data deleted).",
        "uninstall_failed_pkg": "Could not uninstall {pkg}.",
        "uninstalled_record": "Uninstalled record",
        "restore_uninstalled_note": "{n} uninstalled app(s) cannot be restored here. Reinstall them from the store if needed.",
        "scan_uninstallable": "Uninstallable (non-system)",
        "detail_action": "Action", "detail_user_app": "user app (non-system)",
        "detail_system_app": "system app",
        "search_action_hint": "d = disable, u = uninstall + delete data, e = enable, Enter = back",
        "dry_run_split": "Dry run only. {u} would be uninstalled + data deleted, {d} would be disabled.",
        "report_uninstalled_head": "UNINSTALLED APPS ({n})",
        "card_uninstalled": "Uninstalled + data deleted",
        "card_uninstalled_total": "Uninstalled total (record)",
        "will_act": "Will act on {n} package(s)",
        "dash_caution": "caution", "dashboard": "DASHBOARD", "device": "Device", "disabled": "Disabled",
        "by_word": "by", "multi_brand": "Multi-Brand",
        "unknown_device": "Unknown (multi-brand)",
        "tagline": "safe . reversible . bootloop-safe",
        "tagline_mid": "safe . reversible", "tagline_short": "safe",
        "packages": "packages", "keep_list": "Keep list", "battery": "Battery",
        "free": "Free", "lists": "Lists", "safe": "safe", "caution": "caution",
        "blocked": "blocked", "active": "Active", "not_running": "Not running",
        "start_shizuku": "start Shizuku", "not_set_up": "Not set up",
        "run_menu1": "run menu 1", "debloat": "DEBLOAT", "manage": "MANAGE",
        "system": "SYSTEM", "scan": "Scan packages", "scan_hint": "check first",
        "disable_safe": "Disable SAFE", "recommended": "recommended",
        "disable_caution": "Disable CAUTION", "features_stop": "features stop",
        "presets": "Preset profiles", "by_category": "Disable by category", "by_category_short": "By category",
        "search": "Search package", "one_by_one": "one by one",
        "restore": "Restore / undo", "all_selected": "all or selected",
        "list_disabled": "List disabled", "view_current": "view current",
        "tools": "Tools & profile", "tools_short": "Tools", "setup_shizuku": "Set up Shizuku",
        "install_rish": "install rish", "reboot": "Reboot device", "reboot_short": "Reboot",
        "when_ready": "when ready", "exit": "Exit",
        "menu_hint": "menu number, P presets, R reboot, 0 exit",
        "menu_hint_short": "type a number, 0 to exit",
        "select_option": "Select an option:", "invalid": "Invalid option.",
        "cancelled": "Cancelled.", "back_hint": "0 or q = back",
        "preview": "Preview - {n} packages", "selected": "Selected",
        "page": "page", "last_used": "last used",
        "check_hint": "numbers tick 1,3,5-7 | all/none | only 2,5{pages} | Enter continue | q cancel",
        "check_hint_short": "numbers tick, all = everything, Enter = continue, q = cancel",
        "pages_hint": " | n/p page",
        "tick_prompt": "Tick numbers, Enter to continue: ",
        "tick_prompt_short": "Tick / Enter: ",
        "nothing_selected": "Nothing selected - tick numbers or type all, q to cancel.",
        "no_valid": "No valid numbers in that selection.",
        "type_numbers": "Type numbers to tick, Enter to continue, or q to cancel.",
        "will_disable": "Will disable {n} package(s)",
        "dep_warnings": "Dependency warnings ({n}):",
        "protected_skipped": "Protected and skipped ({n}):",
        "warning_counts": "({w} warning(s), {s} protected/skipped)",
        "confirm": "CONFIRM", "result": "RESULT",
        "will_disable_label": "Will disable", "of_which": "Of which",
        "all_safe": "all SAFE", "clear_data": "Clear data",
        "clear_yes": "YES - cannot be restored", "no": "no",
        "restore_point": "Restore point",
        "restore_point_val": "created before disabling",
        "reversible": "Reversible", "reversible_val": "yes, via Restore menu",
        "disabled_label": "Disabled", "failed": "Failed",
        "data_cleared": "Data cleared", "health": "Health check",
        "health_warn": "check warnings above", "backup_entries": "Backup entries",
        "package_s": "package(s)",
        "features_warn": "Some related features will stop working.",
        "type_disable": "Type DISABLE to continue: ",
        "disable_q": "Disable {n} package(s)? (y/n) ",
        "nothing_left": "Nothing left to disable after exclusions.",
        "no_installed": "No installed packages from this list were found,",
        "or_protected": "    or all of them are protected / on the keep list.",
        "clear_warn": "Clearing app data frees storage, but data cannot be restored.",
        "clear_detail": "Accounts, settings, cache and downloaded in-app data are deleted.",
        "clear_caution": "CAUTION targets may include games, social media and e-commerce apps with large downloaded data.",
        "keep_data_hint": "Enter = keep app data (recommended)",
        "clear_q": "Also clear app data? (y/N) ",
        "dry_run": "Dry run only. {n} package(s) would be disabled.",
        "language": "Language / Bahasa", "large_text": "Large text mode",
        "animations": "Animations", "anim_set": "Animations {state}.",
        "anim_hint": "1/y = on, 2/n = off, 0/q = back",
        "result_card": "Result card", "on": "on", "off": "off",
        "lang_set": "Language set to English.",
        "large_set": "Large text mode {state}.",
        "card_saved": "Result card saved: {path}",
        "card_failed": "Could not save result card to /sdcard/Debloater/.",
        "card_title": "RESULT CARD",
        "card_by": "by GsmXteaM",
        "card_device": "Device", "card_date": "Date",
        "card_batch": "Processed", "card_total": "Disabled now",
        "card_free": "Free space", "card_safe": "SAFE", "card_caution": "CAUTION",
        "card_reversible": "Reversible, no root - turn apps back on anytime.",
        "card_batch_head": "THIS BATCH", "card_total_head": "TOTALS",
        "card_category_head": "BY CATEGORY",
        "card_top_batch": "TOP APPS THIS BATCH",
        "card_top_now": "TOP DISABLED APPS",
        "card_source": "Source", "card_protected": "Protected defaults",
        "card_more": "+{n} more", "card_none": "No apps disabled yet.",
        "card_split": "{safe} SAFE | {caution} CAUTION",
        "wizard": "Setup wizard",
        "wizard_intro": "Four short steps: Shizuku, scan, disable SAFE, reboot.",
        "wizard_q_hint": "q at any prompt stops the wizard",
        "wizard_stopped": "Wizard stopped. Run it again from Tools -> e.",
        "wizard_done": "Wizard finished. The full menu is yours now.",
        "step": "STEP",
        "reason_feature": "feature will stop working",
        "reason_extra": "optional OEM/Google extra",
        "back": "Back", "installed": "installed", "sessions": "sessions",
        "points": "points", "current": "current", "protected": "protected",
        "never_used": "never used", "today": "today", "yesterday": "yesterday",
        "days_ago": "{d} days ago", "default_app": "default app",
        "last_app": "last {group} app", "tools_hint": "ota, log, export",
        "presets_hint": "Light Gaming", "category_hint": "Ads Google",
        "cat_ads": "Ads & Analytics", "cat_google": "Google Extras",
        "cat_social": "Social & Partner Preloads",
        "cat_microsoft": "Microsoft & Sponsors",
        "cat_financing": "Financing (paid off only)", "cat_oem": "OEM Extras",
        "tools_ota": "Check re-enabled after OTA", 'ota_menu': 'System Update', 'ota_menu_hint': 'disable per brand', 'ota_warn': 'Disabling stops software/firmware and security updates until re-enabled.', 'ota_pick_brand': 'Pick a brand:', 'ota_detected': 'detected on this device', 'ota_none': 'No update packages from this brand are installed.', 'ota_on': 'enabled', 'ota_off': 'disabled', 'ota_action': 'Number = disable/enable, a = disable all, e = enable all, 0/q = back:', 'ota_confirm': 'Disable {n} update package(s)? [y/N]:', 'ota_done_disabled': 'Disabled: {pkg}', 'ota_done_enabled': 'Enabled: {pkg}', 'ota_failed': 'Failed: {pkg}',
        "export_profile": "Export profile", "import_profile": "Import profile",
        "view_log": "View log", "export_report": "Export report",
        "undo_session": "Undo last session", "verify_backup": "Verify backup",
        "export_unknown": "Export unknown system apps",
        "permission_audit": "Permission audit", "theme": "Theme / colours",
        "run_wizard": "Run setup wizard", "no_log": "(no log yet)",
        "restore_all": "Restore all from backup",
        "restore_selected": "Restore selected packages",
        "restore_session": "Restore one session",
        "restore_point_menu": "Restore from restore point",
        "select_category": "Select a category: ",
        "select_preset": "Select a preset: ",
        "select_theme": "Select a theme: ", "keyword": "Keyword: ",
        "number_prompt": "Number, q to cancel: ",
        "search_hint": "number = details, only 1,3-5 = batch disable",
        "no_match": "No installed package matches that keyword.",
        "skipping": "Skipping {pkg} ({tag}).",
        "nothing_disable_sel": "Nothing in that selection can be disabled.",
        "blocked_msg": "This package is blocked. It will not be disabled.",
        "unknown_msg": "Unknown package. Only listed packages are disabled.",
        "protected_msg": "Protected (default app or keep list).",
        "enabled_pkg": "Enabled {pkg}", "disabled_pkg": "Disabled {pkg}",
        "disable_enable_hint": "d = disable, e = enable, Enter = back",
        "scan_detected": "Detected: {device}",
        "scan_reading": "Reading the installed package list...",
        "scan_title": "SCAN", "scan_summary": "SCAN SUMMARY", "safe_found": "SAFE found",
        "caution_found": "CAUTION found", "blocked_here": "Blocked here",
        "already_disabled_label": "Already disabled", "by_category_head": "By category:",
        "scan_saved": "Full scan saved:", "none_found": "(none found)",
        "safe_heading": "* SAFE - can be disabled ({n})",
        "caution_heading": "* CAUTION - features will stop ({n})",
        "blocked_heading": "* BLOCKED - locked by this tool ({n})",
        "scan_note": "Packages outside these lists are not touched.",
        "scan_showing": "Showing {a}-{b} of {n}",
        "scan_page_hint": "n/p = page, Enter/q = done",
        "safe_only_note": "Safe list only. Non-system apps are uninstalled + data deleted; system apps are disabled.",
        "caution_warn": "Related features will stop working. Example: disabling the gallery breaks camera photo preview.",
        "preset_light": "ads, analytics & sponsor preloads (SAFE)",
        "preset_balanced": "the full SAFE list (recommended)",
        "preset_aggressive": "SAFE + CAUTION, financing/account excluded",
        "preset_privacy": "ads, analytics, telemetry, tracking",
        "preset_gaming": "SAFE + social/e-commerce, game tools kept",
        "aggressive_warn": "Aggressive includes CAUTION apps: features stop.",
        "aggressive_note": "You still get the checklist and type DISABLE.",
        "unknown_preset": "Unknown preset: {name}",
        "keep_current": "Protected by the keep list ({n}):",
        "keep_empty": "Keep list is empty.",
        "keep_add": "Add apps to keep list",
        "keep_remove": "Remove apps from keep list",
        "keep_template": "Create template / show path",
        "add_numbers": "Add numbers, q to cancel: ",
        "remove_numbers": "Remove numbers, q to cancel: ",
        "numbers_hint": "e.g. 1,3,5-7",
        "nothing_added": "Nothing added.", "nothing_removed": "Nothing removed.",
        "added_keep": "Added {n} app(s) to the keep list.",
        "removed_keep": "Removed {n} app(s) from the keep list.",
        "no_add_left": "No listed installed apps left to add.",
        "restore_numbers": "Restore numbers, q to cancel: ",
        "session_number": "Session number, q to cancel: ",
        "point_number": "Restore point number, q to cancel: ",
        "enable_them_q": "Enable them again? (y/n) ",
        "enable_these_q": "Enable these {n} package(s)? (y/n) ",
        "backup_empty": "Backup is empty.",
        "backup_empty_disabled": "Backup is empty. {n} listed package(s) are currently disabled:",
        "backup_empty_ok": "Backup is empty and no listed package is disabled.",
        "outside_note": "This also enables apps disabled outside this tool.",
        "no_sessions": "No sessions recorded yet.",
        "no_points": "No restore points recorded yet.",
        "nothing_after_point": "Nothing was disabled after that point.",
        "disabled_after_point": "{n} package(s) disabled after {name}:",
        "nothing_restore": "Nothing to restore.",
        "restore_complete": "Restore complete ({label}).",
        "restore_partial": "Restored {ok}/{total} ({label}). Still disabled: {failed}",
        "restore_retry": "They stay in the backup; check Shizuku and retry.",
        "wiz_step1": "Set up Shizuku", "wiz_step2": "Scan this phone",
        "wiz_step3": "Disable the SAFE list",
        "wiz_step4": "Reboot when ready",
        "wiz_active": "Shizuku is already active ({uid}).",
        "wiz_not_active": "Shizuku is not active yet.",
        "wiz_run_setup_q": "Run setup now? (y/n) ",
        "wiz_still": "Shizuku is still not active.",
        "wiz_still_note": "Start it, allow Termux, then run Tools -> e.",
        "wiz_scan_q": "Scan now? (y/n) ",
        "wiz_checklist_note": "Checklist first; nothing disables without you.",
        "wiz_open_safe_q": "Open SAFE now? (y/n) ",
        "welcome_intro": "First time here? The wizard walks you through Shizuku, scanning, disabling SAFE, and rebooting.",
        "welcome_hint": "Enter = start wizard, n = straight to menu",
        "welcome_q": "Start wizard? (Y/n) ",
        "pause_return": "Press Enter to return to the menu...",
        "pause_short": "Press Enter...",
        "reboot_q": "Reboot the phone now? (y/N) ",
        "rebooting": "Rebooting now. Wait for normal boot.",
        "reboot_tip": "Tip: restart once to verify normal boot.",
        "reboot_tip_note": "No rush - finish other menus first, then use menu R when ready.",
        "theme_classic": "CLASSIC", "theme_icecream": "ICE CREAM",
        "theme_extra": "EXTRA", "theme_neon": "NEON / SCI-FI",
        "theme_tokyo": "TOKYO", "theme_night": "NIGHT",
        "theme_rgb": "RGB",
        "theme_page_hint": "n/p = page, 0 or q = back",
        "theme_mono_note": "mono = plain text, like --no-color",
        "theme_set": "Theme set to {name}.",
        "theme_restart_note": "Restart the script for full mono.",
        "large_hint": "1/y = on, 2/n = off, 0/q = back",
        "large_enable": "Enable", "large_disable": "Disable",
        "card_saved_label": "Result card saved:",
        "data_cleared_mark": "(data cleared)",
        "total_disabled": "Total disabled: {n}",
        "no_disabled": "(no disabled packages)",
        "report_exported": "Report exported.",
        "report_title": "REPORT", "report_lists": "Lists",
        "report_disabled_head": "DISABLED PACKAGES ({n})",
        "report_log_head": "RECENT LOG", "report_no_log": "(no log yet)",
        "unknown_title": "UNKNOWN SYSTEM APPS",
        "unknown_note": "System packages not in the SAFE / CAUTION / BLOCKED lists. Send this file to the script maintainer to get them classified.",
        "unknown_head": "UNKNOWN ({n})",
        "perm_title": "PERMISSION AUDIT", "perm_total": "Apps with sensitive permissions",
        "perm_head": "APPS ({n})", "perm_class": "Class",
        "perm_list": "Permissions",
        "log_title": "LOG",
        "export_total": "Total",
        "perm_reading": "Reading granted permissions...",
        "perm_none": "No listed app holds a sensitive permission,",
        "perm_none_note": "or this ROM does not expose them via dumpsys.",
        "perm_saved": "Audit saved:",
        "perm_disable_q": "only 1,3-5, or Enter to skip: ",
        "perm_hint": "type only + numbers to batch disable",
        "detail_package": "Package", "detail_class": "Class",
        "detail_state": "State", "detail_last": "Last used",
        "detail_protected": "Protected", "state_disabled": "disabled",
        "state_enabled": "enabled", "detail_sensitive": "Sensitive",
        "health_ok": "Launcher, keyboard, dialer, SMS, browser, Settings, SystemUI, Play Store and Play Services are not disabled.",
        "health_broken": "Critical packages are disabled:",
        "health_restore_q": "Restore them now? (y/n) ",
        "health_restored": "Critical packages restored.",
        "health_partial": "Restored {ok}/{total}; the rest stay disabled.",
        "preflight_device": "Device: {device}",
        "battery_low": "Battery is low: {n}%. Charge before restarting.",
        "battery_ok": "Battery: {n}%",
        "free_space": "Free space: {free}",
        "defaults_protected": "Default apps protected: {n}",
        "rish_missing": "rish was not found in the Termux PATH.",
        "rish_missing_note": "Run menu 1 (Set up Shizuku) first.",
        "testing_shizuku": "Testing Shizuku: rish -c id",
        "shizuku_not_running": "Shizuku is not running, or Termux is not allowed.",
        "shizuku_start_note": "Open Shizuku, start via Wireless debugging, allow Termux.",
        "coloros_note": "ColorOS: enable 'Disable permission monitoring' in Developer options if disabling fails.",
        "samsung_note": "Samsung: turn Auto Blocker off while debloating.",
        "shizuku_active": "Shizuku is active ({uid}).", "root_active": "Root is active.", "root_unavailable": "Root (su) not available or permission denied.", "root_unavailable_note1": "Grant root access to Termux in Magisk/KernelSU/APatch,", "root_unavailable_note2": "or run without --root to use Shizuku.",
        "setup_step1": "1. Turn on Developer options and Wireless debugging.",
        "setup_step2": "2. Open Shizuku, start via Wireless debugging (pairing).",
        "setup_samsung": "Samsung: 'Allow apps from unverified developers' is in Developer options. Turn Auto Blocker off if commands are blocked.",
        "setup_install": "Install rish into Termux automatically.",
        "setup_install_note": "Needs internet. It takes rish from the installed Shizuku app - just answer y.",
        "setup_hint": "y = install now, n = back to menu",
        "setup_install_q": "Install rish now? (y/n) ",
        "setup_skipped": "Skipped. Run menu 1 again when ready.",
        "setup_wait": "Installing rish, please wait...",
        "setup_failed": "Automatic install did not finish. Check:",
        "setup_check_net": "- Internet is on (Wi-Fi or mobile data).",
        "setup_check_app": "- The Shizuku app is installed.",
        "setup_check_started": "- Shizuku is started via Wireless debugging.",
        "setup_allow": "Allow Termux when the Shizuku prompt appears.",
        "setup_done": "rish installed, Shizuku active ({uid}).",
        "setup_next": "Next: menu 2 scan, then menu 3 disable SAFE.",
        "setup_not_active": "rish installed, but Shizuku is not active yet.",
        "setup_retry_note": "Start Shizuku, allow Termux, then menu 2 scan.",
        "ota_empty": "Backup is empty. Nothing to check.",
        "ota_ok": "All backed-up packages are still disabled.",
        "ota_back": "{n} package(s) re-enabled, probably by an update:",
        "ota_disable_q": "Disable them again? (y/n) ",
        "profile_empty": "Backup is empty. Disable something first.",
        "profile_exported": "Profile exported: {n} packages",
        "copy_failed": "(could not copy to /sdcard/Debloater/)",
        "profile_missing": "No profile in /sdcard/Debloater/ or home.",
        "profile_expected": "Expected:",
        "profile_info": "Profile: {n} packages, {listed} listed here.",
        "profile_skipping": "Skipping {n} blocked/unknown package(s):",
        "unknown_exported": "{n} unknown system app(s) exported.",
        "unknown_more": "... and {n} more in the file.",
        "undo_last": "Last session: {name} ({n} packages)",
        "undo_q": "Restore these? (y/n) ",
        "verify_info": "Backup: {backup} | listed disabled: {disabled}",
        "verify_missing": "In backup but not disabled ({n}):",
        "verify_extra": "Disabled but not in backup ({n}):",
        "verify_ok": "Backup matches this device.",
        "verify_repair_q": "Repair backup to match? (y/n) ",
        "verify_repaired": "Backup repaired: {n} entries.",
        "setup_incomplete": "Device setup looks unfinished. Disabling apps now can lock setup.",
        "setup_incomplete_q": "Continue anyway? (y/n) ",
        "setup_unknown": "Could not confirm device setup is finished; continuing with care.",
        "health_unknown": "Could not read disabled packages, so health is unknown. Check Shizuku.",
        "verify_unknown": "Could not read disabled packages. Backup left unchanged.",
        "restore_skipped": "Skipped {n} invalid, blocked or not-disabled package(s).",
        "restore_all_q": "Restore these {n} package(s)? (y/n) ",
        "already_disabled": "Already disabled, skipped: {pkg}",
        "enable_failed": "Could not enable {pkg}; it stays in the backup.",
        "disable_failed_pkg": "Could not disable {pkg}.",
        "profile_too_big": "Profile file is too large or has too many lines; nothing imported.",
        "unknown_brand_note": "Unknown brand: only Google and partner preloads are shown.",
        "write_failed": "Could not write {path}.",
        "accessibility_in_use": "accessibility service in use",
        'theme_kawaii': 'KAWAII', 'theme_anime': 'ANIME',
        'theme_nature': 'NATURE', 'theme_seasons': 'SEASONS',
        'appearance': 'Cute appearance', 'appearance_hint': 'mascot, banner, progress, focus, density, frame', 'live_preview': 'Live preview',
        'mascot': 'Mascot', 'mascot_hint': 'pick a mascot style, or turn it off',
        'mascot_off': 'Off', 'mascot_cat': 'Cat',
        'mascot_bunny': 'Bunny', 'mascot_robot': 'Robot',
        'mascot_owl': 'Owl', 'mascot_wolf': 'Wolf',
        'mascot_dragon': 'Dragon', 'mascot_panda': 'Panda',
        'mascot_ghost': 'Ghost', 'mascot_skull': 'Skull',
        'mascot_penguin': 'Penguin', 'mascot_alien': 'Alien',
        'mascot_ninja': 'Ninja', 'mascot_bug': 'Bug',
        'mascot_hacker': 'Hacker', 'mascot_terminal': 'Terminal',
        'mascot_fox': 'Fox', 'mascot_frog': 'Frog',
        'mascot_bear': 'Bear', 'mascot_octopus': 'Octopus',
        'mascot_rocket': 'Rocket',
        'mascot_set': 'Mascot set to {name}.', 'mascot_happy_line': 'ready when you are!',
        'mascot_sleepy_line': 'start Shizuku to wake me...', 'mascot_caution_line': 'careful, features will stop!',
        'mascot_done_line': 'yay, all done!', 'banner_style': 'Banner style',
        'banner_hint': 'pick how the title looks', 'banner_rounded': 'Rounded',
        'banner_block': 'Block', 'banner_minimal': 'Minimal',
        'banner_cute': 'Cute', 'banner_set': 'Banner style set to {name}.',
        'progress_style': 'Progress bar', 'progress_hint': 'pick a progress bar style',
        'progress_block': 'Block', 'progress_heart': 'Heart',
        'progress_star': 'Star', 'progress_arrow': 'Arrow',
        'progress_wave': 'Wave', 'progress_set': 'Progress bar set to {name}.',
        'auto_theme': 'Auto theme by time', 'auto_theme_hint': 'pastel in the morning, neon at night',
        'auto_theme_note': 'Auto theme applies at startup. Picking a theme manually turns it off.', 'auto_theme_set': 'Auto theme {state}.',
        'greet_morning': 'Good morning!', 'greet_afternoon': 'Good afternoon!',
        'greet_evening': 'Good evening!', 'greet_night': 'Good night!', 'delete_folder': 'Delete Debloater folder', 'delete_folder_warn': 'Deletes /sdcard/Debloater including permanent APK backups. This cannot be undone.', 'delete_folder_done': 'Debloater folder deleted.', 'delete_folder_none': 'Debloater folder not found.', 'delete_folder_keep': 'Except: {path} (not deleted)', 'delete_folder_confirm': 'Enter = delete, q = cancel: ',
        'status_invalid': 'INVALID',
        'status_blocked': 'BLOCKED',
        'status_do_not_disable': '(do not disable)',
        'status_skip': 'skip',
        'status_already_disabled': 'already disabled',
        'status_not_user_app': '(not a user app)',
        'perm_done_backup': '(permanent, backup in {path})',
        'input_closed': 'Input closed. Bye.',
        'changelog_page_prompt': 'Enter = next, q = done: ',
        'added_keep_list': 'Added to keep list: {pkg}',
        'output_label': 'Output: {out}',
        'backup_label': 'Backup: {name}',
        'session_label': 'Session: {name}',
        'unknown_option': 'Unknown option: {opt}',
        'unknown_theme': 'Unknown theme: {name}',
        'usage_value': 'Usage: {cmd} VALUE',
        'usage_modifier': 'Usage: modifier needs a command or no option for menu',
        'usage_lang': 'Usage: --lang en|id|ko|ja|zh',
        'help_by': 'Android Debloater v{version} by GsmXteaM',
        'help_usage': 'Usage: python Android-Debloater_v{version}.py [option] [--yes]',
        'help_none': '  (no option)     interactive menu',
        'help_root': '  --root          force Root (su) backend',
        'help_shizuku': '  --shizuku       force Shizuku (rish) backend',
        'help_auto': '  --auto          auto-detect Root, then Shizuku (default)',
        'help_scan': '  --scan          scan installed bloatware',
        'help_dry_run': '  --dry-run       preview SAFE targets, change nothing',
        'help_safe': '  --safe          SAFE list: uninstall non-system apps + data (type UNINSTALL), disable system apps (type DISABLE)',
        'help_caution': '  --caution       CAUTION list: uninstall non-system apps + data (type UNINSTALL), disable system apps (type DISABLE)',
        'help_restore': '  --restore       restore menu',
        'help_search': '  --search WORD   search one package',
        'help_health': '  --health        health check',
        'help_undo': '  --undo-last     restore the last disable session',
        'help_verify': '  --verify-backup check backup against disabled packages',
        'help_preset': '  --preset NAME   light|balanced|aggressive|privacy|gaming',
        'help_export_unknown': '  --export-unknown export unknown system apps to a file',
        'help_audit': '  --audit-permissions list sensitive permissions of listed apps',
        'help_reboot': '  --reboot        reboot the device via Shizuku',
        'help_theme': '  --theme NAME    ',
        'help_lang': '  --lang CODE     en|id|ko|ja|zh (saved)',
        'help_large': '  --large-text    large text mode (saved)',
        'help_card': '  --result-card   save/share result card',
        'help_no_color': '  --no-color      plain text, no colours',
        'help_no_anim': '  --no-anim       no animations (also DEBLOAT_NO_ANIM=1)',
        'help_anim': '  --anim          animations on for this run',
        'help_yes': '  --yes           skip checklist and confirmation (acts on full list, incl. uninstall)',
        'help_clear': '  --clear-data    also clear app data (cannot be restored)',
        'badge_head': 'BADGES', 'badge_first': 'First Clean',
        'badge_10': '10 Apps Off', 'badge_50': '50 Apps Off',
        'badge_100': '100 Apps Off', 'badge_250': '250 Apps Off',
        'badge_privacy': 'Privacy Hero', 'badge_gaming': 'Gaming Ready',
        'badge_light': 'Light Touch', 'badge_balanced': 'Balanced Clean',
        'badge_aggressive': 'Deep Clean',
        'home': 'Home', 'focus_mode': 'Focus mode', 'focus_hint': 'hide dashboard and mascot, same menu', 'focus_set': 'Focus mode {state}.',
        'density': 'UI density', 'density_compact': 'Compact', 'density_normal': 'Normal', 'density_comfy': 'Comfy', 'density_hint': 'spacing between menu rows', 'density_set': 'UI density: {name}.',
        'frame_style': 'Screen frame', 'frame_rounded': 'Rounded', 'frame_double': 'Double', 'frame_minimal': 'Minimal', 'frame_none': 'None', 'frame_hint': 'border around cards and boxes', 'frame_set': 'Screen frame: {name}.',
        'last_opened': 'last opened', 'storage': 'Storage', 'unknown_value': 'unknown',
        "query_failed": "Could not read the package list. Check Shizuku and try again. Nothing was changed.",
        "record_write_failed": "Warning: {pkg} changed, but its restore record could not be saved.",
        "restore_point_failed": "Could not create the restore point, so nothing was changed.",
        "session_write_failed": "Warning: the session record could not be saved.",
        "undo_none_latest": "The latest session has nothing to restore (uninstalled or failed). Older sessions were not used.",
        "clear_failed_pkg": "Could not clear data for {pkg}.",
        "config_write_failed": "Applied for now, but that setting could not be saved.",
        "reboot_failed": "Reboot command failed. Check Shizuku and try again.",
        "detail_version": "Version", "detail_version_code": "Version code",
        "detail_installer": "Installer", "detail_first_installed": "First installed",
        "detail_last_updated": "Last updated", "detail_apk_path": "APK path",
        "action_disable_protected": "disable only (protected)"
    },
    "id": {
        "perm_single": "Hapus permanen satu paket", "perm_single_hint": "pilih dari daftar",
        "perm_pick": "Ketik nomor paket yang akan dihapus permanen:",
        "rb_title": "Menu Reboot", "rb_soft": "Soft Reboot", "rb_soft_hint": "restart framework saja, root tetap aktif",
        "rb_normal": "Reboot Perangkat", "rb_normal_hint": "restart normal",
        "rb_recovery": "Reboot Recovery", "rb_recovery_hint": "mode recovery",
        "rb_bootloader": "Reboot Bootloader", "rb_bootloader_hint": "mode bootloader",
        "rb_download": "Reboot Download Mode", "rb_download_hint": "mode Odin Samsung",
        "rb_fastboot": "Reboot Fastboot", "rb_fastboot_hint": "mode fastbootd",
        "perm_menu": "Hapus Permanen", "perm_menu_hint": "Mode Root",
        "perm_title_del": "Hapus bloatware permanen (Mode Root)",
        "perm_root_only": "Fitur ini hanya untuk Mode Root (Devices Root).",
        "perm_shizuku_note": "Di mode Shizuku gunakan menu Disable/Uninstall biasa, bisa dikembalikan lewat Restore.",
        "perm_warn": "PERINGATAN: penghapusan permanen menghapus file APK sistem.",
        "perm_note1": "- Tidak bisa dikembalikan lewat menu Restore.",
        "perm_note2": "- APK dibackup dulu ke /sdcard/Debloater/permanent-backup/",
        "perm_note3": "- Update OTA bisa gagal setelah file sistem dihapus.",
        "perm_note4": "- Reboot disarankan setelah selesai.",
        "perm_safe": "Hapus permanen daftar SAFE", "perm_recommended": "direkomendasikan",
        "perm_caution": "Hapus permanen daftar CAUTION", "perm_features": "fitur bisa berhenti",
        "perm_reinstall": "Pasang ulang dari backup", "perm_restore_hint": "kembalikan APK",
        "perm_none_del": "Tidak ada paket terpasang dari daftar ini.",
        "perm_count": "{n} paket akan dihapus permanen",
        "perm_more": "... dan {n} paket lainnya",
        "perm_confirm": "Ketik HAPUS PERMANEN untuk lanjut:",
        "perm_confirm_word": "HAPUS PERMANEN",
        "perm_done": "Selesai: {done}/{total} paket dihapus permanen.",
        "perm_backup_at": "Backup APK: /sdcard/Debloater/permanent-backup/",
        "perm_path_missing": "(path tidak ditemukan)",
        "perm_failed_ro": "(gagal, partisi mungkin read-only)",
        "perm_backup_failed": "(backup gagal, penghapusan dibatalkan)",
        "perm_files_remain": "(file APK masih ada, tidak dicatat permanen)",
        "reinstall_title": "Pasang Ulang dari Backup",
        "reinstall_section": "Pasang ulang aplikasi dari backup permanen",
        "reinstall_empty": "Folder backup kosong atau tidak ditemukan.",
        "reinstall_all": "Pasang ulang SEMUA", "reinstall_pkgs": "{n} paket",
        "reinstall_user": "Sebagai aplikasi biasa", "reinstall_easy": "paling gampang",
        "reinstall_system": "Sebagai aplikasi sistem", "reinstall_reboot": "perlu reboot",
        "reinstall_done": "Selesai: {done}/{total} paket dipasang ulang.",
        "reinstall_reboot_note": "Reboot agar aplikasi sistem terbaca kembali.",
        "reinstall_failed": "(gagal)",
        'enable_one_q': 'Nyalakan lagi {pkg}? (y/n) ',
        'keep_exists': 'Keep list sudah ada: {path}',
        'keep_created': 'Template keep list dibuat: {path}',
        'keep_edit_hint': 'Edit di Termux, satu paket per baris.',
        'keep_sd_hint': 'Bisa juga taruh debloat-keep.txt di /sdcard/Debloater/.',
        'exclude_repeat_q': 'Kamu mengecualikan {pkg} {n} kali. Tambah ke keep list? (y/n) ',
        "action_uninstall": "uninstall + hapus data", "action_disable": "matikan saja",
        "will_uninstall_label": "Akan uninstall", "will_disable_only": "Akan mematikan",
        "uninstalled_label": "Ter-uninstall", "uninstall_warn": "Uninstall menghapus aplikasi dan semua datanya. Restore tidak bisa mengembalikannya; install lagi dari store jika perlu.",
        "uninstall_note": "Aplikasi non-sistem (SAFE atau CAUTION) di-uninstall diam-diam via Shizuku beserta datanya, tanpa popup installer. Aplikasi sistem hanya dimatikan.",
        "type_uninstall": "Ketik UNINSTALL untuk lanjut: ",
        "uninstall_caution_warn": "Uninstall CAUTION menghapus akun, data, dan progres juga. Restore tidak bisa mengembalikannya; install lagi dari store dan masuk lagi.", "uninstall_fallback_q": "Uninstall gagal. Matikan saja? [y/N]: ", "reversible_disable_only": "hanya yang dimatikan, uninstall final", "uninstalled_pkg": "Ter-uninstall {pkg} (aplikasi + data terhapus).",
        "uninstall_failed_pkg": "Gagal uninstall {pkg}.",
        "uninstalled_record": "Catatan uninstall",
        "restore_uninstalled_note": "{n} aplikasi ter-uninstall tidak bisa dipulihkan di sini. Install lagi dari store jika perlu.",
        "scan_uninstallable": "Bisa uninstall (non-sistem)",
        "detail_action": "Aksi", "detail_user_app": "aplikasi user (non-sistem)",
        "detail_system_app": "aplikasi sistem",
        "search_action_hint": "d = matikan, u = uninstall + hapus data, e = nyalakan, Enter = kembali",
        "dry_run_split": "Dry run saja. {u} akan di-uninstall + data terhapus, {d} akan dimatikan.",
        "report_uninstalled_head": "APLIKASI TER-UNINSTALL ({n})",
        "card_uninstalled": "Ter-uninstall + data terhapus",
        "card_uninstalled_total": "Total ter-uninstall (catatan)",
        "will_act": "Akan memproses {n} paket",
        "dash_caution": "waspada", "dashboard": "RINGKASAN", "device": "Perangkat", "disabled": "Dimatikan",
        "by_word": "oleh", "multi_brand": "Multi-Merek",
        "unknown_device": "Tak dikenal (multi-merek)",
        "tagline": "aman . bisa balik . anti-bootloop",
        "tagline_mid": "aman . bisa balik", "tagline_short": "aman",
        "packages": "paket", "keep_list": "Keep list", "battery": "Baterai",
        "free": "Bebas", "lists": "Daftar", "safe": "aman", "caution": "hati-hati",
        "blocked": "terkunci", "active": "Aktif", "not_running": "Belum jalan",
        "start_shizuku": "nyalakan dulu", "not_set_up": "Belum siap",
        "run_menu1": "menu 1", "debloat": "DEBLOAT", "manage": "KELOLA",
        "system": "SISTEM", "scan": "Pindai paket", "scan_hint": "cek dulu",
        "disable_safe": "Matikan SAFE", "recommended": "disarankan",
        "disable_caution": "Matikan CAUTION", "features_stop": "fitur berhenti",
        "presets": "Profil preset", "by_category": "Matikan kategori", "by_category_short": "Per kategori",
        "search": "Cari paket", "one_by_one": "satu-satu",
        "restore": "Pulihkan / undo", "all_selected": "semua / pilihan",
        "list_disabled": "Yang dimatikan", "view_current": "lihat daftar",
        "tools": "Tools & profil", "tools_short": "Tools", "setup_shizuku": "Siapkan Shizuku",
        "install_rish": "pasang rish", "reboot": "Restart perangkat", "reboot_short": "Restart HP",
        "when_ready": "kalau siap", "exit": "Keluar",
        "menu_hint": "nomor menu, P preset, R restart, 0 keluar",
        "menu_hint_short": "ketik nomor, 0 untuk keluar",
        "select_option": "Pilih opsi:", "invalid": "Opsi tidak valid.",
        "cancelled": "Dibatalkan.", "back_hint": "0 atau q = kembali",
        "preview": "Pratinjau - {n} paket", "selected": "Terpilih",
        "page": "halaman", "last_used": "dipakai",
        "check_hint": "nomor centang 1,3,5-7 | all/none | only 2,5{pages} | Enter lanjut | q batal",
        "check_hint_short": "nomor, all, Enter lanjut, q batal",
        "pages_hint": " | n/p = halaman",
        "tick_prompt": "Centang nomor, Enter untuk lanjut: ",
        "tick_prompt_short": "Centang / Enter: ",
        "nothing_selected": "Belum dipilih - centang nomor/all, q batal.",
        "no_valid": "Tidak ada nomor valid di pilihan itu.",
        "type_numbers": "Ketik nomor, Enter lanjut, q batal.",
        "will_disable": "Akan mematikan {n} paket",
        "dep_warnings": "Peringatan ketergantungan ({n}):",
        "protected_skipped": "Terlindungi dan dilewati ({n}):",
        "warning_counts": "({w} peringatan, {s} terlindungi/dilewati)",
        "confirm": "KONFIRMASI", "result": "HASIL",
        "will_disable_label": "Akan dimatikan", "of_which": "Di antaranya",
        "all_safe": "semua SAFE", "clear_data": "Hapus data",
        "clear_yes": "YA - permanen", "no": "tidak",
        "restore_point": "Titik pulih",
        "restore_point_val": "dibuat sebelum mulai",
        "reversible": "Bisa dibalik", "reversible_val": "ya, menu Pulihkan",
        "disabled_label": "Dimatikan", "failed": "Gagal",
        "data_cleared": "Data dihapus", "health": "Cek kesehatan",
        "health_warn": "lihat di atas", "backup_entries": "Isi backup",
        "package_s": "paket",
        "features_warn": "Sebagian fitur terkait akan berhenti bekerja.",
        "type_disable": "Ketik DISABLE untuk lanjut: ",
        "disable_q": "Matikan {n} paket? (y/n) ",
        "nothing_left": "Tidak ada yang tersisa untuk dimatikan.",
        "no_installed": "Tidak ada paket terpasang dari daftar ini.",
        "or_protected": "Atau semuanya terlindungi / di keep list.",
        "clear_warn": "Menghapus data aplikasi membebaskan ruang, tapi data tidak bisa dipulihkan.",
        "clear_detail": "Akun, pengaturan, cache, dan data unduhan akan dihapus.",
        "clear_caution": "Target CAUTION bisa berisi game, media sosial, dan aplikasi belanja berdata besar.",
        "keep_data_hint": "Enter = simpan data (disarankan)",
        "clear_q": "Hapus data aplikasi juga? (y/N) ",
        "dry_run": "Dry run saja. {n} paket akan dimatikan.",
        "language": "Bahasa / Language", "large_text": "Mode teks besar",
        "animations": "Animasi", "anim_set": "Animasi {state}.",
        "anim_hint": "1/y = aktif, 2/n = nonaktif, 0/q = kembali",
        "result_card": "Kartu hasil", "on": "aktif", "off": "nonaktif",
        "lang_set": "Bahasa diatur ke Indonesia.",
        "large_set": "Mode teks besar {state}.",
        "card_saved": "Kartu hasil disimpan: {path}",
        "card_failed": "Kartu hasil gagal disimpan ke /sdcard/Debloater/.",
        "card_title": "KARTU HASIL",
        "card_by": "oleh GsmXteaM",
        "card_device": "Perangkat", "card_date": "Tanggal",
        "card_batch": "Diproses", "card_total": "Dimatikan sekarang",
        "card_free": "Ruang bebas", "card_safe": "SAFE", "card_caution": "CAUTION",
        "card_reversible": "Bisa dibalik, tanpa root, nyalakan kapan saja.",
        "card_batch_head": "BATCH INI", "card_total_head": "TOTAL",
        "card_category_head": "PER KATEGORI",
        "card_top_batch": "APP TERATAS BATCH INI",
        "card_top_now": "APP DIMATIKAN TERATAS",
        "card_source": "Sumber", "card_protected": "Default terlindungi",
        "card_more": "+{n} lagi", "card_none": "Belum ada app dimatikan.",
        "card_split": "{safe} SAFE | {caution} CAUTION",
        "wizard": "Panduan setup",
        "wizard_intro": "Empat langkah: Shizuku, pindai, matikan SAFE, restart.",
        "wizard_q_hint": "q = berhenti",
        "wizard_stopped": "Panduan berhenti. Jalankan lagi dari Tools -> e.",
        "wizard_done": "Panduan selesai. Menu lengkap siap dipakai.",
        "step": "LANGKAH",
        "reason_feature": "fitur berhenti",
        "reason_extra": "tambahan OEM/Google",
        "back": "Kembali", "installed": "terpasang", "sessions": "sesi",
        "points": "titik", "current": "sekarang", "protected": "terlindungi",
        "never_used": "belum pernah", "today": "hari ini",
        "yesterday": "kemarin", "days_ago": "{d} hari lalu",
        "default_app": "app default", "last_app": "app {group} terakhir",
        "tools_hint": "ota, log, ekspor", "presets_hint": "Fast Gaming",
        "category_hint": "Iklan Google",
        "cat_ads": "Iklan & Analitik", "cat_google": "Ekstra Google",
        "cat_social": "Sosial & Sponsor",
        "cat_microsoft": "Microsoft & Sponsor",
        "cat_financing": "Cicilan (lunas saja)", "cat_oem": "Ekstra OEM",
        "tools_ota": "Cek aktif lagi (OTA)", 'ota_menu': 'Pembaruan Sistem', 'ota_menu_hint': 'nonaktifkan per brand', 'ota_warn': 'Menonaktifkan menghentikan pembaruan perangkat lunak/firmware dan keamanan sampai diaktifkan lagi.', 'ota_pick_brand': 'Pilih brand:', 'ota_detected': 'terdeteksi di perangkat ini', 'ota_none': 'Tidak ada package pembaruan brand ini yang terpasang.', 'ota_on': 'aktif', 'ota_off': 'nonaktif', 'ota_action': 'Nomor = nonaktifkan/aktifkan, a = nonaktifkan semua, e = aktifkan semua, 0/q = kembali:', 'ota_confirm': 'Nonaktifkan {n} package pembaruan? [y/N]:', 'ota_done_disabled': 'Dinonaktifkan: {pkg}', 'ota_done_enabled': 'Diaktifkan: {pkg}', 'ota_failed': 'Gagal: {pkg}',
        "export_profile": "Ekspor profil", "import_profile": "Impor profil",
        "view_log": "Lihat log", "export_report": "Ekspor laporan",
        "undo_session": "Undo sesi terakhir",
        "verify_backup": "Verifikasi backup",
        "export_unknown": "Ekspor app tak dikenal",
        "permission_audit": "Audit izin", "theme": "Tema / warna",
        "run_wizard": "Jalankan panduan", "no_log": "(belum ada log)",
        "restore_all": "Pulihkan semua dari backup",
        "restore_selected": "Pulihkan paket pilihan",
        "restore_session": "Pulihkan satu sesi",
        "restore_point_menu": "Pulihkan dari titik pulih",
        "select_category": "Pilih kategori: ",
        "select_preset": "Pilih preset: ",
        "select_theme": "Pilih tema: ", "keyword": "Kata kunci: ",
        "number_prompt": "Nomor, q batal: ",
        "search_hint": "nomor = detail, only 1,3-5 = matikan batch",
        "no_match": "Tidak ada paket cocok dengan kata kunci itu.",
        "skipping": "Lewati {pkg} ({tag}).",
        "nothing_disable_sel": "Tidak ada pilihan yang bisa dimatikan.",
        "blocked_msg": "Paket ini terkunci. Tidak akan dimatikan.",
        "unknown_msg": "Paket tak dikenal. Hanya daftar yang dimatikan.",
        "protected_msg": "Terlindungi (app default / keep list).",
        "enabled_pkg": "Dinyalakan {pkg}", "disabled_pkg": "Dimatikan {pkg}",
        "disable_enable_hint": "d = matikan, e = nyalakan, Enter = kembali",
        "scan_detected": "Terdeteksi: {device}",
        "scan_reading": "Membaca daftar paket terpasang...",
        "scan_title": "PINDAI", "scan_summary": "RINGKASAN PINDAI", "safe_found": "SAFE ditemukan",
        "caution_found": "CAUTION ditemukan", "blocked_here": "Terkunci di sini",
        "already_disabled_label": "Sudah dimatikan", "by_category_head": "Per kategori:",
        "scan_saved": "Pindai lengkap disimpan:", "none_found": "(tidak ada)",
        "safe_heading": "* SAFE - boleh dimatikan ({n})",
        "caution_heading": "* CAUTION - fitur berhenti ({n})",
        "blocked_heading": "* BLOCKED - terkunci ({n})",
        "scan_note": "Paket di luar daftar ini tidak disentuh.",
        "scan_showing": "Menampilkan {a}-{b} dari {n}",
        "scan_page_hint": "n/p = halaman, Enter/q = selesai",
        "safe_only_note": "Daftar aman saja. Aplikasi non-sistem di-uninstall + data terhapus; aplikasi sistem dimatikan.",
        "caution_warn": "Fitur terkait akan berhenti. Contoh: galeri mati membuat pratinjau foto kamera rusak.",
        "preset_light": "iklan, analitik & sponsor (SAFE)",
        "preset_balanced": "daftar SAFE penuh (disarankan)",
        "preset_aggressive": "SAFE + CAUTION, cicilan/akun dikecualikan",
        "preset_privacy": "iklan, analitik, telemetri, pelacak",
        "preset_gaming": "SAFE + sosial/belanja, alat game aman",
        "aggressive_warn": "Aggressive berisi CAUTION: fitur berhenti.",
        "aggressive_note": "Tetap ada checklist dan ketik DISABLE.",
        "unknown_preset": "Preset tak dikenal: {name}",
        "keep_current": "Terlindungi keep list ({n}):",
        "keep_empty": "Keep list kosong.",
        "keep_add": "Tambah app ke keep list",
        "keep_remove": "Hapus app dari keep list",
        "keep_template": "Buat template / lihat path",
        "add_numbers": "Nomor tambah, q batal: ",
        "remove_numbers": "Nomor hapus, q batal: ",
        "numbers_hint": "mis. 1,3,5-7",
        "nothing_added": "Tidak ada yang ditambah.",
        "nothing_removed": "Tidak ada yang dihapus.",
        "added_keep": "{n} app ditambah ke keep list.",
        "removed_keep": "{n} app dihapus dari keep list.",
        "no_add_left": "Tidak ada app terdaftar tersisa.",
        "restore_numbers": "Nomor pulihkan, q batal: ",
        "session_number": "Nomor sesi, q batal: ",
        "point_number": "Nomor titik pulih, q batal: ",
        "enable_them_q": "Nyalakan lagi? (y/n) ",
        "enable_these_q": "Nyalakan {n} paket ini? (y/n) ",
        "backup_empty": "Backup kosong.",
        "backup_empty_disabled": "Backup kosong. {n} paket terdaftar sedang dimatikan:",
        "backup_empty_ok": "Backup kosong, tidak ada paket dimatikan.",
        "outside_note": "Ini juga menyalakan app di luar tool ini.",
        "no_sessions": "Belum ada sesi tercatat.",
        "no_points": "Belum ada titik pulih tercatat.",
        "nothing_after_point": "Tidak ada yang dimatikan setelah titik itu.",
        "disabled_after_point": "{n} paket dimatikan setelah {name}:",
        "nothing_restore": "Tidak ada yang dipulihkan.",
        "restore_complete": "Pulih selesai ({label}).",
        "restore_partial": "Pulih {ok}/{total} ({label}). Masih mati: {failed}",
        "restore_retry": "Tetap di backup; cek Shizuku, coba lagi.",
        "wiz_step1": "Siapkan Shizuku", "wiz_step2": "Pindai HP ini",
        "wiz_step3": "Matikan daftar SAFE",
        "wiz_step4": "Restart kalau siap",
        "wiz_active": "Shizuku sudah aktif ({uid}).",
        "wiz_not_active": "Shizuku belum aktif.",
        "wiz_run_setup_q": "Setup Shizuku? (y/n) ",
        "wiz_still": "Shizuku masih belum aktif.",
        "wiz_still_note": "Nyalakan, izinkan Termux, lalu Tools -> e.",
        "wiz_scan_q": "Pindai sekarang? (y/n) ",
        "wiz_checklist_note": "Checklist dulu; tidak ada yang mati sendiri.",
        "wiz_open_safe_q": "Buka SAFE? (y/n) ",
        "welcome_intro": "Baru pertama? Panduan ini menuntun Shizuku, pindai, matikan SAFE, dan restart.",
        "welcome_hint": "Enter = mulai panduan, n = langsung menu",
        "welcome_q": "Mulai panduan? (Y/n) ",
        "pause_return": "Tekan Enter untuk kembali ke menu...",
        "pause_short": "Tekan Enter...",
        "reboot_q": "Restart HP sekarang? (y/N) ",
        "rebooting": "Restart sekarang. Tunggu boot normal.",
        "reboot_tip": "Tips: restart sekali untuk cek boot normal.",
        "reboot_tip_note": "Santai - selesaikan menu lain dulu, lalu menu R kalau siap.",
        "theme_classic": "KLASIK", "theme_icecream": "ES KRIM",
        "theme_extra": "EKSTRA", "theme_neon": "NEON / SCI-FI",
        "theme_tokyo": "TOKYO", "theme_night": "MALAM",
        "theme_rgb": "RGB",
        "theme_page_hint": "n/p = halaman, 0 atau q = kembali",
        "theme_mono_note": "mono = teks polos, seperti --no-color",
        "theme_set": "Tema diatur ke {name}.",
        "theme_restart_note": "Restart script untuk mono penuh.",
        "large_hint": "1/y = aktif, 2/n = nonaktif, 0/q = kembali",
        "large_enable": "Aktifkan", "large_disable": "Nonaktifkan",
        "card_saved_label": "Kartu hasil disimpan:",
        "data_cleared_mark": "(data dihapus)",
        "total_disabled": "Total dimatikan: {n}",
        "no_disabled": "(tidak ada paket dimatikan)",
        "report_exported": "Laporan diekspor.",
        "report_title": "LAPORAN", "report_lists": "Daftar",
        "report_disabled_head": "PAKET DIMATIKAN ({n})",
        "report_log_head": "LOG TERAKHIR", "report_no_log": "(belum ada log)",
        "unknown_title": "APP SISTEM TAK DIKENAL",
        "unknown_note": "Paket sistem yang tidak ada di daftar SAFE / CAUTION / BLOCKED. Kirim file ini ke pembuat script agar diklasifikasikan.",
        "unknown_head": "TAK DIKENAL ({n})",
        "perm_title": "AUDIT IZIN", "perm_total": "App berizin sensitif",
        "perm_head": "APP ({n})", "perm_class": "Kelas",
        "perm_list": "Izin",
        "log_title": "LOG",
        "export_total": "Total",
        "perm_reading": "Membaca izin yang diberikan...",
        "perm_none": "Tidak ada app berizin sensitif,",
        "perm_none_note": "atau ROM ini tidak menampilkannya.",
        "perm_saved": "Audit disimpan:",
        "perm_disable_q": "only 1,3-5, Enter lewati: ",
        "perm_hint": "ketik only + nomor untuk matikan batch",
        "detail_package": "Paket", "detail_class": "Kelas",
        "detail_state": "Status", "detail_last": "Terakhir dipakai",
        "detail_protected": "Terlindungi", "state_disabled": "dimatikan",
        "state_enabled": "aktif", "detail_sensitive": "Sensitif",
        "health_ok": "Launcher, keyboard, dialer, SMS, browser, Settings, SystemUI, Play Store, dan Play Services tidak dimatikan.",
        "health_broken": "Paket kritis dimatikan:",
        "health_restore_q": "Pulihkan sekarang? (y/n) ",
        "health_restored": "Paket kritis dipulihkan.",
        "health_partial": "Pulih {ok}/{total}; sisanya tetap mati.",
        "preflight_device": "Perangkat: {device}",
        "battery_low": "Baterai rendah: {n}%. Cas sebelum restart.",
        "battery_ok": "Baterai: {n}%",
        "free_space": "Ruang bebas: {free}",
        "defaults_protected": "App default terlindungi: {n}",
        "rish_missing": "rish tidak ditemukan di PATH Termux.",
        "rish_missing_note": "Jalankan menu 1 (Siapkan Shizuku) dulu.",
        "testing_shizuku": "Tes Shizuku: rish -c id",
        "shizuku_not_running": "Shizuku belum jalan / Termux belum diizinkan.",
        "shizuku_start_note": "Buka Shizuku, nyalakan via Wireless debugging, izinkan Termux.",
        "coloros_note": "ColorOS: aktifkan 'Disable permission monitoring' di Developer options bila gagal.",
        "samsung_note": "Samsung: matikan Auto Blocker saat debloat.",
        "shizuku_active": "Shizuku aktif ({uid}).", "root_active": "Root aktif.", "root_unavailable": "Root (su) tidak tersedia atau izin ditolak.", "root_unavailable_note1": "Berikan akses root ke Termux di Magisk/KernelSU/APatch,", "root_unavailable_note2": "atau jalankan tanpa --root untuk memakai Shizuku.",
        "setup_step1": "1. Nyalakan Developer options & Wireless debugging.",
        "setup_step2": "2. Buka Shizuku, nyalakan via Wireless debugging (pairing).",
        "setup_samsung": "Samsung: 'Allow apps from unverified developers' ada di Developer options. Matikan Auto Blocker bila perintah terblokir.",
        "setup_install": "Pasang rish ke Termux otomatis.",
        "setup_install_note": "Butuh internet. rish diambil dari app Shizuku terpasang - jawab y saja.",
        "setup_hint": "y = pasang sekarang, n = kembali",
        "setup_install_q": "Pasang rish sekarang? (y/n) ",
        "setup_skipped": "Dilewati. Jalankan menu 1 lagi kalau siap.",
        "setup_wait": "Memasang rish, tunggu...",
        "setup_failed": "Pasang otomatis belum selesai. Cek:",
        "setup_check_net": "- Internet nyala (Wi-Fi / data seluler).",
        "setup_check_app": "- App Shizuku terpasang.",
        "setup_check_started": "- Shizuku nyala via Wireless debugging.",
        "setup_allow": "Izinkan Termux saat prompt Shizuku muncul.",
        "setup_done": "rish terpasang, Shizuku aktif ({uid}).",
        "setup_next": "Lanjut: menu 2 pindai, menu 3 matikan SAFE.",
        "setup_not_active": "rish terpasang, Shizuku belum aktif.",
        "setup_retry_note": "Nyalakan Shizuku, izinkan Termux, lalu menu 2.",
        "ota_empty": "Backup kosong. Tidak ada yang dicek.",
        "ota_ok": "Semua paket backup masih dimatikan.",
        "ota_back": "{n} paket aktif lagi, mungkin karena update:",
        "ota_disable_q": "Matikan lagi? (y/n) ",
        "profile_empty": "Backup kosong. Matikan sesuatu dulu.",
        "profile_exported": "Profil diekspor: {n} paket",
        "copy_failed": "(gagal salin ke /sdcard/Debloater/)",
        "profile_missing": "Tidak ada profil di /sdcard/Debloater/ / home.",
        "profile_expected": "Diharapkan:",
        "profile_info": "Profil: {n} paket, {listed} terdaftar di sini.",
        "profile_skipping": "Lewati {n} paket terkunci/tak dikenal:",
        "unknown_exported": "{n} app sistem tak dikenal diekspor.",
        "unknown_more": "... dan {n} lagi di file.",
        "undo_last": "Sesi terakhir: {name} ({n} paket)",
        "undo_q": "Pulihkan paket ini? (y/n) ",
        "verify_info": "Backup: {backup} | terdaftar mati: {disabled}",
        "verify_missing": "Di backup tapi tidak mati ({n}):",
        "verify_extra": "Mati tapi tidak di backup ({n}):",
        "verify_ok": "Backup cocok dengan perangkat ini.",
        "verify_repair_q": "Perbaiki backup agar cocok? (y/n) ",
        "verify_repaired": "Backup diperbaiki: {n} isi.",
        "setup_incomplete": "Setup perangkat tampak belum selesai. Mematikan app sekarang bisa mengunci setup.",
        "setup_incomplete_q": "Tetap lanjut? (y/n) ",
        "setup_unknown": "Tidak bisa memastikan setup selesai; lanjut dengan hati-hati.",
        "health_unknown": "Tidak bisa membaca paket mati, kesehatan tak diketahui. Cek Shizuku.",
        "verify_unknown": "Tidak bisa membaca paket mati. Backup tidak diubah.",
        "restore_skipped": "Lewati {n} paket tidak valid, terkunci, atau tidak mati.",
        "restore_all_q": "Pulihkan {n} paket ini? (y/n) ",
        "already_disabled": "Sudah mati, dilewati: {pkg}",
        "enable_failed": "Gagal menyalakan {pkg}; tetap di backup.",
        "disable_failed_pkg": "Gagal mematikan {pkg}.",
        "profile_too_big": "File profil terlalu besar / baris terlalu banyak; tidak diimpor.",
        "unknown_brand_note": "Merek tak dikenal: hanya preload Google dan partner ditampilkan.",
        "write_failed": "Gagal menulis {path}.",
        "accessibility_in_use": "layanan aksesibilitas dipakai",
        'theme_kawaii': 'KAWAII', 'theme_anime': 'ANIME',
        'theme_nature': 'ALAM', 'theme_seasons': 'MUSIM',
        'appearance': 'Tampilan cute', 'appearance_hint': 'maskot, banner, progress, fokus, kepadatan, bingkai', 'live_preview': 'Pratinjau langsung',
        'mascot': 'Maskot', 'mascot_hint': 'pilih gaya maskot, atau matikan',
        'mascot_off': 'Mati', 'mascot_cat': 'Kucing',
        'mascot_bunny': 'Kelinci', 'mascot_robot': 'Robot',
        'mascot_owl': 'Burung Hantu', 'mascot_wolf': 'Serigala',
        'mascot_dragon': 'Naga', 'mascot_panda': 'Panda',
        'mascot_ghost': 'Hantu', 'mascot_skull': 'Tengkorak',
        'mascot_penguin': 'Penguin', 'mascot_alien': 'Alien',
        'mascot_ninja': 'Ninja', 'mascot_bug': 'Bug',
        'mascot_hacker': 'Hacker', 'mascot_terminal': 'Terminal',
        'mascot_fox': 'Rubah', 'mascot_frog': 'Kodok',
        'mascot_bear': 'Beruang', 'mascot_octopus': 'Gurita',
        'mascot_rocket': 'Roket',
        'mascot_set': 'Maskot diatur ke {name}.', 'mascot_happy_line': 'siap kapan pun kamu siap!',
        'mascot_sleepy_line': 'nyalakan Shizuku biar aku bangun...', 'mascot_caution_line': 'hati-hati, fitur akan berhenti!',
        'mascot_done_line': 'yay, selesai!', 'banner_style': 'Gaya banner',
        'banner_hint': 'pilih tampilan judul', 'banner_rounded': 'Rounded',
        'banner_block': 'Blok', 'banner_minimal': 'Minimal',
        'banner_cute': 'Cute', 'banner_set': 'Gaya banner diatur ke {name}.',
        'progress_style': 'Progress bar', 'progress_hint': 'pilih gaya progress bar',
        'progress_block': 'Blok', 'progress_heart': 'Hati',
        'progress_star': 'Bintang', 'progress_arrow': 'Panah',
        'progress_wave': 'Gelombang', 'progress_set': 'Progress bar diatur ke {name}.',
        'auto_theme': 'Tema otomatis per jam', 'auto_theme_hint': 'pastel pagi, neon malam',
        'auto_theme_note': 'Tema otomatis berlaku saat script dimulai. Memilih tema manual mematikannya.', 'auto_theme_set': 'Tema otomatis {state}.',
        'greet_morning': 'Selamat pagi!', 'greet_afternoon': 'Selamat siang!',
        'greet_evening': 'Selamat sore!', 'greet_night': 'Selamat malam!', 'delete_folder': 'Hapus folder Debloater', 'delete_folder_warn': 'Menghapus /sdcard/Debloater termasuk backup APK permanen. Tidak bisa dibatalkan.', 'delete_folder_done': 'Folder Debloater dihapus.', 'delete_folder_none': 'Folder Debloater tidak ditemukan.', 'delete_folder_keep': 'Kecuali: {path} (tidak dihapus)', 'delete_folder_confirm': 'Enter = hapus, q = batal: ',
        'status_invalid': 'TIDAK VALID',
        'status_blocked': 'DIBLOKIR',
        'status_do_not_disable': '(jangan dimatikan)',
        'status_skip': 'lewati',
        'status_already_disabled': 'sudah dimatikan',
        'status_not_user_app': '(bukan app pengguna)',
        'perm_done_backup': '(permanen, backup di {path})',
        'input_closed': 'Input ditutup. Sampai jumpa.',
        'changelog_page_prompt': 'Enter = lanjut, q = selesai: ',
        'added_keep_list': 'Ditambahkan ke keep list: {pkg}',
        'output_label': 'Output: {out}',
        'backup_label': 'Backup: {name}',
        'session_label': 'Sesi: {name}',
        'unknown_option': 'Opsi tidak dikenal: {opt}',
        'unknown_theme': 'Tema tidak dikenal: {name}',
        'usage_value': 'Penggunaan: {cmd} NILAI',
        'usage_modifier': 'Penggunaan: modifier butuh perintah, atau tanpa opsi untuk menu',
        'usage_lang': 'Penggunaan: --lang en|id|ko|ja|zh',
        'help_by': 'Android Debloater v{version} oleh GsmXteaM',
        'help_usage': 'Penggunaan: python Android-Debloater_v{version}.py [opsi] [--yes]',
        'help_none': '  (tanpa opsi)    menu interaktif',
        'help_root': '  --root          paksa backend Root (su)',
        'help_shizuku': '  --shizuku       paksa backend Shizuku (rish)',
        'help_auto': '  --auto          deteksi otomatis Root, lalu Shizuku (default)',
        'help_scan': '  --scan          pindai bloatware terpasang',
        'help_dry_run': '  --dry-run       pratinjau target SAFE, tidak mengubah apa pun',
        'help_safe': '  --safe          daftar SAFE: uninstall app non-sistem + data (ketik UNINSTALL), matikan app sistem (ketik DISABLE)',
        'help_caution': '  --caution       daftar CAUTION: uninstall app non-sistem + data (ketik UNINSTALL), matikan app sistem (ketik DISABLE)',
        'help_restore': '  --restore       menu pemulihan',
        'help_search': '  --search KATA   cari satu package',
        'help_health': '  --health        cek kesehatan',
        'help_undo': '  --undo-last     pulihkan sesi mematikan terakhir',
        'help_verify': '  --verify-backup cek backup terhadap package dimatikan',
        'help_preset': '  --preset NAMA   light|balanced|aggressive|privacy|gaming',
        'help_export_unknown': '  --export-unknown ekspor app sistem tak dikenal ke file',
        'help_audit': '  --audit-permissions daftar izin sensitif app dalam daftar',
        'help_reboot': '  --reboot        restart perangkat lewat Shizuku',
        'help_theme': '  --theme NAMA    ',
        'help_lang': '  --lang KODE     en|id|ko|ja|zh (tersimpan)',
        'help_large': '  --large-text    mode teks besar (tersimpan)',
        'help_card': '  --result-card   simpan/bagikan kartu hasil',
        'help_no_color': '  --no-color      teks polos, tanpa warna',
        'help_no_anim': '  --no-anim       tanpa animasi (juga DEBLOAT_NO_ANIM=1)',
        'help_anim': '  --anim          animasi aktif untuk jalan ini',
        'help_yes': '  --yes           lewati checklist dan konfirmasi (bertindak ke seluruh daftar, termasuk uninstall)',
        'help_clear': '  --clear-data    sekalian hapus data app (tidak bisa dipulihkan)',
        'badge_head': 'BADGE', 'badge_first': 'Bersih Pertama',
        'badge_10': '10 App Mati', 'badge_50': '50 App Mati',
        'badge_100': '100 App Mati', 'badge_250': '250 App Mati',
        'badge_privacy': 'Pahlawan Privasi', 'badge_gaming': 'Siap Gaming',
        'badge_light': 'Sentuhan Ringan', 'badge_balanced': 'Bersih Seimbang',
        'badge_aggressive': 'Bersih Mendalam',
        'home': 'Beranda', 'focus_mode': 'Mode fokus', 'focus_hint': 'sembunyikan dashboard dan maskot, menu sama', 'focus_set': 'Mode fokus {state}.',
        'density': 'Kepadatan UI', 'density_compact': 'Rapat', 'density_normal': 'Normal', 'density_comfy': 'Lega', 'density_hint': 'jarak antar baris menu', 'density_set': 'Kepadatan UI: {name}.',
        'frame_style': 'Bingkai layar', 'frame_rounded': 'Membulat', 'frame_double': 'Ganda', 'frame_minimal': 'Minimal', 'frame_none': 'Tanpa', 'frame_hint': 'bingkai di kartu dan kotak', 'frame_set': 'Bingkai layar: {name}.',
        'last_opened': 'terakhir dibuka', 'storage': 'Storage', 'unknown_value': 'tak diketahui',
        "query_failed": "Tidak bisa membaca daftar paket. Cek Shizuku lalu coba lagi. Tidak ada yang diubah.",
        "record_write_failed": "Peringatan: {pkg} berubah, tetapi catatan pulihnya gagal disimpan.",
        "restore_point_failed": "Titik pulih gagal dibuat, jadi tidak ada yang diubah.",
        "session_write_failed": "Peringatan: catatan sesi gagal disimpan.",
        "undo_none_latest": "Sesi terakhir tidak punya paket untuk dipulihkan (sudah di-uninstall atau gagal). Sesi lama tidak dipakai.",
        "clear_failed_pkg": "Gagal menghapus data {pkg}.",
        "config_write_failed": "Berlaku sekarang, tetapi pengaturan itu gagal disimpan.",
        "reboot_failed": "Perintah reboot gagal. Cek Shizuku lalu coba lagi.",
        "detail_version": "Versi", "detail_version_code": "Kode versi",
        "detail_installer": "Pemasang", "detail_first_installed": "Pertama dipasang",
        "detail_last_updated": "Terakhir diperbarui", "detail_apk_path": "Path APK",
        "action_disable_protected": "hanya matikan (dilindungi)"
    },
    "ko": {
        "perm_single": "패키지 하나 영구 삭제", "perm_single_hint": "목록에서 선택",
        "perm_pick": "영구 삭제할 패키지 번호 입력:",
        "rb_title": "재부팅 메뉴", "rb_soft": "소프트 재부팅", "rb_soft_hint": "UI만 재시작",
        "rb_normal": "기기 재부팅", "rb_normal_hint": "일반 재시작",
        "rb_recovery": "리커버리 재부팅", "rb_recovery_hint": "리커버리 모드",
        "rb_bootloader": "부트로더 재부팅", "rb_bootloader_hint": "부트로더 모드",
        "rb_download": "다운로드 모드 재부팅", "rb_download_hint": "Samsung Odin 모드",
        "rb_fastboot": "Fastboot 재부팅", "rb_fastboot_hint": "fastbootd 모드",
        "perm_menu": "영구 삭제", "perm_menu_hint": "루트 모드",
        "perm_title_del": "블로트웨어 영구 삭제 (루트 모드)",
        "perm_root_only": "이 기능은 루트 모드 전용입니다.",
        "perm_shizuku_note": "Shizuku 모드에서는 일반 비활성화/제거 메뉴를 사용하세요. 복원 메뉴로 되돌릴 수 있습니다.",
        "perm_warn": "경고: 영구 삭제는 시스템 APK 파일을 제거합니다.",
        "perm_note1": "- 복원 메뉴로 되돌릴 수 없습니다.",
        "perm_note2": "- APK는 먼저 /sdcard/Debloater/permanent-backup/에 백업됩니다.",
        "perm_note3": "- 시스템 파일 삭제 후 OTA 업데이트가 실패할 수 있습니다.",
        "perm_note4": "- 완료 후 재부팅을 권장합니다.",
        "perm_safe": "SAFE 목록 영구 삭제", "perm_recommended": "권장",
        "perm_caution": "CAUTION 목록 영구 삭제", "perm_features": "기능이 중단될 수 있음",
        "perm_reinstall": "백업에서 다시 설치", "perm_restore_hint": "APK 복원",
        "perm_none_del": "이 목록에서 설치된 패키지가 없습니다.",
        "perm_count": "{n}개 패키지가 영구 삭제됩니다",
        "perm_more": "... 외 {n}개 패키지",
        "perm_confirm": "계속하려면 DELETE PERMANENT 입력:",
        "perm_confirm_word": "DELETE PERMANENT",
        "perm_done": "완료: {done}/{total}개 패키지 영구 삭제됨.",
        "perm_backup_at": "APK 백업: /sdcard/Debloater/permanent-backup/",
        "perm_path_missing": "(경로를 찾을 수 없음)",
        "perm_failed_ro": "(실패, 파티션이 읽기 전용일 수 있음)",
        "perm_backup_failed": "(백업 실패, 삭제 취소됨)",
        "perm_files_remain": "(APK 파일이 남아 있어 영구 삭제로 기록되지 않음)",
        "reinstall_title": "백업에서 다시 설치",
        "reinstall_section": "영구 백업에서 앱 다시 설치",
        "reinstall_empty": "백업 폴더가 비어 있거나 없습니다.",
        "reinstall_all": "모두 다시 설치", "reinstall_pkgs": "{n}개 패키지",
        "reinstall_user": "일반 앱으로", "reinstall_easy": "가장 쉬움",
        "reinstall_system": "시스템 앱으로", "reinstall_reboot": "재부팅 필요",
        "reinstall_done": "완료: {done}/{total}개 패키지 다시 설치됨.",
        "reinstall_reboot_note": "시스템 앱이 다시 인식되도록 재부팅하세요.",
        "reinstall_failed": "(실패)",
        'enable_one_q': '{pkg}을(를) 다시 켤까요? (y/n) ',
        'keep_exists': '유지 목록이 이미 있습니다: {path}',
        'keep_created': '유지 목록 템플릿 생성됨: {path}',
        'keep_edit_hint': 'Termux에서 한 줄에 패키지 하나씩 편집하세요.',
        'keep_sd_hint': 'debloat-keep.txt를 /sdcard/Debloater/에 둘 수도 있습니다.',
        'exclude_repeat_q': '{pkg}을(를) {n}번 제외했습니다. 유지 목록에 추가할까요? (y/n) ',
        "action_uninstall": "삭제 + 데이터 삭제", "action_disable": "비활성화만",
        "will_uninstall_label": "삭제 예정", "will_disable_only": "비활성화 예정",
        "uninstalled_label": "삭제됨", "uninstall_warn": "삭제하면 앱과 모든 데이터가 지워집니다. 복원으로 되돌릴 수 없으니 필요하면 스토어에서 다시 설치하세요.",
        "uninstall_note": "비시스템 앱(SAFE 또는 CAUTION)은 Shizuku로 조용히 데이터와 함께 삭제되며 설치 팝업이 없습니다. 시스템 앱은 비활성화만 됩니다.",
        "type_uninstall": "계속하려면 UNINSTALL 입력: ",
        "uninstall_caution_warn": "CAUTION 삭제는 계정, 데이터, 진행 상황도 지웁니다. 복원할 수 없으니 스토어에서 다시 설치하고 로그인하세요.", "uninstall_fallback_q": "삭제 실패. 대신 비활성화할까요? [y/N]: ", "reversible_disable_only": "비활성화만 가능, 삭제는 최종", "uninstalled_pkg": "{pkg} 삭제됨 (앱 + 데이터 삭제).",
        "uninstall_failed_pkg": "{pkg} 삭제 실패.",
        "uninstalled_record": "삭제 기록",
        "restore_uninstalled_note": "삭제된 앱 {n}개는 여기서 복원할 수 없습니다. 필요하면 스토어에서 다시 설치하세요.",
        "scan_uninstallable": "삭제 가능 (비시스템)",
        "detail_action": "작업", "detail_user_app": "사용자 앱 (비시스템)",
        "detail_system_app": "시스템 앱",
        "search_action_hint": "d = 비활성화, u = 삭제 + 데이터 삭제, e = 활성화, Enter = 뒤로",
        "dry_run_split": "미리보기만 합니다. {u}개 삭제 + 데이터 삭제, {d}개 비활성화 예정입니다.",
        "report_uninstalled_head": "삭제된 앱 ({n})",
        "card_uninstalled": "삭제 + 데이터 삭제",
        "card_uninstalled_total": "삭제 총계 (기록)",
        "will_act": "{n}개 패키지 처리 예정",
        "dash_caution": "주의", 'dashboard': '현황', 'device': '기기', 'disabled': '꺼짐', 'by_word': '제작',
        'multi_brand': '멀티 브랜드', 'unknown_device': '미확인 (멀티 브랜드)',
        'tagline': '안전 . 복원 가능 . 부팅 안전', 'tagline_mid': '안전 . 복원 가능',
        'tagline_short': '안전', 'packages': '패키지', 'keep_list': '유지 목록',
        'battery': '배터리', 'free': '여유', 'lists': '목록', 'safe': '안전',
        'caution': '주의', 'blocked': '잠김', 'active': '활성', 'not_running': '실행 안 됨',
        'start_shizuku': 'Shizuku 시작', 'not_set_up': '설정 안 됨', 'run_menu1': '메뉴 1',
        'debloat': 'DEBLOAT', 'manage': '관리', 'system': '시스템', 'scan': '패키지 검사',
        'scan_hint': '먼저 확인', 'disable_safe': 'SAFE 끄기', 'recommended': '추천',
        'disable_caution': 'CAUTION 끄기', 'features_stop': '기능 중단',
        'presets': '프리셋 프로필', 'by_category': '분류별 끄기', 'by_category_short': '분류별', 'search': '패키지 검색',
        'one_by_one': '하나씩', 'restore': '복원/되돌리기', 'all_selected': '전체/선택',
        'list_disabled': '꺼진 목록', 'view_current': '현재 보기', 'tools': '도구 & 프로필', 'tools_short': '도구',
        'setup_shizuku': 'Shizuku 설정', 'install_rish': 'rish 설치', 'reboot': '기기 재부팅', 'reboot_short': '재부팅',
        'when_ready': '준비되면', 'exit': '종료',
        'menu_hint': '메뉴 번호, P 프리셋, R 재부팅, 0 종료',
        'menu_hint_short': '번호 입력, 0 종료', 'select_option': '선택하세요:',
        'invalid': '잘못된 옵션.', 'cancelled': '취소됨.', 'back_hint': '0/q = 뒤로',
        'preview': '미리보기 - {n} 패키지', 'selected': '선택됨', 'page': '페이지',
        'last_used': '최근 사용',
        'check_hint': '번호로 체크/해제, 예: 1,3,5-7 | all/none | only 2,5 = 그것만{pages} | Enter = 계속 | q = 취소',
        'check_hint_short': '번호 체크, all = 전체, Enter = 계속, q = 취소',
        'pages_hint': ' | n/p 페이지', 'tick_prompt': '번호 체크, Enter 계속: ',
        'tick_prompt_short': '체크 / Enter: ',
        'nothing_selected': '선택 없음 - 번호 체크나 all 입력, q 취소.',
        'no_valid': '유효한 번호가 없습니다.',
        'type_numbers': '체크할 번호 입력, Enter 계속, q 취소.',
        'will_disable': '{n}개 패키지를 끕니다', 'dep_warnings': '의존성 경고 ({n}):',
        'protected_skipped': '보호되어 건너뜀 ({n}):',
        'warning_counts': '(경고 {w}개, 보호/건너뜀 {s}개)', 'confirm': '확인',
        'result': '결과', 'will_disable_label': '끄기 예정', 'of_which': '그중',
        'all_safe': '전부 SAFE', 'clear_data': '데이터 삭제', 'clear_yes': '예 - 복원 불가',
        'no': '아니요', 'restore_point': '복원 지점', 'restore_point_val': '끄기 전 생성',
        'reversible': '복원 가능', 'reversible_val': '예, 복원 메뉴에서',
        'disabled_label': '꺼짐', 'failed': '실패', 'data_cleared': '데이터 삭제됨',
        'health': '상태 점검', 'health_warn': '위 경고 확인', 'backup_entries': '백업 항목',
        'package_s': '패키지', 'features_warn': '일부 관련 기능이 중단됩니다.',
        'type_disable': '계속하려면 DISABLE 입력: ',
        'disable_q': '{n}개 패키지를 끌까요? (y/n) ',
        'nothing_left': '제외 후 끌 항목이 없습니다.',
        'no_installed': '이 목록에서 설치된 패키지를 찾지 못했습니다,',
        'or_protected': '    또는 모두 보호 중이거나 유지 목록에 있습니다.',
        'clear_warn': '앱 데이터 삭제 시 공간이 늘지만 복원할 수 없습니다.',
        'clear_detail': '계정, 설정, 캐시, 다운로드 데이터가 삭제됩니다.',
        'clear_caution': 'CAUTION 대상에는 데이터가 큰 게임·소셜·쇼핑 앱이 있을 수 있습니다.',
        'keep_data_hint': 'Enter = 데이터 유지 (추천)', 'clear_q': '앱 데이터도 삭제? (y/N) ',
        'dry_run': '모의 실행만. {n}개 패키지가 꺼질 예정입니다.',
        'language': '언어 / Language', 'large_text': '큰 글자 모드',
        'animations': '애니메이션', 'anim_set': '애니메이션 {state}.',
        'anim_hint': '1/y 켜기, 2/n 끄기, 0/q 뒤로', 'result_card': '결과 카드', 'on': '켜짐',
        'off': '꺼짐', 'lang_set': '언어가 한국어로 설정됨.',
        'large_set': '큰 글자 모드 {state}.', 'card_saved': '결과 카드 저장됨: {path}',
        'card_failed': '결과 카드 저장 실패: /sdcard/Debloater/', 'card_title': '결과 카드',
        'card_by': '제작 GsmXteaM', 'card_device': '기기', 'card_date': '날짜',
        'card_batch': '처리됨', 'card_total': '현재 꺼짐', 'card_free': '여유 공간',
        'card_safe': 'SAFE', 'card_caution': 'CAUTION',
        'card_reversible': '복원 가능, 루트 불필요 - 언제든 다시 켜세요.',
        'card_batch_head': '이번 작업', 'card_total_head': '합계',
        'card_category_head': '분류별', 'card_top_batch': '이번 작업 주요 앱',
        'card_top_now': '꺼진 주요 앱', 'card_source': '출처',
        'card_protected': '보호된 기본 앱', 'card_more': '+{n}개 더',
        'card_none': '꺼진 앱 없음.', 'card_split': '{safe} SAFE | {caution} CAUTION',
        'wizard': '설정 마법사', 'wizard_intro': '네 단계: Shizuku, 검사, SAFE 끄기, 재부팅.',
        'wizard_q_hint': '아무 단계에서나 q = 마법사 중단',
        'wizard_stopped': '마법사 중단됨. 도구 -> e에서 다시 실행하세요.',
        'wizard_done': '마법사 완료. 전체 메뉴를 사용할 수 있습니다.', 'step': '단계',
        'reason_feature': '기능이 중단됨', 'reason_extra': '선택형 OEM/Google 추가',
        'back': '뒤로', 'installed': '설치됨', 'sessions': '세션', 'points': '지점',
        'current': '현재', 'protected': '보호됨', 'never_used': '사용 안 함', 'today': '오늘',
        'yesterday': '어제', 'days_ago': '{d}일 전', 'default_app': '기본 앱',
        'last_app': '마지막 {group} 앱', 'tools_hint': 'ota·로그·내보내기',
        'presets_hint': '라이트..게임', 'category_hint': '광고, google...',
        'cat_ads': '광고 및 분석', 'cat_google': 'Google 추가',
        'cat_social': '소셜·제휴 선탑재', 'cat_microsoft': 'Microsoft·후원',
        'cat_financing': '할부 (완납 시에만)', 'cat_oem': 'OEM 추가',
        'tools_ota': 'OTA 후 다시 켜짐 확인', 'ota_menu': '시스템 업데이트', 'ota_menu_hint': '브랜드별 비활성화', 'ota_warn': '비활성화하면 다시 켤 때까지 소프트웨어/펌웨어 및 보안 업데이트가 중단됩니다.', 'ota_pick_brand': '브랜드 선택:', 'ota_detected': '이 기기에서 감지됨', 'ota_none': '이 브랜드의 업데이트 패키지가 설치되어 있지 않습니다.', 'ota_on': '활성', 'ota_off': '비활성', 'ota_action': '번호 = 비활성화/활성화, a = 모두 비활성화, e = 모두 활성화, 0/q = 뒤로:', 'ota_confirm': '업데이트 패키지 {n}개를 비활성화할까요? [y/N]:', 'ota_done_disabled': '비활성화됨: {pkg}', 'ota_done_enabled': '활성화됨: {pkg}', 'ota_failed': '실패: {pkg}', 'export_profile': '프로필 내보내기',
        'import_profile': '프로필 가져오기', 'view_log': '로그 보기',
        'export_report': '보고서 내보내기', 'undo_session': '최근 세션 되돌리기',
        'verify_backup': '백업 검증', 'export_unknown': '미확인 시스템 앱 내보내기',
        'permission_audit': '권한 점검', 'theme': '테마 / 색상',
        'run_wizard': '설정 마법사 실행', 'no_log': '(로그 없음)',
        'restore_all': '백업에서 모두 복원', 'restore_selected': '선택 패키지 복원',
        'restore_session': '세션 하나 복원', 'restore_point_menu': '복원 지점에서 복원',
        'select_category': '분류 선택: ', 'select_preset': '프리셋 선택: ',
        'select_theme': '테마 선택: ', 'keyword': '키워드: ',
        'number_prompt': '번호, q 취소: ',
        'search_hint': '번호 = 상세, only 1,3-5 = 일괄 끄기',
        'no_match': '키워드와 맞는 설치 패키지가 없습니다.',
        'skipping': '{pkg} 건너뜀 ({tag}).',
        'nothing_disable_sel': '선택 중 끌 수 있는 항목이 없습니다.',
        'blocked_msg': '이 패키지는 잠겨 있어 끄지 않습니다.',
        'unknown_msg': '미확인 패키지입니다. 목록에 있는 것만 끕니다.',
        'protected_msg': '보호 중 (기본 앱 또는 유지 목록).', 'enabled_pkg': '{pkg} 켜짐',
        'disabled_pkg': '{pkg} 꺼짐',
        'disable_enable_hint': 'd = 끄기, e = 켜기, Enter = 뒤로',
        'scan_detected': '감지됨: {device}', 'scan_reading': '설치된 패키지 목록 읽는 중...',
        'scan_title': '검사', 'scan_summary': '검사 요약', 'safe_found': 'SAFE 발견',
        'caution_found': 'CAUTION 발견', 'blocked_here': '여기서 잠김',
        'already_disabled_label': '이미 꺼짐', 'already_disabled': '이미 꺼짐, 건너뜀: {pkg}', 'by_category_head': '분류별:',
        'scan_saved': '전체 검사 저장됨:', 'none_found': '(없음)',
        'safe_heading': '* SAFE - 꺼도 됨 ({n})',
        'caution_heading': '* CAUTION - 기능 중단 ({n})',
        'blocked_heading': '* BLOCKED - 이 도구에서 잠금 ({n})',
        'scan_note': '이 목록 밖 패키지는 건드리지 않습니다.',
        'scan_showing': '전체 {n}개 중 {a}-{b}',
        'scan_page_hint': 'n/p 페이지, Enter/q 완료',
        'safe_only_note': '안전 목록만. 비시스템 앱은 데이터와 함께 삭제, 시스템 앱은 비활성화됩니다.',
        'caution_warn': '관련 기능이 중단됩니다. 예: 갤러리를 끄면 카메라 사진 미리보기가 안 됩니다.',
        'preset_light': '광고, 분석, 후원 선탑재 (SAFE)',
        'preset_balanced': '전체 SAFE 목록 (추천)',
        'preset_aggressive': 'SAFE + CAUTION, 할부/계정 제외',
        'preset_privacy': '광고, 분석, 텔레메트리, 추적',
        'preset_gaming': 'SAFE + 소셜/쇼핑, 게임 도구 유지',
        'aggressive_warn': 'Aggressive에는 CAUTION 앱 포함: 기능 중단.',
        'aggressive_note': '체크리스트와 DISABLE 입력은 그대로입니다.',
        'unknown_preset': '미확인 프리셋: {name}',
        'keep_current': '유지 목록으로 보호 중 ({n}):', 'keep_empty': '유지 목록 비어 있음.',
        'keep_add': '유지 목록에 앱 추가', 'keep_remove': '유지 목록에서 앱 제거',
        'keep_template': '템플릿 만들기 / 경로 보기', 'add_numbers': '추가 번호, q 취소: ',
        'remove_numbers': '제거 번호, q 취소: ', 'numbers_hint': '예: 1,3,5-7',
        'nothing_added': '추가 없음.', 'nothing_removed': '제거 없음.',
        'added_keep': '앱 {n}개 유지 목록에 추가됨.',
        'removed_keep': '앱 {n}개 유지 목록에서 제거됨.',
        'no_add_left': '추가할 목록 앱이 더 없습니다.',
        'restore_numbers': '복원 번호, q 취소: ', 'session_number': '세션 번호, q 취소: ',
        'point_number': '복원 지점 번호, q 취소: ', 'enable_them_q': '다시 켤까요? (y/n) ',
        'enable_these_q': '이 패키지 {n}개를 켤까요? (y/n) ',
        'backup_empty': '백업 비어 있음.',
        'backup_empty_disabled': '백업이 비어 있습니다. 현재 꺼진 목록 패키지 {n}개:',
        'backup_empty_ok': '백업이 비어 있고 꺼진 목록 패키지가 없습니다.',
        'outside_note': '이 도구 밖에서 꺼진 앱도 켜집니다.',
        'no_sessions': '기록된 세션이 없습니다.', 'no_points': '기록된 복원 지점이 없습니다.',
        'nothing_after_point': '그 지점 이후 꺼진 항목이 없습니다.',
        'disabled_after_point': '{name} 이후 꺼진 패키지 {n}개:',
        'nothing_restore': '복원 항목 없음.', 'restore_complete': '복원 완료 ({label}).',
        'restore_partial': '복원 {ok}/{total} ({label}). 여전히 꺼짐: {failed}',
        'restore_retry': '백업에 남음. Shizuku 확인 후 재시도.', 'wiz_step1': 'Shizuku 설정',
        'wiz_step2': '이 휴대폰 검사', 'wiz_step3': 'SAFE 목록 끄기',
        'wiz_step4': '준비되면 재부팅', 'wiz_active': 'Shizuku 이미 실행 중 ({uid}).',
        'wiz_not_active': 'Shizuku 아직 실행 안 됨.', 'wiz_run_setup_q': '지금 설정? (y/n) ',
        'wiz_still': 'Shizuku 여전히 실행 안 됨.',
        'wiz_still_note': '실행하고 Termux 허용 후 도구 -> e 실행.',
        'wiz_scan_q': '지금 검사? (y/n) ',
        'wiz_checklist_note': '먼저 체크리스트; 동의 없이 꺼지지 않습니다.',
        'wiz_open_safe_q': 'SAFE 열기? (y/n) ',
        'welcome_intro': '처음이신가요? 마법사가 Shizuku, 검사, SAFE 끄기, 재부팅을 안내합니다.',
        'welcome_hint': 'Enter = 마법사 시작, n = 바로 메뉴',
        'welcome_q': '마법사 시작? (Y/n) ', 'pause_return': '메뉴로 돌아가려면 Enter...',
        'pause_short': 'Enter 입력...', 'reboot_q': '휴대폰 재부팅? (y/N) ',
        'rebooting': '재부팅 중. 정상 부팅 대기.',
        'reboot_tip': '팁: 재부팅해 정상 부팅 확인.',
        'reboot_tip_note': '서두르지 마세요 - 다른 메뉴를 마친 뒤 준비되면 메뉴 R 사용.',
        'theme_classic': '클래식', 'theme_icecream': '아이스크림', 'theme_extra': '엑스트라',
        'theme_neon': '네온 / SCI-FI', 'theme_tokyo': '도쿄', 'theme_night': '밤',
        'theme_rgb': 'RGB', 'theme_page_hint': 'n/p 페이지, 0/q 뒤로',
        'theme_mono_note': 'mono = 일반 텍스트 (--no-color)',
        'theme_set': '테마 설정: {name}.',
        'theme_restart_note': '전체 mono는 스크립트 재시작.',
        'large_hint': '1/y 켜기, 2/n 끄기, 0/q 뒤로', 'large_enable': '켜기',
        'large_disable': '끄기', 'card_saved_label': '결과 카드 저장됨:',
        'data_cleared_mark': '(데이터 삭제됨)', 'total_disabled': '전체 꺼짐: {n}',
        'no_disabled': '(꺼진 패키지 없음)', 'report_exported': '보고서 내보냄.',
        'report_title': '보고서', 'report_lists': '목록',
        'report_disabled_head': '꺼진 패키지 ({n})', 'report_log_head': '최근 로그',
        'report_no_log': '(로그 없음)', 'unknown_title': '미확인 시스템 앱',
        'unknown_note': 'SAFE / CAUTION / BLOCKED 목록에 없는 시스템 패키지입니다. 분류를 위해 이 파일을 스크립트 제작자에게 보내세요.',
        'unknown_head': '미확인 ({n})', 'perm_title': '권한 점검',
        'perm_total': '민감 권한 보유 앱', 'perm_head': '앱 ({n})', 'perm_class': '등급',
        'perm_list': '권한', 'log_title': '로그', 'export_total': '합계',
        'perm_reading': '부여된 권한 읽는 중...',
        'perm_none': '민감 권한을 가진 목록 앱이 없거나,',
        'perm_none_note': '이 ROM이 dumpsys로 보여주지 않습니다.',
        'perm_saved': '점검 저장됨:', 'perm_disable_q': 'only 1,3-5, Enter 건너뛰기: ',
        'perm_hint': 'only + 번호 입력해 일괄 끄기', 'detail_package': '패키지',
        'detail_class': '등급', 'detail_state': '상태', 'detail_last': '최근 사용',
        'detail_protected': '보호됨', 'state_disabled': '꺼짐', 'state_enabled': '켜짐',
        'detail_sensitive': '민감',
        'health_ok': '런처, 키보드, 전화, SMS, 브라우저, 설정, SystemUI, Play Store, Play Services가 꺼져 있지 않습니다.',
        'health_broken': '중요 패키지가 꺼져 있습니다:',
        'health_restore_q': '지금 복원할까요? (y/n) ',
        'health_restored': '중요 패키지 복원됨.',
        'health_partial': '복원 {ok}/{total}; 나머지는 꺼진 상태입니다.',
        'preflight_device': '기기: {device}',
        'battery_low': '배터리 부족: {n}%. 재부팅 전 충전하세요.',
        'battery_ok': '배터리: {n}%', 'free_space': '여유 공간: {free}',
        'defaults_protected': '보호된 기본 앱: {n}',
        'rish_missing': 'Termux PATH에 rish 없음.',
        'rish_missing_note': '먼저 메뉴 1 (Shizuku 설정) 실행.',
        'testing_shizuku': 'Shizuku 테스트: rish -c id',
        'shizuku_not_running': 'Shizuku 미실행 또는 Termux 미허용.',
        'shizuku_start_note': 'Shizuku 열고 무선 디버깅으로 시작, Termux 허용.',
        'coloros_note': "ColorOS: 끄기 실패 시 개발자 옵션에서 'Disable permission monitoring' 켜기.",
        'samsung_note': 'Samsung: 디블로트 중 Auto Blocker 끄기.',
        'shizuku_active': 'Shizuku 실행 중 ({uid}).', 'root_active': 'Root 실행 중.', 'root_unavailable': 'Root(su)를 사용할 수 없거나 권한이 거부되었습니다.', 'root_unavailable_note1': 'Magisk/KernelSU/APatch에서 Termux에 root 권한을 허용하거나,', 'root_unavailable_note2': '--root 없이 실행해 Shizuku를 사용하세요.',
        'setup_step1': '1. 개발자 옵션과 무선 디버깅 켜기.',
        'setup_step2': '2. Shizuku 열고 무선 디버깅으로 시작 (페어링).',
        'setup_samsung': "Samsung: 'Allow apps from unverified developers'는 개발자 옵션에 있습니다. 명령이 막히면 Auto Blocker 끄기.",
        'setup_install': 'rish를 Termux에 자동 설치.',
        'setup_install_note': '인터넷 필요. 설치된 Shizuku 앱에서 rish를 가져옵니다 - y만 답하세요.',
        'setup_hint': 'y = 지금 설치, n = 메뉴로', 'setup_install_q': '지금 rish 설치? (y/n) ',
        'setup_skipped': '건너뜀. 준비되면 메뉴 1 다시 실행.',
        'setup_wait': 'rish 설치 중, 기다리세요...',
        'setup_failed': '자동 설치가 끝나지 않았습니다. 확인:',
        'setup_check_net': '- 인터넷 켜짐 (Wi-Fi/모바일 데이터).',
        'setup_check_app': '- Shizuku 앱 설치됨.',
        'setup_check_started': '- Shizuku가 무선 디버깅으로 시작됨.',
        'setup_allow': 'Shizuku 프롬프트가 뜨면 Termux 허용.',
        'setup_done': 'rish 설치됨, Shizuku 실행 중 ({uid}).',
        'setup_next': '다음: 메뉴 2 검사, 메뉴 3 SAFE 끄기.',
        'setup_not_active': 'rish 설치됨, Shizuku는 아직 실행 안 됨.',
        'setup_retry_note': 'Shizuku 시작, Termux 허용, 메뉴 2 검사.',
        'ota_empty': '백업 비어 있음. 확인 항목 없음.',
        'ota_ok': '백업 패키지가 모두 여전히 꺼져 있습니다.',
        'ota_back': '패키지 {n}개가 다시 켜짐, 아마 업데이트 때문:',
        'ota_disable_q': '다시 끌까요? (y/n) ',
        'profile_empty': '백업이 비어 있습니다. 먼저 무언가 끄세요.',
        'profile_exported': '프로필 내보냄: 패키지 {n}개',
        'copy_failed': '(/sdcard/Debloater/로 복사 실패)',
        'profile_missing': '/sdcard/Debloater/나 홈에 프로필 없음.',
        'profile_expected': '예상:',
        'profile_info': '프로필: 패키지 {n}개, 여기 목록 {listed}개.',
        'profile_skipping': '잠김/미확인 패키지 {n}개 건너뜀:',
        'unknown_exported': '미확인 시스템 앱 {n}개 내보냄.',
        'unknown_more': '... 파일에 {n}개 더 있음.',
        'undo_last': '마지막 세션: {name} (패키지 {n}개)',
        'undo_q': '복원할까요? (y/n) ',
        'verify_info': '백업: {backup} | 목록 꺼짐: {disabled}',
        'verify_missing': '백업에 있으나 안 꺼짐 ({n}):',
        'verify_extra': '꺼졌으나 백업에 없음 ({n}):', 'verify_ok': '백업이 기기와 일치함.',
        'verify_repair_q': '맞게 백업을 고칠까요? (y/n) ',
        'verify_repaired': '백업 수정됨: 항목 {n}개.',
        'setup_incomplete': '기기 설정이 안 끝난 듯합니다. 지금 끄면 잠길 수 있습니다.',
        'setup_incomplete_q': '그래도 계속? (y/n) ',
        'setup_unknown': '기기 설정 완료를 확인 못함; 조심히 계속합니다.',
        'health_unknown': '꺼진 패키지를 읽지 못해 상태를 모릅니다. Shizuku 확인.',
        'verify_unknown': '꺼진 패키지를 읽지 못했습니다. 백업 변경 없음.',
        'restore_skipped': '유효하지 않거나 잠겼거나 안 꺼진 패키지 {n}개 건너뜀.',
        'restore_all_q': '이 패키지 {n}개를 복원할까요? (y/n) ',
        'enable_failed': '{pkg} 켜기 실패; 백업에 남습니다.',
        'disable_failed_pkg': '{pkg} 끄기 실패.',
        'profile_too_big': '프로필 파일이 너무 크거나 줄이 많음; 가져오지 않음.',
        'unknown_brand_note': '미확인 브랜드: Google 및 제휴 선탑재만 표시.',
        'write_failed': '{path} 쓰기 실패.', 'accessibility_in_use': '사용 중인 접근성 서비스',
        'theme_kawaii': '카와이', 'theme_anime': '애니메이션',
        'theme_nature': '자연', 'theme_seasons': '계절',
        'appearance': '귀여운 꾸미기', 'appearance_hint': '마스코트, 배너, 진행 바, 집중, 밀도, 프레임', 'live_preview': '미리보기',
        'mascot': '마스코트', 'mascot_hint': '마스코트 스타일 선택 또는 끄기',
        'mascot_off': '끄기', 'mascot_cat': '고양이',
        'mascot_bunny': '토끼', 'mascot_robot': '로봇',
        'mascot_owl': '부엉이', 'mascot_wolf': '늑대',
        'mascot_dragon': '용', 'mascot_panda': '판다',
        'mascot_ghost': '유령', 'mascot_skull': '해골',
        'mascot_penguin': '펭귄', 'mascot_alien': '외계인',
        'mascot_ninja': '닌자', 'mascot_bug': '버그',
        'mascot_hacker': '해커', 'mascot_terminal': '터미널',
        'mascot_fox': '여우', 'mascot_frog': '개구리',
        'mascot_bear': '곰', 'mascot_octopus': '문어',
        'mascot_rocket': '로켓',
        'mascot_set': '마스코트: {name}.', 'mascot_happy_line': '준비됐어요!',
        'mascot_sleepy_line': 'Shizuku를 켜서 깨워 주세요...', 'mascot_caution_line': '조심하세요, 기능이 멈춰요!',
        'mascot_done_line': '야호, 다 됐어요!', 'banner_style': '배너 스타일',
        'banner_hint': '제목 모양 선택', 'banner_rounded': '둥근형',
        'banner_block': '블록형', 'banner_minimal': '미니멀',
        'banner_cute': '귀여운형', 'banner_set': '배너 스타일: {name}.',
        'progress_style': '진행 바', 'progress_hint': '진행 바 스타일 선택',
        'progress_block': '블록', 'progress_heart': '하트',
        'progress_star': '별', 'progress_arrow': '화살표',
        'progress_wave': '물결', 'progress_set': '진행 바: {name}.',
        'auto_theme': '시간별 자동 테마', 'auto_theme_hint': '아침 파스텔, 밤 네온',
        'auto_theme_note': '자동 테마는 시작할 때 적용돼요. 테마를 직접 고르면 꺼져요.', 'auto_theme_set': '자동 테마 {state}.',
        'greet_morning': '좋은 아침이에요!', 'greet_afternoon': '좋은 오후예요!',
        'greet_evening': '좋은 저녁이에요!', 'greet_night': '좋은 밤이에요!', 'delete_folder': 'Debloater 폴더 삭제', 'delete_folder_warn': '/sdcard/Debloater를 영구 APK 백업까지 포함해 삭제합니다. 되돌릴 수 없습니다.', 'delete_folder_done': 'Debloater 폴더가 삭제되었습니다.', 'delete_folder_none': 'Debloater 폴더를 찾을 수 없습니다.', 'delete_folder_keep': '제외: {path} (삭제되지 않음)', 'delete_folder_confirm': 'Enter = 삭제, q = 취소: ',
        'status_invalid': '유효하지 않음',
        'status_blocked': '차단됨',
        'status_do_not_disable': '(끄지 마세요)',
        'status_skip': '건너뜀',
        'status_already_disabled': '이미 꺼짐',
        'status_not_user_app': '(사용자 앱 아님)',
        'perm_done_backup': '(영구 삭제, 백업: {path})',
        'input_closed': '입력이 닫혔습니다. 안녕히 가세요.',
        'changelog_page_prompt': 'Enter = 다음, q = 완료: ',
        'added_keep_list': '유지 목록에 추가됨: {pkg}',
        'output_label': '출력: {out}',
        'backup_label': '백업: {name}',
        'session_label': '세션: {name}',
        'unknown_option': '알 수 없는 옵션: {opt}',
        'unknown_theme': '알 수 없는 테마: {name}',
        'usage_value': '사용법: {cmd} 값',
        'usage_modifier': '사용법: 수정자에는 명령이 필요하며, 메뉴는 옵션 없이 실행하세요',
        'usage_lang': '사용법: --lang en|id|ko|ja|zh',
        'help_by': 'Android Debloater v{version} 제작: GsmXteaM',
        'help_usage': '사용법: python Android-Debloater_v{version}.py [옵션] [--yes]',
        'help_none': '  (옵션 없음)     대화형 메뉴',
        'help_root': '  --root          Root(su) 백엔드 강제',
        'help_shizuku': '  --shizuku       Shizuku(rish) 백엔드 강제',
        'help_auto': '  --auto          Root 자동 감지 후 Shizuku (기본값)',
        'help_scan': '  --scan          설치된 블로트웨어 검사',
        'help_dry_run': '  --dry-run       SAFE 대상 미리보기, 변경 없음',
        'help_safe': '  --safe          SAFE 목록: 비시스템 앱+데이터 제거(UNINSTALL 입력), 시스템 앱 끄기(DISABLE 입력)',
        'help_caution': '  --caution       CAUTION 목록: 비시스템 앱+데이터 제거(UNINSTALL 입력), 시스템 앱 끄기(DISABLE 입력)',
        'help_restore': '  --restore       복원 메뉴',
        'help_search': '  --search 단어   패키지 하나 검색',
        'help_health': '  --health        상태 점검',
        'help_undo': '  --undo-last     최근 끄기 세션 복원',
        'help_verify': '  --verify-backup 백업과 꺼진 패키지 대조',
        'help_preset': '  --preset 이름   light|balanced|aggressive|privacy|gaming',
        'help_export_unknown': '  --export-unknown 미확인 시스템 앱을 파일로 내보내기',
        'help_audit': '  --audit-permissions 목록 앱의 민감 권한 나열',
        'help_reboot': '  --reboot        Shizuku로 기기 재부팅',
        'help_theme': '  --theme 이름    ',
        'help_lang': '  --lang 코드     en|id|ko|ja|zh (저장됨)',
        'help_large': '  --large-text    큰 글자 모드 (저장됨)',
        'help_card': '  --result-card   결과 카드 저장/공유',
        'help_no_color': '  --no-color      색상 없는 일반 텍스트',
        'help_no_anim': '  --no-anim       애니메이션 없음(DEBLOAT_NO_ANIM=1도 가능)',
        'help_anim': '  --anim          이번 실행만 애니메이션 켜기',
        'help_yes': '  --yes           체크리스트와 확인 건너뛰기(전체 목록 실행, 제거 포함)',
        'help_clear': '  --clear-data    앱 데이터도 삭제(복원 불가)',
        'badge_head': '배지', 'badge_first': '첫 정리',
        'badge_10': '앱 10개 끔', 'badge_50': '앱 50개 끔',
        'badge_100': '앱 100개 끔', 'badge_250': '앱 250개 끔',
        'badge_privacy': '개인정보 영웅', 'badge_gaming': '게임 준비 완료',
        'badge_light': '가벼운 정리', 'badge_balanced': '균형 정리',
        'badge_aggressive': '깊은 정리',
        'home': '홈', 'focus_mode': '집중 모드', 'focus_hint': '대시보드와 마스코트를 숨기고 메뉴는 그대로', 'focus_set': '집중 모드 {state}.',
        'density': 'UI 밀도', 'density_compact': '촘촘', 'density_normal': '보통', 'density_comfy': '넓게', 'density_hint': '메뉴 줄 간격', 'density_set': 'UI 밀도: {name}.',
        'frame_style': '화면 테두리', 'frame_rounded': '둥근', 'frame_double': '이중', 'frame_minimal': '미니멀', 'frame_none': '없음', 'frame_hint': '카드와 상자 테두리', 'frame_set': '화면 테두리: {name}.',
        'last_opened': '최근 열람', 'storage': '저장공간', 'unknown_value': '미확인',
        "query_failed": "패키지 목록을 읽지 못했습니다. Shizuku를 확인하고 다시 시도하세요. 변경된 것은 없습니다.",
        "record_write_failed": "경고: {pkg}는 변경됐지만 복원 기록을 저장하지 못했습니다.",
        "restore_point_failed": "복원 지점을 만들지 못해 아무것도 변경하지 않았습니다.",
        "session_write_failed": "경고: 세션 기록을 저장하지 못했습니다.",
        "undo_none_latest": "마지막 세션에는 복원할 것이 없습니다(삭제됐거나 실패). 이전 세션은 사용하지 않았습니다.",
        "clear_failed_pkg": "{pkg} 데이터를 지우지 못했습니다.",
        "config_write_failed": "지금은 적용됐지만 설정을 저장하지 못했습니다.",
        "reboot_failed": "재부팅 명령이 실패했습니다. Shizuku를 확인하고 다시 시도하세요.",
        "detail_version": "버전", "detail_version_code": "버전 코드",
        "detail_installer": "설치 앱", "detail_first_installed": "최초 설치",
        "detail_last_updated": "마지막 업데이트", "detail_apk_path": "APK 경로",
        "action_disable_protected": "끄기만 (보호됨)"
    },
    "ja": {
        "perm_single": "1件だけ完全削除", "perm_single_hint": "リストから選択",
        "perm_pick": "完全削除するパッケージ番号を入力：",
        "rb_title": "再起動メニュー", "rb_soft": "ソフト再起動", "rb_soft_hint": "UIのみ再起動",
        "rb_normal": "デバイス再起動", "rb_normal_hint": "通常再起動",
        "rb_recovery": "リカバリ再起動", "rb_recovery_hint": "リカバリモード",
        "rb_bootloader": "ブートローダー再起動", "rb_bootloader_hint": "ブートローダーモード",
        "rb_download": "ダウンロードモード再起動", "rb_download_hint": "Samsung Odinモード",
        "rb_fastboot": "Fastboot再起動", "rb_fastboot_hint": "fastbootdモード",
        "perm_menu": "完全削除", "perm_menu_hint": "ルートモード",
        "perm_title_del": "ブロートウェアを完全削除（ルートモード）",
        "perm_root_only": "この機能はルートモード専用です。",
        "perm_shizuku_note": "Shizukuモードでは通常の無効化/アンインストールメニューを使ってください。復元メニューで戻せます。",
        "perm_warn": "警告：完全削除はシステムAPKファイルを削除します。",
        "perm_note1": "- 復元メニューでは戻せません。",
        "perm_note2": "- APKは先に /sdcard/Debloater/permanent-backup/ にバックアップされます。",
        "perm_note3": "- システムファイル削除後はOTA更新が失敗する場合があります。",
        "perm_note4": "- 完了後は再起動を推奨します。",
        "perm_safe": "SAFEリストを完全削除", "perm_recommended": "推奨",
        "perm_caution": "CAUTIONリストを完全削除", "perm_features": "機能が止まる場合あり",
        "perm_reinstall": "バックアップから再インストール", "perm_restore_hint": "APKを復元",
        "perm_none_del": "このリストのインストール済みパッケージはありません。",
        "perm_count": "{n}件のパッケージを完全削除します",
        "perm_more": "... 他 {n}件",
        "perm_confirm": "続けるには DELETE PERMANENT と入力：",
        "perm_confirm_word": "DELETE PERMANENT",
        "perm_done": "完了：{done}/{total}件を完全削除しました。",
        "perm_backup_at": "APKバックアップ：/sdcard/Debloater/permanent-backup/",
        "perm_path_missing": "（パスが見つかりません）",
        "perm_failed_ro": "（失敗、パーティションが読み取り専用の可能性）",
        "perm_backup_failed": "（バックアップ失敗、削除を中止）",
        "perm_files_remain": "（APKファイルが残っているため完全削除として記録しません）",
        "reinstall_title": "バックアップから再インストール",
        "reinstall_section": "完全バックアップからアプリを再インストール",
        "reinstall_empty": "バックアップフォルダが空か見つかりません。",
        "reinstall_all": "すべて再インストール", "reinstall_pkgs": "{n}件",
        "reinstall_user": "通常アプリとして", "reinstall_easy": "最も簡単",
        "reinstall_system": "システムアプリとして", "reinstall_reboot": "再起動が必要",
        "reinstall_done": "完了：{done}/{total}件を再インストールしました。",
        "reinstall_reboot_note": "システムアプリが認識されるよう再起動してください。",
        "reinstall_failed": "（失敗）",
        'enable_one_q': '{pkg} を再度有効にしますか? (y/n) ',
        'keep_exists': 'キープリストは既にあります: {path}',
        'keep_created': 'キープリストのテンプレートを作成しました: {path}',
        'keep_edit_hint': 'Termuxで1行に1パッケージで編集してください。',
        'keep_sd_hint': 'debloat-keep.txtを/sdcard/Debloater/に置くこともできます。',
        'exclude_repeat_q': '{pkg} を{n}回除外しました。キープリストに追加しますか? (y/n) ',
        "action_uninstall": "アンインストール + データ削除", "action_disable": "無効化のみ",
        "will_uninstall_label": "アンインストール予定", "will_disable_only": "無効化予定",
        "uninstalled_label": "削除済み", "uninstall_warn": "アンインストールするとアプリと全データが消えます。復元では戻せないので、必要ならストアから再インストールしてください。",
        "uninstall_note": "非システムアプリ (SAFE/CAUTION) はShizukuで静かにデータごと削除され、インストーラーのポップアップは出ません。システムアプリは無効化のみです。",
        "type_uninstall": "続けるには UNINSTALL と入力: ",
        "uninstall_caution_warn": "CAUTIONの削除はアカウント、データ、進行状況も消します。復元できないのでストアから再インストールして再ログインしてください。", "uninstall_fallback_q": "削除に失敗しました。代わりに無効化しますか? [y/N]: ", "reversible_disable_only": "無効化のみ可、削除は最終", "uninstalled_pkg": "{pkg} を削除しました (アプリ + データ削除)。",
        "uninstall_failed_pkg": "{pkg} を削除できませんでした。",
        "uninstalled_record": "削除記録",
        "restore_uninstalled_note": "削除済みアプリ {n} 件はここでは復元できません。必要ならストアから再インストールしてください。",
        "scan_uninstallable": "削除可能 (非システム)",
        "detail_action": "操作", "detail_user_app": "ユーザーアプリ (非システム)",
        "detail_system_app": "システムアプリ",
        "search_action_hint": "d = 無効化, u = 削除 + データ削除, e = 有効化, Enter = 戻る",
        "dry_run_split": "ドライランのみ。{u} 件削除 + データ削除、{d} 件無効化予定です。",
        "report_uninstalled_head": "削除済みアプリ ({n})",
        "card_uninstalled": "削除 + データ削除",
        "card_uninstalled_total": "削除合計 (記録)",
        "will_act": "{n} 件のパッケージを処理予定",
        "dash_caution": "注意", 'dashboard': '概要', 'device': '端末', 'disabled': '無効化済', 'by_word': '作者',
        'multi_brand': '全メーカー対応', 'unknown_device': '不明(全メーカー)',
        'tagline': '安全 . 復元可 . 起動安全', 'tagline_mid': '安全 . 復元可',
        'tagline_short': '安全', 'packages': '件', 'keep_list': '保持リスト',
        'battery': '電池', 'free': '空き', 'lists': '一覧', 'safe': '安全', 'caution': '注意',
        'blocked': 'ロック', 'active': '動作中', 'not_running': '未起動',
        'start_shizuku': 'Shizuku起動', 'not_set_up': '未設定', 'run_menu1': 'メニュー1へ',
        'debloat': 'DEBLOAT', 'manage': '管理', 'system': 'システム', 'scan': 'スキャン',
        'scan_hint': 'まず確認', 'disable_safe': 'SAFE無効化', 'recommended': 'おすすめ',
        'disable_caution': 'CAUTION無効化', 'features_stop': '機能停止',
        'presets': 'プリセット', 'by_category': 'カテゴリ別無効化', 'by_category_short': 'カテゴリ別', 'search': 'パッケージ検索',
        'one_by_one': '1つずつ', 'restore': '復元 / 取消', 'all_selected': '全て/選択分',
        'list_disabled': '無効化一覧', 'view_current': '現在確認',
        'tools': 'ツール&プロファイル', 'tools_short': 'ツール', 'setup_shizuku': 'Shizuku設定',
        'install_rish': 'rish導入', 'reboot': '端末再起動', 'reboot_short': '再起動', 'when_ready': '準備できたら',
        'exit': '終了', 'menu_hint': '番号入力、P=プリセット、R=再起動、0=終了',
        'menu_hint_short': '番号入力、0=終了', 'select_option': '選択:',
        'invalid': '無効な選択です。', 'cancelled': '中止しました。',
        'back_hint': '0/q = 戻る', 'preview': '確認 - {n}件', 'selected': '選択中',
        'page': 'ページ', 'last_used': '最終使用',
        'check_hint': '番号で切替 例1,3,5-7 | all/none | only 2,5=その分{pages} | Enter=次へ | q=中止',
        'check_hint_short': '番号で切替、all=全て、Enter=次へ、q=中止',
        'pages_hint': ' | n/pページ', 'tick_prompt': '番号選択、Enterで次へ: ',
        'tick_prompt_short': '選択/Enter: ',
        'nothing_selected': '未選択-番号かall入力、q=中止。',
        'no_valid': '有効な番号がありません。',
        'type_numbers': '番号入力、Enter=次へ、q=中止。',
        'will_disable': '{n}件を無効化します', 'dep_warnings': '依存関係の警告({n}):',
        'protected_skipped': '保護され除外({n}):',
        'warning_counts': '(警告{w}件、保護/除外{s}件)', 'confirm': '確認', 'result': '結果',
        'will_disable_label': '無効化', 'of_which': '内訳', 'all_safe': '全てSAFE',
        'clear_data': 'データ消去', 'clear_yes': 'はい-復元不可', 'no': 'いいえ',
        'restore_point': '復元ポイント', 'restore_point_val': '無効化前に作成',
        'reversible': '復元可', 'reversible_val': 'はい、復元メニューから',
        'disabled_label': '無効化済', 'failed': '失敗', 'data_cleared': 'データ消去済',
        'health': '状態確認', 'health_warn': '上の警告を確認',
        'backup_entries': 'バックアップ件数', 'package_s': '件',
        'features_warn': '関連機能が停止します。', 'type_disable': '続行はDISABLEと入力: ',
        'disable_q': '{n}件を無効化? (y/n) ', 'nothing_left': '除外後、無効化対象なし。',
        'no_installed': 'この一覧の導入済みパッケージなし、',
        'or_protected': '    または全て保護/保持リスト中。',
        'clear_warn': 'データ消去で空きが増えますが、復元できません。',
        'clear_detail': 'アカウント、設定、キャッシュ、DLデータが消えます。',
        'clear_caution': 'CAUTIONには大容量データのゲーム/SNS/通販アプリ含む場合あり。',
        'keep_data_hint': 'Enter=データ保持(おすすめ)',
        'clear_q': 'アプリデータも消去? (y/N) ', 'dry_run': '試行のみ。{n}件が無効化対象。',
        'language': '言語 / Language', 'large_text': '大きい文字',
        'animations': 'アニメーション', 'anim_set': 'アニメーション{state}。',
        'anim_hint': '1/y=オン、2/n=オフ、0/q=戻る', 'result_card': '結果カード', 'on': 'オン',
        'off': 'オフ', 'lang_set': '言語を日本語に設定しました。',
        'large_set': '大きい文字{state}。', 'card_saved': '結果カード保存: {path}',
        'card_failed': '/sdcard/Debloater/へ保存できません。', 'card_title': '結果カード',
        'card_by': '作者 GsmXteaM', 'card_device': '端末', 'card_date': '日付',
        'card_batch': '処理済み', 'card_total': '現在の無効化数', 'card_free': '空き容量',
        'card_safe': 'SAFE', 'card_caution': 'CAUTION',
        'card_reversible': '復元可、root不要-いつでも有効化可。', 'card_batch_head': '今回分',
        'card_total_head': '合計', 'card_category_head': 'カテゴリ別',
        'card_top_batch': '今回の上位アプリ', 'card_top_now': '無効化中の上位',
        'card_source': '取得元', 'card_protected': '保護中の既定アプリ', 'card_more': '+{n}件',
        'card_none': 'まだ無効化なし。', 'card_split': '{safe} SAFE | {caution} CAUTION',
        'wizard': '設定ガイド',
        'wizard_intro': '4手順: Shizuku、スキャン、SAFE無効化、再起動。',
        'wizard_q_hint': 'qでいつでも中止',
        'wizard_stopped': 'ガイド中止。再開はツール -> e。',
        'wizard_done': 'ガイド完了。全メニュー利用可。', 'step': '手順',
        'reason_feature': '機能が停止します', 'reason_extra': '任意のOEM/Google追加機能',
        'back': '戻る', 'installed': '導入済', 'sessions': '回分', 'points': '件',
        'current': '現在', 'protected': '保護中', 'never_used': '未使用', 'today': '今日',
        'yesterday': '昨日', 'days_ago': '{d}日前', 'default_app': '既定アプリ',
        'last_app': '最後の{group}アプリ', 'tools_hint': 'OTA/ログ/出力',
        'presets_hint': '軽量..ゲーム', 'category_hint': '広告、Google...',
        'cat_ads': '広告&解析', 'cat_google': 'Google追加機能',
        'cat_social': 'SNS&提携プリインストール', 'cat_microsoft': 'Microsoft&提供元',
        'cat_financing': '分割払い(完済のみ)', 'cat_oem': 'OEM追加機能',
        'tools_ota': 'OTA後の再有効化確認', 'ota_menu': 'システム更新', 'ota_menu_hint': 'ブランド別に無効化', 'ota_warn': '無効化すると、再度有効化するまでソフトウェア/ファームウェアとセキュリティ更新が止まります。', 'ota_pick_brand': 'ブランドを選択:', 'ota_detected': 'このデバイスで検出', 'ota_none': 'このブランドの更新パッケージはインストールされていません。', 'ota_on': '有効', 'ota_off': '無効', 'ota_action': '番号 = 無効化/有効化、a = すべて無効化、e = すべて有効化、0/q = 戻る:', 'ota_confirm': '更新パッケージ{n}件を無効化しますか? [y/N]:', 'ota_done_disabled': '無効化しました: {pkg}', 'ota_done_enabled': '有効化しました: {pkg}', 'ota_failed': '失敗: {pkg}', 'export_profile': 'プロファイル出力',
        'import_profile': 'プロファイル取込', 'view_log': 'ログ表示',
        'export_report': 'レポート出力', 'undo_session': '前回分を取消',
        'verify_backup': 'バックアップ確認', 'export_unknown': '不明システムアプリ出力',
        'permission_audit': '権限監査', 'theme': 'テーマ/色', 'run_wizard': '設定ガイド実行',
        'no_log': '(ログなし)', 'restore_all': 'バックアップ全復元',
        'restore_selected': '選択分を復元', 'restore_session': '1回分を復元',
        'restore_point_menu': '復元ポイントから復元', 'select_category': 'カテゴリ選択: ',
        'select_preset': 'プリセット選択: ', 'select_theme': 'テーマ選択: ',
        'keyword': 'キーワード: ', 'number_prompt': '番号、q=中止: ',
        'search_hint': '番号=詳細、only 1,3-5=一括無効化',
        'no_match': '一致する導入済みパッケージなし。', 'skipping': '除外 {pkg} ({tag})。',
        'nothing_disable_sel': '選択分に無効化可能なものなし。',
        'blocked_msg': 'ロック中パッケージ。無効化しません。',
        'unknown_msg': '不明パッケージ。一覧内のみ無効化。',
        'protected_msg': '保護中(既定アプリ/保持リスト)。', 'enabled_pkg': '有効化 {pkg}',
        'disabled_pkg': '無効化 {pkg}',
        'disable_enable_hint': 'd=無効化、e=有効化、Enter=戻る',
        'scan_detected': '検出: {device}', 'scan_reading': '導入済み一覧を読込中...',
        'scan_title': 'スキャン', 'scan_summary': 'スキャン概要', 'safe_found': 'SAFE検出',
        'caution_found': 'CAUTION検出', 'blocked_here': 'ここでロック',
        'already_disabled_label': '無効化済', 'already_disabled': '無効化済のため除外: {pkg}', 'by_category_head': 'カテゴリ別:',
        'scan_saved': 'スキャン結果を保存:', 'none_found': '(なし)',
        'safe_heading': '* SAFE - 無効化可 ({n})',
        'caution_heading': '* CAUTION - 機能停止 ({n})',
        'blocked_heading': '* BLOCKED - ロック中 ({n})',
        'scan_note': '一覧外のパッケージは触りません。',
        'scan_showing': '全{n}件中 {a}-{b}',
        'scan_page_hint': 'n/p=ページ、Enter/q=完了',
        'safe_only_note': '安全な一覧のみ。非システムアプリはデータごと削除、システムアプリは無効化されます。',
        'caution_warn': '関連機能が停止します。例: ギャラリー無効化でカメラ写真プレビュー不可。',
        'preset_light': '広告、解析&提供元プリインストール(SAFE)',
        'preset_balanced': 'SAFE全件(おすすめ)',
        'preset_aggressive': 'SAFE+CAUTION、分割払い/アカウント除外',
        'preset_privacy': '広告、解析、送信情報、追跡',
        'preset_gaming': 'SAFE+SNS/通販、ゲーム機能保持',
        'aggressive_warn': '積極的にはCAUTION含む: 機能停止。',
        'aggressive_note': 'チェックリストとDISABLE入力は必須。',
        'unknown_preset': '不明なプリセット: {name}',
        'keep_current': '保持リストで保護中({n}):', 'keep_empty': '保持リストは空です。',
        'keep_add': '保持リストへ追加', 'keep_remove': '保持リストから削除',
        'keep_template': 'テンプレート作成/パス表示', 'add_numbers': '追加番号、q=中止: ',
        'remove_numbers': '削除番号、q=中止: ', 'numbers_hint': '例 1,3,5-7',
        'nothing_added': '追加なし。', 'nothing_removed': '削除なし。',
        'added_keep': '{n}件を保持リストへ追加。',
        'removed_keep': '{n}件を保持リストから削除。',
        'no_add_left': '追加可能な一覧内アプリなし。', 'restore_numbers': '復元番号、q=中止: ',
        'session_number': '回番号、q=中止: ', 'point_number': '復元ポイント番号、q=中止: ',
        'enable_them_q': '再度有効化? (y/n) ', 'enable_these_q': 'この{n}件を有効化? (y/n) ',
        'backup_empty': 'バックアップ空。',
        'backup_empty_disabled': 'バックアップ空。現在{n}件が無効化中:',
        'backup_empty_ok': 'バックアップ空、無効化中のものなし。',
        'outside_note': '本ツール外で無効化したものも有効化。',
        'no_sessions': '記録された回分なし。', 'no_points': '復元ポイント記録なし。',
        'nothing_after_point': 'その時点以降の無効化なし。',
        'disabled_after_point': '{name}以降に{n}件無効化:',
        'nothing_restore': '復元対象なし。', 'restore_complete': '復元完了({label})。',
        'restore_partial': '復元{ok}/{total}({label})。無効化中: {failed}',
        'restore_retry': 'バックアップに残ります。Shizuku確認し再試行。',
        'wiz_step1': 'Shizuku設定', 'wiz_step2': 'この端末をスキャン',
        'wiz_step3': 'SAFE一覧を無効化', 'wiz_step4': '準備できたら再起動',
        'wiz_active': 'Shizuku動作中({uid})。', 'wiz_not_active': 'Shizuku未動作。',
        'wiz_run_setup_q': '今すぐ設定? (y/n) ', 'wiz_still': 'Shizukuがまだ未動作。',
        'wiz_still_note': '起動しTermux許可後、ツール -> e。',
        'wiz_scan_q': 'スキャン? (y/n) ',
        'wiz_checklist_note': 'まず確認。勝手に無効化しません。',
        'wiz_open_safe_q': 'SAFEを開く? (y/n) ',
        'welcome_intro': '初回ですか? Shizuku、スキャン、SAFE無効化、再起動を案内します。',
        'welcome_hint': 'Enter=ガイド開始、n=メニューへ', 'welcome_q': 'ガイド開始? (Y/n) ',
        'pause_return': 'Enterでメニューへ戻る...', 'pause_short': 'Enterを押す...',
        'reboot_q': '今すぐ再起動? (y/N) ', 'rebooting': '再起動中。正常起動を待つ。',
        'reboot_tip': 'ヒント: 一度再起動し正常起動を確認。',
        'reboot_tip_note': '急がず他を終え、準備できたらメニューR。', 'theme_classic': '定番',
        'theme_icecream': 'アイス', 'theme_extra': '追加', 'theme_neon': 'NEON / SCI-FI',
        'theme_tokyo': '東京', 'theme_night': '夜', 'theme_rgb': 'RGB',
        'theme_page_hint': 'n/p=ページ、0/q=戻る',
        'theme_mono_note': 'mono=通常文字、--no-color同様',
        'theme_set': 'テーマを{name}に設定。',
        'theme_restart_note': 'mono完全適用には再起動。',
        'large_hint': '1/y=オン、2/n=オフ、0/q=戻る', 'large_enable': '有効',
        'large_disable': '無効', 'card_saved_label': '結果カード保存:',
        'data_cleared_mark': '(データ消去済)', 'total_disabled': '無効化合計: {n}',
        'no_disabled': '(無効化なし)', 'report_exported': 'レポート出力済。',
        'report_title': 'レポート', 'report_lists': '一覧',
        'report_disabled_head': '無効化パッケージ({n})', 'report_log_head': '最近のログ',
        'report_no_log': '(ログなし)', 'unknown_title': '不明システムアプリ',
        'unknown_note': 'SAFE/CAUTION/BLOCKED一覧外のシステムパッケージ。分類のため作者へ送ってください。',
        'unknown_head': '不明({n})', 'perm_title': '権限監査',
        'perm_total': '機密権限を持つアプリ', 'perm_head': 'アプリ({n})', 'perm_class': '分類',
        'perm_list': '権限', 'log_title': 'ログ', 'export_total': '合計',
        'perm_reading': '許可済み権限を読込中...',
        'perm_none': '機密権限を持つ一覧内アプリなし、',
        'perm_none_note': 'またはこのROMではdumpsysで取得不可。', 'perm_saved': '監査保存:',
        'perm_disable_q': 'only 1,3-5、Enter=飛ばす: ', 'perm_hint': 'only+番号で一括無効化',
        'detail_package': 'パッケージ', 'detail_class': '分類', 'detail_state': '状態',
        'detail_last': '最終使用', 'detail_protected': '保護中', 'state_disabled': '無効',
        'state_enabled': '有効', 'detail_sensitive': '機密',
        'health_ok': 'ホーム、キーボード、電話、SMS、ブラウザ、設定、SystemUI、Playストア/サービスは無効化されていません。',
        'health_broken': '重要パッケージが無効化中:', 'health_restore_q': '今すぐ復元? (y/n) ',
        'health_restored': '重要パッケージ復元済。',
        'health_partial': '復元{ok}/{total}。残りは無効のまま。',
        'preflight_device': '端末: {device}',
        'battery_low': '電池残量低下: {n}%。再起動前に充電を。', 'battery_ok': '電池: {n}%',
        'free_space': '空き容量: {free}', 'defaults_protected': '保護中の既定アプリ: {n}',
        'rish_missing': 'TermuxのPATHにrishなし。',
        'rish_missing_note': '先にメニュー1(Shizuku設定)を実行。',
        'testing_shizuku': 'Shizuku確認: rish -c id',
        'shizuku_not_running': 'Shizuku未起動、またはTermux未許可。',
        'shizuku_start_note': 'Shizukuを開き、ワイヤレスデバッグで起動、Termux許可。',
        'coloros_note': "ColorOS: 失敗時は開発者オプションで'Disable permission monitoring'を有効に。",
        'samsung_note': 'Samsung: 作業中はAuto Blockerをオフに。',
        'shizuku_active': 'Shizuku動作中({uid})。', 'root_active': 'Root動作中。', 'root_unavailable': 'Root(su)が利用できないか、権限が拒否されました。', 'root_unavailable_note1': 'Magisk/KernelSU/APatchでTermuxにroot権限を許可するか、', 'root_unavailable_note2': '--rootなしで実行してShizukuを使ってください。',
        'setup_step1': '1. 開発者オプションとワイヤレスデバッグをオン。',
        'setup_step2': '2. Shizukuを開き、ワイヤレスデバッグ(ペアリング)で起動。',
        'setup_samsung': "Samsung: '未確認開発者のアプリ許可'は開発者オプション内。阻止時はAuto Blockerをオフ。",
        'setup_install': 'rishをTermuxへ自動導入。',
        'setup_install_note': 'ネット必須。導入済みShizukuから取得-yと回答。',
        'setup_hint': 'y=今すぐ導入、n=メニューへ',
        'setup_install_q': 'rishを今すぐ導入? (y/n) ',
        'setup_skipped': '中止。準備できたらメニュー1再実行。',
        'setup_wait': 'rish導入中、お待ちを...', 'setup_failed': '自動導入未完了。確認:',
        'setup_check_net': '- ネット接続(Wi-Fi/モバイルデータ)。',
        'setup_check_app': '- Shizukuアプリ導入済み。',
        'setup_check_started': '- Shizukuがワイヤレスデバッグで起動中。',
        'setup_allow': 'Shizuku確認が出たらTermuxを許可。',
        'setup_done': 'rish導入済、Shizuku動作中({uid})。',
        'setup_next': '次: メニュー2スキャン、メニュー3でSAFE無効化。',
        'setup_not_active': 'rish導入済、Shizukuはまだ未動作。',
        'setup_retry_note': 'Shizuku起動、Termux許可後、メニュー2スキャン。',
        'ota_empty': 'バックアップ空。確認対象なし。',
        'ota_ok': 'バックアップ分は全て無効化中。',
        'ota_back': '{n}件が再有効化、おそらく更新によるもの:',
        'ota_disable_q': '再度無効化? (y/n) ',
        'profile_empty': 'バックアップ空。先に何か無効化を。',
        'profile_exported': 'プロファイル出力: {n}件',
        'copy_failed': '(/sdcard/Debloater/へコピー不可)',
        'profile_missing': '/sdcard/Debloater/にもホームにもなし。',
        'profile_expected': '想定:',
        'profile_info': 'プロファイル: {n}件、内{listed}件が一覧内。',
        'profile_skipping': 'ロック/不明{n}件を除外:',
        'unknown_exported': '不明システムアプリ{n}件を出力。',
        'unknown_more': '...他{n}件はファイル内。', 'undo_last': '前回分: {name} ({n}件)',
        'undo_q': 'これらを復元? (y/n) ',
        'verify_info': 'バックアップ: {backup} | 一覧内無効化: {disabled}',
        'verify_missing': 'バックアップ内だが無効でない({n}):',
        'verify_extra': '無効だがバックアップ外({n}):',
        'verify_ok': 'バックアップはこの端末と一致。',
        'verify_repair_q': '一致するよう修復? (y/n) ',
        'verify_repaired': 'バックアップ修復: {n}件。',
        'setup_incomplete': '端末設定が未完了の様子。今無効化すると設定が止まる恐れ。',
        'setup_incomplete_q': 'それでも続行? (y/n) ',
        'setup_unknown': '設定完了を確認不可。注意して続行。',
        'health_unknown': '無効化一覧を読めず状態不明。Shizuku確認を。',
        'verify_unknown': '無効化一覧を読めません。バックアップ未変更。',
        'restore_skipped': '無効/ロック/未無効化の{n}件を除外。',
        'restore_all_q': 'この{n}件を復元? (y/n) ',
        'enable_failed': '{pkg}を有効化不可。バックアップに残ります。',
        'disable_failed_pkg': '{pkg}を無効化不可。',
        'profile_too_big': 'プロファイルが大きすぎ/行数過多。取込なし。',
        'unknown_brand_note': '不明メーカー: Googleと提携プリインストールのみ表示。',
        'write_failed': '{path}へ書込不可。',
        'accessibility_in_use': 'ユーザー補助サービス使用中',
        'theme_kawaii': 'かわいい', 'theme_anime': 'アニメ',
        'theme_nature': '自然', 'theme_seasons': '季節',
        'appearance': 'かわいい見た目', 'appearance_hint': 'マスコット、バナー、バー、集中、密度、枠', 'live_preview': 'プレビュー',
        'mascot': 'マスコット', 'mascot_hint': 'スタイル選択、またはオフ',
        'mascot_off': 'オフ', 'mascot_cat': 'ねこ',
        'mascot_bunny': 'うさぎ', 'mascot_robot': 'ロボット',
        'mascot_owl': 'ふくろう', 'mascot_wolf': 'おおかみ',
        'mascot_dragon': 'ドラゴン', 'mascot_panda': 'パンダ',
        'mascot_ghost': 'おばけ', 'mascot_skull': 'どくろ',
        'mascot_penguin': 'ペンギン', 'mascot_alien': 'エイリアン',
        'mascot_ninja': 'にんじゃ', 'mascot_bug': 'バグ',
        'mascot_hacker': 'ハッカー', 'mascot_terminal': 'ターミナル',
        'mascot_fox': 'きつね', 'mascot_frog': 'かえる',
        'mascot_bear': 'くま', 'mascot_octopus': 'たこ',
        'mascot_rocket': 'ロケット',
        'mascot_set': 'マスコット: {name}。', 'mascot_happy_line': 'いつでも準備OK!',
        'mascot_sleepy_line': 'Shizukuを起こして...', 'mascot_caution_line': '注意、機能が止まります!',
        'mascot_done_line': 'やった、完了!', 'banner_style': 'バナー形式',
        'banner_hint': 'タイトルの見た目を選択', 'banner_rounded': '丸型',
        'banner_block': 'ブロック', 'banner_minimal': '最小',
        'banner_cute': 'かわいい', 'banner_set': 'バナー形式: {name}。',
        'progress_style': '進行バー', 'progress_hint': '進行バーの形式を選択',
        'progress_block': 'ブロック', 'progress_heart': 'ハート',
        'progress_star': '星', 'progress_arrow': '矢印',
        'progress_wave': '波', 'progress_set': '進行バー: {name}。',
        'auto_theme': '時間で自動テーマ', 'auto_theme_hint': '朝パステル、夜ネオン',
        'auto_theme_note': '自動テーマは起動時に適用。手動で選ぶとオフになります。', 'auto_theme_set': '自動テーマ{state}。',
        'greet_morning': 'おはようございます!', 'greet_afternoon': 'こんにちは!',
        'greet_evening': 'こんばんは!', 'greet_night': 'おやすみなさい!', 'delete_folder': 'Debloaterフォルダーを削除', 'delete_folder_warn': '/sdcard/Debloaterを永久APKバックアップも含めて削除します。元に戻せません。', 'delete_folder_done': 'Debloaterフォルダーを削除しました。', 'delete_folder_none': 'Debloaterフォルダーが見つかりません。', 'delete_folder_keep': '除外: {path} (削除されません)', 'delete_folder_confirm': 'Enter = 削除, q = キャンセル: ',
        'status_invalid': '無効',
        'status_blocked': 'ブロック',
        'status_do_not_disable': '(無効化しない)',
        'status_skip': 'スキップ',
        'status_already_disabled': '無効化済み',
        'status_not_user_app': '(ユーザーアプリではない)',
        'perm_done_backup': '(永久削除、バックアップ: {path})',
        'input_closed': '入力が閉じられました。さようなら。',
        'changelog_page_prompt': 'Enter = 次へ、q = 終了: ',
        'added_keep_list': '保持リストに追加: {pkg}',
        'output_label': '出力: {out}',
        'backup_label': 'バックアップ: {name}',
        'session_label': 'セッション: {name}',
        'unknown_option': '不明なオプション: {opt}',
        'unknown_theme': '不明なテーマ: {name}',
        'usage_value': '使い方: {cmd} 値',
        'usage_modifier': '使い方: 修飾子にはコマンドが必要、メニューはオプションなし',
        'usage_lang': '使い方: --lang en|id|ko|ja|zh',
        'help_by': 'Android Debloater v{version} 作成: GsmXteaM',
        'help_usage': '使い方: python Android-Debloater_v{version}.py [オプション] [--yes]',
        'help_none': '  (オプションなし) 対話メニュー',
        'help_root': '  --root          Root(su)を使用',
        'help_shizuku': '  --shizuku       Shizuku(rish)を使用',
        'help_auto': '  --auto          Root、次にShizukuを自動検出(既定)',
        'help_scan': '  --scan          インストール済み不要アプリをスキャン',
        'help_dry_run': '  --dry-run       SAFE対象をプレビュー、変更なし',
        'help_safe': '  --safe          SAFE一覧: 非システムアプリ+データ削除(UNINSTALL入力)、システムアプリ無効化(DISABLE入力)',
        'help_caution': '  --caution       CAUTION一覧: 非システムアプリ+データ削除(UNINSTALL入力)、システムアプリ無効化(DISABLE入力)',
        'help_restore': '  --restore       復元メニュー',
        'help_search': '  --search 語     パッケージを検索',
        'help_health': '  --health        状態確認',
        'help_undo': '  --undo-last     前回の無効化を復元',
        'help_verify': '  --verify-backup バックアップと無効化パッケージを照合',
        'help_preset': '  --preset 名前   light|balanced|aggressive|privacy|gaming',
        'help_export_unknown': '  --export-unknown 不明システムアプリをファイルへ出力',
        'help_audit': '  --audit-permissions 一覧アプリの重要権限を表示',
        'help_reboot': '  --reboot        Shizukuで端末を再起動',
        'help_theme': '  --theme 名前    ',
        'help_lang': '  --lang コード   en|id|ko|ja|zh (保存)',
        'help_large': '  --large-text    大きい文字モード(保存)',
        'help_card': '  --result-card   結果カードを保存/共有',
        'help_no_color': '  --no-color      色なしプレーンテキスト',
        'help_no_anim': '  --no-anim       アニメなし(DEBLOAT_NO_ANIM=1も可)',
        'help_anim': '  --anim          今回だけアニメを有効化',
        'help_yes': '  --yes           チェックと確認を省略(全一覧に実行、削除含む)',
        'help_clear': '  --clear-data    アプリデータも削除(復元不可)',
        'badge_head': 'バッジ', 'badge_first': '初クリーン',
        'badge_10': '10アプリ停止', 'badge_50': '50アプリ停止',
        'badge_100': '100アプリ停止', 'badge_250': '250アプリ停止',
        'badge_privacy': 'プライバシー英雄', 'badge_gaming': 'ゲーム準備OK',
        'badge_light': '軽い整理', 'badge_balanced': 'バランス整理',
        'badge_aggressive': '深い整理',
        'home': 'ホーム', 'focus_mode': '集中モード', 'focus_hint': 'ダッシュボードとマスコットを隠し、メニューは同じ', 'focus_set': '集中モード{state}。',
        'density': 'UI密度', 'density_compact': 'コンパクト', 'density_normal': '通常', 'density_comfy': 'ゆったり', 'density_hint': 'メニュー行の間隔', 'density_set': 'UI密度: {name}。',
        'frame_style': '画面フレーム', 'frame_rounded': '丸型', 'frame_double': '二重', 'frame_minimal': 'ミニマル', 'frame_none': 'なし', 'frame_hint': 'カードとボックスの枠', 'frame_set': '画面フレーム: {name}。',
        'last_opened': '最後に開いた', 'storage': 'ストレージ', 'unknown_value': '不明',
        "query_failed": "パッケージ一覧を読めません。Shizukuを確認して再試行してください。変更はありません。",
        "record_write_failed": "警告: {pkg}は変更されましたが、復元記録を保存できませんでした。",
        "restore_point_failed": "復元ポイントを作成できないため、何も変更しませんでした。",
        "session_write_failed": "警告: セッション記録を保存できませんでした。",
        "undo_none_latest": "最新セッションには復元できるものがありません(削除済みか失敗)。古いセッションは使いませんでした。",
        "clear_failed_pkg": "{pkg}のデータを消去できませんでした。",
        "config_write_failed": "今は適用されましたが、設定を保存できませんでした。",
        "reboot_failed": "再起動コマンドが失敗しました。Shizukuを確認して再試行してください。",
        "detail_version": "バージョン", "detail_version_code": "バージョンコード",
        "detail_installer": "インストーラ", "detail_first_installed": "初回インストール",
        "detail_last_updated": "最終更新", "detail_apk_path": "APKパス",
        "action_disable_protected": "無効化のみ(保護中)"
    },
    "zh": {
        "perm_single": "永久删除单个软件包", "perm_single_hint": "从列表选择",
        "perm_pick": "输入要永久删除的软件包编号：",
        "rb_title": "重启菜单", "rb_soft": "软重启", "rb_soft_hint": "仅重启界面",
        "rb_normal": "重启设备", "rb_normal_hint": "正常重启",
        "rb_recovery": "重启到Recovery", "rb_recovery_hint": "恢复模式",
        "rb_bootloader": "重启到Bootloader", "rb_bootloader_hint": "引导模式",
        "rb_download": "重启到Download模式", "rb_download_hint": "三星Odin模式",
        "rb_fastboot": "重启到Fastboot", "rb_fastboot_hint": "fastbootd模式",
        "perm_menu": "永久删除", "perm_menu_hint": "Root模式",
        "perm_title_del": "永久删除预装软件（Root模式）",
        "perm_root_only": "此功能仅限Root模式。",
        "perm_shizuku_note": "Shizuku模式请使用普通禁用/卸载菜单，可通过恢复菜单还原。",
        "perm_warn": "警告：永久删除会移除系统APK文件。",
        "perm_note1": "- 无法通过恢复菜单还原。",
        "perm_note2": "- APK会先备份到 /sdcard/Debloater/permanent-backup/",
        "perm_note3": "- 删除系统文件后OTA更新可能失败。",
        "perm_note4": "- 建议完成后重启。",
        "perm_safe": "永久删除SAFE列表", "perm_recommended": "推荐",
        "perm_caution": "永久删除CAUTION列表", "perm_features": "功能可能停止",
        "perm_reinstall": "从备份重新安装", "perm_restore_hint": "恢复APK",
        "perm_none_del": "此列表没有已安装的软件包。",
        "perm_count": "将永久删除 {n} 个软件包",
        "perm_more": "... 还有 {n} 个",
        "perm_confirm": "输入 DELETE PERMANENT 继续：",
        "perm_confirm_word": "DELETE PERMANENT",
        "perm_done": "完成：已永久删除 {done}/{total} 个软件包。",
        "perm_backup_at": "APK备份：/sdcard/Debloater/permanent-backup/",
        "perm_path_missing": "（找不到路径）",
        "perm_failed_ro": "（失败，分区可能只读）",
        "perm_backup_failed": "（备份失败，已取消删除）",
        "perm_files_remain": "（APK 文件仍存在，未记录为永久删除）",
        "reinstall_title": "从备份重新安装",
        "reinstall_section": "从永久备份重新安装应用",
        "reinstall_empty": "备份文件夹为空或不存在。",
        "reinstall_all": "重新安装全部", "reinstall_pkgs": "{n} 个软件包",
        "reinstall_user": "作为普通应用", "reinstall_easy": "最简单",
        "reinstall_system": "作为系统应用", "reinstall_reboot": "需要重启",
        "reinstall_done": "完成：已重新安装 {done}/{total} 个软件包。",
        "reinstall_reboot_note": "重启后系统应用才会被识别。",
        "reinstall_failed": "（失败）",
        'enable_one_q': '重新启用 {pkg} 吗? (y/n) ',
        'keep_exists': '保留列表已存在: {path}',
        'keep_created': '保留列表模板已创建: {path}',
        'keep_edit_hint': '在 Termux 中编辑，每行一个包。',
        'keep_sd_hint': '也可以把 debloat-keep.txt 放在 /sdcard/Debloater/。',
        'exclude_repeat_q': '你已排除 {pkg} {n} 次。加入保留列表吗? (y/n) ',
        "action_uninstall": "卸载 + 删除数据", "action_disable": "仅禁用",
        "will_uninstall_label": "将卸载", "will_disable_only": "将禁用",
        "uninstalled_label": "已卸载", "uninstall_warn": "卸载会删除应用及其全部数据。恢复无法找回；如需使用请从商店重新安装。",
        "uninstall_note": "非系统应用（SAFE 或 CAUTION）将通过 Shizuku 静默连同数据一起卸载，无安装弹窗。系统应用仅禁用。",
        "type_uninstall": "输入 UNINSTALL 继续：",
        "uninstall_caution_warn": "卸载 CAUTION 应用也会删除账户、数据和进度。恢复无法找回；请从商店重新安装并重新登录。", "uninstall_fallback_q": "卸载失败。改为禁用吗？[y/N]：", "reversible_disable_only": "仅禁用可恢复，卸载为最终", "uninstalled_pkg": "已卸载 {pkg}（应用 + 数据已删除）。",
        "uninstall_failed_pkg": "无法卸载 {pkg}。",
        "uninstalled_record": "卸载记录",
        "restore_uninstalled_note": "{n} 个已卸载应用无法在此恢复。如需使用请从商店重新安装。",
        "scan_uninstallable": "可卸载（非系统）",
        "detail_action": "操作", "detail_user_app": "用户应用（非系统）",
        "detail_system_app": "系统应用",
        "search_action_hint": "d = 禁用，u = 卸载 + 删除数据，e = 启用，Enter = 返回",
        "dry_run_split": "仅试运行。{u} 个将卸载 + 删除数据，{d} 个将禁用。",
        "report_uninstalled_head": "已卸载应用 ({n})",
        "card_uninstalled": "已卸载 + 数据已删除",
        "card_uninstalled_total": "已卸载总数（记录）",
        "will_act": "将处理 {n} 个软件包",
        "dash_caution": "谨慎", 'dashboard': '概览', 'device': '设备', 'disabled': '已停用', 'by_word': '作者',
        'multi_brand': '多品牌', 'unknown_device': '未知(多品牌)',
        'tagline': '安全·可恢复·防变砖', 'tagline_mid': '安全·可恢复', 'tagline_short': '安全',
        'packages': '个包', 'keep_list': '保留名单', 'battery': '电量', 'free': '可用',
        'lists': '名单', 'safe': '安全', 'caution': '谨慎', 'blocked': '锁定',
        'active': '运行中', 'not_running': '未运行', 'start_shizuku': '启动 Shizuku',
        'not_set_up': '未设置', 'run_menu1': '运行菜单 1', 'debloat': '精简', 'manage': '管理',
        'system': '系统', 'scan': '扫描应用', 'scan_hint': '先检查',
        'disable_safe': '停用 SAFE', 'recommended': '推荐', 'disable_caution': '停用 CAUTION',
        'features_stop': '功能会停', 'presets': '预设方案', 'by_category': '按类停用', 'by_category_short': '按类别',
        'search': '搜索应用', 'one_by_one': '逐个', 'restore': '恢复/撤销',
        'all_selected': '全部/所选', 'list_disabled': '已停用列表', 'view_current': '查看当前',
        'tools': '工具与配置', 'tools_short': '工具', 'setup_shizuku': '设置 Shizuku', 'install_rish': '安装 rish',
        'reboot': '重启设备', 'reboot_short': '重启', 'when_ready': '准备好时', 'exit': '退出',
        'menu_hint': '输入菜单号，P 预设，R 重启，0 退出',
        'menu_hint_short': '输入编号，0 退出', 'select_option': '选择一项:',
        'invalid': '选项无效。', 'cancelled': '已取消。', 'back_hint': '0 或 q = 返回',
        'preview': '预览 - {n} 个包', 'selected': '已选', 'page': '页',
        'last_used': '上次使用',
        'check_hint': '编号勾选/取消，如 1,3,5-7 | all/none | only 2,5=仅这些{pages} | Enter=继续 | q=取消',
        'check_hint_short': '编号勾选，all 全部，Enter 继续，q 取消',
        'pages_hint': ' | n/p = 上/下页', 'tick_prompt': '输入编号勾选，Enter 继续: ',
        'tick_prompt_short': '勾选/Enter: ',
        'nothing_selected': '未选择 - 输入编号或 all，q 取消。',
        'no_valid': '所选内容无有效编号。',
        'type_numbers': '输入编号勾选，Enter 继续，q 取消。',
        'will_disable': '将停用 {n} 个包', 'dep_warnings': '依赖警告 ({n}):',
        'protected_skipped': '受保护已跳过 ({n}):',
        'warning_counts': '({w} 个警告，{s} 个受保护/跳过)', 'confirm': '确认',
        'result': '结果', 'will_disable_label': '将停用', 'of_which': '其中',
        'all_safe': '全 SAFE', 'clear_data': '清除数据', 'clear_yes': '是 - 不可恢复',
        'no': '否', 'restore_point': '还原点', 'restore_point_val': '停用前创建',
        'reversible': '可恢复', 'reversible_val': '是，在恢复菜单', 'disabled_label': '已停用',
        'failed': '失败', 'data_cleared': '数据已清', 'health': '健康检查',
        'health_warn': '查看上方警告', 'backup_entries': '备份条目', 'package_s': '个包',
        'features_warn': '部分相关功能将停止工作。', 'type_disable': '输入 DISABLE 继续: ',
        'disable_q': '停用 {n} 个包? (y/n) ', 'nothing_left': '排除后无可停用项。',
        'no_installed': '未找到此名单中已安装的包，',
        'or_protected': '    或全部受保护/在保留名单中。',
        'clear_warn': '清除应用数据可释放空间，但数据不可恢复。',
        'clear_detail': '账号、设置、缓存和应用内下载数据将被删除。',
        'clear_caution': 'CAUTION 可能含下载数据很大的游戏、社交和购物应用。',
        'keep_data_hint': 'Enter = 保留应用数据(推荐)', 'clear_q': '同时清除应用数据? (y/N) ',
        'dry_run': '仅模拟。将停用 {n} 个包。', 'language': '语言 / Language',
        'large_text': '大字模式', 'animations': '动画', 'anim_set': '动画已{state}。',
        'anim_hint': '1/y = 开，2/n = 关，0/q = 返回', 'result_card': '结果卡片', 'on': '开',
        'off': '关', 'lang_set': '语言已设为中文。', 'large_set': '大字模式已{state}。',
        'card_saved': '结果卡片已保存: {path}',
        'card_failed': '无法保存结果卡片到 /sdcard/Debloater/。', 'card_title': '结果卡片',
        'card_by': '作者 GsmXteaM', 'card_device': '设备', 'card_date': '日期',
        'card_batch': '已处理', 'card_total': '当前已停用', 'card_free': '可用空间',
        'card_safe': 'SAFE', 'card_caution': 'CAUTION',
        'card_reversible': '可恢复，无需 root - 随时重新启用。', 'card_batch_head': '本次批次',
        'card_total_head': '总计', 'card_category_head': '按类别',
        'card_top_batch': '本次主要应用', 'card_top_now': '主要已停用应用',
        'card_source': '来源', 'card_protected': '受保护默认应用', 'card_more': '+{n} 个',
        'card_none': '尚未停用任何应用。', 'card_split': '{safe} SAFE | {caution} CAUTION',
        'wizard': '设置向导', 'wizard_intro': '四步: Shizuku、扫描、停用 SAFE、重启。',
        'wizard_q_hint': '任意提示处按 q 停止向导',
        'wizard_stopped': '向导已停止。在工具 -> e 重新运行。',
        'wizard_done': '向导完成。现在可使用完整菜单。', 'step': '步骤',
        'reason_feature': '功能将停止', 'reason_extra': '可选 OEM/Google 附加', 'back': '返回',
        'installed': '已安装', 'sessions': '会话', 'points': '还原点', 'current': '当前',
        'protected': '受保护', 'never_used': '从未使用', 'today': '今天', 'yesterday': '昨天',
        'days_ago': '{d} 天前', 'default_app': '默认应用', 'last_app': '最后{group}应用',
        'tools_hint': 'ota、日志、导出', 'presets_hint': '轻量..游戏',
        'category_hint': '广告,google...', 'cat_ads': '广告与分析',
        'cat_google': 'Google 附加', 'cat_social': '社交与预装',
        'cat_microsoft': 'Microsoft 与赞助', 'cat_financing': '分期(仅已还清)',
        'cat_oem': 'OEM 附加', 'tools_ota': '检查 OTA 后恢复的应用', 'ota_menu': '系统更新', 'ota_menu_hint': '按品牌禁用', 'ota_warn': '禁用后，软件/固件和安全更新将停止，直到重新启用。', 'ota_pick_brand': '选择品牌：', 'ota_detected': '在此设备上检测到', 'ota_none': '未安装此品牌的更新软件包。', 'ota_on': '已启用', 'ota_off': '已禁用', 'ota_action': '编号 = 禁用/启用，a = 全部禁用，e = 全部启用，0/q = 返回：', 'ota_confirm': '禁用 {n} 个更新软件包？[y/N]：', 'ota_done_disabled': '已禁用：{pkg}', 'ota_done_enabled': '已启用：{pkg}', 'ota_failed': '失败：{pkg}',
        'export_profile': '导出配置', 'import_profile': '导入配置', 'view_log': '查看日志',
        'export_report': '导出报告', 'undo_session': '撤销上次会话',
        'verify_backup': '验证备份', 'export_unknown': '导出未知系统应用',
        'permission_audit': '权限审计', 'theme': '主题/颜色', 'run_wizard': '运行设置向导',
        'no_log': '(暂无日志)', 'restore_all': '从备份恢复全部',
        'restore_selected': '恢复所选应用', 'restore_session': '恢复一次会话',
        'restore_point_menu': '从还原点恢复', 'select_category': '选择类别: ',
        'select_preset': '选择预设: ', 'select_theme': '选择主题: ', 'keyword': '关键词: ',
        'number_prompt': '编号，q 取消: ', 'search_hint': '编号=详情，only 1,3-5=批量停用',
        'no_match': '没有已安装应用匹配该关键词。', 'skipping': '跳过 {pkg} ({tag})。',
        'nothing_disable_sel': '所选内容无可停用项。', 'blocked_msg': '此包已锁定，不会停用。',
        'unknown_msg': '未知包。仅停用名单内的包。',
        'protected_msg': '受保护(默认应用或保留名单)。', 'enabled_pkg': '已启用 {pkg}',
        'disabled_pkg': '已停用 {pkg}',
        'disable_enable_hint': 'd = 停用，e = 启用，Enter = 返回',
        'scan_detected': '检测到: {device}', 'scan_reading': '正在读取已安装应用列表...',
        'scan_title': '扫描', 'scan_summary': '扫描摘要', 'safe_found': '发现 SAFE',
        'caution_found': '发现 CAUTION', 'blocked_here': '此处锁定',
        'already_disabled_label': '已停用', 'already_disabled': '已停用，跳过: {pkg}', 'by_category_head': '按类别:',
        'scan_saved': '完整扫描已保存:', 'none_found': '(未找到)',
        'safe_heading': '* SAFE - 可停用 ({n})',
        'caution_heading': '* CAUTION - 功能将停 ({n})',
        'blocked_heading': '* BLOCKED - 本工具锁定 ({n})', 'scan_note': '名单外的包不会被动。',
        'scan_showing': '显示 {a}-{b}，共 {n} 个',
        'scan_page_hint': 'n/p = 翻页，Enter/q = 完成',
        'safe_only_note': '仅安全名单。非系统应用连同数据卸载，系统应用禁用。',
        'caution_warn': '相关功能将停止。例如停用相册会使相机照片预览失效。',
        'preset_light': '广告、分析与赞助预装 (SAFE)',
        'preset_balanced': '完整 SAFE 名单(推荐)',
        'preset_aggressive': 'SAFE + CAUTION，排除分期/账号',
        'preset_privacy': '广告、分析、遥测、追踪',
        'preset_gaming': 'SAFE + 社交/购物，保留游戏工具',
        'aggressive_warn': 'Aggressive 含 CAUTION 应用: 功能会停。',
        'aggressive_note': '仍需勾选清单并输入 DISABLE。',
        'unknown_preset': '未知预设: {name}', 'keep_current': '保留名单保护中 ({n}):',
        'keep_empty': '保留名单为空。', 'keep_add': '添加应用到保留名单',
        'keep_remove': '从保留名单移除应用', 'keep_template': '创建模板/查看路径',
        'add_numbers': '添加编号，q 取消: ', 'remove_numbers': '移除编号，q 取消: ',
        'numbers_hint': '如 1,3,5-7', 'nothing_added': '未添加任何项。',
        'nothing_removed': '未移除任何项。', 'added_keep': '已将 {n} 个应用加入保留名单。',
        'removed_keep': '已从保留名单移除 {n} 个应用。',
        'no_add_left': '无可添加的名单内已安装应用。', 'restore_numbers': '恢复编号，q 取消: ',
        'session_number': '会话编号，q 取消: ', 'point_number': '还原点编号，q 取消: ',
        'enable_them_q': '重新启用? (y/n) ', 'enable_these_q': '启用这 {n} 个包? (y/n) ',
        'backup_empty': '备份为空。',
        'backup_empty_disabled': '备份为空。当前有 {n} 个名单内包已停用:',
        'backup_empty_ok': '备份为空，且无名单内包被停用。',
        'outside_note': '这也会启用本工具外停用的应用。', 'no_sessions': '暂无会话记录。',
        'no_points': '暂无还原点记录。', 'nothing_after_point': '该还原点后未停用任何包。',
        'disabled_after_point': '{name} 后停用了 {n} 个包:', 'nothing_restore': '无可恢复项。',
        'restore_complete': '恢复完成 ({label})。',
        'restore_partial': '已恢复 {ok}/{total} ({label})。仍停用: {failed}',
        'restore_retry': '它们仍在备份中；检查 Shizuku 后重试。', 'wiz_step1': '设置 Shizuku',
        'wiz_step2': '扫描本机', 'wiz_step3': '停用 SAFE 名单', 'wiz_step4': '准备好后重启',
        'wiz_active': 'Shizuku 已运行 ({uid})。', 'wiz_not_active': 'Shizuku 尚未运行。',
        'wiz_run_setup_q': '现在设置? (y/n) ', 'wiz_still': 'Shizuku 仍未运行。',
        'wiz_still_note': '启动它、允许 Termux，再运行工具 -> e。',
        'wiz_scan_q': '现在扫描? (y/n) ', 'wiz_checklist_note': '先勾选清单；不会自行停用。',
        'wiz_open_safe_q': '现在打开 SAFE? (y/n) ',
        'welcome_intro': '首次使用? 向导将带你完成 Shizuku、扫描、停用 SAFE 和重启。',
        'welcome_hint': 'Enter = 开始向导，n = 直接进菜单', 'welcome_q': '开始向导? (Y/n) ',
        'pause_return': '按 Enter 返回菜单...', 'pause_short': '按 Enter...',
        'reboot_q': '现在重启手机? (y/N) ', 'rebooting': '正在重启。等待正常开机。',
        'reboot_tip': '提示: 重启一次确认正常开机。',
        'reboot_tip_note': '不急 - 先完成其他菜单，准备好后用菜单 R。',
        'theme_classic': '经典', 'theme_icecream': '冰淇淋', 'theme_extra': '额外',
        'theme_neon': 'NEON / SCI-FI', 'theme_tokyo': 'TOKYO', 'theme_night': '夜晚',
        'theme_rgb': 'RGB', 'theme_page_hint': 'n/p = 翻页，0 或 q = 返回',
        'theme_mono_note': 'mono = 纯文本，如 --no-color', 'theme_set': '主题已设为 {name}。',
        'theme_restart_note': '重启脚本以完全启用 mono。',
        'large_hint': '1/y = 开，2/n = 关，0/q = 返回', 'large_enable': '开启',
        'large_disable': '关闭', 'card_saved_label': '结果卡片已保存:',
        'data_cleared_mark': '(数据已清)', 'total_disabled': '共停用: {n}',
        'no_disabled': '(无已停用包)', 'report_exported': '报告已导出。',
        'report_title': '报告', 'report_lists': '名单',
        'report_disabled_head': '已停用包 ({n})', 'report_log_head': '最近日志',
        'report_no_log': '(暂无日志)', 'unknown_title': '未知系统应用',
        'unknown_note': '不在 SAFE / CAUTION / BLOCKED 名单中的系统包。将此文件发给脚本维护者以便分类。',
        'unknown_head': '未知 ({n})', 'perm_title': '权限审计',
        'perm_total': '有敏感权限的应用', 'perm_head': '应用 ({n})', 'perm_class': '类别',
        'perm_list': '权限', 'log_title': 'LOG', 'export_total': '总计',
        'perm_reading': '正在读取已授予权限...', 'perm_none': '无名单内应用持有敏感权限，',
        'perm_none_note': '或此 ROM 未通过 dumpsys 暴露。', 'perm_saved': '审计已保存:',
        'perm_disable_q': 'only 1,3-5，或 Enter 跳过: ', 'perm_hint': '输入 only+编号批量停用',
        'detail_package': '包名', 'detail_class': '类别', 'detail_state': '状态',
        'detail_last': '上次使用', 'detail_protected': '受保护', 'state_disabled': '已停用',
        'state_enabled': '已启用', 'detail_sensitive': '敏感权限',
        'health_ok': '桌面、键盘、拨号、短信、浏览器、设置、SystemUI、Play 商店和 Play 服务均未停用。',
        'health_broken': '关键包已被停用:', 'health_restore_q': '现在恢复? (y/n) ',
        'health_restored': '关键包已恢复。',
        'health_partial': '已恢复 {ok}/{total}；其余仍停用。',
        'preflight_device': '设备: {device}', 'battery_low': '电量低: {n}%。重启前请充电。',
        'battery_ok': '电量: {n}%', 'free_space': '可用空间: {free}',
        'defaults_protected': '受保护默认应用: {n}',
        'rish_missing': '在 Termux PATH 中未找到 rish。',
        'rish_missing_note': '先运行菜单 1(设置 Shizuku)。',
        'testing_shizuku': '测试 Shizuku: rish -c id',
        'shizuku_not_running': 'Shizuku 未运行，或 Termux 未获允许。',
        'shizuku_start_note': '打开 Shizuku，经无线调试启动，允许 Termux。',
        'coloros_note': "ColorOS: 若停用失败，在开发者选项启用 'Disable permission monitoring'。",
        'samsung_note': 'Samsung: 精简时关闭 Auto Blocker。',
        'shizuku_active': 'Shizuku 运行中 ({uid})。', 'root_active': 'Root 运行中。', 'root_unavailable': 'Root (su) 不可用或权限被拒绝。', 'root_unavailable_note1': '在 Magisk/KernelSU/APatch 中授予 Termux root 权限，', 'root_unavailable_note2': '或不带 --root 运行以使用 Shizuku。',
        'setup_step1': '1. 开启开发者选项和无线调试。',
        'setup_step2': '2. 打开 Shizuku，经无线调试启动(配对)。',
        'setup_samsung': "Samsung: 'Allow apps from unverified developers' 在开发者选项中。若命令被拦，关闭 Auto Blocker。",
        'setup_install': '自动将 rish 安装到 Termux。',
        'setup_install_note': '需要联网。rish 取自已安装的 Shizuku 应用 - 回答 y 即可。',
        'setup_hint': 'y = 现在安装，n = 返回菜单', 'setup_install_q': '现在安装 rish? (y/n) ',
        'setup_skipped': '已跳过。准备好后重跑菜单 1。',
        'setup_wait': '正在安装 rish，请稍候...', 'setup_failed': '自动安装未完成。检查:',
        'setup_check_net': '- 联网已开(Wi-Fi 或移动数据)。',
        'setup_check_app': '- Shizuku 应用已安装。',
        'setup_check_started': '- Shizuku 已经无线调试启动。',
        'setup_allow': 'Shizuku 弹窗时允许 Termux。',
        'setup_done': 'rish 已安装，Shizuku 运行中 ({uid})。',
        'setup_next': '下一步: 菜单 2 扫描，菜单 3 停用 SAFE。',
        'setup_not_active': 'rish 已安装，但 Shizuku 尚未运行。',
        'setup_retry_note': '启动 Shizuku、允许 Termux，再用菜单 2 扫描。',
        'ota_empty': '备份为空，无可检查。', 'ota_ok': '备份中的包仍全部停用。',
        'ota_back': '{n} 个包已重新启用，可能因更新:', 'ota_disable_q': '再次停用? (y/n) ',
        'profile_empty': '备份为空。先停用些应用。',
        'profile_exported': '配置已导出: {n} 个包',
        'copy_failed': '(无法复制到 /sdcard/Debloater/)',
        'profile_missing': '/sdcard/Debloater/ 或主目录无配置。',
        'profile_expected': '预期文件:',
        'profile_info': '配置: {n} 个包，其中 {listed} 个在名单内。',
        'profile_skipping': '跳过 {n} 个锁定/未知包:',
        'unknown_exported': '已导出 {n} 个未知系统应用。',
        'unknown_more': '... 文件中另有 {n} 个。', 'undo_last': '上次会话: {name} ({n} 个包)',
        'undo_q': '恢复这些包? (y/n) ',
        'verify_info': '备份: {backup} | 名单内已停用: {disabled}',
        'verify_missing': '在备份中但未停用 ({n}):',
        'verify_extra': '已停用但不在备份中 ({n}):', 'verify_ok': '备份与本机一致。',
        'verify_repair_q': '修复备份使其一致? (y/n) ',
        'verify_repaired': '备份已修复: {n} 条。',
        'setup_incomplete': '设备设置似乎未完成。现在停用应用可能锁住设置。',
        'setup_incomplete_q': '仍要继续? (y/n) ',
        'setup_unknown': '无法确认设备设置已完成；谨慎继续。',
        'health_unknown': '无法读取已停用包，健康状况未知。检查 Shizuku。',
        'verify_unknown': '无法读取已停用包。备份未更改。',
        'restore_skipped': '跳过 {n} 个无效、锁定或未停用的包。',
        'restore_all_q': '恢复这 {n} 个包? (y/n) ',
        'enable_failed': '无法启用 {pkg}；仍留在备份中。',
        'disable_failed_pkg': '无法停用 {pkg}。',
        'profile_too_big': '配置文件过大或行数过多；未导入。',
        'unknown_brand_note': '未知品牌: 仅显示 Google 和合作预装。',
        'write_failed': '无法写入 {path}。', 'accessibility_in_use': '无障碍服务使用中',
        'theme_kawaii': '可爱', 'theme_anime': '动漫',
        'theme_nature': '自然', 'theme_seasons': '季节',
        'appearance': '可爱外观', 'appearance_hint': '吉祥物、横幅、进度条、专注、密度、边框', 'live_preview': '实时预览',
        'mascot': '吉祥物', 'mascot_hint': '选择吉祥物样式，或关闭',
        'mascot_off': '关', 'mascot_cat': '猫咪',
        'mascot_bunny': '兔子', 'mascot_robot': '机器人',
        'mascot_owl': '猫头鹰', 'mascot_wolf': '狼',
        'mascot_dragon': '龙', 'mascot_panda': '熊猫',
        'mascot_ghost': '幽灵', 'mascot_skull': '骷髅',
        'mascot_penguin': '企鹅', 'mascot_alien': '外星人',
        'mascot_ninja': '忍者', 'mascot_bug': '漏洞',
        'mascot_hacker': '黑客', 'mascot_terminal': '终端',
        'mascot_fox': '狐狸', 'mascot_frog': '青蛙',
        'mascot_bear': '熊', 'mascot_octopus': '章鱼',
        'mascot_rocket': '火箭',
        'mascot_set': '吉祥物已设为 {name}。', 'mascot_happy_line': '随时准备好了!',
        'mascot_sleepy_line': '启动 Shizuku 叫醒我...', 'mascot_caution_line': '小心，功能会停止!',
        'mascot_done_line': '太棒了，完成了!', 'banner_style': '标题样式',
        'banner_hint': '选择标题外观', 'banner_rounded': '圆角',
        'banner_block': '方块', 'banner_minimal': '简约',
        'banner_cute': '可爱', 'banner_set': '标题样式已设为 {name}。',
        'progress_style': '进度条', 'progress_hint': '选择进度条样式',
        'progress_block': '方块', 'progress_heart': '爱心',
        'progress_star': '星星', 'progress_arrow': '箭头',
        'progress_wave': '波浪', 'progress_set': '进度条已设为 {name}。',
        'auto_theme': '按时间自动主题', 'auto_theme_hint': '早上粉彩，晚上霓虹',
        'auto_theme_note': '自动主题在启动时生效。手动选择主题会将其关闭。', 'auto_theme_set': '自动主题已{state}。',
        'greet_morning': '早上好!', 'greet_afternoon': '下午好!',
        'greet_evening': '晚上好!', 'greet_night': '晚安!', 'delete_folder': '删除 Debloater 文件夹', 'delete_folder_warn': '删除 /sdcard/Debloater，包括永久 APK 备份。此操作无法撤销。', 'delete_folder_done': 'Debloater 文件夹已删除。', 'delete_folder_none': '未找到 Debloater 文件夹。', 'delete_folder_keep': '除外：{path}（不会删除）', 'delete_folder_confirm': 'Enter = 删除，q = 取消：',
        'status_invalid': '无效',
        'status_blocked': '已阻止',
        'status_do_not_disable': '（不要停用）',
        'status_skip': '跳过',
        'status_already_disabled': '已停用',
        'status_not_user_app': '（非用户应用）',
        'perm_done_backup': '（永久删除，备份在 {path}）',
        'input_closed': '输入已关闭。再见。',
        'changelog_page_prompt': 'Enter = 下一页，q = 完成：',
        'added_keep_list': '已加入保留名单：{pkg}',
        'output_label': '输出：{out}',
        'backup_label': '备份：{name}',
        'session_label': '会话：{name}',
        'unknown_option': '未知选项：{opt}',
        'unknown_theme': '未知主题：{name}',
        'usage_value': '用法：{cmd} 值',
        'usage_modifier': '用法：修饰符需要命令，菜单则不带选项',
        'usage_lang': '用法：--lang en|id|ko|ja|zh',
        'help_by': 'Android Debloater v{version} 作者：GsmXteaM',
        'help_usage': '用法：python Android-Debloater_v{version}.py [选项] [--yes]',
        'help_none': '  （无选项）      交互菜单',
        'help_root': '  --root          强制使用 Root (su)',
        'help_shizuku': '  --shizuku       强制使用 Shizuku (rish)',
        'help_auto': '  --auto          自动检测 Root，然后 Shizuku（默认）',
        'help_scan': '  --scan          扫描已安装的预装软件',
        'help_dry_run': '  --dry-run       预览 SAFE 目标，不做更改',
        'help_safe': '  --safe          SAFE 列表：卸载非系统应用+数据（输入 UNINSTALL），停用系统应用（输入 DISABLE）',
        'help_caution': '  --caution       CAUTION 列表：卸载非系统应用+数据（输入 UNINSTALL），停用系统应用（输入 DISABLE）',
        'help_restore': '  --restore       恢复菜单',
        'help_search': '  --search 词     搜索一个包',
        'help_health': '  --health        健康检查',
        'help_undo': '  --undo-last     恢复上次停用会话',
        'help_verify': '  --verify-backup 核对备份与已停用包',
        'help_preset': '  --preset 名称   light|balanced|aggressive|privacy|gaming',
        'help_export_unknown': '  --export-unknown 将未知系统应用导出到文件',
        'help_audit': '  --audit-permissions 列出名单应用的敏感权限',
        'help_reboot': '  --reboot        通过 Shizuku 重启设备',
        'help_theme': '  --theme 名称    ',
        'help_lang': '  --lang 代码     en|id|ko|ja|zh（已保存）',
        'help_large': '  --large-text    大字模式（已保存）',
        'help_card': '  --result-card   保存/分享结果卡片',
        'help_no_color': '  --no-color      纯文本，无颜色',
        'help_no_anim': '  --no-anim       无动画（也可用 DEBLOAT_NO_ANIM=1）',
        'help_anim': '  --anim          本次运行启用动画',
        'help_yes': '  --yes           跳过清单和确认（对整份名单执行，包括卸载）',
        'help_clear': '  --clear-data    同时清除应用数据（无法恢复）',
        'badge_head': '徽章', 'badge_first': '首次清理',
        'badge_10': '停用10个应用', 'badge_50': '停用50个应用',
        'badge_100': '停用100个应用', 'badge_250': '停用250个应用',
        'badge_privacy': '隐私英雄', 'badge_gaming': '游戏就绪',
        'badge_light': '轻度清理', 'badge_balanced': '均衡清理',
        'badge_aggressive': '深度清理',
        'home': '主页', 'focus_mode': '专注模式', 'focus_hint': '隐藏仪表盘和吉祥物，菜单不变', 'focus_set': '专注模式已{state}。',
        'density': '界面密度', 'density_compact': '紧凑', 'density_normal': '正常', 'density_comfy': '宽松', 'density_hint': '菜单行间距', 'density_set': '界面密度：{name}。',
        'frame_style': '屏幕边框', 'frame_rounded': '圆角', 'frame_double': '双线', 'frame_minimal': '极简', 'frame_none': '无', 'frame_hint': '卡片和方框的边框', 'frame_set': '屏幕边框：{name}。',
        'last_opened': '上次打开', 'storage': '存储', 'unknown_value': '未知',
        "query_failed": "无法读取应用列表。请检查 Shizuku 后重试。未做任何更改。",
        "record_write_failed": "警告:{pkg} 已更改,但无法保存其还原记录。",
        "restore_point_failed": "无法创建还原点,因此未做任何更改。",
        "session_write_failed": "警告:无法保存会话记录。",
        "undo_none_latest": "最近一次会话没有可还原的内容(已卸载或失败)。未使用更早的会话。",
        "clear_failed_pkg": "无法清除 {pkg} 的数据。",
        "config_write_failed": "已临时应用,但无法保存该设置。",
        "reboot_failed": "重启命令失败。请检查 Shizuku 后重试。",
        "detail_version": "版本", "detail_version_code": "版本代码",
        "detail_installer": "安装来源", "detail_first_installed": "首次安装",
        "detail_last_updated": "上次更新", "detail_apk_path": "APK 路径",
        "action_disable_protected": "仅停用(受保护)"
    },
}
TITLE_ID = {
    "Scan packages": "Pindai paket", "Disable SAFE": "Matikan SAFE",
    "Disable CAUTION": "Matikan CAUTION",
    "Disable by category": "Matikan kategori",
    "Search package": "Cari paket", "Restore / undo": "Pulihkan / undo",
    "List disabled": "Daftar dimatikan", "Tools & profile": "Tools & profil",
    "Reboot device": "Restart perangkat", "Preset profiles": "Profil preset",
    "Export report": "Ekspor laporan", "Export profile": "Ekspor profil",
    "Import profile": "Impor profil", "Verify backup": "Verifikasi backup",
    "Health check": "Cek kesehatan", "Keep list": "Keep list",
    "Permission audit": "Audit izin", "Theme / colours": "Tema / warna",
    "Setup wizard": "Panduan setup", "Welcome": "Selamat datang",
    "Disabled packages": "Paket dimatikan", "Log": "Log",
    "Disable safe bloatware": "Matikan bloatware aman",
    "Disable caution list": "Matikan daftar hati-hati",
    "Result card": "Kartu hasil", "Language / Bahasa": "Bahasa / Language",
    "Large text mode": "Mode teks besar",
    "Set up Shizuku": "Siapkan Shizuku",
    "Set up Shizuku for Termux": "Siapkan Shizuku untuk Termux",
    "Pre-flight check": "Cek awal",
    "Keep list manager": "Pengelola keep list",
    "Unknown system apps": "App sistem tak dikenal",
    "Check re-enabled packages (after OTA)": "Cek aktif lagi (OTA)",
    "SCAN SUMMARY": "RINGKASAN PINDAI",
    "Safe packages": "Paket aman", "Caution packages": "Paket hati-hati",
    "Search selection": "Pilihan pencarian",
    "Permission audit selection": "Pilihan audit izin",
    "Imported profile": "Profil impor",
    "Re-disable after OTA": "Matikan lagi (OTA)",
    "Ads & Analytics": "Iklan & Analitik", "Google Extras": "Ekstra Google",
    "Social & Partner Preloads": "Sosial & Sponsor",
    "Microsoft & Sponsors": "Microsoft & Sponsor",
    "Financing (paid off only)": "Cicilan (lunas saja)",
    "OEM Extras": "Ekstra OEM",
    "Undo last session": "Batalkan sesi terakhir",
    "App details": "Detail app", "Preset": "Preset",
}
TITLE_KO = {
    'Scan packages': '패키지 검사', 'Disable SAFE': 'SAFE 끄기',
    'Disable CAUTION': 'CAUTION 끄기', 'Disable by category': '분류별 끄기',
    'Search package': '패키지 검색', 'Restore / undo': '복원/되돌리기',
    'List disabled': '꺼진 목록', 'Tools & profile': '도구 & 프로필',
    'Reboot device': '기기 재부팅', 'Preset profiles': '프리셋 프로필',
    'Export report': '보고서 내보내기', 'Export profile': '프로필 내보내기',
    'Import profile': '프로필 가져오기', 'Verify backup': '백업 검증',
    'Health check': '상태 점검', 'Keep list': '유지 목록', 'Permission audit': '권한 점검',
    'Theme / colours': '테마 / 색상', 'Setup wizard': '설정 마법사', 'Welcome': '환영합니다',
    'Disabled packages': '꺼진 패키지', 'Log': '로그',
    'Disable safe bloatware': '안전 블로트웨어 끄기', 'Disable caution list': '주의 목록 끄기',
    'Result card': '결과 카드', 'Language / Bahasa': '언어 / Language',
    'Large text mode': '큰 글자 모드', 'Set up Shizuku': 'Shizuku 설정',
    'Set up Shizuku for Termux': 'Termux용 Shizuku 설정', 'Pre-flight check': '사전 점검',
    'Keep list manager': '유지 목록 관리', 'Unknown system apps': '미확인 시스템 앱',
    'Check re-enabled packages (after OTA)': 'OTA 후 다시 켜짐 확인',
    'SCAN SUMMARY': '검사 요약', 'Safe packages': '안전 패키지',
    'Caution packages': '주의 패키지', 'Search selection': '검색 선택',
    'Permission audit selection': '권한 점검 선택', 'Imported profile': '가져온 프로필',
    'Re-disable after OTA': 'OTA 후 다시 끄기', 'Ads & Analytics': '광고 및 분석',
    'Google Extras': 'Google 추가', 'Social & Partner Preloads': '소셜·제휴 선탑재',
    'Microsoft & Sponsors': 'Microsoft·후원',
    'Financing (paid off only)': '할부 (완납 시에만)', 'OEM Extras': 'OEM 추가',
    'Undo last session': '최근 세션 되돌리기', 'App details': '앱 정보', 'Preset': '프리셋',
}
TITLE_JA = {
    'Scan packages': 'スキャン', 'Disable SAFE': 'SAFE無効化',
    'Disable CAUTION': 'CAUTION無効化', 'Disable by category': 'カテゴリ別無効化',
    'Search package': 'パッケージ検索', 'Restore / undo': '復元 / 取消',
    'List disabled': '無効化一覧', 'Tools & profile': 'ツール&プロファイル',
    'Reboot device': '端末再起動', 'Preset profiles': 'プリセット',
    'Export report': 'レポート出力', 'Export profile': 'プロファイル出力',
    'Import profile': 'プロファイル取込', 'Verify backup': 'バックアップ確認',
    'Health check': '状態確認', 'Keep list': '保持リスト', 'Permission audit': '権限監査',
    'Theme / colours': 'テーマ/色', 'Setup wizard': '設定ガイド', 'Welcome': 'ようこそ',
    'Disabled packages': '無効化パッケージ', 'Log': 'ログ',
    'Disable safe bloatware': '安全な不要アプリ無効化',
    'Disable caution list': 'CAUTION一覧無効化', 'Result card': '結果カード',
    'Language / Bahasa': '言語 / Language', 'Large text mode': '大きい文字',
    'Set up Shizuku': 'Shizuku設定', 'Set up Shizuku for Termux': 'Termux用Shizuku設定',
    'Pre-flight check': '事前確認', 'Keep list manager': '保持リスト管理',
    'Unknown system apps': '不明システムアプリ',
    'Check re-enabled packages (after OTA)': '再有効化確認(OTA後)',
    'SCAN SUMMARY': 'スキャン概要', 'Safe packages': 'SAFEパッケージ',
    'Caution packages': 'CAUTIONパッケージ', 'Search selection': '検索選択',
    'Permission audit selection': '権限監査選択', 'Imported profile': '取込プロファイル',
    'Re-disable after OTA': 'OTA後再無効化', 'Ads & Analytics': '広告&解析',
    'Google Extras': 'Google追加機能', 'Social & Partner Preloads': 'SNS&提携プリインストール',
    'Microsoft & Sponsors': 'Microsoft&提供元',
    'Financing (paid off only)': '分割払い(完済のみ)', 'OEM Extras': 'OEM追加機能',
    'Undo last session': '前回分を取消', 'App details': 'アプリ情報', 'Preset': 'プリセット',
}
TITLE_ZH = {
    'Scan packages': '扫描应用', 'Disable SAFE': '停用 SAFE',
    'Disable CAUTION': '停用 CAUTION', 'Disable by category': '按类停用',
    'Search package': '搜索应用', 'Restore / undo': '恢复/撤销', 'List disabled': '已停用列表',
    'Tools & profile': '工具与配置', 'Reboot device': '重启设备',
    'Preset profiles': '预设方案', 'Export report': '导出报告', 'Export profile': '导出配置',
    'Import profile': '导入配置', 'Verify backup': '验证备份', 'Health check': '健康检查',
    'Keep list': '保留名单', 'Permission audit': '权限审计', 'Theme / colours': '主题/颜色',
    'Setup wizard': '设置向导', 'Welcome': '欢迎', 'Disabled packages': '已停用包',
    'Log': '日志', 'Disable safe bloatware': '停用安全预装',
    'Disable caution list': '停用谨慎名单', 'Result card': '结果卡片',
    'Language / Bahasa': '语言 / Language', 'Large text mode': '大字模式',
    'Set up Shizuku': '设置 Shizuku', 'Set up Shizuku for Termux': '为 Termux 设置 Shizuku',
    'Pre-flight check': '预检', 'Keep list manager': '保留名单管理',
    'Unknown system apps': '未知系统应用',
    'Check re-enabled packages (after OTA)': '检查恢复的应用(OTA 后)',
    'SCAN SUMMARY': '扫描摘要', 'Safe packages': '安全应用', 'Caution packages': '谨慎应用',
    'Search selection': '搜索所选', 'Permission audit selection': '权限审计所选',
    'Imported profile': '导入的配置', 'Re-disable after OTA': 'OTA 后再停用',
    'Ads & Analytics': '广告与分析', 'Google Extras': 'Google 附加',
    'Social & Partner Preloads': '社交与预装', 'Microsoft & Sponsors': 'Microsoft 与赞助',
    'Financing (paid off only)': '分期(仅已还清)', 'OEM Extras': 'OEM 附加',
    'Undo last session': '撤销上次会话', 'App details': '应用详情', 'Preset': '预设',
}
TITLE_TR = {"id": TITLE_ID, "ko": TITLE_KO, "ja": TITLE_JA, "zh": TITLE_ZH}
LANG = "en"
LARGE_TEXT = False
ANIM_PREF = True
_ANIM_EXPLICIT = False
MASCOT_STYLES = ("cat", "bunny", "robot", "owl", "wolf",
                 "dragon", "panda", "ghost", "skull", "penguin",
                 "alien", "ninja", "bug", "hacker", "terminal",
                 "fox", "frog", "bear", "octopus", "rocket",
                 "off")
BANNER_STYLES = ("rounded", "block", "minimal", "cute")
PROGRESS_STYLES = ("block", "heart", "star", "arrow", "wave")
MASCOT_STYLE = "cat"
BANNER_STYLE = "rounded"
PROGRESS_STYLE = "block"
AUTO_THEME = False
FOCUS_MODE = False
DENSITY_STYLES = ("compact", "normal", "comfy")
FRAME_STYLES = ("rounded", "double", "minimal", "none")
UI_DENSITY = "normal"
FRAME_STYLE = "rounded"
LAST_MENU = ""
THEME_COLORS = THEMES["default"]
_banner_seen = False
_dashboard_seen = False
_last_header = ""


def T(key, **fmt):
    text = STRINGS.get(LANG, STRINGS["en"]).get(key, STRINGS["en"].get(key, key))
    return text.format(**fmt) if fmt else text


def tr_title(title):
    titles = TITLE_TR.get(LANG)
    if not titles:
        return title
    m = re.match(r"Preview - (\d+) packages$", title)
    if m:
        return T("preview", n=m.group(1))
    m = re.match(r"Will disable (\d+) package\(s\)$", title)
    if m:
        return T("will_disable", n=m.group(1))
    m = re.match(r"(.+) - (\d+) packages$", title)
    if m:
        return f"{titles.get(m.group(1), m.group(1))} - {m.group(2)} {T('packages')}"
    m = re.match(r"Preset: (\w+)$", title)
    if m:
        return f"{titles.get('Preset', 'Preset')}: {m.group(1)}"
    m = re.match(r"App details - (.+)$", title)
    if m:
        return f"{titles.get('App details', 'App details')} - {m.group(1)}"
    return titles.get(title, title)


def cat_name(cat):
    keys = {"Ads & Analytics": "cat_ads", "Google Extras": "cat_google",
            "Social & Partner Preloads": "cat_social",
            "Microsoft & Sponsors": "cat_microsoft",
            "Financing (paid off only)": "cat_financing",
            "OEM Extras": "cat_oem"}
    return T(keys[cat]) if cat in keys else cat


def tr_reason(reason):
    if reason == "default app":
        return T("default_app")
    if reason == "keep list":
        return T("keep_list")
    if reason == "accessibility service in use":
        return T("accessibility_in_use")
    m = re.match(r"last (.+) app$", reason or "")
    if m:
        return T("last_app", group=m.group(1))
    return reason


def apply_ui_prefs(lang=None, large=None, anim=None, persist=False,
                   mascot=None, banner_style=None, progress_style=None,
                   auto_theme=None, focus=None, density=None, frame=None):
    global LANG, LARGE_TEXT, ANIM_PREF, MASCOT_STYLE, BANNER_STYLE
    global PROGRESS_STYLE, AUTO_THEME, FOCUS_MODE, UI_DENSITY, FRAME_STYLE
    global LAST_MENU, _ANIM_EXPLICIT
    config = read_ui_config()
    valid_langs = ("en", "id", "ko", "ja", "zh")
    chosen = None
    for candidate in (lang, os.environ.get("DEBLOAT_LANG"),
                      config.get("lang"), "en"):
        if candidate and str(candidate).lower() in valid_langs:
            chosen = str(candidate).lower()
            break
    LANG = chosen or "en"
    if large is None:
        large = str(config.get("large_text") or "").lower() in ("1", "true", "yes", "on")
    LARGE_TEXT = bool(large)
    if anim is None and _ANIM_EXPLICIT:
        anim = ANIM_PREF
    elif anim is None:
        anim = str(config.get("animations") or "").lower() not in ("0", "false", "no", "off")
    else:
        _ANIM_EXPLICIT = True
    ANIM_PREF = bool(anim)
    if mascot is None:
        mascot = str(config.get("mascot") or "cat").lower()
    mascot = str(mascot).lower()
    MASCOT_STYLE = mascot if mascot in MASCOT_STYLES else "cat"
    if banner_style is None:
        banner_style = str(config.get("banner_style") or "rounded").lower()
    banner_style = str(banner_style).lower()
    BANNER_STYLE = (banner_style if banner_style in BANNER_STYLES
                    else "rounded")
    if progress_style is None:
        progress_style = str(config.get("progress_style") or "block").lower()
    progress_style = str(progress_style).lower()
    PROGRESS_STYLE = (progress_style
                      if progress_style in PROGRESS_STYLES else "block")
    if auto_theme is None:
        auto_theme = str(config.get("auto_theme") or "").lower() in ("1", "true", "yes", "on")
    AUTO_THEME = bool(auto_theme)
    if focus is None:
        focus = str(config.get("focus_mode") or "").lower() in ("1", "true", "yes", "on")
    FOCUS_MODE = bool(focus)
    if density is None:
        density = str(config.get("ui_density") or "normal").lower()
    density = str(density).lower()
    UI_DENSITY = density if density in DENSITY_STYLES else "normal"
    if frame is None:
        frame = str(config.get("frame_style") or "rounded").lower()
    frame = str(frame).lower()
    FRAME_STYLE = frame if frame in FRAME_STYLES else "rounded"
    LAST_MENU = str(config.get("last_menu") or "")
    saved = True
    if persist:
        updates = {}
        if lang is not None or not os.environ.get("DEBLOAT_LANG"):
            updates["lang"] = LANG
        if anim is not None or not _ANIM_EXPLICIT:
            updates["animations"] = 1 if ANIM_PREF else 0
        saved = write_ui_config(large_text=1 if LARGE_TEXT else 0,
                        mascot=MASCOT_STYLE, banner_style=BANNER_STYLE,
                        progress_style=PROGRESS_STYLE,
                        auto_theme=1 if AUTO_THEME else 0,
                        focus_mode=1 if FOCUS_MODE else 0,
                        ui_density=UI_DENSITY, frame_style=FRAME_STYLE,
                        last_menu=LAST_MENU, **updates)
    return saved


def auto_theme_name(hour=None):
    if hour is None:
        hour = datetime.now().hour
    if 5 <= hour < 12:
        return "sakura-milk"
    if 12 <= hour < 18:
        return "mint-candy"
    if 18 <= hour < 22:
        return "twilight"
    return "cyberpunk"


def time_greeting(hour=None):
    if hour is None:
        hour = datetime.now().hour
    if 5 <= hour < 11:
        return T("greet_morning")
    if 11 <= hour < 15:
        return T("greet_afternoon")
    if 15 <= hour < 18:
        return T("greet_evening")
    return T("greet_night")


def _env_no_anim():
    return os.environ.get("DEBLOAT_NO_ANIM", "").strip().lower() in (
        "1", "true", "yes", "on")


def anim_enabled():
    return (ANIM_PREF and USE_COLOR and CURRENT_THEME != "mono"
            and sys.stdout.isatty() and not _env_no_anim())


def _anim_sleep(seconds):
    if seconds <= 0 or not anim_enabled():
        return False
    if LARGE_TEXT:
        seconds *= 0.6
    deadline = time.time() + seconds
    if sys.stdin.isatty():
        try:
            import select
            import termios
            fd = sys.stdin.fileno()
            saved = termios.tcgetattr(fd)
            mode = termios.tcgetattr(fd)
            mode[3] &= ~(termios.ICANON | termios.ECHO)
            mode[6][termios.VMIN] = 0
            mode[6][termios.VTIME] = 0
            try:
                termios.tcsetattr(fd, termios.TCSANOW, mode)
                while True:
                    left = deadline - time.time()
                    if left <= 0:
                        return False
                    ready, _, _ = select.select([fd], [], [], left)
                    if not ready:
                        return False
                    data = os.read(fd, 1)
                    if not data:
                        return False
                    _pending_bytes.extend(data)
                    return True
            finally:
                termios.tcsetattr(fd, termios.TCSANOW, saved)
        except Exception:
            pass
    time.sleep(max(0.0, deadline - time.time()))
    return False


def _rel_lum(rgb):
    def channel(value):
        value = value / 255
        if value <= 0.03928:
            return value / 12.92
        return ((value + 0.055) / 1.055) ** 2.4
    return (0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1])
            + 0.0722 * channel(rgb[2]))


def _vivid(rgb, light=0.68, sat=0.72, force=False):
    if CURRENT_THEME == "mono" and not force:
        return tuple(int(c) for c in rgb)
    hue, lum, sat_now = colorsys.rgb_to_hls(
        rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
    lum = min(max(lum, light - 0.03), light + 0.07)
    sat_now = max(sat_now, sat)
    floor = max(0.30, (light - 0.60) * 2.2)
    while lum < 0.92:
        red, green, blue = colorsys.hls_to_rgb(hue, lum, sat_now)
        out = (round(red * 255), round(green * 255), round(blue * 255))
        if _rel_lum(out) >= floor:
            return out
        lum += 0.02
    red, green, blue = colorsys.hls_to_rgb(hue, lum, sat_now)
    return (round(red * 255), round(green * 255), round(blue * 255))


def apply_theme(name):
    global GRADIENT_PAIR, CURRENT_THEME, THEME_COLORS
    name = (name or "default").lower()
    if name not in THEMES:
        name = "default"
    CURRENT_THEME = name
    primary, mid, secondary = THEMES[name]
    if USE_COLOR:
        def blend(a, b, amount):
            return tuple(int(a[i] + (b[i] - a[i]) * amount)
                         for i in range(3))
        def fg(rgb):
            return "\033[38;2;%d;%d;%dm" % rgb
        primary = _vivid(primary, 0.68, 0.78)
        mid = _vivid(mid, 0.68, 0.78)
        secondary = _vivid(secondary, 0.68, 0.78)
        C.CYAN = fg(primary)
        C.BLUE = fg(mid)
        C.PURPLE = fg(secondary)
        if name == "mono":
            C.WHITE = fg(blend(primary, (255, 255, 255), 0.58))
            C.GRAY = fg(blend(secondary, (165, 180, 198), 0.42))
        else:
            C.WHITE = fg(_vivid(blend(primary, (255, 255, 255), 0.42),
                                0.86, 0.55))
            C.GRAY = fg(_vivid(secondary, 0.76, 0.70))
        C.GREEN = fg(_vivid(blend((74, 222, 128), primary, 0.22),
                            0.70, 0.78))
        C.YELLOW = fg(_vivid(blend((250, 204, 21), mid, 0.18),
                             0.72, 0.85))
        C.RED = fg(_vivid(blend((248, 113, 113), secondary, 0.15),
                          0.72, 0.80))
    THEME_COLORS = (primary, mid, secondary)
    GRADIENT_PAIR = (primary, secondary)
    return name


_env_theme = str(os.environ.get("DEBLOAT_THEME") or "").lower()
_saved_theme = str(read_ui_config().get("theme") or "").lower()
apply_theme(_env_theme if _env_theme in THEMES else
            _saved_theme if _saved_theme in THEMES else "default")
apply_ui_prefs()
if AUTO_THEME and _env_theme not in THEMES:
    apply_theme(auto_theme_name())


def _stops_color(stops, t):
    if len(stops) == 1:
        return stops[0]
    pos = max(0.0, min(1.0, t)) * (len(stops) - 1)
    seg = min(len(stops) - 2, int(pos))
    local = pos - seg
    a, b = stops[seg], stops[seg + 1]
    return tuple(int(a[i] + (b[i] - a[i]) * local) for i in range(3))


def _stops_gradient(text, stops):
    if not USE_COLOR or not text:
        return text
    if len(text) < 2:
        return f"{_rgb(*_vivid(stops[0], 0.70, 0.72))}{text}{C.RESET}"
    out = []
    for i, ch in enumerate(text):
        rgb = _vivid(_stops_color(stops, i / (len(text) - 1)), 0.70, 0.72)
        out.append(f"{_rgb(*rgb)}{ch}")
    return "".join(out) + C.RESET


def gradient(text, start=None, end=None):
    if start is None and CURRENT_THEME in THEME_STOPS:
        return _stops_gradient(text, THEME_STOPS[CURRENT_THEME])
    if start is None:
        start, end = GRADIENT_PAIR
    if not USE_COLOR or not text:
        return text
    if len(text) < 2:
        return f"{_rgb(*_vivid(start, 0.70, 0.72))}{text}{C.RESET}"
    out = []
    for i, ch in enumerate(text):
        t = i / (len(text) - 1)
        rgb = _vivid(tuple(int(start[j] + (end[j] - start[j]) * t)
                           for j in range(3)), 0.70, 0.72)
        out.append(f"{_rgb(*rgb)}{ch}")
    return "".join(out) + C.RESET


def _char_width(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _text_width(text):
    return sum(_char_width(ch) for ch in str(text))


def _visible(text):
    return _text_width(ANSI_RE.sub("", str(text)))


_CLOSING_PUNCT = "。、！？：；）」』】〉》,.!?;:%)]}"
_OPENING_PUNCT = "（「『【〈《([{"
def _cut_at(text, room):
    cut = 0
    cut_w = 0
    for ch in text:
        if cut_w + _char_width(ch) > room:
            break
        cut_w += _char_width(ch)
        cut += 1
    if 0 < cut < len(text):
        head = text[:cut]
        for sep in ("/", "|", ".", "_", "-"):
            at = head.rfind(sep)
            if at >= max(2, cut // 2):
                return at + 1
    return cut


def _wrap_text(text, width):
    width = max(4, width)
    lines = []
    for para in str(text).split("\n"):
        units = []
        word = ""
        for ch in para:
            if ch == " ":
                if word:
                    units.append(word)
                    word = ""
                units.append(" ")
            elif ch in _CLOSING_PUNCT and (word or units):
                if word:
                    word += ch
                elif units[-1] == " ":
                    units.append(ch)
                else:
                    units[-1] += ch
            elif _char_width(ch) == 2:
                if word and all(c in _OPENING_PUNCT for c in word):
                    units.append(word + ch)
                    word = ""
                elif word:
                    units.append(word)
                    word = ""
                    units.append(ch)
                elif units and all(c in _OPENING_PUNCT
                                   for c in units[-1]):
                    units[-1] += ch
                else:
                    units.append(ch)
            elif not word and units and all(
                    c in _OPENING_PUNCT for c in units[-1]):
                units[-1] += ch
            else:
                word += ch
        if word:
            units.append(word)
        split_units = []
        for unit in units:
            while "|" in unit and not unit.endswith("|"):
                at = unit.index("|") + 1
                split_units.append(unit[:at])
                unit = unit[at:]
            if unit:
                split_units.append(unit)
        units = split_units
        line = ""
        line_w = 0
        for unit in units:
            unit_w = _text_width(unit)
            if unit == " " and not line:
                continue
            if line and line_w + unit_w > width:
                lines.append(line.rstrip())
                line = "" if unit == " " else unit
                line_w = 0 if unit == " " else unit_w
                while line_w > width:
                    cut = _cut_at(line, width)
                    if cut == 0:
                        break
                    lines.append(line[:cut])
                    line = line[cut:]
                    line_w = _text_width(line)
            else:
                while unit_w > width - line_w and unit != " ":
                    room = width - line_w
                    cut = _cut_at(unit, room)
                    if cut == 0:
                        break
                    lines.append((line + unit[:cut]).rstrip())
                    unit = unit[cut:]
                    unit_w = _text_width(unit)
                    line = ""
                    line_w = 0
                line += unit
                line_w += unit_w
        lines.append(line.rstrip())
    return lines or [""]


def _wrap_ansi(text, width, indent=""):
    width = max(4, width)
    text = str(text)
    if _visible(text) <= width:
        return [text]
    tokens = []
    i = 0
    pending = ""
    while i < len(text):
        m = ANSI_RE.match(text, i)
        if m:
            pending += m.group(0)
            i = m.end()
            continue
        ch = text[i]
        i += 1
        if ch == " ":
            tokens.append((pending, " "))
            pending = ""
        elif _char_width(ch) == 2:
            tokens.append((pending, ch))
            pending = ""
        elif tokens and tokens[-1][1] not in (" ",) and \
                _char_width(tokens[-1][1][-1]) == 1 and \
                not pending.endswith(C.RESET if C.RESET else "\0"):
            tokens[-1] = (tokens[-1][0], tokens[-1][1] + ch)
            if pending:
                tokens[-1] = (tokens[-1][0] + pending, tokens[-1][1])
                pending = ""
        else:
            tokens.append((pending, ch))
            pending = ""
    if pending:
        tokens.append((pending, ""))
    merged = []
    for codes, word in tokens:
        if word and all(c in _CLOSING_PUNCT for c in word) and merged \
                and merged[-1][1] not in ("", " "):
            merged[-1] = (merged[-1][0], merged[-1][1] + word)
            continue
        if merged and merged[-1][1] and all(
                c in _OPENING_PUNCT for c in merged[-1][1]) \
                and word not in ("", " "):
            merged[-1] = (merged[-1][0], merged[-1][1] + word)
            continue
        merged.append((codes, word))
    tokens = []
    for codes, word in merged:
        while "|" in word and not word.endswith("|"):
            at = word.index("|") + 1
            tokens.append((codes, word[:at]))
            codes, word = "", word[at:]
        if word or codes:
            tokens.append((codes, word))
    lines = []
    plain_lead = ANSI_RE.sub("", text)
    lead = plain_lead[:len(plain_lead) - len(plain_lead.lstrip(" "))]
    line = lead if _visible(lead) < width else ""
    line_w = _visible(line)
    active = ""
    lead_left = len(line)
    for codes, word in tokens:
        if codes and word == " " and lead_left:
            line += codes
        if word == " " and lead_left:
            lead_left -= 1
            if codes:
                active = codes if C.RESET and codes.endswith(C.RESET) else active + codes
            continue
        if codes:
            active = codes if C.RESET and codes.endswith(C.RESET) else active + codes
        word_w = _text_width(word)
        if word == " ":
            if line and line_w < width:
                line += codes + " "
                line_w += 1
            continue
        if line_w and line_w + word_w > width:
            lines.append(line.rstrip())
            line = indent + active
            line_w = _visible(indent)
        while word_w > width - line_w:
            room = max(1, width - line_w)
            cut = _cut_at(word, room)
            if cut == 0:
                break
            lines.append((line + codes + word[:cut]).rstrip()
                         + (C.RESET if C.RESET else ""))
            word = word[cut:]
            word_w = _text_width(word)
            codes = active
            line = indent + active
            line_w = _visible(indent)
        line += codes + word
        line_w += word_w
    if line.strip() or not lines:
        lines.append(line.rstrip())
    return lines


def _wrap_package(pkg, width):
    width = max(8, width)
    if _visible(pkg) <= width:
        return [pkg]
    parts = pkg.split(".")
    lines = []
    line = ""
    for part in parts:
        piece = part if not line else "." + part
        if line and _visible(line) + _visible(piece) > width:
            lines.append(line)
            line = "." + part
            while _visible(line) > width:
                lines.append(line[:width])
                line = line[width:]
        else:
            line += piece
    if line:
        lines.append(line)
    return lines


def _leading_indent(text, cap=12):
    plain = ANSI_RE.sub("", str(text))
    indent = plain[:len(plain) - len(plain.lstrip())]
    return indent if _visible(indent) <= cap else "  "


def _pad(text, width):
    return text + " " * max(0, width - _visible(text))


def _ansi_rgb(color):
    m = re.search(r"38;2;(\d+);(\d+);(\d+)", color or "")
    return tuple(int(x) for x in m.groups()) if m else None


def _bg(rgb):
    if not USE_COLOR or not rgb:
        return ""
    return f"\033[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def _contrast_fg(rgb):
    if not USE_COLOR or not rgb:
        return ""
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    if lum >= 120:
        return "\033[38;2;17;24;39m"
    return "\033[38;2;248;250;252m"


def _chip(key, color, highlight=False):
    text = f"[ {str(key):>2} ]"
    if not USE_COLOR:
        return text
    rgb = (250, 204, 21) if highlight else _ansi_rgb(color)
    if not rgb:
        return f"{color}{C.BOLD}{text}{C.RESET}"
    return f"{_bg(rgb)}{_contrast_fg(rgb)}{C.BOLD}{text}{C.RESET}"


def _pill(text, color=None, filled=False, compact=False):
    label = f"({text})" if compact else f"( {text} )"
    if not USE_COLOR:
        return label
    rgb = _ansi_rgb(color) if color else THEME_COLORS[0]
    if filled and rgb:
        return f"{_bg(rgb)}{_contrast_fg(rgb)}{C.BOLD}{label}{C.RESET}"
    return f"{color or C.CYAN}{C.BOLD}{label}{C.RESET}"


def _rail(color=None):
    vert = _frame_chars()[5] or " "
    return f"{color or C.CYAN}{C.BOLD}{vert}{C.RESET}"


def _tint(color, amount=0.34):
    rgb = _ansi_rgb(color)
    if not USE_COLOR or not rgb:
        return color or C.WHITE
    mixed = tuple(int(rgb[i] + (255 - rgb[i]) * amount) for i in range(3))
    return "\033[38;2;%d;%d;%dm" % _vivid(mixed, 0.80, 0.62)


def _ensure_color(text, color=None):
    if not USE_COLOR:
        return text
    color = color or C.WHITE
    parts = str(text).split(C.RESET)
    out = []
    for i, part in enumerate(parts):
        if part.strip("\n\r "):
            stripped = part.lstrip(" ")
            out.append(part[:len(part) - len(stripped)] + color + stripped)
        else:
            out.append(part)
        if i < len(parts) - 1:
            out.append(C.RESET)
    return "".join(out)


def _fade_text(text):
    if not USE_COLOR or len(text) < 4:
        return gradient(text)
    cut = max(2, int(len(text) * 0.62))
    return gradient(text[:cut]) + f"{C.DIM}{C.GRAY}{text[cut:]}{C.RESET}"


def clear():
    global _progress_open
    _progress_open = False
    refresh_width()
    if sys.stdout.isatty():
        print("\033[2J\033[3J\033[H", end="", flush=True)


def rule(char=None, title=""):
    char = char or _frame_chars()[4]
    if title and _visible(title) + 4 > WIDTH:
        for line in _wrap_text(title, WIDTH):
            print(_fade_text(line))
        print(_fade_text(char * WIDTH))
        return
    if title:
        label = f"{char * 2} {title} "
        line = label + char * max(0, WIDTH - _visible(label))
    else:
        line = char * WIDTH
    print(_fade_text(line))


def _bar_parts(filled, width, phase=0.0):
    filled = max(0, min(width, filled))
    if PROGRESS_STYLE == "heart":
        units = max(2, width // 2)
        done_units = round(units * filled / max(1, width))
        return ("<3" * done_units, ".." * (units - done_units), "")
    if PROGRESS_STYLE == "star":
        return ("*" * filled, "." * (width - filled), "*")
    if PROGRESS_STYLE == "arrow":
        return ("=" * filled, "-" * (width - filled), ">")
    if PROGRESS_STYLE == "wave":
        return ("~" * filled, "-" * (width - filled), ">")
    return ("#" * filled, "-" * (width - filled), ">")


def meter(pct, width=10):
    try:
        pct = max(0, min(100, int(pct)))
    except Exception:
        return "[" + "-" * width + "]"
    filled = round(width * pct / 100)
    done_bar, rest_bar, _ = _bar_parts(filled, width)
    return (f"{C.CYAN}{C.BOLD}[{C.RESET}{gradient(done_bar)}"
            f"{C.GRAY}{rest_bar}{C.RESET}{C.CYAN}{C.BOLD}]{C.RESET}")


def _center(text):
    lines = _wrap_ansi(text, WIDTH)
    return "\n".join(
        " " * max(0, (WIDTH - _visible(line)) // 2) + line
        for line in lines)


MASCOT_FACES = {
    "cat": {"happy": "(=^w^=)", "sleepy": "(=-.-=)z",
            "surprised": "(=O.O=)!", "celebrate": "\\(=^w^=)/",
            "blink": "(=-w-=)"},
    "bunny": {"happy": "(\\_/) (o.o)", "sleepy": "(\\_/) (-.-)z",
              "surprised": "(\\_/) (O.O)!", "celebrate": "\\(o.o)/",
              "blink": "(\\_/) (-.-)"},
    "robot": {"happy": "[o_o]", "sleepy": "[-_-]z",
              "surprised": "[O_O]!", "celebrate": "\\[o_o]/",
              "blink": "[-_-]"},
    "owl": {"happy": "{o,o}", "sleepy": "{-,-}z",
            "surprised": "{O,O}!", "celebrate": "\\{o,o}/",
            "blink": "{-,o}"},
    "wolf": {"happy": "/o.o\\", "sleepy": "/-.-\\z",
             "surprised": "/O.O\\!", "celebrate": "\\/o.o\\/",
             "blink": "/-.-\\"},
    "dragon": {"happy": "<o.o>", "sleepy": "<-.- >z",
               "surprised": "<O.O>!", "celebrate": "\\<o.o>/",
               "blink": "<-.- >"},
    "panda": {"happy": "(o.o)", "sleepy": "(-.-)z",
              "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
              "blink": "(-.-)"},
    "ghost": {"happy": "~o.o~", "sleepy": "~-.-~z",
              "surprised": "~O.O~!", "celebrate": "\\~o.o~/",
              "blink": "~-.-~"},
    "skull": {"happy": "[x_x]", "sleepy": "[x_x]z",
              "surprised": "[O_O]!", "celebrate": "\\[x_x]/",
              "blink": "[-_-]"},
    "penguin": {"happy": "(o.o)", "sleepy": "(-.-)z",
                "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
                "blink": "(-.-)"},
    "alien": {"happy": "{o_o}", "sleepy": "{-_-}z",
              "surprised": "{O_O}!", "celebrate": "\\{o_o}/",
              "blink": "{-_-}"},
    "ninja": {"happy": "[o_o]", "sleepy": "[-_-]z",
              "surprised": "[O_O]!", "celebrate": "\\[o_o]/",
              "blink": "[-_-]"},
    "bug": {"happy": "/o.o\\", "sleepy": "/-.-\\z",
            "surprised": "/O.O\\!", "celebrate": "\\/o.o\\/",
            "blink": "/-.-\\"},
    "hacker": {"happy": "(o_o)", "sleepy": "(-_-)z",
               "surprised": "(O_O)!", "celebrate": "\\(o_o)/",
               "blink": "(-_-)"},
    "terminal": {"happy": "[>_]", "sleepy": "[>_]z",
                 "surprised": "[>O]!", "celebrate": "\\[>_]/",
                 "blink": "[>-]"},
    "fox": {"happy": "/o.o\\", "sleepy": "/-.-\\z",
            "surprised": "/O.O\\!", "celebrate": "\\/o.o\\/",
            "blink": "/-.-\\"},
    "frog": {"happy": "(o.o)", "sleepy": "(-.-)z",
             "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
             "blink": "(-.-)"},
    "bear": {"happy": "(o.o)", "sleepy": "(-.-)z",
             "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
             "blink": "(-.-)"},
    "octopus": {"happy": "(o.o)", "sleepy": "(-.-)z",
                "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
                "blink": "(-.-)"},
    "rocket": {"happy": "(o.o)", "sleepy": "(-.-)z",
               "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
               "blink": "(-.-)"},
}


def mascot_face(expression="happy"):
    faces = MASCOT_FACES.get(MASCOT_STYLE)
    if not faces:
        return ""
    return faces.get(expression, faces["happy"])


def mascot_text(expression="happy", speech_key=None):
    speech = T(speech_key) if speech_key else ""
    texts = [(speech, C.GRAY)] if speech else []
    return "\n".join(mascot_rows(expression, texts, WIDTH))


MASCOT_BOX_W = 9
MASCOT_ART = {
    "cat": ("  /\\_/\\  ", "  > ^ <  "),
    "bunny": ("  (\\_/)  ", "  (> <)  "),
    "robot": ("   ___   ", "  |___|  "),
    "owl": ("  /\\_/\\  ", "  > v <  "),
    "wolf": ("  /\\_/\\  ", "  \\___/  "),
    "dragon": ("  /\\^/\\  ", "  \\vvv/  "),
    "panda": ("  ()_()  ", "  > w <  "),
    "ghost": ("   ___   ", "  ~~~~~  "),
    "skull": ("   ___   ", "  |_|_|  "),
    "penguin": ("   .--.  ", "  <(  )> "),
    "alien": ("   ___   ", "  \\___/  "),
    "ninja": ("  _____  ", "  |###|  "),
    "bug": ("  \\ | /  ", "  /_|_\\  "),
    "hacker": ("   ___   ", "  /___\\  "),
    "terminal": ("  _____  ", "  |___|  "),
    "fox": ("  /\\_/\\  ", "  \\ v /  "),
    "frog": ("  @   @  ", "  >___<  "),
    "bear": ("  ()_()  ", "  > w <  "),
    "octopus": ("   ___   ", "  /|/|\\  "),
    "rocket": ("    ^    ", "  /___\\  "),
}
MASCOT_ART_FACES = {
    "cat": {"happy": "(=^w^=)", "sleepy": "(=-.-=)z",
            "surprised": "(=O.O=)!", "celebrate": "\\(=^w^=)/",
            "blink": "(=-w-=)"},
    "bunny": {"happy": "(o.o)", "sleepy": "(-.-)z",
              "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
              "blink": "(-.-)"},
    "robot": {"happy": "[o_o]", "sleepy": "[-_-]z",
              "surprised": "[O_O]!", "celebrate": "\\[o_o]/",
              "blink": "[-_-]"},
    "owl": {"happy": "{o,o}", "sleepy": "{-,-}z",
            "surprised": "{O,O}!", "celebrate": "\\{o,o}/",
            "blink": "{-,o}"},
    "wolf": {"happy": "/o.o\\", "sleepy": "/-.-\\z",
             "surprised": "/O.O\\!", "celebrate": "\\/o.o\\/",
             "blink": "/-.-\\"},
    "dragon": {"happy": "<o.o>", "sleepy": "<-.- >z",
               "surprised": "<O.O>!", "celebrate": "\\<o.o>/",
               "blink": "<-.- >"},
    "panda": {"happy": "(o.o)", "sleepy": "(-.-)z",
              "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
              "blink": "(-.-)"},
    "ghost": {"happy": "~o.o~", "sleepy": "~-.-~z",
              "surprised": "~O.O~!", "celebrate": "\\~o.o~/",
              "blink": "~-.-~"},
    "skull": {"happy": "[x_x]", "sleepy": "[x_x]z",
              "surprised": "[O_O]!", "celebrate": "\\[x_x]/",
              "blink": "[-_-]"},
    "penguin": {"happy": "(o.o)", "sleepy": "(-.-)z",
                "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
                "blink": "(-.-)"},
    "alien": {"happy": "{o_o}", "sleepy": "{-_-}z",
              "surprised": "{O_O}!", "celebrate": "\\{o_o}/",
              "blink": "{-_-}"},
    "ninja": {"happy": "[o_o]", "sleepy": "[-_-]z",
              "surprised": "[O_O]!", "celebrate": "\\[o_o]/",
              "blink": "[-_-]"},
    "bug": {"happy": "/o.o\\", "sleepy": "/-.-\\z",
            "surprised": "/O.O\\!", "celebrate": "\\/o.o\\/",
            "blink": "/-.-\\"},
    "hacker": {"happy": "(o_o)", "sleepy": "(-_-)z",
               "surprised": "(O_O)!", "celebrate": "\\(o_o)/",
               "blink": "(-_-)"},
    "terminal": {"happy": "[>_]", "sleepy": "[>_]z",
                 "surprised": "[>O]!", "celebrate": "\\[>_]/",
                 "blink": "[>-]"},
    "fox": {"happy": "/o.o\\", "sleepy": "/-.-\\z",
            "surprised": "/O.O\\!", "celebrate": "\\/o.o\\/",
            "blink": "/-.-\\"},
    "frog": {"happy": "(o.o)", "sleepy": "(-.-)z",
             "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
             "blink": "(-.-)"},
    "bear": {"happy": "(o.o)", "sleepy": "(-.-)z",
             "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
             "blink": "(-.-)"},
    "octopus": {"happy": "(o.o)", "sleepy": "(-.-)z",
                "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
                "blink": "(-.-)"},
    "rocket": {"happy": "(o.o)", "sleepy": "(-.-)z",
               "surprised": "(O.O)!", "celebrate": "\\(o.o)/",
               "blink": "(-.-)"},
}


def _mascot_center(text):
    gap = max(0, MASCOT_BOX_W - _visible(text))
    left = gap // 2
    return " " * left + text + " " * (gap - left)


def mascot_art(expression="happy"):
    art = MASCOT_ART.get(MASCOT_STYLE)
    if not art:
        return []
    faces = MASCOT_ART_FACES.get(MASCOT_STYLE, {})
    face = faces.get(expression, faces.get("happy", ""))
    return [art[0], _mascot_center(face), art[1]]


def mascot_rows(expression="happy", texts=(), width=None):
    width = WIDTH if width is None else width
    art = mascot_art(expression)
    col = max(8, width - MASCOT_BOX_W - 2) if art else max(8, width)
    lines = []
    for plain, style in texts:
        if not plain:
            continue
        for line in _wrap_text(plain, col):
            if callable(style):
                lines.append(style(line))
            else:
                lines.append(f"{style}{line}{C.RESET}")
    if not art:
        return lines
    rows = []
    for i in range(max(len(art), len(lines))):
        left = art[i] if i < len(art) else " " * MASCOT_BOX_W
        if i < len(lines):
            rows.append(f"{C.BOLD}{gradient(left)}{C.RESET}  {lines[i]}")
        else:
            rows.append(f"{C.BOLD}{gradient(left.rstrip())}{C.RESET}")
    return rows


def print_mascot(expression="happy", speech_key=None, center=True):
    if FOCUS_MODE or MASCOT_STYLE == "off":
        return
    speech = T(speech_key) if speech_key else ""
    texts = [(speech, C.GRAY)] if speech else []
    indent = 0 if center else 2
    rows = mascot_rows(expression, texts, WIDTH - indent)
    if not rows:
        return
    block_w = max(_visible(row) for row in rows)
    pad = max(0, (WIDTH - block_w) // 2) if center else indent
    for row in rows:
        print(" " * pad + row)


def _banner_title():
    title = "ANDROID DEBLOATER"
    if BANNER_STYLE == "block":
        return f"[ {title} ]" if WIDTH >= 34 else f"[{title}]"
    if BANNER_STYLE == "cute":
        return f"<3 {title} <3" if WIDTH >= 42 else f"<3 {title}"
    if BANNER_STYLE == "minimal":
        return title
    return f"( {title} )" if WIDTH >= 34 else f"({title})"


def banner():
    global _banner_seen
    clear()
    if FOCUS_MODE:
        if MASCOT_STYLE != "off":
            for row in mascot_rows(
                    "happy",
                    [("ANDROID DEBLOATER",
                      lambda line: f"{C.BOLD}{gradient(line)}{C.RESET}"),
                     (f"( v{VERSION} )",
                      lambda line: _pill("v" + VERSION, C.PURPLE,
                                         filled=True))],
                    WIDTH - 2):
                print(f"{_rail(C.CYAN)} {row}")
        else:
            head = (f"{_rail(C.CYAN)} {C.BOLD}{gradient(_banner_title())}"
                    f"{C.RESET} {_pill('v' + VERSION, C.PURPLE, filled=True)}")
            for line in _wrap_ansi(head, WIDTH, "  "):
                print(line)
        sweep_rule()
        return
    tag = f"[ v{VERSION} ]"
    title = _banner_title()
    if anim_enabled() and not CLI_MODE and not _banner_seen:
        _banner_seen = True
        for k in range(8):
            frame = (f"{C.BOLD}{gradient_phase(title, k / 8)}{C.RESET}  "
                     f"{_pill(tag.strip('[] '), C.PURPLE, filled=True)}")
            _anim_line(_center(frame))
            if _anim_sleep(0.03):
                break
        _anim_line(_center(f"{C.BOLD}{gradient(title)}{C.RESET}  "
                           f"{_pill(tag.strip('[] '), C.PURPLE, filled=True)}"),
                   final=True)
    else:
        print(_center(f"{C.BOLD}{gradient(title)}{C.RESET}  "
                      f"{_pill(tag.strip('[] '), C.PURPLE, filled=True)}"))
    byline = (f"{C.GRAY}{T('by_word')} {C.CYAN}{C.BOLD}GsmXteaM"
              f"{C.RESET}{C.GRAY}  ::  {T('tagline')}{C.RESET}")
    if _visible(byline) <= WIDTH:
        print(_center(byline))
    else:
        print(_center(f"{C.GRAY}{T('by_word')} "
                      f"{C.CYAN}{C.BOLD}GsmXteaM{C.RESET}"))
        for line in _wrap_text(T("tagline"), WIDTH):
            print(_center(f"{C.GRAY}{line}{C.RESET}"))
    sweep_rule()
    pills = [_pill(T("multi_brand"), C.CYAN, compact=True),
             _pill("Termux", C.BLUE, compact=True),
             _pill("Shell-GsmXteaM", C.PURPLE, compact=True)]
    line = ""
    for pill in pills:
        if line and _visible(line) + 1 + _visible(pill) > WIDTH:
            print(_center(line))
            line = pill
        else:
            line = line + " " + pill if line else pill
    if line:
        print(_center(line))
    sweep_rule()


def box_top(title=""):
    frame_top(title)


def box_bottom():
    frame_bottom()


def _truncate(text, width):
    if _visible(text) <= width:
        return text
    limit = max(1, width - 2)
    out, shown, i = [], 0, 0
    space_at = None
    while i < len(text) and shown < limit:
        m = ANSI_RE.match(text, i)
        if m:
            out.append(m.group(0))
            i = m.end()
        else:
            ch_w = _char_width(text[i])
            if shown + ch_w > limit:
                break
            if text[i] == " " and shown >= limit - 4 and shown >= 4:
                space_at = (len(out), shown)
            out.append(text[i])
            shown += ch_w
            i += 1
    rest = ANSI_RE.sub("", text[i:])
    if space_at and rest and not rest.startswith(" "):
        out = out[:space_at[0]]
    return "".join(out).rstrip() + ".." + C.RESET


def box_row(content=""):
    frame_row(content)


def _frame_chars():
    return {"rounded": (".", ".", "'", "'", "-", "|"),
            "double": ("#", "#", "#", "#", "=", "|"),
            "minimal": ("+", "+", "+", "+", "-", ":"),
            "none": ("", "", "", "", "-", "")}[FRAME_STYLE]


def frame_top(title=""):
    _end_progress()
    tl, tr, _bl, _br, horiz, _vert = _frame_chars()
    if FRAME_STYLE == "none":
        sweep_rule(title=title)
        return
    label = f" {_pill(title, C.PURPLE, filled=True)} " if title else ""
    if title and _visible(label) > WIDTH - 2:
        print(_fade_text(tl + horiz * max(0, WIDTH - 2) + tr))
        for line in _wrap_text(title, max(8, WIDTH - 8)):
            frame_row(_center_in(
                _pill(line, C.PURPLE, filled=True), WIDTH - 4))
        return
    fill = max(0, WIDTH - 2 - _visible(label))
    left_fill = fill // 2
    if title:
        shown_label = _ensure_color(label, C.WHITE)
        line = (f"{C.CYAN}{tl + horiz * left_fill}{C.RESET}"
                + shown_label
                + f"{C.PURPLE}{horiz * (fill - left_fill) + tr}{C.RESET}")
        print(_truncate(line, WIDTH))
    else:
        line = tl + horiz * left_fill + label + horiz * (fill - left_fill) + tr
        print(_fade_text(_truncate(line, WIDTH)))


def frame_bottom():
    _tl, _tr, bl, br, horiz, _vert = _frame_chars()
    if FRAME_STYLE == "none":
        sweep_rule()
        return
    print(_fade_text(bl + horiz * max(0, WIDTH - 2) + br))


def frame_row(content=""):
    content = _ensure_color(content, C.WHITE)
    if FRAME_STYLE == "none":
        for line in _wrap_ansi(content, WIDTH, _leading_indent(content)):
            print(line)
        return
    vert = _frame_chars()[5]
    inner = max(4, WIDTH - 4)
    for line in _wrap_ansi(content, inner, _leading_indent(content)):
        body = _pad(line, inner)
        print(f"{C.CYAN}{C.BOLD}{vert}{C.RESET} {body} "
              f"{C.PURPLE}{C.BOLD}{vert}{C.RESET}")


def _density_blank():
    if UI_DENSITY == "comfy" or LARGE_TEXT:
        print()


def sticky_footer(status="", hint=""):
    _end_progress()
    sweep_rule()
    if status:
        for part in str(status).split("\n"):
            part = _ensure_color(part, C.WHITE)
            for line in _wrap_ansi(part, WIDTH, _leading_indent(part)):
                print(line)
    if hint:
        prompt_hint(hint)
    sweep_rule()


def _last_marker(key):
    if LAST_MENU and str(key).lower() == LAST_MENU.lower():
        return f" {C.YELLOW}{C.BOLD}*{C.RESET}"
    return ""


def menu_row(key, icon, label, note, color):
    _end_progress()
    last = bool(LAST_MENU and str(key).lower() == LAST_MENU.lower())
    chip = _chip(key, color, highlight=last)
    prefix = f" {_rail(color)} {chip} "
    indent = " " * _visible(prefix)
    label_lines = _wrap_text(label, max(10, WIDTH - _visible(prefix) - 2))
    left = (prefix + f"{_tint(color)}{C.BOLD}{label_lines[0]}{C.RESET}"
            f"{_last_marker(key)}")
    right = _pill(note, color) if note else ""
    if len(label_lines) == 1 and right and \
            _visible(left) + _visible(right) + 2 <= WIDTH:
        gap = WIDTH - _visible(left) - _visible(right)
        print(left + " " * gap + right)
    else:
        print(left)
        for chunk in label_lines[1:]:
            print(indent + f"{_tint(color)}{C.BOLD}{chunk}{C.RESET}")
        if right:
            if _visible(indent) + _visible(right) <= WIDTH:
                print(indent + right)
            else:
                for chunk in _wrap_text(note, max(10, WIDTH - _visible(indent))):
                    print(indent + f"{_tint(color)}{chunk}{C.RESET}")
    _density_blank()


def choice_row(key, label, note="", color=None, highlight=False,
               note_below=False):
    _end_progress()
    color = color or C.CYAN
    chip = _chip(key, color, highlight=highlight)
    prefix = f" {_rail(color)} {chip} "
    room = max(10, WIDTH - _visible(prefix))
    note_text = note
    if note_text.startswith("(") and note_text.endswith(")"):
        note_text = note_text[1:-1]
    note_pill = _pill(note_text, C.YELLOW if highlight else color,
                      filled=highlight) if note_text else ""
    if _visible(label) > room:
        chunks = _wrap_text(label, room)
        print(prefix + f"{_tint(color)}{C.BOLD}{chunks[0]}{C.RESET}")
        indent = " " * _visible(prefix)
        for chunk in chunks[1:]:
            print(indent + f"{_tint(color)}{C.BOLD}{chunk}{C.RESET}")
        if note_pill:
            if _visible(indent) + _visible(note_pill) <= WIDTH:
                print(indent + note_pill)
            else:
                for chunk in _wrap_text(
                        note_text, max(10, WIDTH - _visible(indent))):
                    print(indent + f"{_tint(color)}{chunk}{C.RESET}")
        _density_blank()
        return
    left = prefix + f"{_tint(color)}{C.BOLD}{label}{C.RESET}"
    if note_pill and note_below:
        print(left)
        print(" " * _visible(prefix) + note_pill)
    elif note_pill and _visible(left) + _visible(note_pill) + 2 <= WIDTH:
        gap = WIDTH - _visible(left) - _visible(note_pill)
        print(left + " " * gap + note_pill)
    elif note_pill:
        print(left)
        indent = " " * _visible(prefix)
        if _visible(indent) + _visible(note_pill) <= WIDTH:
            print(indent + note_pill)
        else:
            for chunk in _wrap_text(
                    note_text, max(10, WIDTH - _visible(indent))):
                print(indent + f"{_tint(color)}{chunk}{C.RESET}")
    else:
        print(left)
    _density_blank()


def list_row(text):
    _end_progress()
    lead = "\n" if str(text).startswith("\n") else ""
    body = str(text).lstrip("\n")
    for i, line in enumerate(
            _wrap_ansi(_ensure_color(body, C.WHITE), WIDTH,
                       _leading_indent(body))):
        print((lead if i == 0 else "") + line)


_TAB_PARENTS = {
    "Theme / colours": "Tools & profile", "Language / Bahasa": "Tools & profile",
    "Large text mode": "Tools & profile", "Log": "Tools & profile",
    "Health check": "Tools & profile", "Keep list": "Tools & profile",
    "Keep list manager": "Tools & profile",
    "Permission audit": "Tools & profile", "Result card": "Tools & profile",
    "Export profile": "Tools & profile", "Import profile": "Tools & profile",
    "Export report": "Tools & profile", "Verify backup": "Tools & profile",
    "Undo last session": "Tools & profile",
    "Unknown system apps": "Tools & profile",
    "Check re-enabled packages (after OTA)": "Tools & profile",
    "Setup wizard": "Tools & profile",
}


def header(crumb, parent=None):
    _end_progress()
    global _last_header
    _last_header = crumb
    clear()
    tabs = [T("home")]
    parent = parent or _TAB_PARENTS.get(crumb)
    if parent:
        tabs.append(tr_title(parent) if parent in _TAB_PARENTS
                    or parent == "Tools & profile" else parent)
    tabs.append(tr_title(crumb))

    def render_tabs(pad):
        rendered = []
        for i, tab in enumerate(tabs):
            if i == len(tabs) - 1:
                rendered.append(_pill(tab, C.PURPLE, filled=True)
                                if pad else
                                f"{C.BOLD}{gradient('[' + tab + ']')}"
                                f"{C.RESET}")
            else:
                rendered.append(_pill(tab, C.GRAY) if pad else
                                f"{C.GRAY}[{tab}]{C.RESET}")
        return f" {C.GRAY}>{C.RESET} ".join(rendered)

    rendered = []
    for i, tab in enumerate(tabs):
        if i == len(tabs) - 1:
            rendered.append(_pill(tab, C.PURPLE, filled=True))
        else:
            rendered.append(_pill(tab, C.GRAY))
    line = ""
    for tab in rendered:
        piece = tab if not line else f" {C.GRAY}>{C.RESET} " + tab
        if line and _visible(line) + _visible(piece) > WIDTH:
            print(line)
            line = f"{C.GRAY}>{C.RESET} " + tab
            if _visible(line) > WIDTH:
                for wrapped in _wrap_ansi(line, WIDTH, "  "):
                    print(wrapped)
                line = ""
        else:
            line += piece
    if line:
        for wrapped in _wrap_ansi(line, WIDTH, "  "):
            print(wrapped)
    sweep_rule()


def group_row(label, icon="", color=None, blank=True):
    _end_progress()
    if blank and UI_DENSITY == "normal" and not LARGE_TEXT:
        print()
    color = color or C.CYAN
    head = f"{icon} {label}" if icon else label
    left = f"{_rail(color)}{_rail(color)} {color}{C.BOLD}{head}{C.RESET} "
    if _visible(left) >= WIDTH:
        for line in _wrap_ansi(left.rstrip(), WIDTH, "   "):
            print(line)
        print(_fade_text(_frame_chars()[4] * WIDTH))
        return
    dashes = _frame_chars()[4] * max(0, WIDTH - _visible(left))
    print(left + _fade_text(dashes))


def prompt_hint(text):
    room = max(10, WIDTH - 3)
    wrapped = _wrap_text(text, room)
    if len(wrapped) == 2 and _visible(wrapped[1]) < room // 4:
        best = wrapped
        for cand_w in range(room - 1, max(9, room // 2), -1):
            cand = _wrap_text(text, cand_w)
            if len(cand) == 2 and max(_visible(cand[0]),
                                      _visible(cand[1])) < max(
                                          _visible(best[0]),
                                          _visible(best[1])):
                best = cand
        wrapped = best
    for line in wrapped:
        print(f"{gradient('::')} {C.GRAY}{line}{C.RESET}")


def _center_in(text, width):
    gap = max(0, width - _visible(text))
    return " " * (gap // 2) + text


def _trophy_badge(rows):
    total = backup_count()
    for limit, key in ((250, "badge_250"), (100, "badge_100"),
                       (50, "badge_50"), (10, "badge_10")):
        if total >= limit:
            return T(key)
    return T("badge_first") if total > 0 else ""


def summary_box(title, rows, animate=False):
    _end_progress()
    refresh_width()
    print()
    shown_title = (tr_title(title) if title not in ("CONFIRM", "RESULT")
                   else T(title.lower()))
    frame_top(shown_title)
    inner = WIDTH - 4 if FRAME_STYLE != "none" else WIDTH
    if title == "RESULT" and not FOCUS_MODE:
        if MASCOT_STYLE != "off":
            mrows = mascot_rows("celebrate",
                                [(T("mascot_done_line"), C.GRAY)], inner)
            block_w = max(_visible(row) for row in mrows)
            pad = max(0, (inner - block_w) // 2)
            for row in mrows:
                frame_row(" " * pad + row)
        badge = _trophy_badge(rows)
        if badge:
            frame_row(_center_in(_pill(badge, C.YELLOW, filled=True),
                                 inner))
    for label, value in rows:
        if animate and anim_enabled() and not CLI_MODE and not LARGE_TEXT:
            m = re.match(r"^(\d+)(.*)$", str(value))
            if m and int(m.group(1)) > 0:
                target = int(m.group(1))
                suffix = m.group(2)
                for shown in count_frames(target, 7):
                    frame = (f"  {C.GRAY}{label}{C.RESET} "
                             f"{C.DIM}{C.GRAY}....{C.RESET} "
                             f"{C.WHITE}{C.BOLD}{shown}{suffix}{C.RESET}")
                    _anim_line(frame)
                    if _anim_sleep(0.03):
                        break
                _anim_line("", final=False)
                sys.stdout.write("\r\033[K")
                sys.stdout.flush()
        left = f" {_rail(C.CYAN)} {C.GRAY}{label}{C.RESET}"
        right = f"{C.WHITE}{C.BOLD}{value}{C.RESET}"
        n = inner - _visible(left) - _visible(right)
        if LARGE_TEXT:
            frame_row(left)
            for line in _wrap_text(str(value), max(10, inner - 4)):
                frame_row(f"    {C.WHITE}{C.BOLD}{line}{C.RESET}")
        elif n < 2:
            frame_row(left)
            frame_row(f"    {right}")
        else:
            frame_row(left + " " * n + right)
    frame_bottom()
    if title == "RESULT":
        particle_burst()


def section(title, color=None):
    _end_progress()
    global _last_header
    color = color or C.CYAN
    refresh_width()
    if _last_header:
        head_tokens = set(re.findall(r"\w+", tr_title(_last_header).lower()))
        title_tokens = set(re.findall(r"\w+", tr_title(title).lower()))
        _last_header = ""
        if title_tokens and len(head_tokens & title_tokens) >= min(
                2, len(head_tokens)):
            return
    print()
    typewriter_line(f"{_rail(color)}{_rail(color)} "
                    f"{C.BOLD}{gradient(tr_title(title).upper())}{C.RESET}",
                    color)
    sweep_rule()


def _wrap_print(prefix, msg, indent="    ", color=None):
    _end_progress()
    text = _ensure_color(str(msg), color or C.WHITE)
    plain = ANSI_RE.sub("", text)
    base = plain[:len(plain) - len(plain.lstrip())]
    body = plain.strip()
    if _visible(prefix) + _visible(base) + _visible(body) <= WIDTH:
        print(prefix + text)
        return
    cont = " " * (_visible(prefix) + _visible(base))
    avail = max(10, WIDTH - max(_visible(prefix) + _visible(base),
                                _visible(cont)))
    lines = _wrap_text(body, avail)
    print(prefix + base + f"{color or C.WHITE}{lines[0]}{C.RESET}")
    for line in lines[1:]:
        print(cont + f"{color or C.WHITE}{line}{C.RESET}")


def ok(msg):
    _wrap_print(_pill("+", C.GREEN, filled=True) + " ", msg)


def warn(msg):
    _wrap_print(_pill("!", C.YELLOW, filled=True) + " ", msg)


def err(msg):
    _wrap_print(_pill("x", C.RED, filled=True) + " ", msg)


def info(msg):
    _wrap_print(_pill(">", C.CYAN, filled=True) + " ", msg)


def dim(msg):
    _wrap_print("", msg, indent="", color=C.GRAY)


def progress(done, total, label=""):
    global _progress_open
    total = max(total, 1)
    done = max(0, min(done, total))
    pct = int(done * 100 / total)
    counts = f"{done:>{len(str(total))}}/{total}"
    fixed = 5 + 1 + 2 + 1 + len(str(pct)) + 1 + 1 + len(counts)
    width = max(4, min(18, WIDTH - fixed - 5))
    if WIDTH - fixed - width < 1:
        width = max(2, WIDTH - fixed)
    filled = int(width * done / total)
    phase = (done % 8) / 8
    done_bar, rest_bar, head_char = _bar_parts(filled, width, phase)
    head = ""
    if 0 < filled < width and head_char and PROGRESS_STYLE != "heart":
        head = f"{C.WHITE}{C.BOLD}{head_char}{C.RESET}"
        if done_bar:
            done_bar = done_bar[:-1]
        else:
            rest_bar = rest_bar[1:]
    spin = "-\\|/"[done % 4] if done < total else "+"
    bar = (gradient_phase(done_bar, phase) + head
           + f"{C.GRAY}{rest_bar}{C.RESET}")
    label_room = WIDTH - fixed - width - 1
    shown_label = label
    if label and _visible(shown_label) > label_room:
        _end_progress()
        for chunk in _wrap_text(ANSI_RE.sub("", label),
                                max(10, WIDTH - 2)):
            print(f"  {C.GRAY}{chunk}{C.RESET}")
        shown_label = ""
    line = (f"{_pill(spin, C.CYAN, filled=True)} "
            f"{C.CYAN}{C.BOLD}[{C.RESET}{bar}"
            f"{C.CYAN}{C.BOLD}]{C.RESET} "
            f"{C.PURPLE}{C.BOLD}{pct}%{C.RESET} "
            f"{C.GRAY}{counts}{C.RESET}")
    if shown_label:
        line += f" {C.GRAY}{shown_label}{C.RESET}"
    if _visible(line) > WIDTH:
        line = (f"{_pill(spin, C.CYAN, filled=True)} "
                f"{C.CYAN}{C.BOLD}[{C.RESET}{bar}"
                f"{C.CYAN}{C.BOLD}]{C.RESET} "
                f"{C.PURPLE}{C.BOLD}{pct}%{C.RESET} "
                f"{C.GRAY}{counts}{C.RESET}")
    if sys.stdout.isatty() and not CLI_MODE:
        print("\r" + line + "\033[K", end="", flush=True)
    elif done >= total:
        print(ANSI_RE.sub("", line) if not USE_COLOR else line)
    _progress_open = done < total and sys.stdout.isatty() and not CLI_MODE
    if done >= total:
        print()


def pause():
    if CLI_MODE:
        return
    previous = set_redraw(None)
    try:
        prompt(lambda: f"\n{C.CYAN}>>{C.RESET} {C.GRAY}"
                       + (T("pause_short") if WIDTH < 40
                          else T("pause_return")) + C.RESET)
    finally:
        set_redraw(previous)


def _lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient_phase(text, phase=0.0):
    if not USE_COLOR or not text:
        return text
    if len(text) < 2:
        stops = THEME_STOPS.get(CURRENT_THEME) or THEME_COLORS
        return f"{_rgb(*_vivid(stops[0], 0.70, 0.72))}{text}{C.RESET}"
    stops = THEME_STOPS.get(CURRENT_THEME) or THEME_COLORS
    count = len(stops)
    out = []
    for i, ch in enumerate(text):
        pos = (i / (len(text) - 1) + phase) % 1.0
        seg = min(count - 1, int(pos * count))
        local = pos * count - seg
        rgb = _vivid(_lerp_color(stops[seg],
                                 stops[(seg + 1) % count], local),
                     0.70, 0.72)
        out.append(f"{_rgb(*rgb)}{ch}")
    return "".join(out) + C.RESET


def _anim_line(frame, final=False):
    global _resize_pending
    if _resize_pending:
        _resize_pending = False
        refresh_width()
        sys.stdout.write("\r\033[K")
    frame = _wrap_ansi(frame, WIDTH)[0] if _visible(frame) > WIDTH else frame
    sys.stdout.write("\r" + frame + "\033[K")
    if final:
        sys.stdout.write("\n")
    sys.stdout.flush()


def shimmer_line(text, frames=7, delay=0.028, center=True):
    plain = ANSI_RE.sub("", text)
    if not anim_enabled() or CLI_MODE:
        print(_center(f"{C.BOLD}{gradient(plain)}{C.RESET}")
              if center else f"{C.BOLD}{gradient(plain)}{C.RESET}")
        return
    for k in range(frames):
        frame = f"{C.BOLD}{gradient_phase(plain, k / frames)}{C.RESET}"
        _anim_line(_center(frame) if center else frame)
        if _anim_sleep(delay):
            break
    final = f"{C.BOLD}{gradient(plain)}{C.RESET}"
    sys.stdout.write("\r\033[K")
    if center:
        print(_center(final))
    else:
        for line in _wrap_ansi(final, WIDTH):
            print(line)


def sweep_rule(char=None, title=""):
    char = char or _frame_chars()[4]
    if title and _visible(title) + 4 > WIDTH:
        for wrapped in _wrap_text(title, WIDTH):
            print(_fade_text(wrapped))
        title = ""
    if title:
        label = f"{char * 2} {title} "
        line = label + char * max(0, WIDTH - _visible(label))
    else:
        line = char * WIDTH
    if not anim_enabled() or CLI_MODE:
        print(_fade_text(line))
        return
    steps = 4
    for k in range(steps):
        _anim_line(gradient_phase(line, k / steps))
        if _anim_sleep(0.03):
            break
    _anim_line(_fade_text(line), final=True)


def typewriter_line(text, color=None):
    color = color or C.CYAN
    if not anim_enabled() or CLI_MODE or LARGE_TEXT:
        for line in _wrap_ansi(text, WIDTH, _leading_indent(text)):
            print(line)
        return
    plain = ANSI_RE.sub("", text)
    shown = 0
    while shown < len(plain):
        step_w = 0
        while shown < len(plain) and step_w < 6:
            step_w += _char_width(plain[shown])
            shown += 1
        frame = gradient_phase(plain[:shown], shown / max(1, len(plain)))
        cursor = f"{color}{C.BOLD}_{C.RESET}" if shown < len(plain) else ""
        _anim_line(f"{C.BOLD}{frame}{C.RESET}{cursor}")
        if _anim_sleep(0.012):
            break
    sys.stdout.write("\r\033[K")
    for line in _wrap_ansi(text, WIDTH, _leading_indent(text)):
        print(line)


def stagger_sleep(total_rows, budget=0.25):
    if anim_enabled() and not CLI_MODE and total_rows > 1:
        _anim_sleep(min(budget / total_rows, 0.02))


def count_frames(target, frames=8):
    target = max(0, int(target))
    if target == 0:
        return [0]
    values = []
    for k in range(1, frames + 1):
        value = round(target * (1 - (1 - k / frames) ** 2))
        if not values or value != values[-1]:
            values.append(value)
    if values[-1] != target:
        values.append(target)
    return values


def particle_burst():
    if FOCUS_MODE or not anim_enabled() or CLI_MODE:
        return
    frames = ("*  .  <3  .  *", ". * <3 * <3 * .",
              "* <3 . * . <3 *", ".  *  <3  *  .")
    for k, frame in enumerate(frames):
        _anim_line(_center(gradient_phase(frame, k / len(frames))))
        if _anim_sleep(0.07):
            break
    _anim_line("", final=False)
    sys.stdout.write("\r\033[K")
    sys.stdout.flush()


def success_animation(done, total, label=""):
    if not anim_enabled() or CLI_MODE:
        final = (f"  {C.GREEN}{C.BOLD}[+]{C.RESET} "
                 f"{C.WHITE}{C.BOLD}{done}/{total}{C.RESET} "
                 f"{C.GRAY}{label}{C.RESET}")
        for line in _wrap_ansi(final, WIDTH, "  "):
            print(line)
        return
    marks = ("[ ]", "[.]", "[+]", "[+]")
    values = count_frames(done)
    for k, value in enumerate(values):
        mark = marks[min(len(marks) - 1, k * len(marks) // len(values))]
        frame = (f"  {C.GREEN}{C.BOLD}{mark}{C.RESET} "
                 f"{C.WHITE}{C.BOLD}{value}/{total}{C.RESET} "
                 f"{C.GRAY}{label}{C.RESET}")
        _anim_line(frame)
        if _anim_sleep(0.035):
            break
    final = (f"  {C.GREEN}{C.BOLD}[+]{C.RESET} "
             f"{C.WHITE}{C.BOLD}{done}/{total}{C.RESET} "
             f"{C.GRAY}{label}{C.RESET}")
    sys.stdout.write("\r\033[K")
    for line in _wrap_ansi(final, WIDTH, "  "):
        print(line)
    if done > 0:
        particle_burst()
        print_mascot("celebrate", "mascot_done_line")


def _spinner_frame(label, tick):
    spin = "-\\|/"[tick % 4]
    dots = (".  ", ".. ", "...", "   ")[tick % 4]
    base = ANSI_RE.sub("", label).rstrip(". ")
    room = max(8, WIDTH - 9)
    chunks = _wrap_text(base, room) or [base]
    lines = []
    for i, chunk in enumerate(chunks):
        tail = dots if i == len(chunks) - 1 else ""
        if i == 0:
            lines.append(f"  {C.CYAN}{C.BOLD}({C.RESET}"
                         f"{gradient_phase(spin, (tick % 8) / 8)}"
                         f"{C.CYAN}{C.BOLD}){C.RESET} "
                         f"{C.WHITE}{chunk}{tail}{C.RESET}")
        else:
            lines.append(f"      {C.WHITE}{chunk}{tail}{C.RESET}")
    return lines


def _draw_spinner(lines, previous):
    if previous > 1:
        sys.stdout.write(f"\033[{previous - 1}A")
    for i, line in enumerate(lines):
        sys.stdout.write("\r" + line + "\033[K")
        if i < len(lines) - 1:
            sys.stdout.write("\n")
    sys.stdout.flush()
    return len(lines)


def _clear_spinner(previous):
    if previous > 1:
        sys.stdout.write(f"\033[{previous - 1}A")
    for i in range(previous):
        sys.stdout.write("\r\033[K")
        if i < previous - 1:
            sys.stdout.write("\n")
    if previous > 1:
        sys.stdout.write(f"\033[{previous - 1}A")
    sys.stdout.write("\r\033[K")
    sys.stdout.flush()


def run_with_spinner(label, fn):
    if not anim_enabled() or CLI_MODE:
        info(label)
        return fn()
    import threading
    box = {}

    def work():
        try:
            box["result"] = fn()
        except BaseException as exc:
            box["error"] = exc

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    global _resize_pending
    tick = 0
    skipped = False
    drawn = 0
    try:
        while thread.is_alive():
            if _resize_pending:
                _resize_pending = False
                if drawn:
                    _clear_spinner(drawn)
                    drawn = 0
                refresh_width()
            if not skipped:
                drawn = _draw_spinner(_spinner_frame(label, tick), drawn)
                tick += 1
                if _anim_sleep(0.11):
                    skipped = True
                    _clear_spinner(drawn)
                    drawn = 0
                    for line in _wrap_ansi(
                            f"{C.CYAN}>{C.RESET} {C.WHITE}{label}{C.RESET}",
                            WIDTH, "  "):
                        print(line)
            else:
                thread.join(0.05)
    except KeyboardInterrupt:
        if drawn:
            _clear_spinner(drawn)
        print()
        raise
    thread.join()
    if not skipped and drawn:
        _clear_spinner(drawn)
    if "error" in box:
        raise box["error"]
    return box.get("result")


def shake_line(text):
    if not anim_enabled() or CLI_MODE:
        warn(text)
        return
    for offset in (0, 2, 0, 1, 0):
        frame = " " * offset + f"{_pill(chr(33), C.YELLOW, filled=True)} {C.WHITE}{text}{C.RESET}"
        _anim_line(frame)
        if _anim_sleep(0.055):
            break
    sys.stdout.write("\r\033[K")
    for line in _wrap_ansi(
            f"{_pill(chr(33), C.YELLOW, filled=True)} {C.WHITE}{text}{C.RESET}",
            WIDTH, "     "):
        print(line)


def backup_count():
    return len(backup_record())


SAFE = [
    "com.heytap.market",
    "com.oppo.market",
    "com.heytap.browser",
    "com.nearme.browser",
    "com.heytap.themestore",
    "com.nearme.themestore",
    "com.heytap.music",
    "com.oppo.music",
    "com.coloros.video",
    "com.heytap.yoli",
    "com.heytap.quicksearchbox",
    "com.heytap.pictorial",
    "com.coloros.pictorial",
    "com.coloros.feedback",
    "com.coloros.avastofferwall",
    "com.coloros.apprecover",
    "com.oppo.qualityprotect",
    "com.heytap.speechassist",
    "com.coloros.speechassist",
    "com.coloros.assistantscreen",
    "com.coloros.colordirectservice",
    "com.coloros.directui",
    "com.oppo.roaming",
    "com.redteamobile.roaming",
    "com.redteamobile.roaming.deamon",
    "com.oplus.ocrscanner",
    "com.oplus.quicksearchbox",
    "com.google.android.verifier",
    "com.google.android.contactkeys",
    "com.google.android.safetycore",
    "com.google.android.feedback",
    "com.google.android.printservice.recommendation",
    "com.android.bips",
    "com.android.bookmarkprovider",
    "com.android.dreams.basic",
    "com.android.egg",
    "com.android.wallpaper.livepicker",
    "com.coloros.smartsidebar",
    "com.coloros.operationManual",
    "com.coloros.operationmanual",
    "com.coloros.operationtips",
    "com.coloros.musiclink",
    "com.coloros.logkit",
    "com.oplus.logkit",
    "com.oplus.onetrace",
    "com.oplus.metis",
    "com.oplus.stdsp",
    "com.oplus.qualityprotect",
    "com.oplus.dmp",
    "com.oplus.obrain",
    "com.oplus.omoji",
    "com.oplus.omojis",
    "com.oplus.lfeh",
    "com.oplus.powermonitor",
    "com.oplus.postmanservice",
    "com.oplus.aiwriter",
    "com.oplus.aicall",
    "com.oplus.aimemory",
    "com.oplus.aiunit",
    "com.oplus.aiwidgets",
    "com.oplus.ai.service",
    "com.heytap.speechservice",
    "com.oplus.ovoicemanager.wakeup",
    "com.oplus.vip",
    "com.oplus.atlas",
    "com.heytap.datamining",
    "com.heytap.habit.analysis",
    "com.opos.ads",
    "com.oplus.mediaturbo",
    "com.oplus.colorx",
    "com.coloros.lockassistant",
    "com.oplus.linker",
    "com.nearme.gamecenter",
    "com.oplus.games",
    "com.heytap.quickgame",
    "com.heytap.smarthome",
    "com.oplus.themestore",
    "com.netflix.partner.activation",
    "com.microsoft.appmanager",
    "com.coloros.oppopods",
    "com.coloros.weather2",
    "com.heytap.weather",
    "com.oplus.weather",
    "com.coloros.activation",
    "com.oppo.quicksearchbox",
    "com.coloros.karaoke",
    "com.coloros.ocrscanner",
    "com.coloros.ocrservice",
    "com.heytap.mydevices",
    "com.oplus.appdetail",
    "com.oplus.apprecover",
    "com.oplus.cosa",
    "com.oplus.deepthinker",
    "com.oplus.onet",
    "com.oppo.ctautoregist",
    "com.oneplus.membership",
    "com.google.android.videos",
    "com.google.android.youtube",
    "com.google.android.apps.youtube.music",
    "com.google.android.apps.magazines",
    "com.google.android.apps.podcasts",
    "com.google.android.apps.subscriptions.red",
    "com.google.android.apps.chromecast.app",
    "com.google.android.apps.bard",
    "com.google.ar.core",
    "com.oneplus.mall",
    "com.oneplus.logkit",
    "com.oneplus.opbugreportlite",
    "com.oneplus.diagnostics",
    "com.oem.oemlogkit",
    "net.oneplus.weather",
    "com.oneplus.weather",
    "cn.oneplus.photos",
    "com.realme.link",
    "com.realmestore.app",
    "com.realme.movieshot",
    "com.miui.analytics",
    "com.miui.daemon",
    "com.mi.globalbrowser",
    "com.miui.videoplayer",
    "com.miui.player",
    "com.xiaomi.midrop",
    "com.xiaomi.glgm",
    "com.miui.yellowpage",
    "com.miui.android.fashiongallery",
    "com.miui.hybrid",
    "com.miui.miservice",
    "com.miui.bugreport",
    "com.miui.compass",
    "com.miui.youtube",
    "com.samsung.android.bixby.agent",
    "com.samsung.android.bixby.wakeup",
    "com.samsung.android.voicewakeup",
    "com.samsung.android.bixbyvision.framework",
    "com.samsung.android.app.spage",
    "com.samsung.android.app.tips",
    "com.samsung.android.aremoji",
    "com.samsung.android.aremojieditor",
    "com.samsung.android.cockatoo",
    "com.samsung.sami",
    "com.samsung.android.tvplus",
    "com.samsung.android.arzone",
    "com.samsung.sree",
    "com.samsung.android.app.reminder",
    "com.samsung.android.themecenter",
    "com.samsung.android.sticker",
    "com.vivo.appstore",
    "com.vivo.browser",
    "com.vivo.hybrid",
    "com.vivo.globalsearch",
    "com.vivo.assistant",
    "com.bbk.voiceassistant",
    "com.vivo.gamewatch",
    "com.vivo.hiboard",
    "com.vivo.magazine",
    "com.vivo.Tips",
    "com.vivo.feedback",
    "com.vivo.demovideo",
    "com.vivo.livewallpaper.plant",
    "com.vlife.vivo.wallpaper",
    "com.iqoo.website",
    "com.android.bbklog",
    "com.bbk.iqoo.logsystem",
    "com.vivo.appfilter",
    "com.vivo.favorite",
    "com.vivo.doubletimezoneclock",
    "com.infinix.adservice",
    "com.transsion.ads",
    "com.transsion.ahagames",
    "com.transsion.browser",
    "com.transsion.global",
    "com.transsion.lockscreenmagazine",
    "com.transsion.palmstore",
    "com.transsion.phonestore",
    "com.transsion.aivoiceassistant",
    "com.transsion.aiwallpaper",
    "com.transsion.carlcare",
    "com.transsion.avatar",
    "com.transsion.beezedit",
    "com.google.android.apps.tips",
    "com.google.android.apps.restore",
    "com.google.android.apps.emojiwallpaper",
    "com.google.android.apps.aiwallpapers",
    "com.google.android.apps.aiicons",
    "com.google.android.uvexposurereporter",
    "com.google.android.apps.recorder",
    "com.asus.webstorage",
    "com.asus.themestore",
    "com.asus.quickmemo",
    "com.asus.mirroring",
    "com.blackshark.gamecenter",
    "com.blackshark.store",
    "com.blackshark.wallpaper",
    "com.blackshark.voiceassistant",
    "com.nubia.gamecenter",
    "com.redmagic.gamecenter",
    "com.nubia.store",
    "com.redmagic.store",
    "com.nubia.wallpaper",
    "com.nubia.theme",
    "com.google.android.partnersetup",
    "com.android.traceur",
    "com.microsoft.deviceintegrationservice",
    "com.oplus.crashbox",
    "com.opos.cs",
    "com.heytap.accessory",
    "com.heytap.colorfulengine",
    "com.daemon.shelper",
    "com.nearme.deamon",
    "com.xiaomi.analytics",
    "com.miui.hybrid.accessory",
    "com.xiaomi.gamecenter.sdk.service",
    "com.xiaomi.ab",
    "com.samsung.android.app.settings.bixby",
    "com.samsung.android.bbc.bbcagent",
    "com.samsung.android.diagmonagent",
    "com.sec.android.diagmonagent",
    "com.samsung.android.dqa",
    "com.samsung.android.networkdiagnostic",
    "com.samsung.android.svcagent",
    "com.samsung.android.service.peoplestripe",
    "com.vivo.analytics",
    "com.bbk.analytics",
    "com.vivo.adservice",
    "com.iqoo.adservice",
    "com.vivo.daemon",
    "com.bbk.daemon",
    "com.transsion.analytics",
    "com.infinix.analytics",
    "com.tecno.analytics",
    "com.itel.analytics",
    "com.transsion.recommend",
    "com.infinix.recommend",
    "com.transsion.logkit",
    "com.transsion.bugreport",
    "com.asus.analytics",
    "com.asus.adservice",
    "com.asus.logkit",
    "com.asus.bugreport",
    "com.asus.diagnostic",
    "com.blackshark.analytics",
    "com.blackshark.adservice",
    "com.blackshark.logkit",
    "com.nubia.analytics",
    "com.redmagic.analytics",
    "com.nubia.adservice",
    "com.zte.analytics",
    "com.nubia.logkit",
    "com.coloros.aftersalesservice",
    "com.coloros.browser",
    "com.coloros.safesdkproxy",
    "com.coloros.smartdrive",
    "com.coloros.wallpapers",
    "com.coloros.weather.service",
    "com.coloros.widget.smallweather",
    "com.coloros.phonenoareainquire",
    "com.coloros.appmanager",
    "com.coloros.activation.overlay.common",
    "com.coloros.flashlight",
    "com.coloros.ocs.opencapabilityservice",
    "com.oppo.oppopowermonitor",
    "com.oppoex.afterservice",
    "com.oppo.criticallog",
    "com.oppo.mimosiso",
    "com.oppo.operationManual",
    "com.oppo.ovoicemanager",
    "com.oppo.partnerbrowsercustomizations",
    "com.oppo.rftoolkit",
    "com.oppo.startlogkit",
    "com.oppo.usageDump",
    "com.oppo.ScoreAppMonitor",
    "com.oppo.gmail.overlay",
    "com.app.market",
    "com.oppo.bttestmode",
    "com.oppo.smartvolume",
    "com.oppo.postmanservice",
    "com.oppo.resmonitor",
    "com.oppo.logkit",
    "com.oppo.engineermode.network",
    "com.oppo.nw",
    "com.oppo.fingerprints.fingerprintsensortest",
    "android.autoinstalls.config.oppo",
    "com.ted.number",
    "com.mobiletools.systemhelper",
    "com.debug.loggerui",
    "com.nearme.market",
    "com.nearme.pictorial",
    "com.nearme.music",
    "com.nearme.weather",
    "com.xiaomi.mirecycle",
    "com.miui.touchassistant",
    "com.miui.wmsvc",
    "com.miui.thememanager",
    "com.xiaomi.ugd",
    "com.samsung.android.app.galaxyfinder",
    "com.samsung.android.app.taskedge",
    "com.samsung.android.app.appsedge",
    "com.samsung.android.app.clipboardedge",
    "com.samsung.android.service.livedrawing",
    "com.samsung.android.mdx.quickboard",
    "com.samsung.android.beaconmanager",
    "com.samsung.android.app.dressroom",
    "com.samsung.android.app.ledbackcover",
    "com.samsung.android.app.ledcoverdream",
    "com.samsung.android.hmt.vrsvc",
    "com.samsung.android.hmt.vrshell",
    "com.samsung.android.wifi.guider",
    "com.sec.android.app.chromecustomizations",
    "com.sec.android.app.parser",
    "com.sec.android.app.samsungapps",
    "com.sec.android.app.samsungapps.una2",
    "com.sec.android.app.servicemodeapp",
    "com.sec.android.app.withtv",
    "com.sec.android.mimage.avatarstickers",
    "com.vivo.abe",
    "com.vivo.aiengine",
    "com.vivo.aiservice",
    "com.vivo.smartlife",
    "com.vivo.wifi.analyzer",
    "com.bbk.photoframe",
    "com.iqoo.engineermode",
    "com.vivo.vivokaraoke",
    "com.transsion.aicore",
    "com.transsion.aiservice",
    "com.transsion.magazine",
    "com.transsion.phoneassistant",
    "com.transsion.store",
    "com.transsion.themestore",
    "com.infinix.store",
    "com.infinix.themestore",
    "com.tecno.store",
    "com.tecno.themestore",
    "com.itel.store",
    "com.google.android.apps.earth",
    "com.google.android.apps.work.oobconfig",
    "com.google.android.apps.pixelmigrate",
    "com.google.android.apps.pixel.support",
    "com.google.android.apps.pixel.exclusive",
    "com.asus.screensaver",
    "com.asus.updateinbox",
    "com.asus.zenflashlight",
    "com.asus.atd.smmitest",
    "com.asus.easylauncher",
    "com.asus.ephotoburst",
    "com.asus.ia.asusapp",
    "com.asus.imagesearch",
    "com.asus.key_status",
    "com.asus.livedemoservice",
    "com.asus.loguploader",
    "com.asus.loguploaderproxy",
    "com.asus.openbeta2",
    "com.asus.stitchimage.service",
    "com.asus.taskwidget",
    "com.asus.themeapp",
    "com.asus.tips",
    "com.asus.userfeedback",
    "com.google.android.verifier.overlay",
    "com.google.android.apps.verifier",
    "com.android.cts.verifier",
    "com.google.android.apps.diagnosticstool",
    "com.google.android.wallpaper.effects",
    "com.google.android.apps.weather",
    "com.google.android.apps.helprtc",
    "com.google.assistant.hubui",
    "com.google.pixel.livewallpaper",
    "com.samsung.android.verifier",
    "com.samsung.android.developerverifier",
    "com.samsung.android.knox.analytics.uploader",
    "com.samsung.android.securitylogagent",
    "com.microsoft.office.officehubrow",
    "com.microsoft.office.word",
    "com.microsoft.office.excel",
    "com.microsoft.office.powerpoint",
    "com.microsoft.office.onenote",
    "com.microsoft.bing",
    "com.microsoft.emmx",
    "com.microsoft.copilot",
    "com.microsoft.todos",
    "com.microsoft.amp.apps.bingnews",
    "com.microsoft.microsoftsolitairecollection",
    "com.microsoft.start",
    "com.microsoft.xboxone.smartglass",
    "com.microsoft.clipchamp",
    "com.microsoft.designer",
    "com.microsoft.loop",
    "com.microsoft.planner",
    "com.microsoft.office.officehub",
    "com.microsoft.launcher.wallpaper",
    "com.amazon.appmanager",
    "com.amazon.mp3",
    "com.amazon.avod.thirdpartyclient",
    "com.dti.folderlauncher",
    "com.digitalturbine.android.apps.news",
    "in.startv.hotstar",
    "com.hotstar.android",
    "com.netflix.mediaclient",
    "com.spotify.music",
    "com.opera.browser",
    "com.opera.mini.native",
    "com.UCMobile.intl",
    "com.king.candycrushsaga",
    "com.king.candycrushsodasaga",
    "com.s.antivirus",
    "com.avg.cleaner",
    "com.avast.android.mobilesecurity",
    "com.mcafee.vsm_android_dcm",
    "com.dropbox.android",
    "com.evernote",
    "com.adobe.reader",    "com.evenwell.autoregistration",
    "com.evenwell.batteryprotect",
    "com.evenwell.powersaving.g3",
    "com.evenwell.emm",
    "com.evenwell.PowerMonitor",
    "com.evenwell.stbmonitor",
    "com.evenwell.nps",
    "com.evenwell.retaildemoapp",
    "com.evenwell.legalterm",
    "com.evenwell.partnerbrowsercustomizations",
    "com.evenwell.fqc",
    "com.evenwell.DbgCfgTool",
    "com.evenwell.UsageStatsLogReceiver",
    "com.hmdglobal.datago",
    "com.hmdglobal.support",
    "com.hmdglobal.app.legalinformation",
    "com.hmdglobal.app.midtest",
    "com.mi.global.pocostore",
    "com.mi.global.shop",
    "com.xiaomi.gamecenter",
    "com.hihonor.appmarket",
    "com.hihonor.phoneservice",
    "com.hihonor.tips",
    "com.hihonor.gamecenter",
    "com.hihonor.android.hnaps",
    "com.hihonor.android.chr",
    "com.hihonor.magazine",
    "com.hihonor.assistant",
    "com.hihonor.collectcenter",
    "com.hihonor.browserhomepage",
    "com.hihonor.mirror",
    "com.hihonor.hnstartupguide",
    "com.hihonor.android.upgradeguide",
    "com.hihonor.mmitest",
    "com.hihonor.android.projectmenu",
    "com.hihonor.autoinstallapkfrommcc",
    "com.hihonor.compass",
    "com.hihonor.browser",
    "com.hihonor.android.thememanager",
    "com.hihonor.video",
    "com.hihonor.hnvideoplayer",
    "com.hihonor.hnmusic",
    "com.hihonor.hnmusicplayer",
    "com.huawei.appmarket",
    "com.huawei.phoneservice",
    "com.huawei.android.tips",
    "com.huawei.android.chr",
    "com.huawei.hiboard",
    "com.huawei.browser",
    "com.huawei.himovie",
    "com.huawei.android.thememanager",
    "com.realme.as.music",
    "com.realme.logtool",
    "com.mi.appfinder",
    "com.mi.AutoTest",
    "com.mi.emapal",
    "com.mi.globalTrendNews",
    "com.miui.cit",
    "com.miui.contentextension",
    "com.miui.greenguard",
    "com.miui.klo.bugreport",
    "com.miui.misightservice",
    "com.miui.miwallpaper.earth",
    "com.miui.miwallpaper.mars",
    "com.miui.newhome",
    "com.miui.personalassistant",
    "com.miui.phrase",
    "com.miui.qr",
    "com.miui.spock",
    "com.miui.thirdappassistant",
    "com.miui.tv.analytics",
    "com.miui.userguide",
    "com.miui.video",
    "com.miui.vipservice",
    "com.miui.voiceassist",
    "com.xiaomi.aiasst.service",
    "com.xiaomi.aiasst.vision",
    "com.xiaomi.aireco",
    "com.xiaomi.aon",
    "com.xiaomi.barrage",
    "com.xiaomi.bttester",
    "com.xiaomi.cameratools",
    "com.xiaomi.lens",
    "com.xiaomi.macro",
    "com.xiaomi.metoknlp",
    "com.xiaomi.miaudiovisual",
    "com.xiaomi.mibrain.speech",
    "com.xiaomi.mtb",
    "com.xiaomi.o2o",
    "com.xiaomi.oobhelper",
    "com.xiaomi.otrpbroker",
    "com.xiaomi.oversea.ecom",
    "com.xiaomi.security.onetrack",
    "com.xiaomi.shop",
    "com.xiaomi.touchservice",
    "com.xiaomi.xaee",
    "com.xiaomi.youpin",
    "com.miui.mediaviewer",
    "cn.nubia.advanced",
    "cn.nubia.aftersale",
    "cn.nubia.apptimelock",
    "cn.nubia.autoagingtest",
    "cn.nubia.behaviordetection",
    "cn.nubia.browser",
    "cn.nubia.clock.widget.preset",
    "cn.nubia.contrycode",
    "cn.nubia.factory",
    "cn.nubia.garbagecleanwidget",
    "cn.nubia.gif",
    "cn.nubia.hybrid",
    "cn.nubia.identity",
    "cn.nubia.neostore",
    "cn.nubia.owlsystem",
    "cn.nubia.persist",
    "cn.nubia.phonemanualintegrate.preset",
    "cn.nubia.quickappwebserver",
    "cn.nubia.quicksearchbox",
    "cn.nubia.sar",
    "cn.nubia.sensor",
    "cn.nubia.smartrecognition",
    "cn.nubia.voiceassist",
    "cn.nubia.woodpecker",
    "cn.nubia.yulorepage",
    "com.zte.assistant",
    "com.zte.easymode",
    "com.zte.emode",
    "com.zte.emodeservice",
    "com.zte.onekeycp",
    "com.zte.privacypolicy",
    "com.zte.videoplayer",
    "com.zte.zdmdaemon",
    "com.zte.zdmdaemon.install",
    "com.zte.burntest.camera",
    "com.prize.browser",
    "com.prize.inforstream",
    "com.motorola.android.jvtcmd",
    "com.motorola.android.nativedropboxagent",
    "com.motorola.appforecast",
    "com.motorola.bach.modemstats",
    "com.motorola.brapps",
    "com.motorola.bug2go",
    "com.motorola.ccc.mainplm",
    "com.motorola.ccc.notification",
    "com.motorola.carriersetup",
    "com.motorola.contacts.preloadcontacts",
    "com.motorola.dciservice",
    "com.motorola.demo",
    "com.motorola.demo.env",
    "com.motorola.discovery",
    "com.motorola.genie",
    "com.motorola.gesture",
    "com.motorola.handwritingcalculator",
    "com.motorola.help",
    "com.motorola.help.extlog",
    "com.motorola.hiddenmenuapp",
    "com.motorola.invisiblenet",
    "com.motorola.iqimotmetrics",
    "com.motorola.leanbacklauncher",
    "com.motorola.lifetimedata",
    "com.motorola.livewallpaper3",
    "com.motorola.mobkit",
    "com.motorola.motocare",
    "com.motorola.motocare.internal",
    "com.motorola.motocit",
    "com.motorola.mototour",
    "com.motorola.nfwlocationattribution",
    "com.motorola.paks",
    "com.motorola.paks.notification",
    "com.motorola.programmenu",
    "com.motorola.revoker.services",
    "com.motorola.wifi.motowifimetrics",
    "com.motorola.launcherconfig",
    "com.nothing.agreement",
    "com.nothing.enginnerservice",
    "com.nothing.experience",
    "com.nothing.experimental",
    "com.nothing.launcher.overlay.config",
    "com.nothing.logkit",
    "com.nothing.communitywidgets",
    "com.nothing.icon",
    "com.nothing.games",
    "com.vilykke.lockscreen",
    "com.vzw.hss.widgets.infozone.large",
    "com.vzw.hs.android.modlite",
    "com.verizon.llkagent",
    "com.customermobile.preload.vzw",
    "com.verizon.playphone.gameportal",
    "com.verizon.viewdini",
    "com.vzw.accessories",
    "com.tmobile.m1",
    "com.ironsrc.aura.tmo",
    "com.tmobile.pr.adapt",
    "com.tmobile.echolocate",
    "com.att.tv",
    "com.att.tv.watchtv",
    "com.att.dtv.shaderemote",
    "com.att.dh",
    "com.aetherpal.attdh.se",
    "com.att.android.attsmartwifi",
    "com.matchboxmobile.wisp",
    "com.att.iqi",
    "com.att.mobiletransfer",
    "com.synchronoss.dcs.att.r2g",
    "com.dti.att",
    "com.aura.oobe.att",
    "com.aura.jet.att",
    "com.sprint.zone",
    "com.sprint.fng",
    "com.sprint.w.installer",
    "com.sprint.ce.updater",
    "com.sprint.android.musicplus2033",
    "com.mobitv.client.sprinttvng",
    "com.sprint.international.message",
    "com.sprint.w.v8",
    "com.metropcs.metrozone",
    "com.cricketwireless.minus",
    "es.vodafone.tvonline",
    "com.vodafone.vtv.de",
    "com.aura.oobe.vodafone",
    "com.orange.owtv",
    "com.orange.aura.oobe",
    "com.orange.update",
    "com.orange.mylivebox.fr",
    "com.orange.wifiorange",
    "com.orange.tdd",
    "com.sonymobile.retaildemo",
    "com.sonymobile.support",
    "com.sonymobile.infoapp",
    "com.sonymobile.xperiatransfermobile",
    "com.sonymobile.dropbox.system",
    "com.sonyericsson.idd.agent",
    "com.sonyericsson.warrantytime",
    "com.sony.tvsideview.videoph",
    "com.lge.appbox.client",
    "com.lge.lgworld",
    "com.lge.qhelp.application",
    "com.lge.qhelp",
    "com.lge.vrplayer",
    "com.lge.gallery.vr.wallpaper",
    "com.lge.gallery.collagewallpaper",
    "com.tcl.gamezone",
    "jp.co.sharp.android.emopar.internalcontent",
    "jp.co.sharp.android.emopar.internalcontent2",
    "jp.co.sharp.android.emopar.character.orengin",
    "jp.co.sharp.android.LockWeatherWidget",
    "sharp.jp.android.makersiteappli",
    "com.fairphone.activator",
    "com.tct.endusertest",
    "com.oneplus.gameinstaller",
    "com.google.android.apps.wallpaper.pixel",
    "com.disney.disneyplus",
    "com.audible.application",
    "com.audible.application.kindle",
    "com.amazon.music.tv",
    "com.brave.browser",
    "com.brave.browser_beta",
    "com.apkpure.aegon",
    "cm.aptoide.pt",
    "com.cleanmaster.mguard",
    "com.piriform.ccleaner",
    "com.playrix.gardenscapes",
    "com.playrix.homescapes",
    "com.playrix.township",
    "com.playrix.fishdomdd.gplay",
    "com.dreamgames.royalmatch",
    "com.kiloo.subwaysurf",
    "com.imangi.templerun2",
    "com.ludo.king",
    "com.android.browser",
    "com.duokan.phone.remotecontroller",
    "com.miui.smarttravel",
    "com.mfashiongallery.emag",
    "com.xiaomi.ad.service",
    "android.romstats",
    "com.qiyi.video",
    "com.tencent.qqlive",
    "com.youku.phone",
    "com.netease.cloudmusic",
    "com.tencent.qqmusic",
    "com.kugou.android",
    "com.ximalaya.ting.android",
    "com.ss.android.article.news",
    "com.baidu.searchbox",
    "com.tencent.mtt",
    "com.UCMobile",
    "cn.wps.xiaomi.abroad.lite",
    "com.duokan.phone.remotecontroller.peel.plugin",
    "com.xiaomi.adservice",
    "android.autoinstalls.config.Xiaomi.model",
    "com.block.puzzle.game.hippo.mi",
    "com.crazy.juicer.xm",
    "com.ebay.carrier",
    "com.opera.app.news",
    "com.opera.branding",
    "com.opera.branding.news",
    "com.opera.preinstall",
    "com.lenovo.anyshare.gps",
    "shareit.lite",
    "com.swiftkey.swiftkeyconfigurator",
    "com.swiftkey.languageprovider",
    "com.aura.oobe.bouygues",
    "com.aura.oobe.deutsche",
    "com.dti.telefonica",
    "com.dti.bouyguestelecom",
    "com.ironsource.appcloud.oobe.hutchison",
    "com.altice.android.myapps",
    "com.sfr.android.sfrjeux",
    "de.telekom.tsc",
    "com.wetter.androidclient",
    "com.miui.phone.carriers.overlay.vodafone",
    "com.miui.phone.carriers.overlay.h3g",
    "com.msd.JTClient",
    "com.indivara.jneone",
    "com.sicepat.consumer",
    "com.vidio.android",
    "com.fta.rctitv",
    "com.zte.iptvclient.android.idmnc",
    "tv.mola.app",
    "id.mncdigital.inews",
    "org.detikcom.rss",
    "com.ertanto.kompas.official",
    "mobile.android.tribun",
    "com.skt.tmap.ku",
    "com.skt.skaf.A000Z00040",
    "com.skt.skaf.OA00018282",
    "com.kt.android.showtouch",
    "com.uplus.onphone",
    "com.samsung.android.app.dtv.dmb",
    "com.aura.oobe.samsung",
    "com.aura.oobe.samsung.gl",
    "de.axelspringer.yana.zeropage",
    "com.nttdocomo.android.dmenu2",
    "com.lenovo.leos.appstore",
    "com.zui.browser",
    "com.zui.bugtogo",
    "com.zui.deviceidservice",
    "com.zui.userexperience",
    "com.zui.xlog",
    "com.zui.tassistent",
    "com.lenovo.weathercenter",
    "com.zui.weather",
    "com.aura.oobe.motorola",
    "com.aura.oobe.ml",
    "com.inmobi.weather",
    "com.heytap.datamigration",
    "com.coloros.remoteguardservice",
    "com.coloros.sharescreen",
    "com.coloros.mapcom.frame",
    "com.coloros.onekeylockscreen",
    "com.coloros.wifisecuredetect",
    "com.coloros.shortcuts",
    "com.oplus.riderMode",
    "com.oplus.play",
    "com.oplus.tips",
    "com.oplus.melody",
    "andes.oplus.documentsreader",
    "com.newskyer.draw",
    "com.heytap.headset",
    "com.oneplus.accessory",
    "com.oneplus.twspods",
    "com.oneplus.chargingpilar",
    "com.oneplus.opshelf",
    "net.oneplus.push",
    "net.oneplus.odm",
    "net.oneplus.odm.provider",
    "net.oneplus.commonlogtool",
    "net.oneplus.widget",
    "com.oppo.instant.local.service",
    "com.nearme.themespace",
    "com.vivo.smartremote",
    "com.android.bbkmusic",
    "com.bbk.appstore",
    "com.vivo.minigamecenter",
    "com.vivo.browser.novel.widget",
    "com.vivo.video.widget",
    "com.vivo.widgetweather",
    "com.vivo.dream.weather",
    "com.vivo.weather.provider",
    "com.vivo.car.networking",
    "com.baidu.carlife.vivo",
    "com.vivo.puresearch",
    "com.vivo.countdownwidget",
    "com.vivo.desktopstickers",
    "com.vivo.musicwidgetmix",
    "com.vivo.widget.calendar",
    "com.vivo.widget.gallery",
    "com.vivo.widget.timemanager",
    "com.vivo.timerwidget",
    "com.vivo.dream.clock",
    "com.vivo.dream.music",
    "com.vivo.livewallpaper.box",
    "com.vivo.livewallpaper.boxres",
    "com.vivo.livewallpaper.behavior",
    "com.vivo.livewallpaper.behaviorcity",
    "com.vivo.livewallpaper.behaviormountain",
    "com.bbk.photoframewidget",
    "com.bbk.scene.launcher.theme",
    "com.bbk.theme.resources",
    "com.vivo.simpleiconthemeres",
    "com.shoujiduoduo.ringtone",
    "com.uc.browser.en",
    "com.xtc.originwidget",
    "com.ibimuyu.lockscreen",
    "com.vivo.floatingball",
    "com.vivo.motormode",
    "com.vivo.website",
    "com.vivo.tips",
    "com.vivo.livewallpaper.coffeetime",
    "com.vivo.livewallpaper.coralsea",
    "com.vivo.livewallpaper.floatingcloud",
    "com.vivo.livewallpaper.silk",
    "com.vivo.fuelsummary",
    "com.hihonor.himovie",
    "com.hihonor.music",
    "com.hihonor.weather",
    "com.hihonor.fastapp",
    "com.hihonor.bd",
    "com.hihonor.hiaction",
    "com.hihonor.hifolder",
    "com.hihonor.hitouch",
    "com.hihonor.livewallpaper",
    "com.huawei.himovie.overseas",
    "com.huawei.mirror",
    "com.huawei.android.totemweather",
    "com.huawei.compass",
    "com.huawei.geofence",
    "com.hihonor.android.FloatTasks",
    "com.hihonor.android.hnupgradeguide",
    "com.hihonor.hiview",
    "com.hihonor.hiviewtunnel",
    "com.hihonor.imedia.sws",
    "com.hihonor.airlink",
    "com.hihonor.bluetooth",
    "com.hihonor.hndockbar",
    "com.hihonor.motionservice",
    "com.hihonor.printservice",
    "com.hihonor.audioaccessorymanager",
    "com.hihonor.crossdeviceserviceshare",
    "com.hihonor.desktop.explorer",
    "com.hihonor.handoff",
    "com.microsoftsdk.crossdeviceservicebroker",
    "com.newleaf.app.android.victor",
    "com.transsnet.store",
    "net.bat.store",
    "com.talpa.hibrowser",
    "com.rlk.weathers",
    "com.afmobi.boomplayer",
    "com.transsion.recommendation",
    "com.transsion.telemetry",
    "com.transsion.theme",
    "com.tecno.hioscenter",
    "com.transsion.magicfont",
    "com.transsion.notebook",
    "com.transsion.compass",
    "com.transsion.scanningrecharger",
    "com.transsion.plat.appupdate",
    "com.trassion.batterylab",
    "com.transsion.tecnospot",
    "com.transsion.magicshow",
    "com.transsion.magazineservice",
    "com.transsion.magazineservice.xos",
    "com.transsion.phoenix",
    "com.funbase.xradio",
    "com.transsion.fmradio",
    "com.transsion.videocallenhancer",
    "com.infinix.xshare",
    "com.infinix.xpark",
    "com.transsion.aftersalecalibrationtool",
    "com.transsion.agingfunction",
    "com.transsion.audioshare",
    "com.transsion.audiosmartconnect",
    "com.transsion.auto",
    "com.transsion.autotest.factory",
    "com.transsion.iotservice",
    "com.asus.livedemo",
    "com.asus.nextapp",
    "com.asus.nextappcore",
    "com.asus.benchmarkblocker",
    "com.asus.atd.deviceproperty",
    "com.asus.focusapplistener",
    "com.asus.sysdiagnostic",
    "com.asus.livewallpaper.zf8livewallpaper",
    "com.evenwell.AprUploadService",
    "com.evenwell.mappartner",
    "com.evenwell.pandorasbox",
    "com.evenwell.pandorasbox.app",
    "com.sonymobile.entrance",
    "com.sonymobile.coverapp2",
    "com.sonymobile.assist",
    "com.sonymobile.assist.persistent",
    "com.sonymobile.prediction",
    "com.sonymobile.smartnotification",
    "com.kddi.market",
    "com.lguplus.appstore",
    "com.lguplus.pushagent",
    "com.uplus.oemsearch",
    "com.lge.tdmb",
    "com.lge.qlens",
    "com.lge.iuc",
    "com.lge.lms",
    "com.lge.lgmapui",
    "com.lge.mlt",
    "com.lge.upsell",
    "com.lge.updatecenter",
    "com.lge.snappage",
    "jp.co.softbank.livr",
    "jp.co.yahoo.android.mtop.shortcut",
    "jp.co.yahoo.android.sports.sportsnavi",
]

CAUTION = [
    "com.google.android.accessibility.switchaccess",
    "com.google.android.accessibility.soundamplifier",
    "com.asus.usercenter",
    "com.heytap.usercenter",
    "com.heytap.usercenter.overlay",
    "com.nearme.usercenter",
    "com.oppo.usercenter",
    "com.bbk.cloud",
    "com.coloros.cloud",
    "com.heytap.cloud",
    "com.nearme.cloud",
    "com.transsion.appupdate",
    "com.xiaomi.discover",
    "com.mi.android.globalpersonalassistant",
    "com.samsung.android.da.daagent",
    "com.xiaomi.xmsfkeeper",
    "com.miui.guardprovider",
    "com.samsung.android.app.omcagent",
    "com.facebook.system",
    "com.facebook.services",
    "com.facebook.appmanager",
    "com.google.android.play.games",
    "com.coloros.phonemanager",
    "com.vivo.imanager",
    "com.transsion.phonemaster",
    "com.transsion.phonemanager",
    "com.miui.cleanmaster",
    "com.miui.cleaner",
    "com.realme.securitycheck",
    "com.coloros.healthcheck",
    "com.asus.sysmonitor",
    "cn.nubia.processmanager",
    "cn.nubia.antivirus",
    "com.samsung.android.app.parentalcare",
    "com.hihonor.detectrepair",
    "com.coloros.gamespace",
    "com.coloros.gamespaceui",
    "com.oneplus.gamespace",
    "com.vivo.gamecube",
    "com.vivo.game",
    "com.samsung.android.game.gametools",
    "com.samsung.android.game.gamehome",
    "com.blackshark.gamespace",
    "com.transsion.gamespace",
    "com.transsion.smartpanel",
    "com.itel.smartpanel",
    "com.asus.gamecenter",
    "com.asus.rog.gamecenter",
    "com.hihonor.gameassistant",
    "com.motorola.gamemode",
    "cn.nubia.virtualgamehandle",
    "cn.nubia.keymapcenter",
    "cn.nubia.entertainmenttoolbox",
    "com.xiaomi.migameservice",
    "com.xiaomi.NetworkBoost",
    "com.coloros.note",
    "com.oplus.note",
    "com.oplus.openid",
    "com.android.adservices.api",
    "com.coloros.gallery3d",
    "com.coloros.filemanager",
    "com.coloros.calculator",
    "com.coloros.compass2",
    "com.coloros.soundrecorder",
    "com.coloros.backuprestore",
    "com.coloros.oppomultiapp",
    "com.coloros.childrenspace",
    "com.coloros.focusmode",
    "com.coloros.eyeprotect",
    "com.coloros.healthservice",
    "com.heytap.health",
    "com.coloros.floatassistant",
    "com.coloros.accessibilityassistant",
    "com.coloros.codebook",
    "com.heytap.openid",
    "com.nearme.atlas",
    "com.android.chrome",
    "com.google.android.apps.maps",
    "com.google.android.keep",
    "com.heytap.mcs",
    "com.nearme.statistics.rom",
    "com.oplus.statistics.rom",
    "com.coloros.wallet",
    "com.oplus.pay",
    "com.oplus.postspay",
    "com.oplus.screenrecorder",
    "com.coloros.oshare",
    "com.heytap.opluscarlink",
    "com.oplus.cardigitalkey",
    "com.oplus.ocar",
    "com.oplus.ocloud",
    "com.coloros.translate.engine",
    "com.coloros.sceneservice",
    "com.google.android.apps.docs",
    "com.google.android.calendar",
    "com.android.printspooler",
    "com.oplus.encryption",
    "com.oplus.location",
    "com.oplus.locationproxy",
    "com.oplus.eid",
    "com.rongcard.eidapi",
    "com.google.android.gm",
    "com.google.android.apps.photos",
    "com.google.android.apps.docs.editors.docs",
    "com.google.android.apps.docs.editors.sheets",
    "com.google.android.apps.docs.editors.slides",
    "com.google.android.googlequicksearchbox",
    "com.google.android.apps.nbu.files",
    "com.google.android.projection.gearhead",
    "com.google.ar.lens",
    "com.google.android.tts",
    "com.google.android.calculator",
    "com.google.android.deskclock",
    "com.google.android.contacts",
    "com.google.android.apps.fitness",
    "com.oneplus.health.international",
    "com.oneplus.note",
    "com.oneplus.gallery",
    "com.oneplus.filemanager",
    "com.oneplus.calculator",
    "com.oneplus.soundrecorder",
    "com.oneplus.deskclock",
    "com.realmepay.payments",
    "com.miui.msa.global",
    "com.miui.systemAdSolution",
    "com.xiaomi.mipicks",
    "com.xiaomi.joyose",
    "com.miui.cloudservice",
    "com.miui.cloudbackup",
    "com.miui.gallery",
    "com.mi.android.globalFileexplorer",
    "com.miui.notes",
    "com.miui.calculator",
    "com.android.deskclock",
    "com.miui.weather2",
    "com.xiaomi.scanner",
    "com.xiaomi.payment",
    "com.mipay.wallet.in",
    "com.mi.health",
    "com.samsung.android.weather",
    "com.samsung.android.samsungpass",
    "com.samsung.android.fmm",
    "com.samsung.android.scloud",
    "com.samsung.android.lool",
    "com.samsung.android.spay",
    "com.samsung.android.calendar",
    "com.samsung.android.app.notes",
    "com.samsung.android.app.watchmanager",
    "com.sec.android.app.shealth",
    "com.sec.android.app.sbrowser",
    "com.sec.android.gallery3d",
    "com.sec.android.app.myfiles",
    "com.sec.android.app.clockpackage",
    "com.samsung.android.oneconnect",
    "com.vivo.notes",
    "com.vivo.compass",
    "com.bbk.theme",
    "com.vivo.easyshare",
    "com.vivo.share",
    "com.vivo.pushservice",
    "com.bbk.account",
    "com.yozo.vivo.office",
    "com.android.bbkcalculator",
    "com.android.BBKClock",
    "com.android.bbksoundrecorder",
    "com.android.VideoPlayer",
    "com.vivo.weather",
    "com.vivo.gallery",
    "com.vivo.filemanager",
    "com.transsion.calculator",
    "com.transsion.filemanagerx",
    "com.transsion.health",
    "com.transsion.dualapp",
    "com.transsion.kbmanager",
    "com.transsion.dtsaudio",
    "com.transsion.aod",
    "com.google.android.ambientindication",
    "com.google.android.apps.safetyhub",
    "com.google.android.as",
    "com.google.android.as.oss",
    "com.google.android.apps.wallpaper",
    "com.google.android.apps.walletnfcrel",
    "com.asus.mobilemanager",
    "com.asus.filemanager",
    "com.asus.gallery",
    "com.asus.calculator",
    "com.asus.soundrecorder",
    "com.asus.weather",
    "com.asus.deskclock",
    "com.asus.rog.armoury",
    "com.blackshark.sharkspace",
    "com.blackshark.led",
    "com.nubia.gamespace",
    "com.redmagic.gamespace",
    "com.google.android.adservices.api",
    "com.android.ondevicepersonalization.services",
    "com.google.android.ondevicepersonalization.services",
    "com.google.android.federatedcompute",
    "com.android.federatedcompute.services",
    "com.google.android.configupdater",
    "com.android.hotwordenrollment.okgoogle",
    "com.android.hotwordenrollment.xgoogle",
    "com.google.android.hotwordenrollment.okgoogle",
    "com.finshell.fin",
    "com.tencent.soter.soterserver",
    "com.oplus.sos",
    "com.xiaomi.account",
    "com.xiaomi.simactivate.service",
    "com.samsung.android.app.aodservice",
    "com.samsung.android.app.find",
    "com.transsion.pushservice",
    "com.coloros.backuprestore.remoteservice",
    "com.coloros.alarmclock",
    "com.coloros.calendar",
    "com.coloros.clock",
    "com.coloros.blacklist",
    "com.coloros.blacklistapp",
    "com.coloros.wifibackuprestore",
    "com.coloros.gesture",
    "com.coloros.notificationmanager",
    "com.coloros.mcs",
    "com.coloros.screenshot",
    "com.coloros.securepay",
    "com.coloros.colorfilestand",
    "com.coloros.systemclone",
    "com.oppo.tzupdate",
    "com.oppo.atlas",
    "com.oppo.locationpicker",
    "com.oppo.decrypt",
    "com.oppo.multimedia.dolby",
    "com.oppo.aod",
    "com.oppo.sos",
    "com.nearme.mcs",
    "com.emoji.keyboard.touchpal",
    "com.cootek.smartinputv5.language.oem.tamil",
    "com.android.fmradio",
    "com.caf.fmradio",
    "com.android.stk",
    "com.mediatek.omacp",
    "com.wapi.wapicertmanager",
    "com.oplus.wifibackuprestore",
    "com.oplus.customize.coreapp",
    "com.oplus.audio.effectcenter",
    "com.oplus.multiapp",
    "com.oplus.healthservice",
    "com.miui.fmradio",
    "com.miui.mishare.connectivity",
    "com.miui.securityadd",
    "com.miui.screenshot",
    "com.miui.screenrecorder",
    "com.miui.backup",
    "com.miui.voicetrigger",
    "com.miui.carlink",
    "com.miui.aod",
    "com.miui.wallpaper",
    "com.xiaomi.milinkservice",
    "com.miui.micloudsync",
    "com.xiaomi.nextpay",
    "com.samsung.android.app.memo",
    "com.samsung.android.app.cocktailbarservice",
    "com.samsung.android.spayfw",
    "com.samsung.android.samsungpassautofill",
    "com.samsung.android.mdx",
    "com.samsung.android.allshare.service.fileshare",
    "com.samsung.android.allshare.service.mediashare",
    "com.samsung.android.app.routines",
    "com.samsung.android.galaxycontinuity",
    "com.samsung.android.mirroring",
    "com.samsung.android.sidesync",
    "com.samsung.android.slinkcloud",
    "com.samsung.android.smartface",
    "com.samsung.android.smartmirroring",
    "com.samsung.android.visionintelligence",
    "com.sec.android.desktopmode.uiservice",
    "com.sec.android.easyMover",
    "com.sec.android.service.health",
    "com.sec.spp.push",
    "com.vivo.calendar",
    "com.vivo.email",
    "com.vivo.music",
    "com.vivo.video",
    "com.bbk.calendar",
    "com.bbk.note",
    "com.bbk.weather",
    "com.transsion.backuprestore",
    "com.transsion.calendar",
    "com.transsion.clock",
    "com.transsion.email",
    "com.transsion.filemanager",
    "com.transsion.gallery",
    "com.transsion.music",
    "com.transsion.notes",
    "com.transsion.screenrecorder",
    "com.transsion.video",
    "com.transsion.weather",
    "com.infinix.calendar",
    "com.infinix.gallery",
    "com.infinix.music",
    "com.infinix.notes",
    "com.infinix.weather",
    "com.tecno.calendar",
    "com.tecno.gallery",
    "com.tecno.music",
    "com.tecno.notes",
    "com.tecno.weather",
    "com.itel.calendar",
    "com.itel.gallery",
    "com.itel.music",
    "com.itel.notes",
    "com.itel.weather",
    "com.google.android.apps.healthdata",
    "com.google.android.apps.turbo",
    "com.google.android.apps.carrier.carrierwifi",
    "com.google.android.apps.inputmethod.hindi",
    "com.asus.email",
    "com.asus.music",
    "com.asus.notes",
    "com.asus.photomaster",
    "com.asus.splendid",
    "com.asus.videomaster",
    "com.asus.alwayson",
    "com.asus.appupdater",
    "com.asus.asusbacktap",
    "com.asus.asussettingsbackuphelper",
    "com.asus.audiowizard",
    "com.asus.backuprestore",
    "com.asus.camera",
    "com.asus.configupdater",
    "com.asus.faceunlockservice",
    "com.asus.gamewidget",
    "com.asus.gamewidget.service",
    "com.asus.hbm",
    "com.asus.inadvertentTouch",
    "com.asus.mobilemanagerservice",
    "com.asus.screenrecorder",
    "com.asus.smartcover",
    "com.asus.smartkey",
    "com.asus.smartreading",
    "com.asus.system.api",
    "com.asus.systemcolor",
    "com.asus.themeservice",
    "com.asus.twinapps",
    "com.asus.twinappsservice",
    "com.asus.UpdateLauncher",
    "com.asus.visualmaster",
    "com.asus.weathertime",
    "com.asus.zenmotion",
    "com.blackshark.gallery",
    "com.blackshark.music",
    "com.blackshark.notes",
    "com.blackshark.weather",
    "com.nubia.email",
    "com.nubia.gallery",
    "com.nubia.music",
    "com.nubia.notes",
    "com.nubia.weather",
    "com.google.android.odad",
    "com.google.android.apps.playprotect",
    "com.google.android.aicore",
    "com.google.android.ims",
    "com.google.android.healthconnect.controller",
    "com.google.ambient.streaming",
    "com.google.android.apps.privacy.wildlife",
    "com.google.audio.hearing.visualization.accessibility.scribe",
    "com.google.android.apps.pixel.dcservice",
    "com.google.android.apps.googleassistant",
    "com.samsung.android.sm.devicesecurity",
    "com.samsung.android.fast",
    "com.samsung.android.authfw",
    "com.samsung.android.knox.attestation",
    "com.samsung.android.biometrics.app.setting",
    "com.microsoft.office.outlook",
    "com.microsoft.teams",
    "com.microsoft.skydrive",
    "com.microsoft.authenticator",
    "com.microsoft.scmx",
    "com.microsoft.launcher",
    "com.google.android.devicelockcontroller",
    "com.android.devicelockcontroller",
    "com.kredivo.android",
    "com.finaccel.android",
    "com.akulaku.android",
    "com.akulaku.credit",
    "id.homecredit.myhomecredit",
    "com.homecredit.myhomecredit",
    "com.indodana.app",
    "com.payjoy.access",
    "com.payjoy.lock",
    "com.samsung.android.finance",
    "com.samsung.android.samsungfinanceplus",
    "com.roblox.client",
    "com.mobile.legends",
    "com.tencent.ig",
    "com.dts.freefireth",
    "com.miHoYo.GenshinImpact",
    "com.activision.callofduty.shooter",
    "com.levelinfinite.sgameGlobal",
    "com.tencent.tmgp.sgame",
    "com.riotgames.league.wildrift",
    "com.ea.gp.fifamobile",
    "jp.konami.pesam",
    "com.supercell.brawlstars",
    "com.supercell.clashroyale",
    "com.supercell.clashofclans",
    "com.epicgames.fortnite",
    "com.ea.gp.apexlegendsmobilefps",
    "com.netease.arena",
    "com.netease.newspike",
    "com.proximabeta.mf.uamo",
    "com.HoYoverse.hkrpgoversea",
    "com.kurogame.wutheringwaves.global",
    "com.YoStarEN.Arknights",
    "com.nexon.bluearchive",
    "com.tencent.iglite",
    "com.dts.freefiremax",
    "com.mobilelegends.hwag",
    "com.facebook.katana",
    "com.instagram.android",
    "com.zhiliaoapp.musically",
    "com.ss.android.ugc.trill",
    "com.snapchat.android",
    "com.pinterest",
    "com.twitter.android",
    "com.linkedin.android",
    "com.shopee.id",
    "com.tokopedia.tkpd",
    "com.lazada.android",
    "com.amazon.mShop.android.shopping",
    "in.amazon.mShop.android.shopping",
    "com.ebay.mobile",
    "com.alibaba.aliexpresshd",
    "com.wish.wish",
    "com.flipkart.android",
    "com.myntra.android",
    "com.agoda.mobile.consumer",
    "com.booking",
    "com.traveloka.android",
    "com.grabtaxi.passenger",
    "com.gojek.app",    "com.evenwell.camera2",
    "com.hmdglobal.camera2",
    "com.hmdglobal.app.camera",
    "com.evenwell.fmradio",
    "com.hmdglobal.app.fmradio",
    "com.evenwell.bokeheditor",
    "com.hmdglobal.app.bokeheditor",
    "com.hmdglobal.app.cinemaeditor",
    "com.evenwell.hdrservice",
    "com.evenwell.whitebalance",
    "com.hmdglobal.app.puredisplay",
    "com.evenwell.SettingsUtils",
    "com.evenwell.providers.weather",
    "com.evenwell.weatherservice",
    "com.evenwell.pushagent",
    "com.evenwell.CPClient",
    "com.hmdglobal.app.omacp",
    "com.evenwell.dataagent",
    "com.evenwell.DeviceMonitorControl",
    "com.evenwell.foxlauncher.partner",
    "com.hmdglobal.app.activation",
    "com.hmdglobal.app.customizationclient",
    "com.hmdglobal.app.myphonehelper",
    "com.mi.android.globalminusscreen",
    "com.mi.globalminusscreen",
    "com.hihonor.health",
    "com.hihonor.hnoffice",
    "com.hihonor.notepad",
    "com.hihonor.calendar",
    "com.hihonor.deskclock",
    "com.hihonor.calculator",
    "com.hihonor.photos",
    "com.hihonor.filemanager",
    "com.hihonor.email",
    "com.hihonor.android.totemweather",
    "com.hihonor.android.fmradio",
    "com.hihonor.soundrecorder",
    "com.hihonor.screenrecorder",
    "com.hihonor.camera",
    "com.hihonor.koBackup",
    "com.hihonor.hncloud",
    "com.hihonor.android.clone",
    "com.hihonor.android.instantshare",
    "com.hihonor.wallet",
    "com.hihonor.android.pushagent",
    "com.hihonor.systemmanager",
    "com.hihonor.aod",
    "com.hihonor.search",
    "com.hihonor.searchservice",
    "com.hihonor.brain",
    "com.hihonor.aipluginengine",
    "com.hihonor.magichome",
    "com.hihonor.lens",
    "com.hihonor.videoeditor",
    "com.hihonor.ridemode",
    "com.hihonor.powergenie",
    "com.hihonor.omacp",
    "com.hihonor.contacts.sync",
    "com.hihonor.keychain",
    "com.hihonor.iconnect",
    "com.hihonor.nearby",
    "com.hihonor.controlcenter",
    "com.hihonor.pcassistant",
    "com.hihonor.linktowindowsservice",
    "com.hihonor.android.mirrorshare",
    "com.hihonor.android.wfdft",
    "com.hihonor.parentcontrol",
    "com.hihonor.scanner",
    "com.huawei.android.pushagent",
    "com.huawei.wallet",
    "com.huawei.android.hwpay",
    "com.huawei.intelligent",
    "com.huawei.vassistant",
    "com.huawei.videoeditor",
    "com.huawei.parentcontrol",
    "com.huawei.health",
    "com.realme.findphone.client2",
    "com.os.docvault",
    "com.mi.healthglobal",
    "com.miui.antispam",
    "com.miui.audioeffect",
    "com.miui.cloudservice.sysbase",
    "com.miui.contentcatcher",
    "com.miui.extraphoto",
    "com.miui.fm",
    "com.miui.fmservice",
    "com.miui.huanji",
    "com.miui.maintenancemode",
    "com.miui.newmidrive",
    "com.miui.providers.weather",
    "com.miui.securityinputmethod",
    "com.miui.tsmclient",
    "com.miui.virtualsim",
    "com.miui.vpnsdkmanager",
    "com.miui.vsimcore",
    "com.xiaomi.bluetooth",
    "com.xiaomi.calendar",
    "com.xiaomi.channel",
    "com.xiaomi.digitalkey",
    "com.xiaomi.jr",
    "com.xiaomi.location.fused",
    "com.xiaomi.mi_connect_service",
    "com.xiaomi.mircs",
    "com.xiaomi.mirror",
    "com.xiaomi.mis",
    "com.xiaomi.pass",
    "com.xiaomi.smarthome",
    "com.xiaomi.trustservice",
    "com.xiaomi.upnp",
    "com.xiaomi.vipaccount",
    "com.miui.audiomonitor",
    "com.miui.cotaservice",
    "com.miui.face",
    "com.miui.freeform",
    "com.miui.mediaeditor",
    "com.miui.miinput",
    "com.miui.misound",
    "com.miui.zman",
    "com.xiaomi.aicr",
    "com.xiaomi.aiservice",
    "com.xiaomi.cameramind",
    "com.xiaomi.market",
    "com.xiaomi.mbnloader",
    "com.xiaomi.miplay_client",
    "com.miui.miwallpaper",
    "com.miui.notification",
    "com.xiaomi.powerchecker",
    "cn.nubia.accounts",
    "cn.nubia.applockmanager",
    "cn.nubia.cloud",
    "cn.nubia.databackup",
    "cn.nubia.diyaod",
    "cn.nubia.doubleapp",
    "cn.nubia.edge",
    "cn.nubia.extcard",
    "cn.nubia.faceid",
    "cn.nubia.fastpair",
    "cn.nubia.gallery3d",
    "cn.nubia.harassintercept",
    "cn.nubia.neopush",
    "cn.nubia.paycomponent",
    "cn.nubia.zappdatabackup",
    "com.zte.faceverify",
    "com.zte.privacyzone",
    "com.zte.weather",
    "com.zte.zbackup.platservice",
    "cn.nubia.calendar.preset",
    "cn.nubia.dynamicwallpaper",
    "cn.nubia.filebrowser",
    "cn.nubia.forbid.selfstart.provider",
    "cn.nubia.gallerylockscreen",
    "cn.nubia.gamenotes",
    "cn.nubia.myfile",
    "cn.nubia.packageoptimization",
    "cn.nubia.photoeditor",
    "cn.nubia.share",
    "cn.nubia.supersnap",
    "cn.nubia.theme.apply",
    "cn.nubia.thememanager",
    "cn.nubia.touping",
    "cn.nubia.video",
    "com.zte.beautify",
    "com.zte.contacts.sub",
    "com.zte.heartyservice.strategy",
    "cn.nubia.deskclock.preset",
    "cn.nubia.fan",
    "cn.nubia.gamehelpmodule",
    "cn.nubia.gamehighlights",
    "cn.nubia.gamelauncher",
    "cn.nubia.gamepi",
    "cn.nubia.gpu.drivers",
    "cn.nubia.monitor",
    "cn.nubia.musicpicker.preset",
    "cn.nubia.powersaving",
    "cn.nubia.security2",
    "cn.nubia.ziconunity",
    "com.zte.mifavor.theme.resource",
    "com.motorola.aiservices",
    "com.motorola.android.fmradio",
    "com.motorola.appdirectedsmsproxy",
    "com.motorola.audiomonitor",
    "com.motorola.audiorecorder",
    "com.motorola.batterycare",
    "com.motorola.blur.service.blur",
    "com.motorola.callredirectionservice",
    "com.motorola.camera2",
    "com.motorola.camera3",
    "com.motorola.dolby.dolbyui",
    "com.motorola.dynamicvolume",
    "com.motorola.easyprefix",
    "com.motorola.email",
    "com.motorola.faceunlock",
    "com.motorola.faceunlocktrustagent",
    "com.motorola.fmplayer",
    "com.motorola.frameworks.singlehand",
    "com.motorola.installer",
    "com.motorola.mobiledesktop",
    "com.motorola.mobiledesktop.core",
    "com.motorola.motcameradesktop",
    "com.motorola.moto",
    "com.motorola.motodisplay",
    "com.motorola.motofpstouch",
    "com.motorola.motolights",
    "com.motorola.mykey",
    "com.motorola.paramupdater",
    "com.motorola.personalize",
    "com.motorola.photoeditor",
    "com.motorola.ptt.prip",
    "com.motorola.screenshoteditor",
    "com.motorola.securevault",
    "com.motorola.securityhub",
    "com.motorola.securityhubext",
    "com.motorola.spaces",
    "com.motorola.systemserver",
    "com.motorola.telprov",
    "com.motorola.timeweatherwidget",
    "com.motorola.VirtualUiccPayment",
    "com.motorola.coresettingsext",
    "com.motorola.entitlement",
    "com.motorola.freeform",
    "com.motorola.smart5g",
    "com.nothing.applocker",
    "com.nothing.smartcenter",
    "com.nothing.cmf.watch",
    "com.nothing.weather",
    "com.nothing.camera",
    "com.nothing.cardservice",
    "com.nothing.dirac",
    "com.nothing.dirac.DMP",
    "com.nothing.hearthstone",
    "com.nothing.soundrecorder",
    "com.nothing.wallpapersstub",
    "com.nothing.wallpaper",
    "com.nothing.gallery",
    "com.nothing.glyph.composer",
    "com.nothing.ntessentialspace",
    "com.nothing.ntessentialrecorder",
    "com.nothing.essentialintelligence",
    "com.nothing.essentialapps",
    "com.nothing.essential.search",
    "com.nothing.user.center",
    "com.nothing.appservice",
    "com.nothing.glyphnotification",

    "com.vzw.hss.myverizon",
    "com.vzbusiness",
    "com.vcast.mediamanager",
    "com.verizon.messaging.vzmsgs",
    "com.vzw.ecid",
    "com.securityandprivacy.android.verizon.vms",
    "com.asurion.android.verizon.vms",
    "com.verizon.familybase.parent",
    "com.verizon.familybase.companion",
    "com.verizon.myfios",
    "com.verizon.homeapp",
    "com.visiblemobile.flagship",
    "com.motricity.verizon.ssodownloadable",
    "com.verizon.loginengine.unbranded",
    "com.verizon.mips.services",
    "com.telecomsys.directedsms.android.SCG",
    "com.samsung.vvm",
    "com.samsung.vmmhux",
    "com.tmobile.tuesdays",
    "com.tmobile.pr.mytmobile",
    "com.tmobile.services.nameid",
    "com.tmobile.vvm.application",
    "com.att.myWireless",
    "com.att.personalcloud",
    "com.att.mobilesecurity",
    "com.att.callprotect",
    "com.att.mobile.android.vvm",
    "com.samsung.attvvm",
    "com.att.csoiam.mobilekey",
    "com.locationlabs.cni.att",
    "com.asurion.android.protech.att",
    "com.asurion.android.mobilerecovery.att",
    "com.sprint.care",
    "com.sprint.safefound",
    "com.locationlabs.finder.sprint",
    "com.hyperlync.Sprint.Backup",
    "com.hyperlync.Sprint.CloudBinder",
    "com.asurion.home.sprint",
    "com.asurion.android.mobilerecovery.sprint",
    "com.sprint.ecid",
    "com.sprint.ms.cnap",
    "com.nuance.nmc.sihome.metropcs",
    "com.mizmowireless.acctmgt",
    "com.mizmowireless.vvm",
    "com.uscc.myaccount",
    "com.prepaid",
    "com.myvodafoneapp",
    "com.appseleration.android.selfcare",
    "es.vodafone.mobile.mivodafone",
    "com.vodafone.mCare",
    "com.vodafone.selfservis",
    "com.vodafone.smartlife",
    "com.orange.orangeetmoi",
    "com.orange.miorange",
    "com.orange.mysosh",
    "com.orange.mail.fr",
    "com.orange.vvm",
    "com.orange.securite",
    "com.telkomsel.telkomselcm",
    "com.apps.MyXL",
    "com.pure.indosat.care",
    "com.smartfren",
    "com.sonyericsson.music",
    "com.sonyericsson.album",
    "com.sonymobile.email",
    "com.sonymobile.xperiaweather",
    "com.sonyericsson.organizer",
    "com.sonyericsson.photoeditor",
    "com.sonymobile.moviecreator",
    "com.sonymobile.scan3d",
    "com.sonyericsson.fmradio",
    "com.sonymobile.runtimeskinning.core",
    "com.lge.lgaccount",
    "com.lge.cloudhub",
    "com.lge.email",
    "com.lge.exchange",
    "com.lge.bnr",
    "com.lge.bnr.launcher",
    "com.lge.filemanager",
    "com.lge.hifirecorder",
    "com.lge.signboard",
    "com.lge.phonemanagement",
    "com.lge.drmservice",
    "com.tcl.android.wallpaper",
    "com.tcl.screenrecorder",
    "com.tct.nxtvision_ui",
    "jp.co.sharp.android.emopar",
    "jp.co.sharp.android.emopa.systemservice",
    "jp.co.sharp.android.emopa.overlayservice",
    "jp.co.sharp.android.gaming",
    "jp.co.sharp.android.gaming2",
    "jp.co.sharp.android.gamingbasemodule",
    "jp.co.sharp.android.friendlink",
    "jp.co.sharp.android.smarthomehub",
    "com.fairphone.myfairphone",
    "com.fp.camera",
    "com.fp5.camera",
    "com.oneplus.aod",
    "com.oneplus.instant.translation",
    "com.oneplus.backuprestore.remoteservice",
    "com.oneplus.factorymode",
    "com.oneplus.specialtest",
    "com.oneplus.engmode",
    "com.google.android.apps.dreamliner",
    "com.google.android.apps.pixel.psi",
    "com.samsung.android.applock",
    "com.samsung.android.app.sprotect",
    "com.google.android.apps.pixel.creativeassistant",
    "com.samsung.android.aicore",
    "com.samsung.android.intellivoiceservice",
    "com.samsung.android.intelligence.voice",
    "com.samsung.android.app.interpreter",
    "com.samsung.android.smartsuggestions",
    "com.samsung.android.callassistant",
    "com.samsung.android.offline.languagemodel",
    "com.samsung.android.vision.model",
    "com.samsung.android.scs",
    "com.samsung.android.visual.cloudcore",
    "com.vivo.ai.copilot",
    "com.vivo.voicewakeup",
    "com.hihonor.magicvoice",
    "com.facebook.stella",
    "com.whatsapp",
    "com.whatsapp.w4b",
    "com.gamepass",
    "com.amazon.dee.app",
    "com.symantec.mobilesecurity",
    "com.kms.free",
    "id.dana",
    "ovo.id",
    "com.gojek.gopay",
    "com.shopeepay.id",
    "com.beeasy.airpay",
    "com.beeasy.toppay",
    "com.telkom.mwallet",
    "com.isaku.app",
    "com.bca.sakuku",
    "io.silvrr.installment",
    "com.pubg.krmobile",
    "com.vng.pubgmobile",
    "com.rekoo.pubgm",
    "com.pubg.imobile",
    "com.tencent.tmgp.pubgmhd",
    "com.tencent.tmgp.kr.codm",
    "com.miniclip.eightballpool",
    "com.android.quicksearchbox",
    "com.android.thememanager",
    "com.android.calendar",
    "com.android.email",
    "com.android.fileexplorer",
    "com.android.soundrecorder",
    "com.android.midrive",
    "com.milink.service",
    "com.xiaomi.micloud.sdk",
    "com.miui.accessibility",
    "cn.wps.moffice_eng",
    "cn.wps.moffice_eng.xiaomi.lite",
    "com.mipay.wallet",
    "com.miui.nextpay",
    "com.miui.xiaomi.payment",
    "org.mipay.android.manager",
    "com.unionpay.tsmservice.mi",
    "com.unionpay",
    "com.eg.android.AlipayGphone",
    "com.eastmoney.andriod.berlin",
    "com.baidu.input_mi",
    "com.sohu.inputmethod.sogou.xiaomi",
    "com.iflytek.inputmethod.miui",
    "com.tencent.mm",
    "com.tencent.mobileqq",
    "com.sina.weibo",
    "com.zhihu.android",
    "com.xingin.xhs",
    "com.taobao.taobao",
    "com.tmall.wireless",
    "com.jingdong.app.mall",
    "com.xunmeng.pinduoduo",
    "com.achievo.vipshop",
    "com.sankuai.meituan",
    "me.ele",
    "com.wuba",
    "com.anjuke.android.app",
    "com.sdu.didi.psnger",
    "ctrip.android.view",
    "com.Qunar",
    "com.taobao.trip",
    "tv.danmaku.bili",
    "com.ss.android.ugc.aweme",
    "com.smile.gifmaker",
    "com.autonavi.minimap",
    "com.baidu.BaiduMap",
    "com.facemoji.lite.xiaomi",
    "com.mi.globallayout",
    "com.mipay.wallet.id",
    "com.micredit.in",
    "com.facebook.lite",
    "com.facebook.orca",
    "com.xiaomi.wearable",
    "com.xiaomi.hm.health",
    "com.huami.watch.hmwatchmanager",
    "com.xiaomi.entitlement.o2",
    "com.rongcard.eid",
    "de.zalando.mobile",
    "fr.vinted",
    "com.asos.app",
    "com.ebay.kleinanzeigen",
    "com.ryanair.cheapflights",
    "com.mttnow.droid.easyjet",
    "de.hafas.android.db",
    "com.vsct.vsc.mobile.horaireetresa.android",
    "blibli.mobile.commerce",
    "com.bukalapak.android",
    "com.tiket.gits",
    "com.bca",
    "com.bca.mybca.omni.android",
    "id.co.bri.brimo",
    "id.bmri.livin",
    "id.bni.wondr",
    "src.com.bni",
    "com.linkdokter.halodoc.android",
    "com.ruangguru.livestudents",
    "com.kakao.talk",
    "com.nhn.android.search",
    "com.ktshow.cs",
    "com.lguplus.mobile.cs",
    "com.lguplus.lgusetting",
    "com.samsung.android.spaymini",
    "com.mygalaxy",
    "com.opera.max.oem",
    "com.samsung.ecomm.global.in",
    "com.felicanetworks.mfm.main",
    "com.felicanetworks.mfc",
    "com.felicanetworks.mfs",
    "com.google.android.gms.pay.sidecar",
    "com.mobilesuica.msb.android",
    "com.nttdocomo.android.docomoset",
    "com.lenovo.leos.cloud.sync",
    "com.lenovo.lsf.user",
    "com.zui.wallet",
    "com.zui.antitheft",
    "com.zui.safecenter",
    "com.zui.game.service",
    "com.lenovo.legionzone",
    "com.lenovo.levoice_notes",
    "com.lenovo.levoice.caption",
    "com.lenovo.levoice_agent",
    "com.zui.calendar",
    "com.zui.calculator",
    "com.zui.recorder",
    "com.motorola.dimo",
    "com.heytap.vip",
    "com.heytap.htms",
    "com.coloros.findmyphone",
    "com.coloros.securityguard",
    "com.coloros.translate",
    "com.coloros.familyguard",
    "com.oplus.account",
    "com.oplus.member",
    "com.oneplus.member",
    "com.oppo.store",
    "com.oneplus.ifaaservice",
    "com.unionpay.tsmservice",
    "com.finshell.wallet",
    "com.tongcheng.android",
    "com.dianping.v1",
    "com.oplus.game.empowerment.folder",
    "com.heytap.mall",
    "com.oneplus.backuprestore",
    "com.oneplus.card",
    "com.oneplus.store",
    "com.oneplus.account",
    "com.vivo.agent",
    "com.vivo.translator",
    "com.iqoo.secure",
    "com.vivo.safecenter",
    "com.vivo.wallet",
    "com.vivo.wallet.appwidget",
    "com.vivo.quickpay",
    "com.vivo.card",
    "com.vivo.gametrain",
    "com.vivo.familycare.widget",
    "com.vivo.space",
    "com.vivo.doubleinstance",
    "com.vivo.smartanswer",
    "com.vivo.remoteassistant",
    "com.vivo.widget.cleanspeed",
    "com.hihonor.translator",
    "com.hihonor.vassistant",
    "com.hihonor.yoyo",
    "com.hihonor.hicard",
    "com.hihonor.stylus",
    "com.huawei.fido.uafclient",
    "com.huawei.hidisk",
    "com.huawei.ihealth",
    "com.hihonor.assetsync",
    "com.hihonor.assetsyncservice",
    "com.hihonor.awareness",
    "com.hihonor.hnpanpayservice",
    "com.hihonor.numberidentity",
    "com.hihonor.remotepassword",
    "com.hihonor.securitypluginbase",
    "com.hihonor.synergy",
    "com.hihonor.game.kitserver",
    "com.hihonor.HnMultiScreenShot",
    "com.hihonor.iaware",
    "com.hihonor.smartshot",
    "com.hihonor.lbs",
    "com.hihonor.privatespace",
    "com.hihonor.associateassistant",
    "com.hihonor.hisight",
    "com.hihonor.hnbluetoothpencilmanager",
    "com.einnovation.temu",
    "com.transsion.wallet.infinix",
    "com.transsion.wallet.tecno",
    "com.transsion.safe",
    "com.transsion.tabe",
    "com.transsion.wezone",
    "com.transsion.healthlife",
    "com.transsion.cleanmanager",
    "com.trassion.infinix.xclub",
    "com.transsion.aisettings",
    "com.transsion.kolun.aiservice",
    "com.transsion.kolun.assistant",
    "com.transsion.letswitch",
    "com.futuredial.asusdatatransfer",
    "com.futuredial.asuslocalbackup",
    "com.evenwell.custmanager",
    "com.kddi.disasterapp",
    "com.felicanetworks.mfw.a.boot",
    "com.felicanetworks.mfw.a.main",
    "com.cnas.main",
    "com.cnas.service",
    "com.cnas.terms",
    "com.lge.lgpay",
    "com.lge.lgassistant",
    "com.lge.myplace",
    "com.lge.myplace.engine",
    "com.lge.twophone",
    "com.lge.lifetracker",
    "com.lge.gametuner",
    "jp.co.softbank.OfficialApp",
    "jp.co.softbank.wispr.froyo",
    "jp.co.yahoo.android.paypayfleamarket",
    "com.mcafee.vsm_android_sbm",
    "jp.co.bbss.android.security.sagiwall_softbank",
    "com.sec.android.app.billing",
    "com.sprint.topup",
    "com.jio.myjio",
    "com.airtel.myairtel",
    "com.google.android.apps.wellbeing",
    "com.coloros.digitalwellbeing",
    "com.realme.wellbeing",
    "com.heytap.health.international",
    "cn.nubia.heartrate",
    "com.oneplus.opsports",
    "com.vivo.healthcode",
    "com.vivo.healthwidget",
    "com.google.android.apps.wear.companion",
    "com.samsung.android.app.watchmanagerstub",
    "com.oneplus.opwlb",
    "com.oneplus.brickmode",
    "com.oplus.studycenter",
    "com.hongen.app.word",
    "com.google.android.apps.translate",
    "com.microsoft.translator",
    "com.miui.translation.kingsoft",
    "com.miui.translation.xmcloud",
    "com.miui.translation.youdao",
    "com.miui.translationservice",
    "com.google.android.apps.books",
    "com.amazon.kindle",
    "com.duokan.reader",
    "com.heytap.reader",
    "com.dragon.read",
    "jp.co.yahoo.android.ebookjapan.preinstall",
    "com.transsion.childmode",
    "com.samsung.android.kidsinstaller",
    "com.jideos.jnotes",
    "com.google.android.apps.tachyon",
    "com.skype.raider",
    "com.microsoft.office.lync15",
    "com.jio.join",
    "com.realmecomm.app",
    "com.transsion.infinix.xclub",
    "com.infinix.xclub",
    "com.mi.global.pocobbs",
    "com.mi.global.bbs",
    "com.miui.enbbs",
    "com.asus.zentalk",
    "com.lenovo.club.app",
    "com.oneplus.bbs",
    "net.oneplus.forums",
    "com.transsion.hiparty",
    "com.samsung.android.app.social",
    "com.samsung.android.voc",
    "com.samsung.android.mateagent",
    "com.kaixinkan.ugc.video",
    "com.kaixinkan.ugc.video.atom",
    "com.mi.liveassistant",
    "com.google.android.apps.pixel.relationships",
    "com.huawei.contactscamcard",
]

SAFE_SET = set(SAFE)
CAUTION_SET = set(CAUTION)

NEVER = {
    "android",
    "com.android.bluetooth",
    "com.android.camera2",
    "com.android.cellbroadcastreceiver",
    "com.android.certinstaller",
    "com.android.contacts",
    "com.android.ims",
    "com.android.inputmethod.latin",
    "com.android.keychain",
    "com.android.launcher",
    "com.android.launcher3",
    "com.android.mms",
    "com.android.nfc",
    "com.android.packageinstaller",
    "com.android.permissioncontroller",
    "com.android.phone",
    "com.android.providers.contacts",
    "com.android.providers.downloads",
    "com.android.providers.media",
    "com.android.providers.media.module",
    "com.android.providers.settings",
    "com.android.providers.telephony",
    "com.android.server.telecom",
    "com.android.settings",
    "com.android.systemui",
    "com.android.telephony",
    "com.android.vending",
    "com.android.wifi",
    "com.coloros.bootreg",
    "com.coloros.camera",
    "com.coloros.contacts",
    "com.coloros.keyboard",
    "com.coloros.launcher",
    "com.coloros.oppoguardelf",
    "com.coloros.safecenter",
    "com.coloros.scenemode",
    "com.coloros.securitycenter",
    "com.coloros.securitykeyboard",
    "com.google.android.dialer",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.google.android.packageinstaller",
    "com.google.android.permissioncontroller",
    "com.mediatek.ims",
    "com.nearme.instant.platform",
    "com.nearme.romupdate",
    "com.oplus.aod",
    "com.oplus.athena",
    "com.oplus.sau",
    "com.oplus.sauhelper",
    "com.oplus.securitykeyboard",
    "com.oppo.camera",
    "com.oppo.launcher",
    "com.oppo.ota",
    "com.oppo.safe",
    "com.qualcomm.qti.telephonyservice",
    "com.termux",
    "com.touchtype.swiftkey",
    "moe.shizuku.privileged.api",
    "com.google.android.apps.messaging",
    "com.google.android.marvin.talkback",
    "com.google.android.webview",
    "com.oneplus.launcher",
    "net.oneplus.launcher",
    "com.oneplus.dialer",
    "com.oneplus.mms",
    "com.realme.launcher",
    "com.miui.home",
    "com.miui.packageinstaller",
    "com.miui.securitycenter",
    "com.xiaomi.finddevice",
    "com.miui.powerkeeper",
    "com.xiaomi.xmsf",
    "com.sec.android.app.launcher",
    "com.samsung.android.messaging",
    "com.samsung.android.samsungaccount",
    "com.sec.android.inputmethod",
    "com.samsung.android.incallui",
    "com.vivo.launcher",
    "com.bbk.launcher2",
    "com.vivo.pem",
    "com.transsion.XOSLauncher",
    "com.transsion.hilauncher",
    "com.facemoji.lite.transsion",
    "com.transsion.otaupdate",
    "com.google.android.apps.nexuslauncher",
    "com.google.android.inputmethod.latin",
    "com.asus.launcher",
    "com.asus.messaging",
    "com.blackshark.launcher",
    "com.nubia.launcher",
    "cn.nubia.launcher",
    "com.nubia.otaupdate",
    "com.coloros.recents",
    "com.coloros.sau",
    "com.coloros.securitypermission",
    "com.oplus.securitypermission",
    "com.coloros.wirelesssettings",
    "com.coloros.simsettings",
    "com.coloros.providers.downloads.ui",
    "com.coloros.mms",
    "com.coloros.dialer",
    "com.oppo.dialer",
    "com.oppo.mms",
    "com.oppo.contacts",
    "com.oppo.inputmethod",
    "com.samsung.android.knox.containeragent",
    "com.sec.enterprise.knox.cloudmdm.smdms",
    "com.vivo.camera",
    "com.vivo.contacts",
    "com.vivo.dialer",
    "com.vivo.sms",
    "com.transsion.camera",
    "com.transsion.contacts",
    "com.transsion.dialer",
    "com.transsion.launcher",
    "com.transsion.sms",
    "com.infinix.launcher",
    "com.tecno.launcher",
    "com.itel.launcher",
    "com.google.android.cellbroadcastreceiver",
    "com.google.android.captiveportallogin",
    "com.google.android.networkstack",
    "com.google.android.modulemetadata",
    "com.google.android.ext.services",
    "com.google.android.overlay.modules.permissioncontroller.forframework",
    "com.asus.asusincallui",
    "com.asus.contacts",
    "com.asus.dialer",
    "com.asus.ime",
    "com.asus.keyboard",
    "com.blackshark.camera",
    "com.blackshark.contacts",
    "com.blackshark.dialer",
    "com.blackshark.sms",
    "com.nubia.camera",
    "com.nubia.contacts",
    "com.nubia.dialer",
    "com.nubia.sms",
    "com.zte.camera",
    "com.zte.contacts",
    "com.zte.dialer",
    "com.zte.launcher",
    "com.zte.mms",
    "com.samsung.android.kgclient",
    "com.evenwell.managedprovisioning",
    "com.evenwell.permissiondetection",
    "com.evenwell.OTAUpdate",
    "com.hmdglobal.app.fotaclient",
    "com.hmd.face.service",
    "com.mi.android.globallauncher",
    "com.hihonor.android.launcher",
    "com.hihonor.contacts",
    "com.hihonor.systemserver",
    "com.hihonor.ouc",
    "com.hihonor.systemappsupdater",
    "com.hihonor.id",
    "com.hihonor.inputmethod",
    "com.baidu.input_honor",
    "com.hihonor.securityserver",
    "androidhnext",
    "com.hihonor.fido.uafclient",
    "com.huawei.android.launcher",
    "com.huawei.contacts",
    "com.huawei.hwid",
    "com.huawei.android.hwouc",
    "com.baidu.input_huawei",    "com.miui.core",
    "com.miui.euicc",
    "com.miui.global.packageinstaller",
    "com.miui.securitycore",
    "com.xiaomi.phone",
    "cn.nubia.bluetooth.opp",
    "cn.nubia.systemupdate",
    "cn.nubia.upgradeservice",
    "com.zte.fingerprints",
    "com.zte.mifavor.launcher",
    "com.zte.mifavor.launcher.adapter",
    "com.zte.mifavor.launcher.resource",
    "cn.nubia.bootanimationinfo",
    "cn.nubia.contacts",
    "cn.nubia.controlcenter",
    "com.zte.linkspeedup",
    "com.zte.powersavemode",
    "com.zte.zdm.omacp",
    "com.motorola.launcher3",
    "com.motorola.android.providers.settings",
    "com.motorola.audiofx",
    "com.motorola.timezonedata",
    "com.motorola.android.fota",
    "com.motorola.ccc.ota",
    "com.motorola.setup",
    "com.motorola.thermalservice",
    "com.motorola.msimsettings",
    "com.motorola.carrierconfig",
    "com.motorola.rcsConfigService",
    "com.motorola.nfc",
    "com.nothing.launcher",
    "com.nothing.systemuitool",
    "com.nothing.OfflineOTAUpgradeApp",
    "com.nothing.thirdparty",
    "ly.nothing.glyph.service",
    "com.asus.dm",
    "com.asus.lockscreen2",
    "com.asus.powersaver",
    "com.asus.sarprotection",
    "com.asus.theme.color.asusui",
    "com.asus.theme.color.rog",
    "com.asus.wifi.resources.overlay",

    "com.samsung.android.knoxguard",
    "com.microsoft.windowsintune.companyportal",
    "com.google.android.apps.work.clouddpc",
    "com.google.android.apps.enterprise.dmagent",
    "com.google.android.gms.supervision",
    "com.hmdglobal.enterprise.api",
    "com.motorola.ccc.devicemanagement",
    "com.motorola.enterprise.adapter.service",
    "com.motorola.enterprise.service",
    "cn.nubia.setupwizard",
    "com.asus.setupwizard",
    "com.evenwell.SetupWizard",
    "com.evenwell.factorywizard",
    "com.google.android.setupwizard",
    "com.google.android.pixel.setupwizard",
    "com.hmdglobal.app.setupwizardext",
    "com.zte.setupwizard",
    "com.aura.oobe",
    "com.aura.oobe.solutions",
    "com.google.android.apps.setupwizard.searchselector",
    "com.google.android.onetimeinitializer",
    "com.vzw.apnlib",
    "com.vzw.apnservice",
    "com.verizon.obdm",
    "com.verizon.obdm_permissions",
    "com.verizon.remoteSimlock",
    "com.verizon.services",
    "com.tmobile.simlock",
    "com.tmobile.rsuapp",
    "com.att.deviceunlock",
    "com.sprint.ms.smf.services",
    "com.sprint.psdg.sw",
    "com.sprint.ms.cdm",
    "com.sec.omadmspr.syncmlphoneif",
    "com.sonyericsson.textinput.chinese",
    "com.sonymobile.pobox",
    "com.lge.launcher2",
    "com.lge.launcher3",
    "com.lge.easyhome",
    "com.lge.ime",
    "com.lge.ime.solution.handwriting",
    "com.lge.sui.widget",
    "com.android.LGSetupWizard",
    "com.tcl.android.launcher",
    "com.tct.setupwizard",
    "com.tct.smart.cota",
    "com.tcl.tctapn",
    "jp.co.sharp.android.shoemconfig",
    "com.fairphone.setup",
    "com.oneplus.setupwizard",
    "com.mi.webkit.core",
    "com.miui.system",
    "com.miui.smsextra",
    "com.xiaomi.misettings",
    "com.xiaomi.gnss.polaris",
    "com.mi.setupwizardoverlay",
    "com.miui.permissioncontroller.overlay",
    "com.lbe.security.miui",
    "com.android.updater",
    "org.ifaa.aidl.manager",
    "com.google.android.pixelnfc",
    "com.zui.launcher",
    "com.zui.ota",
    "com.zui.setupwizard",
    "com.zui.mms",
    "com.zui.contacts",
    "com.zui.oneime",
    "com.zui.cores",
    "cn.oneplus.opmms",
    "com.baidu.input_oppo",
    "com.sohu.inputmethod.sogouoem",
    "com.wapi.wapicertmanage",
    "com.oneplus.faceunlock",
    "com.oneplus.simcontacts",
    "com.oneplus.dm",
    "com.oppo.webview",
    "com.oppo.otaui",
    "com.coloros.sauhelper",
    "com.vivo.simplelauncher",
    "com.baidu.input_vivo",
    "com.vivo.ai.ime.nex",
    "com.vivo.secime.service",
    "com.vivo.permissionmanager",
    "com.vivo.setupwizard",
    "com.baidu.input_hihonor",
    "com.hihonor.behaviorauth",
    "com.hihonor.trustcircle",
    "com.hihonor.deviceauth",
    "com.hihonor.coauthservice",
    "com.hihonor.permissioncontroller.overlay",
    "com.hihonor.ddmp",
    "com.hihonor.dsdscardmanager",
    "com.hihonor.wifieapsimplmn",
    "com.hihonor.hnasm",
    "com.hihonor.android.internal.app",
    "com.transsion.zahooc",
    "com.hoffnung",
    "com.transsion.dataservice",
    "com.sh.smart.caller",
    "com.transsion.smartmessage",
    "com.kddi.android.auinitialsetting",
    "com.kddi.android.auhomelauncher",
}

NEVER_REGEX = re.compile(
    r"^(android|com\.android\.systemui|com\.android\.settings|"
    r"com\.android\.phone|com\.android\.providers\.|"
    r"com\.qualcomm\.|com\.mediatek\.|"
    r"com\.oplus\.system|com\.coloros\.system|com\.heytap\.system)"
)


def is_never(pkg):
    if pkg in SAFE_SET or pkg in CAUTION_SET:
        return False
    return pkg in NEVER or bool(NEVER_REGEX.match(pkg))


PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")

FINANCING_PKGS = {
    "com.akulaku.android", "com.akulaku.credit", "com.finaccel.android",
    "com.kredivo.android", "com.homecredit.myhomecredit",
    "id.homecredit.myhomecredit", "com.indodana.app", "com.payjoy.access",
    "com.payjoy.lock", "com.samsung.android.finance",
    "com.samsung.android.samsungfinanceplus", "com.xiaomi.jr",
    "com.google.android.devicelockcontroller",
    "com.android.devicelockcontroller", "io.silvrr.installment",
    "id.dana", "ovo.id", "com.gojek.gopay", "com.shopeepay.id",
    "com.beeasy.airpay", "com.beeasy.toppay", "com.telkom.mwallet",
    "com.isaku.app", "com.bca.sakuku", "com.micredit.in",
    "com.samsung.android.spaymini", "com.mobilesuica.msb.android", "com.felicanetworks.mfm.main", "com.felicanetworks.mfc", "com.felicanetworks.mfs", "com.felicanetworks.mfw.a.boot", "com.felicanetworks.mfw.a.main", "com.vivo.wallet", "com.vivo.quickpay", "com.finshell.wallet", "com.lge.lgpay", "com.motorola.dimo", "com.transsion.wallet.infinix", "com.transsion.wallet.tecno", "com.unionpay.tsmservice", "com.zui.wallet",
    "com.sec.android.app.billing", "com.oneplus.card", "com.vivo.card",
    "com.hihonor.hicard",
    "com.sprint.topup",
    "com.jio.myjio",
    "com.airtel.myairtel",
}

ACCOUNT_LOCK_PKGS = {
    "com.xiaomi.account", "com.miui.cloudservice", "com.miui.cloudbackup",
    "com.miui.micloudsync", "com.miui.cloudservice.sysbase",
    "com.samsung.android.fmm", "com.samsung.android.app.find",
    "com.bbk.account", "cn.nubia.accounts", "com.nothing.user.center",
    "com.coloros.findmyphone", "com.oplus.account", "com.oneplus.account", "com.zui.antitheft", "com.lenovo.lsf.user", "com.transsion.tabe", "com.hihonor.assetsync", "com.hihonor.assetsyncservice",
    "com.asus.usercenter", "com.heytap.usercenter", "com.nearme.usercenter",
    "com.oppo.usercenter", "com.lge.lgaccount", "com.realme.findphone.client2",
    "com.microsoft.authenticator", "com.samsung.android.samsungpass",
    "com.samsung.android.samsungpassautofill",
}


def valid_package(pkg):
    if not isinstance(pkg, str):
        return False
    pkg = pkg.strip()
    return pkg in ("android", "androidhnext") or bool(PKG_RE.match(pkg))


def safe_int(text, low=None, high=None):
    text = str(text or "").strip()
    if not text or len(text) > 13 or not text.isascii() or not text.isdigit():
        return None
    try:
        value = int(text)
    except Exception:
        return None
    if low is not None and value < low:
        return None
    if high is not None and value > high:
        return None
    return value


def read_text_safe(path):
    try:
        return path.read_text(errors="replace")
    except Exception:
        return None


def write_text_safe(path, text):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return True
    except Exception:
        return False


def append_text_safe(path, text):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(text)
        return True
    except Exception:
        return False


def run(cmd, timeout=20):
    try:
        p = subprocess.run(
            cmd, shell=True, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
        )
        return p.returncode, (p.stdout or "").strip()
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except Exception as e:
        return 1, str(e)


# --- Backend: Root (su) / Shizuku (rish) / auto ---
_backend_cache = None
_root_uid = None


def probe_root_id():
    global _root_uid
    if shutil.which("su") is None:
        _root_uid = None
        return ""
    rc, out = run('su -c "id"', timeout=15)
    uid = shizuku_uid(out) if rc == 0 else None
    _root_uid = uid if uid == 0 else None
    return out if _root_uid == 0 else ""


def detect_backend(force=False):
    """Return 'root', 'shizuku', or None. Cached after first probe."""
    global _backend_cache
    if _backend_cache is not None and not force:
        return _backend_cache
    backend = None
    if BACKEND_MODE in ("auto", "root"):
        if probe_root_id():
            backend = "root"
    if backend is None and BACKEND_MODE in ("auto", "shizuku"):
        if shutil.which("rish") is not None and \
                shizuku_active_uid(probe_shizuku_id()) is not None:
            backend = "shizuku"
    if backend is not None:
        _backend_cache = backend
    return backend


def backend_label():
    backend = detect_backend()
    if backend == "root":
        return "Root"
    if backend == "shizuku":
        return f"Shizuku ({shizuku_uid_label(_shizuku_uid)})"
    return None


def rish_cmd(command):
    backend = detect_backend()
    if backend == "root":
        return run(f'su -c "{command}"')
    if backend == "shizuku":
        return run(f'rish -c "{command}"')
    return 127, "no backend: root (su) and Shizuku (rish) unavailable"



_shizuku_uid = None


def shizuku_uid(out):
    m = re.search(r"(?:^|\s)uid=(\d+)\(", out or "")
    return int(m.group(1)) if m else None


def shizuku_active_uid(out):
    uid = shizuku_uid(out)
    return uid if uid in (0, 2000) else None


def shizuku_uid_label(uid):
    return f"uid={uid}, root" if uid == 0 else f"uid={uid}"


def probe_shizuku_id():
    global _shizuku_uid
    out = ""
    for attempt in range(3):
        rc, out = run('rish -c "id"', timeout=5)
        uid = shizuku_uid(out) if rc == 0 else None
        if uid in (0, 2000):
            _shizuku_uid = uid
            return out
        if attempt < 2:
            time.sleep(0.5)
    _shizuku_uid = None
    return out


_device_cache = None


def getprop(name):
    rc, out = run(f"getprop {name}", timeout=5)
    value = (out or "").strip()
    if rc != 0 or not value or value.lower() == "null":
        return None
    return value


def first_prop(names):
    for name in names:
        value = getprop(name)
        if value:
            return value
    return None


def version_from(text):
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)*)", text)
    if not m:
        return None
    version = m.group(1)
    while version.endswith(".0") and "." in version:
        version = version[:-2]
    return version



def xiaomi_region():
    regions = {"MI": "Global", "EU": "EEA", "CN": "China",
               "ID": "Indonesia", "IN": "India", "RU": "Russia",
               "TR": "Turkey", "TW": "Taiwan", "JP": "Japan",
               "KR": "Korea", "LM": "Latin America", "MX": "Mexico",
               "CL": "Chile"}
    texts = [getprop("ro.build.version.incremental") or "",
             getprop("ro.build.fingerprint") or ""]
    for text in texts:
        for segment in re.findall(r"\.([A-Z]{7})(?:\.|[:/]|$)",
                                  text.strip().upper()):
            region = regions.get(segment[3:5])
            if region:
                return region
    mod = (getprop("ro.product.mod_device") or "").lower()
    for suffix, region in (("_eea_global", "EEA"), ("_id_global", "Indonesia"),
                           ("_in_global", "India"), ("_ru_global", "Russia"),
                           ("_tr_global", "Turkey"), ("_tw_global", "Taiwan"),
                           ("_lm_cr_global", "Latin America"),
                           ("_global", "Global")):
        if mod.endswith(suffix):
            return region
    return None


def samsung_region():
    code = first_prop(("ro.csc.sales_code", "ro.boot.sales_code")) or ""
    code = code.strip().upper()
    regions = {"XID": "Indonesia", "XSE": "Indonesia", "INS": "India",
               "INU": "India", "EUX": "Europe", "EUY": "Europe",
               "BTU": "UK", "XEU": "UK", "DBT": "Germany", "XEF": "France",
               "ITV": "Italy", "XAA": "US", "ATT": "US AT&T",
               "TMB": "US T-Mobile", "VZW": "US Verizon", "USC": "US Cellular",
               "AIO": "US Cricket", "KOO": "Korea", "SKC": "Korea SKT",
               "KTC": "Korea KT", "LUC": "Korea LG U+", "CHC": "China",
               "CHM": "China Mobile", "CTC": "China Telecom",
               "CHU": "China Unicom", "TGY": "Hong Kong", "BRI": "Taiwan",
               "XSA": "Australia", "XAC": "Canada", "ZTO": "Brazil",
               "THL": "Thailand", "XME": "Malaysia", "XTC": "Philippines",
               "XXV": "Vietnam", "XSP": "Singapore", "XSG": "UAE",
               "SEK": "Ukraine", "TUR": "Turkey"}
    if code in regions:
        return regions[code]
    iso = (getprop("ro.csc.countryiso_code") or "").strip().upper()
    return iso if re.fullmatch(r"[A-Z]{2}", iso or "") else None


def oplus_region():
    regions = {"CN": "China", "EUEX": "Europe", "EU": "Europe", "US": "US",
               "ID": "Indonesia", "IN": "India", "TW": "Taiwan",
               "TH": "Thailand", "PH": "Philippines", "RU": "Russia",
               "SA": "Saudi Arabia", "MY": "Malaysia", "VN": "Vietnam",
               "SG": "Singapore", "MX": "Mexico", "BR": "Brazil",
               "JP": "Japan", "KR": "Korea", "TR": "Turkey", "AE": "UAE",
               "GB": "UK", "AU": "Australia", "CA": "Canada"}
    for prop in ("ro.oplus.pipeline.region", "ro.vendor.oplus.regionmark"):
        value = (getprop(prop) or "").strip().upper()
        if value in regions:
            return regions[value]
    image = (getprop("ro.oplus.image.my_region.type") or "").strip().upper()
    head = image.split("_")[0]
    if head in regions:
        return regions[head]
    ota = (getprop("ro.build.version.ota") or "").upper()
    m = re.search(r"_(EUEX|EU|CN|ID|IN|RU|TH|PH|MY|VN|SG|TW|SA|MX|BR)_", ota)
    if m:
        return regions.get(m.group(1))
    legacy = (getprop("persist.sys.oppo.region") or "").strip().upper()
    return regions.get(legacy)


def honor_region():
    texts = " ".join(filter(None, (getprop("ro.build.display.id"),
                                   getprop("ro.build.version.incremental"),
                                   getprop("ro.build.fingerprint"))))
    for token, region in (("C432", "Europe"), ("C636", "Asia Pacific"),
                          ("C185", "Middle East"), ("C461", "India"),
                          ("C10", "Russia")):
        if re.search(rf"(?:\(|CUST){token}(?:E|D|B|\)|$)", texts):
            return region
    if re.search(r"C00E\d+R\d+P\d+", texts):
        return "China"
    return None


def motorola_region():
    channel = (first_prop(("ro.carrier", "ro.boot.carrier")) or "").strip().lower()
    regions = {"retcn": "China", "cmcc": "China Mobile", "ctcn": "China Telecom",
               "retus": "US", "reteu": "Europe", "retin": "India",
               "retbr": "Brazil", "retla": "Latin America", "retmx": "Mexico",
               "retca": "Canada", "retapac": "Asia Pacific", "retasia": "Asia",
               "vzw": "US Verizon", "tmo": "US T-Mobile", "att": "US AT&T",
               "cricket": "US Cricket", "metropcs": "US Metro",
               "tracfone": "US Tracfone"}
    return regions.get(channel)


def region_label(brand, label):
    if brand == "samsung":
        return samsung_region()
    if brand in ("oppo", "oneplus", "realme"):
        return oplus_region()
    if brand in ("vivo", "iqoo"):
        if "Funtouch" in label:
            return "Global"
        m = re.search(r"OriginOS\s*(\d+)", label)
        if m and int(m.group(1)) <= 5:
            return "China"
        return None
    if brand == "honor":
        return honor_region()
    if brand == "motorola":
        return motorola_region()
    if brand == "google":
        sku = (getprop("ro.boot.warranty.sku") or "").strip().upper()
        return "Japan" if sku == "AJP" else None
    if brand == "asus":
        sku = (getprop("ro.build.asus.sku") or "").strip().upper()
        regions = {"WW": "Global", "CN": "China", "TW": "Taiwan"}
        if sku in regions:
            return regions[sku]
        display = (getprop("ro.build.display.id") or "").upper()
        m = re.match(r"(WW|CN|TW)[_\-]", display)
        return regions.get(m.group(1)) if m else None
    if brand == "nokia":
        texts = " ".join(filter(None, (getprop("ro.build.display.id"),
                                       getprop("ro.build.version.incremental"),
                                       getprop("ro.build.fingerprint")))).upper()
        if "00CN" in texts:
            return "China"
        if "00WW" in texts:
            return "Global"
        return None
    if brand in ("infinix", "tecno", "itel"):
        texts = " ".join(filter(None, (getprop("ro.product.tran.version.release"),
                                       getprop("ro.build.display.id"),
                                       getprop("ro.product.product.name")))).upper()
        return "Global" if re.search(r"[-_]GL(?:[-_]|$)", texts) else None
    if brand == "lg":
        country = (getprop("ro.build.target_country") or "").strip().upper()
        regions = {"KR": "Korea", "US": "US", "GB": "UK", "DE": "Germany",
                   "FR": "France", "IT": "Italy", "ES": "Spain", "CA": "Canada",
                   "AU": "Australia", "JP": "Japan", "IN": "India",
                   "BR": "Brazil", "MX": "Mexico", "ID": "Indonesia",
                   "TW": "Taiwan", "HK": "Hong Kong", "SG": "Singapore",
                   "TH": "Thailand", "VN": "Vietnam", "PH": "Philippines",
                   "MY": "Malaysia", "TR": "Turkey", "RU": "Russia",
                   "PL": "Poland", "NL": "Netherlands", "SE": "Sweden",
                   "CH": "Switzerland", "AT": "Austria", "BE": "Belgium",
                   "PT": "Portugal", "AE": "UAE", "SA": "Saudi Arabia",
                   "ZA": "South Africa", "AR": "Argentina", "CL": "Chile",
                   "CO": "Colombia", "PE": "Peru", "EG": "Egypt",
                   "NG": "Nigeria", "KE": "Kenya", "IL": "Israel",
                   "NZ": "New Zealand", "IE": "Ireland", "DK": "Denmark",
                   "NO": "Norway", "FI": "Finland"}
        region = regions.get(country)
        operator = (getprop("ro.build.target_operator") or "").strip().upper()
        if region and operator in ("SKT", "KT", "LGU", "VZW", "ATT", "TMO"):
            return region + " " + operator
        return region
    return None


def rom_label(brand, coloros):
    display = getprop("ro.build.display.id") or ""
    if brand == "oppo":
        return f"OPPO ColorOS {coloros}" if coloros else "OPPO ColorOS"
    if brand == "oneplus":
        version = coloros or version_from(first_prop(
            ("ro.oxygen.version", "ro.build.version.oxygen")))
        return f"OnePlus OxygenOS {version}" if version else "OnePlus OxygenOS"
    if brand == "realme":
        version = version_from(first_prop(
            ("ro.build.version.realmeui", "ro.realme.ui.version",
             "ro.build.version.realme.ui")))
        if not version:
            m = re.search(r"realme\s*ui\s*v?(\d+(?:\.\d+)*)", display, re.I)
            version = version_from(m.group(1)) if m else None
        return f"Realme realme UI {version}" if version else "Realme realme UI"
    if brand in ("xiaomi", "redmi", "poco"):
        name = {"xiaomi": "Xiaomi", "redmi": "Redmi", "poco": "POCO"}[brand]
        region = xiaomi_region()
        suffix = f" ({region})" if region else ""
        hyper = first_prop(("ro.mi.os.version.name", "ro.mi.os.version"))
        if hyper:
            return f"{name} HyperOS {version_from(hyper)}{suffix}"
        miui = getprop("ro.miui.ui.version.name") or ""
        if miui.upper().startswith("OS"):
            return f"{name} HyperOS {version_from(miui)}{suffix}"
        if miui:
            return f"{name} MIUI {version_from(miui)}{suffix}"
        incremental = getprop("ro.build.version.incremental") or ""
        if incremental.upper().startswith("OS"):
            return f"{name} HyperOS {version_from(incremental)}{suffix}"
        if incremental.upper().startswith("V"):
            return f"{name} MIUI {version_from(incremental)}{suffix}"
        return name + suffix
    if brand == "samsung":
        raw = first_prop(("ro.build.version.oneui", "ro.build.version.one_ui"))
        raw_value = safe_int(raw, 10000, 999999999)
        if raw_value is not None and len(raw) >= 5:
            version = f"{raw_value // 10000}.{(raw_value % 10000) // 100}"
            return f"Samsung One UI {version}"
        version = version_from(raw)
        return f"Samsung One UI {version}" if version else "Samsung One UI"
    if brand in ("vivo", "iqoo"):
        name = "Vivo" if brand == "vivo" else "iQOO"
        texts = [first_prop(("ro.vivo.os.version", "ro.origin.os.version",
                             "ro.vivo.product.version")) or "", display]
        for text in texts:
            m = re.search(r"(origin\s*os|funtouch\s*os|funtouch)\s*_?\s*v?(\d+(?:\.\d+)*)",
                          text, re.I)
            if m:
                rom = "OriginOS" if "origin" in m.group(1).lower() else "Funtouch OS"
                return f"{name} {rom} {version_from(m.group(2))}"
        return name
    if brand in ("infinix", "tecno", "itel"):
        rom, props = {
            "infinix": ("Infinix XOS", ("ro.build.version.xos", "ro.xos.version")),
            "tecno": ("Tecno HiOS", ("ro.build.version.hios", "ro.hios.version")),
            "itel": ("itel OS", ("ro.build.version.itelos", "ro.itel.os.version")),
        }[brand]
        version = version_from(first_prop(props))
        if not version:
            key = rom.split()[-1]
            m = re.search(rf"{key}\s*v?(\d+(?:\.\d+)*)", display, re.I)
            version = version_from(m.group(1)) if m else None
        return f"{rom} {version}" if version else rom
    if brand == "honor":
        version = version_from(first_prop(
            ("ro.build.version.magic", "ro.magic.version",
             "ro.hihonor.version", "ro.build.version.magicos")))
        if not version:
            m = re.search(r"magic\s*(?:os|ui)\s*v?(\d+(?:\.\d+)*)", display, re.I)
            version = version_from(m.group(1)) if m else None
        if version:
            version = ".".join(version.split(".")[:2])
        return f"Honor MagicOS {version}" if version else "Honor MagicOS"
    if brand == "nokia":
        if "android one" in display.lower() or getprop("ro.com.google.clientidbase"):
            return "Nokia Android One"
        return "Nokia"
    if brand == "google":
        return "Google Pixel"
    if brand == "asus":
        version = version_from(first_prop(
            ("ro.asus.rom.version", "ro.build.version.zenui", "ro.asus.version")))
        model = (getprop("ro.product.model") or "") + " " + display
        m = re.search(r"(rog\s*ui|zenui)\s*v?(\d+(?:\.\d+)*)", display, re.I)
        if m and not version:
            version = version_from(m.group(2))
        if "rog" in model.lower():
            return f"ASUS ROG UI {version}" if version else "ASUS ROG Phone"
        if "zenfone" in model.lower():
            return f"ASUS ZenUI {version}" if version else "ASUS Zenfone"
        if m:
            rom = "ROG UI" if "rog" in m.group(1).lower() else "ZenUI"
            return f"ASUS {rom} {version}" if version else f"ASUS {rom}"
        return f"ASUS ZenUI {version}" if version else "ASUS"
    if brand == "blackshark":
        version = version_from(first_prop(
            ("ro.joyui.version", "ro.blackshark.version",
             "ro.miui.ui.version.name")))
        return f"Black Shark JOYUI {version}" if version else "Black Shark"
    if brand in ("nubia", "redmagic", "zte"):
        version = version_from(first_prop(
            ("ro.nubia.rom.version", "ro.redmagic.version",
             "ro.build.version.nubiaui", "ro.build.version.myos")))
        if not version:
            m = re.search(r"(?:redmagic\s*os|nubia\s*ui|myos)\s*v?(\d+(?:\.\d+)*)",
                          display, re.I)
            version = version_from(m.group(1)) if m else None
        if brand == "nubia":
            return f"nubia MyOS {version}" if version else "nubia MyOS"
        if brand == "zte":
            return f"ZTE MyOS {version}" if version else "ZTE"
        return f"Red Magic OS {version}" if version else "Red Magic"
    if brand == "advan":
        return "Advan"
    if brand == "nothing":
        version = version_from(first_prop(
            ("ro.nothing.version.id", "ro.nothing.version",
             "ro.build.nothing.version")))
        if not version:
            m = re.search(r"nothing\s*os\s*\(?v?(\d+(?:\.\d+)*)",
                          display, re.I)
            version = version_from(m.group(1)) if m else None
        return f"Nothing OS {version}" if version else "Nothing OS"
    if brand == "motorola":
        m = re.search(r"(?:hello\s*ui|my\s*ux)\s*v?(\d+(?:\.\d+)*)",
                      display, re.I)
        if m:
            rom = "Hello UI" if "hello" in m.group(0).lower() else "My UX"
            return f"Motorola {rom} {version_from(m.group(1))}"
        return "Motorola"
    if brand == "sony":
        return "Sony Xperia"
    if brand == "lg":
        return "LG"
    if brand == "tcl":
        return "TCL"
    if brand == "sharp":
        return "Sharp AQUOS"
    if brand == "fairphone":
        return "Fairphone"
    if coloros is not None:
        return f"OPPO ColorOS {coloros}"
    return None


def detect_device():
    global _device_cache
    if _device_cache is not None:
        return _device_cache
    coloros = version_from(first_prop(
        ("ro.build.version.oplusrom", "ro.oplus.version",
         "ro.build.version.oplus", "ro.coloros.version",
         "ro.build.version.opporom", "ro.oppo.version")))
    android_raw = getprop("ro.build.version.release") or ""
    m = re.fullmatch(r"(\d+)(?:\.\d+)*", android_raw)
    android = int(m.group(1)) if m else None
    brand = (getprop("ro.product.brand") or "").lower()
    known = ("oppo", "oneplus", "realme", "xiaomi", "redmi", "poco",
             "samsung", "vivo", "iqoo", "infinix", "tecno", "itel",
             "google", "asus", "blackshark", "nubia", "redmagic", "zte",
             "nokia", "hmd", "honor", "advan", "motorola", "nothing",
             "cmf", "sony", "lg", "tcl", "sharp", "fairphone")
    if brand not in known:
        maker = (getprop("ro.product.manufacturer") or "").lower()
        if maker in known:
            brand = maker
        elif "hmd" in maker or "nokia" in maker:
            brand = "nokia"
        elif "honor" in maker:
            brand = "honor"
        elif "advan" in maker:
            brand = "advan"
        elif "motorola" in maker or "lenovo" in maker:
            brand = "motorola"
        elif "nothing" in maker or "cmf" in maker:
            brand = "nothing"
        elif "asus" in maker:
            brand = "asus"
        elif "sony" in maker:
            brand = "sony"
        elif maker.startswith("lg") or "lge" in maker:
            brand = "lg"
        elif "tcl" in maker:
            brand = "tcl"
        elif "sharp" in maker:
            brand = "sharp"
        elif "fairphone" in maker:
            brand = "fairphone"
    if brand == "hmd":
        brand = "nokia"
    if brand == "cmf":
        brand = "nothing"
    if brand not in known and coloros is not None:
        brand = "oppo"
    _device_cache = (coloros, android, brand)
    return _device_cache


def device_label():
    coloros, android, brand = detect_device()
    label = rom_label(brand, coloros)
    if label is None:
        return T("unknown_device")
    region = region_label(brand, label)
    if region and f"({region})" not in label:
        label = label + f" ({region})"
    if android:
        full = label + f" | Android {android}"
        if len(full) <= 42:
            label = full
    return label[:42].rstrip()


def check_rish():
    global _shizuku_cache
    backend = detect_backend(force=True)
    if backend == "root":
        ok(T("root_active"))
        return True
    if backend == "shizuku":
        ok(T("shizuku_active", uid=shizuku_uid_label(_shizuku_uid)))
        return True
    if BACKEND_MODE == "root":
        err(T("root_unavailable"))
        dim("    " + T("root_unavailable_note1"))
        dim("    " + T("root_unavailable_note2"))
        return False
    if shutil.which("rish") is None:
        _shizuku_cache = (time.time(), "not set up")
        err(T("rish_missing"))
        dim("    " + T("rish_missing_note"))
        return False
    out = run_with_spinner(T("testing_shizuku"), probe_shizuku_id)
    uid = shizuku_active_uid(out)
    _shizuku_cache = (time.time(),
                      "active" if uid is not None else "not running")
    if uid is None:
        err(T("shizuku_not_running"))
        dim("    " + T("shizuku_start_note"))
        dim("    " + T("coloros_note"))
        dim("    " + T("samsung_note"))
        if out:
            dim("    " + T("output_label", out=out.splitlines()[0]))
        return False
    ok(T("shizuku_active", uid=shizuku_uid_label(uid)))
    return True


RISH_INSTALLER_URL = "https://raw.githubusercontent.com/merbah3266/rish_installer/main/rish_installer.sh"


def setup_shizuku():
    header("Set up Shizuku")
    section("Set up Shizuku for Termux", C.CYAN)
    dim(T("setup_step1"))
    dim(T("setup_step2"))
    dim(T("setup_samsung"))
    print()
    info(T("setup_install"))
    dim("    " + T("setup_install_note"))
    prompt_hint(T("setup_hint"))
    if prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('setup_install_q')}{C.RESET}").strip().lower() != "y":
        dim(T("setup_skipped"))
        pause()
        return

    def _install():
        try:
            subprocess.run(
                ["bash", "-c",
                 f"bash <(curl -fsSL {RISH_INSTALLER_URL}) --silent"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=180)
        except Exception:
            pass
    run_with_spinner(T("setup_wait"), _install)
    print()

    if shutil.which("rish") is None:
        err(T("setup_failed"))
        dim("    " + T("setup_check_net"))
        dim("    " + T("setup_check_app"))
        dim("    " + T("setup_check_started"))
        pause()
        return

    info(T("testing_shizuku"))
    info(T("setup_allow"))
    out = probe_shizuku_id()
    if out:
        list_row(out.splitlines()[0] if out.splitlines() else "")
    uid = shizuku_active_uid(out)
    reset_shizuku_cache()
    if uid is not None:
        ok(T("setup_done", uid=shizuku_uid_label(uid)))
        dim("    " + T("setup_next"))
    else:
        warn(T("setup_not_active"))
        if out:
            dim("    " + T("output_label", out=out.splitlines()[0]))
        dim("    " + T("setup_retry_note"))
    pause()

def _package_list_result(command):
    rc, out = rish_cmd(command)
    if rc != 0:
        return None
    pkgs = set()
    for line in (out or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("package:"):
            return None
        pkg = line.split(":", 1)[1].strip()
        if not valid_package(pkg):
            return None
        pkgs.add(pkg)
    return pkgs


def installed_packages_result():
    return _package_list_result("pm list packages")


def installed_packages():
    return installed_packages_result()


def disabled_packages_result():
    return _package_list_result("pm list packages -d")


def disabled_packages():
    return disabled_packages_result()


def user_packages_result():
    return _package_list_result("pm list packages -3")


def uninstall_eligible(pkg, user_pkgs):
    return bool(user_pkgs) and pkg in user_pkgs \
        and (pkg in SAFE_SET or pkg in CAUTION_SET) and not is_never(pkg)


def _record_union(home, sd):
    result = []
    for pkg in read_package_file(home) + read_package_file(sd):
        if pkg not in result:
            result.append(pkg)
    return result


def backup_record():
    return _record_union(BACKUP_FILE, BACKUP_SD)


def _write_record_sd(sd, pkgs, header=""):
    return _write_to_sd(sd, header + "".join(pkg + "\n" for pkg in pkgs))


def uninstalled_record():
    pkgs = set(read_package_file(UNINSTALLED_FILE))
    pkgs.update(read_package_file(UNINSTALLED_SD))
    return pkgs


def save_uninstalled(pkg):
    if not valid_package(pkg):
        return False
    existing = _record_union(UNINSTALLED_FILE, UNINSTALLED_SD)
    merged = existing if pkg in existing else existing + [pkg]
    home_ok = pkg in read_package_file(UNINSTALLED_FILE)
    if not home_ok:
        if not UNINSTALLED_FILE.exists():
            append_text_safe(
                UNINSTALLED_FILE,
                f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
                "# Uninstalled non-system apps (app + data deleted).\n"
                "# Restore cannot bring these back; reinstall from the store.\n")
        home_ok = append_text_safe(UNINSTALLED_FILE, pkg + "\n")
    header = (f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
              "# Uninstalled non-system apps (app + data deleted).\n"
              "# Restore cannot bring these back; reinstall from the store.\n")
    sd_ok = _write_record_sd(UNINSTALLED_SD, merged, header)
    return bool(home_ok or sd_ok)


def read_package_lines_raw(path):
    text = read_text_safe(path)
    if text is None:
        return []
    rows = []
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip().lstrip("\ufeff")
        if not line or line.startswith("#"):
            continue
        rows.append(line.split("#", 1)[0].strip())
    return [row for row in rows if row]


def read_package_file(path):
    seen = set()
    result = []
    for pkg in read_package_lines_raw(path):
        if valid_package(pkg) and pkg not in seen:
            seen.add(pkg)
            result.append(pkg)
    return result


def keep_list():
    pkgs = set(read_package_file(KEEP_FILE))
    pkgs.update(read_package_file(KEEP_SD))
    return pkgs


def keep_count():
    return len(keep_list())


def _copy_to_sd(src, dst):
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)
        return True
    except Exception:
        return False


def _write_to_sd(dst, text):
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text)
        return True
    except Exception:
        return False


def log_event(msg):
    line = f"- {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {msg}"
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > 524288:
            tail = LOG_FILE.read_text(errors="replace")[-262144:]
            LOG_FILE.write_text(tail[tail.find("\n") + 1:])
        fresh = not LOG_FILE.exists() or LOG_FILE.stat().st_size == 0
        with LOG_FILE.open("a") as f:
            if fresh:
                f.write("\n".join(_export_header(T("log_title"), []))
                        + "\n\n>> " + T("log_title") + "\n")
            f.write(line + "\n")
    except Exception:
        pass
    _copy_to_sd(LOG_FILE, LOG_SD)


def _component_package(out):
    for token in re.split(r"\s+", out or ""):
        token = token.strip().strip(",;")
        m = re.match(r"([A-Za-z][\w]*(\.[\w]+)+)/", token)
        if m and valid_package(m.group(1)):
            return m.group(1)
        if valid_package(token):
            return token
    return None


def default_packages():
    protected = set()
    failed = False
    fallbacks = {
        "HOME": "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME",
        "DIALER": "cmd package resolve-activity --brief -a android.intent.action.DIAL",
        "BROWSER": "cmd package resolve-activity --brief -a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d https://example.com",
    }
    for role in ("HOME", "DIALER", "SMS", "BROWSER"):
        rc, out = rish_cmd(f"cmd role get-role-holders --user 0 android.app.role.{role}")
        found = set()
        tokens = [t.strip().strip(",;") for t in re.split(r"\s+", out or "")
                  if t.strip().strip(",;")] if rc == 0 else []
        for token in tokens:
            if valid_package(token):
                found.add(token)
        legit_empty = rc == 0 and all(
            t.lower() in ("null", "none", "[]") for t in tokens)
        if not found and role in fallbacks:
            rc2, out2 = rish_cmd(fallbacks[role])
            pkg = _component_package(out2) if rc2 == 0 else None
            if pkg:
                found.add(pkg)
            elif rc2 == 0 and "no activity found" in (out2 or "").lower():
                legit_empty = True
            else:
                failed = True
        elif not found and not legit_empty:
            failed = True
        protected.update(found)
    rc, out = rish_cmd("settings get secure default_input_method")
    token = (out or "").strip()
    pkg = _component_package(out) if rc == 0 else None
    if pkg:
        protected.add(pkg)
    elif rc != 0 or token.lower() not in ("", "null"):
        failed = True
    rc, out = rish_cmd("settings get secure sms_default_application")
    token = (out or "").strip()
    if rc == 0 and valid_package(token):
        protected.add(token)
    elif rc != 0 or token.lower() not in ("", "null"):
        failed = True
    return None if failed else protected


def setup_complete_state():
    states = []
    for command in ("settings get global device_provisioned",
                    "settings get secure user_setup_complete"):
        rc, out = rish_cmd(command)
        value = (out or "").strip()
        if rc == 0 and value in ("0", "1"):
            states.append(value == "1")
    if len(states) != 2:
        return None
    return all(states)


def enabled_accessibility_packages():
    rc, out = rish_cmd("settings get secure enabled_accessibility_services")
    if rc != 0:
        return None
    text = (out or "").strip()
    if text.lower() in ("", "null"):
        return set()
    pkgs = set()
    for part in re.split(r"[:;]", text):
        part = part.strip()
        if not part:
            continue
        pkg = _component_package(part)
        if not pkg:
            return None
        pkgs.add(pkg)
    return pkgs


def categorize(pkg):
    low = pkg.lower()
    if pkg in FINANCING_PKGS or any(
            k in low for k in ("devicelock", "kredivo", "finaccel",
                               "akulaku", "homecredit", "indodana",
                               "payjoy", "knoxguard", "financeplus", "silvrr", "shopeepay",
                               "gopay", "linkaja", "mwallet", "isaku", "sakuku", "micredit",
                               "alipay", "unionpay", "eastmoney", "brimo",
                               "livin", "wondr", "com.bca", "src.com.bni",
                               "samsung.android.finance", "spaymini", "mobilesuica", "felica",
                               "vivo.wallet", "vivo.quickpay", "finshell.wallet",
                               "lgpay", "motorola.dimo", "transsion.wallet", "zui.wallet",
                               "walletnfcrel", "gms.pay", "samsung.android.spay",
                               "hihonor.wallet", "huawei.wallet", "hwpay",
                               "mipay.wallet", "xiaomi.payment", "oplus.pay",
                               "finshell.fin", "coloros.wallet", "securepay",
                               "paycomponent", "samsungpay", "googlepay", "postspay", "realmepay", "paypay", "nextpay", "mipay", "panpay", "payment")):
        return "Financing (paid off only)"
    segments = [s for s in re.split(r"[._-]", low) if s]
    if any(s in ("wallet", "pay", "spay") or s.endswith("wallet")
           for s in segments):
        return "Financing (paid off only)"
    ads_keys = ("ads", "analytic", "telemetry", "statistics", "datamining",
                "msa", "sami", "stdsp", "metis", "onetrace",
                "diagmon", "dqa", "crashbox", "recommend", "adservice",
                "cockatoo", "autoregistration",
                "datago", "usagestatslog", "powermonitor", "stbmonitor",
                "hnaps", "owlsystem", "behaviordetection",
                "misightservice", "spock", "iqimotmetrics",
                "motowifimetrics", "logtool", "zdmdaemon", "brapps",
                "inforstream", "aon",
                "nothing.experience", "enginnerservice", "vilykke",
                "loguploader", "openbeta2", "logkit", "bugreport",
                "feedback", "logsystem", "diagnostic")
    if pkg in ("com.evenwell.nps", "cn.nubia.aftersale",
               "cn.nubia.contrycode", "cn.nubia.identity",
               "cn.nubia.persist", "cn.nubia.sar", "cn.nubia.woodpecker",
               "com.motorola.bug2go", "com.motorola.help",
               "com.motorola.help.extlog", "com.motorola.lifetimedata",
               "com.motorola.motocare.internal", "com.hihonor.collectcenter",
               "com.evenwell.partnerbrowsercustomizations",
               "com.oppo.partnerbrowsercustomizations",
               "com.verizon.llkagent", "com.customermobile.preload.vzw",
               "com.xiaomi.ad.service", "com.xiaomi.adservice",
               "android.romstats", "android.autoinstalls.config.Xiaomi.model",
               "com.aura.oobe.bouygues", "com.aura.oobe.deutsche",
               "com.dti.telefonica", "com.dti.bouyguestelecom",
               "com.ironsource.appcloud.oobe.hutchison",
               "com.altice.android.myapps", "com.sfr.android.sfrjeux",
               "de.telekom.tsc",
               "com.aura.oobe.samsung", "com.aura.oobe.samsung.gl", "com.aura.oobe.motorola", "com.aura.oobe.ml", "com.transsion.telemetry", "com.transsion.recommendation",
               "com.android.ondevicepersonalization.services", "com.google.android.ondevicepersonalization.services",
               "com.google.android.federatedcompute", "com.android.federatedcompute.services",
               "com.rlk.weathers", "com.inmobi.weather", "com.xiaomi.aireco",
               "com.android.bbklog", "com.oppo.criticallog", "com.samsung.android.securitylogagent",
               "com.tmobile.echolocate", "com.lguplus.pushagent", "com.evenwell.UsageStatsLogReceiver", "com.evenwell.DeviceMonitorControl", "com.evenwell.AprUploadService", "com.zui.bugtogo", "com.zui.deviceidservice", "com.zui.userexperience", "com.zui.xlog", "com.zui.tassistent", "net.oneplus.odm", "net.oneplus.odm.provider", "net.oneplus.commonlogtool", "net.oneplus.push", "com.ibimuyu.lockscreen", "com.hihonor.bd", "com.coloros.remoteguardservice"):
        return "Ads & Analytics"
    if pkg in ("com.heytap.headset", "com.evenwell.AprUploadService"):
        return "OEM Extras"
    if pkg == "com.oplus.dmp" or low.endswith(".chr") or any(
            k in low for k in ads_keys):
        return "Ads & Analytics"
    if low.startswith(("com.microsoft", "com.skype", "com.linkedin",
                       "com.touchtype.swiftkey")):
        return "Microsoft & Sponsors"
    if low.startswith(("com.facebook", "com.netflix", "com.spotify",
                       "com.amazon", "com.instagram", "com.zhiliaoapp",
                       "com.ss.android", "com.shopee", "com.tokopedia",
                       "com.lazada", "com.booking", "com.agoda",
                       "com.digitalturbine", "com.aura", "com.dti",
                       "com.verizon", "com.vzw", "com.vcast", "com.vzbusiness",
                       "com.visiblemobile", "com.asurion.android.verizon",
                       "com.securityandprivacy.android.verizon",
                       "com.motricity.verizon", "com.telecomsys.directedsms",
                       "com.samsung.vvm", "com.samsung.vmmhux",
                       "com.tmobile", "com.att", "com.sprint", "com.metropcs", "com.mizmowireless",
                       "com.cricketwireless", "com.uscc", "com.myvodafoneapp", "com.vodafone",
                       "es.vodafone", "com.orange", "com.telkomsel", "com.apps.myxl",
                       "com.pure.indosat", "com.smartfren", "com.whatsapp", "com.disney",
                       "in.startv", "com.gamepass", "com.audible", "com.ucmobile",
                       "com.brave", "com.apkpure", "cm.aptoide", "com.huawei.appmarket",
                       "com.xiaomi.mipicks", "com.symantec", "com.kms", "com.cleanmaster",
                       "com.piriform", "com.playrix", "com.dreamgames", "com.kiloo",
                       "com.imangi", "com.ludo", "com.tencent.ig", "com.pubg",
                       "com.vng.pubgmobile", "com.rekoo", "com.activision",
                       "jp.konami", "com.ea.gp", "com.miniclip", "com.ironsrc",
                       "com.locationlabs", "com.asurion", "com.hyperlync",
                       "com.nuance.nmc", "com.appseleration", "com.aetherpal",
                       "com.matchboxmobile", "com.synchronoss", "com.mobitv",
                       "com.sec.omadmspr", "com.prepaid", "com.samsung.attvvm",
                       "com.tencent.mm", "com.tencent.mobileqq", "com.sina.weibo",
                       "com.zhihu", "com.xingin", "com.taobao", "com.tmall",
                       "com.jingdong", "com.xunmeng", "com.achievo", "com.sankuai",
                       "me.ele", "com.wuba", "com.anjuke", "com.sdu.didi",
                       "ctrip.android", "com.qunar", "tv.danmaku",
                       "com.smile.gifmaker", "com.qiyi", "com.tencent.qqlive",
                       "com.youku", "com.netease.cloudmusic", "com.tencent.qqmusic",
                       "com.kugou", "com.ximalaya", "com.baidu", "com.tencent.mtt",
                       "com.ucmobile", "blibli.", "com.bukalapak", "com.tiket",
                       "com.vidio", "com.fta.rctitv", "tv.mola", "id.mncdigital",
                       "org.detikcom", "com.ertanto.kompas", "mobile.android.tribun",
                       "de.zalando", "fr.vinted", "com.asos", "com.ebay.kleinanzeigen",
                       "com.ryanair", "com.mttnow", "de.hafas", "com.vsct",
                       "com.lenovo.anyshare", "shareit.lite", "com.opera.app.news",
                       "com.wetter", "com.linkdokter", "com.ruangguru",
                       "com.kakao", "com.nhn.android", "com.ktshow", "com.lguplus", "com.uplus", "com.mygalaxy", "de.axelspringer", "com.felicanetworks", "com.mobilesuica", "com.nttdocomo", "com.zui", "com.lenovo.club", "com.tongcheng", "com.dianping", "com.hongen", "com.jideos", "com.newskyer", "com.ibimuyu", "com.shoujiduoduo", "com.kaixinkan", "com.xtc.originwidget", "com.einnovation", "com.newleaf", "com.transsnet", "net.bat", "com.talpa", "com.rlk", "com.afmobi", "com.funbase", "com.kddi", "jp.co.softbank", "jp.co.yahoo", "jp.co.bbss", "com.inmobi", "com.skt")):
        return "Social & Partner Preloads"
    if low.startswith(("com.google", "com.android.adservices",
                       "com.android.ondevicepersonalization",
                       "com.android.federatedcompute",
                       "com.android.hotwordenrollment")):
        return "Google Extras"
    return "OEM Extras"


CATEGORIES = ["Ads & Analytics", "Google Extras",
              "Social & Partner Preloads", "Microsoft & Sponsors",
              "Financing (paid off only)", "OEM Extras"]


def save_backup(pkg):
    if not valid_package(pkg):
        return False
    existing = backup_record()
    merged = existing if pkg in existing else existing + [pkg]
    home_ok = pkg in read_package_file(BACKUP_FILE)
    if not home_ok:
        home_ok = append_text_safe(BACKUP_FILE, pkg + "\n")
    sd_ok = _write_record_sd(BACKUP_SD, merged)
    return bool(home_ok or sd_ok)


def remove_from_backup(pkgs):
    drop = set(pkgs)
    remaining = [p for p in backup_record() if p not in drop]
    sd_existed = BACKUP_SD.exists()
    home_ok = write_text_safe(
        BACKUP_FILE, "".join(p + "\n" for p in remaining))
    sd_ok = _write_record_sd(BACKUP_SD, remaining)
    if sd_existed:
        return bool(home_ok and sd_ok)
    return bool(home_ok)


def disable_pkg(pkg, installed, quiet=False):
    if not valid_package(pkg):
        if not quiet:
            print(f"{C.RED}x {T('status_invalid')}{C.RESET} {pkg}")
        return False
    if is_never(pkg):
        if not quiet:
            print(f"{C.RED}x {T('status_blocked')}{C.RESET} {pkg} {C.DIM}{C.GRAY}{T('status_do_not_disable')}{C.RESET}")
        return False
    if not installed or pkg not in installed:
        if not quiet:
            print(f"{C.DIM}{C.GRAY}- {T('status_skip')}  {pkg}{C.RESET}")
        return False
    before = disabled_packages_result()
    if before is not None and pkg in before:
        if pkg in backup_record() and not save_backup(pkg):
            warn(T("record_write_failed", pkg=pkg))
        if not quiet:
            print(f"{C.DIM}{C.GRAY}- {T('status_already_disabled')}  {pkg}{C.RESET}")
        return "already"
    if pkg not in SAFE_SET and pkg not in CAUTION_SET:
        if not quiet:
            print(f"{C.RED}x {T('status_blocked')}{C.RESET} {pkg}")
        return False
    rc, out = rish_cmd(f"pm disable-user --user 0 {pkg}")
    disabled_now = disabled_packages_result()
    success = disabled_now is not None and pkg in disabled_now
    if success:
        if not quiet:
            print(f"{C.GREEN}+{C.RESET} {pkg}")
        if not save_backup(pkg):
            warn(T("record_write_failed", pkg=pkg))
        return True
    if not quiet:
        print(f"{C.YELLOW}!{C.RESET} {pkg} {C.DIM}{C.GRAY}{out}{C.RESET}")
    return False


def clear_pkg_data(pkg):
    if not valid_package(pkg) or (pkg not in SAFE_SET
                                  and pkg not in CAUTION_SET) \
            or is_never(pkg):
        return False
    rc, out = rish_cmd(f"pm clear {pkg}")
    lines = [l.strip().lower() for l in (out or "").splitlines() if l.strip()]
    return rc == 0 and lines == ["success"]


def enable_pkg(pkg):
    if not valid_package(pkg):
        return False
    installed = installed_packages_result()
    if installed is not None and pkg not in installed:
        return False
    disabled_before = disabled_packages_result()
    if installed is not None and disabled_before is not None \
            and pkg not in disabled_before:
        if not remove_from_backup([pkg]):
            warn(T("record_write_failed", pkg=pkg))
        return True
    rish_cmd(f"cmd package install-existing {pkg}")
    rc, out = rish_cmd(f"pm enable {pkg}")
    disabled_now = disabled_packages_result()
    installed_now = installed_packages_result()
    success = (disabled_now is not None and installed_now is not None
               and pkg in installed_now and pkg not in disabled_now)
    if success and not remove_from_backup([pkg]):
        warn(T("record_write_failed", pkg=pkg))
    return success


def uninstall_pkg(pkg, installed, user_pkgs=None, quiet=False):
    if not valid_package(pkg) \
            or (pkg not in SAFE_SET and pkg not in CAUTION_SET) \
            or is_never(pkg):
        if not quiet:
            print(f"{C.RED}x {T('status_blocked')}{C.RESET} {pkg}")
        return False
    if not installed or pkg not in installed:
        return False
    if user_pkgs is None:
        user_pkgs = user_packages_result()
    if not uninstall_eligible(pkg, user_pkgs):
        if not quiet:
            print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T('status_not_user_app')}{C.RESET}")
        return False
    rc, out = rish_cmd(f"pm uninstall --user 0 {pkg}")
    still = _package_list_result("pm list packages")
    success = still is not None and pkg not in still
    if success:
        if not save_uninstalled(pkg):
            warn(T("record_write_failed", pkg=pkg))
        if not remove_from_backup([pkg]):
            warn(T("record_write_failed", pkg=pkg))
        if not quiet:
            print(f"{C.GREEN}+{C.RESET} {pkg}")
        return True
    if not quiet:
        print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{out}{C.RESET}")
    return False


def health_check(offer_restore=True):
    section("Health check", C.CYAN)
    defaults = default_packages()
    critical = (defaults or set()) | {
        "com.android.settings", "com.android.systemui",
        "com.android.vending", "com.google.android.gms",
        "com.google.android.permissioncontroller",
        "com.android.permissioncontroller",
        "com.google.android.setupwizard",
        "com.google.android.pixel.setupwizard",
        "com.google.android.apps.messaging",
        "com.google.android.marvin.talkback",
    }
    stats = device_stats(allow_rish=True)
    info(T("preflight_device", device=device_label()))
    dim("    " + T("battery") + ": "
        + (stats.get("battery") or T("unknown_value")))
    dim("    " + T("free_space", free=stats.get("free")
                   or T("unknown_value")))
    disabled = disabled_packages_result()
    dim("    " + T("disabled") + ": "
        + (str(len(disabled)) if disabled is not None
           else T("unknown_value")))
    if disabled is None or defaults is None:
        warn(T("health_unknown"))
        log_event("HEALTH UNKNOWN")
        return False
    broken = sorted(critical & disabled)
    if not broken:
        success_animation(1, 1, T("health"))
        ok(T("health_ok"))
        log_event("HEALTH OK")
        return True
    err(T("health_broken"))
    for pkg in broken:
        list_row(f"  {C.RED}x{C.RESET} {pkg}")
    log_event(f"HEALTH BROKEN {','.join(broken)}")
    if offer_restore and not YES_MODE and not CLI_MODE and prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('health_restore_q')}{C.RESET}").strip().lower() == "y":
        restored = []
        for pkg in broken:
            list_row(f"{C.CYAN}<{C.RESET} {pkg}")
            if enable_pkg(pkg):
                restored.append(pkg)
        if len(restored) == len(broken):
            ok(T("health_restored"))
        else:
            warn(T("health_partial", ok=len(restored), total=len(broken)))
    return False


def parse_exclude(text, total):
    excluded = set()
    try:
        total = max(0, int(total))
    except Exception:
        return excluded
    for token in re.split(r"[,\s]+", str(text or "").strip()):
        if not token or len(token) > 21 or not token.isascii():
            continue
        m = re.fullmatch(r"(\d{1,9})-(\d{1,9})", token)
        if m:
            a = safe_int(m.group(1))
            b = safe_int(m.group(2))
            if a is None or b is None:
                continue
            lo, hi = min(a, b), max(a, b)
            lo = max(lo, 1)
            hi = min(hi, total)
            if lo <= hi:
                excluded.update(range(lo, hi + 1))
        else:
            value = safe_int(token, 1, total)
            if value is not None:
                excluded.add(value)
    return {n for n in excluded if 1 <= n <= total}


BRAND_PREFIXES = {
    "oppo": ("com.oppo", "com.coloros", "com.nearme", "com.heytap",
             "com.oplus", "com.opos", "com.app.market", "com.redteamobile",
             "com.daemon", "com.finshell", "com.tencent.soter"),
    "oneplus": ("com.oneplus", "net.oneplus", "com.oem", "com.oppo",
                "com.coloros", "com.nearme", "com.heytap", "com.oplus",
                "com.opos"),
    "realme": ("com.realme", "com.realmepay", "com.oppo", "com.coloros",
               "com.nearme", "com.heytap", "com.oplus", "com.opos",
               "com.redteamobile", "com.os.docvault"),
    "xiaomi": ("com.miui", "com.xiaomi", "com.mi.", "com.mipay"),
    "redmi": ("com.miui", "com.xiaomi", "com.mi.", "com.mipay"),
    "poco": ("com.miui", "com.xiaomi", "com.mi.", "com.mipay"),
    "samsung": ("com.samsung", "com.sec"),
    "vivo": ("com.vivo", "com.bbk", "com.iqoo", "com.yozo", "com.android.bbk"),
    "iqoo": ("com.iqoo", "com.vivo", "com.bbk", "com.yozo", "com.android.bbk"),
    "infinix": ("com.infinix", "com.transsion", "com.facemoji"),
    "tecno": ("com.tecno", "com.transsion", "com.facemoji"),
    "itel": ("com.itel", "com.transsion", "com.facemoji"),
    "google": ("com.google",),
    "asus": ("com.asus",),
    "blackshark": ("com.blackshark", "com.miui", "com.xiaomi"),
    "nubia": ("com.nubia", "cn.nubia", "com.redmagic", "com.zte"),
    "redmagic": ("com.redmagic", "com.nubia", "cn.nubia", "com.zte"),
    "zte": ("com.zte", "com.nubia", "cn.nubia", "com.redmagic"),
    "nokia": ("com.evenwell", "com.hmdglobal", "com.hmd.", "com.nokia"),
    "hmd": ("com.evenwell", "com.hmdglobal", "com.hmd.", "com.nokia"),
    "honor": ("com.hihonor", "com.huawei", "com.baidu.input_honor",
              "com.baidu.input_huawei", "androidhnext"),
    "advan": ("com.advan", "com.prize", "com.pri."),
    "motorola": ("com.motorola", "com.lenovo"),
    "nothing": ("com.nothing", "ly.nothing", "com.vilykke",
                "com.aura.oobe.solutions"),
    "sony": ("com.sonymobile", "com.sonyericsson", "com.sony", "com.s.antivirus"),
    "lg": ("com.lge", "com.android.LGSetupWizard"),
    "tcl": ("com.tcl", "com.tct"),
    "sharp": ("jp.co.sharp", "sharp.jp"),
    "fairphone": ("com.fairphone", "com.fp.camera", "com.fp5", "com.tct.endusertest"),
}
ALWAYS_PREFIXES = ("com.google", "com.android", "com.facebook",
                   "com.netflix", "com.microsoft", "com.linkedin",
                   "com.spotify", "com.amazon", "android.autoinstalls",
                   "com.instagram", "com.zhiliaoapp", "com.ss.android",
                   "com.shopee", "com.tokopedia", "com.lazada",
                   "com.booking", "com.agoda", "com.digitalturbine",
                   "com.aura", "com.dti", "com.skype", "com.snapchat",
                   "com.pinterest", "com.twitter", "com.opera",
                   "com.kredivo", "com.finaccel", "com.akulaku",
                   "id.homecredit", "com.homecredit", "com.indodana",
                   "com.payjoy", "com.touchtype.swiftkey", "com.mobile.legends",
                   "com.tencent.ig", "com.dts.freefire", "com.miHoYo",
                   "com.HoYoverse", "com.roblox", "com.activision",
                   "com.supercell", "com.riotgames", "com.epicgames",
                   "com.verizon", "com.vzw", "com.vcast", "com.vzbusiness",
                   "com.visiblemobile", "com.asurion.android.verizon",
                   "com.securityandprivacy.android.verizon",
                   "com.motricity.verizon", "com.customermobile.preload.vzw",
                   "com.telecomsys.directedsms", "com.samsung.vvm",
                   "com.samsung.vmmhux",
                   "com.tmobile", "com.att", "com.sprint", "com.metropcs",
                   "com.mizmowireless", "com.cricketwireless", "com.uscc",
                   "com.myvodafoneapp", "com.vodafone", "es.vodafone",
                   "com.orange", "com.telkomsel", "com.apps.MyXL",
                   "com.pure.indosat", "com.smartfren", "com.whatsapp",
                   "com.disney", "in.startv", "com.gamepass", "com.audible",
                   "com.UCMobile", "com.brave", "com.apkpure", "cm.aptoide",
                   "com.huawei.appmarket", "com.xiaomi.mipicks",
                   "com.symantec", "com.kms", "com.cleanmaster",
                   "com.piriform", "id.dana", "ovo.id", "com.gojek.gopay",
                   "com.shopeepay", "com.beeasy", "com.telkom.mwallet",
                   "com.isaku", "com.bca.sakuku", "io.silvrr",
                   "com.tencent.ig", "com.pubg", "com.vng.pubgmobile",
                   "com.rekoo", "com.activision", "jp.konami", "com.ea.gp",
                   "com.miniclip", "com.playrix", "com.dreamgames",
                   "com.kiloo", "com.imangi", "com.ludo", "com.ironsrc",
                   "com.locationlabs", "com.asurion", "com.hyperlync",
                   "com.nuance.nmc", "com.appseleration", "com.aetherpal",
                   "com.matchboxmobile", "com.synchronoss", "com.mobitv",
                   "com.sec.omadmspr", "com.prepaid", "com.samsung.attvvm",
                   "cn.oneplus", "com.vlife", "com.ted.number",
                   "com.mobiletools", "com.debug.loggerui", "com.hotstar",
                   "com.king", "com.avg", "com.avast", "com.mcafee",
                   "com.dropbox", "com.evernote", "com.adobe",
                   "com.rongcard", "com.emoji.keyboard", "com.cootek",
                   "com.caf", "com.mediatek", "com.wapi",
                   "com.levelinfinite", "com.tencent.tmgp", "com.netease",
                   "com.proximabeta", "com.kurogame", "com.YoStarEN",
                   "com.nexon", "com.mobilelegends", "in.amazon",
                   "com.ebay", "com.alibaba", "com.wish", "com.flipkart",
                   "com.myntra", "com.traveloka", "com.grabtaxi",
                   "com.gojek", "com.jio", "com.airtel")


XIAOMI_REGION_PKGS = {
    "com.android.browser",
    "com.duokan.reader",
    "com.duokan.phone.remotecontroller",
    "com.mi.liveassistant",
    "com.miui.smarttravel",
    "com.mfashiongallery.emag",
    "com.xiaomi.ad.service",
    "android.romstats",
    "com.qiyi.video",
    "com.tencent.qqlive",
    "com.youku.phone",
    "com.netease.cloudmusic",
    "com.tencent.qqmusic",
    "com.kugou.android",
    "com.ximalaya.ting.android",
    "com.ss.android.article.news",
    "com.dragon.read",
    "com.baidu.searchbox",
    "com.tencent.mtt",
    "com.UCMobile",
    "cn.wps.xiaomi.abroad.lite",
    "com.duokan.phone.remotecontroller.peel.plugin",
    "com.xiaomi.adservice",
    "android.autoinstalls.config.Xiaomi.model",
    "com.block.puzzle.game.hippo.mi",
    "com.crazy.juicer.xm",
    "com.ebay.carrier",
    "com.opera.app.news",
    "com.opera.branding",
    "com.opera.branding.news",
    "com.opera.preinstall",
    "com.lenovo.anyshare.gps",
    "shareit.lite",
    "com.swiftkey.swiftkeyconfigurator",
    "com.swiftkey.languageprovider",
    "com.aura.oobe.bouygues",
    "com.aura.oobe.deutsche",
    "com.dti.telefonica",
    "com.dti.bouyguestelecom",
    "com.ironsource.appcloud.oobe.hutchison",
    "com.altice.android.myapps",
    "com.sfr.android.sfrjeux",
    "de.telekom.tsc",
    "com.wetter.androidclient",
    "com.miui.phone.carriers.overlay.vodafone",
    "com.miui.phone.carriers.overlay.h3g",
    "com.msd.JTClient",
    "com.indivara.jneone",
    "com.sicepat.consumer",
    "com.vidio.android",
    "com.fta.rctitv",
    "com.zte.iptvclient.android.idmnc",
    "tv.mola.app",
    "id.mncdigital.inews",
    "org.detikcom.rss",
    "com.ertanto.kompas.official",
    "mobile.android.tribun",
    "com.android.quicksearchbox",
    "com.android.thememanager",
    "com.android.calendar",
    "com.android.email",
    "com.android.fileexplorer",
    "com.android.soundrecorder",
    "com.android.midrive",
    "com.milink.service",
    "com.xiaomi.micloud.sdk",
    "com.miui.accessibility",
    "cn.wps.moffice_eng",
    "cn.wps.moffice_eng.xiaomi.lite",
    "com.mipay.wallet",
    "com.miui.nextpay",
    "com.miui.xiaomi.payment",
    "org.mipay.android.manager",
    "com.unionpay.tsmservice.mi",
    "com.unionpay",
    "com.eg.android.AlipayGphone",
    "com.eastmoney.andriod.berlin",
    "com.baidu.input_mi",
    "com.sohu.inputmethod.sogou.xiaomi",
    "com.iflytek.inputmethod.miui",
    "com.tencent.mm",
    "com.tencent.mobileqq",
    "com.sina.weibo",
    "com.zhihu.android",
    "com.xingin.xhs",
    "com.taobao.taobao",
    "com.tmall.wireless",
    "com.jingdong.app.mall",
    "com.xunmeng.pinduoduo",
    "com.achievo.vipshop",
    "com.sankuai.meituan",
    "me.ele",
    "com.wuba",
    "com.anjuke.android.app",
    "com.sdu.didi.psnger",
    "ctrip.android.view",
    "com.Qunar",
    "com.taobao.trip",
    "tv.danmaku.bili",
    "com.ss.android.ugc.aweme",
    "com.smile.gifmaker",
    "com.autonavi.minimap",
    "com.baidu.BaiduMap",
    "com.facemoji.lite.xiaomi",
    "com.mi.globallayout",
    "com.mipay.wallet.id",
    "com.micredit.in",
    "com.facebook.lite",
    "com.facebook.orca",
    "com.xiaomi.wearable",
    "com.xiaomi.hm.health",
    "com.huami.watch.hmwatchmanager",
    "com.xiaomi.entitlement.o2",
    "com.rongcard.eid",
    "de.zalando.mobile",
    "fr.vinted",
    "com.asos.app",
    "com.ebay.kleinanzeigen",
    "com.ryanair.cheapflights",
    "com.mttnow.droid.easyjet",
    "de.hafas.android.db",
    "com.vsct.vsc.mobile.horaireetresa.android",
    "blibli.mobile.commerce",
    "com.bukalapak.android",
    "com.tiket.gits",
    "com.bca",
    "com.bca.mybca.omni.android",
    "id.co.bri.brimo",
    "id.bmri.livin",
    "id.bni.wondr",
    "src.com.bni",
    "com.linkdokter.halodoc.android",
    "com.ruangguru.livestudents",
}


REGION_PKGS = {
    "andes.oplus.documentsreader": ("oppo", "oneplus", "realme"),
    "blibli.mobile.commerce": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "cn.oneplus.opmms": ("oneplus"),
    "cn.wps.moffice_eng": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.Qunar": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.UCMobile": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.achievo.vipshop": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.afmobi.boomplayer": ("infinix", "tecno", "itel"),
    "com.altice.android.myapps": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.android.bbkmusic": ("vivo", "iqoo"),
    "com.anjuke.android.app": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.asos.app": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.asus.atd.deviceproperty": ("asus"),
    "com.asus.benchmarkblocker": ("asus"),
    "com.asus.focusapplistener": ("asus"),
    "com.asus.livedemo": ("asus"),
    "com.asus.livewallpaper.zf8livewallpaper": ("asus"),
    "com.asus.nextapp": ("asus"),
    "com.asus.nextappcore": ("asus"),
    "com.asus.sysdiagnostic": ("asus"),
    "com.aura.oobe.bouygues": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.aura.oobe.deutsche": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.aura.oobe.ml": ("motorola"),
    "com.aura.oobe.motorola": ("motorola"),
    "com.aura.oobe.samsung": ("samsung"),
    "com.aura.oobe.samsung.gl": ("samsung"),
    "com.autonavi.minimap": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.baidu.BaiduMap": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.baidu.carlife.vivo": ("vivo", "iqoo"),
    "com.baidu.input_hihonor": ("honor"),
    "com.baidu.input_oppo": ("oppo", "oneplus", "realme"),
    "com.baidu.input_vivo": ("vivo", "iqoo"),
    "com.baidu.searchbox": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.bbk.appstore": ("vivo", "iqoo"),
    "com.bbk.photoframewidget": ("vivo", "iqoo"),
    "com.bbk.scene.launcher.theme": ("vivo", "iqoo"),
    "com.bbk.theme.resources": ("vivo", "iqoo"),
    "com.bca": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.bca.mybca.omni.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.bukalapak.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.cnas.main": ("lg"),
    "com.cnas.service": ("lg"),
    "com.cnas.terms": ("lg"),
    "com.coloros.familyguard": ("oppo", "oneplus", "realme"),
    "com.coloros.findmyphone": ("oppo", "oneplus", "realme"),
    "com.coloros.mapcom.frame": ("oppo", "oneplus", "realme"),
    "com.coloros.onekeylockscreen": ("oppo", "oneplus", "realme"),
    "com.coloros.remoteguardservice": ("oppo", "oneplus", "realme"),
    "com.coloros.sauhelper": ("oppo", "oneplus", "realme"),
    "com.coloros.securityguard": ("oppo", "oneplus", "realme"),
    "com.coloros.sharescreen": ("oppo", "oneplus", "realme"),
    "com.coloros.shortcuts": ("oppo", "oneplus", "realme"),
    "com.coloros.translate": ("oppo", "oneplus", "realme"),
    "com.coloros.wifisecuredetect": ("oppo", "oneplus", "realme"),
    "com.dianping.v1": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.dragon.read": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.dti.bouyguestelecom": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.dti.telefonica": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.eastmoney.andriod.berlin": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.ebay.carrier": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.ebay.kleinanzeigen": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.eg.android.AlipayGphone": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.einnovation.temu": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.ertanto.kompas.official": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.evenwell.AprUploadService": ("nokia"),
    "com.evenwell.custmanager": ("nokia"),
    "com.evenwell.mappartner": ("nokia"),
    "com.evenwell.pandorasbox": ("nokia"),
    "com.evenwell.pandorasbox.app": ("nokia"),
    "com.facebook.lite": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.facebook.orca": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.felicanetworks.mfc": ("google", "sony"),
    "com.felicanetworks.mfm.main": ("google", "sony"),
    "com.felicanetworks.mfs": ("google", "sony"),
    "com.felicanetworks.mfw.a.boot": ("google", "sony"),
    "com.felicanetworks.mfw.a.main": ("google", "sony"),
    "com.finshell.wallet": ("oppo", "oneplus", "realme"),
    "com.fta.rctitv": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.funbase.xradio": ("infinix", "tecno", "itel"),
    "com.futuredial.asusdatatransfer": ("asus"),
    "com.futuredial.asuslocalbackup": ("asus"),
    "com.google.android.gms.pay.sidecar": ("google"),
    "com.google.android.pixelnfc": ("google"),
    "com.heytap.datamigration": ("oppo", "oneplus", "realme"),
    "com.heytap.headset": ("oppo", "oneplus", "realme"),
    "com.heytap.htms": ("oppo", "oneplus", "realme"),
    "com.heytap.mall": ("oppo", "oneplus", "realme"),
    "com.heytap.reader": ("oppo", "oneplus", "realme"),
    "com.heytap.vip": ("oppo", "oneplus", "realme"),
    "com.hihonor.HnMultiScreenShot": ("honor"),
    "com.hihonor.airlink": ("honor"),
    "com.hihonor.android.FloatTasks": ("honor"),
    "com.hihonor.android.hnupgradeguide": ("honor"),
    "com.hihonor.android.internal.app": ("honor"),
    "com.hihonor.assetsync": ("honor"),
    "com.hihonor.assetsyncservice": ("honor"),
    "com.hihonor.associateassistant": ("honor"),
    "com.hihonor.audioaccessorymanager": ("honor"),
    "com.hihonor.awareness": ("honor"),
    "com.hihonor.bd": ("honor"),
    "com.hihonor.behaviorauth": ("honor"),
    "com.hihonor.bluetooth": ("honor"),
    "com.hihonor.coauthservice": ("honor"),
    "com.hihonor.crossdeviceserviceshare": ("honor"),
    "com.hihonor.ddmp": ("honor"),
    "com.hihonor.desktop.explorer": ("honor"),
    "com.hihonor.deviceauth": ("honor"),
    "com.hihonor.dsdscardmanager": ("honor"),
    "com.hihonor.fastapp": ("honor"),
    "com.hihonor.game.kitserver": ("honor"),
    "com.hihonor.handoff": ("honor"),
    "com.hihonor.hiaction": ("honor"),
    "com.hihonor.hicard": ("honor"),
    "com.hihonor.hifolder": ("honor"),
    "com.hihonor.himovie": ("honor"),
    "com.hihonor.hisight": ("honor"),
    "com.hihonor.hitouch": ("honor"),
    "com.hihonor.hiview": ("honor"),
    "com.hihonor.hiviewtunnel": ("honor"),
    "com.hihonor.hnasm": ("honor"),
    "com.hihonor.hnbluetoothpencilmanager": ("honor"),
    "com.hihonor.hndockbar": ("honor"),
    "com.hihonor.hnpanpayservice": ("honor"),
    "com.hihonor.iaware": ("honor"),
    "com.hihonor.imedia.sws": ("honor"),
    "com.hihonor.lbs": ("honor"),
    "com.hihonor.livewallpaper": ("honor"),
    "com.hihonor.motionservice": ("honor"),
    "com.hihonor.music": ("honor"),
    "com.hihonor.numberidentity": ("honor"),
    "com.hihonor.permissioncontroller.overlay": ("honor"),
    "com.hihonor.printservice": ("honor"),
    "com.hihonor.privatespace": ("honor"),
    "com.hihonor.remotepassword": ("honor"),
    "com.hihonor.securitypluginbase": ("honor"),
    "com.hihonor.smartshot": ("honor"),
    "com.hihonor.stylus": ("honor"),
    "com.hihonor.synergy": ("honor"),
    "com.hihonor.translator": ("honor"),
    "com.hihonor.trustcircle": ("honor"),
    "com.hihonor.vassistant": ("honor"),
    "com.hihonor.weather": ("honor"),
    "com.hihonor.wifieapsimplmn": ("honor"),
    "com.hihonor.yoyo": ("honor"),
    "com.hoffnung": ("infinix", "tecno", "itel"),
    "com.hongen.app.word": ("oppo", "oneplus", "realme"),
    "com.huawei.android.totemweather": ("honor"),
    "com.huawei.compass": ("honor"),
    "com.huawei.contactscamcard": ("honor"),
    "com.huawei.fido.uafclient": ("honor"),
    "com.huawei.geofence": ("honor"),
    "com.huawei.hidisk": ("honor"),
    "com.huawei.himovie.overseas": ("honor"),
    "com.huawei.ihealth": ("honor"),
    "com.huawei.mirror": ("honor"),
    "com.ibimuyu.lockscreen": ("vivo", "iqoo"),
    "com.indivara.jneone": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.infinix.xpark": ("infinix"),
    "com.infinix.xshare": ("infinix"),
    "com.inmobi.weather": ("motorola"),
    "com.iqoo.secure": ("vivo", "iqoo"),
    "com.ironsource.appcloud.oobe.hutchison": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.jideos.jnotes": ("oppo", "oneplus", "realme"),
    "com.jingdong.app.mall": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.kaixinkan.ugc.video": ("vivo", "iqoo"),
    "com.kaixinkan.ugc.video.atom": ("vivo", "iqoo"),
    "com.kakao.talk": ("samsung"),
    "com.kddi.android.auhomelauncher": ("sony"),
    "com.kddi.android.auinitialsetting": ("sony"),
    "com.kddi.disasterapp": ("sony"),
    "com.kddi.market": ("sony"),
    "com.kt.android.showtouch": ("samsung"),
    "com.ktshow.cs": ("samsung"),
    "com.kugou.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.lenovo.anyshare.gps": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.lenovo.club.app": ("motorola"),
    "com.lenovo.legionzone": ("motorola"),
    "com.lenovo.leos.appstore": ("motorola"),
    "com.lenovo.leos.cloud.sync": ("motorola"),
    "com.lenovo.levoice.caption": ("motorola"),
    "com.lenovo.levoice_agent": ("motorola"),
    "com.lenovo.levoice_notes": ("motorola"),
    "com.lenovo.lsf.user": ("motorola"),
    "com.lenovo.weathercenter": ("motorola"),
    "com.lge.gametuner": ("lg"),
    "com.lge.iuc": ("lg"),
    "com.lge.lgassistant": ("lg"),
    "com.lge.lgmapui": ("lg"),
    "com.lge.lgpay": ("lg"),
    "com.lge.lifetracker": ("lg"),
    "com.lge.lms": ("lg"),
    "com.lge.mlt": ("lg"),
    "com.lge.myplace": ("lg"),
    "com.lge.myplace.engine": ("lg"),
    "com.lge.qlens": ("lg"),
    "com.lge.snappage": ("lg"),
    "com.lge.tdmb": ("lg"),
    "com.lge.twophone": ("lg"),
    "com.lge.updatecenter": ("lg"),
    "com.lge.upsell": ("lg"),
    "com.lguplus.appstore": ("lg"),
    "com.lguplus.lgusetting": ("samsung"),
    "com.lguplus.mobile.cs": ("samsung", "lg"),
    "com.lguplus.pushagent": ("lg"),
    "com.linkdokter.halodoc.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.mcafee.vsm_android_sbm": ("sharp"),
    "com.microsoftsdk.crossdeviceservicebroker": ("honor"),
    "com.mobilesuica.msb.android": ("google"),
    "com.motorola.dimo": ("motorola"),
    "com.msd.JTClient": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.mttnow.droid.easyjet": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.mygalaxy": ("samsung"),
    "com.nearme.themespace": ("oppo", "oneplus", "realme"),
    "com.netease.cloudmusic": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.newleaf.app.android.victor": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.newskyer.draw": ("oppo", "oneplus", "realme"),
    "com.nhn.android.search": ("samsung"),
    "com.nttdocomo.android.dmenu2": ("google"),
    "com.nttdocomo.android.docomoset": ("google"),
    "com.oneplus.accessory": ("oneplus"),
    "com.oneplus.account": ("oneplus"),
    "com.oneplus.backuprestore": ("oneplus"),
    "com.oneplus.bbs": ("oneplus"),
    "com.oneplus.card": ("oneplus"),
    "com.oneplus.chargingpilar": ("oneplus"),
    "com.oneplus.dm": ("oneplus"),
    "com.oneplus.faceunlock": ("oneplus"),
    "com.oneplus.ifaaservice": ("oneplus"),
    "com.oneplus.member": ("oneplus"),
    "com.oneplus.opshelf": ("oneplus"),
    "com.oneplus.opsports": ("oneplus"),
    "com.oneplus.opwlb": ("oneplus"),
    "com.oneplus.simcontacts": ("oneplus"),
    "com.oneplus.store": ("oneplus"),
    "com.oneplus.twspods": ("oneplus"),
    "com.opera.app.news": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.opera.branding": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.opera.branding.news": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.opera.max.oem": ("samsung"),
    "com.opera.preinstall": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.oplus.account": ("oppo", "oneplus", "realme"),
    "com.oplus.game.empowerment.folder": ("oppo", "oneplus", "realme"),
    "com.oplus.melody": ("oppo", "oneplus", "realme"),
    "com.oplus.member": ("oppo", "oneplus", "realme"),
    "com.oplus.play": ("oppo", "oneplus", "realme"),
    "com.oplus.riderMode": ("oppo", "oneplus", "realme"),
    "com.oplus.studycenter": ("oppo", "oneplus", "realme"),
    "com.oplus.tips": ("oppo", "oneplus", "realme"),
    "com.oppo.instant.local.service": ("oppo", "oneplus", "realme"),
    "com.oppo.otaui": ("oppo", "oneplus", "realme"),
    "com.oppo.store": ("oppo"),
    "com.oppo.webview": ("oppo", "oneplus", "realme"),
    "com.qiyi.video": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.rlk.weathers": ("infinix", "tecno", "itel"),
    "com.ruangguru.livestudents": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.ryanair.cheapflights": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.samsung.android.app.dtv.dmb": ("samsung"),
    "com.samsung.android.spaymini": ("samsung"),
    "com.samsung.ecomm.global.in": ("samsung"),
    "com.sankuai.meituan": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.sdu.didi.psnger": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.sfr.android.sfrjeux": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.sh.smart.caller": ("infinix", "tecno", "itel"),
    "com.shoujiduoduo.ringtone": ("vivo", "iqoo"),
    "com.sicepat.consumer": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.sina.weibo": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.skt.skaf.A000Z00040": ("samsung", "lg"),
    "com.skt.skaf.OA00018282": ("samsung", "lg"),
    "com.skt.tmap.ku": ("samsung"),
    "com.smile.gifmaker": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.sohu.inputmethod.sogouoem": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.sonymobile.assist": ("sony"),
    "com.sonymobile.assist.persistent": ("sony"),
    "com.sonymobile.coverapp2": ("sony"),
    "com.sonymobile.entrance": ("sony"),
    "com.sonymobile.prediction": ("sony"),
    "com.sonymobile.smartnotification": ("sony"),
    "com.ss.android.article.news": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.ss.android.ugc.aweme": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.swiftkey.languageprovider": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.swiftkey.swiftkeyconfigurator": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.talpa.hibrowser": ("infinix", "tecno", "itel"),
    "com.taobao.taobao": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.taobao.trip": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tecno.hioscenter": ("tecno"),
    "com.tencent.mm": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tencent.mobileqq": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tencent.mtt": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tencent.qqlive": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tencent.qqmusic": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tiket.gits": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.tmall.wireless": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.tongcheng.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.transsion.aftersalecalibrationtool": ("infinix", "tecno", "itel"),
    "com.transsion.agingfunction": ("infinix", "tecno", "itel"),
    "com.transsion.aisettings": ("infinix", "tecno", "itel"),
    "com.transsion.audioshare": ("infinix", "tecno", "itel"),
    "com.transsion.audiosmartconnect": ("infinix", "tecno", "itel"),
    "com.transsion.auto": ("infinix", "tecno", "itel"),
    "com.transsion.autotest.factory": ("infinix", "tecno", "itel"),
    "com.transsion.cleanmanager": ("infinix", "tecno", "itel"),
    "com.transsion.compass": ("infinix", "tecno", "itel"),
    "com.transsion.dataservice": ("infinix", "tecno", "itel"),
    "com.transsion.fmradio": ("infinix", "tecno", "itel"),
    "com.transsion.healthlife": ("infinix", "tecno", "itel"),
    "com.transsion.hiparty": ("infinix", "tecno", "itel"),
    "com.transsion.iotservice": ("infinix", "tecno", "itel"),
    "com.transsion.kolun.aiservice": ("infinix", "tecno", "itel"),
    "com.transsion.kolun.assistant": ("infinix", "tecno", "itel"),
    "com.transsion.letswitch": ("infinix", "tecno", "itel"),
    "com.transsion.magazineservice": ("infinix", "tecno", "itel"),
    "com.transsion.magazineservice.xos": ("infinix", "tecno", "itel"),
    "com.transsion.magicfont": ("infinix", "tecno", "itel"),
    "com.transsion.magicshow": ("infinix", "tecno", "itel"),
    "com.transsion.notebook": ("infinix", "tecno", "itel"),
    "com.transsion.phoenix": ("infinix", "tecno", "itel"),
    "com.transsion.plat.appupdate": ("infinix", "tecno", "itel"),
    "com.transsion.recommendation": ("infinix", "tecno", "itel"),
    "com.transsion.safe": ("infinix", "tecno", "itel"),
    "com.transsion.scanningrecharger": ("infinix", "tecno", "itel"),
    "com.transsion.smartmessage": ("infinix", "tecno", "itel"),
    "com.transsion.tabe": ("infinix", "tecno", "itel"),
    "com.transsion.tecnospot": ("infinix", "tecno", "itel"),
    "com.transsion.telemetry": ("infinix", "tecno", "itel"),
    "com.transsion.theme": ("infinix", "tecno", "itel"),
    "com.transsion.videocallenhancer": ("infinix", "tecno", "itel"),
    "com.transsion.wallet.infinix": ("infinix"),
    "com.transsion.wallet.tecno": ("tecno"),
    "com.transsion.wezone": ("infinix", "tecno", "itel"),
    "com.transsion.zahooc": ("infinix", "tecno", "itel"),
    "com.transsnet.store": ("infinix", "tecno", "itel"),
    "com.trassion.batterylab": ("infinix", "tecno", "itel"),
    "com.trassion.infinix.xclub": ("infinix"),
    "com.uc.browser.en": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.unionpay": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.unionpay.tsmservice": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.uplus.oemsearch": ("lg"),
    "com.uplus.onphone": ("samsung", "lg"),
    "com.vidio.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.vivo.agent": ("vivo", "iqoo"),
    "com.vivo.ai.ime.nex": ("vivo", "iqoo"),
    "com.vivo.browser.novel.widget": ("vivo", "iqoo"),
    "com.vivo.car.networking": ("vivo", "iqoo"),
    "com.vivo.card": ("vivo", "iqoo"),
    "com.vivo.countdownwidget": ("vivo", "iqoo"),
    "com.vivo.desktopstickers": ("vivo", "iqoo"),
    "com.vivo.doubleinstance": ("vivo", "iqoo"),
    "com.vivo.dream.clock": ("vivo", "iqoo"),
    "com.vivo.dream.music": ("vivo", "iqoo"),
    "com.vivo.dream.weather": ("vivo", "iqoo"),
    "com.vivo.familycare.widget": ("vivo", "iqoo"),
    "com.vivo.floatingball": ("vivo", "iqoo"),
    "com.vivo.fuelsummary": ("vivo", "iqoo"),
    "com.vivo.gametrain": ("vivo", "iqoo"),
    "com.vivo.healthcode": ("vivo", "iqoo"),
    "com.vivo.healthwidget": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.behavior": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.behaviorcity": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.behaviormountain": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.box": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.boxres": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.coffeetime": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.coralsea": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.floatingcloud": ("vivo", "iqoo"),
    "com.vivo.livewallpaper.silk": ("vivo", "iqoo"),
    "com.vivo.minigamecenter": ("vivo", "iqoo"),
    "com.vivo.motormode": ("vivo", "iqoo"),
    "com.vivo.musicwidgetmix": ("vivo", "iqoo"),
    "com.vivo.permissionmanager": ("vivo", "iqoo"),
    "com.vivo.puresearch": ("vivo", "iqoo"),
    "com.vivo.quickpay": ("vivo", "iqoo"),
    "com.vivo.remoteassistant": ("vivo", "iqoo"),
    "com.vivo.safecenter": ("vivo", "iqoo"),
    "com.vivo.secime.service": ("vivo", "iqoo"),
    "com.vivo.setupwizard": ("vivo", "iqoo"),
    "com.vivo.simpleiconthemeres": ("vivo", "iqoo"),
    "com.vivo.simplelauncher": ("vivo", "iqoo"),
    "com.vivo.smartanswer": ("vivo", "iqoo"),
    "com.vivo.smartremote": ("vivo", "iqoo"),
    "com.vivo.space": ("vivo", "iqoo"),
    "com.vivo.timerwidget": ("vivo", "iqoo"),
    "com.vivo.tips": ("vivo", "iqoo"),
    "com.vivo.translator": ("vivo", "iqoo"),
    "com.vivo.video.widget": ("vivo", "iqoo"),
    "com.vivo.wallet": ("vivo", "iqoo"),
    "com.vivo.wallet.appwidget": ("vivo", "iqoo"),
    "com.vivo.weather.provider": ("vivo", "iqoo"),
    "com.vivo.website": ("vivo", "iqoo"),
    "com.vivo.widget.calendar": ("vivo", "iqoo"),
    "com.vivo.widget.cleanspeed": ("vivo", "iqoo"),
    "com.vivo.widget.gallery": ("vivo", "iqoo"),
    "com.vivo.widget.timemanager": ("vivo", "iqoo"),
    "com.vivo.widgetweather": ("vivo", "iqoo"),
    "com.vsct.vsc.mobile.horaireetresa.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.wapi.wapicertmanage": ("oppo", "oneplus", "realme"),
    "com.wetter.androidclient": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.wuba": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.ximalaya.ting.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.xingin.xhs": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.xtc.originwidget": ("vivo", "iqoo"),
    "com.xunmeng.pinduoduo": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.youku.phone": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.zhihu.android": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "com.zte.iptvclient.android.idmnc": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "com.zui.antitheft": ("motorola"),
    "com.zui.browser": ("motorola"),
    "com.zui.bugtogo": ("motorola"),
    "com.zui.calculator": ("motorola"),
    "com.zui.calendar": ("motorola"),
    "com.zui.contacts": ("motorola"),
    "com.zui.cores": ("motorola"),
    "com.zui.deviceidservice": ("motorola"),
    "com.zui.game.service": ("motorola"),
    "com.zui.launcher": ("motorola"),
    "com.zui.mms": ("motorola"),
    "com.zui.oneime": ("motorola"),
    "com.zui.ota": ("motorola"),
    "com.zui.recorder": ("motorola"),
    "com.zui.safecenter": ("motorola"),
    "com.zui.setupwizard": ("motorola"),
    "com.zui.tassistent": ("motorola"),
    "com.zui.userexperience": ("motorola"),
    "com.zui.wallet": ("motorola"),
    "com.zui.weather": ("motorola"),
    "com.zui.xlog": ("motorola"),
    "ctrip.android.view": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "de.axelspringer.yana.zeropage": ("samsung"),
    "de.hafas.android.db": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "de.telekom.tsc": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "de.zalando.mobile": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "fr.vinted": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "id.bmri.livin": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "id.bni.wondr": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "id.co.bri.brimo": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "id.mncdigital.inews": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "jp.co.bbss.android.security.sagiwall_softbank": ("sharp"),
    "jp.co.softbank.OfficialApp": ("sharp"),
    "jp.co.softbank.livr": ("sharp"),
    "jp.co.softbank.wispr.froyo": ("sharp"),
    "jp.co.yahoo.android.ebookjapan.preinstall": ("sharp"),
    "jp.co.yahoo.android.mtop.shortcut": ("sharp"),
    "jp.co.yahoo.android.paypayfleamarket": ("sharp"),
    "jp.co.yahoo.android.sports.sportsnavi": ("sharp"),
    "me.ele": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "mobile.android.tribun": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "net.bat.store": ("infinix", "tecno", "itel"),
    "net.oneplus.commonlogtool": ("oneplus"),
    "net.oneplus.forums": ("oneplus"),
    "net.oneplus.odm": ("oneplus"),
    "net.oneplus.odm.provider": ("oneplus"),
    "net.oneplus.push": ("oneplus"),
    "net.oneplus.widget": ("oneplus"),
    "org.detikcom.rss": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "shareit.lite": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "src.com.bni": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
    "tv.danmaku.bili": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark"),
    "tv.mola.app": ("xiaomi", "redmi", "poco", "oppo", "oneplus", "realme", "vivo", "iqoo", "honor", "samsung", "motorola", "nubia", "redmagic", "zte", "blackshark", "infinix", "tecno", "itel", "nothing"),
}

def brand_relevant(pkg, brand=None):
    if pkg in ("android", "com.termux", "moe.shizuku.privileged.api",
               "org.ifaa.aidl.manager",
               "com.qualcomm.qti.telephonyservice",
               "com.lbe.security.miui"):
        return True
    if brand is None:
        _, _, brand = detect_device()
    if re.match(r"com\.android\.bbk", pkg, re.I):
        return brand in ("vivo", "iqoo")
    if pkg in REGION_PKGS:
        brands = REGION_PKGS[pkg]
        if isinstance(brands, str):
            brands = (brands,)
        return bool(brand) and brand in brands
    if pkg in XIAOMI_REGION_PKGS:
        return brand in ("xiaomi", "redmi", "poco")
    if brand not in BRAND_PREFIXES:
        return pkg.startswith(ALWAYS_PREFIXES)
    if pkg.startswith(ALWAYS_PREFIXES):
        return True
    return pkg.startswith(BRAND_PREFIXES[brand])


APP_GROUPS = {
    "browser": ("com.heytap.browser", "com.nearme.browser", "com.coloros.browser",
                "com.mi.globalbrowser", "com.vivo.browser",
                "com.transsion.browser", "com.android.chrome",
                "com.sec.android.app.sbrowser", "com.microsoft.emmx",
                "com.opera.browser", "cn.nubia.browser", "com.prize.browser",
                "com.UCMobile.intl", "com.brave.browser", "com.brave.browser_beta",
                "com.hihonor.browser", "com.android.browser", "com.tencent.mtt",
                "com.UCMobile", "com.huawei.browser", "com.zui.browser", "com.talpa.hibrowser",
                "com.transsion.phoenix", "com.uc.browser.en"),
    "gallery": ("com.coloros.gallery3d", "com.miui.gallery",
                "com.sec.android.gallery3d", "com.vivo.gallery",
                "com.transsion.gallery", "com.infinix.gallery",
                "com.tecno.gallery", "com.itel.gallery",
                "com.google.android.apps.photos", "com.asus.gallery",
                "com.blackshark.gallery", "com.nubia.gallery",
                "com.oneplus.gallery", "cn.nubia.gallery3d", "com.hihonor.photos",
                "com.nothing.gallery", "com.sonyericsson.album"),
    "file manager": ("com.coloros.filemanager", "com.mi.android.globalFileexplorer",
                     "com.sec.android.app.myfiles", "com.vivo.filemanager",
                     "com.transsion.filemanagerx", "com.transsion.filemanager",
                     "com.google.android.apps.nbu.files", "com.asus.filemanager",
                     "com.oneplus.filemanager", "cn.nubia.myfile", "com.lge.filemanager",
                     "cn.nubia.filebrowser", "com.android.fileexplorer",
                     "com.hihonor.filemanager", "com.huawei.hidisk"),
    "camera": ("com.coloros.camera", "com.oppo.camera", "com.vivo.camera",
               "com.transsion.camera", "com.asus.camera",
               "com.blackshark.camera", "com.nubia.camera", "com.zte.camera",
               "com.evenwell.camera2", "com.hmdglobal.camera2",
               "com.hmdglobal.app.camera",
               "com.google.android.GoogleCamera", "com.motorola.camera3",
               "com.motorola.camera2", "com.hihonor.camera",
               "com.nothing.camera", "com.fp.camera", "com.fp5.camera"),
    "keyboard": ("com.coloros.keyboard", "com.google.android.inputmethod.latin",
                 "com.sec.android.inputmethod", "com.facemoji.lite.transsion",
                 "com.emoji.keyboard.touchpal", "com.asus.ime",
                 "com.asus.keyboard", "com.oppo.inputmethod", "com.hihonor.inputmethod",
                 "com.baidu.input_honor", "com.baidu.input_huawei",
                 "com.google.android.apps.inputmethod.hindi",
                 "com.miui.securityinputmethod", "com.touchtype.swiftkey",
                 "com.android.inputmethod.latin", "com.lge.ime",
                 "com.sonyericsson.textinput.chinese", "com.sonymobile.pobox",
                 "com.baidu.input_mi", "com.sohu.inputmethod.sogou.xiaomi",
                 "com.iflytek.inputmethod.miui", "com.facemoji.lite.xiaomi", "com.baidu.input_oppo", "com.baidu.input_vivo",
                 "com.baidu.input_hihonor", "com.sohu.inputmethod.sogouoem",
                 "com.zui.oneime", "com.vivo.ai.ime.nex"),
    "launcher": ("com.coloros.launcher", "com.oppo.launcher", "com.miui.home",
                 "com.sec.android.app.launcher", "com.vivo.launcher",
                 "com.bbk.launcher2", "com.transsion.XOSLauncher",
                 "com.transsion.hilauncher", "com.google.android.apps.nexuslauncher",
                 "com.asus.launcher", "com.asus.easylauncher",
                 "com.blackshark.launcher",
                 "com.nubia.launcher", "cn.nubia.launcher",
                 "com.oneplus.launcher", "net.oneplus.launcher",
                 "com.realme.launcher", "com.mi.android.globallauncher",
                 "com.hihonor.android.launcher", "com.huawei.android.launcher",
                 "com.zte.mifavor.launcher", "com.motorola.launcher3",
                 "com.nothing.launcher", "com.microsoft.launcher",
                 "com.zte.easymode", "com.android.launcher",
                 "com.android.launcher3", "com.infinix.launcher",
                 "com.tecno.launcher", "com.itel.launcher", "com.lge.launcher2",
                 "com.zui.launcher", "com.vivo.simplelauncher",
                 "com.transsion.XOSLauncher", "com.kddi.android.auhomelauncher",
                 "com.lge.launcher3", "com.lge.easyhome", "com.tcl.android.launcher"),
    "dialer": ("com.google.android.dialer", "com.oneplus.dialer",
               "com.oppo.dialer", "com.coloros.dialer", "com.vivo.dialer",
               "com.transsion.dialer", "com.asus.dialer", "com.hihonor.contacts",
               "com.huawei.contacts",
               "com.blackshark.dialer", "com.nubia.dialer", "com.zte.dialer",
               "cn.nubia.contacts", "com.sh.smart.caller", "com.zui.contacts"),
    "SMS": ("com.google.android.apps.messaging", "com.samsung.android.messaging",
            "com.oneplus.mms", "com.oppo.mms", "com.coloros.mms",
            "com.vivo.sms", "com.transsion.sms", "com.asus.messaging",
            "com.blackshark.sms", "com.nubia.sms", "com.zte.mms",
            "com.verizon.messaging.vzmsgs", "com.zui.mms",
            "com.transsion.smartmessage"),
    "clock": ("cn.nubia.deskclock.preset", "com.android.BBKClock",
              "com.android.deskclock", "com.asus.deskclock",
              "com.coloros.alarmclock", "com.coloros.clock",
              "com.google.android.deskclock", "com.hihonor.deskclock",
              "com.oneplus.deskclock", "com.sec.android.app.clockpackage",
              "com.transsion.clock", "com.sonyericsson.organizer"),
    "calendar": ("cn.nubia.calendar.preset", "com.bbk.calendar",
                 "com.coloros.calendar", "com.google.android.calendar",
                 "com.hihonor.calendar", "com.android.calendar", "com.infinix.calendar",
                 "com.itel.calendar", "com.samsung.android.calendar",
                 "com.tecno.calendar", "com.transsion.calendar", "com.sonyericsson.organizer",
                 "com.vivo.calendar", "com.xiaomi.calendar"),
    "contacts": ("com.google.android.contacts", "com.android.contacts",
                 "com.asus.contacts", "com.blackshark.contacts",
                 "com.coloros.contacts", "com.hihonor.contacts",
                 "com.huawei.contacts", "com.nubia.contacts",
                 "cn.nubia.contacts", "com.oppo.contacts",
                 "com.transsion.contacts", "com.vivo.contacts",
                 "com.zte.contacts"),
}


def last_app_protected(installed, targets, defaults=None, disabled="query"):
    if disabled == "query":
        disabled = disabled_packages_result()
    protected = {}
    target_set = set(targets)
    defaults = set(defaults or ())
    for group, pkgs in APP_GROUPS.items():
        present = [pkg for pkg in pkgs if pkg in installed]
        if disabled is None:
            for pkg in present:
                if pkg in target_set:
                    protected[pkg] = f"last {group} app"
            continue
        enabled = [pkg for pkg in present if pkg not in disabled]
        remaining = [pkg for pkg in enabled if pkg not in target_set]
        if enabled and not remaining:
            keep_one = next((pkg for pkg in enabled if pkg in defaults),
                            sorted(enabled)[0])
            protected[keep_one] = f"last {group} app"
    return protected


APP_NAMES = {
    "android": "Android System",
    "com.wssyncmldm": "Samsung Software Update",
    "com.sec.android.soagent": "Samsung SOAgent",
    "com.ws.dm": "Samsung Device Management",
    "com.wsomacp": "Samsung OMA Client Provisioning",
    "com.oplus.ota": "Software Update (OPPO/OnePlus)",
    "com.bbk.updater": "Vivo System Update",
    "com.sonymobile.updatecenter": "Sony Software Update",
    "android.autoinstalls.config.oppo": "OPPO Auto Install Config",
    "cn.nubia.launcher": "Nubia Launcher",
    "cn.oneplus.photos": "OnePlus Gallery",
    "com.activision.callofduty.shooter": "Call of Duty: Mobile",
    "com.adobe.reader": "Adobe Acrobat Reader",
    "com.agoda.mobile.consumer": "Agoda",
    "com.airtel.myairtel": "Airtel Thanks",
    "com.akulaku.android": "Akulaku",
    "com.akulaku.credit": "Akulaku Credit",
    "com.alibaba.aliexpresshd": "AliExpress",
    "com.amazon.appmanager": "Amazon App Manager",
    "com.amazon.avod.thirdpartyclient": "Prime Video",
    "com.amazon.kindle": "Amazon Kindle",
    "com.amazon.mp3": "Amazon Music",
    "com.amazon.mShop.android.shopping": "Amazon Shopping",
    "com.android.adservices.api": "Android Ad Services API",
    "com.android.bbkcalculator": "vivo Calculator",
    "com.android.BBKClock": "vivo Clock",
    "com.android.bbklog": "vivo Log Service",
    "com.android.bbksoundrecorder": "vivo Recorder",
    "com.android.bips": "Built-in Print Service",
    "com.android.bluetooth": "Bluetooth",
    "com.android.bookmarkprovider": "Bookmark Provider",
    "com.android.camera2": "Camera",
    "com.android.cellbroadcastreceiver": "Cell Broadcast Receiver",
    "com.android.certinstaller": "Certificate Installer",
    "com.android.chrome": "Google Chrome",
    "com.android.contacts": "Contacts",
    "com.android.cts.verifier": "CTS Verifier",
    "com.android.deskclock": "Clock",
    "com.android.devicelockcontroller": "Device Lock Controller",
    "com.android.dreams.basic": "Basic Daydreams",
    "com.android.egg": "Android Easter Egg",
    "com.android.federatedcompute.services": "Federated Compute Services",
    "com.android.fmradio": "FM Radio",
    "com.android.hotwordenrollment.okgoogle": "OK Google Hotword Enrollment",
    "com.android.hotwordenrollment.xgoogle": "Hey Google Hotword Enrollment",
    "com.android.ims": "IMS Service",
    "com.android.inputmethod.latin": "Android Keyboard (AOSP)",
    "com.android.keychain": "Key Chain",
    "com.android.launcher": "Android Launcher",
    "com.android.launcher3": "Launcher3",
    "com.android.mms": "Messaging",
    "com.android.nfc": "NFC Service",
    "com.android.ondevicepersonalization.services": "On-Device Personalization",
    "com.android.packageinstaller": "Package Installer",
    "com.android.permissioncontroller": "Permission Controller",
    "com.android.phone": "Phone Services",
    "com.android.printspooler": "Print Spooler",
    "com.android.providers.contacts": "Contacts Storage",
    "com.android.providers.downloads": "Download Manager",
    "com.android.providers.media": "Media Storage Provider",
    "com.android.providers.media.module": "Media Storage",
    "com.android.providers.settings": "Settings Storage",
    "com.android.providers.telephony": "Phone and Messaging Storage",
    "com.android.server.telecom": "Call Management",
    "com.android.settings": "Settings",
    "com.android.stk": "SIM Toolkit",
    "com.android.systemui": "System UI",
    "com.android.telephony": "Telephony Service",
    "com.android.traceur": "System Tracing",
    "com.android.vending": "Google Play Store",
    "com.android.VideoPlayer": "vivo Video Player",
    "com.android.wallpaper.livepicker": "Live Wallpaper Picker",
    "com.android.wifi": "Wi-Fi Service",
    "com.app.market": "App Market",
    "com.asus.adservice": "ASUS Ad Service",
    "com.asus.analytics": "ASUS Analytics Service",
    "com.asus.asusincallui": "ASUS In-Call UI",
    "com.asus.bugreport": "ASUS Bug Report",
    "com.asus.calculator": "ASUS Calculator",
    "com.asus.contacts": "ASUS Contacts",
    "com.asus.deskclock": "ASUS Clock",
    "com.asus.diagnostic": "ASUS Device Diagnostics",
    "com.asus.dialer": "ASUS Phone",
    "com.asus.email": "ASUS Email",
    "com.asus.filemanager": "ASUS File Manager",
    "com.asus.gallery": "ASUS Gallery",
    "com.asus.gamecenter": "ASUS Game Center",
    "com.asus.ime": "ASUS Keyboard Service",
    "com.asus.keyboard": "ASUS Keyboard",
    "com.asus.launcher": "ASUS Launcher",
    "com.asus.logkit": "ASUS Log Kit",
    "com.asus.messaging": "ASUS Messages",
    "com.asus.mirroring": "ASUS Screen Mirroring",
    "com.asus.mobilemanager": "ASUS Mobile Manager",
    "com.asus.music": "ASUS Music",
    "com.asus.notes": "ASUS Notes",
    "com.asus.photomaster": "ASUS PhotoMaster",
    "com.asus.quickmemo": "ASUS Quick Memo",
    "com.asus.rog.armoury": "Armoury Crate",
    "com.asus.rog.gamecenter": "ROG Game Center",
    "com.asus.screensaver": "ASUS Screen Saver",
    "com.asus.soundrecorder": "ASUS Sound Recorder",
    "com.asus.splendid": "ASUS Splendid",
    "com.asus.themestore": "ASUS Theme Store",
    "com.asus.updateinbox": "ASUS Update Inbox",
    "com.asus.usercenter": "ASUS User Center",
    "com.asus.videomaster": "ASUS VideoMaster",
    "com.asus.weather": "ASUS Weather",
    "com.asus.webstorage": "ASUS WebStorage",
    "com.asus.zenflashlight": "ASUS Flashlight",
    "com.asus.zentalk": "ASUS ZenTalk",
    "com.asus.alwayson": "ASUS Always-on Display",
    "com.asus.appupdater": "ASUS App Updater",
    "com.asus.asusbacktap": "ASUS Back Tap",
    "com.asus.asussettingsbackuphelper": "ASUS Settings Backup Helper",
    "com.asus.atd.smmitest": "ASUS SMMI Test",
    "com.asus.audiowizard": "ASUS AudioWizard",
    "com.asus.backuprestore": "ASUS Backup",
    "com.asus.camera": "ASUS Camera",
    "com.asus.configupdater": "ASUS Config Updater",
    "com.asus.dm": "ASUS System Update",
    "com.asus.easylauncher": "ASUS Easy Mode",
    "com.asus.ephotoburst": "ASUS Burst Shot Viewer",
    "com.asus.faceunlockservice": "ASUS Face Unlock Service",
    "com.asus.gamewidget": "ASUS Game Genie",
    "com.asus.gamewidget.service": "ASUS Game Genie Service",
    "com.asus.hbm": "ASUS High Brightness Mode",
    "com.asus.ia.asusapp": "MyASUS",
    "com.asus.imagesearch": "ASUS Image Search",
    "com.asus.inadvertentTouch": "ASUS Inadvertent Touch",
    "com.asus.key_status": "ASUS Key Status Tool",
    "com.asus.livedemoservice": "ASUS Live Demo Service",
    "com.asus.lockscreen2": "ASUS Lockscreen",
    "com.asus.loguploader": "ASUS Log Tool",
    "com.asus.loguploaderproxy": "ASUS Bug Reporter Proxy",
    "com.asus.mobilemanagerservice": "ASUS Mobile Manager Service",
    "com.asus.openbeta2": "ASUS Open Beta",
    "com.asus.powersaver": "ASUS PowerMaster",
    "com.asus.sarprotection": "ASUS SAR Protection",
    "com.asus.screenrecorder": "ASUS Screen Recorder",
    "com.asus.setupwizard": "ASUS Setup Wizard",
    "com.asus.smartcover": "ASUS Smart Cover",
    "com.asus.smartkey": "ASUS Smart Key",
    "com.asus.smartreading": "ASUS Smart Reading",
    "com.asus.stitchimage.service": "ASUS Stitch Image Service",
    "com.asus.sysmonitor": "ASUS Device Health",
    "com.asus.system.api": "ASUS Boost",
    "com.asus.systemcolor": "ASUS System Color",
    "com.asus.taskwidget": "ASUS Task Manager Widget",
    "com.asus.theme.color.asusui": "ASUS UI Theme",
    "com.asus.theme.color.rog": "ROG Theme",
    "com.asus.themeapp": "ASUS Themes",
    "com.asus.themeservice": "ASUS Theme Service",
    "com.asus.tips": "ASUS Tips",
    "com.asus.twinapps": "ASUS Twin Apps",
    "com.asus.twinappsservice": "ASUS Twin Apps Service",
    "com.asus.UpdateLauncher": "ASUS Updater Launcher",
    "com.asus.userfeedback": "ZenUI Help",
    "com.asus.visualmaster": "ASUS VisualMaster",
    "com.asus.weathertime": "ASUS Weather Time",
    "com.asus.wifi.resources.overlay": "ASUS Wi-Fi Resources Overlay",
    "com.asus.zenmotion": "ASUS ZenMotion",
    "com.aura.oobe": "Aura OOBE Service",
    "com.avast.android.mobilesecurity": "Avast Antivirus",
    "com.avg.cleaner": "AVG Cleaner",
    "com.bbk.account": "vivo Account",
    "com.bbk.analytics": "vivo Analytics Service",
    "com.bbk.calendar": "vivo Calendar",
    "com.bbk.cloud": "vivo Cloud",
    "com.bbk.daemon": "vivo Daemon Service",
    "com.bbk.iqoo.logsystem": "iQOO Log System",
    "com.bbk.launcher2": "vivo Launcher",
    "com.bbk.note": "vivo Notes",
    "com.bbk.photoframe": "vivo Photo Frame",
    "com.bbk.theme": "vivo Themes",
    "com.bbk.voiceassistant": "vivo Voice Assistant",
    "com.bbk.weather": "vivo Weather",
    "com.blackshark.adservice": "Black Shark Ad Service",
    "com.blackshark.analytics": "Black Shark Analytics Service",
    "com.blackshark.camera": "Black Shark Camera",
    "com.blackshark.contacts": "Contacts",
    "com.blackshark.dialer": "Phone",
    "com.blackshark.gallery": "Gallery",
    "com.blackshark.gamecenter": "Game Center",
    "com.blackshark.gamespace": "Game Space",
    "com.blackshark.launcher": "Black Shark Launcher",
    "com.blackshark.led": "Black Shark LED Service",
    "com.blackshark.logkit": "Black Shark Log Kit",
    "com.blackshark.music": "Music",
    "com.blackshark.notes": "Notes",
    "com.blackshark.sharkspace": "Shark Space",
    "com.blackshark.sms": "Messages",
    "com.blackshark.store": "Black Shark Store",
    "com.blackshark.voiceassistant": "Voice Assistant",
    "com.blackshark.wallpaper": "Wallpapers",
    "com.blackshark.weather": "Weather",
    "com.booking": "Booking.com",
    "com.caf.fmradio": "FM Radio",
    "com.coloros.accessibilityassistant": "ColorOS Accessibility Assistant",
    "com.coloros.activation": "ColorOS Activation",
    "com.coloros.activation.overlay.common": "ColorOS Activation Overlay",
    "com.coloros.aftersalesservice": "OPPO After-Sales Service",
    "com.coloros.alarmclock": "Alarm Clock",
    "com.coloros.appmanager": "ColorOS App Manager",
    "com.coloros.apprecover": "ColorOS App Recovery",
    "com.coloros.assistantscreen": "Assistant Screen",
    "com.coloros.avastofferwall": "Avast Offer Wall",
    "com.coloros.backuprestore": "Clone Phone",
    "com.coloros.backuprestore.remoteservice": "Clone Phone Remote Service",
    "com.coloros.blacklist": "ColorOS Blocklist Service",
    "com.coloros.blacklistapp": "Blocklist",
    "com.coloros.bootreg": "ColorOS Boot Registration Service",
    "com.coloros.browser": "Browser",
    "com.coloros.calculator": "Calculator",
    "com.coloros.calendar": "Calendar",
    "com.coloros.camera": "Camera",
    "com.coloros.childrenspace": "Kids Space",
    "com.coloros.clock": "Clock",
    "com.coloros.cloud": "HeyTap Cloud",
    "com.coloros.codebook": "ColorOS Codebook Service",
    "com.coloros.colordirectservice": "ColorOS Direct Service",
    "com.coloros.colorfilestand": "ColorOS File Stand",
    "com.coloros.compass2": "Compass",
    "com.coloros.contacts": "Contacts",
    "com.coloros.dialer": "Phone",
    "com.coloros.digitalwellbeing": "Digital Wellbeing",
    "com.coloros.directui": "ColorOS Direct UI",
    "com.coloros.eyeprotect": "ColorOS Eye Protection",
    "com.coloros.feedback": "OPPO Feedback",
    "com.coloros.filemanager": "My Files",
    "com.coloros.flashlight": "Flashlight",
    "com.coloros.floatassistant": "ColorOS Floating Assistant",
    "com.coloros.focusmode": "Focus Mode",
    "com.coloros.gallery3d": "Photos (Gallery)",
    "com.coloros.gamespace": "Game Space",
    "com.coloros.gamespaceui": "Game Space UI",
    "com.coloros.gesture": "ColorOS Gesture Service",
    "com.coloros.healthcheck": "ColorOS Health Check",
    "com.coloros.healthservice": "ColorOS Health Service",
    "com.coloros.karaoke": "ColorOS Karaoke",
    "com.coloros.keyboard": "ColorOS Keyboard",
    "com.coloros.launcher": "System Launcher",
    "com.coloros.lockassistant": "ColorOS Lock Assistant",
    "com.coloros.logkit": "ColorOS Log Kit",
    "com.coloros.mcs": "OPPO Push Service",
    "com.coloros.mms": "Messages",
    "com.coloros.musiclink": "ColorOS Music Link",
    "com.coloros.note": "Notes",
    "com.coloros.notificationmanager": "Notification Manager",
    "com.coloros.ocrscanner": "OCR Scanner",
    "com.coloros.ocrservice": "OCR Service",
    "com.coloros.ocs.opencapabilityservice": "Open Capability Service",
    "com.coloros.operationManual": "User Guide (Legacy)",
    "com.coloros.operationmanual": "User Guide",
    "com.coloros.operationtips": "Tips",
    "com.coloros.oppoguardelf": "OPPO Guard Elf",
    "com.coloros.oppomultiapp": "App Cloner",
    "com.coloros.oppopods": "OPPO Pods Service",
    "com.coloros.oshare": "OPPO Share",
    "com.coloros.phonemanager": "Phone Manager",
    "com.coloros.phonenoareainquire": "Caller Location Service",
    "com.coloros.pictorial": "ColorOS Pictorial",
    "com.coloros.providers.downloads.ui": "Downloads UI",
    "com.coloros.recents": "ColorOS Recents",
    "com.coloros.safecenter": "ColorOS Safe Center",
    "com.coloros.safesdkproxy": "ColorOS Safe SDK Proxy",
    "com.coloros.sau": "Software Update",
    "com.coloros.scenemode": "ColorOS Scene Mode",
    "com.coloros.sceneservice": "ColorOS Scene Service",
    "com.coloros.screenshot": "Screenshot",
    "com.coloros.securepay": "Secure Payment",
    "com.coloros.securitycenter": "Security Center",
    "com.coloros.securitykeyboard": "Secure Keyboard",
    "com.coloros.securitypermission": "ColorOS Permission Service",
    "com.coloros.simsettings": "SIM Settings",
    "com.coloros.smartdrive": "Smart Drive",
    "com.coloros.smartsidebar": "Smart Sidebar",
    "com.coloros.soundrecorder": "Recorder",
    "com.coloros.speechassist": "ColorOS Speech Assistant",
    "com.coloros.systemclone": "System Cloner",
    "com.coloros.translate.engine": "ColorOS Translation Engine",
    "com.coloros.video": "Videos",
    "com.coloros.wallet": "Wallet",
    "com.coloros.wallpapers": "Wallpapers",
    "com.coloros.weather.service": "Weather Service",
    "com.coloros.weather2": "Weather",
    "com.coloros.widget.smallweather": "Weather Widget",
    "com.coloros.wifibackuprestore": "Wi-Fi Backup & Restore",
    "com.coloros.wirelesssettings": "Wireless Settings",
    "com.cootek.smartinputv5.language.oem.tamil": "TouchPal Tamil Language Pack",
    "com.daemon.shelper": "SHelper Service",
    "com.debug.loggerui": "Debug Logger UI",
    "com.digitalturbine.android.apps.news": "Digital Turbine News",
    "com.dropbox.android": "Dropbox",
    "com.dti.folderlauncher": "Digital Turbine Folder Launcher",
    "com.dts.freefiremax": "Free Fire MAX",
    "com.dts.freefireth": "Free Fire",
    "com.ea.gp.apexlegendsmobilefps": "Apex Legends Mobile",
    "com.ea.gp.fifamobile": "EA Sports FC Mobile",
    "com.ebay.mobile": "eBay",
    "com.emoji.keyboard.touchpal": "TouchPal Keyboard",
    "com.epicgames.fortnite": "Fortnite",
    "com.evernote": "Evernote",
    "com.facebook.appmanager": "Meta App Manager",
    "com.facebook.katana": "Facebook",
    "com.facebook.services": "Meta Services",
    "com.facebook.system": "Meta App Installer",
    "com.facemoji.lite.transsion": "Emoji Keyboard",
    "com.finaccel.android": "Kredivo (FinAccel)",
    "com.finshell.fin": "FinShell Pay",
    "com.flipkart.android": "Flipkart",
    "com.gojek.app": "Gojek",
    "com.google.ambient.streaming": "Cross-Device Services",
    "com.google.android.accessibility.soundamplifier": "Sound Amplifier",
    "com.google.android.accessibility.switchaccess": "Switch Access",
    "com.google.android.adservices.api": "Ad Privacy",
    "com.google.android.aicore": "AICore",
    "com.google.android.ambientindication": "Ambient Indication",
    "com.google.android.apps.aiicons": "AI Icons",
    "com.google.android.apps.aiwallpapers": "AI Wallpapers",
    "com.google.android.apps.bard": "Google Gemini",
    "com.google.android.apps.books": "Google Play Books",
    "com.google.android.apps.carrier.carrierwifi": "Google Wi-Fi Provisioner",
    "com.google.android.apps.chromecast.app": "Google Home",
    "com.google.android.apps.diagnosticstool": "Diagnostics Tool",
    "com.google.android.apps.docs": "Google Drive",
    "com.google.android.apps.docs.editors.docs": "Google Docs",
    "com.google.android.apps.docs.editors.sheets": "Google Sheets",
    "com.google.android.apps.docs.editors.slides": "Google Slides",
    "com.google.android.apps.earth": "Google Earth",
    "com.google.android.apps.emojiwallpaper": "Emoji Wallpaper",
    "com.google.android.apps.enterprise.dmagent": "Google Apps Device Policy",
    "com.google.android.apps.fitness": "Google Fit",
    "com.google.android.apps.googleassistant": "Google Assistant",
    "com.google.android.apps.healthdata": "Health Connect Data",
    "com.google.android.apps.helprtc": "Google Support Services",
    "com.google.android.apps.inputmethod.hindi": "Google Hindi Input",
    "com.google.android.apps.magazines": "Google News",
    "com.google.android.apps.maps": "Google Maps",
    "com.google.android.apps.messaging": "Google Messages",
    "com.google.android.apps.nbu.files": "Files by Google",
    "com.google.android.apps.nexuslauncher": "Pixel Launcher",
    "com.google.android.apps.photos": "Google Photos",
    "com.google.android.apps.pixel.dcservice": "Device Connectivity Service",
    "com.google.android.apps.pixel.exclusive": "Pixel Exclusive Features",
    "com.google.android.apps.pixel.relationships": "Pixel VIPs",
    "com.google.android.apps.pixel.support": "Pixel Troubleshooting",
    "com.google.android.apps.pixelmigrate": "Data Transfer Tool",
    "com.google.android.apps.playprotect": "Google Play Protect",
    "com.google.android.apps.podcasts": "Google Podcasts",
    "com.google.android.apps.privacy.wildlife": "VPN by Google",
    "com.google.android.apps.recorder": "Recorder",
    "com.google.android.apps.restore": "Android Switch",
    "com.google.android.apps.safetyhub": "Personal Safety",
    "com.google.android.apps.setupwizard.searchselector": "Search Engine Selector",
    "com.google.android.apps.subscriptions.red": "Google One",
    "com.google.android.apps.tachyon": "Google Meet",
    "com.google.android.apps.tips": "Pixel Tips",
    "com.google.android.apps.translate": "Google Translate",
    "com.google.android.apps.turbo": "Device Health Services",
    "com.google.android.apps.verifier": "Google Verifier",
    "com.google.android.apps.walletnfcrel": "Google Wallet",
    "com.google.android.apps.wallpaper": "Wallpaper & Style",
    "com.google.android.apps.wear.companion": "Google Pixel Watch",
    "com.google.android.apps.weather": "Pixel Weather",
    "com.google.android.apps.wellbeing": "Digital Wellbeing",
    "com.google.android.apps.work.clouddpc": "Android Device Policy",
    "com.google.android.apps.work.oobconfig": "Work Device Setup",
    "com.google.android.apps.youtube.music": "YouTube Music",
    "com.google.android.as": "Android System Intelligence",
    "com.google.android.as.oss": "Private Compute Services",
    "com.google.android.calculator": "Calculator",
    "com.google.android.calendar": "Google Calendar",
    "com.google.android.captiveportallogin": "Captive Portal Login",
    "com.google.android.cellbroadcastreceiver": "Cell Broadcast Receiver",
    "com.google.android.configupdater": "Google Config Updater",
    "com.google.android.contactkeys": "Android System Key Verifier",
    "com.google.android.contacts": "Google Contacts",
    "com.google.android.deskclock": "Clock",
    "com.google.android.devicelockcontroller": "Device Lock Controller",
    "com.google.android.dialer": "Phone by Google",
    "com.google.android.ext.services": "Android Services Library",
    "com.google.android.federatedcompute": "Federated Compute",
    "com.google.android.feedback": "Google Feedback",
    "com.google.android.gm": "Gmail",
    "com.google.android.gms": "Google Play services",
    "com.google.android.gms.supervision": "Family Link Supervision",
    "com.google.android.googlequicksearchbox": "Google",
    "com.google.android.gsf": "Google Services Framework",
    "com.google.android.healthconnect.controller": "Health Connect",
    "com.google.android.hotwordenrollment.okgoogle": "OK Google Hotword Enrollment",
    "com.google.android.ims": "Carrier Services",
    "com.google.android.inputmethod.latin": "Gboard",
    "com.google.android.keep": "Google Keep",
    "com.google.android.marvin.talkback": "TalkBack",
    "com.google.android.modulemetadata": "Module Metadata",
    "com.google.android.networkstack": "Network Stack",
    "com.google.android.odad": "Google Play Protect Service",
    "com.google.android.ondevicepersonalization.services": "On-Device Personalization Services",
    "com.google.android.onetimeinitializer": "One Time Init",
    "com.google.android.overlay.modules.permissioncontroller.forframework": "Permission Controller Overlay",
    "com.google.android.packageinstaller": "Package Installer",
    "com.google.android.partnersetup": "Google Partner Setup",
    "com.google.android.permissioncontroller": "Permission Controller",
    "com.google.android.pixel.setupwizard": "Pixel Setup",
    "com.google.android.play.games": "Google Play Games",
    "com.google.android.printservice.recommendation": "Print Service Recommendation",
    "com.google.android.projection.gearhead": "Android Auto",
    "com.google.android.safetycore": "Android System SafetyCore",
    "com.google.android.setupwizard": "Android Setup",
    "com.google.android.tts": "Speech Recognition & Synthesis",
    "com.google.android.uvexposurereporter": "UV Exposure Reporter",
    "com.google.android.verifier": "Android Developer Verifier",
    "com.google.android.verifier.overlay": "Android Developer Verifier Overlay",
    "com.google.android.videos": "Google TV",
    "com.google.android.wallpaper.effects": "Cinematic Wallpaper",
    "com.google.android.webview": "Android System WebView",
    "com.google.android.youtube": "YouTube",
    "com.google.ar.core": "Google Play Services for AR",
    "com.google.ar.lens": "Google Lens",
    "com.google.assistant.hubui": "Google Assistant Hub UI",
    "com.google.audio.hearing.visualization.accessibility.scribe": "Live Transcribe",
    "com.google.pixel.livewallpaper": "Pixel Live Wallpaper",
    "com.grabtaxi.passenger": "Grab",
    "com.heytap.accessory": "OPPO Accessories",
    "com.heytap.browser": "OPPO Browser",
    "com.heytap.cloud": "HeyTap Cloud",
    "com.heytap.colorfulengine": "OPPO Colorful Engine",
    "com.heytap.datamining": "HeyTap Data Mining Service",
    "com.heytap.habit.analysis": "HeyTap Habit Analysis Service",
    "com.heytap.health": "OHealth",
    "com.heytap.health.international": "OPPO Health (International)",
    "com.heytap.market": "App Market",
    "com.heytap.mcs": "HeyTap Push Service",
    "com.heytap.music": "OPPO Music",
    "com.heytap.mydevices": "My Devices",
    "com.heytap.openid": "HeyTap OpenID Service",
    "com.heytap.opluscarlink": "OPPO CarLink",
    "com.heytap.pictorial": "OPPO Pictorial",
    "com.heytap.quickgame": "OPPO Quick Games",
    "com.heytap.quicksearchbox": "OPPO Global Search",
    "com.heytap.smarthome": "HeyTap Smart Home",
    "com.heytap.speechassist": "OPPO Speech Assist",
    "com.heytap.speechservice": "OPPO Speech Service",
    "com.heytap.themestore": "OPPO Theme Store",
    "com.heytap.usercenter": "My OPPO",
    "com.heytap.usercenter.overlay": "My OPPO Overlay",
    "com.heytap.weather": "OPPO Weather",
    "com.heytap.yoli": "OPPO Yoli",
    "com.homecredit.myhomecredit": "My Home Credit",
    "com.hotstar.android": "Disney+ Hotstar",
    "com.HoYoverse.hkrpgoversea": "Honkai: Star Rail",
    "com.indodana.app": "Indodana",
    "com.infinix.adservice": "Infinix Ad Service",
    "com.infinix.analytics": "Infinix Analytics Service",
    "com.infinix.calendar": "Infinix Calendar",
    "com.infinix.gallery": "Infinix Gallery",
    "com.infinix.launcher": "XOS Launcher",
    "com.infinix.music": "Infinix Music",
    "com.infinix.notes": "Infinix Notes",
    "com.infinix.recommend": "Infinix Recommend Service",
    "com.infinix.store": "Palm Store",
    "com.infinix.themestore": "Infinix Theme Store",
    "com.infinix.weather": "Infinix Weather",
    "com.infinix.xclub": "XClub",
    "com.instagram.android": "Instagram",
    "com.iqoo.adservice": "iQOO Ad Service",
    "com.iqoo.engineermode": "iQOO Engineer Mode",
    "com.iqoo.website": "iQOO Website",
    "com.itel.analytics": "itel Analytics Service",
    "com.itel.calendar": "itel Calendar",
    "com.itel.gallery": "itel Gallery",
    "com.itel.launcher": "itel Launcher",
    "com.itel.music": "itel Music",
    "com.itel.notes": "itel Notes",
    "com.itel.smartpanel": "itel Smart Panel",
    "com.itel.store": "itel Palm Store",
    "com.itel.weather": "itel Weather",
    "com.jio.join": "JioJoin",
    "com.jio.myjio": "MyJio",
    "com.king.candycrushsaga": "Candy Crush Saga",
    "com.king.candycrushsodasaga": "Candy Crush Soda Saga",
    "com.kredivo.android": "Kredivo",
    "com.kurogame.wutheringwaves.global": "Wuthering Waves",
    "com.lazada.android": "Lazada",
    "com.levelinfinite.sgameGlobal": "Honor of Kings",
    "com.linkedin.android": "LinkedIn",
    "com.mcafee.vsm_android_dcm": "McAfee Mobile Security",
    "com.mediatek.ims": "MediaTek IMS Service",
    "com.mediatek.omacp": "MediaTek OMA CP Service",
    "com.mi.android.globalFileexplorer": "Mi File Manager",
    "com.mi.globalbrowser": "Mi Browser",
    "com.mi.health": "Mi Fitness",
    "com.microsoft.amp.apps.bingnews": "Microsoft News",
    "com.microsoft.appmanager": "Link to Windows",
    "com.microsoft.authenticator": "Microsoft Authenticator",
    "com.microsoft.bing": "Microsoft Bing",
    "com.microsoft.clipchamp": "Microsoft Clipchamp",
    "com.microsoft.copilot": "Microsoft Copilot",
    "com.microsoft.designer": "Microsoft Designer",
    "com.microsoft.deviceintegrationservice": "Microsoft Device Integration Service",
    "com.microsoft.emmx": "Microsoft Edge",
    "com.microsoft.launcher": "Microsoft Launcher",
    "com.microsoft.launcher.wallpaper": "Microsoft Launcher Wallpaper",
    "com.microsoft.loop": "Microsoft Loop",
    "com.microsoft.microsoftsolitairecollection": "Microsoft Solitaire Collection",
    "com.microsoft.office.excel": "Microsoft Excel",
    "com.microsoft.office.lync15": "Skype for Business",
    "com.microsoft.office.officehub": "Microsoft 365 (Office)",
    "com.microsoft.office.officehubrow": "Microsoft 365 (Office, Global)",
    "com.microsoft.office.onenote": "Microsoft OneNote",
    "com.microsoft.office.outlook": "Microsoft Outlook",
    "com.microsoft.office.powerpoint": "Microsoft PowerPoint",
    "com.microsoft.office.word": "Microsoft Word",
    "com.microsoft.planner": "Microsoft Planner",
    "com.microsoft.scmx": "Microsoft SCMX Service",
    "com.microsoft.skydrive": "Microsoft OneDrive",
    "com.microsoft.start": "Microsoft Start",
    "com.microsoft.teams": "Microsoft Teams",
    "com.microsoft.todos": "Microsoft To Do",
    "com.microsoft.translator": "Microsoft Translator",
    "com.microsoft.windowsintune.companyportal": "Microsoft Intune Company Portal",
    "com.microsoft.xboxone.smartglass": "Xbox",
    "com.miHoYo.GenshinImpact": "Genshin Impact",
    "com.mipay.wallet.in": "Mi Pay",
    "com.miui.analytics": "MIUI Analytics Service",
    "com.miui.android.fashiongallery": "Fashion Gallery",
    "com.miui.aod": "Always-on Display",
    "com.miui.backup": "MIUI Backup",
    "com.miui.bugreport": "MIUI Bug Report",
    "com.miui.calculator": "Mi Calculator",
    "com.miui.carlink": "Xiaomi CarWith",
    "com.miui.cleanmaster": "MIUI Cleaner",
    "com.miui.cloudbackup": "Mi Cloud Backup Service",
    "com.miui.cloudservice": "Mi Cloud",
    "com.miui.compass": "Mi Compass",
    "com.miui.daemon": "MIUI Daemon Service",
    "com.miui.fmradio": "Mi FM Radio",
    "com.miui.gallery": "Gallery",
    "com.miui.home": "System Launcher",
    "com.miui.hybrid": "Quick Apps",
    "com.miui.hybrid.accessory": "Quick Apps Accessory Service",
    "com.miui.micloudsync": "Mi Cloud Sync Service",
    "com.miui.miservice": "Services & Feedback",
    "com.miui.mishare.connectivity": "Mi Share",
    "com.miui.msa.global": "MSA (System Ads)",
    "com.miui.notes": "Mi Notes",
    "com.miui.packageinstaller": "MIUI Package Installer",
    "com.miui.player": "Mi Music",
    "com.miui.powerkeeper": "MIUI Power Keeper",
    "com.miui.screenrecorder": "Mi Screen Recorder",
    "com.miui.screenshot": "MIUI Screenshot",
    "com.miui.securityadd": "MIUI Security Add-on",
    "com.miui.securitycenter": "Xiaomi Security",
    "com.miui.systemAdSolution": "MIUI System Ad Solution",
    "com.miui.thememanager": "Xiaomi Themes",
    "com.miui.touchassistant": "Quick Ball",
    "com.miui.videoplayer": "Mi Video",
    "com.miui.voicetrigger": "MIUI Voice Trigger",
    "com.miui.wallpaper": "MIUI Wallpaper",
    "com.miui.weather2": "Mi Weather",
    "com.miui.wmsvc": "MIUI WM Service",
    "com.miui.yellowpage": "Yellow Pages",
    "com.miui.youtube": "MIUI YouTube Shortcut",
    "com.mobile.legends": "Mobile Legends: Bang Bang",
    "com.mobilelegends.hwag": "Mobile Legends: Bang Bang (Huawei)",
    "com.mobiletools.systemhelper": "SystemHelper",
    "com.myntra.android": "Myntra",
    "com.nearme.atlas": "OPPO Atlas Service (Legacy)",
    "com.nearme.browser": "OPPO Browser",
    "com.nearme.cloud": "OPPO Cloud",
    "com.nearme.deamon": "OPPO Daemon Service",
    "com.nearme.gamecenter": "OPPO Game Center",
    "com.nearme.instant.platform": "OPPO Instant Apps",
    "com.nearme.market": "OPPO App Market",
    "com.nearme.mcs": "OPPO Push Service (Legacy)",
    "com.nearme.music": "OPPO Music",
    "com.nearme.pictorial": "Lock Screen Magazine",
    "com.nearme.romupdate": "OPPO Software Update",
    "com.nearme.statistics.rom": "OPPO Statistics Service",
    "com.nearme.themestore": "OPPO Theme Store",
    "com.nearme.usercenter": "OPPO User Center",
    "com.nearme.weather": "OPPO Weather",
    "com.netease.arena": "NetEase Arena",
    "com.netease.newspike": "Blood Strike",
    "com.netflix.mediaclient": "Netflix",
    "com.netflix.partner.activation": "Netflix Partner Activation",
    "com.nexon.bluearchive": "Blue Archive",
    "com.nubia.adservice": "nubia Ad Service",
    "com.nubia.analytics": "nubia Analytics",
    "com.nubia.camera": "nubia Camera",
    "com.nubia.contacts": "nubia Contacts",
    "com.nubia.dialer": "nubia Phone",
    "com.nubia.email": "nubia Email",
    "com.nubia.gallery": "nubia Gallery",
    "com.nubia.gamecenter": "nubia Game Center",
    "com.nubia.gamespace": "nubia Game Space",
    "com.nubia.launcher": "nubia Launcher",
    "com.nubia.logkit": "nubia LogKit",
    "com.nubia.music": "nubia Music",
    "com.nubia.notes": "nubia Notes",
    "com.nubia.otaupdate": "nubia System Update",
    "com.nubia.sms": "nubia Messages",
    "com.nubia.store": "nubia Store",
    "com.nubia.theme": "nubia Themes",
    "com.nubia.wallpaper": "nubia Wallpaper",
    "com.nubia.weather": "nubia Weather",
    "com.oem.oemlogkit": "OEM LogKit",
    "com.oneplus.brickmode": "Zen Mode",
    "com.oneplus.calculator": "OnePlus Calculator",
    "com.oneplus.deskclock": "OnePlus Clock",
    "com.oneplus.diagnostics": "OnePlus Diagnostics",
    "com.oneplus.dialer": "OnePlus Phone",
    "com.oneplus.filemanager": "OnePlus My Files",
    "com.oneplus.gallery": "OnePlus Gallery",
    "com.oneplus.gamespace": "OnePlus Game Space",
    "com.oneplus.health.international": "OnePlus Health",
    "com.oneplus.launcher": "OnePlus Launcher",
    "com.oneplus.logkit": "OnePlus LogKit",
    "com.oneplus.mall": "OnePlus Store",
    "com.oneplus.membership": "OnePlus Membership",
    "com.oneplus.mms": "OnePlus Messages",
    "com.oneplus.note": "OnePlus Notes",
    "com.oneplus.opbugreportlite": "OnePlus Bug Report Lite",
    "com.oneplus.soundrecorder": "OnePlus Recorder",
    "com.oneplus.weather": "OnePlus Weather",
    "com.opera.browser": "Opera Browser",
    "com.opera.mini.native": "Opera Mini",
    "com.oplus.ai.service": "OPPO AI Service",
    "com.oplus.aicall": "AI Call Assistant",
    "com.oplus.aimemory": "Mind Space",
    "com.oplus.aiunit": "OPPO AI Unit Service",
    "com.oplus.aiwidgets": "AI Widgets",
    "com.oplus.aiwriter": "AI Writer",
    "com.oplus.aod": "Always-On Display",
    "com.oplus.appdetail": "OPPO App Details Service",
    "com.oplus.apprecover": "OPPO App Recovery",
    "com.oplus.athena": "OPPO Athena Service",
    "com.oplus.atlas": "OPPO Atlas Service",
    "com.oplus.audio.effectcenter": "OPPO Audio Effects",
    "com.oplus.cardigitalkey": "Car Digital Key",
    "com.oplus.colorx": "OPPO ColorX Service",
    "com.oplus.cosa": "APP Enhancement Services",
    "com.oplus.crashbox": "OPPO CrashBox Service",
    "com.oplus.customize.coreapp": "OPPO Customize Core App",
    "com.oplus.deepthinker": "OPPO DeepThinker Service",
    "com.oplus.dmp": "OPPO DMP Service",
    "com.oplus.eid": "OPPO eID Service",
    "com.oplus.encryption": "OPPO Encryption Service",
    "com.oplus.games": "OPPO Games",
    "com.oplus.healthservice": "OPPO Health Service",
    "com.oplus.lfeh": "OPPO LFEH Service",
    "com.oplus.linker": "OPPO Linker Service",
    "com.oplus.location": "OPPO Location Service",
    "com.oplus.locationproxy": "OPPO Location Proxy",
    "com.oplus.logkit": "OPPO LogKit",
    "com.oplus.mediaturbo": "Media Turbo",
    "com.oplus.metis": "Smart Decision-Making Service",
    "com.oplus.multiapp": "App Cloner",
    "com.oplus.note": "OPPO Notes",
    "com.oplus.obrain": "OPPO OBrain Service",
    "com.oplus.ocar": "Car Connect",
    "com.oplus.ocloud": "HeyTap Cloud",
    "com.oplus.ocrscanner": "OCR Scanner",
    "com.oplus.omoji": "Omoji",
    "com.oplus.omojis": "Omojis",
    "com.oplus.onet": "OPPO ONet Service",
    "com.oplus.onetrace": "OPlus OneTrace Service",
    "com.oplus.openid": "OPlus OpenID Service",
    "com.oplus.ovoicemanager.wakeup": "OPPO Voice Wakeup",
    "com.oplus.pay": "OPPO Pay",
    "com.oplus.postmanservice": "OPPO Postman Service",
    "com.oplus.postspay": "OPPO POS Pay Service",
    "com.oplus.powermonitor": "OPPO Power Monitor",
    "com.oplus.qualityprotect": "OPPO Quality Protect Service",
    "com.oplus.quicksearchbox": "Global Search",
    "com.oplus.sau": "System Upgrade Services",
    "com.oplus.sauhelper": "System Upgrade Helper",
    "com.oplus.screenrecorder": "Screen Recorder",
    "com.oplus.securitykeyboard": "Security Keyboard",
    "com.oplus.securitypermission": "OPPO Permission Manager",
    "com.oplus.sos": "Emergency SOS",
    "com.oplus.statistics.rom": "OPPO ROM Statistics Service",
    "com.oplus.stdsp": "OPPO ST DSP Service",
    "com.oplus.themestore": "OPPO Theme Store",
    "com.oplus.vip": "OPPO VIP Service",
    "com.oplus.weather": "OPPO Weather",
    "com.oplus.wifibackuprestore": "Wi-Fi Backup Restore",
    "com.opos.ads": "OPPO Ads Service",
    "com.opos.cs": "OPPO Customer Service",
    "com.oppo.aod": "Always-On Display",
    "com.oppo.atlas": "OPPO Atlas Service",
    "com.oppo.bttestmode": "Bluetooth Test Mode",
    "com.oppo.camera": "Camera",
    "com.oppo.contacts": "Contacts",
    "com.oppo.criticallog": "OPPO Critical Log Service",
    "com.oppo.ctautoregist": "OPPO Auto Registration Service",
    "com.oppo.decrypt": "OPPO Decrypt Service",
    "com.oppo.dialer": "Phone",
    "com.oppo.engineermode.network": "Engineer Mode Network",
    "com.oppo.fingerprints.fingerprintsensortest": "Fingerprint Sensor Test",
    "com.oppo.gmail.overlay": "OPPO Gmail Overlay",
    "com.oppo.inputmethod": "OPPO Input Method",
    "com.oppo.launcher": "System Launcher",
    "com.oppo.locationpicker": "Location Picker",
    "com.oppo.logkit": "OPPO LogKit",
    "com.oppo.market": "App Market",
    "com.oppo.mimosiso": "OPPO MIMO SISO Service",
    "com.oppo.mms": "Messages",
    "com.oppo.multimedia.dolby": "Dolby Audio Service",
    "com.oppo.music": "Music",
    "com.oppo.nw": "OPPO Network Service",
    "com.oppo.operationManual": "User Guide",
    "com.oppo.oppopowermonitor": "OPPO Power Monitor (Legacy)",
    "com.oppo.ota": "Software Update",
    "com.oppo.ovoicemanager": "OPPO Voice Assistant",
    "com.oppo.partnerbrowsercustomizations": "Partner Browser Customizations",
    "com.oppo.postmanservice": "OPPO Postman Service (Legacy)",
    "com.oppo.qualityprotect": "OPPO Quality Protect (Legacy)",
    "com.oppo.quicksearchbox": "Global Search (Legacy)",
    "com.oppo.resmonitor": "OPPO Resource Monitor",
    "com.oppo.rftoolkit": "OPPO RF Toolkit",
    "com.oppo.roaming": "OPPO Roaming",
    "com.oppo.safe": "Private Safe",
    "com.oppo.ScoreAppMonitor": "Score App Monitor",
    "com.oppo.smartvolume": "Smart Volume",
    "com.oppo.sos": "Emergency SOS (Legacy)",
    "com.oppo.startlogkit": "OPPO LogKit Startup Service",
    "com.oppo.tzupdate": "Time Zone Update",
    "com.oppo.usageDump": "OPPO Usage Dump Service",
    "com.oppo.usercenter": "OPPO User Center",
    "com.oppoex.afterservice": "OPPO After-Sales Service",
    "com.payjoy.access": "PayJoy Access",
    "com.payjoy.lock": "PayJoy Lock",
    "com.pinterest": "Pinterest",
    "com.proximabeta.mf.uamo": "Arena Breakout: Realistic FPS",
    "com.qualcomm.qti.telephonyservice": "Qualcomm Telephony Service",
    "com.realme.launcher": "realme Launcher",
    "com.realme.link": "realme Link",
    "com.realme.movieshot": "realme Movie Shot",
    "com.realme.securitycheck": "realme Security Check",
    "com.realme.wellbeing": "Digital Wellbeing",
    "com.realmecomm.app": "realme Community",
    "com.realmepay.payments": "realme PaySa",
    "com.realmestore.app": "realme Store",
    "com.redmagic.analytics": "REDMAGIC Analytics Service",
    "com.redmagic.gamecenter": "REDMAGIC Game Center",
    "com.redmagic.gamespace": "REDMAGIC Game Space",
    "com.redmagic.store": "REDMAGIC Store",
    "com.redteamobile.roaming": "Redtea Roaming",
    "com.redteamobile.roaming.deamon": "Redtea Roaming Daemon",
    "com.riotgames.league.wildrift": "League of Legends: Wild Rift",
    "com.roblox.client": "Roblox",
    "com.rongcard.eidapi": "RongCard eID API Service",
    "com.s.antivirus": "AVG Protection",
    "com.samsung.android.allshare.service.fileshare": "Samsung File Sharing Service",
    "com.samsung.android.allshare.service.mediashare": "Samsung Media Sharing Service",
    "com.samsung.android.app.aodservice": "Always On Display",
    "com.samsung.android.app.appsedge": "Apps Edge",
    "com.samsung.android.app.clipboardedge": "Clipboard Edge",
    "com.samsung.android.app.cocktailbarservice": "Samsung Edge Panel Service",
    "com.samsung.android.app.dressroom": "Samsung Dress Room",
    "com.samsung.android.app.find": "Samsung Find",
    "com.samsung.android.app.galaxyfinder": "Finder",
    "com.samsung.android.app.ledbackcover": "LED Back Cover",
    "com.samsung.android.app.ledcoverdream": "LED Cover Screensaver",
    "com.samsung.android.app.memo": "Memo",
    "com.samsung.android.app.notes": "Samsung Notes",
    "com.samsung.android.app.omcagent": "Samsung OMC Agent",
    "com.samsung.android.app.parentalcare": "Samsung Parental Controls",
    "com.samsung.android.app.reminder": "Reminder",
    "com.samsung.android.app.routines": "Modes and Routines",
    "com.samsung.android.app.settings.bixby": "Bixby Settings",
    "com.samsung.android.app.social": "Samsung Social Service",
    "com.samsung.android.app.spage": "Samsung Free",
    "com.samsung.android.app.taskedge": "Tasks Edge",
    "com.samsung.android.app.tips": "Tips",
    "com.samsung.android.app.watchmanager": "Galaxy Wearable",
    "com.samsung.android.app.watchmanagerstub": "Galaxy Wearable Stub",
    "com.samsung.android.aremoji": "AR Emoji",
    "com.samsung.android.aremojieditor": "AR Emoji Editor",
    "com.samsung.android.arzone": "AR Zone",
    "com.samsung.android.authfw": "Samsung Authentication Framework",
    "com.samsung.android.bbc.bbcagent": "Samsung BBC Agent",
    "com.samsung.android.beaconmanager": "Beacon Manager",
    "com.samsung.android.biometrics.app.setting": "Biometrics Settings",
    "com.samsung.android.bixby.agent": "Bixby Voice",
    "com.samsung.android.bixby.wakeup": "Bixby Wakeup",
    "com.samsung.android.bixbyvision.framework": "Bixby Vision Framework",
    "com.samsung.android.calendar": "Samsung Calendar",
    "com.samsung.android.cockatoo": "Samsung Recommendation Engine",
    "com.samsung.android.da.daagent": "Dual Messenger",
    "com.samsung.android.developerverifier": "Samsung Developer Verifier (Legacy)",
    "com.samsung.android.diagmonagent": "Samsung DiagMon Agent",
    "com.samsung.android.dqa": "Samsung DQA Agent",
    "com.samsung.android.fast": "Secure Wi-Fi",
    "com.samsung.android.finance": "Samsung Finance",
    "com.samsung.android.fmm": "Find My Mobile",
    "com.samsung.android.galaxycontinuity": "Samsung Flow",
    "com.samsung.android.game.gamehome": "Game Launcher",
    "com.samsung.android.game.gametools": "Game Tools",
    "com.samsung.android.hmt.vrshell": "Gear VR Shell",
    "com.samsung.android.hmt.vrsvc": "Gear VR Service",
    "com.samsung.android.incallui": "Samsung In-Call UI",
    "com.samsung.android.kgclient": "Knox Guard Client",
    "com.samsung.android.kidsinstaller": "Samsung Kids Installer",
    "com.samsung.android.knox.analytics.uploader": "Knox Analytics Uploader",
    "com.samsung.android.knox.attestation": "Knox Attestation",
    "com.samsung.android.knox.containeragent": "Knox Container Agent",
    "com.samsung.android.knoxguard": "Knox Guard",
    "com.samsung.android.lool": "Device Care",
    "com.samsung.android.mateagent": "Samsung Galaxy Friends",
    "com.samsung.android.mdx": "Link to Windows Service",
    "com.samsung.android.mdx.quickboard": "Media and Devices",
    "com.samsung.android.messaging": "Samsung Messages",
    "com.samsung.android.mirroring": "Samsung Mirroring Service",
    "com.samsung.android.networkdiagnostic": "Samsung Network Diagnostics",
    "com.samsung.android.oneconnect": "SmartThings",
    "com.samsung.android.samsungaccount": "Samsung Account",
    "com.samsung.android.samsungfinanceplus": "Samsung Finance+",
    "com.samsung.android.samsungpass": "Samsung Pass",
    "com.samsung.android.samsungpassautofill": "Samsung Pass Autofill",
    "com.samsung.android.scloud": "Samsung Cloud",
    "com.samsung.android.securitylogagent": "Security Log Agent",
    "com.samsung.android.service.livedrawing": "Live Drawing Service",
    "com.samsung.android.service.peoplestripe": "Samsung People Stripe Service",
    "com.samsung.android.sidesync": "SideSync",
    "com.samsung.android.slinkcloud": "Samsung Cloud Gateway",
    "com.samsung.android.sm.devicesecurity": "Device Security (Auto Blocker)",
    "com.samsung.android.smartface": "Samsung Smart Face Service",
    "com.samsung.android.smartmirroring": "Smart View",
    "com.samsung.android.spay": "Samsung Pay",
    "com.samsung.android.spayfw": "Samsung Pay Framework",
    "com.samsung.android.sticker": "Samsung Sticker Service",
    "com.samsung.android.svcagent": "Samsung SVC Agent",
    "com.samsung.android.themecenter": "Galaxy Themes",
    "com.samsung.android.tvplus": "Samsung TV Plus",
    "com.samsung.android.verifier": "Samsung Developer Verifier",
    "com.samsung.android.visionintelligence": "Bixby Vision",
    "com.samsung.android.voc": "Samsung Members",
    "com.samsung.android.voicewakeup": "Samsung Voice Wake-Up",
    "com.samsung.android.weather": "Samsung Weather",
    "com.samsung.android.wifi.guider": "Wi-Fi Tips",
    "com.samsung.sami": "Samsung SAMI Service",
    "com.samsung.sree": "Samsung SREE Service",
    "com.sec.android.app.billing": "Samsung Billing",
    "com.sec.android.app.chromecustomizations": "Samsung Chrome Customizations",
    "com.sec.android.app.clockpackage": "Samsung Clock",
    "com.sec.android.app.launcher": "One UI Home",
    "com.sec.android.app.myfiles": "My Files",
    "com.sec.android.app.parser": "DRParser Mode",
    "com.sec.android.app.samsungapps": "Galaxy Store",
    "com.sec.android.app.samsungapps.una2": "Galaxy Store UNA2 Service",
    "com.sec.android.app.sbrowser": "Samsung Internet",
    "com.sec.android.app.servicemodeapp": "Samsung Service Mode",
    "com.sec.android.app.shealth": "Samsung Health",
    "com.sec.android.app.withtv": "Samsung withTV",
    "com.sec.android.desktopmode.uiservice": "Samsung DeX",
    "com.sec.android.diagmonagent": "DiagMon Agent",
    "com.sec.android.easyMover": "Smart Switch",
    "com.sec.android.gallery3d": "Gallery",
    "com.sec.android.inputmethod": "Samsung Keyboard",
    "com.sec.android.mimage.avatarstickers": "AR Emoji Stickers",
    "com.sec.android.service.health": "Samsung Health Service",
    "com.sec.enterprise.knox.cloudmdm.smdms": "Knox Enrollment Service",
    "com.sec.spp.push": "Samsung Push Service",
    "com.shopee.id": "Shopee",
    "com.skype.raider": "Skype",
    "com.snapchat.android": "Snapchat",
    "com.spotify.music": "Spotify",
    "com.ss.android.ugc.trill": "TikTok",
    "com.supercell.brawlstars": "Brawl Stars",
    "com.supercell.clashofclans": "Clash of Clans",
    "com.supercell.clashroyale": "Clash Royale",
    "com.tecno.analytics": "TECNO Analytics",
    "com.tecno.calendar": "TECNO Calendar",
    "com.tecno.gallery": "TECNO Gallery",
    "com.tecno.launcher": "HiOS Launcher",
    "com.tecno.music": "TECNO Music",
    "com.tecno.notes": "TECNO Notes",
    "com.tecno.store": "TECNO Store",
    "com.tecno.themestore": "TECNO Theme Store",
    "com.tecno.weather": "TECNO Weather",
    "com.ted.number": "Identification of Unknown Numbers",
    "com.tencent.ig": "PUBG Mobile",
    "com.tencent.iglite": "PUBG Mobile Lite",
    "com.tencent.soter.soterserver": "Tencent Soter Service",
    "com.tencent.tmgp.sgame": "Honor of Kings",
    "com.termux": "Termux",
    "com.tokopedia.tkpd": "Tokopedia",
    "com.touchtype.swiftkey": "Microsoft SwiftKey Keyboard",
    "com.transsion.ads": "Transsion Ad Service",
    "com.transsion.ahagames": "AHA Games",
    "com.transsion.aicore": "Transsion AI Core",
    "com.transsion.aiservice": "Transsion AI Service",
    "com.transsion.aivoiceassistant": "Ella AI Assistant",
    "com.transsion.aiwallpaper": "Transsion AI Wallpaper",
    "com.transsion.analytics": "Transsion Analytics",
    "com.transsion.aod": "Transsion Always On Display",
    "com.transsion.appupdate": "Transsion App Update",
    "com.transsion.avatar": "Transsion AI Avatar",
    "com.transsion.backuprestore": "Transsion Backup & Restore",
    "com.transsion.beezedit": "BeezEdit",
    "com.transsion.browser": "Transsion Browser",
    "com.transsion.bugreport": "Transsion Bug Report",
    "com.transsion.calculator": "Transsion Calculator",
    "com.transsion.calendar": "Transsion Calendar",
    "com.transsion.camera": "Transsion Camera",
    "com.transsion.carlcare": "Carlcare",
    "com.transsion.childmode": "Transsion Kids Mode",
    "com.transsion.clock": "Transsion Clock",
    "com.transsion.contacts": "Contacts",
    "com.transsion.dialer": "Phone",
    "com.transsion.dtsaudio": "DTS Audio",
    "com.transsion.dualapp": "Dual App",
    "com.transsion.email": "Email",
    "com.transsion.filemanager": "File Manager",
    "com.transsion.filemanagerx": "Transsion File Manager X",
    "com.transsion.gallery": "Gallery",
    "com.transsion.gamespace": "Game Space",
    "com.transsion.global": "Transsion Global Service",
    "com.transsion.health": "Health",
    "com.transsion.hilauncher": "Hi Launcher",
    "com.transsion.infinix.xclub": "XClub",
    "com.transsion.kbmanager": "Keyboard Manager",
    "com.transsion.launcher": "Transsion Launcher",
    "com.transsion.lockscreenmagazine": "Magazine Lock Screen",
    "com.transsion.logkit": "Transsion LogKit",
    "com.transsion.magazine": "Transsion Magazine",
    "com.transsion.music": "Music",
    "com.transsion.notes": "Notes",
    "com.transsion.otaupdate": "System Update",
    "com.transsion.palmstore": "Palm Store",
    "com.transsion.phoneassistant": "Phone Assistant",
    "com.transsion.phonemanager": "Phone Master Services",
    "com.transsion.phonemaster": "Phone Master",
    "com.transsion.phonestore": "Phone Store",
    "com.transsion.pushservice": "Transsion Push Service",
    "com.transsion.recommend": "Transsion Recommendation Service",
    "com.transsion.screenrecorder": "Screen Recorder",
    "com.transsion.smartpanel": "Smart Panel",
    "com.transsion.sms": "Messages",
    "com.transsion.store": "Transsion Store",
    "com.transsion.themestore": "Theme Store",
    "com.transsion.video": "Video",
    "com.transsion.weather": "Weather",
    "com.transsion.XOSLauncher": "XOS Launcher",
    "com.traveloka.android": "Traveloka",
    "com.twitter.android": "X (Twitter)",
    "com.UCMobile.intl": "UC Browser",
    "com.vivo.abe": "vivo Smart Engine",
    "com.vivo.adservice": "vivo Ad Service",
    "com.vivo.aiengine": "vivo AI Engine",
    "com.vivo.aiservice": "vivo AI Service",
    "com.vivo.analytics": "vivo Analytics",
    "com.vivo.appfilter": "vivo App Filter",
    "com.vivo.appstore": "V-Appstore",
    "com.vivo.assistant": "Jovi (vivo Assistant)",
    "com.vivo.browser": "Browser",
    "com.vivo.calendar": "Calendar",
    "com.vivo.camera": "Camera",
    "com.vivo.compass": "Compass",
    "com.vivo.contacts": "Contacts",
    "com.vivo.daemon": "vivo Daemon Service",
    "com.vivo.demovideo": "Demo Video",
    "com.vivo.dialer": "Phone",
    "com.vivo.doubletimezoneclock": "Dual Time Zone Clock",
    "com.vivo.easyshare": "EasyShare",
    "com.vivo.email": "Email",
    "com.vivo.favorite": "Favorites",
    "com.vivo.feedback": "Feedback",
    "com.vivo.filemanager": "File Manager",
    "com.vivo.gallery": "Albums",
    "com.vivo.game": "Game Space",
    "com.vivo.gamecube": "Ultra Game Mode",
    "com.vivo.gamewatch": "GameWatch",
    "com.vivo.globalsearch": "Global Search",
    "com.vivo.hiboard": "vivo HiBoard",
    "com.vivo.hybrid": "vivo Quick App",
    "com.vivo.imanager": "iManager",
    "com.vivo.launcher": "vivo Launcher",
    "com.vivo.livewallpaper.plant": "Plant Live Wallpaper",
    "com.vivo.magazine": "vivo Magazine",
    "com.vivo.music": "Music",
    "com.vivo.notes": "Notes",
    "com.vivo.pem": "Power Guardian",
    "com.vivo.pushservice": "vivo Push Service",
    "com.vivo.share": "vivo Share",
    "com.vivo.smartlife": "Smart Life",
    "com.vivo.sms": "Messages",
    "com.vivo.Tips": "Tips",
    "com.vivo.video": "Videos",
    "com.vivo.vivokaraoke": "Mobile KTV",
    "com.vivo.weather": "Weather",
    "com.vivo.wifi.analyzer": "Wi-Fi Analyzer",
    "com.vlife.vivo.wallpaper": "vivo Wallpaper",
    "com.wapi.wapicertmanager": "WAPI Certificate Manager",
    "com.wish.wish": "Wish",
    "com.xiaomi.ab": "Xiaomi A/B Test Service",
    "com.xiaomi.account": "Xiaomi Account",
    "com.xiaomi.analytics": "Xiaomi Analytics",
    "com.xiaomi.discover": "System Apps Updater",
    "com.xiaomi.finddevice": "Find Device",
    "com.xiaomi.gamecenter.sdk.service": "Game Center SDK Service",
    "com.xiaomi.glgm": "Game Center",
    "com.xiaomi.joyose": "Xiaomi Joyose Service",
    "com.xiaomi.midrop": "ShareMe",
    "com.xiaomi.milinkservice": "Mi Link Service",
    "com.xiaomi.mipicks": "GetApps",
    "com.xiaomi.mirecycle": "Mi Recycle",
    "com.xiaomi.nextpay": "Xiaomi NextPay Service",
    "com.xiaomi.payment": "Mi Pay",
    "com.xiaomi.scanner": "Mi Scanner",
    "com.xiaomi.simactivate.service": "SIM Activation Service",
    "com.xiaomi.ugd": "GPU Driver Updater",
    "com.xiaomi.xmsf": "Xiaomi Service Framework",
    "com.YoStarEN.Arknights": "Arknights",
    "com.yozo.vivo.office": "vivo Office",
    "com.zhiliaoapp.musically": "TikTok",
    "com.zte.analytics": "ZTE Analytics",
    "com.zte.camera": "Camera",
    "com.zte.contacts": "Contacts",
    "com.zte.dialer": "Phone",
    "com.zte.launcher": "ZTE Launcher",
    "com.zte.mms": "Messages",
    "id.homecredit.myhomecredit": "Home Credit",
    "in.amazon.mShop.android.shopping": "Amazon",
    "in.startv.hotstar": "JioHotstar",
    "jp.konami.pesam": "eFootball",
    "moe.shizuku.privileged.api": "Shizuku",
    "net.oneplus.launcher": "OnePlus Launcher",
    "net.oneplus.weather": "OnePlus Weather",
    "com.evenwell.autoregistration": "Nokia Auto Registration",
    "com.evenwell.batteryprotect": "Nokia Battery Protect",
    "com.evenwell.powersaving.g3": "Nokia Power Saver",
    "com.evenwell.emm": "Nokia Power Saver (Go)",
    "com.evenwell.PowerMonitor": "Nokia Power Monitor",
    "com.evenwell.stbmonitor": "Nokia Stability Monitor",
    "com.evenwell.nps": "Nokia Survey",
    "com.evenwell.retaildemoapp": "Nokia Retail Demo",
    "com.evenwell.legalterm": "Nokia Legal Terms",
    "com.evenwell.partnerbrowsercustomizations": "Nokia Browser Customizations",
    "com.evenwell.fqc": "Nokia Hardware Test",
    "com.evenwell.DbgCfgTool": "Nokia Debug Config Tool",
    "com.evenwell.UsageStatsLogReceiver": "Nokia Usage Stats Logger",
    "com.hmdglobal.datago": "HMD Diagnostics",
    "com.hmdglobal.support": "My Device by HMD",
    "com.hmdglobal.app.legalinformation": "HMD Legal Information",
    "com.hmdglobal.app.midtest": "HMD Factory Test",
    "com.evenwell.camera2": "Nokia Camera (Legacy)",
    "com.hmdglobal.camera2": "Nokia Pro Camera",
    "com.hmdglobal.app.camera": "Nokia Camera",
    "com.evenwell.fmradio": "Nokia FM Radio",
    "com.hmdglobal.app.fmradio": "HMD FM Radio",
    "com.evenwell.bokeheditor": "Nokia Bokeh Editor",
    "com.hmdglobal.app.bokeheditor": "HMD Bokeh Editor",
    "com.hmdglobal.app.cinemaeditor": "HMD Cinema Editor",
    "com.evenwell.hdrservice": "Nokia HDR Service",
    "com.evenwell.whitebalance": "Nokia White Balance",
    "com.hmdglobal.app.puredisplay": "HMD PureDisplay",
    "com.evenwell.SettingsUtils": "Nokia Settings Utils",
    "com.evenwell.providers.weather": "Nokia Weather Provider",
    "com.evenwell.weatherservice": "Nokia Weather Service",
    "com.evenwell.pushagent": "Nokia Push Agent",
    "com.evenwell.CPClient": "Nokia Carrier Provisioning",
    "com.hmdglobal.app.omacp": "HMD Carrier Settings",
    "com.evenwell.dataagent": "Nokia Data Agent",
    "com.evenwell.DeviceMonitorControl": "Nokia Device Monitor",
    "com.evenwell.foxlauncher.partner": "Nokia Launcher Partner",
    "com.evenwell.SetupWizard": "Nokia Setup Wizard",
    "com.evenwell.factorywizard": "Nokia Factory Wizard",
    "com.hmdglobal.app.setupwizardext": "HMD Setup Wizard Extension",
    "com.hmdglobal.app.activation": "HMD Activation",
    "com.hmdglobal.app.customizationclient": "HMD Customization Client",
    "com.hmdglobal.enterprise.api": "HMD Enterprise API",
    "com.hmdglobal.app.myphonehelper": "HMD My Phone Helper",
    "com.evenwell.managedprovisioning": "Nokia Managed Provisioning",
    "com.evenwell.permissiondetection": "Nokia Permission Detection",
    "com.evenwell.OTAUpdate": "Nokia OTA Updater",
    "com.hmdglobal.app.fotaclient": "HMD FOTA Client",
    "com.hmd.face.service": "HMD Face Service",
    "com.mi.global.pocobbs": "POCO Community",
    "com.mi.global.pocostore": "POCO Store",
    "com.mi.global.bbs": "Xiaomi Community",
    "com.mi.global.shop": "Mi Store",
    "com.xiaomi.gamecenter": "Xiaomi Games",
    "com.hihonor.appmarket": "Honor App Market",
    "com.hihonor.phoneservice": "My HONOR",
    "com.hihonor.tips": "Honor Tips",
    "com.hihonor.gamecenter": "Honor Game Center",
    "com.hihonor.gameassistant": "Honor Game Assistant",
    "com.hihonor.android.hnaps": "Honor Ads Service",
    "com.hihonor.android.chr": "Honor User Experience Program",
    "com.hihonor.magazine": "Honor Magazine Unlock",
    "com.hihonor.assistant": "YOYO Suggestions",
    "com.hihonor.collectcenter": "Honor Favorites Space",
    "com.hihonor.browserhomepage": "Honor Browser Homepage",
    "com.hihonor.mirror": "Honor Mirror",
    "com.hihonor.hnstartupguide": "Honor Startup Guide",
    "com.hihonor.android.upgradeguide": "Honor Upgrade Guide",
    "com.hihonor.detectrepair": "Honor Intelligent Diagnosis",
    "com.hihonor.mmitest": "Honor Factory Test",
    "com.hihonor.android.projectmenu": "Honor Project Menu",
    "com.hihonor.autoinstallapkfrommcc": "Honor Carrier App Installer",
    "com.hihonor.compass": "Honor Compass",
    "com.hihonor.browser": "Honor Browser",
    "com.hihonor.android.thememanager": "Honor Themes",
    "com.hihonor.video": "Honor Video",
    "com.hihonor.hnvideoplayer": "Honor Video Player",
    "com.hihonor.hnmusic": "Honor Music",
    "com.hihonor.hnmusicplayer": "Honor Music Player",
    "com.huawei.appmarket": "Huawei AppGallery",
    "com.huawei.phoneservice": "Huawei HiCare",
    "com.huawei.android.tips": "Huawei Tips",
    "com.huawei.android.chr": "Huawei User Experience Program",
    "com.huawei.hiboard": "Huawei HiBoard",
    "com.huawei.browser": "Huawei Browser",
    "com.huawei.himovie": "Huawei Video",
    "com.huawei.android.thememanager": "Huawei Themes",
    "com.mi.android.globalminusscreen": "App Vault",
    "com.mi.globalminusscreen": "App Vault",
    "com.hihonor.health": "HONOR Health",
    "com.hihonor.hnoffice": "Honor Docs",
    "com.hihonor.notepad": "Honor Notes",
    "com.hihonor.calendar": "Honor Calendar",
    "com.hihonor.deskclock": "Honor Clock",
    "com.hihonor.calculator": "Honor Calculator",
    "com.hihonor.photos": "Honor Gallery",
    "com.hihonor.filemanager": "Honor Files",
    "com.hihonor.email": "Honor Email",
    "com.hihonor.android.totemweather": "Honor Weather",
    "com.hihonor.android.fmradio": "Honor FM Radio",
    "com.hihonor.soundrecorder": "Honor Recorder",
    "com.hihonor.screenrecorder": "Honor Screen Recorder",
    "com.hihonor.camera": "Honor Camera",
    "com.hihonor.koBackup": "Honor Backup",
    "com.hihonor.hncloud": "Honor Cloud",
    "com.hihonor.android.clone": "Honor Device Clone",
    "com.hihonor.android.instantshare": "Honor Share",
    "com.hihonor.wallet": "Honor Wallet",
    "com.hihonor.android.pushagent": "HONOR Push",
    "com.hihonor.systemmanager": "Honor System Manager",
    "com.hihonor.aod": "Honor Always-On Display",
    "com.hihonor.search": "Honor Search",
    "com.hihonor.searchservice": "Honor Search Service",
    "com.hihonor.brain": "Honor AI Assistant",
    "com.hihonor.aipluginengine": "Honor Assistant Services",
    "com.hihonor.magichome": "HONOR AI Space",
    "com.hihonor.lens": "Honor Lens",
    "com.hihonor.videoeditor": "Honor Video Editor",
    "com.hihonor.ridemode": "Honor Ride Mode",
    "com.hihonor.powergenie": "Honor Battery Manager",
    "com.hihonor.omacp": "Honor Carrier Settings",
    "com.hihonor.contacts.sync": "Honor Contacts Sync",
    "com.hihonor.keychain": "Honor Password Vault",
    "com.hihonor.iconnect": "Honor Connect",
    "com.hihonor.nearby": "Honor Nearby",
    "com.hihonor.controlcenter": "Honor Connect Control Center",
    "com.hihonor.pcassistant": "Honor Connect (PC)",
    "com.hihonor.linktowindowsservice": "Honor Link to Windows",
    "com.hihonor.android.mirrorshare": "Honor Wireless Projection",
    "com.hihonor.android.wfdft": "Honor Wi-Fi Direct",
    "com.hihonor.parentcontrol": "Honor Parental Control",
    "com.hihonor.scanner": "Honor AI Scanner",
    "com.huawei.android.pushagent": "Huawei Push Service",
    "com.huawei.wallet": "Huawei Wallet",
    "com.huawei.android.hwpay": "Huawei Pay",
    "com.huawei.intelligent": "Huawei Assistant",
    "com.huawei.vassistant": "Huawei Voice Assistant",
    "com.huawei.videoeditor": "Huawei Video Editor",
    "com.huawei.parentcontrol": "Huawei Parental Control",
    "com.huawei.health": "Huawei Health",
    "com.mi.android.globallauncher": "POCO Launcher",
    "com.hihonor.android.launcher": "HONOR Home",
    "com.hihonor.contacts": "Honor Contacts",
    "com.hihonor.systemserver": "Honor System Services",
    "com.hihonor.ouc": "Honor Software Update",
    "com.hihonor.systemappsupdater": "Honor System Apps Updater",
    "com.hihonor.id": "HONOR ID",
    "com.hihonor.inputmethod": "Honor Input Method",
    "com.baidu.input_honor": "Baidu Keyboard (Honor)",
    "com.hihonor.securityserver": "Honor Security Server",
    "androidhnext": "Honor Framework Extension",
    "com.hihonor.fido.uafclient": "Honor FIDO Authentication",
    "com.huawei.android.launcher": "Huawei Home",
    "com.huawei.contacts": "Huawei Contacts",
    "com.huawei.hwid": "Huawei ID",
    "com.huawei.android.hwouc": "Huawei Software Update",
    "com.baidu.input_huawei": "Baidu Keyboard (Huawei)",    "com.realme.as.music": "realme Music",
    "com.realme.logtool": "realme Log Tool",
    "com.realme.findphone.client2": "realme Find My Phone",
    "com.os.docvault": "DocVault",
    "com.mi.android.globalpersonalassistant": "MI Vault",
    "com.mi.appfinder": "Mi App Finder",
    "com.mi.AutoTest": "Xiaomi Auto Test",
    "com.mi.emapal": "GamePal",
    "com.mi.globalTrendNews": "Mi Trend News",
    "com.miui.cit": "Xiaomi CIT Hardware Test",
    "com.miui.cleaner": "Mi Cleaner",
    "com.miui.contentextension": "Xiaomi Taplus",
    "com.miui.enbbs": "Xiaomi Forums",
    "com.miui.greenguard": "Xiaomi Security Guard",
    "com.miui.klo.bugreport": "Xiaomi KLO Bug Report",
    "com.miui.misightservice": "Xiaomi MiSight Telemetry",
    "com.miui.miwallpaper.earth": "Super Wallpaper Earth",
    "com.miui.miwallpaper.mars": "Super Wallpaper Mars",
    "com.miui.newhome": "Xiaomi Content Service",
    "com.miui.personalassistant": "Xiaomi App Vault Assistant",
    "com.miui.phrase": "Xiaomi Frequent Phrases",
    "com.miui.qr": "Mi QR Scanner",
    "com.miui.spock": "Xiaomi Spock Analytics",
    "com.miui.thirdappassistant": "Xiaomi Third-Party App Assistant",
    "com.miui.translation.kingsoft": "Xiaomi Translation (Kingsoft)",
    "com.miui.translation.xmcloud": "Xiaomi Translation Cloud",
    "com.miui.translation.youdao": "Xiaomi Translation (Youdao)",
    "com.miui.translationservice": "Xiaomi Translation Service",
    "com.miui.tv.analytics": "Xiaomi TV Analytics",
    "com.miui.userguide": "Xiaomi User Guide",
    "com.miui.video": "Mi Video",
    "com.miui.vipservice": "Xiaomi VIP Service",
    "com.miui.voiceassist": "Mi AI Voice Assistant",
    "com.xiaomi.aiasst.service": "Xiaomi AI Call Assistant",
    "com.xiaomi.aiasst.vision": "Xiaomi AI Vision",
    "com.xiaomi.aireco": "XiaoAI Recommendation",
    "com.xiaomi.aon": "Xiaomi AON Telemetry",
    "com.xiaomi.barrage": "Xiaomi Bullet Screen Notifications",
    "com.xiaomi.bttester": "Xiaomi Bluetooth Test",
    "com.xiaomi.cameratools": "Xiaomi Camera Tools",
    "com.xiaomi.lens": "Xiaomi Lens",
    "com.xiaomi.macro": "Mi Macro",
    "com.xiaomi.metoknlp": "Xiaomi Network Location",
    "com.xiaomi.miaudiovisual": "Mi Audio Visual",
    "com.xiaomi.mibrain.speech": "Mi AI Speech Engine",
    "com.xiaomi.migameservice": "Mi Game Service",
    "com.xiaomi.mtb": "Xiaomi Baseband Debug",
    "com.xiaomi.NetworkBoost": "Xiaomi Network Boost",
    "com.xiaomi.o2o": "Xiaomi O2O Service",
    "com.xiaomi.oobhelper": "Xiaomi OOB Helper",
    "com.xiaomi.otrpbroker": "Xiaomi TAM Service",
    "com.xiaomi.oversea.ecom": "Xiaomi ShopPlus",
    "com.xiaomi.security.onetrack": "Xiaomi Security OneTrack",
    "com.xiaomi.shop": "Xiaomi Shop",
    "com.xiaomi.touchservice": "Xiaomi Touch Service",
    "com.xiaomi.xaee": "XiaoAI Edge Engine",
    "com.xiaomi.xmsfkeeper": "Xiaomi Service Framework Keeper",
    "com.xiaomi.youpin": "Xiaomi Youpin",
    "com.miui.guardprovider": "Xiaomi Guard Provider",
    "com.miui.mediaviewer": "Mi Media Viewer",
    "com.mi.healthglobal": "Mi Health",
    "com.miui.antispam": "MIUI Antispam",
    "com.miui.audioeffect": "Xiaomi Audio Effects",
    "com.miui.cloudservice.sysbase": "Mi Cloud Service Base",
    "com.miui.contentcatcher": "Xiaomi Password Autofill",
    "com.miui.extraphoto": "Xiaomi Bokeh Editor",
    "com.miui.fm": "Mi FM Radio",
    "com.miui.fmservice": "Mi FM Radio Service",
    "com.miui.huanji": "Mi Mover",
    "com.miui.maintenancemode": "Xiaomi Maintenance Mode",
    "com.miui.newmidrive": "Mi Drive",
    "com.miui.providers.weather": "Mi Weather Provider",
    "com.miui.securityinputmethod": "Mi Secure Keyboard",
    "com.miui.tsmclient": "Xiaomi Smart Cards",
    "com.miui.virtualsim": "Mi Roaming",
    "com.miui.vpnsdkmanager": "Xiaomi VPN SDK Manager",
    "com.miui.vsimcore": "Xiaomi Virtual SIM Core",
    "com.xiaomi.bluetooth": "Xiaomi Bluetooth Extension",
    "com.xiaomi.calendar": "Mi Calendar",
    "com.xiaomi.channel": "Mi Talk",
    "com.xiaomi.digitalkey": "Xiaomi Digital Key",
    "com.xiaomi.jr": "Xiaomi Finance",
    "com.xiaomi.location.fused": "Xiaomi Fused Location",
    "com.xiaomi.mi_connect_service": "Mi Connect Service",
    "com.xiaomi.mircs": "Mi RCS",
    "com.xiaomi.mirror": "MIUI+ Beta",
    "com.xiaomi.mis": "Xiaomi Connected Car",
    "com.xiaomi.pass": "Mi Pass",
    "com.xiaomi.smarthome": "Mi Home",
    "com.xiaomi.trustservice": "Mi Trust Service",
    "com.xiaomi.upnp": "Xiaomi UPnP Service",
    "com.xiaomi.vipaccount": "Xiaomi VIP Account",
    "com.miui.audiomonitor": "Xiaomi Recording Assistant",
    "com.miui.cotaservice": "Xiaomi COTA Service",
    "com.miui.face": "MIUI Face Unlock",
    "com.miui.freeform": "Xiaomi Floating Window",
    "com.miui.mediaeditor": "Xiaomi Media Editor",
    "com.miui.miinput": "Xiaomi Gesture Shortcuts",
    "com.miui.misound": "Xiaomi Sound Settings",
    "com.miui.zman": "Mi Secure Sharing",
    "com.xiaomi.aicr": "Mi AI Engine",
    "com.xiaomi.aiservice": "Xiaomi AI Service",
    "com.xiaomi.cameramind": "Xiaomi Camera AI",
    "com.xiaomi.market": "GetApps (China)",
    "com.xiaomi.mbnloader": "Xiaomi Modem Config",
    "com.xiaomi.miplay_client": "MiPlay Client",
    "com.miui.miwallpaper": "Mi Wallpaper",
    "com.miui.notification": "MIUI Notifications",
    "com.xiaomi.powerchecker": "Xiaomi Power Checker",
    "com.miui.core": "MIUI Core",
    "com.miui.euicc": "Xiaomi eSIM LPA",
    "com.miui.global.packageinstaller": "MIUI Package Installer",
    "com.miui.securitycore": "MIUI Security Core",
    "com.xiaomi.phone": "Xiaomi Telephony Service",
    "cn.nubia.advanced": "nubia Advanced Test",
    "cn.nubia.aftersale": "nubia After-Sales Log",
    "cn.nubia.antivirus": "nubia Antivirus",
    "cn.nubia.apptimelock": "nubia App Time Lock",
    "cn.nubia.autoagingtest": "nubia Aging Test",
    "cn.nubia.behaviordetection": "nubia Behavior Detection",
    "cn.nubia.browser": "nubia Browser",
    "cn.nubia.clock.widget.preset": "nubia Clock Widget",
    "cn.nubia.contrycode": "nubia Country Code Log",
    "cn.nubia.entertainmenttoolbox": "nubia Entertainment Toolbox",
    "cn.nubia.factory": "nubia Factory Test",
    "cn.nubia.garbagecleanwidget": "nubia Cleanup Widget",
    "cn.nubia.gif": "nubia GIF Maker",
    "cn.nubia.heartrate": "nubia Heart Rate",
    "cn.nubia.hybrid": "nubia Quick Apps",
    "cn.nubia.identity": "nubia Identity Recommendations",
    "cn.nubia.keymapcenter": "nubia Key Map Center",
    "cn.nubia.neostore": "nubia App Store",
    "cn.nubia.owlsystem": "nubia Owl Telemetry",
    "cn.nubia.persist": "nubia Persist Log Service",
    "cn.nubia.phonemanualintegrate.preset": "nubia User Guide",
    "cn.nubia.processmanager": "nubia Process Manager",
    "cn.nubia.quickappwebserver": "nubia Quick App Server",
    "cn.nubia.quicksearchbox": "nubia Quick Search",
    "cn.nubia.sar": "nubia SAR Log Service",
    "cn.nubia.sensor": "nubia Sensor Calibration",
    "cn.nubia.smartrecognition": "nubia Smart Recognition",
    "cn.nubia.virtualgamehandle": "nubia Virtual Gamepad",
    "cn.nubia.voiceassist": "nubia Voice Assistant",
    "cn.nubia.woodpecker": "nubia Woodpecker Log",
    "cn.nubia.yulorepage": "nubia Yellow Pages",
    "com.zte.assistant": "ZTE Voice Assistant",
    "com.zte.easymode": "ZTE Easy Mode",
    "com.zte.emode": "ZTE Engineering Mode",
    "com.zte.emodeservice": "ZTE Engineering Mode Service",
    "com.zte.onekeycp": "ZTE Phone Switch",
    "com.zte.privacypolicy": "ZTE Privacy Policy",
    "com.zte.videoplayer": "ZTE Video Player",
    "com.zte.zdmdaemon": "ZTE ZDM Daemon",
    "com.zte.zdmdaemon.install": "ZTE ZDM Installer",
    "com.zte.burntest.camera": "ZTE Camera Burn Test",
    "cn.nubia.accounts": "nubia Account Service",
    "cn.nubia.applockmanager": "nubia App Lock",
    "cn.nubia.cloud": "nubia Cloud",
    "cn.nubia.databackup": "nubia Backup",
    "cn.nubia.diyaod": "nubia Always-On Display",
    "cn.nubia.doubleapp": "nubia App Duplicator",
    "cn.nubia.edge": "nubia Smart Sidebar",
    "cn.nubia.extcard": "nubia Pay Card",
    "cn.nubia.faceid": "nubia Face Unlock",
    "cn.nubia.fastpair": "nubia Fast Pair",
    "cn.nubia.gallery3d": "nubia Gallery",
    "cn.nubia.harassintercept": "nubia Call Interception",
    "cn.nubia.neopush": "nubia Neo Push",
    "cn.nubia.paycomponent": "nubia Pay",
    "cn.nubia.setupwizard": "nubia Setup Wizard",
    "cn.nubia.zappdatabackup": "nubia App Backup",
    "com.zte.faceverify": "ZTE Face Unlock",
    "com.zte.privacyzone": "ZTE App Lock",
    "com.zte.setupwizard": "ZTE Setup Wizard",
    "com.zte.weather": "ZTE Weather",
    "com.zte.zbackup.platservice": "ZTE Backup Service",
    "cn.nubia.calendar.preset": "nubia Calendar",
    "cn.nubia.dynamicwallpaper": "nubia Dynamic Wallpaper",
    "cn.nubia.filebrowser": "nubia File Browser",
    "cn.nubia.forbid.selfstart.provider": "nubia Autostart Manager",
    "cn.nubia.gallerylockscreen": "nubia Lock Screen Gallery",
    "cn.nubia.gamenotes": "nubia Game Notes",
    "cn.nubia.myfile": "nubia File Manager",
    "cn.nubia.packageoptimization": "nubia Package Optimization",
    "cn.nubia.photoeditor": "nubia Photo Editor",
    "cn.nubia.share": "nubia Share",
    "cn.nubia.supersnap": "nubia Screenshot",
    "cn.nubia.theme.apply": "nubia Theme Apply",
    "cn.nubia.thememanager": "nubia Theme Manager",
    "cn.nubia.touping": "nubia Screen Cast",
    "cn.nubia.video": "nubia Video Player",
    "com.zte.beautify": "ZTE Themes",
    "com.zte.contacts.sub": "ZTE Contacts Sync",
    "com.zte.heartyservice.strategy": "ZTE Process Killer",
    "cn.nubia.deskclock.preset": "nubia Clock",
    "cn.nubia.fan": "nubia Cooling Fan",
    "cn.nubia.gamehelpmodule": "nubia Game Help",
    "cn.nubia.gamehighlights": "Red Magic Moments",
    "cn.nubia.gamelauncher": "nubia Game Space",
    "cn.nubia.gamepi": "nubia Game Optimization",
    "cn.nubia.gpu.drivers": "nubia GPU Drivers",
    "cn.nubia.monitor": "nubia Game Monitor",
    "cn.nubia.musicpicker.preset": "nubia Music Picker",
    "cn.nubia.powersaving": "nubia Power Saving",
    "cn.nubia.security2": "nubia Security Center",
    "cn.nubia.ziconunity": "nubia Icon Service",
    "com.zte.mifavor.theme.resource": "ZTE Theme Resources",
    "cn.nubia.bluetooth.opp": "nubia Bluetooth OPP",
    "cn.nubia.systemupdate": "nubia System Update",
    "cn.nubia.upgradeservice": "nubia Upgrade Service",
    "com.zte.fingerprints": "ZTE Fingerprint Service",
    "com.zte.mifavor.launcher": "ZTE Launcher",
    "com.zte.mifavor.launcher.adapter": "ZTE Launcher Adapter",
    "com.zte.mifavor.launcher.resource": "ZTE Launcher Resources",
    "cn.nubia.bootanimationinfo": "nubia Boot Animation",
    "cn.nubia.contacts": "nubia Contacts",
    "cn.nubia.controlcenter": "nubia Control Center",
    "com.zte.linkspeedup": "ZTE Link Speedup",
    "com.zte.powersavemode": "ZTE Battery Settings",
    "com.zte.zdm.omacp": "ZTE SMS Configuration",
    "com.prize.browser": "Prize Browser",
    "com.prize.inforstream": "Prize Info Stream",
    "com.motorola.android.jvtcmd": "Motorola Java Tcmd Helper",
    "com.motorola.android.nativedropboxagent": "Motorola Native DropBox Agent",
    "com.motorola.appforecast": "Motorola App Forecast",
    "com.motorola.bach.modemstats": "Motorola Modem Stats",
    "com.motorola.brapps": "Motorola App Box",
    "com.motorola.bug2go": "Motorola Bug Report",
    "com.motorola.ccc.mainplm": "Motorola Product Lifecycle",
    "com.motorola.ccc.notification": "Motorola Notifications",
    "com.motorola.carriersetup": "Motorola Carrier Setup",
    "com.motorola.contacts.preloadcontacts": "Motorola Preloaded Contacts",
    "com.motorola.dciservice": "Motorola DCI Service",
    "com.motorola.demo": "Moto Demo Mode",
    "com.motorola.demo.env": "Moto Demo Environment",
    "com.motorola.discovery": "Moto Discovery",
    "com.motorola.gamemode": "Moto Gametime",
    "com.motorola.genie": "Device Help",
    "com.motorola.gesture": "Motorola Gesture Tutorial",
    "com.motorola.handwritingcalculator": "Moto Handwriting Calculator",
    "com.motorola.help": "Moto Feedback",
    "com.motorola.help.extlog": "Moto Feedback Assistant",
    "com.motorola.hiddenmenuapp": "Motorola Hidden Menu",
    "com.motorola.invisiblenet": "Motorola Invisible Net",
    "com.motorola.iqimotmetrics": "Motorola IQI Metrics",
    "com.motorola.leanbacklauncher": "Moto Experience Hub",
    "com.motorola.lifetimedata": "Motorola Lifetime Data",
    "com.motorola.livewallpaper3": "Moto Live Wallpapers",
    "com.motorola.mobkit": "Motorola Mobile Kit",
    "com.motorola.motocare": "Moto Care",
    "com.motorola.motocare.internal": "Moto Care Diagnostics",
    "com.motorola.motocit": "Moto CQA Test",
    "com.motorola.mototour": "Moto Tour",
    "com.motorola.nfwlocationattribution": "Motorola Carrier Location",
    "com.motorola.paks": "Motorola App Bundles",
    "com.motorola.paks.notification": "Motorola Bundle Notifications",
    "com.motorola.programmenu": "Motorola Programming Menu",
    "com.motorola.revoker.services": "Motorola Setup Revoker",
    "com.motorola.wifi.motowifimetrics": "Moto Wi-Fi Metrics",
    "com.motorola.launcherconfig": "Moto Launcher Config",
    "com.motorola.aiservices": "Moto AI Services",
    "com.motorola.android.fmradio": "Moto FM Radio Service",
    "com.motorola.appdirectedsmsproxy": "Motorola Directed SMS Proxy",
    "com.motorola.audiomonitor": "Moto Voice",
    "com.motorola.audiorecorder": "Moto Audio Recorder",
    "com.motorola.batterycare": "Moto Battery Care",
    "com.motorola.blur.service.blur": "MOTOBLUR Service",
    "com.motorola.callredirectionservice": "Motorola Call Redirection",
    "com.motorola.camera2": "Moto Camera",
    "com.motorola.camera3": "Moto Camera",
    "com.motorola.ccc.devicemanagement": "Motorola Device Management",
    "com.motorola.dolby.dolbyui": "Dolby Atmos",
    "com.motorola.dynamicvolume": "Moto Adaptive Volume",
    "com.motorola.easyprefix": "Motorola Easy Prefix",
    "com.motorola.email": "Moto Email",
    "com.motorola.enterprise.adapter.service": "Moto ThinkShield Adapter",
    "com.motorola.enterprise.service": "Moto ThinkShield",
    "com.motorola.faceunlock": "Moto Face Unlock",
    "com.motorola.faceunlocktrustagent": "Moto Face Unlock Agent",
    "com.motorola.fmplayer": "Moto FM Radio",
    "com.motorola.frameworks.singlehand": "Moto One-Hand Mode",
    "com.motorola.installer": "Motorola Installer",
    "com.motorola.mobiledesktop": "Ready For",
    "com.motorola.mobiledesktop.core": "Ready For Core",
    "com.motorola.motcameradesktop": "Moto Webcam",
    "com.motorola.moto": "Moto",
    "com.motorola.motodisplay": "Moto Display",
    "com.motorola.motofpstouch": "Moto Power Touch",
    "com.motorola.motolights": "Moto Edge Lights",
    "com.motorola.mykey": "Moto MyKey",
    "com.motorola.paramupdater": "Motorola Parameter Updater",
    "com.motorola.personalize": "Moto Personalize",
    "com.motorola.photoeditor": "Moto Photo Editor",
    "com.motorola.ptt.prip": "Moto Push-To-Talk",
    "com.motorola.screenshoteditor": "Moto Screenshot Editor",
    "com.motorola.securevault": "Moto Secure Folder",
    "com.motorola.securityhub": "Moto Secure",
    "com.motorola.securityhubext": "Moto Secure Extension",
    "com.motorola.spaces": "Moto Family Space",
    "com.motorola.systemserver": "Moto Service",
    "com.motorola.telprov": "Motorola Carrier Provisioning",
    "com.motorola.timeweatherwidget": "Moto Time & Weather Widget",
    "com.motorola.VirtualUiccPayment": "Motorola UICC Payment",
    "com.motorola.coresettingsext": "Moto Core Settings",
    "com.motorola.entitlement": "Motorola Hotspot Entitlement",
    "com.motorola.freeform": "Moto Freeform Windows",
    "com.motorola.smart5g": "Moto Smart 5G",
    "com.motorola.launcher3": "Moto Launcher",
    "com.motorola.android.providers.settings": "Motorola Settings Provider",
    "com.motorola.audiofx": "Motorola Audio Effects",
    "com.motorola.timezonedata": "Motorola Time Zone Data",
    "com.motorola.android.fota": "Motorola Software Update",
    "com.motorola.ccc.ota": "Motorola Update Services",
    "com.motorola.setup": "Motorola Setup",
    "com.motorola.thermalservice": "Motorola Thermal Service",
    "com.motorola.msimsettings": "Moto Dual SIM Settings",
    "com.motorola.carrierconfig": "Motorola Carrier Services",
    "com.motorola.rcsConfigService": "Motorola RCS Config",
    "com.motorola.nfc": "Motorola NFC Service",
    "com.nothing.agreement": "Nothing Agreement",
    "com.nothing.enginnerservice": "Nothing Engineer Service",
    "com.nothing.experience": "Nothing Experience Service",
    "com.nothing.experimental": "Nothing Experimental Features",
    "com.nothing.launcher.overlay.config": "Nothing Launcher Overlay Config",
    "com.nothing.logkit": "Nothing Log Tool",
    "com.nothing.communitywidgets": "Nothing Community Widgets",
    "com.nothing.icon": "Nothing Icon Pack",
    "com.nothing.games": "Nothing Games",
    "com.vilykke.lockscreen": "Lock Glimpse",
    "com.aura.oobe.solutions": "AppServices (Aura)",
    "com.nothing.applocker": "Nothing App Locker",
    "com.nothing.smartcenter": "Nothing X",
    "com.nothing.cmf.watch": "CMF Watch",
    "com.nothing.weather": "Nothing Weather",
    "com.nothing.camera": "Nothing Camera",
    "com.nothing.cardservice": "Nothing Card Service",
    "com.nothing.dirac": "Nothing Dirac Audio EQ",
    "com.nothing.dirac.DMP": "Nothing Dirac Audio Processing",
    "com.nothing.hearthstone": "Nothing Widgets",
    "com.nothing.soundrecorder": "Nothing Recorder",
    "com.nothing.wallpapersstub": "Nothing Wallpapers Stub",
    "com.nothing.wallpaper": "Nothing Wallpaper",
    "com.nothing.gallery": "Nothing Gallery",
    "com.nothing.glyph.composer": "Glyph Composer",
    "com.nothing.ntessentialspace": "Essential Space",
    "com.nothing.ntessentialrecorder": "Essential Recorder",
    "com.nothing.essentialintelligence": "Essential Intelligence",
    "com.nothing.essentialapps": "Essential Apps",
    "com.nothing.essential.search": "Essential Search",
    "com.nothing.user.center": "Nothing Account",
    "com.nothing.appservice": "Nothing OS Service",
    "com.nothing.glyphnotification": "Nothing Glyph Notifications",
    "com.nothing.launcher": "Nothing Launcher",
    "com.nothing.systemuitool": "Nothing SystemUI Tool",
    "com.nothing.OfflineOTAUpgradeApp": "Nothing Offline OTA Update",
    "com.nothing.thirdparty": "Nothing Glyph Third-Party Service",
    "ly.nothing.glyph.service": "Nothing Glyph Service",

    "com.vzw.hss.widgets.infozone.large": "My InfoZone",
    "com.vzw.hs.android.modlite": "Verizon Tones",
    "com.verizon.llkagent": "Verizon Store Demo",
    "com.customermobile.preload.vzw": "Verizon Preload",
    "com.verizon.playphone.gameportal": "Verizon Games",
    "com.verizon.viewdini": "Viewdini",
    "com.vzw.accessories": "Verizon Accessories",
    "com.vzw.hss.myverizon": "My Verizon",
    "com.vzbusiness": "My Verizon For Business",
    "com.vcast.mediamanager": "Verizon Cloud",
    "com.verizon.messaging.vzmsgs": "Verizon Messages",
    "com.vzw.ecid": "Verizon Call Filter",
    "com.securityandprivacy.android.verizon.vms": "Verizon Protect",
    "com.asurion.android.verizon.vms": "Digital Secure",
    "com.verizon.familybase.parent": "Verizon Family",
    "com.verizon.familybase.companion": "Verizon Family Companion",
    "com.verizon.myfios": "My Fios",
    "com.verizon.homeapp": "Verizon Home",
    "com.visiblemobile.flagship": "Visible mobile",
    "com.motricity.verizon.ssodownloadable": "Verizon Login",
    "com.verizon.loginengine.unbranded": "Carrier Login Engine",
    "com.verizon.mips.services": "My Verizon Services",
    "com.telecomsys.directedsms.android.SCG": "Verizon Location Agent",
    "com.samsung.vvm": "Visual Voicemail",
    "com.samsung.vmmhux": "Verizon Media Manager",
    "com.vzw.apnlib": "Verizon APN Library",
    "com.vzw.apnservice": "Verizon APN Service",
    "com.verizon.obdm": "Verizon Device Management",
    "com.verizon.obdm_permissions": "Verizon Device Management Permissions",
    "com.verizon.remoteSimlock": "Verizon SIM Lock Service",
    "com.verizon.services": "Verizon App-Directed SMS",
    "com.tmobile.tuesdays": "T-Life",
    "com.tmobile.pr.mytmobile": "T-Mobile",
    "com.tmobile.services.nameid": "T-Mobile Scam Shield",
    "com.tmobile.vvm.application": "T-Mobile Visual Voicemail",
    "com.att.myWireless": "myAT&T",
    "com.att.personalcloud": "AT&T Personal Cloud",
    "com.att.mobilesecurity": "AT&T ActiveArmor",
    "com.att.callprotect": "AT&T Call Protect",
    "com.att.mobile.android.vvm": "AT&T Visual Voicemail",
    "com.samsung.attvvm": "AT&T Visual Voicemail",
    "com.att.csoiam.mobilekey": "AT&T Sign in Helper",
    "com.locationlabs.cni.att": "AT&T Smart Limits",
    "com.asurion.android.protech.att": "AT&T ProTech",
    "com.asurion.android.mobilerecovery.att": "AT&T Protect Plus",
    "com.sprint.care": "My Sprint",
    "com.sprint.safefound": "Safe & Found",
    "com.locationlabs.finder.sprint": "Sprint Family Locator",
    "com.hyperlync.Sprint.Backup": "Sprint Backup",
    "com.hyperlync.Sprint.CloudBinder": "Sprint Cloud Binder",
    "com.asurion.home.sprint": "Sprint Complete",
    "com.asurion.android.mobilerecovery.sprint": "Sprint Protect",
    "com.sprint.ecid": "Caller ID",
    "com.sprint.ms.cnap": "Caller Name ID",
    "com.nuance.nmc.sihome.metropcs": "myMetro",
    "com.mizmowireless.acctmgt": "myCricket",
    "com.mizmowireless.vvm": "Cricket Visual Voicemail",
    "com.uscc.myaccount": "UScellular - My Account",
    "com.prepaid": "My UScellular Prepaid",
    "com.myvodafoneapp": "My Vodafone",
    "com.appseleration.android.selfcare": "MeinVodafone",
    "es.vodafone.mobile.mivodafone": "Mi Vodafone",
    "com.vodafone.mCare": "My Vodafone",
    "com.vodafone.selfservis": "Vodafone Yanımda",
    "com.vodafone.smartlife": "V by Vodafone",
    "com.orange.orangeetmoi": "Orange et moi",
    "com.orange.miorange": "Mi Orange",
    "com.orange.mysosh": "MySosh",
    "com.orange.mail.fr": "Mail Orange",
    "com.orange.vvm": "Orange Visual Voicemail",
    "com.orange.securite": "Orange Security Suite",
    "com.telkomsel.telkomselcm": "MyTelkomsel",
    "com.apps.MyXL": "myXL",
    "com.pure.indosat.care": "myIM3",
    "com.smartfren": "mySF",
    "com.tmobile.m1": "T-Mobile Play",
    "com.ironsrc.aura.tmo": "AppSelector",
    "com.tmobile.pr.adapt": "T-Mobile Device Manager",
    "com.tmobile.echolocate": "T-Mobile Diagnostics",
    "com.att.tv": "DIRECTV",
    "com.att.tv.watchtv": "AT&T WatchTV",
    "com.att.dtv.shaderemote": "DIRECTV Remote",
    "com.att.dh": "AT&T Device Help",
    "com.aetherpal.attdh.se": "AT&T Device Help",
    "com.att.android.attsmartwifi": "AT&T Smart Wi-Fi",
    "com.matchboxmobile.wisp": "AT&T Hot Spots",
    "com.att.iqi": "AT&T Device Health",
    "com.att.mobiletransfer": "AT&T Mobile Transfer",
    "com.synchronoss.dcs.att.r2g": "AT&T Ready2Go",
    "com.dti.att": "Mobile Services Manager",
    "com.aura.oobe.att": "AppCloud",
    "com.aura.jet.att": "AT&T Hub",
    "com.sprint.zone": "Sprint Zone",
    "com.sprint.fng": "Sprint Spot",
    "com.sprint.w.installer": "Mobile ID",
    "com.sprint.ce.updater": "Sprint Mobile Installer",
    "com.sprint.android.musicplus2033": "Sprint Music Plus",
    "com.mobitv.client.sprinttvng": "Sprint TV & Movies",
    "com.sprint.international.message": "Sprint Worldwide",
    "com.sprint.topup": "Sprint World Top-Up",
    "com.sprint.w.v8": "Featured Apps",
    "com.metropcs.metrozone": "MetroZone",
    "com.cricketwireless.minus": "Cricket Partner Tab",
    "es.vodafone.tvonline": "Vodafone TV",
    "com.vodafone.vtv.de": "Vodafone GigaTV",
    "com.aura.oobe.vodafone": "Vodafone AppBox",
    "com.orange.owtv": "TV d'Orange",
    "com.orange.aura.oobe": "Orange Manual Selector",
    "com.orange.update": "Orange App Center",
    "com.orange.mylivebox.fr": "Ma Livebox",
    "com.orange.wifiorange": "Mon Réseau",
    "com.orange.tdd": "Orange Data Transfer",
    "com.tmobile.simlock": "T-Mobile Device Unlock",
    "com.tmobile.rsuapp": "T-Mobile Unlock",
    "com.att.deviceunlock": "AT&T Device Unlock",
    "com.sprint.ms.smf.services": "Carrier Hub",
    "com.sprint.psdg.sw": "Carrier Setup Wizard",
    "com.sprint.ms.cdm": "Carrier Device Manager",
    "com.sec.omadmspr.syncmlphoneif": "Sprint OMADM Phone Interface",
    "com.sonymobile.retaildemo": "Retail Demo",
    "com.sonymobile.support": "Sony Support",
    "com.sonymobile.infoapp": "Sony Info App",
    "com.sonymobile.xperiatransfermobile": "Xperia Transfer Mobile",
    "com.sonymobile.dropbox.system": "Dropbox System Stub",
    "com.sonyericsson.idd.agent": "Anonymous Usage Stats",
    "com.sonyericsson.warrantytime": "Warranty Time",
    "com.sony.tvsideview.videoph": "Video & TV SideView",
    "com.lge.appbox.client": "LG Application Manager",
    "com.lge.lgworld": "LG SmartWorld",
    "com.lge.qhelp.application": "LG Quick Help",
    "com.lge.qhelp": "LG Quick Help Service",
    "com.lge.vrplayer": "LG 360 Video Player",
    "com.lge.gallery.vr.wallpaper": "LG 360 Image Wallpaper",
    "com.lge.gallery.collagewallpaper": "LG Collage Wallpapers",
    "com.tcl.gamezone": "TCL GameZone",
    "jp.co.sharp.android.emopar.internalcontent": "Emopa Internal Content",
    "jp.co.sharp.android.emopar.internalcontent2": "Emopa Internal Content 2",
    "jp.co.sharp.android.emopar.character.orengin": "Emopa Orengin",
    "jp.co.sharp.android.LockWeatherWidget": "Lock Weather Widget",
    "sharp.jp.android.makersiteappli": "Sharp Maker Site",
    "com.fairphone.activator": "Fairphone Activation Logger",
    "com.tct.endusertest": "End User Test",
    "com.oneplus.gameinstaller": "OnePlus Game Installer",
    "com.google.android.apps.wallpaper.pixel": "Pixel Wallpapers",
    "com.sonyericsson.music": "Sony Music",
    "com.sonyericsson.album": "Sony Album",
    "com.sonymobile.email": "Sony Email",
    "com.sonymobile.xperiaweather": "Xperia Weather",
    "com.sonyericsson.organizer": "Sony Organizer",
    "com.sonyericsson.photoeditor": "Sony Photo Editor",
    "com.sonymobile.moviecreator": "Movie Creator",
    "com.sonymobile.scan3d": "3D Creator",
    "com.sonyericsson.fmradio": "FM Radio",
    "com.sonymobile.runtimeskinning.core": "Xperia Themes",
    "com.lge.lgaccount": "LG Account",
    "com.lge.cloudhub": "LG Cloud",
    "com.lge.email": "LG Email",
    "com.lge.exchange": "LG Email Exchange",
    "com.lge.bnr": "LG Backup",
    "com.lge.bnr.launcher": "LG Mobile Switch",
    "com.lge.filemanager": "LG File Manager",
    "com.lge.hifirecorder": "LG HD Audio Recorder",
    "com.lge.signboard": "LG Always-on Display",
    "com.lge.phonemanagement": "LG Smart Doctor",
    "com.lge.drmservice": "LG DRM Service",
    "com.tcl.android.wallpaper": "TCL Wallpaper Picker",
    "com.tcl.screenrecorder": "TCL Screen Recorder",
    "com.tct.nxtvision_ui": "NXTVISION UI",
    "jp.co.sharp.android.emopar": "Emopa",
    "jp.co.sharp.android.emopa.systemservice": "Emopa System Service",
    "jp.co.sharp.android.emopa.overlayservice": "Emopa Overlay Service",
    "jp.co.sharp.android.gaming": "AQUOS Gaming",
    "jp.co.sharp.android.gaming2": "AQUOS Gaming 2",
    "jp.co.sharp.android.gamingbasemodule": "AQUOS Gaming Base",
    "jp.co.sharp.android.friendlink": "Sharp Friend Link",
    "jp.co.sharp.android.smarthomehub": "Sharp Smart Home Hub",
    "com.fairphone.myfairphone": "My Fairphone",
    "com.fp.camera": "Fairphone Camera",
    "com.fp5.camera": "Fairphone Camera",
    "com.oneplus.aod": "OnePlus AOD",
    "com.oneplus.instant.translation": "OnePlus Instant Translation",
    "com.oneplus.backuprestore.remoteservice": "OnePlus Backup Remote Service",
    "com.oneplus.factorymode": "OnePlus Factory Mode",
    "com.oneplus.specialtest": "OnePlus Special Test",
    "com.oneplus.engmode": "OnePlus Engineering Mode",
    "com.google.android.apps.dreamliner": "Pixel Stand",
    "com.google.android.apps.pixel.psi": "Device Intelligence",
    "com.samsung.android.applock": "Samsung App Lock",
    "com.samsung.android.app.sprotect": "S Secure",
    "com.sonyericsson.textinput.chinese": "Chinese Keyboard",
    "com.sonymobile.pobox": "POBox Keyboard",
    "com.lge.launcher2": "LG Home",
    "com.lge.launcher3": "LG Home",
    "com.lge.easyhome": "LG EasyHome",
    "com.lge.ime": "LG Keyboard",
    "com.lge.ime.solution.handwriting": "LG Keyboard Handwriting",
    "com.lge.sui.widget": "LG SUI Widget",
    "com.android.LGSetupWizard": "LG Setup Wizard",
    "com.tcl.android.launcher": "TCL Launcher",
    "com.tct.setupwizard": "TCL Setup Wizard",
    "com.tct.smart.cota": "TCL COTA",
    "com.tcl.tctapn": "TCL APN",
    "jp.co.sharp.android.shoemconfig": "AQUOS Config",
    "com.fairphone.setup": "Fairphone Setup",
    "com.oneplus.setupwizard": "OnePlus Setup Wizard",
    "com.google.android.apps.pixel.creativeassistant": "Pixel Studio",
    "com.samsung.android.aicore": "Samsung AI Core",
    "com.samsung.android.intellivoiceservice": "Samsung Intelligence Voice Services",
    "com.samsung.android.intelligence.voice": "Samsung Intelligence Voice",
    "com.samsung.android.app.interpreter": "Samsung Interpreter",
    "com.samsung.android.smartsuggestions": "Personal Data Intelligence",
    "com.samsung.android.callassistant": "Samsung Call Assistant",
    "com.samsung.android.offline.languagemodel": "Offline Language Model",
    "com.samsung.android.vision.model": "AI Core Vision Model",
    "com.samsung.android.scs": "Samsung SCS",
    "com.samsung.android.visual.cloudcore": "Visual Cloud Core",
    "com.vivo.ai.copilot": "BlueLM Copilot",
    "com.vivo.voicewakeup": "vivo Voice Wakeup",
    "com.hihonor.magicvoice": "YOYO Assistant",
    "com.disney.disneyplus": "Disney+",
    "com.audible.application": "Audible",
    "com.audible.application.kindle": "Audible",
    "com.amazon.music.tv": "Amazon Music TV",
    "com.brave.browser": "Brave Browser",
    "com.brave.browser_beta": "Brave Browser Beta",
    "com.apkpure.aegon": "APKPure",
    "cm.aptoide.pt": "Aptoide",
    "com.cleanmaster.mguard": "Clean Master",
    "com.piriform.ccleaner": "CCleaner",
    "com.playrix.gardenscapes": "Gardenscapes",
    "com.playrix.homescapes": "Homescapes",
    "com.playrix.township": "Township",
    "com.playrix.fishdomdd.gplay": "Fishdom",
    "com.dreamgames.royalmatch": "Royal Match",
    "com.kiloo.subwaysurf": "Subway Surfers",
    "com.imangi.templerun2": "Temple Run 2",
    "com.ludo.king": "Ludo King",
    "com.facebook.stella": "Meta AI",
    "com.whatsapp": "WhatsApp Messenger",
    "com.whatsapp.w4b": "WhatsApp Business",
    "com.gamepass": "Xbox Game Pass",
    "com.amazon.dee.app": "Amazon Alexa",
    "com.symantec.mobilesecurity": "Norton 360",
    "com.kms.free": "Kaspersky",
    "id.dana": "DANA",
    "ovo.id": "OVO",
    "com.gojek.gopay": "GoPay",
    "com.shopeepay.id": "ShopeePay",
    "com.beeasy.airpay": "ShopeePay",
    "com.beeasy.toppay": "ShopeePay",
    "com.telkom.mwallet": "LinkAja",
    "com.isaku.app": "i.saku",
    "com.bca.sakuku": "Sakuku",
    "io.silvrr.installment": "Akulaku",
    "com.pubg.krmobile": "PUBG MOBILE KR",
    "com.vng.pubgmobile": "PUBG Mobile VN",
    "com.rekoo.pubgm": "PUBG MOBILE TW",
    "com.pubg.imobile": "Battlegrounds Mobile India",
    "com.tencent.tmgp.pubgmhd": "Game for Peace",
    "com.tencent.tmgp.kr.codm": "Call of Duty: Mobile KR",
    "com.miniclip.eightballpool": "8 Ball Pool",
    "com.android.browser": "Mi Browser (China)",
    "com.duokan.reader": "Mi Reader",
    "com.duokan.phone.remotecontroller": "Mi Remote",
    "com.mi.liveassistant": "Mi Live Assistant",
    "com.miui.smarttravel": "Smart Travel",
    "com.mfashiongallery.emag": "Wallpaper Carousel",
    "com.xiaomi.ad.service": "Xiaomi Ad Service",
    "android.romstats": "ROM Stats",
    "com.qiyi.video": "iQIYI",
    "com.tencent.qqlive": "Tencent Video",
    "com.youku.phone": "Youku",
    "com.netease.cloudmusic": "NetEase Cloud Music",
    "com.tencent.qqmusic": "QQ Music",
    "com.kugou.android": "Kugou Music",
    "com.ximalaya.ting.android": "Ximalaya",
    "com.ss.android.article.news": "Toutiao",
    "com.dragon.read": "Fanqie Novel",
    "com.baidu.searchbox": "Baidu",
    "com.tencent.mtt": "QQ Browser",
    "com.UCMobile": "UC Browser (China)",
    "cn.wps.xiaomi.abroad.lite": "Mi Doc Viewer (Powered by WPS)",
    "com.duokan.phone.remotecontroller.peel.plugin": "Mi Remote Peel Plugin",
    "com.xiaomi.adservice": "Xiaomi Ad Service",
    "android.autoinstalls.config.Xiaomi.model": "Xiaomi Autoinstalls Config",
    "com.block.puzzle.game.hippo.mi": "Block Puzzle Guardian",
    "com.crazy.juicer.xm": "Crazy Juicer",
    "com.ebay.carrier": "eBay Carrier Preload",
    "com.opera.app.news": "Opera News",
    "com.opera.branding": "Opera Branding",
    "com.opera.branding.news": "Opera News Branding",
    "com.opera.preinstall": "Opera Preinstall",
    "com.lenovo.anyshare.gps": "SHAREit",
    "shareit.lite": "SHAREit Lite",
    "com.swiftkey.swiftkeyconfigurator": "SwiftKey Configurator",
    "com.swiftkey.languageprovider": "SwiftKey Language Provider",
    "com.aura.oobe.bouygues": "AppCloud (Bouygues)",
    "com.aura.oobe.deutsche": "AppCloud (Deutsche Telekom)",
    "com.dti.telefonica": "DTI Telefonica",
    "com.dti.bouyguestelecom": "DTI Bouygues Telecom",
    "com.ironsource.appcloud.oobe.hutchison": "AppCloud (Hutchison)",
    "com.altice.android.myapps": "Altice My Apps",
    "com.sfr.android.sfrjeux": "SFR Jeux",
    "de.telekom.tsc": "Telekom AppEnabler",
    "com.wetter.androidclient": "weather24",
    "com.miui.phone.carriers.overlay.vodafone": "MIUI Vodafone Carrier Overlay",
    "com.miui.phone.carriers.overlay.h3g": "MIUI H3G Carrier Overlay",
    "com.msd.JTClient": "J&T Express Indonesia",
    "com.indivara.jneone": "My JNE",
    "com.sicepat.consumer": "SiCepat Ekspres",
    "com.vidio.android": "Vidio",
    "com.fta.rctitv": "RCTI+",
    "com.zte.iptvclient.android.idmnc": "Vision+",
    "tv.mola.app": "MOLA",
    "id.mncdigital.inews": "iNews.id",
    "org.detikcom.rss": "detikcom",
    "com.ertanto.kompas.official": "KOMPAS.com",
    "mobile.android.tribun": "TribunX",
    "com.android.quicksearchbox": "Xiaomi Search",
    "com.android.thememanager": "Xiaomi Themes",
    "com.android.calendar": "Calendar (Xiaomi China)",
    "com.android.email": "Mi Mail",
    "com.android.fileexplorer": "Mi File Manager (China)",
    "com.android.soundrecorder": "Recorder",
    "com.android.midrive": "Mi Drive",
    "com.milink.service": "MiLink Service",
    "com.xiaomi.micloud.sdk": "Mi Cloud SDK",
    "com.miui.accessibility": "Mi Ditto",
    "cn.wps.moffice_eng": "WPS Office",
    "cn.wps.moffice_eng.xiaomi.lite": "WPS Office Xiaomi Lite",
    "com.mipay.wallet": "Mi Wallet (China)",
    "com.miui.nextpay": "NextPay",
    "com.miui.xiaomi.payment": "Xiaomi Payment",
    "org.mipay.android.manager": "Mi Pay Manager",
    "com.unionpay.tsmservice.mi": "UnionPay TSM",
    "com.unionpay": "UnionPay",
    "com.eg.android.AlipayGphone": "Alipay",
    "com.eastmoney.andriod.berlin": "Eastmoney",
    "com.baidu.input_mi": "Baidu IME (Xiaomi)",
    "com.sohu.inputmethod.sogou.xiaomi": "Sogou IME (Xiaomi)",
    "com.iflytek.inputmethod.miui": "iFlytek IME (Xiaomi)",
    "com.tencent.mm": "WeChat",
    "com.tencent.mobileqq": "QQ",
    "com.sina.weibo": "Weibo",
    "com.zhihu.android": "Zhihu",
    "com.xingin.xhs": "Xiaohongshu (rednote)",
    "com.taobao.taobao": "Taobao",
    "com.tmall.wireless": "Tmall",
    "com.jingdong.app.mall": "JD.com",
    "com.xunmeng.pinduoduo": "Pinduoduo",
    "com.achievo.vipshop": "VIP.com",
    "com.sankuai.meituan": "Meituan",
    "me.ele": "Ele.me",
    "com.wuba": "58.com",
    "com.anjuke.android.app": "Anjuke",
    "com.sdu.didi.psnger": "DiDi",
    "ctrip.android.view": "Ctrip",
    "com.Qunar": "Qunar",
    "com.taobao.trip": "Fliggy",
    "tv.danmaku.bili": "Bilibili",
    "com.ss.android.ugc.aweme": "Douyin",
    "com.smile.gifmaker": "Kuaishou",
    "com.autonavi.minimap": "Amap",
    "com.baidu.BaiduMap": "Baidu Maps",
    "com.facemoji.lite.xiaomi": "Facemoji Keyboard (Xiaomi)",
    "com.mi.globallayout": "Home Layout",
    "com.mipay.wallet.id": "Mi Wallet (Indonesia)",
    "com.micredit.in": "Mi Credit",
    "com.facebook.lite": "Facebook Lite",
    "com.facebook.orca": "Messenger",
    "com.xiaomi.wearable": "Mi Fitness",
    "com.xiaomi.hm.health": "Zepp Life",
    "com.huami.watch.hmwatchmanager": "Zepp",
    "com.xiaomi.entitlement.o2": "Xiaomi O2 Entitlement",
    "com.rongcard.eid": "eID",
    "de.zalando.mobile": "Zalando",
    "fr.vinted": "Vinted",
    "com.asos.app": "ASOS",
    "com.ebay.kleinanzeigen": "Kleinanzeigen",
    "com.ryanair.cheapflights": "Ryanair",
    "com.mttnow.droid.easyjet": "easyJet",
    "de.hafas.android.db": "DB Navigator",
    "com.vsct.vsc.mobile.horaireetresa.android": "SNCF Connect",
    "blibli.mobile.commerce": "Blibli",
    "com.bukalapak.android": "Bukalapak",
    "com.tiket.gits": "tiket.com",
    "com.bca": "BCA mobile",
    "com.bca.mybca.omni.android": "myBCA",
    "id.co.bri.brimo": "BRImo",
    "id.bmri.livin": "Livin' by Mandiri",
    "id.bni.wondr": "wondr by BNI",
    "src.com.bni": "BNI Mobile Banking",
    "com.linkdokter.halodoc.android": "Halodoc",
    "com.ruangguru.livestudents": "Ruangguru",
    "com.mi.webkit.core": "Mi WebView",
    "com.miui.system": "MIUI System Launcher",
    "com.miui.smsextra": "SMS Extra",
    "com.xiaomi.misettings": "Mi Settings",
    "com.xiaomi.gnss.polaris": "GNSS Polaris",
    "com.mi.setupwizardoverlay": "Xiaomi Setup Wizard Overlay",
    "com.miui.permissioncontroller.overlay": "MIUI Permission Controller Overlay",
    "com.lbe.security.miui": "MIUI Permission Manager",
    "com.android.updater": "System Updater (Xiaomi)",
    "org.ifaa.aidl.manager": "IFAA AIDL Manager",
    "com.kakao.talk": "KakaoTalk",
    "com.nhn.android.search": "NAVER",
    "com.skt.tmap.ku": "T map",
    "com.skt.skaf.A000Z00040": "ONE store",
    "com.skt.skaf.OA00018282": "ONE store Service",
    "com.ktshow.cs": "My KT",
    "com.kt.android.showtouch": "CLiP (KT)",
    "com.lguplus.mobile.cs": "U+ Customer Center",
    "com.lguplus.lgusetting": "U+ Convenience",
    "com.uplus.onphone": "U+ Video Portal",
    "com.samsung.android.app.dtv.dmb": "DMB (Mobile TV)",
    "com.samsung.android.spaymini": "Samsung Pay mini",
    "com.mygalaxy": "My Galaxy",
    "com.opera.max.oem": "Samsung Max",
    "com.samsung.ecomm.global.in": "Samsung Shop",
    "com.aura.oobe.samsung": "AppCloud (Aura)",
    "com.aura.oobe.samsung.gl": "AppCloud (Aura Global)",
    "de.axelspringer.yana.zeropage": "upday",
    "com.felicanetworks.mfm.main": "Osaifu-Keitai",
    "com.felicanetworks.mfc": "Mobile FeliCa Client",
    "com.felicanetworks.mfs": "Osaifu-Keitai Settings",
    "com.google.android.gms.pay.sidecar": "Google Pay Services (FeliCa)",
    "com.google.android.pixelnfc": "Pixel NFC",
    "com.mobilesuica.msb.android": "Mobile Suica",
    "com.nttdocomo.android.dmenu2": "dmenu",
    "com.nttdocomo.android.docomoset": "docomo Service",
    "com.lenovo.leos.appstore": "Lenovo Application Center",
    "com.zui.browser": "Lenovo Browser",
    "com.zui.bugtogo": "BugToGo",
    "com.zui.deviceidservice": "Device ID Service",
    "com.zui.userexperience": "User Experience Program",
    "com.zui.xlog": "XLog",
    "com.zui.tassistent": "T Assistant",
    "com.lenovo.weathercenter": "Lenovo Weather Center",
    "com.zui.weather": "Weather (ZUI)",
    "com.lenovo.club.app": "Lenovo Club",
    "com.lenovo.leos.cloud.sync": "SYNCit",
    "com.lenovo.lsf.user": "Lenovo ID",
    "com.zui.wallet": "ZUI Wallet",
    "com.zui.antitheft": "Find the Phone (ZUI)",
    "com.zui.safecenter": "Security Center (ZUI)",
    "com.zui.game.service": "ZUI Game Service",
    "com.lenovo.legionzone": "Legion Zone",
    "com.lenovo.levoice_notes": "AI Notes (LeVoice)",
    "com.lenovo.levoice.caption": "AI Live Caption (LeVoice)",
    "com.lenovo.levoice_agent": "Voice Unlock (LeVoice)",
    "com.zui.calendar": "Calendar (ZUI)",
    "com.zui.calculator": "Calculator (ZUI)",
    "com.zui.recorder": "Recorder (ZUI)",
    "com.zui.launcher": "ZUI Home",
    "com.zui.ota": "System Update (ZUI)",
    "com.zui.setupwizard": "Setup Wizard (ZUI)",
    "com.zui.mms": "Messages (ZUI)",
    "com.zui.contacts": "Contacts (ZUI)",
    "com.zui.oneime": "Lenovo One Input Method",
    "com.zui.cores": "ZUI Cores",
    "com.aura.oobe.motorola": "Moto App Manager (AppCloud)",
    "com.aura.oobe.ml": "AppCloud (Aura Motorola)",
    "com.inmobi.weather": "Weather (InMobi)",
    "com.motorola.dimo": "Dimo",
    "com.heytap.reader": "HeyTap Reader",
    "com.heytap.vip": "HeyTap VIP",
    "com.heytap.htms": "Mobile Services (HeyTap)",
    "com.heytap.datamigration": "HeyTap Data Migration",
    "com.coloros.findmyphone": "Find My Phone",
    "com.coloros.remoteguardservice": "Remote Guard Service",
    "com.coloros.securityguard": "Security Events",
    "com.coloros.sharescreen": "Shared Screen Assistance",
    "com.coloros.mapcom.frame": "MapCom Framework",
    "com.coloros.onekeylockscreen": "One-Tap Lock Screen",
    "com.coloros.wifisecuredetect": "Wi-Fi Secure Detect",
    "com.coloros.translate": "ColorOS Translate",
    "com.coloros.familyguard": "Family Guard",
    "com.coloros.shortcuts": "ColorOS Shortcuts",
    "com.oplus.studycenter": "OPPO Study Center",
    "com.oplus.riderMode": "Rider Mode",
    "com.oplus.play": "OPlus Play",
    "com.oplus.tips": "OPlus Tips",
    "com.oplus.melody": "OPlus Melody",
    "com.oplus.account": "OPlus Account",
    "com.oplus.member": "OPlus Member",
    "com.oneplus.bbs": "OnePlus Community (China)",
    "com.oneplus.member": "OnePlus Member (China)",
    "com.oppo.store": "OPPO Store (China)",
    "com.oneplus.ifaaservice": "IFAA Authentication Service",
    "cn.oneplus.opmms": "OP MMS Location",
    "com.baidu.input_oppo": "Baidu Input Method OPPO Edition",
    "com.sohu.inputmethod.sogouoem": "Sogou Input Method OEM",
    "com.unionpay.tsmservice": "UnionPay TSM Service",
    "com.finshell.wallet": "FinShell Wallet",
    "com.tongcheng.android": "Tongcheng Travel",
    "com.dianping.v1": "Dianping",
    "andes.oplus.documentsreader": "OPlus Documents Reader",
    "com.hongen.app.word": "Hongen Word",
    "com.jideos.jnotes": "Jnotes",
    "com.newskyer.draw": "Newskyer Draw",
    "com.oplus.game.empowerment.folder": "Game Empowerment Folder",
    "com.wapi.wapicertmanage": "WAPI Certificate Manager",
    "com.heytap.mall": "OPPO Store",
    "com.heytap.headset": "HeyTap Headset",
    "com.oneplus.accessory": "OnePlus Link",
    "com.oneplus.twspods": "OnePlus Buds",
    "com.oneplus.backuprestore": "OnePlus Switch",
    "com.oneplus.card": "OnePlus Card",
    "com.oneplus.chargingpilar": "Charging Station Finder",
    "com.oneplus.opshelf": "OnePlus Shelf",
    "com.oneplus.opsports": "OnePlus Sports",
    "com.oneplus.opwlb": "Work-Life Balance",
    "com.oneplus.store": "OnePlus Store",
    "com.oneplus.account": "OnePlus Account",
    "net.oneplus.forums": "OnePlus Community",
    "net.oneplus.push": "OnePlus Push",
    "net.oneplus.odm": "OnePlus System Service",
    "net.oneplus.odm.provider": "Insight Provider",
    "net.oneplus.commonlogtool": "OnePlus Common Log Tool",
    "net.oneplus.widget": "OnePlus Widget",
    "com.oppo.instant.local.service": "Instant Local Service",
    "com.nearme.themespace": "Theme Space",
    "com.oneplus.faceunlock": "Face Unlock (OnePlus)",
    "com.oneplus.simcontacts": "SIM Contacts",
    "com.oneplus.dm": "Subscriber Device Management",
    "com.oppo.webview": "OPPO WebView",
    "com.oppo.otaui": "OPPO OTA UI",
    "com.coloros.sauhelper": "SAU Helper",
    "com.vivo.agent": "vivo Agent",
    "com.vivo.smartremote": "vivo Smart Remote",
    "com.android.bbkmusic": "i Music",
    "com.vivo.translator": "vivo Translator",
    "com.iqoo.secure": "iQOO iManager",
    "com.vivo.safecenter": "vivo Safety Center",
    "com.vivo.wallet": "vivo Wallet",
    "com.vivo.wallet.appwidget": "vivo Wallet Widget",
    "com.vivo.quickpay": "vivo Quick Pay",
    "com.vivo.card": "vivo Card",
    "com.bbk.appstore": "BBK App Store",
    "com.vivo.minigamecenter": "Mini Game Center",
    "com.vivo.gametrain": "Game Train",
    "com.vivo.browser.novel.widget": "Browser Novel Widget",
    "com.vivo.video.widget": "Video Widget",
    "com.vivo.familycare.widget": "Family Care Widget",
    "com.vivo.widgetweather": "Weather Widget (vivo)",
    "com.vivo.dream.weather": "Weather Screensaver (vivo)",
    "com.vivo.weather.provider": "Weather Provider (vivo)",
    "com.vivo.space": "vivo Space",
    "com.vivo.doubleinstance": "App Clone (vivo)",
    "com.vivo.smartanswer": "Smart Answer",
    "com.vivo.car.networking": "Car Networking",
    "com.baidu.carlife.vivo": "Baidu CarLife vivo Edition",
    "com.vivo.puresearch": "Pure Search",
    "com.vivo.remoteassistant": "Remote Assistant",
    "com.vivo.healthcode": "Health Code",
    "com.vivo.countdownwidget": "Countdown Widget",
    "com.vivo.desktopstickers": "Desktop Stickers",
    "com.vivo.healthwidget": "Health Widget (vivo)",
    "com.vivo.musicwidgetmix": "Music Widget (vivo)",
    "com.vivo.widget.calendar": "Calendar Widget (vivo)",
    "com.vivo.widget.cleanspeed": "Clean Speed Widget",
    "com.vivo.widget.gallery": "Gallery Widget (vivo)",
    "com.vivo.widget.timemanager": "Time Manager Widget",
    "com.vivo.timerwidget": "Timer Widget (vivo)",
    "com.vivo.dream.clock": "Clock Screensaver (vivo)",
    "com.vivo.dream.music": "Music Screensaver (vivo)",
    "com.vivo.livewallpaper.box": "Live Wallpaper Box",
    "com.vivo.livewallpaper.boxres": "Live Wallpaper Box Resources",
    "com.vivo.livewallpaper.behavior": "Behaviour Live Wallpaper",
    "com.vivo.livewallpaper.behaviorcity": "Behaviour City Live Wallpaper",
    "com.vivo.livewallpaper.behaviormountain": "Behaviour Mountain Live Wallpaper",
    "com.bbk.photoframewidget": "Photo Frame Widget",
    "com.bbk.scene.launcher.theme": "Scene Launcher Theme",
    "com.bbk.theme.resources": "Theme Resources (BBK)",
    "com.vivo.simpleiconthemeres": "Simple Icon Theme Resources",
    "com.shoujiduoduo.ringtone": "Shoujiduoduo Ringtone",
    "com.uc.browser.en": "UC Browser English",
    "com.xtc.originwidget": "Origin Widget",
    "com.kaixinkan.ugc.video": "Kaixinkan Video",
    "com.kaixinkan.ugc.video.atom": "Kaixinkan Video Atom",
    "com.vivo.simplelauncher": "Simple Launcher (vivo)",
    "com.baidu.input_vivo": "Baidu Input Method vivo Edition",
    "com.vivo.ai.ime.nex": "vivo AI IME",
    "com.vivo.secime.service": "Secure IME Service",
    "com.vivo.permissionmanager": "Permission Manager (vivo)",
    "com.vivo.setupwizard": "vivo Setup Wizard",
    "com.ibimuyu.lockscreen": "Glance Lockfeed",
    "com.vivo.floatingball": "Floating Ball",
    "com.vivo.motormode": "Car Mode (vivo)",
    "com.vivo.website": "vivo Website Shortcut",
    "com.vivo.tips": "vivo Tips",
    "com.vivo.livewallpaper.coffeetime": "Coffee Time Live Wallpaper",
    "com.vivo.livewallpaper.coralsea": "Coral Sea Live Wallpaper",
    "com.vivo.livewallpaper.floatingcloud": "Floating Cloud Live Wallpaper",
    "com.vivo.livewallpaper.silk": "Silk Live Wallpaper",
    "com.vivo.fuelsummary": "Fuel Summary",
    "com.hihonor.himovie": "Honor Video",
    "com.hihonor.music": "Honor Music",
    "com.hihonor.translator": "Honor Translator",
    "com.hihonor.vassistant": "Honor Voice Assistant",
    "com.hihonor.yoyo": "YOYO Assistant",
    "com.hihonor.weather": "Honor Weather",
    "com.hihonor.fastapp": "Quick App Center",
    "com.hihonor.bd": "User Experience Service (Honor)",
    "com.hihonor.hiaction": "HiAction",
    "com.hihonor.hicard": "HiCard",
    "com.hihonor.hifolder": "HiFolder",
    "com.hihonor.hitouch": "HiTouch",
    "com.hihonor.livewallpaper": "Honor Live Wallpapers",
    "com.hihonor.stylus": "Stylus Support (Honor)",
    "com.baidu.input_hihonor": "Baidu Input Method Honor Edition",
    "com.huawei.himovie.overseas": "HUAWEI Video Overseas",
    "com.huawei.mirror": "Huawei Mirror",
    "com.huawei.android.totemweather": "Huawei Weather",
    "com.huawei.contactscamcard": "CamCard",
    "com.huawei.compass": "Huawei Compass",
    "com.huawei.fido.uafclient": "FIDO UAF Client",
    "com.huawei.geofence": "Geofence Service",
    "com.huawei.hidisk": "Huawei File Manager",
    "com.huawei.ihealth": "Motion Health Service",
    "com.hihonor.android.FloatTasks": "Floating Dock",
    "com.hihonor.android.hnupgradeguide": "App Market Upgrade Guide",
    "com.hihonor.assetsync": "HnAssetSync",
    "com.hihonor.assetsyncservice": "HnAssetSync Service",
    "com.hihonor.awareness": "Awareness Service",
    "com.hihonor.hiview": "HiView",
    "com.hihonor.hiviewtunnel": "HiView Tunnel",
    "com.hihonor.hnpanpayservice": "Honor PanPay Service",
    "com.hihonor.imedia.sws": "Audio 3D Effects",
    "com.hihonor.numberidentity": "Number Identity",
    "com.hihonor.remotepassword": "Remote Password",
    "com.hihonor.securitypluginbase": "Security Plugin Base",
    "com.hihonor.synergy": "Cloud Network Synergy",
    "com.hihonor.airlink": "AirLink",
    "com.hihonor.bluetooth": "Bluetooth Contact Import",
    "com.hihonor.game.kitserver": "Game Kit Server",
    "com.hihonor.hndockbar": "Multi-Window Dock",
    "com.hihonor.HnMultiScreenShot": "Scrolling Screenshot",
    "com.hihonor.iaware": "iAware App Prioritizer",
    "com.hihonor.motionservice": "Gesture Motion Service",
    "com.hihonor.printservice": "Honor Print Service",
    "com.hihonor.smartshot": "Smart Screenshot",
    "com.hihonor.lbs": "Location Based Services (Honor)",
    "com.hihonor.privatespace": "Private Space (Honor)",
    "com.hihonor.associateassistant": "Associate Assistant",
    "com.hihonor.audioaccessorymanager": "Audio Accessory Manager",
    "com.hihonor.crossdeviceserviceshare": "Cross-Device Service Share",
    "com.hihonor.desktop.explorer": "Desktop Explorer",
    "com.hihonor.handoff": "Honor Handoff",
    "com.hihonor.hisight": "HiSight",
    "com.hihonor.hnbluetoothpencilmanager": "Bluetooth Pencil Manager",
    "com.microsoftsdk.crossdeviceservicebroker": "Microsoft Cross-Device Service Broker",
    "com.einnovation.temu": "Temu",
    "com.newleaf.app.android.victor": "ReelShort",
    "com.hihonor.behaviorauth": "BehaviorAuth",
    "com.hihonor.trustcircle": "TrustCircle",
    "com.hihonor.deviceauth": "Trusted Device Auth",
    "com.hihonor.coauthservice": "CoAuth Service",
    "com.hihonor.permissioncontroller.overlay": "Permission Controller Overlay (Honor)",
    "com.hihonor.ddmp": "DDMP",
    "com.hihonor.dsdscardmanager": "Dual SIM Card Manager",
    "com.hihonor.wifieapsimplmn": "Predefined EAP-SIM",
    "com.hihonor.hnasm": "FIDO ASM",
    "com.hihonor.android.internal.app": "Honor Sharing Internal Component",
    "com.transsnet.store": "Palm Store",
    "net.bat.store": "AHA Games",
    "com.talpa.hibrowser": "Hi Browser",
    "com.rlk.weathers": "Weather (Transsion Ads)",
    "com.afmobi.boomplayer": "Boomplay",
    "com.transsion.wallet.infinix": "Wallet (Infinix)",
    "com.transsion.wallet.tecno": "Wallet (Tecno)",
    "com.transsion.recommendation": "App Recommendation Service",
    "com.transsion.telemetry": "Transsion Telemetry",
    "com.transsion.theme": "Transsion Theme Service",
    "com.tecno.hioscenter": "HiOS Center",
    "com.transsion.safe": "Phone Master Security",
    "com.transsion.magicfont": "Magic Font",
    "com.transsion.notebook": "Notes (Transsion)",
    "com.transsion.compass": "Compass (Transsion)",
    "com.transsion.scanningrecharger": "QR Scanner (Transsion)",
    "com.transsion.zahooc": "ZaHooC Peek Proof",
    "com.transsion.tabe": "Tecno Account Cloud Sync",
    "com.transsion.plat.appupdate": "Palm Store App Update",
    "com.trassion.batterylab": "Battery Lab",
    "com.transsion.tecnospot": "Tecno Spot",
    "com.transsion.magicshow": "Visha Player",
    "com.transsion.wezone": "WeZone",
    "com.transsion.healthlife": "My Health (Transsion)",
    "com.transsion.magazineservice": "Magazine Service (Transsion)",
    "com.transsion.magazineservice.xos": "Magazine Service XOS",
    "com.transsion.phoenix": "Phoenix Browser",
    "com.transsion.cleanmanager": "Clean Manager (Transsion)",
    "com.funbase.xradio": "XRadio",
    "com.transsion.fmradio": "FM Radio (Transsion)",
    "com.transsion.videocallenhancer": "Video Call Enhancer",
    "com.infinix.xshare": "XShare",
    "com.infinix.xpark": "XPark",
    "com.trassion.infinix.xclub": "XClub",
    "com.transsion.aftersalecalibrationtool": "Aftersale Calibration Tool",
    "com.transsion.agingfunction": "Aging Test",
    "com.transsion.aisettings": "AI Settings (Transsion)",
    "com.transsion.audioshare": "Audio Share (Transsion)",
    "com.transsion.audiosmartconnect": "Audio Smart Connect",
    "com.transsion.auto": "Driving Mode (Transsion)",
    "com.transsion.autotest.factory": "Factory Test (Transsion)",
    "com.transsion.hiparty": "Hi Party",
    "com.transsion.iotservice": "Welink PC Connect Service",
    "com.transsion.kolun.aiservice": "Kolun AI Service",
    "com.transsion.kolun.assistant": "Smart Assistant (Transsion)",
    "com.transsion.letswitch": "Mobile Cloner",
    "com.hoffnung": "TPMS Telemetry Hub",
    "com.transsion.dataservice": "Transsion Data Service",
    "com.sh.smart.caller": "SmartCaller",
    "com.transsion.smartmessage": "Transsion Messages",
    "com.asus.livedemo": "Live Demo (ASUS)",
    "com.asus.nextapp": "NextApp",
    "com.asus.nextappcore": "NextApp Core",
    "com.asus.benchmarkblocker": "Benchmark Blocker",
    "com.asus.atd.deviceproperty": "ATD Device Property",
    "com.asus.focusapplistener": "Focus App Listener",
    "com.asus.sysdiagnostic": "System Diagnostic (ASUS)",
    "com.asus.livewallpaper.zf8livewallpaper": "Zenfone 8 Live Wallpaper",
    "com.futuredial.asusdatatransfer": "ASUS Data Transfer",
    "com.futuredial.asuslocalbackup": "ASUS Local Backup",
    "com.evenwell.AprUploadService": "Apr Upload Service",
    "com.evenwell.custmanager": "Customization Manager",
    "com.evenwell.mappartner": "Map Partner",
    "com.evenwell.pandorasbox": "Pandora's Box",
    "com.evenwell.pandorasbox.app": "Pandora's Box App",
    "com.sonymobile.entrance": "Xperia Entrance",
    "com.sonymobile.coverapp2": "Style Cover",
    "com.sonymobile.assist": "Xperia Assist",
    "com.sonymobile.assist.persistent": "Xperia Assist Service",
    "com.sonymobile.prediction": "Xperia Prediction",
    "com.sonymobile.smartnotification": "Smart Notification (Xperia)",
    "com.kddi.market": "au Market",
    "com.kddi.android.auinitialsetting": "au Initial Setting",
    "com.kddi.android.auhomelauncher": "au Home Launcher",
    "com.kddi.disasterapp": "au Disaster App",
    "com.felicanetworks.mfw.a.boot": "FeliCa Boot Service",
    "com.felicanetworks.mfw.a.main": "Osaifu-Keitai (FeliCa)",
    "com.lguplus.appstore": "U+ App Store",
    "com.lguplus.pushagent": "U+ Push Agent",
    "com.uplus.oemsearch": "U+ OEM Search",
    "com.cnas.main": "CNAS",
    "com.cnas.service": "CNAS Service",
    "com.cnas.terms": "CNAS Terms",
    "com.lge.lgpay": "LG Pay",
    "com.lge.tdmb": "DMB TV (LG)",
    "com.lge.lgassistant": "LG Assistant",
    "com.lge.qlens": "QLens",
    "com.lge.iuc": "QLink",
    "com.lge.lms": "QLink Service",
    "com.lge.myplace": "My Place",
    "com.lge.myplace.engine": "My Place Engine",
    "com.lge.lgmapui": "LG Map UI",
    "com.lge.twophone": "KT Two Phone",
    "com.lge.mlt": "MLT Logging",
    "com.lge.upsell": "LG Upsell",
    "com.lge.updatecenter": "Update Center (LG)",
    "com.lge.snappage": "SnapPage",
    "com.lge.lifetracker": "LG Health",
    "com.lge.gametuner": "Game Tuner (LG)",
    "jp.co.softbank.livr": "SoftBank LIVR",
    "jp.co.softbank.OfficialApp": "My SoftBank",
    "jp.co.softbank.wispr.froyo": "SoftBank Wi-Fi Spot",
    "jp.co.yahoo.android.ebookjapan.preinstall": "ebookjapan",
    "jp.co.yahoo.android.paypayfleamarket": "PayPay Flea Market",
    "jp.co.yahoo.android.mtop.shortcut": "Yahoo Shortcut",
    "jp.co.yahoo.android.sports.sportsnavi": "SportsNavi",
    "com.mcafee.vsm_android_sbm": "McAfee Security (SoftBank)",
    "jp.co.bbss.android.security.sagiwall_softbank": "SagiWall",
}


_label_cache = None
_label_fetch_failed = set()
_label_fetches_left = [15]


def _load_label_cache():
    global _label_cache
    if _label_cache is None:
        _label_cache = {}
        try:
            for line in LABEL_CACHE_FILE.read_text(errors="replace").splitlines():
                if "=" in line:
                    pkg, name = line.split("=", 1)
                    pkg = pkg.strip()
                    name = re.sub(r"\033\[[0-9;?]*[A-Za-z]", " ", name)
                    name = re.sub(r"[\x00-\x1f\x7f]", " ", name).strip()
                    if valid_package(pkg) and name:
                        _label_cache[pkg] = name[:80]
        except Exception:
            pass
    return _label_cache


def _fetch_page(url):
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Linux; Android 14) "
                          "AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            return resp.read(300000).decode("utf-8", "ignore")
    except Exception:
        return None


def _clean_online_name(name, pkg):
    if not name:
        return None
    name = re.sub(r"\033\[[0-9;?]*[A-Za-z]", " ", name)
    name = re.sub(r"[\x00-\x1f\x7f]", " ", name)
    name = html.unescape(re.sub(r"<[^>]+>", " ", name))
    name = re.sub(r"\s+", " ", name).strip(" -|")
    generic = {"google play", "apps on google play", "galaxy store",
               "xiaomi", "getapps", "apkmirror", "uptodown", "apkcube",
               "apk downloader", "download", "android apps", "search"}
    if (not name or name == pkg or len(name) > 80
            or name.lower() in generic or pkg.lower() in name.lower()):
        return None
    return name


def _page_title(page):
    match = (re.search(r'property="og:title" content="([^"]+)"', page)
             or re.search(r"<title[^>]*>([^<]+)</title>", page))
    return match.group(1) if match else None


def _exact_pkg_in_page(page, pkg):
    return bool(re.search(
        r"(?<![A-Za-z0-9_.])" + re.escape(pkg) + r"(?![A-Za-z0-9_.])",
        page or "", re.I))


def _online_label(pkg):
    if pkg in _label_fetch_failed or _label_fetches_left[0] <= 0:
        return None
    _label_fetches_left[0] -= 1
    quoted = urllib.parse.quote(pkg)
    sources = []
    if pkg.startswith(("com.samsung.", "com.sec.")):
        sources.append(("galaxy",
                        "https://galaxystore.samsung.com/detail/" + quoted))
    if pkg.startswith(("com.miui.", "com.xiaomi.", "com.mi.")):
        sources.append(("getapps",
                        "https://global.app.mi.com/details?id=" + quoted
                        + "&la=en"))
    sources += [
        ("play", "https://play.google.com/store/apps/details?id="
                 + quoted + "&hl=en"),
        ("apkmirror", "https://www.apkmirror.com/?post_type=app_release"
                      "&searchtype=apk&s=" + quoted),
        ("uptodown", "https://en.uptodown.com/android/search?query="
                     + quoted),
        ("apkcube", "https://apkcube.com/apk-downloader?url=" + quoted),
    ]
    name = None
    for source, url in sources:
        page = _fetch_page(url)
        if not page:
            continue
        if source == "play" and _exact_pkg_in_page(page, pkg):
            title = _page_title(page) or ""
            title = re.sub(r"\s*[-\u2013\u2014]\s*Apps on Google Play\s*$",
                           "", title)
            name = _clean_online_name(title, pkg)
        elif source == "galaxy" and _exact_pkg_in_page(page, pkg):
            title = re.sub(r"\s*\|\s*Galaxy Store\s*$", "",
                           _page_title(page) or "")
            name = _clean_online_name(title, pkg)
        elif source == "getapps" and _exact_pkg_in_page(page, pkg):
            match = (re.search(r'"(?:appName|displayName)"\s*:\s*"([^"]+)"',
                               page)
                     or re.search(r'property="og:title" content="([^"]+)"',
                                  page))
            name = _clean_online_name(match.group(1) if match else None, pkg)
        elif source == "apkcube":
            if _exact_pkg_in_page(page, pkg) and "don't hold that package" not in page.lower():
                title = re.sub(r"\s*[-|]\s*APKCube.*$", "",
                               _page_title(page) or "")
                name = _clean_online_name(title, pkg)
        elif _exact_pkg_in_page(page, pkg):
            if source == "apkmirror":
                match = (re.search(
                    r'appRowTitle[^>]*>\s*<a[^>]*>([^<]+)</a>', page)
                    or re.search(r'href="/apk/[^"]+"[^>]*>([^<]{2,80})</a>',
                                 page))
                title = match.group(1) if match else ""
                title = re.sub(r"\s+\d+(?:\.\d+)+(?:[\s\-_].*)?$", "",
                               title)
                name = _clean_online_name(title, pkg)
            elif source == "uptodown":
                for match in re.finditer(
                        r'href="https://[a-z0-9\-]+\.en\.uptodown\.com'
                        r'/android"[^>]*>(.*?)</a>', page, re.S):
                    name = _clean_online_name(match.group(1), pkg)
                    if name and name.lower() not in (
                            "android", "games", "apps", "download"):
                        break
                    name = None
        if name:
            break
    if not name:
        _label_fetch_failed.add(pkg)
        return None
    cache = _load_label_cache()
    cache[pkg] = name
    try:
        LABEL_CACHE_FILE.write_text(
            "".join(f"{p}={n}\n" for p, n in sorted(cache.items())))
    except Exception:
        pass
    return name


def app_label(pkg, online=False):
    if pkg in APP_NAMES:
        return APP_NAMES[pkg]
    cache = _load_label_cache()
    if pkg in cache:
        return cache[pkg]
    name = _online_label(pkg) if online else None
    if name:
        return name
    generic = {"android", "app", "apps", "client", "global", "intl",
               "mobile", "service", "services", "system", "ui"}
    parts = [p for p in pkg.split(".") if p and p.lower() not in generic]
    tail = parts[-1] if parts else pkg
    tail = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", tail)
    tail = tail.replace("_", " ").replace("-", " ").strip()
    return tail.title() if tail else pkg


REASON_TR = {
    'id': {
        'ads': 'iklan / analitik', 'OEM app store': 'toko app OEM',
        'stock browser': 'browser bawaan', 'theme store': 'toko tema',
        'gallery app': 'app galeri', 'file manager': 'pengelola file',
        'push notifications': 'notifikasi push',
        'payment feature': 'fitur pembayaran',
        'wallet feature': 'fitur dompet', 'cloud service': 'layanan cloud',
        'backup feature': 'fitur backup', 'game hub / tools': 'pusat game',
        'music app': 'app musik', 'video app': 'app video',
        'weather app': 'app cuaca', 'notes app': 'app catatan',
        'calculator': 'kalkulator', 'clock / alarms': 'jam / alarm',
        'calendar': 'kalender', 'health feature': 'fitur kesehatan',
        'assistant feature': 'fitur asisten',
        'search feature': 'fitur pencarian',
        'lock screen magazine': 'majalah layar kunci',
        'feedback service': 'layanan masukan',
        'log service': 'layanan log',
        'bug report service': 'layanan laporan bug',},
    'ko': {
        'ads': '광고 / 분석', 'OEM app store': 'OEM 앱 스토어',
        'stock browser': '기본 브라우저', 'theme store': '테마 스토어',
        'gallery app': '갤러리 앱', 'file manager': '파일 관리자',
        'push notifications': '푸시 알림', 'payment feature': '결제 기능',
        'wallet feature': '지갑 기능', 'cloud service': '클라우드 서비스',
        'backup feature': '백업 기능', 'game hub / tools': '게임 허브',
        'music app': '음악 앱', 'video app': '동영상 앱', 'weather app': '날씨 앱',
        'notes app': '메모 앱', 'calculator': '계산기',
        'clock / alarms': '시계 / 알람', 'calendar': '캘린더',
        'health feature': '건강 기능', 'assistant feature': '어시스턴트 기능',
        'search feature': '검색 기능', 'lock screen magazine': '잠금화면 매거진',
        'feedback service': '피드백 서비스', 'log service': '로그 서비스',
        'bug report service': '버그 신고 서비스',},
    'ja': {
        'ads': '広告 / 分析', 'OEM app store': 'OEMアプリストア',
        'stock browser': '標準ブラウザ', 'theme store': 'テーマストア',
        'gallery app': 'ギャラリー', 'file manager': 'ファイル管理',
        'push notifications': 'プッシュ通知', 'payment feature': '決済機能',
        'wallet feature': 'ウォレット機能', 'cloud service': 'クラウド',
        'backup feature': 'バックアップ機能', 'game hub / tools': 'ゲームハブ',
        'music app': '音楽アプリ', 'video app': '動画アプリ', 'weather app': '天気アプリ',
        'notes app': 'メモアプリ', 'calculator': '電卓',
        'clock / alarms': '時計 / アラーム', 'calendar': 'カレンダー',
        'health feature': '健康機能', 'assistant feature': 'アシスタント機能',
        'search feature': '検索機能', 'lock screen magazine': 'ロック画面マガジン',
        'feedback service': 'フィードバック', 'log service': 'ログサービス',
        'bug report service': 'バグ報告',},
    'zh': {
        'ads': '广告 / 分析', 'OEM app store': 'OEM应用商店',
        'stock browser': '自带浏览器', 'theme store': '主题商店',
        'gallery app': '相册应用', 'file manager': '文件管理',
        'push notifications': '推送通知', 'payment feature': '支付功能',
        'wallet feature': '钱包功能', 'cloud service': '云服务',
        'backup feature': '备份功能', 'game hub / tools': '游戏中心',
        'music app': '音乐应用', 'video app': '视频应用', 'weather app': '天气应用',
        'notes app': '笔记应用', 'calculator': '计算器',
        'clock / alarms': '时钟 / 闹钟', 'calendar': '日历',
        'health feature': '健康功能', 'assistant feature': '助手功能',
        'search feature': '搜索功能', 'lock screen magazine': '锁屏杂志',
        'feedback service': '反馈服务', 'log service': '日志服务',
        'bug report service': '错误报告',},
}


def package_reason(pkg):
    low = pkg.lower()
    if pkg in DEPENDENCY_WARNINGS:
        return dep_warning_text(pkg)
    if categorize(pkg) == "Ads & Analytics":
        return REASON_TR.get(LANG, {}).get(
            "ads", "ads / analytics / telemetry")
    for key, reason in (
            ("market", "OEM app store"), ("store", "OEM app store"),
            ("browser", "stock browser"), ("themestore", "theme store"),
            ("gallery", "gallery app"), ("filemanager", "file manager"),
            ("myfiles", "file manager"), ("push", "push notifications"),
            ("mcs", "push notifications"), ("pay", "payment feature"),
            ("wallet", "wallet feature"), ("cloud", "cloud service"),
            ("backup", "backup feature"), ("game", "game hub / tools"),
            ("music", "music app"), ("video", "video app"),
            ("weather", "weather app"), ("note", "notes app"),
            ("calculator", "calculator"), ("clock", "clock / alarms"),
            ("calendar", "calendar"), ("health", "health feature"),
            ("assistant", "assistant feature"), ("search", "search feature"),
            ("pictorial", "lock screen magazine"),
            ("magazine", "lock screen magazine"),
            ("feedback", "feedback service"), ("logkit", "log service"),
            ("bugreport", "bug report service")):
        if key in low:
            return REASON_TR.get(LANG, {}).get(reason, reason)
    if pkg in CAUTION:
        return T("reason_feature")
    return T("reason_extra")


DEPENDENCY_WARNINGS = {
    "com.vzw.hss.myverizon": "Verizon account, billing and plan management stop",
    "com.vzbusiness": "Verizon business account management stops",
    "com.vcast.mediamanager": "Verizon Cloud backup and sync stop; uploaded files stay in your account",
    "com.verizon.messaging.vzmsgs": "Verizon texting stops; set another default SMS app first",
    "com.vzw.ecid": "call filtering and blocked-call log stop",
    "com.securityandprivacy.android.verizon.vms": "Verizon Protect / Digital Secure scans and alerts stop",
    "com.asurion.android.verizon.vms": "Digital Secure scans and alerts stop",
    "com.verizon.familybase.parent": "family location, parental controls and safety alerts stop",
    "com.verizon.familybase.companion": "family location sharing and parental controls stop",
    "com.verizon.myfios": "Fios account management stops",
    "com.verizon.homeapp": "Verizon home network management stops",
    "com.visiblemobile.flagship": "Visible account, payment and eSIM activation stop",
    "com.motricity.verizon.ssodownloadable": "Verizon single sign-on login may break",
    "com.verizon.loginengine.unbranded": "carrier login for Verizon apps may break",
    "com.verizon.mips.services": "Verizon activation and account services may break",
    "com.telecomsys.directedsms.android.SCG": "carrier location services may break",
    "com.samsung.vvm": "visual voicemail stops",
    "com.samsung.vmmhux": "Verizon media backup/sync may stop",
    "com.asus.camera": "stock camera app",
    "com.asus.gallery": "camera photo preview may break",
    "com.asus.audiowizard": "ASUS sound effects stop",
    "com.asus.zenmotion": "ASUS motion gestures stop",
    "com.asus.alwayson": "always-on display stops",
    "com.asus.faceunlockservice": "face unlock stops",
    "com.asus.twinapps": "duplicate app accounts stop",
    "com.asus.backuprestore": "ASUS local backup stops",
    "com.asus.gamewidget": "Game Genie in-game overlay stops",
    "com.asus.mobilemanager": "cleaner and auto-start management stop",
    "com.asus.weathertime": "weather widget may stop updating",
    "com.asus.smartkey": "smart key shortcuts stop",
    "com.asus.asusbacktap": "back tap accessibility feature stops",
    "com.mi.android.globalminusscreen": "App Vault; sign out of Mi Account first, Home screen settings may crash",
    "com.mi.globalminusscreen": "App Vault; sign out of Mi Account first, Home screen settings may crash",
    "com.hihonor.android.pushagent": "Honor app notifications may stop",
    "com.huawei.android.pushagent": "Huawei app notifications may stop",
    "com.hihonor.wallet": "Honor payment cards stop working",
    "com.huawei.wallet": "Huawei payment cards stop working",
    "com.huawei.android.hwpay": "Huawei payment feature stops",
    "com.hihonor.hncloud": "Honor Cloud sync stops",
    "com.hihonor.koBackup": "Honor local backup stops",
    "com.hihonor.android.instantshare": "Honor Share file transfer stops",
    "com.hihonor.camera": "stock camera app",
    "com.hihonor.photos": "camera photo preview may break",
    "com.hihonor.android.totemweather": "weather widget may stop updating",
    "com.hihonor.omacp": "carrier APN settings may not auto-update",
    "com.hihonor.powergenie": "battery / background management changes",
    "com.hihonor.systemmanager": "cleaner and security scan stop",
    "com.hihonor.keychain": "saved passwords may become unavailable",
    "com.hihonor.contacts.sync": "Honor contacts sync stops",
    "com.hihonor.brain": "YOYO assistant features may stop",
    "com.hihonor.assistant": "YOYO suggestions stop",
    "com.hihonor.iconnect": "Magic Ring device connection stops",
    "com.hihonor.controlcenter": "Honor Connect control stops",
    "com.evenwell.powersaving.g3": "aggressive background app killer",
    "com.evenwell.batteryprotect": "aggressive background app killer",
    "com.evenwell.emm": "aggressive background app killer",
    "com.evenwell.pushagent": "Nokia app notifications may stop",
    "com.evenwell.providers.weather": "weather widget may stop updating",
    "com.evenwell.weatherservice": "weather widget may stop updating",
    "com.evenwell.CPClient": "carrier APN settings may not auto-update",
    "com.hmdglobal.app.omacp": "carrier APN settings may not auto-update",
    "com.hmdglobal.app.camera": "stock camera app",
    "com.evenwell.camera2": "stock camera app",
    "com.hmdglobal.camera2": "stock camera app",
    "com.coloros.gallery3d": "camera photo preview may break",
    "com.miui.gallery": "camera photo preview may break",
    "com.sec.android.gallery3d": "camera photo preview may break",
    "com.heytap.mcs": "OEM app notifications may stop",
    "com.vivo.pushservice": "OEM app notifications may stop",
    "com.transsion.pushservice": "OEM app notifications may stop",
    "com.sec.spp.push": "Samsung app notifications may stop",
    "com.miui.msa.global": "revoke in Settings first if possible",
    "com.nearme.statistics.rom": "Settings search broke on some versions",
    "com.oplus.statistics.rom": "Settings search may break",
    "com.xiaomi.mipicks": "some Xiaomi apps update only via GetApps",
    "com.xiaomi.joyose": "thermal / performance tuning changes",
    "com.google.android.tts": "screen readers may lose speech",
    "com.google.android.apps.wallpaper": "wallpaper picker may break",
    "com.coloros.oshare": "Oppo Share file transfer stops",
    "com.vivo.easyshare": "EasyShare file transfer stops",
    "com.vivo.imanager": "device health check and cleaner stop",
    "com.transsion.phonemaster": "device health check and cleaner stop",
    "com.miui.mishare.connectivity": "Mi Share file transfer stops",
    "com.google.android.verifier": "developer verification stops; restore if installs or updates break",
    "com.google.android.contactkeys": "encrypted chat key verification stops",
    "com.google.android.safetycore": "sensitive content warnings stop",
    "com.google.android.odad": "Play Protect scanning may stop",
    "com.samsung.android.verifier": "developer verification stops; restore if installs break",
    "com.samsung.android.developerverifier": "developer verification stops; restore if installs break",
    "com.samsung.android.sm.devicesecurity": "Auto Blocker protection stops",
    "com.google.android.devicelockcontroller": "FINANCING lock: only disable after fully paid off and released",
    "com.android.devicelockcontroller": "FINANCING lock: only disable after fully paid off and released",
    "com.kredivo.android": "FINANCING app: only disable after fully paid off and released",
    "com.akulaku.android": "FINANCING app: only disable after fully paid off and released",
    "id.homecredit.myhomecredit": "FINANCING app: only disable after fully paid off and released",
    "com.mobile.legends": "competitive game, large downloaded data",
    "com.tencent.ig": "competitive game, large downloaded data",
    "com.dts.freefireth": "competitive game, large downloaded data",
    "com.miHoYo.GenshinImpact": "large downloaded game data",
    "com.roblox.client": "large downloaded game data",
    "com.google.android.youtube": "stock YouTube, can be replaced with YouTube Morphe",
    "com.google.android.apps.youtube.music": "stock YouTube Music, can be replaced with YouTube Music Morphe",
    "com.facebook.katana": "social media app, large cached/downloaded data",
    "com.instagram.android": "social media app, large cached/downloaded data",
    "com.zhiliaoapp.musically": "social media app, large cached/downloaded data",
    "com.ss.android.ugc.trill": "social media app, large cached/downloaded data",
    "com.snapchat.android": "social media app, large cached/downloaded data",
    "com.pinterest": "social media app, large cached/downloaded data",
    "com.twitter.android": "social media app, large cached/downloaded data",
    "com.linkedin.android": "social media app, large cached/downloaded data",
    "com.shopee.id": "e-commerce app, large cached/downloaded data",
    "com.tokopedia.tkpd": "e-commerce app, large cached/downloaded data",
    "com.lazada.android": "e-commerce app, large cached/downloaded data",
    "com.amazon.mShop.android.shopping": "e-commerce app, large cached/downloaded data",
    "in.amazon.mShop.android.shopping": "e-commerce app, large cached/downloaded data",
    "com.ebay.mobile": "e-commerce app, large cached/downloaded data",
    "com.alibaba.aliexpresshd": "e-commerce app, large cached/downloaded data",
    "com.wish.wish": "e-commerce app, large cached/downloaded data",
    "com.flipkart.android": "e-commerce app, large cached/downloaded data",
    "com.myntra.android": "e-commerce app, large cached/downloaded data",
    "com.agoda.mobile.consumer": "e-commerce app, large cached/downloaded data",
    "com.booking": "e-commerce app, large cached/downloaded data",
    "com.traveloka.android": "e-commerce app, large cached/downloaded data",
    "com.grabtaxi.passenger": "e-commerce app, large cached/downloaded data",
    "com.gojek.app": "e-commerce app, large cached/downloaded data",
    "com.realme.findphone.client2": "realme Find My Phone stops working",
    "com.os.docvault": "documents stored in DocVault become unavailable",
    "com.miui.contentcatcher": "Xiaomi password autofill stops",
    "com.miui.face": "face unlock stops working",
    "com.xiaomi.market": "GetApps system-app updates stop",
    "com.xiaomi.smarthome": "Mi Home smart devices stop working",
    "com.miui.miwallpaper": "wallpaper settings may break",
    "cn.nubia.neopush": "nubia app notifications may stop",
    "cn.nubia.faceid": "face unlock stops working",
    "cn.nubia.gallery3d": "camera photo preview may break",
    "cn.nubia.accounts": "nubia account sign-in stops",
    "cn.nubia.paycomponent": "nubia payment features stop",
    "com.motorola.moto": "Moto Actions and Moto Display settings stop",
    "com.motorola.motodisplay": "peek display notifications stop",
    "com.motorola.mobiledesktop": "Ready For PC connection stops",
    "com.motorola.securevault": "Secure Folder becomes unavailable",
    "com.motorola.securityhub": "Moto Secure tools stop",
    "com.motorola.faceunlock": "face unlock stops working",
    "com.motorola.systemserver": "Moto flashlight gesture may stop",
    "com.motorola.ccc.devicemanagement": "company device management stops",
    "com.nothing.applocker": "app lock protection stops",
    "com.nothing.smartcenter": "Nothing earbuds / CMF Watch connection and health sync stop",
    "com.nothing.cmf.watch": "CMF Watch connection and health sync stop",
    "com.nothing.camera": "stock camera app",
    "com.nothing.gallery": "camera photo preview may break",
    "com.nothing.hearthstone": "Nothing home screen widgets and Glyph progress stop",
    "com.nothing.cardservice": "Nothing Widgets may break when switching dark / light mode",
    "com.nothing.soundrecorder": "voice recorder stops",
    "com.nothing.wallpaper": "Nothing wallpaper studio stops",
    "com.nothing.wallpapersstub": "basic Nothing wallpapers may disappear",
    "com.nothing.ntessentialspace": "Essential Key captures, notes and reminders stop",
    "com.nothing.ntessentialrecorder": "Essential voice recording and AI summaries stop",
    "com.nothing.essentialintelligence": "Essential AI features may stop",
    "com.nothing.user.center": "Nothing Account sign-in and Essential features may stop",
    "com.nothing.appservice": "Nothing account / push service may stop",
    "com.nothing.glyphnotification": "Glyph light notifications may stop",
    "com.nothing.glyph.composer": "custom Glyph ringtones stop",
    "com.nothing.weather": "weather widget may stop updating",
    "com.akulaku.credit": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.finaccel.android": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.homecredit.myhomecredit": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.indodana.app": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.payjoy.access": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.payjoy.lock": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.samsung.android.finance": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.samsung.android.samsungfinanceplus": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.xiaomi.jr": "FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone",
    "com.xiaomi.account": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.miui.cloudservice": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.miui.cloudbackup": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.miui.micloudsync": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.miui.cloudservice.sysbase": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.xiaomi.vipaccount": "Xiaomi VIP account features stop",
    "com.samsung.android.fmm": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.samsung.android.app.find": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.samsung.android.scloud": "Samsung Cloud sync stops; sign out first if unsure",
    "com.samsung.android.slinkcloud": "Samsung Cloud sync may stop",
    "com.bbk.account": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.bbk.cloud": "vivo Cloud sync stops; sign out first if unsure",
    "cn.nubia.cloud": "nubia Cloud sync stops; sign out first if unsure",
    "com.asus.usercenter": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.heytap.usercenter": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.heytap.usercenter.overlay": "My OPPO account screens may break",
    "com.nearme.usercenter": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.oppo.usercenter": "ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot",
    "com.coloros.cloud": "HeyTap Cloud sync stops; sign out first if unsure",
    "com.heytap.cloud": "HeyTap Cloud sync stops; sign out first if unsure",
    "com.nearme.cloud": "OPPO Cloud sync stops; sign out first if unsure",
    "com.oplus.ocloud": "HeyTap Cloud sync stops; sign out first if unsure",
    "com.google.android.ims": "carrier RCS / VoWiFi may stop",
    "com.xiaomi.mircs": "Mi RCS messaging may stop",
    "com.xiaomi.simactivate.service": "SIM activation may stop",
    "com.miui.virtualsim": "Mi Roaming virtual SIM stops",
    "com.miui.vsimcore": "Xiaomi virtual SIM stops",
    "com.android.stk": "SIM Toolkit carrier menu stops",
    "com.motorola.telprov": "carrier provisioning / APN setup may stop",
    "com.motorola.appdirectedsmsproxy": "carrier SMS handling may change",
    "com.motorola.callredirectionservice": "call redirection may stop",
    "com.google.android.apps.carrier.carrierwifi": "carrier Wi-Fi provisioning may stop",
    "cn.nubia.harassintercept": "call blocking / interception stops",
    "com.zte.faceverify": "face unlock stops working",
    "com.samsung.android.biometrics.app.setting": "biometric settings may break",
    "com.samsung.android.smartface": "face unlock may stop working",
    "com.samsung.android.spay": "Samsung Pay stops working",
    "com.samsung.android.spayfw": "Samsung Pay framework stops",
    "com.samsung.android.samsungpass": "Samsung Pass passwords become unavailable",
    "com.samsung.android.samsungpassautofill": "Samsung Pass autofill stops",
    "com.microsoft.authenticator": "authenticator codes become unavailable; keep another sign-in method",
    "com.coloros.securepay": "secure payment screens may break",
    "com.coloros.wallet": "wallet cards stop working",
    "com.finshell.fin": "FinShell payment features stop",
    "com.google.android.apps.walletnfcrel": "Google Wallet tap-to-pay stops",
    "cn.nubia.extcard": "nubia pay card stops",
    "com.mipay.wallet.in": "Mi Pay stops working",
    "com.motorola.VirtualUiccPayment": "UICC payment features stop",
    "com.motorola.faceunlocktrustagent": "face unlock trust agent stops",
    "com.oplus.pay": "OPPO Pay stops working",
    "com.oplus.postspay": "OPPO POS payment service stops",
    "com.realmepay.payments": "realme PaySa stops working",
    "com.xiaomi.nextpay": "Xiaomi payment service stops",
    "com.xiaomi.pass": "Mi Pass cards become unavailable",
    "com.xiaomi.payment": "Mi Pay stops working",
    "com.asus.appupdater": "ASUS system app updates stop",
    "com.asus.UpdateLauncher": "ASUS updater entry may break",
    "com.asus.configupdater": "ASUS config updates stop",
    "com.google.android.configupdater": "Google config updates stop",
    "com.miui.cotaservice": "Xiaomi carrier config updates may stop",
    "com.motorola.paramupdater": "Motorola parameter updates stop",
    "com.xiaomi.discover": "Xiaomi system app updates stop",
    "com.transsion.appupdate": "Transsion system app updates stop",
    "com.google.android.accessibility.switchaccess": "ACCESSIBILITY: Switch Access stops; do not disable if anyone uses it",
    "com.google.android.accessibility.soundamplifier": "ACCESSIBILITY: Sound Amplifier stops; do not disable if anyone uses it",
    "com.coloros.accessibilityassistant": "accessibility assistant features stop",
    "com.google.audio.hearing.visualization.accessibility.scribe": "Live Transcribe accessibility captions stop",
    "com.mi.android.globalpersonalassistant": "MI Vault / App Vault assistant stops; sign out of Mi Account first",
    "com.samsung.android.da.daagent": "Dual Messenger second accounts stop",
    "com.xiaomi.xmsfkeeper": "Xiaomi push notifications may stop",
    "com.miui.guardprovider": "Xiaomi app install checks may fail",
    "com.samsung.android.app.omcagent": "Samsung carrier config / CSC updates may stop",
    "com.facebook.system": "Meta app installs and updates may fail",
    "com.facebook.services": "Meta app services may break",
    "com.facebook.appmanager": "Meta app updates may fail",
    "com.tmobile.tuesdays": "T-Mobile account, bill pay and Scam Shield stop",
    "com.tmobile.pr.mytmobile": "T-Mobile account and billing stop",
    "com.tmobile.services.nameid": "spam/scam call filtering and caller ID stop",
    "com.tmobile.vvm.application": "visual voicemail stops",
    "com.att.myWireless": "AT&T account, billing and plan management stop",
    "com.att.personalcloud": "AT&T cloud backup and sync stop",
    "com.att.mobilesecurity": "spam/fraud call blocking and security subscription stop",
    "com.att.callprotect": "spam call blocking stops",
    "com.att.mobile.android.vvm": "visual voicemail stops",
    "com.samsung.attvvm": "visual voicemail stops",
    "com.att.csoiam.mobilekey": "sign-in for other AT&T apps may break",
    "com.locationlabs.cni.att": "family and parental controls stop",
    "com.asurion.android.protech.att": "insurance and device protection support stops",
    "com.asurion.android.mobilerecovery.att": "insurance and device protection stop",
    "com.sprint.care": "Sprint account and bill payment stop",
    "com.sprint.safefound": "family location and parental controls stop",
    "com.locationlabs.finder.sprint": "family location tracking stops",
    "com.hyperlync.Sprint.Backup": "Sprint cloud backup stops",
    "com.hyperlync.Sprint.CloudBinder": "Sprint cloud account hub stops",
    "com.asurion.home.sprint": "insurance and tech support subscription stop",
    "com.asurion.android.mobilerecovery.sprint": "insurance and device protection stop",
    "com.sprint.ecid": "caller ID presentation stops",
    "com.sprint.ms.cnap": "caller name presentation stops",
    "com.nuance.nmc.sihome.metropcs": "Metro account, payments and plan changes stop",
    "com.mizmowireless.acctmgt": "Cricket account management and payments stop",
    "com.mizmowireless.vvm": "visual voicemail stops",
    "com.uscc.myaccount": "UScellular account, billing and upgrades stop",
    "com.prepaid": "prepaid balance, payments and activation stop",
    "com.myvodafoneapp": "Vodafone account, bills and top-ups stop",
    "com.appseleration.android.selfcare": "Vodafone contract, bills and top-ups stop",
    "es.vodafone.mobile.mivodafone": "Vodafone account, bills and roaming stop",
    "com.vodafone.mCare": "Vodafone account and usage management stop",
    "com.vodafone.selfservis": "Vodafone account management stops",
    "com.vodafone.smartlife": "smart-home device account stops",
    "com.orange.orangeetmoi": "Orange account, bills and plan management stop",
    "com.orange.miorange": "Orange account and services stop",
    "com.orange.mysosh": "Sosh account access stops",
    "com.orange.mail.fr": "Orange email account stops",
    "com.orange.vvm": "visual voicemail stops",
    "com.orange.securite": "security and parental-control subscription stop",
    "com.telkomsel.telkomselcm": "Telkomsel account, credit/data purchase and bill payment stop",
    "com.apps.MyXL": "XL account, quota, package activation and bill payment stop",
    "com.pure.indosat.care": "Indosat account, balance/quota and package purchase stop",
    "com.smartfren": "Smartfren account, data packages and credit stop",
    "com.sonyericsson.music": "stock music player stops",
    "com.sonyericsson.album": "stock gallery stops",
    "com.sonymobile.email": "stock email stops",
    "com.sonymobile.xperiaweather": "weather feature stops",
    "com.sonyericsson.organizer": "stock calendar stops",
    "com.sonyericsson.photoeditor": "photo editing stops",
    "com.sonymobile.moviecreator": "video creation stops",
    "com.sonymobile.scan3d": "3D camera feature stops",
    "com.sonyericsson.fmradio": "FM radio stops",
    "com.sonymobile.runtimeskinning.core": "applied Xperia themes may break",
    "com.lge.lgaccount": "LG account sign-in stops",
    "com.lge.cloudhub": "LG cloud sync stops",
    "com.lge.email": "stock email stops",
    "com.lge.exchange": "Exchange email stops",
    "com.lge.bnr": "LG backup stops",
    "com.lge.bnr.launcher": "backup and migration stop",
    "com.lge.filemanager": "stock file manager stops",
    "com.lge.hifirecorder": "audio recorder stops",
    "com.lge.signboard": "always-on display stops",
    "com.lge.phonemanagement": "device health check and cleaner stop",
    "com.lge.drmservice": "streaming DRM may break",
    "com.tcl.android.wallpaper": "wallpaper picker stops",
    "com.tcl.screenrecorder": "screen recording stops",
    "com.tct.nxtvision_ui": "display enhancement stops",
    "jp.co.sharp.android.emopar": "AI character assistant stops",
    "jp.co.sharp.android.emopa.systemservice": "Emopa assistant features stop",
    "jp.co.sharp.android.emopa.overlayservice": "Emopa overlay features stop",
    "jp.co.sharp.android.gaming": "game mode features stop",
    "jp.co.sharp.android.gaming2": "game mode features stop",
    "jp.co.sharp.android.gamingbasemodule": "game mode features stop",
    "jp.co.sharp.android.friendlink": "sharing feature stops",
    "jp.co.sharp.android.smarthomehub": "smart-home control stops",
    "com.fairphone.myfairphone": "support and module diagnostics stop",
    "com.fp.camera": "stock camera stops",
    "com.fp5.camera": "stock camera stops",
    "com.oneplus.aod": "always-on display stops",
    "com.oneplus.instant.translation": "AI translation stops",
    "com.oneplus.backuprestore.remoteservice": "backup feature stops",
    "com.oneplus.factorymode": "hardware test tools stop",
    "com.oneplus.specialtest": "hardware test tools stop",
    "com.oneplus.engmode": "hardware test tools stop",
    "com.google.android.apps.dreamliner": "Pixel Stand features stop",
    "com.google.android.apps.pixel.psi": "on-device intelligence features stop",
    "com.samsung.android.applock": "locked apps become unlocked; unlock them yourself first",
    "com.samsung.android.app.sprotect": "locked apps become unlocked; unlock them yourself first",
    "com.google.android.apps.pixel.creativeassistant": "AI image creation stops",
    "com.samsung.android.aicore": "Galaxy AI features stop",
    "com.samsung.android.intellivoiceservice": "Galaxy AI speech and translation stop",
    "com.samsung.android.intelligence.voice": "live translation may stop",
    "com.samsung.android.app.interpreter": "live translation stops",
    "com.samsung.android.smartsuggestions": "Now Brief and smart suggestions stop",
    "com.samsung.android.callassistant": "call screening and translation stop",
    "com.samsung.android.offline.languagemodel": "offline AI translation stops",
    "com.samsung.android.vision.model": "Galaxy AI vision features stop",
    "com.samsung.android.scs": "AI search and suggestions stop",
    "com.samsung.android.visual.cloudcore": "AI content credentials stop",
    "com.vivo.ai.copilot": "BlueLM AI assistant stops",
    "com.vivo.voicewakeup": "voice wake-up stops",
    "com.hihonor.magicvoice": "Honor AI assistant stops",
    "com.facebook.stella": "social media AI assistant and glasses companion stop",
    "com.whatsapp": "social media messaging stops; chat data stays in the app",
    "com.whatsapp.w4b": "social media business chats and catalog stop",
    "com.gamepass": "Xbox account, subscription and cloud saves stop",
    "com.amazon.dee.app": "Amazon account and smart-home setup stop",
    "com.symantec.mobilesecurity": "main antivirus, VPN and subscription stop",
    "com.kms.free": "main antivirus, VPN and subscription stop",
    "id.dana": "e-wallet balance, QRIS and payments stop",
    "ovo.id": "e-wallet balance, QRIS and payments stop",
    "com.gojek.gopay": "e-wallet balance, QRIS and PayLater stop",
    "com.shopeepay.id": "e-wallet, SPayLater and SPinjam stop",
    "com.beeasy.airpay": "e-wallet and SPayLater stop",
    "com.beeasy.toppay": "e-wallet and payments stop",
    "com.telkom.mwallet": "e-wallet balance, QRIS and payments stop",
    "com.isaku.app": "e-wallet balance and payments stop",
    "com.bca.sakuku": "bank e-money balance and QRIS stop",
    "io.silvrr.installment": "loans, PayLater and installments stop; only for paid-off accounts",
    "com.pubg.krmobile": "competitive game; large downloaded data and account",
    "com.vng.pubgmobile": "competitive game; large downloaded data and account",
    "com.rekoo.pubgm": "competitive game; large downloaded data and account",
    "com.pubg.imobile": "competitive game; large downloaded data and account",
    "com.tencent.tmgp.pubgmhd": "competitive game; large downloaded data and account",
    "com.tencent.tmgp.kr.codm": "competitive game; large downloaded data and account",
    "com.miniclip.eightballpool": "online competitive game; account and coins",
    "com.android.quicksearchbox": "Xiaomi search and swipe-up search stop",
    "com.android.thememanager": "paid themes and fonts may stop applying",
    "com.android.calendar": "stock calendar app, alarms and reminders stop",
    "com.android.email": "Mi Mail account and mail sync stop",
    "com.android.fileexplorer": "stock file manager app",
    "com.android.soundrecorder": "voice recorder and recordings access stop",
    "com.android.midrive": "Mi Drive cloud files become unavailable",
    "com.milink.service": "casting and cross-device connection may stop",
    "com.xiaomi.micloud.sdk": "Mi Cloud sync may break; sign out of Mi Account first",
    "com.miui.accessibility": "Mi Ditto accessibility dictation stops",
    "cn.wps.moffice_eng": "WPS documents and account features stop",
    "cn.wps.moffice_eng.xiaomi.lite": "WPS documents stop opening with this app",
    "com.mipay.wallet": "Mi Wallet NFC bank and transit cards stop",
    "com.miui.nextpay": "Xiaomi payment service stops",
    "com.miui.xiaomi.payment": "Xiaomi in-app payment may break",
    "org.mipay.android.manager": "Mi Pay management stops",
    "com.unionpay.tsmservice.mi": "UnionPay NFC payment may break",
    "com.unionpay": "payment app, account and bank cards stop",
    "com.eg.android.AlipayGphone": "payment app, account and large cached data",
    "com.eastmoney.andriod.berlin": "finance account app, sign in again if restored",
    "com.baidu.input_mi": "bundled keyboard, keep another keyboard first",
    "com.sohu.inputmethod.sogou.xiaomi": "bundled keyboard, keep another keyboard first",
    "com.iflytek.inputmethod.miui": "bundled keyboard, keep another keyboard first",
    "com.facemoji.lite.xiaomi": "bundled keyboard, keep another keyboard first",
    "com.mi.globallayout": "Home screen layout setup may break after data clear",
    "com.mipay.wallet.id": "Mi Wallet payment features stop",
    "com.micredit.in": "FINANCING app: only disable after fully paid off and released",
    "com.xiaomi.wearable": "watch pairing and health data sync stop",
    "com.xiaomi.hm.health": "band pairing and health data sync stop",
    "com.huami.watch.hmwatchmanager": "watch pairing and health data sync stop",
    "com.xiaomi.entitlement.o2": "O2 VoLTE and Wi-Fi calling may stop on O2",
    "com.rongcard.eid": "electronic ID features stop",
    "com.autonavi.minimap": "maps account and offline maps stop",
    "com.baidu.BaiduMap": "maps account and offline maps stop",
    "com.bca": "banking app, may need re-activation if restored",
    "com.bca.mybca.omni.android": "banking app, may need re-activation if restored",
    "id.co.bri.brimo": "banking app, may need re-activation if restored",
    "id.bmri.livin": "banking app, may need re-activation if restored",
    "id.bni.wondr": "banking app, may need re-activation if restored",
    "src.com.bni": "banking app, may need re-activation if restored",
    "com.linkdokter.halodoc.android": "health account, consultations and medical history stop",
    "com.ruangguru.livestudents": "paid lessons and downloaded content stop",
    "com.tencent.mm": "social media app, large cached/downloaded data",
    "com.tencent.mobileqq": "social media app, large cached/downloaded data",
    "com.sina.weibo": "social media app, large cached/downloaded data",
    "com.zhihu.android": "social media app, large cached/downloaded data",
    "com.xingin.xhs": "social media app, large cached/downloaded data",
    "tv.danmaku.bili": "social media app, large cached/downloaded data",
    "com.ss.android.ugc.aweme": "social media app, large cached/downloaded data",
    "com.smile.gifmaker": "social media app, large cached/downloaded data",
    "com.facebook.lite": "social media app, large cached/downloaded data",
    "com.facebook.orca": "social media app, large cached/downloaded data",
    "com.taobao.taobao": "e-commerce app, large cached/downloaded data",
    "com.tmall.wireless": "e-commerce app, large cached/downloaded data",
    "com.jingdong.app.mall": "e-commerce app, large cached/downloaded data",
    "com.xunmeng.pinduoduo": "e-commerce app, large cached/downloaded data",
    "com.achievo.vipshop": "e-commerce app, large cached/downloaded data",
    "com.sankuai.meituan": "e-commerce app, large cached/downloaded data",
    "me.ele": "e-commerce app, large cached/downloaded data",
    "com.wuba": "e-commerce app, large cached/downloaded data",
    "com.anjuke.android.app": "e-commerce app, large cached/downloaded data",
    "com.sdu.didi.psnger": "e-commerce app, large cached/downloaded data",
    "ctrip.android.view": "e-commerce app, large cached/downloaded data",
    "com.Qunar": "e-commerce app, large cached/downloaded data",
    "com.taobao.trip": "e-commerce app, large cached/downloaded data",
    "de.zalando.mobile": "e-commerce app, large cached/downloaded data",
    "fr.vinted": "e-commerce app, large cached/downloaded data",
    "com.asos.app": "e-commerce app, large cached/downloaded data",
    "com.ebay.kleinanzeigen": "e-commerce app, large cached/downloaded data",
    "com.ryanair.cheapflights": "e-commerce app, large cached/downloaded data",
    "com.mttnow.droid.easyjet": "e-commerce app, large cached/downloaded data",
    "de.hafas.android.db": "e-commerce app, large cached/downloaded data",
    "com.vsct.vsc.mobile.horaireetresa.android": "e-commerce app, large cached/downloaded data",
    "blibli.mobile.commerce": "e-commerce app, large cached/downloaded data",
    "com.bukalapak.android": "e-commerce app, large cached/downloaded data",
    "com.tiket.gits": "e-commerce app, large cached/downloaded data",
    "com.kakao.talk": "social media app, large chat and media data",
    "com.nhn.android.search": "social media and search app with account, shopping and pay",
    "com.ktshow.cs": "carrier account app, billing and plan management stop",
    "com.lguplus.mobile.cs": "carrier account app, billing and plan management stop",
    "com.lguplus.lgusetting": "carrier settings and features stop",
    "com.samsung.android.spaymini": "payment and UPI feature stops",
    "com.mygalaxy": "Samsung account, Care+ and offers stop",
    "com.opera.max.oem": "data saver and privacy feature stops",
    "com.samsung.ecomm.global.in": "e-commerce app, account, orders and cached data",
    "com.felicanetworks.mfm.main": "payment and transit wallet stops",
    "com.felicanetworks.mfc": "FeliCa payments stop",
    "com.felicanetworks.mfs": "FeliCa payment settings stop",
    "com.google.android.gms.pay.sidecar": "Wallet FeliCa payment integration stops",
    "com.mobilesuica.msb.android": "transit and payment account stops",
    "com.nttdocomo.android.docomoset": "carrier service features may stop",
    "com.lenovo.leos.cloud.sync": "Lenovo cloud sync stops, sign out first",
    "com.lenovo.lsf.user": "Lenovo account sign-in stops, sign out first",
    "com.zui.wallet": "payment and wallet feature stops",
    "com.zui.antitheft": "find-device feature stops, sign out first",
    "com.zui.safecenter": "phone manager and security features stop",
    "com.zui.game.service": "game login and services stop",
    "com.lenovo.legionzone": "game hub and booster features stop",
    "com.lenovo.levoice_notes": "AI notes feature stops",
    "com.lenovo.levoice.caption": "AI caption feature stops",
    "com.lenovo.levoice_agent": "voice unlock feature stops",
    "com.zui.calendar": "stock calendar app",
    "com.zui.calculator": "stock calculator app",
    "com.zui.recorder": "stock recorder app",
    "com.motorola.dimo": "finance and Pix payment account stops",
    "com.heytap.vip": "membership and account benefits stop",
    "com.heytap.htms": "payment and region services may stop",
    "com.coloros.findmyphone": "find-device feature stops, sign out first",
    "com.coloros.securityguard": "phone manager security features stop",
    "com.coloros.translate": "AI translation feature stops",
    "com.coloros.familyguard": "family and parental control features stop",
    "com.oplus.account": "account sign-in stops, sign out first",
    "com.oplus.member": "membership and account benefits stop",
    "com.oneplus.member": "membership and account benefits stop",
    "com.oppo.store": "e-commerce app, account, orders and cached data",
    "com.oneplus.ifaaservice": "biometric payment authentication may stop",
    "com.unionpay.tsmservice": "NFC payment secure-element service stops",
    "com.finshell.wallet": "payment and wallet feature stops",
    "com.tongcheng.android": "e-commerce travel app, account and cached data",
    "com.dianping.v1": "e-commerce and social app, account and cached data",
    "com.oplus.game.empowerment.folder": "game space and booster features stop",
    "com.heytap.mall": "e-commerce app, account, orders and cached data",
    "com.oneplus.backuprestore": "migration and backup features stop",
    "com.oneplus.card": "membership card wallet stops",
    "com.oneplus.store": "e-commerce app, account, orders and cached data",
    "com.oneplus.account": "account sign-in stops, sign out first",
    "com.vivo.agent": "AI assistant features stop",
    "com.vivo.translator": "AI translation feature stops",
    "com.iqoo.secure": "phone manager and security features stop",
    "com.vivo.safecenter": "phone manager and security features stop",
    "com.vivo.wallet": "payment and wallet feature stops",
    "com.vivo.wallet.appwidget": "wallet widget stops",
    "com.vivo.quickpay": "payment feature stops",
    "com.vivo.card": "card and wallet features stop",
    "com.vivo.gametrain": "game booster features stop",
    "com.vivo.familycare.widget": "family care features stop",
    "com.vivo.space": "private space feature and its data become unavailable",
    "com.vivo.doubleinstance": "cloned apps and their data become unavailable",
    "com.vivo.smartanswer": "call answering features stop",
    "com.vivo.remoteassistant": "remote support feature stops",
    "com.vivo.widget.cleanspeed": "cleaner and manager widget stops",
    "com.hihonor.translator": "AI translation feature stops",
    "com.hihonor.vassistant": "AI assistant features stop",
    "com.hihonor.yoyo": "AI assistant features stop",
    "com.hihonor.hicard": "card and wallet features stop",
    "com.hihonor.stylus": "stylus features stop",
    "com.huawei.fido.uafclient": "authentication services may stop",
    "com.huawei.hidisk": "stock file manager app",
    "com.huawei.ihealth": "motion and health features stop",
    "com.hihonor.assetsync": "Honor Cloud sync stops, sign out first",
    "com.hihonor.assetsyncservice": "Honor Cloud sync stops, sign out first",
    "com.hihonor.awareness": "AI assistant features may stop",
    "com.hihonor.hnpanpayservice": "payment services may stop",
    "com.hihonor.numberidentity": "call identification and blocking stop",
    "com.hihonor.remotepassword": "account password features stop",
    "com.hihonor.securitypluginbase": "antivirus plugin support stops",
    "com.hihonor.synergy": "cloud and network synergy features stop",
    "com.hihonor.game.kitserver": "game overlay and keybind features stop",
    "com.hihonor.HnMultiScreenShot": "scrolling screenshot feature stops",
    "com.hihonor.iaware": "performance and background management stop",
    "com.hihonor.smartshot": "screenshot features stop",
    "com.hihonor.lbs": "location features may stop",
    "com.hihonor.privatespace": "private space feature and its data become unavailable",
    "com.hihonor.associateassistant": "AI assistant features may stop",
    "com.hihonor.hisight": "AI vision features stop",
    "com.hihonor.hnbluetoothpencilmanager": "stylus features stop",
    "com.einnovation.temu": "e-commerce app, account, orders and cached data",
    "com.transsion.wallet.infinix": "payment and wallet feature stops",
    "com.transsion.wallet.tecno": "payment and wallet feature stops",
    "com.transsion.safe": "phone manager and security features stop",
    "com.transsion.tabe": "account and cloud sync stop, sign out first",
    "com.transsion.wezone": "social media app, large cached data",
    "com.transsion.healthlife": "health and account data features stop",
    "com.transsion.cleanmanager": "cleaner and manager features stop",
    "com.trassion.infinix.xclub": "social media community app, large cached data",
    "com.transsion.aisettings": "AI assistant settings stop",
    "com.transsion.kolun.aiservice": "AI assistant features stop",
    "com.transsion.kolun.assistant": "AI assistant features stop",
    "com.transsion.letswitch": "data transfer and phone cloning stop",
    "com.futuredial.asusdatatransfer": "data transfer and migration stop",
    "com.futuredial.asuslocalbackup": "local backup features stop",
    "com.evenwell.custmanager": "regional and carrier customization may stop",
    "com.kddi.disasterapp": "emergency and disaster alerts stop",
    "com.felicanetworks.mfw.a.boot": "FeliCa payment services stop",
    "com.felicanetworks.mfw.a.main": "payment and transit wallet stops",
    "com.cnas.main": "carrier service features may stop",
    "com.cnas.service": "carrier service features may stop",
    "com.cnas.terms": "carrier service features may stop",
    "com.lge.lgpay": "payment and wallet feature stops",
    "com.lge.lgassistant": "AI voice assistant features stop",
    "com.lge.myplace": "location personalization features stop",
    "com.lge.myplace.engine": "location personalization features stop",
    "com.lge.twophone": "dual-number carrier feature stops",
    "com.lge.lifetracker": "health data features stop",
    "com.lge.gametuner": "game booster and tuner features stop",
    "jp.co.softbank.OfficialApp": "carrier account app, billing and plan management stop",
    "jp.co.softbank.wispr.froyo": "carrier Wi-Fi connection stops",
    "jp.co.yahoo.android.paypayfleamarket": "e-commerce app, account and cached data",
    "com.mcafee.vsm_android_sbm": "antivirus and security features stop",
    "jp.co.bbss.android.security.sagiwall_softbank": "carrier security filter stops",
    "com.sec.android.app.billing": "banking/payment app, Samsung billing and payment methods stop",
    "com.sprint.topup": "payment app, carrier top-up and balance payments stop",
    "com.jio.myjio": "banking/payment app, carrier account, recharge and payments stop",
    "com.airtel.myairtel": "banking/payment app, carrier account, recharge and payments stop",
    "com.google.android.apps.wellbeing": "health app, Digital Wellbeing limits and usage history stop",
    "com.coloros.digitalwellbeing": "health app, Digital Wellbeing limits and usage history stop",
    "com.realme.wellbeing": "health app, Digital Wellbeing limits and usage history stop",
    "com.heytap.health.international": "health app, health account, records and sync stop",
    "cn.nubia.heartrate": "health app, heart-rate measurements and history stop",
    "com.oneplus.opsports": "health app, fitness and sports activity records stop",
    "com.vivo.healthcode": "health app, health code needed for travel and venues stops",
    "com.vivo.healthwidget": "health app widget, health data display stops",
    "com.google.android.apps.wear.companion": "health app, Pixel Watch pairing and health sync stop",
    "com.samsung.android.app.watchmanagerstub": "health app, Galaxy Watch pairing and health sync setup stops",
    "com.oneplus.opwlb": "health app, work-life balance and wellbeing features stop",
    "com.oneplus.brickmode": "health app, Zen Mode wellbeing focus features stop",
    "com.oplus.studycenter": "learning app, study account, courses and progress stop",
    "com.hongen.app.word": "learning app, word study and learning progress stop",
    "com.google.android.apps.translate": "learning app, translation and downloaded languages stop",
    "com.microsoft.translator": "learning app, translation and downloaded languages stop",
    "com.miui.translation.kingsoft": "learning app, translation features stop",
    "com.miui.translation.xmcloud": "learning app, translation features stop",
    "com.miui.translation.youdao": "learning app, translation features stop",
    "com.miui.translationservice": "learning app, translation features stop",
    "com.google.android.apps.books": "learning app, book library, purchases and reading progress stop",
    "com.amazon.kindle": "learning app, Kindle library, purchases and reading progress stop",
    "com.duokan.reader": "learning app, book library and reading progress stop",
    "com.heytap.reader": "learning app, book library and reading progress stop",
    "com.dragon.read": "learning app, novel library, account and reading progress stop",
    "jp.co.yahoo.android.ebookjapan.preinstall": "learning app, ebook library and reading progress stop",
    "com.transsion.childmode": "learning app, kids mode and parental learning controls stop",
    "com.samsung.android.kidsinstaller": "learning app, Samsung Kids learning setup stops",
    "com.jideos.jnotes": "learning app, study notes and saved notebooks stop",
    "com.google.android.apps.tachyon": "social media and video calls stop, account and chat data",
    "com.skype.raider": "social media and video calls stop, account and chat data",
    "com.microsoft.office.lync15": "social media and work calls stop, account and chat data",
    "com.jio.join": "social media and calls stop, account and chat data",
    "com.realmecomm.app": "social media community app, account and cached data",
    "com.transsion.infinix.xclub": "social media community app, account and cached data",
    "com.infinix.xclub": "social media community app, account and cached data",
    "com.mi.global.pocobbs": "social media community app, account and cached data",
    "com.mi.global.bbs": "social media community app, account and cached data",
    "com.miui.enbbs": "social media community app, account and cached data",
    "com.asus.zentalk": "social media community app, account and cached data",
    "com.lenovo.club.app": "social media community app, account and cached data",
    "com.oneplus.bbs": "social media community app, account and cached data",
    "net.oneplus.forums": "social media community app, account and cached data",
    "com.transsion.hiparty": "social media app, account and large cached data",
    "com.samsung.android.app.social": "social media service, sharing and social features stop",
    "com.samsung.android.voc": "social media community app, Samsung Members account and posts stop",
    "com.samsung.android.mateagent": "social media service, Galaxy Friends features stop",
    "com.kaixinkan.ugc.video": "social media short-video app, account and large cached data",
    "com.kaixinkan.ugc.video.atom": "social media short-video service, account and cached data",
    "com.mi.liveassistant": "social media live-streaming features stop, account data",
    "com.google.android.apps.pixel.relationships": "social media contacts feature, VIP people features stop",
    "com.huawei.contactscamcard": "social media contacts app, scanned business cards stop",
}

# Terjemahan peringatan dependensi; kunci = teks Inggris aslinya.
DEPENDENCY_WARNINGS_TR = {
    "id": {
        '3D camera feature stops': 'fitur kamera 3D berhenti',
        'ACCESSIBILITY: Sound Amplifier stops; do not disable if anyone uses it': 'AKSESIBILITAS: Sound Amplifier berhenti; jangan nonaktifkan jika ada yang memakainya',
        'ACCESSIBILITY: Switch Access stops; do not disable if anyone uses it': 'AKSESIBILITAS: Switch Access berhenti; jangan nonaktifkan jika ada yang memakainya',
        'ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot': 'aplikasi AKUN: keluar dulu; menonaktifkan saat masih masuk bisa memicu prompt aktivasi berulang setelah reboot',
        'AI assistant features may stop': 'fitur asisten AI mungkin berhenti',
        'AI assistant features stop': 'fitur asisten AI berhenti',
        'AI assistant settings stop': 'pengaturan asisten AI berhenti',
        'AI caption feature stops': 'fitur caption AI berhenti',
        'AI character assistant stops': 'asisten karakter AI berhenti',
        'AI content credentials stop': 'kredensial konten AI berhenti',
        'AI image creation stops': 'pembuatan gambar AI berhenti',
        'AI notes feature stops': 'fitur catatan AI berhenti',
        'AI search and suggestions stop': 'pencarian dan saran AI berhenti',
        'AI translation feature stops': 'fitur terjemahan AI berhenti',
        'AI translation stops': 'terjemahan AI berhenti',
        'AI vision features stop': 'fitur visi AI berhenti',
        'AI voice assistant features stop': 'fitur asisten suara AI berhenti',
        'ASUS config updates stop': 'pembaruan konfigurasi ASUS berhenti',
        'ASUS local backup stops': 'backup lokal ASUS berhenti',
        'ASUS motion gestures stop': 'gestur gerak ASUS berhenti',
        'ASUS sound effects stop': 'efek suara ASUS berhenti',
        'ASUS system app updates stop': 'pembaruan aplikasi sistem ASUS berhenti',
        'ASUS updater entry may break': 'entri updater ASUS mungkin rusak',
        'AT&T account, billing and plan management stop': 'akun, tagihan, dan pengelolaan paket AT&T berhenti',
        'AT&T cloud backup and sync stop': 'backup dan sinkronisasi cloud AT&T berhenti',
        'Amazon account and smart-home setup stop': 'akun Amazon dan pengaturan smart-home berhenti',
        'App Vault; sign out of Mi Account first, Home screen settings may crash': 'App Vault; keluar dari Mi Account dulu, pengaturan layar utama mungkin crash',
        'Auto Blocker protection stops': 'perlindungan Auto Blocker berhenti',
        'BlueLM AI assistant stops': 'asisten AI BlueLM berhenti',
        'CMF Watch connection and health sync stop': 'koneksi CMF Watch dan sinkronisasi kesehatan berhenti',
        'Cricket account management and payments stop': 'pengelolaan akun dan pembayaran Cricket berhenti',
        'Digital Secure scans and alerts stop': 'pemindaian dan peringatan Digital Secure berhenti',
        'Dual Messenger second accounts stop': 'akun kedua Dual Messenger berhenti',
        'EasyShare file transfer stops': 'transfer file EasyShare berhenti',
        'Emopa assistant features stop': 'fitur asisten Emopa berhenti',
        'Emopa overlay features stop': 'fitur overlay Emopa berhenti',
        'Essential AI features may stop': 'fitur Essential AI mungkin berhenti',
        'Essential Key captures, notes and reminders stop': 'Essential Key untuk capture, catatan, dan pengingat berhenti',
        'Essential voice recording and AI summaries stop': 'perekaman suara Essential dan ringkasan AI berhenti',
        'Exchange email stops': 'email Exchange berhenti',
        'FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone': 'aplikasi PEMBIAYAAN: hanya nonaktifkan setelah lunas penuh dan dilepas penyedia; menonaktifkan saat masih terdaftar bisa mengunci ponsel',
        'FINANCING app: only disable after fully paid off and released': 'aplikasi PEMBIAYAAN: hanya nonaktifkan setelah lunas penuh dan dilepas',
        'FINANCING lock: only disable after fully paid off and released': 'kunci PEMBIAYAAN: hanya nonaktifkan setelah lunas penuh dan dilepas',
        'FM radio stops': 'radio FM berhenti',
        'FeliCa payment services stop': 'layanan pembayaran FeliCa berhenti',
        'FeliCa payment settings stop': 'pengaturan pembayaran FeliCa berhenti',
        'FeliCa payments stop': 'pembayaran FeliCa berhenti',
        'FinShell payment features stop': 'fitur pembayaran FinShell berhenti',
        'Fios account management stops': 'pengelolaan akun Fios berhenti',
        'Galaxy AI features stop': 'fitur Galaxy AI berhenti',
        'Galaxy AI speech and translation stop': 'ucapan dan terjemahan Galaxy AI berhenti',
        'Galaxy AI vision features stop': 'fitur visi Galaxy AI berhenti',
        'Game Genie in-game overlay stops': 'overlay dalam game Game Genie berhenti',
        'GetApps system-app updates stop': 'pembaruan aplikasi sistem GetApps berhenti',
        'Glyph light notifications may stop': 'notifikasi lampu Glyph mungkin berhenti',
        'Google Wallet tap-to-pay stops': 'tap-to-pay Google Wallet berhenti',
        'Google config updates stop': 'pembaruan konfigurasi Google berhenti',
        'HeyTap Cloud sync stops; sign out first if unsure': 'sinkronisasi HeyTap Cloud berhenti; keluar dulu jika ragu',
        'Home screen layout setup may break after data clear': 'pengaturan tata letak layar utama mungkin rusak setelah data dihapus',
        'Honor AI assistant stops': 'asisten AI Honor berhenti',
        'Honor Cloud sync stops': 'sinkronisasi Honor Cloud berhenti',
        'Honor Cloud sync stops, sign out first': 'sinkronisasi Honor Cloud berhenti, keluar dulu',
        'Honor Connect control stops': 'kontrol Honor Connect berhenti',
        'Honor Share file transfer stops': 'transfer file Honor Share berhenti',
        'Honor app notifications may stop': 'notifikasi aplikasi Honor mungkin berhenti',
        'Honor contacts sync stops': 'sinkronisasi kontak Honor berhenti',
        'Honor local backup stops': 'backup lokal Honor berhenti',
        'Honor payment cards stop working': 'kartu pembayaran Honor berhenti bekerja',
        'Huawei app notifications may stop': 'notifikasi aplikasi Huawei mungkin berhenti',
        'Huawei payment cards stop working': 'kartu pembayaran Huawei berhenti bekerja',
        'Huawei payment feature stops': 'fitur pembayaran Huawei berhenti',
        'Indosat account, balance/quota and package purchase stop': 'akun, saldo/kuota, dan pembelian paket Indosat berhenti',
        'LG account sign-in stops': 'masuk akun LG berhenti',
        'LG backup stops': 'backup LG berhenti',
        'LG cloud sync stops': 'sinkronisasi cloud LG berhenti',
        'Lenovo account sign-in stops, sign out first': 'masuk akun Lenovo berhenti, keluar dulu',
        'Lenovo cloud sync stops, sign out first': 'sinkronisasi cloud Lenovo berhenti, keluar dulu',
        'Live Transcribe accessibility captions stop': 'caption aksesibilitas Live Transcribe berhenti',
        'MI Vault / App Vault assistant stops; sign out of Mi Account first': 'asisten MI Vault / App Vault berhenti; keluar dari Mi Account dulu',
        'Magic Ring device connection stops': 'koneksi perangkat Magic Ring berhenti',
        'Meta app installs and updates may fail': 'instal dan pembaruan aplikasi Meta mungkin gagal',
        'Meta app services may break': 'layanan aplikasi Meta mungkin rusak',
        'Meta app updates may fail': 'pembaruan aplikasi Meta mungkin gagal',
        'Metro account, payments and plan changes stop': 'akun, pembayaran, dan perubahan paket Metro berhenti',
        'Mi Cloud sync may break; sign out of Mi Account first': 'sinkronisasi Mi Cloud mungkin rusak; keluar dari Mi Account dulu',
        'Mi Ditto accessibility dictation stops': 'dikte aksesibilitas Mi Ditto berhenti',
        'Mi Drive cloud files become unavailable': 'file cloud Mi Drive menjadi tidak tersedia',
        'Mi Home smart devices stop working': 'perangkat smart Mi Home berhenti bekerja',
        'Mi Mail account and mail sync stop': 'akun dan sinkronisasi email Mi Mail berhenti',
        'Mi Pass cards become unavailable': 'kartu Mi Pass menjadi tidak tersedia',
        'Mi Pay management stops': 'pengelolaan Mi Pay berhenti',
        'Mi Pay stops working': 'Mi Pay berhenti bekerja',
        'Mi RCS messaging may stop': 'pesan Mi RCS mungkin berhenti',
        'Mi Roaming virtual SIM stops': 'SIM virtual Mi Roaming berhenti',
        'Mi Share file transfer stops': 'transfer file Mi Share berhenti',
        'Mi Wallet NFC bank and transit cards stop': 'kartu bank dan transit NFC Mi Wallet berhenti',
        'Mi Wallet payment features stop': 'fitur pembayaran Mi Wallet berhenti',
        'Moto Actions and Moto Display settings stop': 'pengaturan Moto Actions dan Moto Display berhenti',
        'Moto Secure tools stop': 'alat Moto Secure berhenti',
        'Moto flashlight gesture may stop': 'gestur senter Moto mungkin berhenti',
        'Motorola parameter updates stop': 'pembaruan parameter Motorola berhenti',
        'My OPPO account screens may break': 'layar akun My OPPO mungkin rusak',
        'NFC payment secure-element service stops': 'layanan secure-element pembayaran NFC berhenti',
        'Nokia app notifications may stop': 'notifikasi aplikasi Nokia mungkin berhenti',
        'Nothing Account sign-in and Essential features may stop': 'masuk Nothing Account dan fitur Essential mungkin berhenti',
        'Nothing Widgets may break when switching dark / light mode': 'Nothing Widgets mungkin rusak saat berganti mode gelap / terang',
        'Nothing account / push service may stop': 'akun / layanan push Nothing mungkin berhenti',
        'Nothing earbuds / CMF Watch connection and health sync stop': 'koneksi earbuds Nothing / CMF Watch dan sinkronisasi kesehatan berhenti',
        'Nothing home screen widgets and Glyph progress stop': 'widget layar utama Nothing dan progres Glyph berhenti',
        'Nothing wallpaper studio stops': 'studio wallpaper Nothing berhenti',
        'Now Brief and smart suggestions stop': 'Now Brief dan saran cerdas berhenti',
        'O2 VoLTE and Wi-Fi calling may stop on O2': 'VoLTE dan panggilan Wi-Fi O2 mungkin berhenti di O2',
        'OEM app notifications may stop': 'notifikasi aplikasi OEM mungkin berhenti',
        'OPPO Cloud sync stops; sign out first if unsure': 'sinkronisasi OPPO Cloud berhenti; keluar dulu jika ragu',
        'OPPO POS payment service stops': 'layanan pembayaran POS OPPO berhenti',
        'OPPO Pay stops working': 'OPPO Pay berhenti bekerja',
        'Oppo Share file transfer stops': 'transfer file Oppo Share berhenti',
        'Orange account and services stop': 'akun dan layanan Orange berhenti',
        'Orange account, bills and plan management stop': 'akun, tagihan, dan pengelolaan paket Orange berhenti',
        'Orange email account stops': 'akun email Orange berhenti',
        'Pixel Stand features stop': 'fitur Pixel Stand berhenti',
        'Play Protect scanning may stop': 'pemindaian Play Protect mungkin berhenti',
        'Ready For PC connection stops': 'koneksi Ready For PC berhenti',
        'SIM Toolkit carrier menu stops': 'menu operator SIM Toolkit berhenti',
        'SIM activation may stop': 'aktivasi SIM mungkin berhenti',
        'Samsung Cloud sync may stop': 'sinkronisasi Samsung Cloud mungkin berhenti',
        'Samsung Cloud sync stops; sign out first if unsure': 'sinkronisasi Samsung Cloud berhenti; keluar dulu jika ragu',
        'Samsung Pass autofill stops': 'autofill Samsung Pass berhenti',
        'Samsung Pass passwords become unavailable': 'kata sandi Samsung Pass menjadi tidak tersedia',
        'Samsung Pay framework stops': 'framework Samsung Pay berhenti',
        'Samsung Pay stops working': 'Samsung Pay berhenti bekerja',
        'Samsung account, Care+ and offers stop': 'akun Samsung, Care+, dan penawaran berhenti',
        'Samsung app notifications may stop': 'notifikasi aplikasi Samsung mungkin berhenti',
        'Samsung carrier config / CSC updates may stop': 'pembaruan konfigurasi operator / CSC Samsung mungkin berhenti',
        'Secure Folder becomes unavailable': 'Secure Folder menjadi tidak tersedia',
        'Settings search broke on some versions': 'pencarian Pengaturan rusak di beberapa versi',
        'Settings search may break': 'pencarian Pengaturan mungkin rusak',
        'Smartfren account, data packages and credit stop': 'akun, paket data, dan pulsa Smartfren berhenti',
        'Sosh account access stops': 'akses akun Sosh berhenti',
        'Sprint account and bill payment stop': 'akun dan pembayaran tagihan Sprint berhenti',
        'Sprint cloud account hub stops': 'hub akun cloud Sprint berhenti',
        'Sprint cloud backup stops': 'backup cloud Sprint berhenti',
        'T-Mobile account and billing stop': 'akun dan tagihan T-Mobile berhenti',
        'T-Mobile account, bill pay and Scam Shield stop': 'akun, pembayaran tagihan, dan Scam Shield T-Mobile berhenti',
        'Telkomsel account, credit/data purchase and bill payment stop': 'akun, pembelian pulsa/data, dan pembayaran tagihan Telkomsel berhenti',
        'Transsion system app updates stop': 'pembaruan aplikasi sistem Transsion berhenti',
        'UICC payment features stop': 'fitur pembayaran UICC berhenti',
        'UScellular account, billing and upgrades stop': 'akun, tagihan, dan upgrade UScellular berhenti',
        'UnionPay NFC payment may break': 'pembayaran NFC UnionPay mungkin rusak',
        'Verizon Cloud backup and sync stop; uploaded files stay in your account': 'backup dan sinkronisasi Verizon Cloud berhenti; file yang terunggah tetap di akunmu',
        'Verizon Protect / Digital Secure scans and alerts stop': 'pemindaian dan peringatan Verizon Protect / Digital Secure berhenti',
        'Verizon account, billing and plan management stop': 'akun, tagihan, dan pengelolaan paket Verizon berhenti',
        'Verizon activation and account services may break': 'aktivasi dan layanan akun Verizon mungkin rusak',
        'Verizon business account management stops': 'pengelolaan akun bisnis Verizon berhenti',
        'Verizon home network management stops': 'pengelolaan jaringan rumah Verizon berhenti',
        'Verizon media backup/sync may stop': 'backup/sinkronisasi media Verizon mungkin berhenti',
        'Verizon single sign-on login may break': 'login single sign-on Verizon mungkin rusak',
        'Verizon texting stops; set another default SMS app first': 'pesan teks Verizon berhenti; atur aplikasi SMS default lain dulu',
        'Visible account, payment and eSIM activation stop': 'akun, pembayaran, dan aktivasi eSIM Visible berhenti',
        'Vodafone account and usage management stop': 'pengelolaan akun dan penggunaan Vodafone berhenti',
        'Vodafone account management stops': 'pengelolaan akun Vodafone berhenti',
        'Vodafone account, bills and roaming stop': 'akun, tagihan, dan roaming Vodafone berhenti',
        'Vodafone account, bills and top-ups stop': 'akun, tagihan, dan isi ulang Vodafone berhenti',
        'Vodafone contract, bills and top-ups stop': 'kontrak, tagihan, dan isi ulang Vodafone berhenti',
        'WPS documents and account features stop': 'dokumen dan fitur akun WPS berhenti',
        'WPS documents stop opening with this app': 'dokumen WPS berhenti terbuka dengan aplikasi ini',
        'Wallet FeliCa payment integration stops': 'integrasi pembayaran Wallet FeliCa berhenti',
        'XL account, quota, package activation and bill payment stop': 'akun, kuota, aktivasi paket, dan pembayaran tagihan XL berhenti',
        'Xbox account, subscription and cloud saves stop': 'akun, langganan, dan simpanan cloud Xbox berhenti',
        'Xiaomi VIP account features stop': 'fitur akun Xiaomi VIP berhenti',
        'Xiaomi app install checks may fail': 'pemeriksaan instal aplikasi Xiaomi mungkin gagal',
        'Xiaomi carrier config updates may stop': 'pembaruan konfigurasi operator Xiaomi mungkin berhenti',
        'Xiaomi in-app payment may break': 'pembayaran dalam aplikasi Xiaomi mungkin rusak',
        'Xiaomi password autofill stops': 'autofill kata sandi Xiaomi berhenti',
        'Xiaomi payment service stops': 'layanan pembayaran Xiaomi berhenti',
        'Xiaomi push notifications may stop': 'notifikasi push Xiaomi mungkin berhenti',
        'Xiaomi search and swipe-up search stop': 'pencarian Xiaomi dan pencarian swipe-up berhenti',
        'Xiaomi system app updates stop': 'pembaruan aplikasi sistem Xiaomi berhenti',
        'Xiaomi virtual SIM stops': 'SIM virtual Xiaomi berhenti',
        'YOYO assistant features may stop': 'fitur asisten YOYO mungkin berhenti',
        'YOYO suggestions stop': 'saran YOYO berhenti',
        'accessibility assistant features stop': 'fitur asisten aksesibilitas berhenti',
        'account and cloud sync stop, sign out first': 'sinkronisasi akun dan cloud berhenti, keluar dulu',
        'account password features stop': 'fitur kata sandi akun berhenti',
        'account sign-in stops, sign out first': 'masuk akun berhenti, keluar dulu',
        'aggressive background app killer': 'pembunuh aplikasi latar belakang yang agresif',
        'always-on display stops': 'always-on display berhenti',
        'antivirus and security features stop': 'fitur antivirus dan keamanan berhenti',
        'antivirus plugin support stops': 'dukungan plugin antivirus berhenti',
        'app lock protection stops': 'perlindungan kunci aplikasi berhenti',
        'applied Xperia themes may break': 'tema Xperia yang terpasang mungkin rusak',
        'audio recorder stops': 'perekam audio berhenti',
        'authentication services may stop': 'layanan autentikasi mungkin berhenti',
        'authenticator codes become unavailable; keep another sign-in method': 'kode authenticator menjadi tidak tersedia; simpan metode masuk lain',
        'back tap accessibility feature stops': 'fitur aksesibilitas ketuk belakang berhenti',
        'backup and migration stop': 'backup dan migrasi berhenti',
        'backup feature stops': 'fitur backup berhenti',
        'band pairing and health data sync stop': 'pairing band dan sinkronisasi data kesehatan berhenti',
        'bank e-money balance and QRIS stop': 'saldo e-money bank dan QRIS berhenti',
        'banking app, may need re-activation if restored': 'aplikasi perbankan, mungkin perlu aktivasi ulang jika dipulihkan',
        'banking/payment app, Samsung billing and payment methods stop': 'aplikasi perbankan/pembayaran, tagihan dan metode pembayaran Samsung berhenti',
        'banking/payment app, carrier account, recharge and payments stop': 'aplikasi perbankan/pembayaran, akun operator, isi ulang, dan pembayaran berhenti',
        'basic Nothing wallpapers may disappear': 'wallpaper dasar Nothing mungkin hilang',
        'battery / background management changes': 'perubahan pengelolaan baterai / latar belakang',
        'biometric payment authentication may stop': 'autentikasi pembayaran biometrik mungkin berhenti',
        'biometric settings may break': 'pengaturan biometrik mungkin rusak',
        'bundled keyboard, keep another keyboard first': 'keyboard bawaan, siapkan keyboard lain dulu',
        'call answering features stop': 'fitur menjawab panggilan berhenti',
        'call blocking / interception stops': 'pemblokiran / pencegatan panggilan berhenti',
        'call filtering and blocked-call log stop': 'penyaringan panggilan dan log panggilan terblokir berhenti',
        'call identification and blocking stop': 'identifikasi dan pemblokiran panggilan berhenti',
        'call redirection may stop': 'pengalihan panggilan mungkin berhenti',
        'call screening and translation stop': 'penyaringan dan terjemahan panggilan berhenti',
        'caller ID presentation stops': 'presentasi caller ID berhenti',
        'caller name presentation stops': 'presentasi nama penelepon berhenti',
        'camera photo preview may break': 'pratinjau foto kamera mungkin rusak',
        'card and wallet features stop': 'fitur kartu dan dompet berhenti',
        'carrier APN settings may not auto-update': 'pengaturan APN operator mungkin tidak ter-update otomatis',
        'carrier RCS / VoWiFi may stop': 'RCS / VoWiFi operator mungkin berhenti',
        'carrier SMS handling may change': 'penanganan SMS operator mungkin berubah',
        'carrier Wi-Fi connection stops': 'koneksi Wi-Fi operator berhenti',
        'carrier Wi-Fi provisioning may stop': 'provisioning Wi-Fi operator mungkin berhenti',
        'carrier account app, billing and plan management stop': 'aplikasi akun operator, tagihan, dan pengelolaan paket berhenti',
        'carrier location services may break': 'layanan lokasi operator mungkin rusak',
        'carrier login for Verizon apps may break': 'login operator untuk aplikasi Verizon mungkin rusak',
        'carrier provisioning / APN setup may stop': 'provisioning operator / pengaturan APN mungkin berhenti',
        'carrier security filter stops': 'filter keamanan operator berhenti',
        'carrier service features may stop': 'fitur layanan operator mungkin berhenti',
        'carrier settings and features stop': 'pengaturan dan fitur operator berhenti',
        'casting and cross-device connection may stop': 'casting dan koneksi antarperangkat mungkin berhenti',
        'cleaner and auto-start management stop': 'pengelolaan cleaner dan auto-start berhenti',
        'cleaner and manager features stop': 'fitur cleaner dan manager berhenti',
        'cleaner and manager widget stops': 'widget cleaner dan manager berhenti',
        'cleaner and security scan stop': 'cleaner dan pemindaian keamanan berhenti',
        'cloned apps and their data become unavailable': 'aplikasi kloning dan datanya menjadi tidak tersedia',
        'cloud and network synergy features stop': 'fitur sinergi cloud dan jaringan berhenti',
        'company device management stops': 'pengelolaan perangkat perusahaan berhenti',
        'competitive game, large downloaded data': 'game kompetitif, data unduhan besar',
        'competitive game; large downloaded data and account': 'game kompetitif; data unduhan besar dan akun',
        'custom Glyph ringtones stop': 'nada dering Glyph kustom berhenti',
        'data saver and privacy feature stops': 'fitur penghemat data dan privasi berhenti',
        'data transfer and migration stop': 'transfer data dan migrasi berhenti',
        'data transfer and phone cloning stop': 'transfer data dan kloning ponsel berhenti',
        'developer verification stops; restore if installs break': 'verifikasi developer berhenti; pulihkan jika instal rusak',
        'developer verification stops; restore if installs or updates break': 'verifikasi developer berhenti; pulihkan jika instal atau pembaruan rusak',
        'device health check and cleaner stop': 'cek kesehatan perangkat dan cleaner berhenti',
        'display enhancement stops': 'peningkatan tampilan berhenti',
        'documents stored in DocVault become unavailable': 'dokumen yang tersimpan di DocVault menjadi tidak tersedia',
        'dual-number carrier feature stops': 'fitur operator nomor ganda berhenti',
        'duplicate app accounts stop': 'akun aplikasi duplikat berhenti',
        'e-commerce and social app, account and cached data': 'aplikasi e-commerce dan sosial, akun dan data cache',
        'e-commerce app, account and cached data': 'aplikasi e-commerce, akun dan data cache',
        'e-commerce app, account, orders and cached data': 'aplikasi e-commerce, akun, pesanan, dan data cache',
        'e-commerce app, large cached/downloaded data': 'aplikasi e-commerce, data cache/unduhan besar',
        'e-commerce travel app, account and cached data': 'aplikasi travel e-commerce, akun dan data cache',
        'e-wallet and SPayLater stop': 'e-wallet dan SPayLater berhenti',
        'e-wallet and payments stop': 'e-wallet dan pembayaran berhenti',
        'e-wallet balance and payments stop': 'saldo e-wallet dan pembayaran berhenti',
        'e-wallet balance, QRIS and PayLater stop': 'saldo e-wallet, QRIS, dan PayLater berhenti',
        'e-wallet balance, QRIS and payments stop': 'saldo e-wallet, QRIS, dan pembayaran berhenti',
        'e-wallet, SPayLater and SPinjam stop': 'e-wallet, SPayLater, dan SPinjam berhenti',
        'electronic ID features stop': 'fitur ID elektronik berhenti',
        'emergency and disaster alerts stop': 'peringatan darurat dan bencana berhenti',
        'encrypted chat key verification stops': 'verifikasi kunci chat terenkripsi berhenti',
        'face unlock may stop working': 'buka kunci wajah mungkin berhenti bekerja',
        'face unlock stops': 'buka kunci wajah berhenti',
        'face unlock stops working': 'buka kunci wajah berhenti bekerja',
        'face unlock trust agent stops': 'trust agent buka kunci wajah berhenti',
        'family and parental control features stop': 'fitur keluarga dan kontrol orang tua berhenti',
        'family and parental controls stop': 'kontrol keluarga dan orang tua berhenti',
        'family care features stop': 'fitur perawatan keluarga berhenti',
        'family location and parental controls stop': 'lokasi keluarga dan kontrol orang tua berhenti',
        'family location sharing and parental controls stop': 'berbagi lokasi keluarga dan kontrol orang tua berhenti',
        'family location tracking stops': 'pelacakan lokasi keluarga berhenti',
        'family location, parental controls and safety alerts stop': 'lokasi keluarga, kontrol orang tua, dan peringatan keselamatan berhenti',
        'finance account app, sign in again if restored': 'aplikasi akun keuangan, masuk lagi jika dipulihkan',
        'finance and Pix payment account stops': 'akun keuangan dan pembayaran Pix berhenti',
        'find-device feature stops, sign out first': 'fitur cari perangkat berhenti, keluar dulu',
        'game booster and tuner features stop': 'fitur game booster dan tuner berhenti',
        'game booster features stop': 'fitur game booster berhenti',
        'game hub and booster features stop': 'fitur hub dan booster game berhenti',
        'game login and services stop': 'login dan layanan game berhenti',
        'game mode features stop': 'fitur mode game berhenti',
        'game overlay and keybind features stop': 'fitur overlay dan keybind game berhenti',
        'game space and booster features stop': 'fitur ruang game dan booster berhenti',
        'hardware test tools stop': 'alat tes hardware berhenti',
        'health account, consultations and medical history stop': 'akun kesehatan, konsultasi, dan riwayat medis berhenti',
        'health and account data features stop': 'fitur data kesehatan dan akun berhenti',
        'health app widget, health data display stops': 'widget aplikasi kesehatan, tampilan data kesehatan berhenti',
        'health app, Digital Wellbeing limits and usage history stop': 'aplikasi kesehatan, batas Digital Wellbeing, dan riwayat penggunaan berhenti',
        'health app, Galaxy Watch pairing and health sync setup stops': 'aplikasi kesehatan, pairing Galaxy Watch, dan pengaturan sinkronisasi kesehatan berhenti',
        'health app, Pixel Watch pairing and health sync stop': 'aplikasi kesehatan, pairing Pixel Watch, dan sinkronisasi kesehatan berhenti',
        'health app, Zen Mode wellbeing focus features stop': 'aplikasi kesehatan, fitur fokus kesejahteraan Zen Mode berhenti',
        'health app, fitness and sports activity records stop': 'aplikasi kesehatan, catatan aktivitas kebugaran dan olahraga berhenti',
        'health app, health account, records and sync stop': 'aplikasi kesehatan, akun kesehatan, catatan, dan sinkronisasi berhenti',
        'health app, health code needed for travel and venues stops': 'aplikasi kesehatan, kode kesehatan untuk perjalanan dan tempat berhenti',
        'health app, heart-rate measurements and history stop': 'aplikasi kesehatan, pengukuran detak jantung dan riwayat berhenti',
        'health app, work-life balance and wellbeing features stop': 'aplikasi kesehatan, fitur keseimbangan kerja-hidup dan kesejahteraan berhenti',
        'health data features stop': 'fitur data kesehatan berhenti',
        'insurance and device protection stop': 'asuransi dan perlindungan perangkat berhenti',
        'insurance and device protection support stops': 'dukungan asuransi dan perlindungan perangkat berhenti',
        'insurance and tech support subscription stop': 'langganan asuransi dan dukungan teknis berhenti',
        'large downloaded game data': 'data game unduhan besar',
        'learning app, Kindle library, purchases and reading progress stop': 'aplikasi belajar, perpustakaan Kindle, pembelian, dan progres membaca berhenti',
        'learning app, Samsung Kids learning setup stops': 'aplikasi belajar, pengaturan belajar Samsung Kids berhenti',
        'learning app, book library and reading progress stop': 'aplikasi belajar, perpustakaan buku dan progres membaca berhenti',
        'learning app, book library, purchases and reading progress stop': 'aplikasi belajar, perpustakaan buku, pembelian, dan progres membaca berhenti',
        'learning app, ebook library and reading progress stop': 'aplikasi belajar, perpustakaan ebook dan progres membaca berhenti',
        'learning app, kids mode and parental learning controls stop': 'aplikasi belajar, mode anak dan kontrol belajar orang tua berhenti',
        'learning app, novel library, account and reading progress stop': 'aplikasi belajar, perpustakaan novel, akun, dan progres membaca berhenti',
        'learning app, study account, courses and progress stop': 'aplikasi belajar, akun belajar, kursus, dan progres berhenti',
        'learning app, study notes and saved notebooks stop': 'aplikasi belajar, catatan belajar dan buku catatan tersimpan berhenti',
        'learning app, translation and downloaded languages stop': 'aplikasi belajar, terjemahan dan bahasa unduhan berhenti',
        'learning app, translation features stop': 'aplikasi belajar, fitur terjemahan berhenti',
        'learning app, word study and learning progress stop': 'aplikasi belajar, belajar kata dan progres belajar berhenti',
        'live translation may stop': 'terjemahan langsung mungkin berhenti',
        'live translation stops': 'terjemahan langsung berhenti',
        'loans, PayLater and installments stop; only for paid-off accounts': 'pinjaman, PayLater, dan cicilan berhenti; hanya untuk akun lunas',
        'local backup features stop': 'fitur backup lokal berhenti',
        'location features may stop': 'fitur lokasi mungkin berhenti',
        'location personalization features stop': 'fitur personalisasi lokasi berhenti',
        'locked apps become unlocked; unlock them yourself first': 'aplikasi terkunci menjadi terbuka; buka kuncinya sendiri dulu',
        'main antivirus, VPN and subscription stop': 'antivirus utama, VPN, dan langganan berhenti',
        'maps account and offline maps stop': 'akun peta dan peta offline berhenti',
        'membership and account benefits stop': 'keanggotaan dan manfaat akun berhenti',
        'membership card wallet stops': 'dompet kartu keanggotaan berhenti',
        'migration and backup features stop': 'fitur migrasi dan backup berhenti',
        'motion and health features stop': 'fitur gerak dan kesehatan berhenti',
        'nubia Cloud sync stops; sign out first if unsure': 'sinkronisasi nubia Cloud berhenti; keluar dulu jika ragu',
        'nubia account sign-in stops': 'masuk akun nubia berhenti',
        'nubia app notifications may stop': 'notifikasi aplikasi nubia mungkin berhenti',
        'nubia pay card stops': 'kartu nubia pay berhenti',
        'nubia payment features stop': 'fitur pembayaran nubia berhenti',
        'offline AI translation stops': 'terjemahan AI offline berhenti',
        'on-device intelligence features stop': 'fitur kecerdasan di perangkat berhenti',
        'online competitive game; account and coins': 'game kompetitif online; akun dan koin',
        'paid lessons and downloaded content stop': 'pelajaran berbayar dan konten unduhan berhenti',
        'paid themes and fonts may stop applying': 'tema dan font berbayar mungkin berhenti terpasang',
        'payment and UPI feature stops': 'fitur pembayaran dan UPI berhenti',
        'payment and region services may stop': 'layanan pembayaran dan region mungkin berhenti',
        'payment and transit wallet stops': 'dompet pembayaran dan transit berhenti',
        'payment and wallet feature stops': 'fitur pembayaran dan dompet berhenti',
        'payment app, account and bank cards stop': 'aplikasi pembayaran, akun, dan kartu bank berhenti',
        'payment app, account and large cached data': 'aplikasi pembayaran, akun, dan data cache besar',
        'payment app, carrier top-up and balance payments stop': 'aplikasi pembayaran, isi ulang operator, dan pembayaran saldo berhenti',
        'payment feature stops': 'fitur pembayaran berhenti',
        'payment services may stop': 'layanan pembayaran mungkin berhenti',
        'peek display notifications stop': 'notifikasi peek display berhenti',
        'performance and background management stop': 'pengelolaan performa dan latar belakang berhenti',
        'phone manager and security features stop': 'pengelola ponsel dan fitur keamanan berhenti',
        'phone manager security features stop': 'fitur keamanan pengelola ponsel berhenti',
        'photo editing stops': 'pengeditan foto berhenti',
        'prepaid balance, payments and activation stop': 'saldo prabayar, pembayaran, dan aktivasi berhenti',
        'private space feature and its data become unavailable': 'fitur ruang privat dan datanya menjadi tidak tersedia',
        'realme Find My Phone stops working': 'realme Find My Phone berhenti bekerja',
        'realme PaySa stops working': 'realme PaySa berhenti bekerja',
        'regional and carrier customization may stop': 'kustomisasi region dan operator mungkin berhenti',
        'remote support feature stops': 'fitur dukungan jarak jauh berhenti',
        'revoke in Settings first if possible': 'cabut di Pengaturan dulu jika bisa',
        'saved passwords may become unavailable': 'kata sandi tersimpan mungkin menjadi tidak tersedia',
        'screen readers may lose speech': 'pembaca layar mungkin kehilangan suara',
        'screen recording stops': 'perekaman layar berhenti',
        'screenshot features stop': 'fitur screenshot berhenti',
        'scrolling screenshot feature stops': 'fitur screenshot gulir berhenti',
        'secure payment screens may break': 'layar pembayaran aman mungkin rusak',
        'security and parental-control subscription stop': 'langganan keamanan dan kontrol orang tua berhenti',
        'sensitive content warnings stop': 'peringatan konten sensitif berhenti',
        'sharing feature stops': 'fitur berbagi berhenti',
        'sign-in for other AT&T apps may break': 'masuk untuk aplikasi AT&T lain mungkin rusak',
        'smart key shortcuts stop': 'pintasan tombol cerdas berhenti',
        'smart-home control stops': 'kontrol smart-home berhenti',
        'smart-home device account stops': 'akun perangkat smart-home berhenti',
        'social media AI assistant and glasses companion stop': 'asisten AI media sosial dan pendamping kacamata berhenti',
        'social media and calls stop, account and chat data': 'media sosial dan panggilan berhenti, akun dan data chat',
        'social media and search app with account, shopping and pay': 'aplikasi media sosial dan pencarian dengan akun, belanja, dan bayar',
        'social media and video calls stop, account and chat data': 'media sosial dan panggilan video berhenti, akun dan data chat',
        'social media and work calls stop, account and chat data': 'media sosial dan panggilan kerja berhenti, akun dan data chat',
        'social media app, account and large cached data': 'aplikasi media sosial, akun dan data cache besar',
        'social media app, large cached data': 'aplikasi media sosial, data cache besar',
        'social media app, large cached/downloaded data': 'aplikasi media sosial, data cache/unduhan besar',
        'social media app, large chat and media data': 'aplikasi media sosial, data chat dan media besar',
        'social media business chats and catalog stop': 'chat bisnis dan katalog media sosial berhenti',
        'social media community app, Samsung Members account and posts stop': 'aplikasi komunitas media sosial, akun dan postingan Samsung Members berhenti',
        'social media community app, account and cached data': 'aplikasi komunitas media sosial, akun dan data cache',
        'social media community app, large cached data': 'aplikasi komunitas media sosial, data cache besar',
        'social media contacts app, scanned business cards stop': 'aplikasi kontak media sosial, kartu nama hasil pindai berhenti',
        'social media contacts feature, VIP people features stop': 'fitur kontak media sosial, fitur orang VIP berhenti',
        'social media live-streaming features stop, account data': 'fitur live-streaming media sosial berhenti, data akun',
        'social media messaging stops; chat data stays in the app': 'pesan media sosial berhenti; data chat tetap di aplikasi',
        'social media service, Galaxy Friends features stop': 'layanan media sosial, fitur Galaxy Friends berhenti',
        'social media service, sharing and social features stop': 'layanan media sosial, fitur berbagi dan sosial berhenti',
        'social media short-video app, account and large cached data': 'aplikasi video pendek media sosial, akun dan data cache besar',
        'social media short-video service, account and cached data': 'layanan video pendek media sosial, akun dan data cache',
        'some Xiaomi apps update only via GetApps': 'beberapa aplikasi Xiaomi hanya update lewat GetApps',
        'spam call blocking stops': 'pemblokiran panggilan spam berhenti',
        'spam/fraud call blocking and security subscription stop': 'pemblokiran panggilan spam/penipuan dan langganan keamanan berhenti',
        'spam/scam call filtering and caller ID stop': 'penyaringan panggilan spam/scam dan caller ID berhenti',
        'stock YouTube Music, can be replaced with YouTube Music Morphe': 'YouTube Music bawaan, bisa diganti YouTube Music Morphe',
        'stock YouTube, can be replaced with YouTube Morphe': 'YouTube bawaan, bisa diganti YouTube Morphe',
        'stock calculator app': 'aplikasi kalkulator bawaan',
        'stock calendar app': 'aplikasi kalender bawaan',
        'stock calendar app, alarms and reminders stop': 'aplikasi kalender bawaan, alarm dan pengingat berhenti',
        'stock calendar stops': 'kalender bawaan berhenti',
        'stock camera app': 'aplikasi kamera bawaan',
        'stock camera stops': 'kamera bawaan berhenti',
        'stock email stops': 'email bawaan berhenti',
        'stock file manager app': 'aplikasi pengelola file bawaan',
        'stock file manager stops': 'pengelola file bawaan berhenti',
        'stock gallery stops': 'galeri bawaan berhenti',
        'stock music player stops': 'pemutar musik bawaan berhenti',
        'stock recorder app': 'aplikasi perekam bawaan',
        'streaming DRM may break': 'DRM streaming mungkin rusak',
        'stylus features stop': 'fitur stylus berhenti',
        'support and module diagnostics stop': 'diagnostik dukungan dan modul berhenti',
        'thermal / performance tuning changes': 'perubahan pengaturan termal / performa',
        'transit and payment account stops': 'akun transit dan pembayaran berhenti',
        'video creation stops': 'pembuatan video berhenti',
        'visual voicemail stops': 'voicemail visual berhenti',
        'vivo Cloud sync stops; sign out first if unsure': 'sinkronisasi vivo Cloud berhenti; keluar dulu jika ragu',
        'voice recorder and recordings access stop': 'perekam suara dan akses rekaman berhenti',
        'voice recorder stops': 'perekam suara berhenti',
        'voice unlock feature stops': 'fitur buka kunci suara berhenti',
        'voice wake-up stops': 'bangun dengan suara berhenti',
        'wallet cards stop working': 'kartu dompet berhenti bekerja',
        'wallet widget stops': 'widget dompet berhenti',
        'wallpaper picker may break': 'pemilih wallpaper mungkin rusak',
        'wallpaper picker stops': 'pemilih wallpaper berhenti',
        'wallpaper settings may break': 'pengaturan wallpaper mungkin rusak',
        'watch pairing and health data sync stop': 'pairing jam dan sinkronisasi data kesehatan berhenti',
        'weather feature stops': 'fitur cuaca berhenti',
        'weather widget may stop updating': 'widget cuaca mungkin berhenti ter-update',
    },
    "ko": {
        '3D camera feature stops': '3D 카메라 기능이 중단됩니다',
        'ACCESSIBILITY: Sound Amplifier stops; do not disable if anyone uses it': '접근성: Sound Amplifier가 중단됩니다. 사용하는 사람이 있으면 비활성화하지 마세요',
        'ACCESSIBILITY: Switch Access stops; do not disable if anyone uses it': '접근성: Switch Access가 중단됩니다. 사용하는 사람이 있으면 비활성화하지 마세요',
        'ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot': '계정 앱: 먼저 로그아웃하세요. 로그인 상태에서 비활성화하면 재부팅 후 활성화 안내가 반복될 수 있습니다',
        'AI assistant features may stop': 'AI 어시스턴트 기능이 중단될 수 있습니다',
        'AI assistant features stop': 'AI 어시스턴트 기능이 중단됩니다',
        'AI assistant settings stop': 'AI 어시스턴트 설정이 중단됩니다',
        'AI caption feature stops': 'AI 자막 기능이 중단됩니다',
        'AI character assistant stops': 'AI 캐릭터 어시스턴트가 중단됩니다',
        'AI content credentials stop': 'AI 콘텐츠 자격 증명이 중단됩니다',
        'AI image creation stops': 'AI 이미지 생성이 중단됩니다',
        'AI notes feature stops': 'AI 메모 기능이 중단됩니다',
        'AI search and suggestions stop': 'AI 검색 및 추천이 중단됩니다',
        'AI translation feature stops': 'AI 번역 기능이 중단됩니다',
        'AI translation stops': 'AI 번역이 중단됩니다',
        'AI vision features stop': 'AI 비전 기능이 중단됩니다',
        'AI voice assistant features stop': 'AI 음성 어시스턴트 기능이 중단됩니다',
        'ASUS config updates stop': 'ASUS 구성 업데이트가 중단됩니다',
        'ASUS local backup stops': 'ASUS 로컬 백업이 중단됩니다',
        'ASUS motion gestures stop': 'ASUS 모션 제스처가 중단됩니다',
        'ASUS sound effects stop': 'ASUS 사운드 효과가 중단됩니다',
        'ASUS system app updates stop': 'ASUS 시스템 앱 업데이트가 중단됩니다',
        'ASUS updater entry may break': 'ASUS 업데이터 항목이 깨질 수 있습니다',
        'AT&T account, billing and plan management stop': 'AT&T 계정, 청구 및 요금제 관리가 중단됩니다',
        'AT&T cloud backup and sync stop': 'AT&T 클라우드 백업 및 동기화가 중단됩니다',
        'Amazon account and smart-home setup stop': 'Amazon 계정 및 스마트홈 설정이 중단됩니다',
        'App Vault; sign out of Mi Account first, Home screen settings may crash': 'App Vault; 먼저 Mi 계정에서 로그아웃하세요. 홈 화면 설정이 충돌할 수 있습니다',
        'Auto Blocker protection stops': 'Auto Blocker 보호가 중단됩니다',
        'BlueLM AI assistant stops': 'BlueLM AI 어시스턴트가 중단됩니다',
        'CMF Watch connection and health sync stop': 'CMF Watch 연결 및 건강 동기화가 중단됩니다',
        'Cricket account management and payments stop': 'Cricket 계정 관리 및 결제가 중단됩니다',
        'Digital Secure scans and alerts stop': 'Digital Secure 검사 및 알림이 중단됩니다',
        'Dual Messenger second accounts stop': 'Dual Messenger 두 번째 계정이 중단됩니다',
        'EasyShare file transfer stops': 'EasyShare 파일 전송이 중단됩니다',
        'Emopa assistant features stop': 'Emopa 어시스턴트 기능이 중단됩니다',
        'Emopa overlay features stop': 'Emopa 오버레이 기능이 중단됩니다',
        'Essential AI features may stop': 'Essential AI 기능이 중단될 수 있습니다',
        'Essential Key captures, notes and reminders stop': 'Essential Key 캡처, 메모 및 알림이 중단됩니다',
        'Essential voice recording and AI summaries stop': 'Essential 음성 녹음 및 AI 요약이 중단됩니다',
        'Exchange email stops': 'Exchange 이메일이 중단됩니다',
        'FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone': '할부 앱: 완납 후 제공업체가 해제했을 때만 비활성화하세요. 등록 중 비활성화하면 휴대폰이 잠길 수 있습니다',
        'FINANCING app: only disable after fully paid off and released': '할부 앱: 완납 및 해제 후에만 비활성화하세요',
        'FINANCING lock: only disable after fully paid off and released': '할부 잠금: 완납 및 해제 후에만 비활성화하세요',
        'FM radio stops': 'FM 라디오가 중단됩니다',
        'FeliCa payment services stop': 'FeliCa 결제 서비스가 중단됩니다',
        'FeliCa payment settings stop': 'FeliCa 결제 설정이 중단됩니다',
        'FeliCa payments stop': 'FeliCa 결제가 중단됩니다',
        'FinShell payment features stop': 'FinShell 결제 기능이 중단됩니다',
        'Fios account management stops': 'Fios 계정 관리가 중단됩니다',
        'Galaxy AI features stop': 'Galaxy AI 기능이 중단됩니다',
        'Galaxy AI speech and translation stop': 'Galaxy AI 음성 및 번역이 중단됩니다',
        'Galaxy AI vision features stop': 'Galaxy AI 비전 기능이 중단됩니다',
        'Game Genie in-game overlay stops': 'Game Genie 인게임 오버레이가 중단됩니다',
        'GetApps system-app updates stop': 'GetApps 시스템 앱 업데이트가 중단됩니다',
        'Glyph light notifications may stop': 'Glyph 표시등 알림이 중단될 수 있습니다',
        'Google Wallet tap-to-pay stops': 'Google Wallet 탭 결제가 중단됩니다',
        'Google config updates stop': 'Google 구성 업데이트가 중단됩니다',
        'HeyTap Cloud sync stops; sign out first if unsure': 'HeyTap Cloud 동기화가 중단됩니다. 확실하지 않으면 먼저 로그아웃하세요',
        'Home screen layout setup may break after data clear': '데이터 삭제 후 홈 화면 레이아웃 설정이 깨질 수 있습니다',
        'Honor AI assistant stops': 'Honor AI 어시스턴트가 중단됩니다',
        'Honor Cloud sync stops': 'Honor Cloud 동기화가 중단됩니다',
        'Honor Cloud sync stops, sign out first': 'Honor Cloud 동기화가 중단됩니다. 먼저 로그아웃하세요',
        'Honor Connect control stops': 'Honor Connect 제어가 중단됩니다',
        'Honor Share file transfer stops': 'Honor Share 파일 전송이 중단됩니다',
        'Honor app notifications may stop': 'Honor 앱 알림이 중단될 수 있습니다',
        'Honor contacts sync stops': 'Honor 연락처 동기화가 중단됩니다',
        'Honor local backup stops': 'Honor 로컬 백업이 중단됩니다',
        'Honor payment cards stop working': 'Honor 결제 카드가 작동을 멈춥니다',
        'Huawei app notifications may stop': 'Huawei 앱 알림이 중단될 수 있습니다',
        'Huawei payment cards stop working': 'Huawei 결제 카드가 작동을 멈춥니다',
        'Huawei payment feature stops': 'Huawei 결제 기능이 중단됩니다',
        'Indosat account, balance/quota and package purchase stop': 'Indosat 계정, 잔액/데이터 및 패키지 구매가 중단됩니다',
        'LG account sign-in stops': 'LG 계정 로그인이 중단됩니다',
        'LG backup stops': 'LG 백업이 중단됩니다',
        'LG cloud sync stops': 'LG 클라우드 동기화가 중단됩니다',
        'Lenovo account sign-in stops, sign out first': 'Lenovo 계정 로그인이 중단됩니다. 먼저 로그아웃하세요',
        'Lenovo cloud sync stops, sign out first': 'Lenovo 클라우드 동기화가 중단됩니다. 먼저 로그아웃하세요',
        'Live Transcribe accessibility captions stop': 'Live Transcribe 접근성 자막이 중단됩니다',
        'MI Vault / App Vault assistant stops; sign out of Mi Account first': 'MI Vault / App Vault 어시스턴트가 중단됩니다. 먼저 Mi 계정에서 로그아웃하세요',
        'Magic Ring device connection stops': 'Magic Ring 기기 연결이 중단됩니다',
        'Meta app installs and updates may fail': 'Meta 앱 설치 및 업데이트가 실패할 수 있습니다',
        'Meta app services may break': 'Meta 앱 서비스가 깨질 수 있습니다',
        'Meta app updates may fail': 'Meta 앱 업데이트가 실패할 수 있습니다',
        'Metro account, payments and plan changes stop': 'Metro 계정, 결제 및 요금제 변경이 중단됩니다',
        'Mi Cloud sync may break; sign out of Mi Account first': 'Mi Cloud 동기화가 깨질 수 있습니다. 먼저 Mi 계정에서 로그아웃하세요',
        'Mi Ditto accessibility dictation stops': 'Mi Ditto 접근성 받아쓰기가 중단됩니다',
        'Mi Drive cloud files become unavailable': 'Mi Drive 클라우드 파일을 사용할 수 없게 됩니다',
        'Mi Home smart devices stop working': 'Mi Home 스마트 기기가 작동을 멈춥니다',
        'Mi Mail account and mail sync stop': 'Mi Mail 계정 및 메일 동기화가 중단됩니다',
        'Mi Pass cards become unavailable': 'Mi Pass 카드를 사용할 수 없게 됩니다',
        'Mi Pay management stops': 'Mi Pay 관리가 중단됩니다',
        'Mi Pay stops working': 'Mi Pay가 작동을 멈춥니다',
        'Mi RCS messaging may stop': 'Mi RCS 메시징이 중단될 수 있습니다',
        'Mi Roaming virtual SIM stops': 'Mi Roaming 가상 SIM이 중단됩니다',
        'Mi Share file transfer stops': 'Mi Share 파일 전송이 중단됩니다',
        'Mi Wallet NFC bank and transit cards stop': 'Mi Wallet NFC 은행 및 교통 카드가 중단됩니다',
        'Mi Wallet payment features stop': 'Mi Wallet 결제 기능이 중단됩니다',
        'Moto Actions and Moto Display settings stop': 'Moto Actions 및 Moto Display 설정이 중단됩니다',
        'Moto Secure tools stop': 'Moto Secure 도구가 중단됩니다',
        'Moto flashlight gesture may stop': 'Moto 손전등 제스처가 중단될 수 있습니다',
        'Motorola parameter updates stop': 'Motorola 매개변수 업데이트가 중단됩니다',
        'My OPPO account screens may break': 'My OPPO 계정 화면이 깨질 수 있습니다',
        'NFC payment secure-element service stops': 'NFC 결제 보안 요소 서비스가 중단됩니다',
        'Nokia app notifications may stop': 'Nokia 앱 알림이 중단될 수 있습니다',
        'Nothing Account sign-in and Essential features may stop': 'Nothing 계정 로그인 및 Essential 기능이 중단될 수 있습니다',
        'Nothing Widgets may break when switching dark / light mode': '다크/라이트 모드 전환 시 Nothing Widgets가 깨질 수 있습니다',
        'Nothing account / push service may stop': 'Nothing 계정/푸시 서비스가 중단될 수 있습니다',
        'Nothing earbuds / CMF Watch connection and health sync stop': 'Nothing 이어버드 / CMF Watch 연결 및 건강 동기화가 중단됩니다',
        'Nothing home screen widgets and Glyph progress stop': 'Nothing 홈 화면 위젯 및 Glyph 진행 표시가 중단됩니다',
        'Nothing wallpaper studio stops': 'Nothing 배경화면 스튜디오가 중단됩니다',
        'Now Brief and smart suggestions stop': 'Now Brief 및 스마트 추천이 중단됩니다',
        'O2 VoLTE and Wi-Fi calling may stop on O2': 'O2에서 O2 VoLTE 및 Wi-Fi 통화가 중단될 수 있습니다',
        'OEM app notifications may stop': 'OEM 앱 알림이 중단될 수 있습니다',
        'OPPO Cloud sync stops; sign out first if unsure': 'OPPO Cloud 동기화가 중단됩니다. 확실하지 않으면 먼저 로그아웃하세요',
        'OPPO POS payment service stops': 'OPPO POS 결제 서비스가 중단됩니다',
        'OPPO Pay stops working': 'OPPO Pay가 작동을 멈춥니다',
        'Oppo Share file transfer stops': 'Oppo Share 파일 전송이 중단됩니다',
        'Orange account and services stop': 'Orange 계정 및 서비스가 중단됩니다',
        'Orange account, bills and plan management stop': 'Orange 계정, 청구 및 요금제 관리가 중단됩니다',
        'Orange email account stops': 'Orange 이메일 계정이 중단됩니다',
        'Pixel Stand features stop': 'Pixel Stand 기능이 중단됩니다',
        'Play Protect scanning may stop': 'Play Protect 검사가 중단될 수 있습니다',
        'Ready For PC connection stops': 'Ready For PC 연결이 중단됩니다',
        'SIM Toolkit carrier menu stops': 'SIM Toolkit 통신사 메뉴가 중단됩니다',
        'SIM activation may stop': 'SIM 활성화가 중단될 수 있습니다',
        'Samsung Cloud sync may stop': 'Samsung Cloud 동기화가 중단될 수 있습니다',
        'Samsung Cloud sync stops; sign out first if unsure': 'Samsung Cloud 동기화가 중단됩니다. 확실하지 않으면 먼저 로그아웃하세요',
        'Samsung Pass autofill stops': 'Samsung Pass 자동 입력이 중단됩니다',
        'Samsung Pass passwords become unavailable': 'Samsung Pass 비밀번호를 사용할 수 없게 됩니다',
        'Samsung Pay framework stops': 'Samsung Pay 프레임워크가 중단됩니다',
        'Samsung Pay stops working': 'Samsung Pay가 작동을 멈춥니다',
        'Samsung account, Care+ and offers stop': 'Samsung 계정, Care+ 및 혜택이 중단됩니다',
        'Samsung app notifications may stop': 'Samsung 앱 알림이 중단될 수 있습니다',
        'Samsung carrier config / CSC updates may stop': 'Samsung 통신사 구성 / CSC 업데이트가 중단될 수 있습니다',
        'Secure Folder becomes unavailable': '보안 폴더를 사용할 수 없게 됩니다',
        'Settings search broke on some versions': '일부 버전에서 설정 검색이 깨졌습니다',
        'Settings search may break': '설정 검색이 깨질 수 있습니다',
        'Smartfren account, data packages and credit stop': 'Smartfren 계정, 데이터 패키지 및 크레딧이 중단됩니다',
        'Sosh account access stops': 'Sosh 계정 접근이 중단됩니다',
        'Sprint account and bill payment stop': 'Sprint 계정 및 청구서 결제가 중단됩니다',
        'Sprint cloud account hub stops': 'Sprint 클라우드 계정 허브가 중단됩니다',
        'Sprint cloud backup stops': 'Sprint 클라우드 백업이 중단됩니다',
        'T-Mobile account and billing stop': 'T-Mobile 계정 및 청구가 중단됩니다',
        'T-Mobile account, bill pay and Scam Shield stop': 'T-Mobile 계정, 청구서 결제 및 Scam Shield가 중단됩니다',
        'Telkomsel account, credit/data purchase and bill payment stop': 'Telkomsel 계정, 크레딧/데이터 구매 및 청구서 결제가 중단됩니다',
        'Transsion system app updates stop': 'Transsion 시스템 앱 업데이트가 중단됩니다',
        'UICC payment features stop': 'UICC 결제 기능이 중단됩니다',
        'UScellular account, billing and upgrades stop': 'UScellular 계정, 청구 및 업그레이드가 중단됩니다',
        'UnionPay NFC payment may break': 'UnionPay NFC 결제가 깨질 수 있습니다',
        'Verizon Cloud backup and sync stop; uploaded files stay in your account': 'Verizon Cloud 백업 및 동기화가 중단됩니다. 업로드한 파일은 계정에 남아 있습니다',
        'Verizon Protect / Digital Secure scans and alerts stop': 'Verizon Protect / Digital Secure 검사 및 알림이 중단됩니다',
        'Verizon account, billing and plan management stop': 'Verizon 계정, 청구 및 요금제 관리가 중단됩니다',
        'Verizon activation and account services may break': 'Verizon 활성화 및 계정 서비스가 깨질 수 있습니다',
        'Verizon business account management stops': 'Verizon 비즈니스 계정 관리가 중단됩니다',
        'Verizon home network management stops': 'Verizon 홈 네트워크 관리가 중단됩니다',
        'Verizon media backup/sync may stop': 'Verizon 미디어 백업/동기화가 중단될 수 있습니다',
        'Verizon single sign-on login may break': 'Verizon 통합 로그인이 깨질 수 있습니다',
        'Verizon texting stops; set another default SMS app first': 'Verizon 문자 메시지가 중단됩니다. 먼저 다른 기본 SMS 앱을 설정하세요',
        'Visible account, payment and eSIM activation stop': 'Visible 계정, 결제 및 eSIM 활성화가 중단됩니다',
        'Vodafone account and usage management stop': 'Vodafone 계정 및 사용량 관리가 중단됩니다',
        'Vodafone account management stops': 'Vodafone 계정 관리가 중단됩니다',
        'Vodafone account, bills and roaming stop': 'Vodafone 계정, 청구 및 로밍이 중단됩니다',
        'Vodafone account, bills and top-ups stop': 'Vodafone 계정, 청구 및 충전이 중단됩니다',
        'Vodafone contract, bills and top-ups stop': 'Vodafone 계약, 청구 및 충전이 중단됩니다',
        'WPS documents and account features stop': 'WPS 문서 및 계정 기능이 중단됩니다',
        'WPS documents stop opening with this app': '이 앱으로 WPS 문서가 열리지 않게 됩니다',
        'Wallet FeliCa payment integration stops': 'Wallet FeliCa 결제 연동이 중단됩니다',
        'XL account, quota, package activation and bill payment stop': 'XL 계정, 데이터, 패키지 활성화 및 청구서 결제가 중단됩니다',
        'Xbox account, subscription and cloud saves stop': 'Xbox 계정, 구독 및 클라우드 저장이 중단됩니다',
        'Xiaomi VIP account features stop': 'Xiaomi VIP 계정 기능이 중단됩니다',
        'Xiaomi app install checks may fail': 'Xiaomi 앱 설치 검사가 실패할 수 있습니다',
        'Xiaomi carrier config updates may stop': 'Xiaomi 통신사 구성 업데이트가 중단될 수 있습니다',
        'Xiaomi in-app payment may break': 'Xiaomi 인앱 결제가 깨질 수 있습니다',
        'Xiaomi password autofill stops': 'Xiaomi 비밀번호 자동 입력이 중단됩니다',
        'Xiaomi payment service stops': 'Xiaomi 결제 서비스가 중단됩니다',
        'Xiaomi push notifications may stop': 'Xiaomi 푸시 알림이 중단될 수 있습니다',
        'Xiaomi search and swipe-up search stop': 'Xiaomi 검색 및 위로 밀어 검색이 중단됩니다',
        'Xiaomi system app updates stop': 'Xiaomi 시스템 앱 업데이트가 중단됩니다',
        'Xiaomi virtual SIM stops': 'Xiaomi 가상 SIM이 중단됩니다',
        'YOYO assistant features may stop': 'YOYO 어시스턴트 기능이 중단될 수 있습니다',
        'YOYO suggestions stop': 'YOYO 추천이 중단됩니다',
        'accessibility assistant features stop': '접근성 어시스턴트 기능이 중단됩니다',
        'account and cloud sync stop, sign out first': '계정 및 클라우드 동기화가 중단됩니다. 먼저 로그아웃하세요',
        'account password features stop': '계정 비밀번호 기능이 중단됩니다',
        'account sign-in stops, sign out first': '계정 로그인이 중단됩니다. 먼저 로그아웃하세요',
        'aggressive background app killer': '공격적인 백그라운드 앱 종료 도구입니다',
        'always-on display stops': '항상 켜진 디스플레이가 중단됩니다',
        'antivirus and security features stop': '백신 및 보안 기능이 중단됩니다',
        'antivirus plugin support stops': '백신 플러그인 지원이 중단됩니다',
        'app lock protection stops': '앱 잠금 보호가 중단됩니다',
        'applied Xperia themes may break': '적용된 Xperia 테마가 깨질 수 있습니다',
        'audio recorder stops': '오디오 녹음기가 중단됩니다',
        'authentication services may stop': '인증 서비스가 중단될 수 있습니다',
        'authenticator codes become unavailable; keep another sign-in method': '인증 코드를 사용할 수 없게 됩니다. 다른 로그인 방법을 유지하세요',
        'back tap accessibility feature stops': '뒤로 두드리기 접근성 기능이 중단됩니다',
        'backup and migration stop': '백업 및 마이그레이션이 중단됩니다',
        'backup feature stops': '백업 기능이 중단됩니다',
        'band pairing and health data sync stop': '밴드 페어링 및 건강 데이터 동기화가 중단됩니다',
        'bank e-money balance and QRIS stop': '은행 전자화폐 잔액 및 QRIS가 중단됩니다',
        'banking app, may need re-activation if restored': '은행 앱, 복원 시 재활성화가 필요할 수 있습니다',
        'banking/payment app, Samsung billing and payment methods stop': '은행/결제 앱, Samsung 청구 및 결제 수단이 중단됩니다',
        'banking/payment app, carrier account, recharge and payments stop': '은행/결제 앱, 통신사 계정, 충전 및 결제가 중단됩니다',
        'basic Nothing wallpapers may disappear': '기본 Nothing 배경화면이 사라질 수 있습니다',
        'battery / background management changes': '배터리/백그라운드 관리가 변경됩니다',
        'biometric payment authentication may stop': '생체 결제 인증이 중단될 수 있습니다',
        'biometric settings may break': '생체 설정이 깨질 수 있습니다',
        'bundled keyboard, keep another keyboard first': '기본 키보드입니다. 먼저 다른 키보드를 준비하세요',
        'call answering features stop': '전화 받기 기능이 중단됩니다',
        'call blocking / interception stops': '전화 차단/가로채기가 중단됩니다',
        'call filtering and blocked-call log stop': '전화 필터링 및 차단된 통화 기록이 중단됩니다',
        'call identification and blocking stop': '전화 식별 및 차단이 중단됩니다',
        'call redirection may stop': '전화 전환이 중단될 수 있습니다',
        'call screening and translation stop': '전화 스크리닝 및 번역이 중단됩니다',
        'caller ID presentation stops': '발신자 ID 표시가 중단됩니다',
        'caller name presentation stops': '발신자 이름 표시가 중단됩니다',
        'camera photo preview may break': '카메라 사진 미리보기가 깨질 수 있습니다',
        'card and wallet features stop': '카드 및 지갑 기능이 중단됩니다',
        'carrier APN settings may not auto-update': '통신사 APN 설정이 자동 업데이트되지 않을 수 있습니다',
        'carrier RCS / VoWiFi may stop': '통신사 RCS / VoWiFi가 중단될 수 있습니다',
        'carrier SMS handling may change': '통신사 SMS 처리가 변경될 수 있습니다',
        'carrier Wi-Fi connection stops': '통신사 Wi-Fi 연결이 중단됩니다',
        'carrier Wi-Fi provisioning may stop': '통신사 Wi-Fi 프로비저닝이 중단될 수 있습니다',
        'carrier account app, billing and plan management stop': '통신사 계정 앱, 청구 및 요금제 관리가 중단됩니다',
        'carrier location services may break': '통신사 위치 서비스가 깨질 수 있습니다',
        'carrier login for Verizon apps may break': 'Verizon 앱용 통신사 로그인이 깨질 수 있습니다',
        'carrier provisioning / APN setup may stop': '통신사 프로비저닝 / APN 설정이 중단될 수 있습니다',
        'carrier security filter stops': '통신사 보안 필터가 중단됩니다',
        'carrier service features may stop': '통신사 서비스 기능이 중단될 수 있습니다',
        'carrier settings and features stop': '통신사 설정 및 기능이 중단됩니다',
        'casting and cross-device connection may stop': '캐스팅 및 기기 간 연결이 중단될 수 있습니다',
        'cleaner and auto-start management stop': '클리너 및 자동 시작 관리가 중단됩니다',
        'cleaner and manager features stop': '클리너 및 매니저 기능이 중단됩니다',
        'cleaner and manager widget stops': '클리너 및 매니저 위젯이 중단됩니다',
        'cleaner and security scan stop': '클리너 및 보안 검사가 중단됩니다',
        'cloned apps and their data become unavailable': '복제 앱과 그 데이터를 사용할 수 없게 됩니다',
        'cloud and network synergy features stop': '클라우드 및 네트워크 시너지 기능이 중단됩니다',
        'company device management stops': '회사 기기 관리가 중단됩니다',
        'competitive game, large downloaded data': '경쟁 게임, 대용량 다운로드 데이터',
        'competitive game; large downloaded data and account': '경쟁 게임; 대용량 다운로드 데이터 및 계정',
        'custom Glyph ringtones stop': '사용자 지정 Glyph 벨소리가 중단됩니다',
        'data saver and privacy feature stops': '데이터 절약 및 개인정보 기능이 중단됩니다',
        'data transfer and migration stop': '데이터 전송 및 마이그레이션이 중단됩니다',
        'data transfer and phone cloning stop': '데이터 전송 및 휴대폰 복제가 중단됩니다',
        'developer verification stops; restore if installs break': '개발자 확인이 중단됩니다. 설치가 깨지면 복원하세요',
        'developer verification stops; restore if installs or updates break': '개발자 확인이 중단됩니다. 설치나 업데이트가 깨지면 복원하세요',
        'device health check and cleaner stop': '기기 상태 검사 및 클리너가 중단됩니다',
        'display enhancement stops': '디스플레이 향상이 중단됩니다',
        'documents stored in DocVault become unavailable': 'DocVault에 저장된 문서를 사용할 수 없게 됩니다',
        'dual-number carrier feature stops': '이중 번호 통신사 기능이 중단됩니다',
        'duplicate app accounts stop': '중복 앱 계정이 중단됩니다',
        'e-commerce and social app, account and cached data': '전자상거래 및 소셜 앱, 계정 및 캐시 데이터',
        'e-commerce app, account and cached data': '전자상거래 앱, 계정 및 캐시 데이터',
        'e-commerce app, account, orders and cached data': '전자상거래 앱, 계정, 주문 및 캐시 데이터',
        'e-commerce app, large cached/downloaded data': '전자상거래 앱, 대용량 캐시/다운로드 데이터',
        'e-commerce travel app, account and cached data': '전자상거래 여행 앱, 계정 및 캐시 데이터',
        'e-wallet and SPayLater stop': '전자지갑 및 SPayLater가 중단됩니다',
        'e-wallet and payments stop': '전자지갑 및 결제가 중단됩니다',
        'e-wallet balance and payments stop': '전자지갑 잔액 및 결제가 중단됩니다',
        'e-wallet balance, QRIS and PayLater stop': '전자지갑 잔액, QRIS 및 PayLater가 중단됩니다',
        'e-wallet balance, QRIS and payments stop': '전자지갑 잔액, QRIS 및 결제가 중단됩니다',
        'e-wallet, SPayLater and SPinjam stop': '전자지갑, SPayLater 및 SPinjam이 중단됩니다',
        'electronic ID features stop': '전자 ID 기능이 중단됩니다',
        'emergency and disaster alerts stop': '긴급 및 재난 알림이 중단됩니다',
        'encrypted chat key verification stops': '암호화된 채팅 키 확인이 중단됩니다',
        'face unlock may stop working': '얼굴 잠금 해제가 작동을 멈출 수 있습니다',
        'face unlock stops': '얼굴 잠금 해제가 중단됩니다',
        'face unlock stops working': '얼굴 잠금 해제가 작동을 멈춥니다',
        'face unlock trust agent stops': '얼굴 잠금 해제 신뢰 에이전트가 중단됩니다',
        'family and parental control features stop': '가족 및 자녀 보호 기능이 중단됩니다',
        'family and parental controls stop': '가족 및 자녀 보호가 중단됩니다',
        'family care features stop': '가족 케어 기능이 중단됩니다',
        'family location and parental controls stop': '가족 위치 및 자녀 보호가 중단됩니다',
        'family location sharing and parental controls stop': '가족 위치 공유 및 자녀 보호가 중단됩니다',
        'family location tracking stops': '가족 위치 추적이 중단됩니다',
        'family location, parental controls and safety alerts stop': '가족 위치, 자녀 보호 및 안전 알림이 중단됩니다',
        'finance account app, sign in again if restored': '금융 계정 앱, 복원 시 다시 로그인하세요',
        'finance and Pix payment account stops': '금융 및 Pix 결제 계정이 중단됩니다',
        'find-device feature stops, sign out first': '기기 찾기 기능이 중단됩니다. 먼저 로그아웃하세요',
        'game booster and tuner features stop': '게임 부스터 및 튜너 기능이 중단됩니다',
        'game booster features stop': '게임 부스터 기능이 중단됩니다',
        'game hub and booster features stop': '게임 허브 및 부스터 기능이 중단됩니다',
        'game login and services stop': '게임 로그인 및 서비스가 중단됩니다',
        'game mode features stop': '게임 모드 기능이 중단됩니다',
        'game overlay and keybind features stop': '게임 오버레이 및 키 바인딩 기능이 중단됩니다',
        'game space and booster features stop': '게임 스페이스 및 부스터 기능이 중단됩니다',
        'hardware test tools stop': '하드웨어 테스트 도구가 중단됩니다',
        'health account, consultations and medical history stop': '건강 계정, 상담 및 진료 기록이 중단됩니다',
        'health and account data features stop': '건강 및 계정 데이터 기능이 중단됩니다',
        'health app widget, health data display stops': '건강 앱 위젯, 건강 데이터 표시가 중단됩니다',
        'health app, Digital Wellbeing limits and usage history stop': '건강 앱, Digital Wellbeing 제한 및 사용 기록이 중단됩니다',
        'health app, Galaxy Watch pairing and health sync setup stops': '건강 앱, Galaxy Watch 페어링 및 건강 동기화 설정이 중단됩니다',
        'health app, Pixel Watch pairing and health sync stop': '건강 앱, Pixel Watch 페어링 및 건강 동기화가 중단됩니다',
        'health app, Zen Mode wellbeing focus features stop': '건강 앱, Zen Mode 웰빙 집중 기능이 중단됩니다',
        'health app, fitness and sports activity records stop': '건강 앱, 피트니스 및 스포츠 활동 기록이 중단됩니다',
        'health app, health account, records and sync stop': '건강 앱, 건강 계정, 기록 및 동기화가 중단됩니다',
        'health app, health code needed for travel and venues stops': '건강 앱, 여행 및 시설 출입에 필요한 건강 코드가 중단됩니다',
        'health app, heart-rate measurements and history stop': '건강 앱, 심박수 측정 및 기록이 중단됩니다',
        'health app, work-life balance and wellbeing features stop': '건강 앱, 일과 삶의 균형 및 웰빙 기능이 중단됩니다',
        'health data features stop': '건강 데이터 기능이 중단됩니다',
        'insurance and device protection stop': '보험 및 기기 보호가 중단됩니다',
        'insurance and device protection support stops': '보험 및 기기 보호 지원이 중단됩니다',
        'insurance and tech support subscription stop': '보험 및 기술 지원 구독이 중단됩니다',
        'large downloaded game data': '대용량 다운로드 게임 데이터',
        'learning app, Kindle library, purchases and reading progress stop': '학습 앱, Kindle 라이브러리, 구매 및 읽기 진행 상황이 중단됩니다',
        'learning app, Samsung Kids learning setup stops': '학습 앱, Samsung Kids 학습 설정이 중단됩니다',
        'learning app, book library and reading progress stop': '학습 앱, 도서 라이브러리 및 읽기 진행 상황이 중단됩니다',
        'learning app, book library, purchases and reading progress stop': '학습 앱, 도서 라이브러리, 구매 및 읽기 진행 상황이 중단됩니다',
        'learning app, ebook library and reading progress stop': '학습 앱, 전자책 라이브러리 및 읽기 진행 상황이 중단됩니다',
        'learning app, kids mode and parental learning controls stop': '학습 앱, 키즈 모드 및 자녀 학습 제어가 중단됩니다',
        'learning app, novel library, account and reading progress stop': '학습 앱, 소설 라이브러리, 계정 및 읽기 진행 상황이 중단됩니다',
        'learning app, study account, courses and progress stop': '학습 앱, 학습 계정, 강좌 및 진행 상황이 중단됩니다',
        'learning app, study notes and saved notebooks stop': '학습 앱, 학습 노트 및 저장된 노트북이 중단됩니다',
        'learning app, translation and downloaded languages stop': '학습 앱, 번역 및 다운로드한 언어가 중단됩니다',
        'learning app, translation features stop': '학습 앱, 번역 기능이 중단됩니다',
        'learning app, word study and learning progress stop': '학습 앱, 단어 학습 및 학습 진행 상황이 중단됩니다',
        'live translation may stop': '실시간 번역이 중단될 수 있습니다',
        'live translation stops': '실시간 번역이 중단됩니다',
        'loans, PayLater and installments stop; only for paid-off accounts': '대출, PayLater 및 할부가 중단됩니다. 완납한 계정만 해당',
        'local backup features stop': '로컬 백업 기능이 중단됩니다',
        'location features may stop': '위치 기능이 중단될 수 있습니다',
        'location personalization features stop': '위치 개인화 기능이 중단됩니다',
        'locked apps become unlocked; unlock them yourself first': '잠긴 앱의 잠금이 풀립니다. 먼저 직접 잠금을 해제하세요',
        'main antivirus, VPN and subscription stop': '주요 백신, VPN 및 구독이 중단됩니다',
        'maps account and offline maps stop': '지도 계정 및 오프라인 지도가 중단됩니다',
        'membership and account benefits stop': '멤버십 및 계정 혜택이 중단됩니다',
        'membership card wallet stops': '멤버십 카드 지갑이 중단됩니다',
        'migration and backup features stop': '마이그레이션 및 백업 기능이 중단됩니다',
        'motion and health features stop': '모션 및 건강 기능이 중단됩니다',
        'nubia Cloud sync stops; sign out first if unsure': 'nubia Cloud 동기화가 중단됩니다. 확실하지 않으면 먼저 로그아웃하세요',
        'nubia account sign-in stops': 'nubia 계정 로그인이 중단됩니다',
        'nubia app notifications may stop': 'nubia 앱 알림이 중단될 수 있습니다',
        'nubia pay card stops': 'nubia pay 카드가 중단됩니다',
        'nubia payment features stop': 'nubia 결제 기능이 중단됩니다',
        'offline AI translation stops': '오프라인 AI 번역이 중단됩니다',
        'on-device intelligence features stop': '온디바이스 인텔리전스 기능이 중단됩니다',
        'online competitive game; account and coins': '온라인 경쟁 게임; 계정 및 코인',
        'paid lessons and downloaded content stop': '유료 강의 및 다운로드 콘텐츠가 중단됩니다',
        'paid themes and fonts may stop applying': '유료 테마 및 글꼴이 적용되지 않을 수 있습니다',
        'payment and UPI feature stops': '결제 및 UPI 기능이 중단됩니다',
        'payment and region services may stop': '결제 및 지역 서비스가 중단될 수 있습니다',
        'payment and transit wallet stops': '결제 및 교통 지갑이 중단됩니다',
        'payment and wallet feature stops': '결제 및 지갑 기능이 중단됩니다',
        'payment app, account and bank cards stop': '결제 앱, 계정 및 은행 카드가 중단됩니다',
        'payment app, account and large cached data': '결제 앱, 계정 및 대용량 캐시 데이터',
        'payment app, carrier top-up and balance payments stop': '결제 앱, 통신사 충전 및 잔액 결제가 중단됩니다',
        'payment feature stops': '결제 기능이 중단됩니다',
        'payment services may stop': '결제 서비스가 중단될 수 있습니다',
        'peek display notifications stop': 'peek 디스플레이 알림이 중단됩니다',
        'performance and background management stop': '성능 및 백그라운드 관리가 중단됩니다',
        'phone manager and security features stop': '휴대폰 매니저 및 보안 기능이 중단됩니다',
        'phone manager security features stop': '휴대폰 매니저 보안 기능이 중단됩니다',
        'photo editing stops': '사진 편집이 중단됩니다',
        'prepaid balance, payments and activation stop': '선불 잔액, 결제 및 활성화가 중단됩니다',
        'private space feature and its data become unavailable': '프라이빗 스페이스 기능과 그 데이터를 사용할 수 없게 됩니다',
        'realme Find My Phone stops working': 'realme Find My Phone이 작동을 멈춥니다',
        'realme PaySa stops working': 'realme PaySa가 작동을 멈춥니다',
        'regional and carrier customization may stop': '지역 및 통신사 사용자 지정이 중단될 수 있습니다',
        'remote support feature stops': '원격 지원 기능이 중단됩니다',
        'revoke in Settings first if possible': '가능하면 먼저 설정에서 취소하세요',
        'saved passwords may become unavailable': '저장된 비밀번호를 사용할 수 없게 될 수 있습니다',
        'screen readers may lose speech': '스크린 리더의 음성이 사라질 수 있습니다',
        'screen recording stops': '화면 녹화가 중단됩니다',
        'screenshot features stop': '스크린샷 기능이 중단됩니다',
        'scrolling screenshot feature stops': '스크롤 스크린샷 기능이 중단됩니다',
        'secure payment screens may break': '보안 결제 화면이 깨질 수 있습니다',
        'security and parental-control subscription stop': '보안 및 자녀 보호 구독이 중단됩니다',
        'sensitive content warnings stop': '민감한 콘텐츠 경고가 중단됩니다',
        'sharing feature stops': '공유 기능이 중단됩니다',
        'sign-in for other AT&T apps may break': '다른 AT&T 앱 로그인이 깨질 수 있습니다',
        'smart key shortcuts stop': '스마트 키 단축키가 중단됩니다',
        'smart-home control stops': '스마트홈 제어가 중단됩니다',
        'smart-home device account stops': '스마트홈 기기 계정이 중단됩니다',
        'social media AI assistant and glasses companion stop': '소셜 미디어 AI 어시스턴트 및 안경 컴패니언이 중단됩니다',
        'social media and calls stop, account and chat data': '소셜 미디어 및 통화가 중단됩니다. 계정 및 채팅 데이터',
        'social media and search app with account, shopping and pay': '계정, 쇼핑 및 결제가 있는 소셜 미디어 및 검색 앱',
        'social media and video calls stop, account and chat data': '소셜 미디어 및 영상 통화가 중단됩니다. 계정 및 채팅 데이터',
        'social media and work calls stop, account and chat data': '소셜 미디어 및 업무 통화가 중단됩니다. 계정 및 채팅 데이터',
        'social media app, account and large cached data': '소셜 미디어 앱, 계정 및 대용량 캐시 데이터',
        'social media app, large cached data': '소셜 미디어 앱, 대용량 캐시 데이터',
        'social media app, large cached/downloaded data': '소셜 미디어 앱, 대용량 캐시/다운로드 데이터',
        'social media app, large chat and media data': '소셜 미디어 앱, 대용량 채팅 및 미디어 데이터',
        'social media business chats and catalog stop': '소셜 미디어 비즈니스 채팅 및 카탈로그가 중단됩니다',
        'social media community app, Samsung Members account and posts stop': '소셜 미디어 커뮤니티 앱, Samsung Members 계정 및 게시물이 중단됩니다',
        'social media community app, account and cached data': '소셜 미디어 커뮤니티 앱, 계정 및 캐시 데이터',
        'social media community app, large cached data': '소셜 미디어 커뮤니티 앱, 대용량 캐시 데이터',
        'social media contacts app, scanned business cards stop': '소셜 미디어 연락처 앱, 스캔한 명함이 중단됩니다',
        'social media contacts feature, VIP people features stop': '소셜 미디어 연락처 기능, VIP 인물 기능이 중단됩니다',
        'social media live-streaming features stop, account data': '소셜 미디어 라이브 스트리밍 기능이 중단됩니다. 계정 데이터',
        'social media messaging stops; chat data stays in the app': '소셜 미디어 메시징이 중단됩니다. 채팅 데이터는 앱에 남아 있습니다',
        'social media service, Galaxy Friends features stop': '소셜 미디어 서비스, Galaxy Friends 기능이 중단됩니다',
        'social media service, sharing and social features stop': '소셜 미디어 서비스, 공유 및 소셜 기능이 중단됩니다',
        'social media short-video app, account and large cached data': '소셜 미디어 숏폼 동영상 앱, 계정 및 대용량 캐시 데이터',
        'social media short-video service, account and cached data': '소셜 미디어 숏폼 동영상 서비스, 계정 및 캐시 데이터',
        'some Xiaomi apps update only via GetApps': '일부 Xiaomi 앱은 GetApps를 통해서만 업데이트됩니다',
        'spam call blocking stops': '스팸 전화 차단이 중단됩니다',
        'spam/fraud call blocking and security subscription stop': '스팸/사기 전화 차단 및 보안 구독이 중단됩니다',
        'spam/scam call filtering and caller ID stop': '스팸/스캠 전화 필터링 및 발신자 ID가 중단됩니다',
        'stock YouTube Music, can be replaced with YouTube Music Morphe': '기본 YouTube Music, YouTube Music Morphe로 교체할 수 있습니다',
        'stock YouTube, can be replaced with YouTube Morphe': '기본 YouTube, YouTube Morphe로 교체할 수 있습니다',
        'stock calculator app': '기본 계산기 앱',
        'stock calendar app': '기본 캘린더 앱',
        'stock calendar app, alarms and reminders stop': '기본 캘린더 앱, 알람 및 알림이 중단됩니다',
        'stock calendar stops': '기본 캘린더가 중단됩니다',
        'stock camera app': '기본 카메라 앱',
        'stock camera stops': '기본 카메라가 중단됩니다',
        'stock email stops': '기본 이메일이 중단됩니다',
        'stock file manager app': '기본 파일 매니저 앱',
        'stock file manager stops': '기본 파일 매니저가 중단됩니다',
        'stock gallery stops': '기본 갤러리가 중단됩니다',
        'stock music player stops': '기본 음악 플레이어가 중단됩니다',
        'stock recorder app': '기본 녹음기 앱',
        'streaming DRM may break': '스트리밍 DRM이 깨질 수 있습니다',
        'stylus features stop': '스타일러스 기능이 중단됩니다',
        'support and module diagnostics stop': '지원 및 모듈 진단이 중단됩니다',
        'thermal / performance tuning changes': '발열/성능 튜닝이 변경됩니다',
        'transit and payment account stops': '교통 및 결제 계정이 중단됩니다',
        'video creation stops': '동영상 제작이 중단됩니다',
        'visual voicemail stops': '비주얼 음성 사서함이 중단됩니다',
        'vivo Cloud sync stops; sign out first if unsure': 'vivo Cloud 동기화가 중단됩니다. 확실하지 않으면 먼저 로그아웃하세요',
        'voice recorder and recordings access stop': '음성 녹음기 및 녹음 접근이 중단됩니다',
        'voice recorder stops': '음성 녹음기가 중단됩니다',
        'voice unlock feature stops': '음성 잠금 해제 기능이 중단됩니다',
        'voice wake-up stops': '음성 깨우기가 중단됩니다',
        'wallet cards stop working': '지갑 카드가 작동을 멈춥니다',
        'wallet widget stops': '지갑 위젯이 중단됩니다',
        'wallpaper picker may break': '배경화면 선택기가 깨질 수 있습니다',
        'wallpaper picker stops': '배경화면 선택기가 중단됩니다',
        'wallpaper settings may break': '배경화면 설정이 깨질 수 있습니다',
        'watch pairing and health data sync stop': '워치 페어링 및 건강 데이터 동기화가 중단됩니다',
        'weather feature stops': '날씨 기능이 중단됩니다',
        'weather widget may stop updating': '날씨 위젯 업데이트가 중단될 수 있습니다',
    },
    "ja": {
        '3D camera feature stops': '3Dカメラ機能が停止します',
        'ACCESSIBILITY: Sound Amplifier stops; do not disable if anyone uses it': 'アクセシビリティ: Sound Amplifierが停止します。使用している人がいる場合は無効化しないでください',
        'ACCESSIBILITY: Switch Access stops; do not disable if anyone uses it': 'アクセシビリティ: Switch Accessが停止します。使用している人がいる場合は無効化しないでください',
        'ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot': 'アカウントアプリ: 先にサインアウトしてください。サインイン中に無効化すると、再起動後にアクティベーションのプロンプトが繰り返し表示される場合があります',
        'AI assistant features may stop': 'AIアシスタント機能が停止する場合があります',
        'AI assistant features stop': 'AIアシスタント機能が停止します',
        'AI assistant settings stop': 'AIアシスタント設定が停止します',
        'AI caption feature stops': 'AI字幕機能が停止します',
        'AI character assistant stops': 'AIキャラクターアシスタントが停止します',
        'AI content credentials stop': 'AIコンテンツ認証情報が停止します',
        'AI image creation stops': 'AI画像作成が停止します',
        'AI notes feature stops': 'AIメモ機能が停止します',
        'AI search and suggestions stop': 'AI検索と提案が停止します',
        'AI translation feature stops': 'AI翻訳機能が停止します',
        'AI translation stops': 'AI翻訳が停止します',
        'AI vision features stop': 'AIビジョン機能が停止します',
        'AI voice assistant features stop': 'AI音声アシスタント機能が停止します',
        'ASUS config updates stop': 'ASUS設定の更新が停止します',
        'ASUS local backup stops': 'ASUSローカルバックアップが停止します',
        'ASUS motion gestures stop': 'ASUSモーションジェスチャーが停止します',
        'ASUS sound effects stop': 'ASUSサウンドエフェクトが停止します',
        'ASUS system app updates stop': 'ASUSシステムアプリの更新が停止します',
        'ASUS updater entry may break': 'ASUSアップデーターの項目が壊れる場合があります',
        'AT&T account, billing and plan management stop': 'AT&Tのアカウント、請求、プラン管理が停止します',
        'AT&T cloud backup and sync stop': 'AT&Tクラウドのバックアップと同期が停止します',
        'Amazon account and smart-home setup stop': 'Amazonアカウントとスマートホームの設定が停止します',
        'App Vault; sign out of Mi Account first, Home screen settings may crash': 'App Vault。先にMi Accountからサインアウトしてください。ホーム画面設定がクラッシュする場合があります',
        'Auto Blocker protection stops': 'Auto Blocker保護が停止します',
        'BlueLM AI assistant stops': 'BlueLM AIアシスタントが停止します',
        'CMF Watch connection and health sync stop': 'CMF Watchの接続と健康データ同期が停止します',
        'Cricket account management and payments stop': 'Cricketのアカウント管理と支払いが停止します',
        'Digital Secure scans and alerts stop': 'Digital Secureのスキャンとアラートが停止します',
        'Dual Messenger second accounts stop': 'Dual Messengerの2つ目のアカウントが停止します',
        'EasyShare file transfer stops': 'EasyShareのファイル転送が停止します',
        'Emopa assistant features stop': 'Emopaアシスタント機能が停止します',
        'Emopa overlay features stop': 'Emopaオーバーレイ機能が停止します',
        'Essential AI features may stop': 'Essential AI機能が停止する場合があります',
        'Essential Key captures, notes and reminders stop': 'Essential Keyのキャプチャ、メモ、リマインダーが停止します',
        'Essential voice recording and AI summaries stop': 'Essentialの音声録音とAI要約が停止します',
        'Exchange email stops': 'Exchangeメールが停止します',
        'FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone': '分割払いアプリ: 完済し、提供元から解除された後にのみ無効化してください。登録中に無効化すると電話がロックされる場合があります',
        'FINANCING app: only disable after fully paid off and released': '分割払いアプリ: 完済し、解除された後にのみ無効化してください',
        'FINANCING lock: only disable after fully paid off and released': '分割払いロック: 完済し、解除された後にのみ無効化してください',
        'FM radio stops': 'FMラジオが停止します',
        'FeliCa payment services stop': 'FeliCa決済サービスが停止します',
        'FeliCa payment settings stop': 'FeliCa決済設定が停止します',
        'FeliCa payments stop': 'FeliCa決済が停止します',
        'FinShell payment features stop': 'FinShell決済機能が停止します',
        'Fios account management stops': 'Fiosのアカウント管理が停止します',
        'Galaxy AI features stop': 'Galaxy AI機能が停止します',
        'Galaxy AI speech and translation stop': 'Galaxy AIの音声と翻訳が停止します',
        'Galaxy AI vision features stop': 'Galaxy AIビジョン機能が停止します',
        'Game Genie in-game overlay stops': 'Game Genieのゲーム内オーバーレイが停止します',
        'GetApps system-app updates stop': 'GetAppsのシステムアプリ更新が停止します',
        'Glyph light notifications may stop': 'Glyphライト通知が停止する場合があります',
        'Google Wallet tap-to-pay stops': 'Google Walletのタップ決済が停止します',
        'Google config updates stop': 'Google設定の更新が停止します',
        'HeyTap Cloud sync stops; sign out first if unsure': 'HeyTap Cloud同期が停止します。不安な場合は先にサインアウトしてください',
        'Home screen layout setup may break after data clear': 'データ消去後にホーム画面レイアウト設定が壊れる場合があります',
        'Honor AI assistant stops': 'Honor AIアシスタントが停止します',
        'Honor Cloud sync stops': 'Honor Cloud同期が停止します',
        'Honor Cloud sync stops, sign out first': 'Honor Cloud同期が停止します。先にサインアウトしてください',
        'Honor Connect control stops': 'Honor Connectコントロールが停止します',
        'Honor Share file transfer stops': 'Honor Shareのファイル転送が停止します',
        'Honor app notifications may stop': 'Honorアプリの通知が停止する場合があります',
        'Honor contacts sync stops': 'Honor連絡先同期が停止します',
        'Honor local backup stops': 'Honorローカルバックアップが停止します',
        'Honor payment cards stop working': 'Honor決済カードが使えなくなります',
        'Huawei app notifications may stop': 'Huaweiアプリの通知が停止する場合があります',
        'Huawei payment cards stop working': 'Huawei決済カードが使えなくなります',
        'Huawei payment feature stops': 'Huawei決済機能が停止します',
        'Indosat account, balance/quota and package purchase stop': 'Indosatのアカウント、残高/クォータ、パッケージ購入が停止します',
        'LG account sign-in stops': 'LGアカウントのサインインが停止します',
        'LG backup stops': 'LGバックアップが停止します',
        'LG cloud sync stops': 'LGクラウド同期が停止します',
        'Lenovo account sign-in stops, sign out first': 'Lenovoアカウントのサインインが停止します。先にサインアウトしてください',
        'Lenovo cloud sync stops, sign out first': 'Lenovoクラウド同期が停止します。先にサインアウトしてください',
        'Live Transcribe accessibility captions stop': 'Live Transcribeのアクセシビリティ字幕が停止します',
        'MI Vault / App Vault assistant stops; sign out of Mi Account first': 'MI Vault / App Vaultアシスタントが停止します。先にMi Accountからサインアウトしてください',
        'Magic Ring device connection stops': 'Magic Ringのデバイス接続が停止します',
        'Meta app installs and updates may fail': 'Metaアプリのインストールと更新が失敗する場合があります',
        'Meta app services may break': 'Metaアプリサービスが壊れる場合があります',
        'Meta app updates may fail': 'Metaアプリの更新が失敗する場合があります',
        'Metro account, payments and plan changes stop': 'Metroのアカウント、支払い、プラン変更が停止します',
        'Mi Cloud sync may break; sign out of Mi Account first': 'Mi Cloud同期が壊れる場合があります。先にMi Accountからサインアウトしてください',
        'Mi Ditto accessibility dictation stops': 'Mi Dittoのアクセシビリティ音声入力が停止します',
        'Mi Drive cloud files become unavailable': 'Mi Driveのクラウドファイルが利用できなくなります',
        'Mi Home smart devices stop working': 'Mi Homeのスマートデバイスが使えなくなります',
        'Mi Mail account and mail sync stop': 'Mi Mailのアカウントとメール同期が停止します',
        'Mi Pass cards become unavailable': 'Mi Passカードが利用できなくなります',
        'Mi Pay management stops': 'Mi Pay管理が停止します',
        'Mi Pay stops working': 'Mi Payが使えなくなります',
        'Mi RCS messaging may stop': 'Mi RCSメッセージが停止する場合があります',
        'Mi Roaming virtual SIM stops': 'Mi RoamingバーチャルSIMが停止します',
        'Mi Share file transfer stops': 'Mi Shareのファイル転送が停止します',
        'Mi Wallet NFC bank and transit cards stop': 'Mi WalletのNFC銀行カードと交通カードが停止します',
        'Mi Wallet payment features stop': 'Mi Wallet決済機能が停止します',
        'Moto Actions and Moto Display settings stop': 'Moto ActionsとMoto Display設定が停止します',
        'Moto Secure tools stop': 'Moto Secureツールが停止します',
        'Moto flashlight gesture may stop': 'Motoの懐中電灯ジェスチャーが停止する場合があります',
        'Motorola parameter updates stop': 'Motorolaパラメーター更新が停止します',
        'My OPPO account screens may break': 'My OPPOアカウント画面が壊れる場合があります',
        'NFC payment secure-element service stops': 'NFC決済セキュアエレメントサービスが停止します',
        'Nokia app notifications may stop': 'Nokiaアプリの通知が停止する場合があります',
        'Nothing Account sign-in and Essential features may stop': 'Nothing AccountのサインインとEssential機能が停止する場合があります',
        'Nothing Widgets may break when switching dark / light mode': 'Nothing Widgetsがダーク/ライトモード切替時に壊れる場合があります',
        'Nothing account / push service may stop': 'Nothingアカウント/プッシュサービスが停止する場合があります',
        'Nothing earbuds / CMF Watch connection and health sync stop': 'Nothingイヤホン/CMF Watchの接続と健康データ同期が停止します',
        'Nothing home screen widgets and Glyph progress stop': 'Nothingのホーム画面ウィジェットとGlyphプログレスが停止します',
        'Nothing wallpaper studio stops': 'Nothing壁紙スタジオが停止します',
        'Now Brief and smart suggestions stop': 'Now Briefとスマート提案が停止します',
        'O2 VoLTE and Wi-Fi calling may stop on O2': 'O2でO2のVoLTEとWi-Fi通話が停止する場合があります',
        'OEM app notifications may stop': 'OEMアプリの通知が停止する場合があります',
        'OPPO Cloud sync stops; sign out first if unsure': 'OPPO Cloud同期が停止します。不安な場合は先にサインアウトしてください',
        'OPPO POS payment service stops': 'OPPO POS決済サービスが停止します',
        'OPPO Pay stops working': 'OPPO Payが使えなくなります',
        'Oppo Share file transfer stops': 'Oppo Shareのファイル転送が停止します',
        'Orange account and services stop': 'Orangeのアカウントとサービスが停止します',
        'Orange account, bills and plan management stop': 'Orangeのアカウント、請求、プラン管理が停止します',
        'Orange email account stops': 'Orangeメールアカウントが停止します',
        'Pixel Stand features stop': 'Pixel Stand機能が停止します',
        'Play Protect scanning may stop': 'Play Protectスキャンが停止する場合があります',
        'Ready For PC connection stops': 'Ready ForのPC接続が停止します',
        'SIM Toolkit carrier menu stops': 'SIM Toolkitのキャリアメニューが停止します',
        'SIM activation may stop': 'SIMアクティベーションが停止する場合があります',
        'Samsung Cloud sync may stop': 'Samsung Cloud同期が停止する場合があります',
        'Samsung Cloud sync stops; sign out first if unsure': 'Samsung Cloud同期が停止します。不安な場合は先にサインアウトしてください',
        'Samsung Pass autofill stops': 'Samsung Passの自動入力が停止します',
        'Samsung Pass passwords become unavailable': 'Samsung Passのパスワードが利用できなくなります',
        'Samsung Pay framework stops': 'Samsung Payフレームワークが停止します',
        'Samsung Pay stops working': 'Samsung Payが使えなくなります',
        'Samsung account, Care+ and offers stop': 'Samsungアカウント、Care+、オファーが停止します',
        'Samsung app notifications may stop': 'Samsungアプリの通知が停止する場合があります',
        'Samsung carrier config / CSC updates may stop': 'Samsungキャリア設定/CSC更新が停止する場合があります',
        'Secure Folder becomes unavailable': 'Secure Folderが利用できなくなります',
        'Settings search broke on some versions': '一部のバージョンで設定検索が壊れました',
        'Settings search may break': '設定検索が壊れる場合があります',
        'Smartfren account, data packages and credit stop': 'Smartfrenのアカウント、データパッケージ、残高が停止します',
        'Sosh account access stops': 'Soshアカウントへのアクセスが停止します',
        'Sprint account and bill payment stop': 'Sprintのアカウントと請求支払いが停止します',
        'Sprint cloud account hub stops': 'Sprintクラウドのアカウントハブが停止します',
        'Sprint cloud backup stops': 'Sprintクラウドバックアップが停止します',
        'T-Mobile account and billing stop': 'T-Mobileのアカウントと請求が停止します',
        'T-Mobile account, bill pay and Scam Shield stop': 'T-Mobileのアカウント、請求支払い、Scam Shieldが停止します',
        'Telkomsel account, credit/data purchase and bill payment stop': 'Telkomselのアカウント、残高/データ購入、請求支払いが停止します',
        'Transsion system app updates stop': 'Transsionのシステムアプリ更新が停止します',
        'UICC payment features stop': 'UICC決済機能が停止します',
        'UScellular account, billing and upgrades stop': 'UScellularのアカウント、請求、アップグレードが停止します',
        'UnionPay NFC payment may break': 'UnionPay NFC決済が壊れる場合があります',
        'Verizon Cloud backup and sync stop; uploaded files stay in your account': 'Verizon Cloudのバックアップと同期が停止します。アップロード済みファイルはアカウントに残ります',
        'Verizon Protect / Digital Secure scans and alerts stop': 'Verizon Protect / Digital Secureのスキャンとアラートが停止します',
        'Verizon account, billing and plan management stop': 'Verizonのアカウント、請求、プラン管理が停止します',
        'Verizon activation and account services may break': 'Verizonのアクティベーションとアカウントサービスが壊れる場合があります',
        'Verizon business account management stops': 'Verizonビジネスアカウント管理が停止します',
        'Verizon home network management stops': 'Verizonホームネットワーク管理が停止します',
        'Verizon media backup/sync may stop': 'Verizonメディアのバックアップ/同期が停止する場合があります',
        'Verizon single sign-on login may break': 'Verizonシングルサインオンのログインが壊れる場合があります',
        'Verizon texting stops; set another default SMS app first': 'Verizonのテキストメッセージが停止します。先に別のデフォルトSMSアプリを設定してください',
        'Visible account, payment and eSIM activation stop': 'Visibleのアカウント、支払い、eSIMアクティベーションが停止します',
        'Vodafone account and usage management stop': 'Vodafoneのアカウントと利用状況管理が停止します',
        'Vodafone account management stops': 'Vodafoneアカウント管理が停止します',
        'Vodafone account, bills and roaming stop': 'Vodafoneのアカウント、請求、ローミングが停止します',
        'Vodafone account, bills and top-ups stop': 'Vodafoneのアカウント、請求、チャージが停止します',
        'Vodafone contract, bills and top-ups stop': 'Vodafoneの契約、請求、チャージが停止します',
        'WPS documents and account features stop': 'WPSドキュメントとアカウント機能が停止します',
        'WPS documents stop opening with this app': 'このアプリでWPSドキュメントが開けなくなります',
        'Wallet FeliCa payment integration stops': 'WalletのFeliCa決済連携が停止します',
        'XL account, quota, package activation and bill payment stop': 'XLのアカウント、クォータ、パッケージ有効化、請求支払いが停止します',
        'Xbox account, subscription and cloud saves stop': 'Xboxのアカウント、サブスクリプション、クラウドセーブが停止します',
        'Xiaomi VIP account features stop': 'Xiaomi VIPアカウント機能が停止します',
        'Xiaomi app install checks may fail': 'Xiaomiアプリのインストールチェックが失敗する場合があります',
        'Xiaomi carrier config updates may stop': 'Xiaomiキャリア設定の更新が停止する場合があります',
        'Xiaomi in-app payment may break': 'Xiaomiアプリ内決済が壊れる場合があります',
        'Xiaomi password autofill stops': 'Xiaomiパスワード自動入力が停止します',
        'Xiaomi payment service stops': 'Xiaomi決済サービスが停止します',
        'Xiaomi push notifications may stop': 'Xiaomiプッシュ通知が停止する場合があります',
        'Xiaomi search and swipe-up search stop': 'Xiaomi検索とスワイプアップ検索が停止します',
        'Xiaomi system app updates stop': 'Xiaomiシステムアプリの更新が停止します',
        'Xiaomi virtual SIM stops': 'XiaomiバーチャルSIMが停止します',
        'YOYO assistant features may stop': 'YOYOアシスタント機能が停止する場合があります',
        'YOYO suggestions stop': 'YOYOの提案が停止します',
        'accessibility assistant features stop': 'アクセシビリティアシスタント機能が停止します',
        'account and cloud sync stop, sign out first': 'アカウントとクラウド同期が停止します。先にサインアウトしてください',
        'account password features stop': 'アカウントパスワード機能が停止します',
        'account sign-in stops, sign out first': 'アカウントのサインインが停止します。先にサインアウトしてください',
        'aggressive background app killer': '強力なバックグラウンドアプリキラー',
        'always-on display stops': '常時表示が停止します',
        'antivirus and security features stop': 'ウイルス対策とセキュリティ機能が停止します',
        'antivirus plugin support stops': 'ウイルス対策プラグインのサポートが停止します',
        'app lock protection stops': 'アプリロック保護が停止します',
        'applied Xperia themes may break': '適用中のXperiaテーマが壊れる場合があります',
        'audio recorder stops': 'オーディオレコーダーが停止します',
        'authentication services may stop': '認証サービスが停止する場合があります',
        'authenticator codes become unavailable; keep another sign-in method': '認証コードが利用できなくなります。別のサインイン方法を用意してください',
        'back tap accessibility feature stops': '背面タップのアクセシビリティ機能が停止します',
        'backup and migration stop': 'バックアップと移行が停止します',
        'backup feature stops': 'バックアップ機能が停止します',
        'band pairing and health data sync stop': 'バンドのペアリングと健康データ同期が停止します',
        'bank e-money balance and QRIS stop': '銀行の電子マネー残高とQRISが停止します',
        'banking app, may need re-activation if restored': '銀行アプリ。復元時に再アクティベーションが必要な場合があります',
        'banking/payment app, Samsung billing and payment methods stop': '銀行/決済アプリ。Samsungの請求と支払い方法が停止します',
        'banking/payment app, carrier account, recharge and payments stop': '銀行/決済アプリ。キャリアアカウント、チャージ、支払いが停止します',
        'basic Nothing wallpapers may disappear': '基本のNothing壁紙が消える場合があります',
        'battery / background management changes': 'バッテリー/バックグラウンド管理が変わります',
        'biometric payment authentication may stop': '生体認証による決済認証が停止する場合があります',
        'biometric settings may break': '生体認証設定が壊れる場合があります',
        'bundled keyboard, keep another keyboard first': '付属キーボード。先に別のキーボードを用意してください',
        'call answering features stop': '通話応答機能が停止します',
        'call blocking / interception stops': '着信ブロック/遮断が停止します',
        'call filtering and blocked-call log stop': '通話フィルタリングとブロック済み通話ログが停止します',
        'call identification and blocking stop': '通話の識別とブロックが停止します',
        'call redirection may stop': '通話転送が停止する場合があります',
        'call screening and translation stop': '通話スクリーニングと翻訳が停止します',
        'caller ID presentation stops': '発信者ID表示が停止します',
        'caller name presentation stops': '発信者名表示が停止します',
        'camera photo preview may break': 'カメラの写真プレビューが壊れる場合があります',
        'card and wallet features stop': 'カードとウォレット機能が停止します',
        'carrier APN settings may not auto-update': 'キャリアAPN設定が自動更新されない場合があります',
        'carrier RCS / VoWiFi may stop': 'キャリアRCS/VoWiFiが停止する場合があります',
        'carrier SMS handling may change': 'キャリアSMSの処理が変わる場合があります',
        'carrier Wi-Fi connection stops': 'キャリアWi-Fi接続が停止します',
        'carrier Wi-Fi provisioning may stop': 'キャリアWi-Fiプロビジョニングが停止する場合があります',
        'carrier account app, billing and plan management stop': 'キャリアアカウントアプリ。請求とプラン管理が停止します',
        'carrier location services may break': 'キャリア位置情報サービスが壊れる場合があります',
        'carrier login for Verizon apps may break': 'Verizonアプリへのキャリアログインが壊れる場合があります',
        'carrier provisioning / APN setup may stop': 'キャリアプロビジョニング/APN設定が停止する場合があります',
        'carrier security filter stops': 'キャリアセキュリティフィルターが停止します',
        'carrier service features may stop': 'キャリアサービス機能が停止する場合があります',
        'carrier settings and features stop': 'キャリア設定と機能が停止します',
        'casting and cross-device connection may stop': 'キャストとデバイス間接続が停止する場合があります',
        'cleaner and auto-start management stop': 'クリーナーと自動起動管理が停止します',
        'cleaner and manager features stop': 'クリーナーとマネージャー機能が停止します',
        'cleaner and manager widget stops': 'クリーナーとマネージャーのウィジェットが停止します',
        'cleaner and security scan stop': 'クリーナーとセキュリティスキャンが停止します',
        'cloned apps and their data become unavailable': '複製アプリとそのデータが利用できなくなります',
        'cloud and network synergy features stop': 'クラウドとネットワーク連携機能が停止します',
        'company device management stops': '会社のデバイス管理が停止します',
        'competitive game, large downloaded data': '対戦ゲーム。大きなダウンロードデータ',
        'competitive game; large downloaded data and account': '対戦ゲーム。大きなダウンロードデータとアカウント',
        'custom Glyph ringtones stop': 'カスタムGlyph着信音が停止します',
        'data saver and privacy feature stops': 'データセーバーとプライバシー機能が停止します',
        'data transfer and migration stop': 'データ転送と移行が停止します',
        'data transfer and phone cloning stop': 'データ転送と電話のクローンが停止します',
        'developer verification stops; restore if installs break': '開発者検証が停止します。インストールが壊れたら復元してください',
        'developer verification stops; restore if installs or updates break': '開発者検証が停止します。インストールや更新が壊れたら復元してください',
        'device health check and cleaner stop': 'デバイスの健康チェックとクリーナーが停止します',
        'display enhancement stops': 'ディスプレイ拡張が停止します',
        'documents stored in DocVault become unavailable': 'DocVaultに保存したドキュメントが利用できなくなります',
        'dual-number carrier feature stops': 'デュアル番号のキャリア機能が停止します',
        'duplicate app accounts stop': 'アプリの複製アカウントが停止します',
        'e-commerce and social app, account and cached data': 'ECとSNSアプリ。アカウントとキャッシュデータ',
        'e-commerce app, account and cached data': 'ECアプリ。アカウントとキャッシュデータ',
        'e-commerce app, account, orders and cached data': 'ECアプリ。アカウント、注文、キャッシュデータ',
        'e-commerce app, large cached/downloaded data': 'ECアプリ。大きなキャッシュ/ダウンロードデータ',
        'e-commerce travel app, account and cached data': 'EC旅行アプリ。アカウントとキャッシュデータ',
        'e-wallet and SPayLater stop': '電子ウォレットとSPayLaterが停止します',
        'e-wallet and payments stop': '電子ウォレットと支払いが停止します',
        'e-wallet balance and payments stop': '電子ウォレット残高と支払いが停止します',
        'e-wallet balance, QRIS and PayLater stop': '電子ウォレット残高、QRIS、PayLaterが停止します',
        'e-wallet balance, QRIS and payments stop': '電子ウォレット残高、QRIS、支払いが停止します',
        'e-wallet, SPayLater and SPinjam stop': '電子ウォレット、SPayLater、SPinjamが停止します',
        'electronic ID features stop': '電子ID機能が停止します',
        'emergency and disaster alerts stop': '緊急・災害アラートが停止します',
        'encrypted chat key verification stops': '暗号化チャットの鍵検証が停止します',
        'face unlock may stop working': '顔認証ロック解除が使えなくなる場合があります',
        'face unlock stops': '顔認証ロック解除が停止します',
        'face unlock stops working': '顔認証ロック解除が使えなくなります',
        'face unlock trust agent stops': '顔認証ロック解除のトラストエージェントが停止します',
        'family and parental control features stop': '家族とペアレンタルコントロール機能が停止します',
        'family and parental controls stop': '家族とペアレンタルコントロールが停止します',
        'family care features stop': '家族ケア機能が停止します',
        'family location and parental controls stop': '家族の位置情報とペアレンタルコントロールが停止します',
        'family location sharing and parental controls stop': '家族の位置共有とペアレンタルコントロールが停止します',
        'family location tracking stops': '家族の位置追跡が停止します',
        'family location, parental controls and safety alerts stop': '家族の位置情報、ペアレンタルコントロール、安全アラートが停止します',
        'finance account app, sign in again if restored': '金融アカウントアプリ。復元時に再度サインインしてください',
        'finance and Pix payment account stops': '金融とPix決済アカウントが停止します',
        'find-device feature stops, sign out first': 'デバイスを探す機能が停止します。先にサインアウトしてください',
        'game booster and tuner features stop': 'ゲームブースターとチューナー機能が停止します',
        'game booster features stop': 'ゲームブースター機能が停止します',
        'game hub and booster features stop': 'ゲームハブとブースター機能が停止します',
        'game login and services stop': 'ゲームのログインとサービスが停止します',
        'game mode features stop': 'ゲームモード機能が停止します',
        'game overlay and keybind features stop': 'ゲームオーバーレイとキーバインド機能が停止します',
        'game space and booster features stop': 'ゲームスペースとブースター機能が停止します',
        'hardware test tools stop': 'ハードウェアテストツールが停止します',
        'health account, consultations and medical history stop': '健康アカウント、相談、病歴が停止します',
        'health and account data features stop': '健康とアカウントデータ機能が停止します',
        'health app widget, health data display stops': '健康アプリのウィジェット、健康データ表示が停止します',
        'health app, Digital Wellbeing limits and usage history stop': '健康アプリ。Digital Wellbeingの制限と利用履歴が停止します',
        'health app, Galaxy Watch pairing and health sync setup stops': '健康アプリ。Galaxy Watchのペアリングと健康同期設定が停止します',
        'health app, Pixel Watch pairing and health sync stop': '健康アプリ。Pixel Watchのペアリングと健康同期が停止します',
        'health app, Zen Mode wellbeing focus features stop': '健康アプリ。Zen Modeのウェルビーイング集中機能が停止します',
        'health app, fitness and sports activity records stop': '健康アプリ。フィットネスとスポーツ活動記録が停止します',
        'health app, health account, records and sync stop': '健康アプリ。健康アカウント、記録、同期が停止します',
        'health app, health code needed for travel and venues stops': '健康アプリ。旅行や会場で必要な健康コードが停止します',
        'health app, heart-rate measurements and history stop': '健康アプリ。心拍数測定と履歴が停止します',
        'health app, work-life balance and wellbeing features stop': '健康アプリ。ワークライフバランスとウェルビーイング機能が停止します',
        'health data features stop': '健康データ機能が停止します',
        'insurance and device protection stop': '保険とデバイス保護が停止します',
        'insurance and device protection support stops': '保険とデバイス保護サポートが停止します',
        'insurance and tech support subscription stop': '保険と技術サポートのサブスクリプションが停止します',
        'large downloaded game data': '大きなダウンロード済みゲームデータ',
        'learning app, Kindle library, purchases and reading progress stop': '学習アプリ。Kindleライブラリ、購入、読書進捗が停止します',
        'learning app, Samsung Kids learning setup stops': '学習アプリ。Samsung Kidsの学習設定が停止します',
        'learning app, book library and reading progress stop': '学習アプリ。書籍ライブラリと読書進捗が停止します',
        'learning app, book library, purchases and reading progress stop': '学習アプリ。書籍ライブラリ、購入、読書進捗が停止します',
        'learning app, ebook library and reading progress stop': '学習アプリ。電子書籍ライブラリと読書進捗が停止します',
        'learning app, kids mode and parental learning controls stop': '学習アプリ。キッズモードと保護者の学習コントロールが停止します',
        'learning app, novel library, account and reading progress stop': '学習アプリ。小説ライブラリ、アカウント、読書進捗が停止します',
        'learning app, study account, courses and progress stop': '学習アプリ。学習アカウント、コース、進捗が停止します',
        'learning app, study notes and saved notebooks stop': '学習アプリ。学習メモと保存済みノートが停止します',
        'learning app, translation and downloaded languages stop': '学習アプリ。翻訳とダウンロード済み言語が停止します',
        'learning app, translation features stop': '学習アプリ。翻訳機能が停止します',
        'learning app, word study and learning progress stop': '学習アプリ。単語学習と学習進捗が停止します',
        'live translation may stop': 'ライブ翻訳が停止する場合があります',
        'live translation stops': 'ライブ翻訳が停止します',
        'loans, PayLater and installments stop; only for paid-off accounts': 'ローン、PayLater、分割払いが停止します。完済済みアカウントのみ',
        'local backup features stop': 'ローカルバックアップ機能が停止します',
        'location features may stop': '位置情報機能が停止する場合があります',
        'location personalization features stop': '位置情報パーソナライズ機能が停止します',
        'locked apps become unlocked; unlock them yourself first': 'ロック済みアプリのロックが解除されます。先に自分で解除してください',
        'main antivirus, VPN and subscription stop': 'メインのウイルス対策、VPN、サブスクリプションが停止します',
        'maps account and offline maps stop': '地図アカウントとオフラインマップが停止します',
        'membership and account benefits stop': 'メンバーシップとアカウント特典が停止します',
        'membership card wallet stops': 'メンバーシップカードウォレットが停止します',
        'migration and backup features stop': '移行とバックアップ機能が停止します',
        'motion and health features stop': 'モーションと健康機能が停止します',
        'nubia Cloud sync stops; sign out first if unsure': 'nubia Cloud同期が停止します。不安な場合は先にサインアウトしてください',
        'nubia account sign-in stops': 'nubiaアカウントのサインインが停止します',
        'nubia app notifications may stop': 'nubiaアプリの通知が停止する場合があります',
        'nubia pay card stops': 'nubia Payカードが停止します',
        'nubia payment features stop': 'nubia決済機能が停止します',
        'offline AI translation stops': 'オフラインAI翻訳が停止します',
        'on-device intelligence features stop': 'オンデバイスインテリジェンス機能が停止します',
        'online competitive game; account and coins': 'オンライン対戦ゲーム。アカウントとコイン',
        'paid lessons and downloaded content stop': '有料レッスンとダウンロード済みコンテンツが停止します',
        'paid themes and fonts may stop applying': '有料テーマとフォントが適用されなくなる場合があります',
        'payment and UPI feature stops': '決済とUPI機能が停止します',
        'payment and region services may stop': '決済と地域サービスが停止する場合があります',
        'payment and transit wallet stops': '決済と交通ウォレットが停止します',
        'payment and wallet feature stops': '決済とウォレット機能が停止します',
        'payment app, account and bank cards stop': '決済アプリ。アカウントと銀行カードが停止します',
        'payment app, account and large cached data': '決済アプリ。アカウントと大きなキャッシュデータ',
        'payment app, carrier top-up and balance payments stop': '決済アプリ。キャリアチャージと残高支払いが停止します',
        'payment feature stops': '決済機能が停止します',
        'payment services may stop': '決済サービスが停止する場合があります',
        'peek display notifications stop': 'ピークディスプレイ通知が停止します',
        'performance and background management stop': 'パフォーマンスとバックグラウンド管理が停止します',
        'phone manager and security features stop': '電話マネージャーとセキュリティ機能が停止します',
        'phone manager security features stop': '電話マネージャーのセキュリティ機能が停止します',
        'photo editing stops': '写真編集が停止します',
        'prepaid balance, payments and activation stop': 'プリペイド残高、支払い、アクティベーションが停止します',
        'private space feature and its data become unavailable': 'プライベートスペース機能とそのデータが利用できなくなります',
        'realme Find My Phone stops working': 'realme Find My Phoneが使えなくなります',
        'realme PaySa stops working': 'realme PaySaが使えなくなります',
        'regional and carrier customization may stop': '地域とキャリアのカスタマイズが停止する場合があります',
        'remote support feature stops': 'リモートサポート機能が停止します',
        'revoke in Settings first if possible': '可能であれば先に設定で取り消してください',
        'saved passwords may become unavailable': '保存済みパスワードが利用できなくなる場合があります',
        'screen readers may lose speech': 'スクリーンリーダーの音声が失われる場合があります',
        'screen recording stops': '画面録画が停止します',
        'screenshot features stop': 'スクリーンショット機能が停止します',
        'scrolling screenshot feature stops': 'スクロールスクリーンショット機能が停止します',
        'secure payment screens may break': '安全な決済画面が壊れる場合があります',
        'security and parental-control subscription stop': 'セキュリティとペアレンタルコントロールのサブスクリプションが停止します',
        'sensitive content warnings stop': 'センシティブコンテンツ警告が停止します',
        'sharing feature stops': '共有機能が停止します',
        'sign-in for other AT&T apps may break': '他のAT&Tアプリへのサインインが壊れる場合があります',
        'smart key shortcuts stop': 'スマートキーショートカットが停止します',
        'smart-home control stops': 'スマートホームコントロールが停止します',
        'smart-home device account stops': 'スマートホームデバイスのアカウントが停止します',
        'social media AI assistant and glasses companion stop': 'SNSのAIアシスタントとグラスコンパニオンが停止します',
        'social media and calls stop, account and chat data': 'SNSと通話が停止します。アカウントとチャットデータ',
        'social media and search app with account, shopping and pay': 'SNSと検索アプリ。アカウント、ショッピング、決済付き',
        'social media and video calls stop, account and chat data': 'SNSとビデオ通話が停止します。アカウントとチャットデータ',
        'social media and work calls stop, account and chat data': 'SNSと仕事の通話が停止します。アカウントとチャットデータ',
        'social media app, account and large cached data': 'SNSアプリ。アカウントと大きなキャッシュデータ',
        'social media app, large cached data': 'SNSアプリ。大きなキャッシュデータ',
        'social media app, large cached/downloaded data': 'SNSアプリ。大きなキャッシュ/ダウンロードデータ',
        'social media app, large chat and media data': 'SNSアプリ。大きなチャットとメディアデータ',
        'social media business chats and catalog stop': 'SNSビジネスチャットとカタログが停止します',
        'social media community app, Samsung Members account and posts stop': 'SNSコミュニティアプリ。Samsung Membersアカウントと投稿が停止します',
        'social media community app, account and cached data': 'SNSコミュニティアプリ。アカウントとキャッシュデータ',
        'social media community app, large cached data': 'SNSコミュニティアプリ。大きなキャッシュデータ',
        'social media contacts app, scanned business cards stop': 'SNS連絡先アプリ。スキャン済み名刺が停止します',
        'social media contacts feature, VIP people features stop': 'SNS連絡先機能。VIP機能が停止します',
        'social media live-streaming features stop, account data': 'SNSライブ配信機能が停止します。アカウントデータ',
        'social media messaging stops; chat data stays in the app': 'SNSメッセージが停止します。チャットデータはアプリに残ります',
        'social media service, Galaxy Friends features stop': 'SNSサービス。Galaxy Friends機能が停止します',
        'social media service, sharing and social features stop': 'SNSサービス。共有とソーシャル機能が停止します',
        'social media short-video app, account and large cached data': 'SNSショート動画アプリ。アカウントと大きなキャッシュデータ',
        'social media short-video service, account and cached data': 'SNSショート動画サービス。アカウントとキャッシュデータ',
        'some Xiaomi apps update only via GetApps': '一部のXiaomiアプリはGetApps経由でのみ更新されます',
        'spam call blocking stops': '迷惑電話ブロックが停止します',
        'spam/fraud call blocking and security subscription stop': '迷惑/詐欺電話ブロックとセキュリティサブスクリプションが停止します',
        'spam/scam call filtering and caller ID stop': '迷惑/詐欺電話フィルタリングと発信者IDが停止します',
        'stock YouTube Music, can be replaced with YouTube Music Morphe': '標準のYouTube Music。YouTube Music Morpheに置き換え可能',
        'stock YouTube, can be replaced with YouTube Morphe': '標準のYouTube。YouTube Morpheに置き換え可能',
        'stock calculator app': '標準の電卓アプリ',
        'stock calendar app': '標準のカレンダーアプリ',
        'stock calendar app, alarms and reminders stop': '標準のカレンダーアプリ。アラームとリマインダーが停止します',
        'stock calendar stops': '標準のカレンダーが停止します',
        'stock camera app': '標準のカメラアプリ',
        'stock camera stops': '標準のカメラが停止します',
        'stock email stops': '標準のメールが停止します',
        'stock file manager app': '標準のファイルマネージャーアプリ',
        'stock file manager stops': '標準のファイルマネージャーが停止します',
        'stock gallery stops': '標準のギャラリーが停止します',
        'stock music player stops': '標準の音楽プレーヤーが停止します',
        'stock recorder app': '標準のレコーダーアプリ',
        'streaming DRM may break': 'ストリーミングDRMが壊れる場合があります',
        'stylus features stop': 'スタイラス機能が停止します',
        'support and module diagnostics stop': 'サポートとモジュール診断が停止します',
        'thermal / performance tuning changes': '熱/パフォーマンス調整が変わります',
        'transit and payment account stops': '交通と決済アカウントが停止します',
        'video creation stops': '動画作成が停止します',
        'visual voicemail stops': 'ビジュアルボイスメールが停止します',
        'vivo Cloud sync stops; sign out first if unsure': 'vivo Cloud同期が停止します。不安な場合は先にサインアウトしてください',
        'voice recorder and recordings access stop': 'ボイスレコーダーと録音へのアクセスが停止します',
        'voice recorder stops': 'ボイスレコーダーが停止します',
        'voice unlock feature stops': '音声ロック解除機能が停止します',
        'voice wake-up stops': '音声ウェイクアップが停止します',
        'wallet cards stop working': 'ウォレットカードが使えなくなります',
        'wallet widget stops': 'ウォレットウィジェットが停止します',
        'wallpaper picker may break': '壁紙ピッカーが壊れる場合があります',
        'wallpaper picker stops': '壁紙ピッカーが停止します',
        'wallpaper settings may break': '壁紙設定が壊れる場合があります',
        'watch pairing and health data sync stop': '時計のペアリングと健康データ同期が停止します',
        'weather feature stops': '天気機能が停止します',
        'weather widget may stop updating': '天気ウィジェットの更新が停止する場合があります',
    },
    "zh": {
        '3D camera feature stops': '3D 相机功能停止',
        'ACCESSIBILITY: Sound Amplifier stops; do not disable if anyone uses it': '无障碍：声音放大器停止；如有人使用请勿禁用',
        'ACCESSIBILITY: Switch Access stops; do not disable if anyone uses it': '无障碍：开关控制停止；如有人使用请勿禁用',
        'ACCOUNT app: sign out first; disabling while signed in can cause repeated activation prompts after reboot': '账户应用：请先退出登录；登录状态下禁用可能导致重启后反复出现激活提示',
        'AI assistant features may stop': 'AI 助手功能可能停止',
        'AI assistant features stop': 'AI 助手功能停止',
        'AI assistant settings stop': 'AI 助手设置停止',
        'AI caption feature stops': 'AI 字幕功能停止',
        'AI character assistant stops': 'AI 角色助手停止',
        'AI content credentials stop': 'AI 内容凭证停止',
        'AI image creation stops': 'AI 图像生成停止',
        'AI notes feature stops': 'AI 笔记功能停止',
        'AI search and suggestions stop': 'AI 搜索和建议停止',
        'AI translation feature stops': 'AI 翻译功能停止',
        'AI translation stops': 'AI 翻译停止',
        'AI vision features stop': 'AI 视觉功能停止',
        'AI voice assistant features stop': 'AI 语音助手功能停止',
        'ASUS config updates stop': 'ASUS 配置更新停止',
        'ASUS local backup stops': 'ASUS 本地备份停止',
        'ASUS motion gestures stop': 'ASUS 动作手势停止',
        'ASUS sound effects stop': 'ASUS 音效停止',
        'ASUS system app updates stop': 'ASUS 系统应用更新停止',
        'ASUS updater entry may break': 'ASUS 更新入口可能损坏',
        'AT&T account, billing and plan management stop': 'AT&T 账户、账单和套餐管理停止',
        'AT&T cloud backup and sync stop': 'AT&T 云备份和同步停止',
        'Amazon account and smart-home setup stop': 'Amazon 账户和智能家居设置停止',
        'App Vault; sign out of Mi Account first, Home screen settings may crash': 'App Vault；请先退出 Mi 账户，主屏幕设置可能崩溃',
        'Auto Blocker protection stops': 'Auto Blocker 保护停止',
        'BlueLM AI assistant stops': 'BlueLM AI 助手停止',
        'CMF Watch connection and health sync stop': 'CMF Watch 连接和健康同步停止',
        'Cricket account management and payments stop': 'Cricket 账户管理和付款停止',
        'Digital Secure scans and alerts stop': 'Digital Secure 扫描和提醒停止',
        'Dual Messenger second accounts stop': 'Dual Messenger 第二账户停止',
        'EasyShare file transfer stops': 'EasyShare 文件传输停止',
        'Emopa assistant features stop': 'Emopa 助手功能停止',
        'Emopa overlay features stop': 'Emopa 悬浮层功能停止',
        'Essential AI features may stop': 'Essential AI 功能可能停止',
        'Essential Key captures, notes and reminders stop': 'Essential Key 捕获、笔记和提醒停止',
        'Essential voice recording and AI summaries stop': 'Essential 录音和 AI 摘要停止',
        'Exchange email stops': 'Exchange 邮件停止',
        'FINANCING app: only disable after fully paid off and provider released; disabling while enrolled can lock the phone': '分期付款应用：仅在全部还清且服务商解除后禁用；未解除时禁用可能锁机',
        'FINANCING app: only disable after fully paid off and released': '分期付款应用：仅在全部还清并解除后禁用',
        'FINANCING lock: only disable after fully paid off and released': '分期付款锁：仅在全部还清并解除后禁用',
        'FM radio stops': 'FM 收音机停止',
        'FeliCa payment services stop': 'FeliCa 支付服务停止',
        'FeliCa payment settings stop': 'FeliCa 支付设置停止',
        'FeliCa payments stop': 'FeliCa 支付停止',
        'FinShell payment features stop': 'FinShell 支付功能停止',
        'Fios account management stops': 'Fios 账户管理停止',
        'Galaxy AI features stop': 'Galaxy AI 功能停止',
        'Galaxy AI speech and translation stop': 'Galaxy AI 语音和翻译停止',
        'Galaxy AI vision features stop': 'Galaxy AI 视觉功能停止',
        'Game Genie in-game overlay stops': 'Game Genie 游戏内悬浮层停止',
        'GetApps system-app updates stop': 'GetApps 系统应用更新停止',
        'Glyph light notifications may stop': 'Glyph 灯光通知可能停止',
        'Google Wallet tap-to-pay stops': 'Google Wallet 刷卡支付停止',
        'Google config updates stop': 'Google 配置更新停止',
        'HeyTap Cloud sync stops; sign out first if unsure': 'HeyTap 云同步停止；不确定时请先退出登录',
        'Home screen layout setup may break after data clear': '清除数据后主屏幕布局设置可能损坏',
        'Honor AI assistant stops': 'Honor AI 助手停止',
        'Honor Cloud sync stops': 'Honor 云同步停止',
        'Honor Cloud sync stops, sign out first': 'Honor 云同步停止，请先退出登录',
        'Honor Connect control stops': 'Honor Connect 控制停止',
        'Honor Share file transfer stops': 'Honor Share 文件传输停止',
        'Honor app notifications may stop': 'Honor 应用通知可能停止',
        'Honor contacts sync stops': 'Honor 联系人同步停止',
        'Honor local backup stops': 'Honor 本地备份停止',
        'Honor payment cards stop working': 'Honor 支付卡停止工作',
        'Huawei app notifications may stop': 'Huawei 应用通知可能停止',
        'Huawei payment cards stop working': 'Huawei 支付卡停止工作',
        'Huawei payment feature stops': 'Huawei 支付功能停止',
        'Indosat account, balance/quota and package purchase stop': 'Indosat 账户、余额/流量和套餐购买停止',
        'LG account sign-in stops': 'LG 账户登录停止',
        'LG backup stops': 'LG 备份停止',
        'LG cloud sync stops': 'LG 云同步停止',
        'Lenovo account sign-in stops, sign out first': 'Lenovo 账户登录停止，请先退出登录',
        'Lenovo cloud sync stops, sign out first': 'Lenovo 云同步停止，请先退出登录',
        'Live Transcribe accessibility captions stop': 'Live Transcribe 无障碍字幕停止',
        'MI Vault / App Vault assistant stops; sign out of Mi Account first': 'MI Vault / App Vault 助手停止；请先退出 Mi 账户',
        'Magic Ring device connection stops': 'Magic Ring 设备连接停止',
        'Meta app installs and updates may fail': 'Meta 应用安装和更新可能失败',
        'Meta app services may break': 'Meta 应用服务可能损坏',
        'Meta app updates may fail': 'Meta 应用更新可能失败',
        'Metro account, payments and plan changes stop': 'Metro 账户、付款和套餐变更停止',
        'Mi Cloud sync may break; sign out of Mi Account first': 'Mi 云同步可能损坏；请先退出 Mi 账户',
        'Mi Ditto accessibility dictation stops': 'Mi Ditto 无障碍听写停止',
        'Mi Drive cloud files become unavailable': 'Mi Drive 云文件不可用',
        'Mi Home smart devices stop working': 'Mi Home 智能设备停止工作',
        'Mi Mail account and mail sync stop': 'Mi Mail 账户和邮件同步停止',
        'Mi Pass cards become unavailable': 'Mi Pass 卡片不可用',
        'Mi Pay management stops': 'Mi Pay 管理停止',
        'Mi Pay stops working': 'Mi Pay 停止工作',
        'Mi RCS messaging may stop': 'Mi RCS 消息可能停止',
        'Mi Roaming virtual SIM stops': 'Mi Roaming 虚拟 SIM 停止',
        'Mi Share file transfer stops': 'Mi Share 文件传输停止',
        'Mi Wallet NFC bank and transit cards stop': 'Mi Wallet NFC 银行卡和交通卡停止',
        'Mi Wallet payment features stop': 'Mi Wallet 支付功能停止',
        'Moto Actions and Moto Display settings stop': 'Moto Actions 和 Moto Display 设置停止',
        'Moto Secure tools stop': 'Moto Secure 工具停止',
        'Moto flashlight gesture may stop': 'Moto 手电筒手势可能停止',
        'Motorola parameter updates stop': 'Motorola 参数更新停止',
        'My OPPO account screens may break': 'My OPPO 账户界面可能损坏',
        'NFC payment secure-element service stops': 'NFC 支付安全元件服务停止',
        'Nokia app notifications may stop': 'Nokia 应用通知可能停止',
        'Nothing Account sign-in and Essential features may stop': 'Nothing 账户登录和 Essential 功能可能停止',
        'Nothing Widgets may break when switching dark / light mode': '切换深色/浅色模式时 Nothing 小组件可能损坏',
        'Nothing account / push service may stop': 'Nothing 账户/推送服务可能停止',
        'Nothing earbuds / CMF Watch connection and health sync stop': 'Nothing 耳机 / CMF Watch 连接和健康同步停止',
        'Nothing home screen widgets and Glyph progress stop': 'Nothing 主屏幕小组件和 Glyph 进度停止',
        'Nothing wallpaper studio stops': 'Nothing 壁纸工作室停止',
        'Now Brief and smart suggestions stop': 'Now Brief 和智能建议停止',
        'O2 VoLTE and Wi-Fi calling may stop on O2': 'O2 的 VoLTE 和 Wi-Fi 通话可能停止',
        'OEM app notifications may stop': 'OEM 应用通知可能停止',
        'OPPO Cloud sync stops; sign out first if unsure': 'OPPO 云同步停止；不确定时请先退出登录',
        'OPPO POS payment service stops': 'OPPO POS 支付服务停止',
        'OPPO Pay stops working': 'OPPO Pay 停止工作',
        'Oppo Share file transfer stops': 'Oppo Share 文件传输停止',
        'Orange account and services stop': 'Orange 账户和服务停止',
        'Orange account, bills and plan management stop': 'Orange 账户、账单和套餐管理停止',
        'Orange email account stops': 'Orange 邮箱账户停止',
        'Pixel Stand features stop': 'Pixel Stand 功能停止',
        'Play Protect scanning may stop': 'Play Protect 扫描可能停止',
        'Ready For PC connection stops': 'Ready For PC 连接停止',
        'SIM Toolkit carrier menu stops': 'SIM Toolkit 运营商菜单停止',
        'SIM activation may stop': 'SIM 激活可能停止',
        'Samsung Cloud sync may stop': 'Samsung 云同步可能停止',
        'Samsung Cloud sync stops; sign out first if unsure': 'Samsung 云同步停止；不确定时请先退出登录',
        'Samsung Pass autofill stops': 'Samsung Pass 自动填充停止',
        'Samsung Pass passwords become unavailable': 'Samsung Pass 密码不可用',
        'Samsung Pay framework stops': 'Samsung Pay 框架停止',
        'Samsung Pay stops working': 'Samsung Pay 停止工作',
        'Samsung account, Care+ and offers stop': 'Samsung 账户、Care+ 和优惠停止',
        'Samsung app notifications may stop': 'Samsung 应用通知可能停止',
        'Samsung carrier config / CSC updates may stop': 'Samsung 运营商配置 / CSC 更新可能停止',
        'Secure Folder becomes unavailable': 'Secure Folder 不可用',
        'Settings search broke on some versions': '某些版本上设置搜索损坏',
        'Settings search may break': '设置搜索可能损坏',
        'Smartfren account, data packages and credit stop': 'Smartfren 账户、流量包和话费停止',
        'Sosh account access stops': 'Sosh 账户访问停止',
        'Sprint account and bill payment stop': 'Sprint 账户和账单付款停止',
        'Sprint cloud account hub stops': 'Sprint 云账户中心停止',
        'Sprint cloud backup stops': 'Sprint 云备份停止',
        'T-Mobile account and billing stop': 'T-Mobile 账户和账单停止',
        'T-Mobile account, bill pay and Scam Shield stop': 'T-Mobile 账户、账单付款和 Scam Shield 停止',
        'Telkomsel account, credit/data purchase and bill payment stop': 'Telkomsel 账户、话费/流量购买和账单付款停止',
        'Transsion system app updates stop': 'Transsion 系统应用更新停止',
        'UICC payment features stop': 'UICC 支付功能停止',
        'UScellular account, billing and upgrades stop': 'UScellular 账户、账单和升级停止',
        'UnionPay NFC payment may break': 'UnionPay NFC 支付可能损坏',
        'Verizon Cloud backup and sync stop; uploaded files stay in your account': 'Verizon 云备份和同步停止；已上传文件保留在账户中',
        'Verizon Protect / Digital Secure scans and alerts stop': 'Verizon Protect / Digital Secure 扫描和提醒停止',
        'Verizon account, billing and plan management stop': 'Verizon 账户、账单和套餐管理停止',
        'Verizon activation and account services may break': 'Verizon 激活和账户服务可能损坏',
        'Verizon business account management stops': 'Verizon 企业账户管理停止',
        'Verizon home network management stops': 'Verizon 家庭网络管理停止',
        'Verizon media backup/sync may stop': 'Verizon 媒体备份/同步可能停止',
        'Verizon single sign-on login may break': 'Verizon 单点登录可能损坏',
        'Verizon texting stops; set another default SMS app first': 'Verizon 短信停止；请先设置其他默认短信应用',
        'Visible account, payment and eSIM activation stop': 'Visible 账户、付款和 eSIM 激活停止',
        'Vodafone account and usage management stop': 'Vodafone 账户和用量管理停止',
        'Vodafone account management stops': 'Vodafone 账户管理停止',
        'Vodafone account, bills and roaming stop': 'Vodafone 账户、账单和漫游停止',
        'Vodafone account, bills and top-ups stop': 'Vodafone 账户、账单和充值停止',
        'Vodafone contract, bills and top-ups stop': 'Vodafone 合约、账单和充值停止',
        'WPS documents and account features stop': 'WPS 文档和账户功能停止',
        'WPS documents stop opening with this app': 'WPS 文档无法再用此应用打开',
        'Wallet FeliCa payment integration stops': 'Wallet FeliCa 支付集成停止',
        'XL account, quota, package activation and bill payment stop': 'XL 账户、流量、套餐激活和账单付款停止',
        'Xbox account, subscription and cloud saves stop': 'Xbox 账户、订阅和云存档停止',
        'Xiaomi VIP account features stop': 'Xiaomi VIP 账户功能停止',
        'Xiaomi app install checks may fail': 'Xiaomi 应用安装检查可能失败',
        'Xiaomi carrier config updates may stop': 'Xiaomi 运营商配置更新可能停止',
        'Xiaomi in-app payment may break': 'Xiaomi 应用内支付可能损坏',
        'Xiaomi password autofill stops': 'Xiaomi 密码自动填充停止',
        'Xiaomi payment service stops': 'Xiaomi 支付服务停止',
        'Xiaomi push notifications may stop': 'Xiaomi 推送通知可能停止',
        'Xiaomi search and swipe-up search stop': 'Xiaomi 搜索和上滑搜索停止',
        'Xiaomi system app updates stop': 'Xiaomi 系统应用更新停止',
        'Xiaomi virtual SIM stops': 'Xiaomi 虚拟 SIM 停止',
        'YOYO assistant features may stop': 'YOYO 助手功能可能停止',
        'YOYO suggestions stop': 'YOYO 建议停止',
        'accessibility assistant features stop': '无障碍助手功能停止',
        'account and cloud sync stop, sign out first': '账户和云同步停止，请先退出登录',
        'account password features stop': '账户密码功能停止',
        'account sign-in stops, sign out first': '账户登录停止，请先退出登录',
        'aggressive background app killer': '激进的后台应用清理',
        'always-on display stops': '息屏显示停止',
        'antivirus and security features stop': '防病毒和安全功能停止',
        'antivirus plugin support stops': '防病毒插件支持停止',
        'app lock protection stops': '应用锁保护停止',
        'applied Xperia themes may break': '已应用的 Xperia 主题可能损坏',
        'audio recorder stops': '录音机停止',
        'authentication services may stop': '身份验证服务可能停止',
        'authenticator codes become unavailable; keep another sign-in method': '验证器代码不可用；请保留其他登录方式',
        'back tap accessibility feature stops': '背部轻敲无障碍功能停止',
        'backup and migration stop': '备份和迁移停止',
        'backup feature stops': '备份功能停止',
        'band pairing and health data sync stop': '手环配对和健康数据同步停止',
        'bank e-money balance and QRIS stop': '银行电子货币余额和 QRIS 停止',
        'banking app, may need re-activation if restored': '银行应用，恢复后可能需要重新激活',
        'banking/payment app, Samsung billing and payment methods stop': '银行/支付应用，Samsung 账单和支付方式停止',
        'banking/payment app, carrier account, recharge and payments stop': '银行/支付应用，运营商账户、充值和付款停止',
        'basic Nothing wallpapers may disappear': '基本 Nothing 壁纸可能消失',
        'battery / background management changes': '电池/后台管理发生变化',
        'biometric payment authentication may stop': '生物识别支付验证可能停止',
        'biometric settings may break': '生物识别设置可能损坏',
        'bundled keyboard, keep another keyboard first': '内置键盘，请先保留其他键盘',
        'call answering features stop': '来电接听功能停止',
        'call blocking / interception stops': '来电拦截停止',
        'call filtering and blocked-call log stop': '来电过滤和拦截记录停止',
        'call identification and blocking stop': '来电识别和拦截停止',
        'call redirection may stop': '来电转接可能停止',
        'call screening and translation stop': '来电筛选和翻译停止',
        'caller ID presentation stops': '来电显示呈现停止',
        'caller name presentation stops': '来电者姓名呈现停止',
        'camera photo preview may break': '相机照片预览可能损坏',
        'card and wallet features stop': '卡片和钱包功能停止',
        'carrier APN settings may not auto-update': '运营商 APN 设置可能无法自动更新',
        'carrier RCS / VoWiFi may stop': '运营商 RCS / VoWiFi 可能停止',
        'carrier SMS handling may change': '运营商短信处理可能变化',
        'carrier Wi-Fi connection stops': '运营商 Wi-Fi 连接停止',
        'carrier Wi-Fi provisioning may stop': '运营商 Wi-Fi 配置可能停止',
        'carrier account app, billing and plan management stop': '运营商账户应用、账单和套餐管理停止',
        'carrier location services may break': '运营商定位服务可能损坏',
        'carrier login for Verizon apps may break': 'Verizon 应用的运营商登录可能损坏',
        'carrier provisioning / APN setup may stop': '运营商配置 / APN 设置可能停止',
        'carrier security filter stops': '运营商安全过滤器停止',
        'carrier service features may stop': '运营商服务功能可能停止',
        'carrier settings and features stop': '运营商设置和功能停止',
        'casting and cross-device connection may stop': '投屏和跨设备连接可能停止',
        'cleaner and auto-start management stop': '清理和自启动管理停止',
        'cleaner and manager features stop': '清理和管理功能停止',
        'cleaner and manager widget stops': '清理和管理小组件停止',
        'cleaner and security scan stop': '清理和安全扫描停止',
        'cloned apps and their data become unavailable': '克隆应用及其数据不可用',
        'cloud and network synergy features stop': '云和网络协同功能停止',
        'company device management stops': '企业设备管理停止',
        'competitive game, large downloaded data': '竞技游戏，下载数据较大',
        'competitive game; large downloaded data and account': '竞技游戏；下载数据和账户较大',
        'custom Glyph ringtones stop': '自定义 Glyph 铃声停止',
        'data saver and privacy feature stops': '流量节省和隐私功能停止',
        'data transfer and migration stop': '数据传输和迁移停止',
        'data transfer and phone cloning stop': '数据传输和手机克隆停止',
        'developer verification stops; restore if installs break': '开发者验证停止；如安装损坏请恢复',
        'developer verification stops; restore if installs or updates break': '开发者验证停止；如安装或更新损坏请恢复',
        'device health check and cleaner stop': '设备健康检查和清理停止',
        'display enhancement stops': '显示增强停止',
        'documents stored in DocVault become unavailable': '存储在 DocVault 中的文档不可用',
        'dual-number carrier feature stops': '双号运营商功能停止',
        'duplicate app accounts stop': '重复应用账户停止',
        'e-commerce and social app, account and cached data': '电商和社交应用，账户和缓存数据',
        'e-commerce app, account and cached data': '电商应用，账户和缓存数据',
        'e-commerce app, account, orders and cached data': '电商应用，账户、订单和缓存数据',
        'e-commerce app, large cached/downloaded data': '电商应用，缓存/下载数据较大',
        'e-commerce travel app, account and cached data': '电商旅行应用，账户和缓存数据',
        'e-wallet and SPayLater stop': '电子钱包和 SPayLater 停止',
        'e-wallet and payments stop': '电子钱包和支付停止',
        'e-wallet balance and payments stop': '电子钱包余额和支付停止',
        'e-wallet balance, QRIS and PayLater stop': '电子钱包余额、QRIS 和 PayLater 停止',
        'e-wallet balance, QRIS and payments stop': '电子钱包余额、QRIS 和支付停止',
        'e-wallet, SPayLater and SPinjam stop': '电子钱包、SPayLater 和 SPinjam 停止',
        'electronic ID features stop': '电子身份证功能停止',
        'emergency and disaster alerts stop': '紧急和灾害警报停止',
        'encrypted chat key verification stops': '加密聊天密钥验证停止',
        'face unlock may stop working': '人脸解锁可能停止工作',
        'face unlock stops': '人脸解锁停止',
        'face unlock stops working': '人脸解锁停止工作',
        'face unlock trust agent stops': '人脸解锁信任代理停止',
        'family and parental control features stop': '家庭和家长控制功能停止',
        'family and parental controls stop': '家庭和家长控制停止',
        'family care features stop': '家庭关怀功能停止',
        'family location and parental controls stop': '家庭定位和家长控制停止',
        'family location sharing and parental controls stop': '家庭位置共享和家长控制停止',
        'family location tracking stops': '家庭位置追踪停止',
        'family location, parental controls and safety alerts stop': '家庭定位、家长控制和安全提醒停止',
        'finance account app, sign in again if restored': '金融账户应用，恢复后需重新登录',
        'finance and Pix payment account stops': '金融和 Pix 支付账户停止',
        'find-device feature stops, sign out first': '查找设备功能停止，请先退出登录',
        'game booster and tuner features stop': '游戏加速器和调优功能停止',
        'game booster features stop': '游戏加速器功能停止',
        'game hub and booster features stop': '游戏中心和加速器功能停止',
        'game login and services stop': '游戏登录和服务停止',
        'game mode features stop': '游戏模式功能停止',
        'game overlay and keybind features stop': '游戏悬浮层和按键绑定功能停止',
        'game space and booster features stop': '游戏空间和加速器功能停止',
        'hardware test tools stop': '硬件测试工具停止',
        'health account, consultations and medical history stop': '健康账户、咨询和病历停止',
        'health and account data features stop': '健康和账户数据功能停止',
        'health app widget, health data display stops': '健康应用小组件，健康数据显示停止',
        'health app, Digital Wellbeing limits and usage history stop': '健康应用，Digital Wellbeing 限制和使用记录停止',
        'health app, Galaxy Watch pairing and health sync setup stops': '健康应用，Galaxy Watch 配对和健康同步设置停止',
        'health app, Pixel Watch pairing and health sync stop': '健康应用，Pixel Watch 配对和健康同步停止',
        'health app, Zen Mode wellbeing focus features stop': '健康应用，Zen Mode 健康专注功能停止',
        'health app, fitness and sports activity records stop': '健康应用，健身和运动活动记录停止',
        'health app, health account, records and sync stop': '健康应用，健康账户、记录和同步停止',
        'health app, health code needed for travel and venues stops': '健康应用，出行和场所所需的健康码停止',
        'health app, heart-rate measurements and history stop': '健康应用，心率测量和记录停止',
        'health app, work-life balance and wellbeing features stop': '健康应用，工作生活平衡和健康功能停止',
        'health data features stop': '健康数据功能停止',
        'insurance and device protection stop': '保险和设备保护停止',
        'insurance and device protection support stops': '保险和设备保护支持停止',
        'insurance and tech support subscription stop': '保险和技术支持订阅停止',
        'large downloaded game data': '下载的游戏数据较大',
        'learning app, Kindle library, purchases and reading progress stop': '学习应用，Kindle 书库、购买和阅读进度停止',
        'learning app, Samsung Kids learning setup stops': '学习应用，Samsung Kids 学习设置停止',
        'learning app, book library and reading progress stop': '学习应用，书库和阅读进度停止',
        'learning app, book library, purchases and reading progress stop': '学习应用，书库、购买和阅读进度停止',
        'learning app, ebook library and reading progress stop': '学习应用，电子书库和阅读进度停止',
        'learning app, kids mode and parental learning controls stop': '学习应用，儿童模式和家长学习控制停止',
        'learning app, novel library, account and reading progress stop': '学习应用，小说书库、账户和阅读进度停止',
        'learning app, study account, courses and progress stop': '学习应用，学习账户、课程和进度停止',
        'learning app, study notes and saved notebooks stop': '学习应用，学习笔记和保存的笔记本停止',
        'learning app, translation and downloaded languages stop': '学习应用，翻译和已下载语言停止',
        'learning app, translation features stop': '学习应用，翻译功能停止',
        'learning app, word study and learning progress stop': '学习应用，单词学习和学习进度停止',
        'live translation may stop': '实时翻译可能停止',
        'live translation stops': '实时翻译停止',
        'loans, PayLater and installments stop; only for paid-off accounts': '贷款、PayLater 和分期停止；仅限已还清账户',
        'local backup features stop': '本地备份功能停止',
        'location features may stop': '定位功能可能停止',
        'location personalization features stop': '位置个性化功能停止',
        'locked apps become unlocked; unlock them yourself first': '已锁应用将解锁；请先自行解锁',
        'main antivirus, VPN and subscription stop': '主防病毒、VPN 和订阅停止',
        'maps account and offline maps stop': '地图账户和离线地图停止',
        'membership and account benefits stop': '会员和账户权益停止',
        'membership card wallet stops': '会员卡钱包停止',
        'migration and backup features stop': '迁移和备份功能停止',
        'motion and health features stop': '运动和健康功能停止',
        'nubia Cloud sync stops; sign out first if unsure': 'nubia 云同步停止；不确定时请先退出登录',
        'nubia account sign-in stops': 'nubia 账户登录停止',
        'nubia app notifications may stop': 'nubia 应用通知可能停止',
        'nubia pay card stops': 'nubia pay 卡停止',
        'nubia payment features stop': 'nubia 支付功能停止',
        'offline AI translation stops': '离线 AI 翻译停止',
        'on-device intelligence features stop': '设备端智能功能停止',
        'online competitive game; account and coins': '在线竞技游戏；账户和金币',
        'paid lessons and downloaded content stop': '付费课程和已下载内容停止',
        'paid themes and fonts may stop applying': '付费主题和字体可能无法应用',
        'payment and UPI feature stops': '支付和 UPI 功能停止',
        'payment and region services may stop': '支付和地区服务可能停止',
        'payment and transit wallet stops': '支付和交通钱包停止',
        'payment and wallet feature stops': '支付和钱包功能停止',
        'payment app, account and bank cards stop': '支付应用，账户和银行卡停止',
        'payment app, account and large cached data': '支付应用，账户和较大缓存数据',
        'payment app, carrier top-up and balance payments stop': '支付应用，运营商充值和余额付款停止',
        'payment feature stops': '支付功能停止',
        'payment services may stop': '支付服务可能停止',
        'peek display notifications stop': 'Peek Display 通知停止',
        'performance and background management stop': '性能和后台管理停止',
        'phone manager and security features stop': '手机管家和安全功能停止',
        'phone manager security features stop': '手机管家安全功能停止',
        'photo editing stops': '照片编辑停止',
        'prepaid balance, payments and activation stop': '预付余额、付款和激活停止',
        'private space feature and its data become unavailable': '私密空间功能及其数据不可用',
        'realme Find My Phone stops working': 'realme 查找手机停止工作',
        'realme PaySa stops working': 'realme PaySa 停止工作',
        'regional and carrier customization may stop': '地区和运营商定制可能停止',
        'remote support feature stops': '远程支持功能停止',
        'revoke in Settings first if possible': '如可能请先在设置中撤销',
        'saved passwords may become unavailable': '已保存密码可能不可用',
        'screen readers may lose speech': '屏幕阅读器可能失去语音',
        'screen recording stops': '屏幕录制停止',
        'screenshot features stop': '截图功能停止',
        'scrolling screenshot feature stops': '滚动截图功能停止',
        'secure payment screens may break': '安全支付界面可能损坏',
        'security and parental-control subscription stop': '安全和家长控制订阅停止',
        'sensitive content warnings stop': '敏感内容警告停止',
        'sharing feature stops': '分享功能停止',
        'sign-in for other AT&T apps may break': '其他 AT&T 应用的登录可能损坏',
        'smart key shortcuts stop': '智能按键快捷方式停止',
        'smart-home control stops': '智能家居控制停止',
        'smart-home device account stops': '智能家居设备账户停止',
        'social media AI assistant and glasses companion stop': '社交媒体 AI 助手和眼镜伴侣停止',
        'social media and calls stop, account and chat data': '社交媒体和通话停止，账户和聊天数据',
        'social media and search app with account, shopping and pay': '带账户、购物和支付的社交媒体和搜索应用',
        'social media and video calls stop, account and chat data': '社交媒体和视频通话停止，账户和聊天数据',
        'social media and work calls stop, account and chat data': '社交媒体和工作通话停止，账户和聊天数据',
        'social media app, account and large cached data': '社交媒体应用，账户和较大缓存数据',
        'social media app, large cached data': '社交媒体应用，缓存数据较大',
        'social media app, large cached/downloaded data': '社交媒体应用，缓存/下载数据较大',
        'social media app, large chat and media data': '社交媒体应用，聊天和媒体数据较大',
        'social media business chats and catalog stop': '社交媒体商业聊天和目录停止',
        'social media community app, Samsung Members account and posts stop': '社交媒体社区应用，Samsung Members 账户和帖子停止',
        'social media community app, account and cached data': '社交媒体社区应用，账户和缓存数据',
        'social media community app, large cached data': '社交媒体社区应用，缓存数据较大',
        'social media contacts app, scanned business cards stop': '社交媒体联系人应用，扫描的名片停止',
        'social media contacts feature, VIP people features stop': '社交媒体联系人功能，VIP 人物功能停止',
        'social media live-streaming features stop, account data': '社交媒体直播功能停止，账户数据',
        'social media messaging stops; chat data stays in the app': '社交媒体消息停止；聊天数据保留在应用中',
        'social media service, Galaxy Friends features stop': '社交媒体服务，Galaxy Friends 功能停止',
        'social media service, sharing and social features stop': '社交媒体服务，分享和社交功能停止',
        'social media short-video app, account and large cached data': '社交媒体短视频应用，账户和较大缓存数据',
        'social media short-video service, account and cached data': '社交媒体短视频服务，账户和缓存数据',
        'some Xiaomi apps update only via GetApps': '部分 Xiaomi 应用仅通过 GetApps 更新',
        'spam call blocking stops': '垃圾来电拦截停止',
        'spam/fraud call blocking and security subscription stop': '垃圾/诈骗来电拦截和安全订阅停止',
        'spam/scam call filtering and caller ID stop': '垃圾/诈骗来电过滤和来电显示停止',
        'stock YouTube Music, can be replaced with YouTube Music Morphe': '原装 YouTube Music，可用 YouTube Music Morphe 替代',
        'stock YouTube, can be replaced with YouTube Morphe': '原装 YouTube，可用 YouTube Morphe 替代',
        'stock calculator app': '原装计算器应用',
        'stock calendar app': '原装日历应用',
        'stock calendar app, alarms and reminders stop': '原装日历应用，闹钟和提醒停止',
        'stock calendar stops': '原装日历停止',
        'stock camera app': '原装相机应用',
        'stock camera stops': '原装相机停止',
        'stock email stops': '原装邮件停止',
        'stock file manager app': '原装文件管理器应用',
        'stock file manager stops': '原装文件管理器停止',
        'stock gallery stops': '原装相册停止',
        'stock music player stops': '原装音乐播放器停止',
        'stock recorder app': '原装录音机应用',
        'streaming DRM may break': '流媒体 DRM 可能损坏',
        'stylus features stop': '手写笔功能停止',
        'support and module diagnostics stop': '支持和模块诊断停止',
        'thermal / performance tuning changes': '散热/性能调优发生变化',
        'transit and payment account stops': '交通和支付账户停止',
        'video creation stops': '视频创作停止',
        'visual voicemail stops': '可视语音信箱停止',
        'vivo Cloud sync stops; sign out first if unsure': 'vivo 云同步停止；不确定时请先退出登录',
        'voice recorder and recordings access stop': '录音机和录音访问停止',
        'voice recorder stops': '录音机停止',
        'voice unlock feature stops': '语音解锁功能停止',
        'voice wake-up stops': '语音唤醒停止',
        'wallet cards stop working': '钱包卡片停止工作',
        'wallet widget stops': '钱包小组件停止',
        'wallpaper picker may break': '壁纸选择器可能损坏',
        'wallpaper picker stops': '壁纸选择器停止',
        'wallpaper settings may break': '壁纸设置可能损坏',
        'watch pairing and health data sync stop': '手表配对和健康数据同步停止',
        'weather feature stops': '天气功能停止',
        'weather widget may stop updating': '天气小组件可能停止更新',
    },
}


def dep_warning_text(pkg):
    """Peringatan dependensi dalam bahasa yang dipilih."""
    text = DEPENDENCY_WARNINGS.get(pkg, "")
    return DEPENDENCY_WARNINGS_TR.get(LANG, {}).get(text, text)


def format_gb(df_value):
    m = re.fullmatch(r"([\d.]+)([KMGT]?)", str(df_value).strip(), re.I)
    if not m:
        return str(df_value)
    try:
        value = float(m.group(1))
    except Exception:
        return str(df_value)
    unit = m.group(2).upper()
    kb = value * {"": 1, "K": 1, "M": 1024, "G": 1024 ** 2, "T": 1024 ** 3}[unit]
    gb = kb / 1024 ** 2
    if gb < 0.1:
        return f"{kb / 1024:.0f} MB"
    return f"{gb:.1f} GB"


def preflight(installed):
    section("Pre-flight check", C.CYAN)
    info(T("preflight_device", device=device_label()))
    stats = device_stats(allow_rish=True)
    m = re.match(r"(\d+)", str(stats.get("battery") or ""))
    if m:
        level = int(m.group(1))
        if level < 20:
            warn(T("battery_low", n=level))
        else:
            ok(T("battery_ok", n=level) + f"  {meter(level)}")
    else:
        warn(T("battery") + ": " + T("unknown_value"))
    dim("    " + T("free_space", free=stats.get("free")
                   or T("unknown_value")))
    if detect_device()[2] not in BRAND_PREFIXES:
        warn(T("unknown_brand_note"))
    defaults = default_packages()
    if defaults:
        dim("    " + T("defaults_protected", n=len(defaults)))
    elif defaults is None:
        warn(T("query_failed"))
    log_event(f"PREFLIGHT device={device_label()}")


def make_restore_point(title):
    try:
        SESSION_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = SESSION_DIR / f"restore-point-{stamp}.txt"
    backup = backup_record()
    disabled_result = disabled_packages_result()
    if disabled_result is None:
        return None
    disabled = sorted(disabled_result)
    text = (f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
            f"# Restore point before: {title} | {device_label()} | "
            f"{datetime.now():%Y-%m-%d %H:%M}\n"
            f"# Backup entries ({len(backup)}):\n"
            + "".join(pkg + "\n" for pkg in backup)
            + f"# Disabled packages ({len(disabled)}):\n"
            + "".join(f"# {pkg}\n" for pkg in disabled))
    if not write_text_safe(path, text):
        return None
    log_event(f"RESTORE POINT {path.name}")
    return path


def record_exclusions(excluded_pkgs):
    if not excluded_pkgs or YES_MODE:
        return
    counts = {}
    try:
        for line in EXCLUDE_FILE.read_text(errors="replace").splitlines():
            pkg, _, n = line.rpartition(" ")
            value = safe_int(n, 0, 1000000)
            if valid_package(pkg) and value is not None:
                counts[pkg] = value
    except Exception:
        pass
    for pkg in excluded_pkgs:
        counts[pkg] = counts.get(pkg, 0) + 1
    try:
        EXCLUDE_FILE.write_text(
            "".join(f"{p} {n}\n" for p, n in sorted(counts.items())))
    except Exception:
        pass
    repeat = [p for p in excluded_pkgs if counts.get(p, 0) >= 2
              and p not in keep_list()]
    for pkg in repeat:
        answer = prompt(
            f"{C.BOLD}" + T("exclude_repeat_q", pkg=pkg, n=counts[pkg])
            + C.RESET).strip().lower()
        if answer == "y":
            if not append_text_safe(KEEP_FILE, pkg + "\n"):
                warn(T("write_failed", path=str(KEEP_FILE)))
                continue
            ok(T("added_keep_list", pkg=pkg))
            log_event(f"KEEP LIST ADD {pkg}")


def preview_targets(targets, protected, keep, uninstall_set=None, pool=None):
    uninstall_set = set(uninstall_set or ()) & set(targets)
    section(f"Preview - {len(targets)} packages", C.BLUE)
    usage = last_used_map() if any(p in CAUTION for p in targets) else {}
    if usage:
        targets = sorted(
            targets,
            key=lambda p: (0 if p in CAUTION else 1,
                           usage.get(p, 0), app_label(p, online=False)))
    warnings = [p for p in targets if p in DEPENDENCY_WARNINGS]
    if warnings:
        print(f"{C.YELLOW}{T('dep_warnings', n=len(warnings))}{C.RESET}")
        for p in warnings:
            title = f"  {C.YELLOW}!{C.RESET} {_tint(C.YELLOW)}{C.BOLD}{app_label(p)}{C.RESET} {C.DIM}{C.GRAY}({p}){C.RESET}"
            if _visible(title) <= WIDTH:
                print(_ensure_color(title, C.WHITE))
            else:
                for j, chunk in enumerate(_wrap_text(
                        app_label(p), max(10, WIDTH - 4))):
                    mark = f"{C.YELLOW}!{C.RESET} " if j == 0 else "  "
                    print(f"  {mark}{_tint(C.YELLOW)}{C.BOLD}"
                          f"{chunk}{C.RESET}")
                for j, pkg_line in enumerate(_wrap_package(
                        p, max(10, WIDTH - 6))):
                    print(f"    {C.DIM}{C.GRAY}"
                          f"{'(' if j == 0 else ' '}{pkg_line}"
                          f"{')' if j == len(_wrap_package(p, max(10, WIDTH - 6))) - 1 else ''}"
                          f"{C.RESET}")
            _wrap_print("    ", f"{C.YELLOW}{dep_warning_text(p)}{C.RESET}")
        print()
    reasons = protected if isinstance(protected, dict) else {p: "default app" for p in protected}
    pool_set = set(pool) if pool is not None else set(targets)
    skipped = sorted((set(reasons) | set(keep)) & pool_set
                     & set(SAFE + CAUTION))
    if skipped:
        print(f"{C.CYAN}{T('protected_skipped', n=len(skipped))}{C.RESET}")
        for p in skipped:
            reason = tr_reason(reasons.get(p, "keep list"))
            list_row(f"  {C.CYAN}*{C.RESET} {app_label(p)} {C.DIM}{C.GRAY}{p} ({reason}){C.RESET}")
        print()
    if uninstall_set:
        warn(T("uninstall_note"))
        warn(T("uninstall_warn"))
        if any(p in CAUTION for p in uninstall_set):
            warn(T("uninstall_caution_warn"))
    if YES_MODE:
        return targets

    selected = set()
    ever_selected = set()
    page_size = 8 if LARGE_TEXT else 15
    pages = max(1, (len(targets) + page_size - 1) // page_size)
    page = 0
    notice = ""

    last_page = [-1]

    def render_page(with_header, stagger=False):
        nonlocal notice
        if with_header:
            clear()
            section(f"Preview - {len(targets)} packages", C.BLUE)
            if any(p in CAUTION for p in targets):
                print_mascot("surprised", "mascot_caution_line",
                             center=False)
            if warnings or skipped:
                dim(T("warning_counts", w=len(warnings), s=len(skipped)))
            if notice:
                warn(notice)
                notice = ""
        start = page * page_size
        for i in range(start + 1, min(start + page_size, len(targets)) + 1):
            p = targets[i - 1]
            tag = "CAUTION" if p in CAUTION else "SAFE"
            color = C.YELLOW if tag == "CAUTION" else C.GREEN
            box = (_chip("x", C.GREEN) if i in selected
                   else f"{C.GRAY}[   ]{C.RESET}")
            badge_text = tag if WIDTH >= 40 else tag[0]
            badge = _pill(badge_text, color, filled=True)
            used_label = (last_used_label(p, usage)
                          if tag == "CAUTION" else "")
            right = badge
            if used_label and WIDTH >= 46 and not LARGE_TEXT:
                right = (f"{C.GRAY}{used_label}{C.RESET} " + badge)
            name_room = max(8, WIDTH - 11 - _visible(right) - 1)
            name_chunks = _wrap_text(app_label(p), name_room)
            name = f"{_tint(color)}{C.BOLD}{name_chunks[0]}{C.RESET}"
            left = f" {C.GRAY}{i:3d}{C.RESET} {box} {name}"
            gap = WIDTH - _visible(left) - _visible(right) - 1
            print(left + " " * max(1, gap) + right)
            for chunk in name_chunks[1:]:
                print(f"           {_tint(color)}{C.BOLD}{chunk}{C.RESET}")
            reason = package_reason(p)
            if p in DEPENDENCY_WARNINGS:
                reason = ""
            action = (T("action_uninstall") if p in uninstall_set
                      else T("action_disable"))
            detail_plain = p + (f" - {reason}" if reason else "") \
                + f" [{action}]"
            if used_label and (WIDTH < 46 or LARGE_TEXT):
                detail_plain += f" | {T('last_used')}: {used_label}"
            if 8 + _visible(detail_plain) <= WIDTH:
                detail = f"{C.DIM}{C.GRAY}{p}{C.RESET}"
                if reason:
                    detail += f" {C.GRAY}- {reason}{C.RESET}"
                act_color = C.RED if p in uninstall_set else C.GREEN
                detail += f" {act_color}[{action}]{C.RESET}"
                if used_label and (WIDTH < 46 or LARGE_TEXT):
                    detail += (f" {C.DIM}{C.GRAY}| {T('last_used')}: "
                               f"{used_label}{C.RESET}")
                print(f"      {C.DIM}{C.GRAY}|{C.RESET} {detail}")
            else:
                for pkg_line in _wrap_package(p, max(10, WIDTH - 7)):
                    print(f"       {C.DIM}{C.GRAY}{pkg_line}{C.RESET}")
                extra = (f"{reason} [{action}]" if reason
                         else f"[{action}]")
                if used_label and (WIDTH < 46 or LARGE_TEXT):
                    extra = (f"{extra} | {T('last_used')}: {used_label}"
                             if extra else
                             f"{T('last_used')}: {used_label}")
                if extra:
                    for j, line in enumerate(
                            _wrap_text(extra, max(10, WIDTH - 9))):
                        prefix = (f"       {C.GRAY}-{C.RESET} "
                                  if j == 0 else "         ")
                        print(f"{prefix}{C.GRAY}{line}{C.RESET}")
            _density_blank()
            if stagger:
                stagger_sleep(page_size)
        print()
        if page != last_page[0]:
            last_page[0] = page
        page_bar = ""
        if pages > 1:
            segs = min(pages, 10)
            done_segs = max(1, round(segs * (page + 1) / pages))
            page_bar = (f"  {C.GRAY}{T('page')}{C.RESET} {C.GRAY}[{C.RESET}"
                        f"{gradient('#' * done_segs)}"
                        f"{C.GRAY}{'-' * (segs - done_segs)}]{C.RESET} "
                        f"{C.WHITE}{page + 1}/{pages}{C.RESET}")
        status = _pill(f"{T('selected')} {len(selected)}/"
                       f"{len(targets)}", C.CYAN, filled=True)
        if page_bar and _visible(status) + _visible(page_bar) <= WIDTH:
            status += page_bar
        elif page_bar:
            status += "\n" + page_bar.strip()
        hint = T("check_hint",
                 pages=T("pages_hint") if pages > 1 else "")
        sticky_footer(status, hint)
    first_render = True
    while True:
        render_page(not first_render, stagger=first_render)
        first_render = False
        previous = set_redraw(lambda: render_page(True))
        try:
            answer = prompt(
                lambda: f"{C.CYAN}>>{C.RESET} {C.BOLD}"
                        + (T("tick_prompt_short") if WIDTH < 48 or LARGE_TEXT
                           else T("tick_prompt"))
                        + C.RESET).strip()
        finally:
            set_redraw(previous)
        lowered = answer.lower()
        if lowered in ("q", "0"):
            return None
        if lowered == "":
            if not selected:
                notice = T("nothing_selected")
                continue
            break
        if lowered == "n" and page < pages - 1:
            page += 1
            continue
        if lowered == "p" and page > 0:
            page -= 1
            continue
        if lowered == "all":
            selected = set(range(1, len(targets) + 1))
            ever_selected |= selected
            continue
        if lowered == "none":
            selected = set()
            ever_selected = set()
            continue
        if lowered.startswith("only") or lowered.startswith("+"):
            picked = parse_exclude(answer[4:] if lowered.startswith("only")
                                   else answer[1:], len(targets))
            if picked:
                selected = picked
                ever_selected |= picked
            else:
                notice = T("no_valid")
            continue
        toggled = parse_exclude(answer, len(targets))
        if not toggled:
            notice = T("type_numbers")
            continue
        for i in toggled:
            selected.symmetric_difference_update({i})
        ever_selected |= selected
    chosen = [targets[i - 1] for i in sorted(selected)]
    excluded = [targets[i - 1] for i in sorted(ever_selected - selected)]
    if excluded:
        record_exclusions(excluded)
    if chosen:
        clear()
        section(T("will_act", n=len(chosen)), C.CYAN)
        if any(p in uninstall_set for p in chosen):
            warn(T("uninstall_warn"))
        for i, p in enumerate(chosen, 1):
            act = (T("action_uninstall") if p in uninstall_set
                   else T("action_disable"))
            act_color = C.RED if p in uninstall_set else C.GREEN
            line = (f" {C.GRAY}{i:3d}{C.RESET} "
                    f"{C.WHITE}{C.BOLD}{app_label(p)}{C.RESET} "
                    f"{act_color}[{act}]{C.RESET} "
                    f"{C.DIM}{C.GRAY}:: {p}{C.RESET}")
            if _visible(line) <= WIDTH:
                print(line)
            else:
                for j, chunk in enumerate(_wrap_text(
                        app_label(p), max(10, WIDTH - 5))):
                    num = f"{i:3d}" if j == 0 else "   "
                    print(f" {C.GRAY}{num}{C.RESET} "
                          f"{C.WHITE}{C.BOLD}{chunk}{C.RESET}")
                for j, pkg_line in enumerate(_wrap_package(
                        p, max(10, WIDTH - 8))):
                    print(f"     {C.DIM}{C.GRAY}"
                          f"{':: ' if j == 0 else '   '}{pkg_line}"
                          f"{C.RESET}")
                for act_line in _wrap_text(f"[{act}]", max(10, WIDTH - 5)):
                    print(f"     {act_color}{act_line}{C.RESET}")
            stagger_sleep(len(chosen))
    return chosen

def _disable_batch(packages, title, caution=False, dry_run=False):
    installed = installed_packages()
    if installed is None:
        err(T("query_failed"))
        pause()
        return False
    if not dry_run:
        preflight(installed)
        setup_state = setup_complete_state()
        if setup_state is False:
            warn(T("setup_incomplete"))
            if YES_MODE:
                err(T("cancelled"))
                return False
            if prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('setup_incomplete_q')}{C.RESET}").strip().lower() != "y":
                warn(T("cancelled"))
                pause()
                return False
        elif setup_state is None:
            warn(T("setup_unknown"))
    defaults = default_packages()
    accessibility = enabled_accessibility_packages()
    if defaults is None or accessibility is None:
        err(T("query_failed"))
        pause()
        return False
    protected = {pkg: "default app" for pkg in defaults}
    for pkg in accessibility:
        protected.setdefault(pkg, "accessibility service in use")
    keep = keep_list()
    disabled_before = disabled_packages_result()
    if disabled_before is None:
        err(T("query_failed"))
        pause()
        return False
    targets = [pkg for pkg in dict.fromkeys(packages)
               if valid_package(pkg) and pkg in installed
               and (pkg in SAFE_SET or pkg in CAUTION_SET)
               and not is_never(pkg) and brand_relevant(pkg)
               and pkg not in protected and pkg not in keep
               and not (disabled_before is not None
                        and pkg in disabled_before)]
    protected.update(last_app_protected(
        installed, targets, defaults=defaults, disabled=disabled_before))
    targets = [pkg for pkg in targets if pkg not in protected]
    if not targets:
        warn(T("no_installed"))
        dim(T("or_protected"))
        pause()
        return False
    user_pkgs = user_packages_result()
    if user_pkgs is None:
        warn(T("query_failed"))
    uninstall_set = {pkg for pkg in targets
                     if uninstall_eligible(pkg, user_pkgs)}
    targets = preview_targets(targets, protected, keep, uninstall_set,
                              pool=packages)
    if targets is None:
        warn(T("cancelled"))
        pause()
        return False
    if not targets:
        warn(T("nothing_left"))
        pause()
        return False
    uninstall_set &= set(targets)
    disable_set = [pkg for pkg in targets if pkg not in uninstall_set]
    if dry_run:
        ok(T("dry_run_split", u=len(uninstall_set), d=len(disable_set)))
        if uninstall_set:
            warn(T("uninstall_warn"))
            if any(p in CAUTION for p in uninstall_set):
                warn(T("uninstall_caution_warn"))
        pause()
        return True
    clear_data = CLEAR_DATA_MODE and bool(disable_set)
    if not clear_data and not YES_MODE and disable_set:
        warn(T("clear_warn"))
        dim(T("clear_detail"))
        if any(pkg in CAUTION for pkg in targets):
            dim(T("clear_caution"))
        prompt_hint(T("keep_data_hint"))
        clear_data = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('clear_q')}{C.RESET}").strip().lower() == "y"
    caution_count = sum(1 for pkg in targets if pkg in CAUTION)
    summary_box("CONFIRM", [
        (T("will_uninstall_label"),
         f"{len(uninstall_set)} {T('package_s')}"),
        (T("will_disable_only"), f"{len(disable_set)} {T('package_s')}"),
        (T("of_which"), f"{caution_count} CAUTION" if caution_count else T("all_safe")),
        (T("clear_data"), T("clear_yes") if clear_data else T("no")),
        (T("restore_point"), T("restore_point_val")),
        (T("reversible"), T("reversible_disable_only") if uninstall_set else T("reversible_val")),
    ])
    if uninstall_set:
        warn(T("uninstall_warn"))
        if any(p in CAUTION for p in uninstall_set):
            warn(T("uninstall_caution_warn"))
    if caution or caution_count:
        warn(T("features_warn"))
    if uninstall_set:
        if not YES_MODE and prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('type_uninstall')}{C.RESET}").strip() != "UNINSTALL":
            warn(T("cancelled"))
            pause()
            return False
    elif caution or caution_count:
        if not YES_MODE and prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('type_disable')}{C.RESET}").strip() != "DISABLE":
            warn(T("cancelled"))
            pause()
            return False
    elif not YES_MODE:
        if prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('disable_q', n=len(targets))}{C.RESET}").strip().lower() != "y":
            warn(T("cancelled"))
            pause()
            return False
    restore_point = make_restore_point(title)
    if restore_point is None:
        err(T("restore_point_failed"))
        pause()
        return False
    dim(f"{T('restore_point')}: {restore_point.name}")
    try:
        SESSION_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    session_file = SESSION_DIR / f"session-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.txt"
    if not write_text_safe(
            session_file,
            f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
            f"# Session: {title} | {device_label()} | "
            f"{datetime.now():%Y-%m-%d %H:%M}\n"):
        warn(T("session_write_failed"))
    def record_session(text):
        if not append_text_safe(session_file, text):
            warn(T("session_write_failed"))
    log_event(f"DISABLE START {title} targets={len(targets)} device={device_label()}")
    section(f"{title} - {len(targets)} packages", C.BLUE)
    done_ok = 0
    done_safe = 0
    done_caution = 0
    done_uninstalled = 0
    done_packages = []
    uninstalled_packages = []
    cleared = 0
    disable_total = len(disable_set)
    uninstall_total = len(uninstall_set)
    for i, pkg in enumerate(targets, 1):
        if pkg in uninstall_set:
            if uninstall_pkg(pkg, installed, user_pkgs, quiet=True):
                done_ok += 1
                done_uninstalled += 1
                done_packages.append(pkg)
                uninstalled_packages.append(pkg)
                list_row(f"{C.GREEN}+{C.RESET} {pkg} {C.RED}[{T('action_uninstall')}]{C.RESET}")
                record_session(f"# uninstalled: {pkg}\n")
                log_event(f"UNINSTALLED {pkg}")
            else:
                list_row(f"{C.YELLOW}!{C.RESET} {pkg}")
                log_event(f"UNINSTALL FAILED {pkg}")
                if not YES_MODE and prompt(
                        f"{C.CYAN}>>{C.RESET} {C.BOLD}"
                        f"{T('uninstall_fallback_q')}{C.RESET}"
                        ).strip().lower() == "y":
                    uninstall_total -= 1
                    disable_total += 1
                    result = disable_pkg(pkg, installed, quiet=True)
                    if result:
                        done_ok += 1
                        done_packages.append(pkg)
                        if pkg in CAUTION:
                            done_caution += 1
                        else:
                            done_safe += 1
                        if clear_data and result is True:
                            if clear_pkg_data(pkg):
                                cleared += 1
                                log_event(f"DATA CLEARED {pkg}")
                            else:
                                warn(T("clear_failed_pkg", pkg=pkg))
                        if result is True:
                            record_session(pkg + "\n")
                        log_event(f"DISABLED {pkg} (uninstall fallback)")
        else:
            result = disable_pkg(pkg, installed, quiet=True)
            if result:
                done_ok += 1
                done_packages.append(pkg)
                if pkg in CAUTION:
                    done_caution += 1
                else:
                    done_safe += 1
                data_cleared = False
                if clear_data and result is True:
                    data_cleared = clear_pkg_data(pkg)
                    if data_cleared:
                        cleared += 1
                        log_event(f"DATA CLEARED {pkg}")
                    else:
                        warn(T("clear_failed_pkg", pkg=pkg))
                        log_event(f"DATA CLEAR FAILED {pkg}")
                list_row(f"{C.GREEN}+{C.RESET} {pkg}" + (f" {C.GRAY}{T('data_cleared_mark')}{C.RESET}" if data_cleared else ""))
                if result is True:
                    record_session(pkg + "\n")
                log_event(f"DISABLED {pkg}")
            else:
                list_row(f"{C.YELLOW}!{C.RESET} {pkg}")
                log_event(f"DISABLE FAILED {pkg}")
        progress(i, len(targets), app_label(pkg, online=False))
    log_event(f"DISABLE DONE {title} ok={done_ok}/{len(targets)} uninstalled={done_uninstalled} cleared={cleared}")
    healthy = health_check()
    success_animation(done_ok, len(targets), T("disabled_label"))
    summary_box("RESULT", [
        (T("disabled_label"),
         f"{done_safe + done_caution}/{disable_total} {T('package_s')}"),
        (T("uninstalled_label"),
         f"{done_uninstalled}/{uninstall_total} {T('package_s')}"),
        (T("failed"), str(len(targets) - done_ok)),
        (T("data_cleared"), f"{cleared} {T('package_s')}" if clear_data else T("no")),
        (T("health"), "OK" if healthy else T("health_warn")),
        (T("backup_entries"), str(backup_count())),
        (T("uninstalled_record"), str(len(uninstalled_record()))),
    ], animate=True)
    if done_uninstalled:
        warn(T("restore_uninstalled_note", n=done_uninstalled))
    show_result_card(done_safe, done_caution,
                     batch_packages=done_packages,
                     batch_uninstalled=done_uninstalled,
                     failed=len(targets) - done_ok,
                     cleared=cleared if clear_data else 0,
                     source=title, protected_count=len(protected))
    dim(T("backup_label", name=BACKUP_FILE.name))
    dim(T("session_label", name=session_file.name))
    offer_reboot()
    pause()
    return done_ok == len(targets) and done_ok > 0


def scan():
    header("Scan packages")
    section("Scan packages", C.BLUE)
    if not check_rish():
        pause()
        return False
    info(T("scan_detected", device=device_label()))
    installed = run_with_spinner(T("scan_reading"), installed_packages)
    if installed is None:
        err(T("query_failed"))
        pause()
        return False
    defaults = default_packages()
    accessibility = enabled_accessibility_packages()
    disabled_result = disabled_packages_result()
    keep = keep_list()
    user_pkgs = user_packages_result()
    scan_ok = None not in (defaults, accessibility, disabled_result,
                           user_pkgs)
    if not scan_ok:
        warn(T("query_failed"))
    safe_found = [p for p in SAFE if p in installed and brand_relevant(p)]
    caution_found = [p for p in CAUTION if p in installed and brand_relevant(p)]
    never_found = [p for p in sorted(NEVER) if p in installed and brand_relevant(p)]
    disabled_set = disabled_result or set()
    protected = set(defaults or ()) | set(accessibility or ()) | set(keep)
    if defaults is None or accessibility is None:
        protected.update(safe_found + caution_found)
    protected.update(last_app_protected(
        installed, safe_found + caution_found,
        defaults=defaults or (), disabled=disabled_result))
    already_disabled = len([p for p in safe_found + caution_found
                            + never_found if p in disabled_set])
    uninstallable = len([p for p in safe_found + caution_found
                         if p not in protected
                         and uninstall_eligible(p, user_pkgs)])

    summary_box(T("scan_summary"), [
        (T("device"), device_label()),
        (T("safe_found"), str(len(safe_found))),
        (T("caution_found"), str(len(caution_found))),
        (T("blocked_here"), str(len(never_found))),
        (T("already_disabled_label"),
         str(already_disabled) if disabled_result is not None
         else T("unknown_value")),
        (T("scan_uninstallable"), str(uninstallable)),
        (T("keep_list"), str(len(keep))),
        (T("battery"),
         device_stats(allow_rish=True).get("battery")
         or T("unknown_value")),
        (T("storage"),
         (device_stats(allow_rish=True).get("free") + " "
          + T("free").lower())
         if device_stats(allow_rish=True).get("free")
         else T("unknown_value")),
    ], animate=True)
    class_total = max(1, len(safe_found) + len(caution_found)
                      + len(never_found))
    for label, found, color in (("SAFE", safe_found, C.GREEN),
                                ("CAUTION", caution_found, C.YELLOW),
                                ("BLOCKED", never_found, C.RED)):
        pct = round(100 * len(found) / class_total)
        bar_w = max(4, min(14, WIDTH - 27))
        filled = round(bar_w * len(found) / class_total)
        bar = (gradient_phase("#" * filled, filled / max(1, bar_w))
               + f"{C.GRAY}{'-' * (bar_w - filled)}{C.RESET}")
        list_row(f" {_rail(color)} {_pill(label, color, filled=True)} "
                 f"{C.CYAN}{C.BOLD}[{C.RESET}{bar}"
                 f"{C.CYAN}{C.BOLD}]{C.RESET} "
                 f"{C.WHITE}{C.BOLD}{len(found)}{C.RESET} "
                 f"{C.GRAY}{pct}%{C.RESET}")
    print(f"\n{C.CYAN}{T('by_category_head')}{C.RESET}")
    cat_total = max(1, len(safe_found) + len(caution_found))
    cat_counts = [(cat, len([p for p in safe_found + caution_found
                              if categorize(p) == cat]))
                  for cat in CATEGORIES]
    cat_w = max(_visible(cat_name(cat)) for cat, _n in cat_counts)
    bar_width = 10 if WIDTH >= 44 else 6
    for cat, n in cat_counts:
        filled = round(bar_width * n / cat_total)
        bar = (gradient_phase("#" * filled, filled / bar_width)
               + f"{C.GRAY}{'-' * (bar_width - filled)}{C.RESET}")
        count_bar = f"{n:>3} {C.GRAY}[{C.RESET}{bar}{C.GRAY}]{C.RESET}"
        if 3 + cat_w + 1 + _visible(count_bar) <= WIDTH:
            list_row(f" {_rail(C.BLUE)} {_pad(cat_name(cat), cat_w)} "
                     + count_bar)
        else:
            for j, chunk in enumerate(
                    _wrap_text(cat_name(cat), max(10, WIDTH - 3))):
                if j == 0:
                    list_row(f" {_rail(C.BLUE)} {chunk}")
                else:
                    list_row(f"   {chunk}")
            list_row("   " + count_bar)
        stagger_sleep(len(CATEGORIES), 0.15)
    usage = last_used_map() if caution_found else {}
    scan_lines = _export_header(T("scan_title"), [
        ("SAFE", len(safe_found)), ("CAUTION", len(caution_found)),
        ("BLOCKED", len(never_found)),
        (T("already_disabled_label"),
         already_disabled if disabled_result is not None
         else T("unknown_value")),
        (T("scan_uninstallable"), uninstallable),
        (T("keep_list"), len(keep)),
    ])
    for heading, group in ((T("safe_heading", n=len(safe_found)), safe_found),
                           (T("caution_heading", n=len(caution_found)), caution_found),
                           (T("blocked_heading", n=len(never_found)), never_found)):
        scan_lines.append("")
        scan_lines.append(">> " + heading.lstrip("* ").upper())
        if not group:
            scan_lines.append("- " + T("none_found"))
        for pkg in group:
            name = _card_ascii(app_label(pkg, online=False))
            marks = []
            if pkg in disabled_set:
                marks.append(T("disabled").lower())
            if pkg in SAFE or pkg in CAUTION:
                if pkg in protected:
                    marks.append(T("action_disable_protected"))
                elif uninstall_eligible(pkg, user_pkgs):
                    marks.append(T("action_uninstall"))
                else:
                    marks.append(T("action_disable"))
            else:
                marks.append(T("blocked"))
            suffix = f" ({', '.join(marks)})" if marks else ""
            _export_entry(scan_lines, name, pkg, suffix)
            if group is caution_found:
                scan_lines.append(f"  {T('last_used')}: {last_used_label(pkg, usage)}")
    scan_lines.append("")
    scan_lines.append(T("uninstall_note"))
    scan_lines.append(T("scan_note"))
    _export_footer(scan_lines)
    scan_text = "\n".join(scan_lines)
    home_ok = write_text_safe(SCAN_FILE, scan_text) if scan_ok else False
    sd_ok = _write_to_sd(SCAN_SD, scan_text) if scan_ok else False
    if home_ok or sd_ok:
        dim(T("scan_saved"))
        dim(f"    {SCAN_SD if sd_ok else SCAN_FILE}")
        if not sd_ok:
            dim("    " + T("copy_failed"))
    elif scan_ok:
        warn(T("write_failed", path=str(SCAN_FILE)))
    if detect_device()[2] not in BRAND_PREFIXES:
        warn(T("unknown_brand_note"))

    dim(T("uninstall_note"))

    def scan_mark(pkg):
        if pkg in SAFE or pkg in CAUTION:
            if pkg in protected:
                mark = f" [{T('action_disable_protected')}]"
            elif uninstall_eligible(pkg, user_pkgs):
                mark = f" [{T('action_uninstall')}]"
            else:
                mark = f" [{T('action_disable')}]"
        else:
            mark = f" [{T('blocked')}]"
        if pkg in disabled_set:
            mark += f" ({T('disabled').lower()})"
        return mark

    groups = ((T("safe_heading", n=len(safe_found)), C.GREEN, "+",
               safe_found),
              (T("caution_heading", n=len(caution_found)), C.YELLOW, "!",
               caution_found),
              (T("blocked_heading", n=len(never_found)), C.RED, "x",
               never_found))
    entries = []
    for heading, color, marker, group in groups:
        entries.append((heading, color, marker, None))
        if group:
            entries.extend((heading, color, marker, pkg) for pkg in group)
        else:
            entries.append((heading, color, marker, ""))
    total_found = len(safe_found) + len(caution_found) + len(never_found)

    def render_entry(entry):
        heading, color, marker, pkg = entry
        if pkg is None:
            list_row(f"\n{color}{C.BOLD}{heading}{C.RESET}")
            return
        if pkg == "":
            dim("  " + T("none_found"))
            return
        name = app_label(pkg)
        if pkg in caution_found:
            name += (f" {C.DIM}{C.GRAY}{T('last_used')}: "
                     f"{last_used_label(pkg, usage)}{C.RESET}")
        list_row(f"  {color}{marker}{C.RESET} {name}")
        list_row(f"    {C.DIM}{C.GRAY}{pkg}{C.RESET}")
        list_row(f"    {C.DIM}{C.GRAY}{scan_mark(pkg).strip()}{C.RESET}")

    page_size = 6 if LARGE_TEXT else 10
    if CLI_MODE or total_found <= page_size:
        for entry in entries:
            render_entry(entry)
    else:
        pages = []
        current = []
        current_pkgs = 0
        for entry in entries:
            is_heading = entry[3] is None
            is_pkg = entry[3] not in (None, "")
            if current and current_pkgs >= page_size and (is_heading or is_pkg):
                pages.append(current)
                current = []
                current_pkgs = 0
            if is_heading and current and current_pkgs >= page_size - 1:
                pages.append(current)
                current = []
                current_pkgs = 0
            current.append(entry)
            if is_pkg:
                current_pkgs += 1
        if current and any(e[3] for e in current):
            pages.append(current)
        elif current and pages:
            pages[-1].extend(current)
        elif current:
            pages.append(current)
        page = 0
        while True:
            page_entries = pages[page]
            shown_pkgs = [e[3] for e in page_entries if e[3]]
            first = sum(1 for pg in pages[:page] for e in pg if e[3]) + 1
            last = first + len(shown_pkgs) - 1 if shown_pkgs else first - 1

            def render_page(page_entries=page_entries, page=page,
                            first=first, last=last):
                header("Scan packages")
                section("Scan packages", C.BLUE)
                dim(T("uninstall_note"))
                for entry in page_entries:
                    render_entry(entry)
                print()
                status = _pill(
                    T("scan_showing", a=first, b=last, n=total_found),
                    C.CYAN, filled=True)
                status += (f"  {C.GRAY}{T('page')}{C.RESET} "
                           f"{C.WHITE}{page + 1}/{len(pages)}{C.RESET}")
                sticky_footer(status, T("scan_page_hint"))

            render_page()
            answer = menu_prompt(
                f"{C.CYAN}>>{C.RESET} {C.BOLD}"
                f"{T('scan_page_hint')}: {C.RESET}",
                render_page).strip().lower()
            if answer in ("", "q", "0"):
                break
            if answer == "n" and page < len(pages) - 1:
                page += 1
            elif answer == "p" and page > 0:
                page -= 1
            else:
                warn(T("invalid"))
                pause()

    dim(T("scan_note"))
    log_event(f"SCAN safe={len(safe_found)} caution={len(caution_found)} blocked={len(never_found)}")
    pause()
    return bool(scan_ok and (home_ok or sd_ok))

# --- Mode Root: hapus bloatware permanen ---
PERMANENT_FILE = HOME / "debloat-permanent.txt"
PERMANENT_SD = Path("/sdcard/Debloater/debloat-permanent.txt")
PERMANENT_BACKUP_SD = "/sdcard/Debloater/permanent-backup"
_APK_PATH_RE = re.compile(
    r"^/(system|product|vendor|system_ext|data/app)/[A-Za-z0-9_.\-/]+$")


def _pkg_apk_paths(pkg):
    rc, out = rish_cmd(f"pm path {pkg}")
    paths = []
    if rc != 0:
        return paths
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("package:"):
            path = line.split(":", 1)[1].strip()
            if _APK_PATH_RE.match(path) and ".." not in path:
                paths.append(path)
    return paths


def _remount_rw():
    for target in ("/", "/system", "/product", "/vendor", "/system_ext"):
        rish_cmd(f"mount -o remount,rw {target} 2>/dev/null")


OVERLAY_MODULE = "/data/adb/modules/debloater_permanent"


def _overlay_apply(targets, backup_dir):
    """Partisi EROFS tidak bisa remount rw: tutup folder/file APK dengan
    whiteout modul KernelSU/Magisk (persisten tiap boot selama root aktif)
    plus bind mount kosong sekarang juga."""
    cmds = [f"mkdir -p {OVERLAY_MODULE}",
            f"printf '%s\n' 'id=debloater_permanent' "
            f"'name=Debloater Permanent Delete' 'version=v1.7' "
            f"'versionCode=17' 'author=GsmXteaM' "
            f"'description=Overlay hapus permanen Android-Debloater' "
            f"> {OVERLAY_MODULE}/module.prop",
            f"rm -f {OVERLAY_MODULE}/disable {OVERLAY_MODULE}/remove"]
    for target in targets:
        whiteout = OVERLAY_MODULE + target
        parent = whiteout.rsplit("/", 1)[0]
        cmds.append(f"mkdir -p {parent} && rm -rf {whiteout} && "
                    f"mknod {whiteout} c 0 0 && chmod 644 {whiteout}")
        empty = "/data/adb/debloater-empty"
        cmds.append(f"mkdir -p {empty}")
        if target.endswith(".apk"):
            cmds.append(f"nsenter -t 1 -m mount --bind /dev/null {target} "
                        f"2>/dev/null || mount --bind /dev/null {target}")
        else:
            cmds.append(f"nsenter -t 1 -m mount --bind {empty} {target} "
                        f"2>/dev/null || mount --bind {empty} {target}")
    rc, _ = rish_cmd(" && ".join(cmds))
    if rc == 0:
        rish_cmd("printf '%s\n' " + " ".join(targets) +
                 f" > {backup_dir}/overlay.txt")
    return rc == 0


def _overlay_remove(backup_dir):
    rc, out = rish_cmd(f"cat {backup_dir}/overlay.txt 2>/dev/null")
    if rc != 0 or not out:
        return
    for target in out.split():
        if target.startswith(("/system/", "/product/", "/vendor/",
                              "/system_ext/")) and ".." not in target:
            rish_cmd(f"nsenter -t 1 -m umount {target} 2>/dev/null; "
                     f"umount {target} 2>/dev/null; "
                     f"rm -rf {OVERLAY_MODULE}{target}")
    rish_cmd(f"rm -f {backup_dir}/overlay.txt")


def permanent_remove_pkg(pkg, installed):
    """Hapus permanen: backup APK, hapus file sistem, uninstall user 0.
    Hanya Mode Root, hanya SAFE/CAUTION, NEVER tetap diblokir."""
    if detect_backend() != "root":
        return False
    if not valid_package(pkg) or is_never(pkg) or (
            pkg not in SAFE_SET and pkg not in CAUTION_SET):
        print(f"{C.RED}x {T('status_blocked')}{C.RESET} {pkg}")
        return False
    if not installed or pkg not in installed:
        return False
    paths = _pkg_apk_paths(pkg)
    if not paths:
        print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("perm_path_missing")}{C.RESET}")
        return False
    # 1) Backup APK dulu ke /sdcard/Debloater/permanent-backup/<pkg>/
    #    Backup WAJIB terverifikasi; kalau gagal, batal sebelum menghapus
    #    apa pun (pm clear/uninstall/rm belum dijalankan).
    backup_dir = f"{PERMANENT_BACKUP_SD}/{pkg}"
    names = [path.rsplit("/", 1)[1] for path in paths]
    if len(set(names)) != len(names):
        print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("perm_backup_failed")}{C.RESET}")
        return False
    # Folder backup lama dibersihkan supaya split APK basi tidak ikut
    # terpasang ulang; paketnya masih terpasang, jadi backup bisa diulang.
    rc, _ = rish_cmd(f"rm -rf {backup_dir} && mkdir -p {backup_dir}")
    if rc != 0:
        print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("perm_backup_failed")}{C.RESET}")
        return False
    for path, name in zip(paths, names):
        rc, _ = rish_cmd(f"cp -f {path} {backup_dir}/{name}")
        if rc == 0:
            rc, _ = rish_cmd(f"test -s {backup_dir}/{name}")
        if rc != 0:
            print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("perm_backup_failed")}{C.RESET}")
            return False
    # 2) Hapus data + uninstall untuk user 0
    rish_cmd(f"pm clear {pkg}")
    rish_cmd(f"pm uninstall --user 0 {pkg}")
    # 3) Hapus file APK sistem secara permanen
    _remount_rw()
    removed = True
    rm_targets = []
    for path in paths:
        parent = path.rsplit("/", 1)[0]
        # Folder aplikasi .../app/<Nama> atau .../priv-app/<Nama> ikut
        # dihapus; base + split APK satu folder cukup dihapus sekali.
        target = parent if re.search(r"/(app|priv-app)/[^/]+$", parent) else path
        if target not in rm_targets:
            rm_targets.append(target)
    for target in rm_targets:
        if target in paths:
            rc, _ = rish_cmd(f"rm -f {target}")
        else:
            rc, _ = rish_cmd(f"rm -rf {target}")
        if rc != 0:
            removed = False
    rish_cmd("sync")
    # Berhasil permanen hanya kalau file APK-nya benar-benar hilang.
    # pm uninstall --user 0 saja tidak cukup: file bisa masih ada kalau
    # partisi read-only, dan itu tidak boleh dicatat sebagai permanen.
    files_gone = removed and all(
        rish_cmd(f"test ! -e {path}")[0] == 0 for path in paths)
    if not files_gone and _overlay_apply(rm_targets, backup_dir):
        files_gone = all(
            rish_cmd(f"test ! -e {path}")[0] == 0 for path in paths)
    if files_gone:
        append_text_safe(PERMANENT_FILE, pkg + "\n")
        _write_record_sd(PERMANENT_SD,
                         read_package_file(PERMANENT_FILE))
        log_event(f"PERMANENT {pkg}")
        print(f"{C.GREEN}+{C.RESET} {pkg} {C.GRAY}{T('perm_done_backup', path=backup_dir)}{C.RESET}")
        return True
    print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("perm_files_remain")}{C.RESET}")
    print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("perm_failed_ro")}{C.RESET}")
    return False



def permanent_single():
    header(T("perm_single"))
    section(T("perm_single"), C.RED)
    if detect_backend(force=True) != "root":
        err(T("perm_root_only"))
        pause()
        return False
    installed = installed_packages_result()
    if installed is None:
        err(T("shizuku_not_running"))
        pause()
        return False
    pool = ([(pkg, "SAFE") for pkg in SAFE
             if pkg in installed and not is_never(pkg)]
            + [(pkg, "CAUTION") for pkg in CAUTION
               if pkg in installed and not is_never(pkg)])
    if not pool:
        ok(T("perm_none_del"))
        pause()
        return False
    per_page = 15
    page = 0
    total_pages = (len(pool) + per_page - 1) // per_page
    while True:
        start = page * per_page
        for i, (pkg, tag) in enumerate(pool[start:start + per_page],
                                       start + 1):
            color = C.GREEN if tag == "SAFE" else C.YELLOW
            list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {color}{tag:7s}{C.RESET} "
                     f"{app_label(pkg, online=False)}")
            list_row(f"       {C.DIM}{C.GRAY}{pkg}{C.RESET}")
        dim(f"    ( {start + 1}-{min(start + per_page, len(pool))} / "
            f"{len(pool)} )  {page + 1}/{total_pages}  n/p")
        answer = prompt(
            f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('perm_pick')}{C.RESET} "
        ).strip().lower()
        if answer in ("0", "q", ""):
            return False
        if answer == "n" and page + 1 < total_pages:
            page += 1
            continue
        if answer == "p" and page > 0:
            page -= 1
            continue
        if answer.isdigit() and 1 <= int(answer) <= len(pool):
            pkg, tag = pool[int(answer) - 1]
            break
        warn(T("invalid"))
    section(T("perm_count", n=1), C.RED)
    list_row(f"  {tag}  {app_label(pkg, online=False)}")
    list_row(f"  {C.DIM}{C.GRAY}{pkg}{C.RESET}")
    print()
    confirm = prompt(
        f"{C.RED}{T('perm_confirm')}{C.RESET} ").strip()
    if confirm.upper() != T("perm_confirm_word"):
        warn(T("cancelled"))
        pause()
        return False
    done = permanent_remove_pkg(pkg, installed)
    ok(T("perm_done", done=1 if done else 0, total=1))
    dim("    " + T("perm_backup_at"))
    offer_reboot()
    pause()
    return done


def permanent_menu():
    while True:
        header(T("perm_menu"))
        section(T("perm_title_del"), C.RED)
        if detect_backend(force=True) != "root":
            err(T("perm_root_only"))
            dim("    " + T("perm_shizuku_note"))
            pause()
            break
        warn(T("perm_warn"))
        dim("    " + T("perm_note1"))
        dim("    " + T("perm_note2"))
        dim("    " + T("perm_note3"))
        dim("    " + T("perm_note4"))
        print()
        choice_row(1, T("perm_safe"), T("perm_recommended"),
                   note_below=True)
        choice_row(2, T("perm_caution"), T("perm_features"),
                   note_below=True)
        choice_row(3, T("perm_single"), T("perm_single_hint"),
                   note_below=True)
        choice_row(4, T("perm_reinstall"), T("perm_restore_hint"),
                   note_below=True)
        choice_row(0, T("back"), color=C.RED)
        choice = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ").strip()
        if choice == "3":
            permanent_single()
            continue
        if choice == "4":
            reinstall_from_backup()
            continue
        if choice in ("0", "q", ""):
            break
        if choice not in ("1", "2"):
            warn(T("invalid")); pause(); continue
        targets_list = SAFE if choice == "1" else CAUTION
        installed = installed_packages_result()
        if installed is None:
            err(T("shizuku_not_running"))
            pause()
            continue
        targets = [p for p in targets_list
                   if p in installed and not is_never(p)]
        if not targets:
            ok(T("perm_none_del"))
            pause()
            continue
        section(T("perm_count", n=len(targets)), C.RED)
        for pkg in targets[:30]:
            list_row(f"  {pkg}")
        if len(targets) > 30:
            dim("    " + T("perm_more", n=len(targets) - 30))
        print()
        confirm = prompt(
            f"{C.RED}{T('perm_confirm')}{C.RESET} ").strip()
        if confirm.upper() != T("perm_confirm_word"):
            warn(T("cancelled"))
            pause()
            continue
        done = 0
        for pkg in targets:
            if permanent_remove_pkg(pkg, installed):
                done += 1
        ok(T("perm_done", done=done, total=len(targets)))
        dim("    " + T("perm_backup_at"))
        offer_reboot()
        pause()
        continue


def _permanent_backup_packages():
    base = Path(PERMANENT_BACKUP_SD)
    result = []
    try:
        entries = sorted(base.iterdir()) if base.is_dir() else []
    except Exception:
        entries = []
    for entry in entries:
        if entry.is_dir() and valid_package(entry.name):
            apks = sorted(p.name for p in entry.glob("*.apk"))
            if apks:
                result.append((entry.name, apks))
    return result


def reinstall_from_backup():
    header(T("reinstall_title"))
    section(T("reinstall_section"), C.CYAN)
    if detect_backend(force=True) != "root":
        err(T("perm_root_only"))
        pause()
        return False
    backups = _permanent_backup_packages()
    if not backups:
        warn(T("reinstall_empty"))
        dim(f"    {PERMANENT_BACKUP_SD}")
        pause()
        return False
    for i, (pkg, apks) in enumerate(backups, 1):
        choice_row(i, pkg, f"{len(apks)} APK")
    choice_row("a", T("reinstall_all"), T("reinstall_pkgs", n=len(backups)))
    choice_row(0, T("back"), color=C.RED)
    choice = prompt(
        f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} "
    ).strip().lower()
    if choice in ("0", "q", ""):
        return False
    if choice == "a":
        selected = backups
    elif choice.isdigit() and 1 <= int(choice) <= len(backups):
        selected = [backups[int(choice) - 1]]
    else:
        warn(T("invalid"))
        pause()
        return False
    print()
    choice_row(1, T("reinstall_user"), T("reinstall_easy"))
    choice_row(2, T("reinstall_system"), T("reinstall_reboot"))
    mode = prompt(
        f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} "
    ).strip()
    if mode not in ("1", "2"):
        warn(T("cancelled"))
        pause()
        return False
    done = 0
    for pkg, apks in selected:
        folder = f"{PERMANENT_BACKUP_SD}/{pkg}"
        _overlay_remove(folder)
        if mode == "1":
            if len(apks) == 1:
                rc, out = rish_cmd(f"pm install -r {folder}/{apks[0]}")
            else:
                files = " ".join(f"{folder}/{a}" for a in apks)
                rc, out = rish_cmd(f"pm install-multiple -r {files}")
            success = rc == 0 and "success" in (out or "").lower()
        else:
            # Partisi EROFS tidak bisa ditulis langsung: pasang sebagai
            # aplikasi sistem lewat overlay modul KernelSU/Magisk, aktif
            # penuh setelah reboot (root aktif).
            dest = f"{OVERLAY_MODULE}/system/app/{pkg}"
            rish_cmd(f"mkdir -p {OVERLAY_MODULE} && printf '%s\n' "
                     f"'id=debloater_permanent' "
                     f"'name=Debloater Permanent Delete' 'version=v1.7' "
                     f"'versionCode=17' 'author=GsmXteaM' "
                     f"'description=Overlay hapus permanen Android-Debloater' "
                     f"> {OVERLAY_MODULE}/module.prop && "
                     f"rm -f {OVERLAY_MODULE}/disable "
                     f"{OVERLAY_MODULE}/remove && rm -rf {dest} && "
                     f"mkdir -p {dest}")
            copied = True
            for apk in apks:
                rc, _ = rish_cmd(f"cp -f {folder}/{apk} {dest}/")
                if rc == 0:
                    rc, _ = rish_cmd(f"test -s {dest}/{apk}")
                copied = copied and rc == 0
            rish_cmd(f"chmod 755 {dest} && chmod 644 {dest}/*.apk && sync")
            # Status uninstall user 0 dari hapus permanen masih menahan
            # paket; aktifkan lagi supaya terbaca tanpa menunggu reboot.
            rish_cmd(f"pm install-existing {pkg}")
            success = copied
        if success:
            done += 1
            log_event(f"REINSTALL {pkg} mode={mode}")
            print(f"{C.GREEN}+{C.RESET} {pkg}")
        else:
            print(f"{C.YELLOW}!{C.RESET} {pkg} {C.GRAY}{T("reinstall_failed")}{C.RESET}")
    ok(T("reinstall_done", done=done, total=len(selected)))
    if mode == "2" and done:
        dim("    " + T("reinstall_reboot_note"))
        offer_reboot()
    pause()
    return done > 0


def disable_safe(dry_run=False):
    header("Disable SAFE")
    section("Disable safe bloatware", C.GREEN)
    if not check_rish():
        pause()
        return False
    dim(T("safe_only_note"))
    return _disable_batch(SAFE, "Safe packages", dry_run=dry_run)


def disable_caution():
    header("Disable CAUTION")
    section("Disable caution list", C.YELLOW)
    if not check_rish():
        pause()
        return False
    warn(T("caution_warn"))
    return _disable_batch(CAUTION, "Caution packages", caution=True)


def category_menu():
    while True:
        header("Disable by category")
        section("Disable by category", C.CYAN)
        if not check_rish():
            pause()
            break
        installed = installed_packages()
        if installed is None:
            err(T("query_failed"))
            pause()
            break
        pool = [p for p in SAFE + CAUTION if p in installed and brand_relevant(p)]
        counts = [len([p for p in pool if categorize(p) == cat])
                  for cat in CATEGORIES]
        def render():
            header("Disable by category")
            section("Disable by category", C.CYAN)
            for i, cat in enumerate(CATEGORIES, 1):
                choice_row(i, cat_name(cat), f"({counts[i - 1]} {T('installed')})")
            choice_row(0, T("back"), color=C.RED)
        render()
        choice = menu_prompt(
            f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_category')}{C.RESET}",
            render).strip()
        if choice in ("0", "q", ""):
            break
        picked = safe_int(choice, 1, len(CATEGORIES))
        if picked is None:
            warn(T("invalid")); pause(); continue
        cat = CATEGORIES[picked - 1]
        targets = [p for p in SAFE + CAUTION if categorize(p) == cat]
        _disable_batch(targets, cat)
        continue


def restore_packages(pkgs, label):
    seen = set()
    valid = []
    skipped = 0
    for pkg in pkgs or []:
        pkg = str(pkg).strip()
        if pkg in seen:
            continue
        seen.add(pkg)
        if not valid_package(pkg) or is_never(pkg) \
                or (pkg not in SAFE_SET and pkg not in CAUTION_SET):
            skipped += 1
            continue
        valid.append(pkg)
    gone = uninstalled_record()
    if gone & set(valid):
        warn(T("restore_uninstalled_note", n=len(gone & set(valid))))
        skipped += len(gone & set(valid))
        valid = [pkg for pkg in valid if pkg not in gone]
    disabled = disabled_packages_result()
    if disabled is None:
        err(T("query_failed"))
        pause()
        return False
    ready = [pkg for pkg in valid if pkg in disabled]
    skipped += len(valid) - len(ready)
    valid = ready
    if skipped:
        warn(T("restore_skipped", n=skipped))
    if not valid:
        warn(T("nothing_restore"))
        pause()
        return False
    restored, failed = [], []
    for i, pkg in enumerate(valid, 1):
        list_row(f"{C.CYAN}<{C.RESET} {pkg}")
        if enable_pkg(pkg):
            restored.append(pkg)
            log_event(f"RESTORED {pkg}")
        else:
            failed.append(pkg)
            log_event(f"RESTORE FAILED {pkg}")
        progress(i, len(valid), app_label(pkg, online=False))
    if restored:
        success_animation(len(restored), len(valid), T("restore"))
    if failed:
        warn(T("restore_partial", ok=len(restored), total=len(valid),
               label=label, failed=", ".join(failed)))
        dim("    " + T("restore_retry"))
    else:
        ok(T("restore_complete", label=label))
    log_event(f"RESTORE DONE {label} ok={len(restored)}/{len(valid)}")
    offer_reboot()
    pause()
    return bool(restored) and not failed and not skipped


def restore_menu():
    while True:
        header("Restore / undo")
        section("Restore / undo", C.CYAN)
        if not check_rish():
            pause()
            break
        backup = backup_record()
        sessions = sorted(SESSION_DIR.glob("session-*.txt")) if SESSION_DIR.exists() else []
        points = sorted(SESSION_DIR.glob("restore-point-*.txt")) if SESSION_DIR.exists() else []
        if YES_MODE:
            disabled_now = disabled_packages_result()
            if disabled_now is None:
                err(T("query_failed"))
                break
            ready = [pkg for pkg in dict.fromkeys(backup)
                     if pkg in disabled_now
                     and (pkg in SAFE_SET or pkg in CAUTION_SET)]
            if not ready:
                ready = sorted(p for p in disabled_now
                               if p in SAFE_SET or p in CAUTION_SET)
            if not ready:
                warn(T("nothing_restore"))
                break
            restore_packages(ready, "all")
            break
        def render():
            header("Restore / undo")
            section("Restore / undo", C.CYAN)
            choice_row(1, T("restore_all"), f"({len(backup)} {T('packages')})")
            choice_row(2, T("restore_selected"))
            choice_row(3, T("restore_session"), f"({len(sessions)} {T('sessions')})")
            choice_row(4, T("restore_point_menu"), f"({len(points)} {T('points')})")
            choice_row(0, T("back"), color=C.RED)
            if uninstalled_record():
                warn(T("restore_uninstalled_note",
                       n=len(uninstalled_record())))
        render()
        choice = menu_prompt(
            f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
            render).strip()
        if choice in ("0", "q", ""):
            break
        elif choice == "1":
            if backup:
                disabled_now = disabled_packages_result()
                if disabled_now is None:
                    err(T("query_failed"))
                    pause()
                    continue
                ready = [pkg for pkg in dict.fromkeys(backup)
                         if valid_package(pkg) and not is_never(pkg)
                         and pkg in disabled_now]
                skipped = len(set(backup)) - len(ready)
                if skipped:
                    warn(T("restore_skipped", n=skipped))
                if not ready:
                    warn(T("nothing_restore"))
                    pause()
                    continue
                for pkg in ready:
                    list_row(f"  {C.CYAN}<{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
                if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('restore_all_q', n=len(ready))}{C.RESET}").strip().lower() == "y":
                    restore_packages(ready, "all")
                    continue
                warn(T("cancelled"))
                pause()
                continue
            else:
                disabled_result = disabled_packages_result()
                if disabled_result is None:
                    err(T("query_failed"))
                    pause()
                    continue
                disabled_now = sorted(p for p in disabled_result
                                      if p in SAFE or p in CAUTION)
                if not disabled_now:
                    ok(T("backup_empty_ok"))
                    pause()
                    continue
                warn(T("backup_empty_disabled", n=len(disabled_now)))
                for pkg in disabled_now:
                    list_row(f"  {C.CYAN}<{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
                dim("    " + T("outside_note"))
                if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('enable_these_q', n=len(disabled_now))}{C.RESET}").strip().lower() == "y":
                    restore_packages(disabled_now, "currently disabled")
                    continue
                warn(T("cancelled"))
                pause()
                continue
        elif choice == "2":
            if not backup:
                warn(T("backup_empty"))
                pause()
                continue
            for i, p in enumerate(backup, 1):
                list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {p}")
            prompt_hint(T("numbers_hint"))
            answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('restore_numbers')}{C.RESET}").strip()
            if answer.lower() == "q":
                continue
            picked = parse_exclude(answer, len(backup))
            chosen = [backup[i - 1] for i in sorted(picked)]
            if not chosen:
                warn(T("nothing_restore"))
                pause()
                continue
            for pkg in chosen:
                list_row(f"  {C.CYAN}<{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
            if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('restore_all_q', n=len(chosen))}{C.RESET}").strip().lower() != "y":
                warn(T("cancelled"))
                pause()
                continue
            restore_packages(chosen, "selected")
            continue
        elif choice == "3":
            if not sessions:
                warn(T("no_sessions"))
                pause()
                continue
            for i, f in enumerate(sessions, 1):
                list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {f.name} {C.GRAY}({len(read_package_file(f))} {T('packages')}){C.RESET}")
            answer = prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('session_number')}{C.RESET}").strip()
            picked = safe_int(answer, 1, len(sessions))
            if picked is None:
                continue
            chosen = read_package_file(sessions[picked - 1])
            if not chosen:
                warn(T("nothing_restore"))
                pause()
                continue
            for pkg in chosen:
                list_row(f"  {C.CYAN}<{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
            if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('restore_all_q', n=len(chosen))}{C.RESET}").strip().lower() != "y":
                warn(T("cancelled"))
                pause()
                continue
            restore_packages(chosen, sessions[picked - 1].name)
            continue
        elif choice == "4":
            if not points:
                warn(T("no_points"))
                pause()
                continue
            for i, f in enumerate(points, 1):
                list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {f.name}")
            answer = prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('point_number')}{C.RESET}").strip()
            picked = safe_int(answer, 1, len(points))
            if picked is None:
                continue
            if True:
                point = points[picked - 1]
                disabled_then = set()
                in_disabled = False
                for line in (read_text_safe(point) or "").splitlines():
                    if line.startswith("# Disabled packages"):
                        in_disabled = True
                        continue
                    if not in_disabled:
                        continue
                    line = line.strip().lstrip("#").strip()
                    if valid_package(line):
                        disabled_then.add(line)
                now_result = disabled_packages_result()
                if now_result is None:
                    err(T("query_failed"))
                    pause()
                    continue
                now = {p for p in now_result if p in SAFE or p in CAUTION}
                revert = sorted(now - disabled_then)
                if not revert:
                    ok(T("nothing_after_point"))
                    pause()
                    continue
                info(T("disabled_after_point", n=len(revert), name=point.name))
                for pkg in revert:
                    list_row(f"  {C.CYAN}<{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
                if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('enable_them_q')}{C.RESET}").strip().lower() == "y":
                    restore_packages(revert, f"restore point {point.name}")
                    continue
                warn(T("cancelled"))
                pause()
                continue
        shake_line(T("invalid"))
        if not anim_enabled():
            time.sleep(0.6)


def search_package(keyword=None):
    header("Search package")
    section("Search package", C.BLUE)
    if not check_rish():
        pause()
        return False
    if not keyword:
        keyword = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('keyword')}{C.RESET}").strip().lower()
    if not keyword:
        return False
    installed = installed_packages()
    if installed is None:
        err(T("query_failed"))
        pause()
        return False
    defaults = default_packages()
    protected = defaults or set()
    if defaults is None:
        warn(T("query_failed"))
    keep = keep_list()
    matches = []
    for p in sorted(installed):
        if (keyword in p.lower() or keyword in APP_NAMES.get(p, "").lower()) and brand_relevant(p):
            if is_never(p):
                tag = "BLOCKED"
            elif p in SAFE:
                tag = "SAFE"
            elif p in CAUTION:
                tag = "CAUTION"
            else:
                tag = "UNKNOWN"
            matches.append((p, tag))
    if not matches:
        warn(T("no_match"))
        pause()
        return False
    colors = {"SAFE": C.GREEN, "CAUTION": C.YELLOW, "BLOCKED": C.RED, "UNKNOWN": C.GRAY}
    def render():
        header("Search package")
        section("Search package", C.BLUE)
        user_pkgs = user_packages_result()
        for i, (p, tag) in enumerate(matches, 1):
            if tag in ("SAFE", "CAUTION") and (
                    p in protected or p in keep or defaults is None):
                mark = f" [{T('action_disable_protected')}]"
            elif tag in ("SAFE", "CAUTION") and uninstall_eligible(
                    p, user_pkgs):
                mark = f" [{T('action_uninstall')}]"
            elif tag in ("SAFE", "CAUTION"):
                mark = f" [{T('action_disable')}]"
            elif tag == "BLOCKED":
                mark = f" [{T('blocked')}]"
            else:
                mark = f" [{T('unknown_value')}]"
            list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {colors[tag]}{tag:7s}{C.RESET} {app_label(p)}")
            list_row(f"       {C.DIM}{C.GRAY}{p}{mark}{C.RESET}")
            if LARGE_TEXT:
                print()
        prompt_hint(T("search_hint"))
    render()
    if YES_MODE:
        return True
    answer = menu_prompt(
        f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('number_prompt')}{C.RESET}",
        render).strip()
    if answer.lower() == "q" or not answer:
        return False
    if answer.lower().startswith("only") or answer.startswith("+"):
        picked = parse_exclude(answer[4:] if answer.lower().startswith("only")
                               else answer[1:], len(matches))
        batch, skipped = [], []
        for i in sorted(picked):
            pkg, tag = matches[i - 1]
            if tag in ("SAFE", "CAUTION") and defaults is not None and pkg not in protected and pkg not in keep:
                batch.append(pkg)
            else:
                skipped.append((pkg, tag))
        for pkg, tag in skipped:
            warn(T("skipping", pkg=pkg, tag=tag.lower()))
        if batch:
            return _disable_batch(batch, "Search selection")
        warn(T("nothing_disable_sel"))
        pause()
        return False
    picked = safe_int(answer, 1, len(matches))
    if picked is None:
        warn(T("invalid"))
        pause()
        return False
    pkg, tag = matches[picked - 1]
    app_detail(pkg, tag, protected, keep)
    user_pkgs = user_packages_result()
    can_uninstall = (defaults is not None and pkg not in protected
                     and pkg not in keep
                     and uninstall_eligible(pkg, user_pkgs))
    if can_uninstall:
        warn(T("uninstall_warn"))
        if tag == "CAUTION":
            warn(T("uninstall_caution_warn"))
        prompt_hint(T("search_action_hint"))
        action = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}d/u/e: {C.RESET}").strip().lower()
    else:
        prompt_hint(T("disable_enable_hint"))
        action = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}d/e: {C.RESET}").strip().lower()
    result = False
    if action == "e":
        if tag == "BLOCKED":
            err(T("blocked_msg"))
        elif tag == "UNKNOWN":
            err(T("unknown_msg"))
        elif prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}"
                    + T("enable_one_q", pkg=pkg)
                    + C.RESET).strip().lower() != "y":
            warn(T("cancelled"))
        elif enable_pkg(pkg):
            ok(T("enabled_pkg", pkg=pkg))
            log_event(f"ENABLED {pkg}")
            result = True
        else:
            warn(T("enable_failed", pkg=pkg))
            log_event(f"ENABLE FAILED {pkg}")
    elif action in ("d", "u"):
        last_protected = last_app_protected(
            installed, [pkg], defaults=protected)
        accessibility = enabled_accessibility_packages()
        disabled_now = disabled_packages_result()
        if defaults is None or accessibility is None \
                or disabled_now is None:
            err(T("query_failed"))
        elif tag == "BLOCKED":
            err(T("blocked_msg"))
        elif tag == "UNKNOWN":
            err(T("unknown_msg"))
        elif pkg in protected or pkg in keep:
            err(T("protected_msg"))
        elif pkg in accessibility:
            err(T("protected_msg"))
            dim("    " + T("accessibility_in_use"))
        elif pkg in last_protected:
            err(T("protected_msg"))
            dim("    " + tr_reason(last_protected[pkg]))
        elif disabled_now is not None and pkg in disabled_now:
            warn(T("already_disabled", pkg=pkg))
        elif setup_complete_state() is False and (YES_MODE or prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('setup_incomplete_q')}{C.RESET}").strip().lower() != "y"):
            warn(T("setup_incomplete"))
            warn(T("cancelled"))
        elif action == "d" and tag == "CAUTION" and prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('type_disable')}{C.RESET}").strip() != "DISABLE":
            warn(T("cancelled"))
        elif action == "u" and not can_uninstall:
            err(T("protected_msg"))
        elif action == "u" and prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('type_uninstall')}{C.RESET}").strip() != "UNINSTALL":
            warn(T("cancelled"))
        else:
            restore_point = make_restore_point("Search selection")
            if restore_point is None:
                err(T("restore_point_failed"))
                pause()
                return False
            dim(f"{T('restore_point')}: {restore_point.name}")
            try:
                SESSION_DIR.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass
            session_file = SESSION_DIR / f"session-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.txt"
            if not write_text_safe(
                    session_file,
                    f"# Search selection | {device_label()} | {datetime.now().isoformat()}\n"):
                warn(T("session_write_failed"))
            def record_session(text):
                if not append_text_safe(session_file, text):
                    warn(T("session_write_failed"))
            if action == "u":
                if uninstall_pkg(pkg, installed, user_pkgs):
                    record_session(f"# uninstalled: {pkg}\n")
                    result = True
                    ok(T("uninstalled_pkg", pkg=pkg))
                    warn(T("restore_uninstalled_note", n=1))
                    log_event(f"UNINSTALLED {pkg} (search)")
                    health_check()
                else:
                    warn(T("uninstall_failed_pkg", pkg=pkg))
                    fallback = None
                    if prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('uninstall_fallback_q')}{C.RESET}").strip().lower() == "y":
                        fallback = disable_pkg(pkg, installed)
                    if fallback:
                        if fallback is True:
                            record_session(pkg + "\n")
                        result = True
                        ok(T("disabled_pkg", pkg=pkg))
                        log_event(f"DISABLED {pkg} (search uninstall fallback)")
                        health_check()
            elif disable_pkg(pkg, installed):
                record_session(pkg + "\n")
                result = True
                ok(T("disabled_pkg", pkg=pkg))
                log_event(f"DISABLED {pkg} (search)")
                health_check()
            else:
                warn(T("disable_failed_pkg", pkg=pkg))
    pause()
    return result


def check_reenabled():
    section("Check re-enabled packages (after OTA)", C.CYAN)
    raw_backup = (read_package_lines_raw(BACKUP_FILE)
                  + [p for p in read_package_lines_raw(BACKUP_SD)
                     if p not in read_package_lines_raw(BACKUP_FILE)])
    backup = [pkg for pkg in dict.fromkeys(raw_backup)
              if valid_package(pkg) and (pkg in SAFE or pkg in CAUTION)]
    skipped = len(set(raw_backup)) - len(backup)
    if skipped:
        warn(T("restore_skipped", n=skipped))
    if not backup:
        warn(T("ota_empty"))
        pause()
        return False
    installed = installed_packages()
    disabled = disabled_packages_result()
    if installed is None or disabled is None:
        err(T("query_failed"))
        pause()
        return False
    back = [pkg for pkg in backup if pkg in installed and pkg not in disabled]
    if not back:
        ok(T("ota_ok"))
        pause()
        return True
    warn(T("ota_back", n=len(back)))
    for pkg in back:
        list_row(f"  {C.YELLOW}!{C.RESET} {pkg}")
    if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('ota_disable_q')}{C.RESET}").strip().lower() == "y":
        return _disable_batch(back, "Re-disable after OTA")
    pause()
    return False


def export_profile():
    section("Export profile", C.CYAN)
    backup = backup_record()
    if not backup:
        warn(T("profile_empty"))
        pause()
        return False
    text = (f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
            f"# Profile | {device_label()} | "
            f"{datetime.now():%Y-%m-%d %H:%M}\n"
            f"# {len(backup)} package(s) - one package per line\n"
            + "".join(pkg + "\n" for pkg in backup))
    home_ok = write_text_safe(PROFILE_FILE, text)
    sd_ok = _write_to_sd(PROFILE_SD, text)
    if home_ok or sd_ok:
        ok(T("profile_exported", n=len(backup)))
    else:
        warn(T("write_failed", path=str(PROFILE_FILE)))
    dim(f"    {PROFILE_FILE}" if home_ok else "    " + T("write_failed", path=str(PROFILE_FILE)))
    dim(f"    {PROFILE_SD}" if sd_ok else "    " + T("copy_failed"))
    log_event(f"PROFILE EXPORT count={len(backup)}" if home_ok or sd_ok else "PROFILE EXPORT FAILED")
    pause()
    return bool(home_ok or sd_ok)


def import_profile():
    section("Import profile", C.CYAN)
    candidates = []
    for path in (PROFILE_SD, PROFILE_FILE):
        try:
            if path.exists() and path.stat().st_size <= 1000000:
                candidates.append((path.stat().st_mtime, path))
            elif path.exists():
                warn(T("profile_too_big"))
        except Exception:
            pass
    candidates.sort(reverse=True)
    pkgs = []
    for _, path in candidates:
        raw = read_package_lines_raw(path)
        if len(raw) > 5000:
            warn(T("profile_too_big"))
            continue
        listed_here = [pkg for pkg in dict.fromkeys(raw)
                       if valid_package(pkg)
                       and (pkg in SAFE or pkg in CAUTION)]
        if listed_here:
            pkgs = raw
            break
        if raw and not pkgs:
            pkgs = raw
    if not pkgs:
        warn(T("profile_missing"))
        dim("    " + T("profile_expected"))
        dim(f"    {PROFILE_SD}")
        pause()
        return False
    unique = list(dict.fromkeys(pkgs))
    listed = [pkg for pkg in unique
              if valid_package(pkg) and (pkg in SAFE or pkg in CAUTION)]
    skipped = [pkg for pkg in unique if pkg not in listed]
    info(T("profile_info", n=len(unique), listed=len(listed)))
    if skipped:
        warn(T("profile_skipping", n=len(skipped)))
        for pkg in skipped[:50]:
            list_row(f"  {C.RED}x{C.RESET} {pkg}")
    if listed:
        return _disable_batch(listed, "Imported profile")
    pause()
    return False



def _export_header(title, rows):
    lines = [f"ANDROID DEBLOATER  [ v{VERSION} ]", title, T("card_by"),
             T("tagline"), "", "-" * 32, "",
             f"- {T('device')}: {device_label()}",
             f"- {T('card_date')}: {datetime.now():%Y-%m-%d %H:%M}"]
    for label, value in rows:
        lines.append(f"- {label}: {value}")
    return lines


def _export_entry(lines, name, pkg, suffix=""):
    name = _card_ascii(name)
    line = f"- {name} ({pkg}){suffix}"
    if _visible(line) <= 60:
        lines.append(line)
    else:
        lines.append(f"- {name}{suffix}")
        lines.append(f"  {pkg}")


def _export_footer(lines):
    lines += ["", "-" * 32, "", T("card_reversible"),
              f"{len(SAFE)} {T('safe')} | {len(CAUTION)} {T('caution')} | "
              f"{len(NEVER)} {T('blocked')}", ""]
    return lines


def _card_ascii(text):
    text = unicodedata.normalize("NFC", str(text))
    return "".join(ch for ch in text
                   if ch == "\n" or unicodedata.category(ch)[0] != "C")


def _card_lines(content_lines):
    width = 48
    out = []

    def wrapped(text, indent="", hang=None):
        parts = _wrap_text(_card_ascii(text), width - _visible(indent))
        for i, part in enumerate(parts):
            out.append((indent if i == 0 else (hang or indent)) + part)

    def section_head(title):
        if out and out[-1]:
            out.append("")
        out.append(">> " + _card_ascii(title).upper())

    def row(label, value):
        wrapped(f"{_card_ascii(label)}: {_card_ascii(value)}",
                "- ", "  ")

    for kind, *args in content_lines:
        if kind in ("top", "bottom"):
            continue
        elif kind == "rule":
            if out and out[-1]:
                out.append("")
            out.append("-" * 32)
            out.append("")
        elif kind == "section":
            section_head(args[0])
        elif kind == "center":
            wrapped(args[0])
        elif kind == "row":
            row(args[0], args[1])
        elif kind == "line":
            indent = "  " if len(args) > 1 and args[1] else ""
            wrapped(args[0], indent, indent + "  ")
        elif kind == "blank":
            out.append("")
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"


def _card_source(source):
    if not source:
        return None
    if source in CATEGORIES:
        return cat_name(source)
    return tr_title(source)


def build_result_card(batch_safe=None, batch_caution=None,
                      batch_packages=None, batch_uninstalled=None,
                      failed=None, cleared=None,
                      source=None, protected_count=None):
    disabled = disabled_packages_result()
    listed_disabled = [p for p in (disabled or ())
                       if p in SAFE or p in CAUTION]
    total_safe = len([p for p in listed_disabled if p in SAFE])
    total_caution = len([p for p in listed_disabled if p in CAUTION])
    active = shizuku_live_status() == "active"
    stats = device_stats(allow_rish=active)
    if protected_count is None and active:
        try:
            defaults = default_packages()
            protected_count = len(defaults) if defaults else None
        except Exception:
            protected_count = None
    has_batch = (batch_safe is not None or batch_caution is not None
                 or batch_packages is not None)
    batch_packages = list(batch_packages or [])
    if has_batch and batch_safe is None:
        batch_safe = len([p for p in batch_packages if p in SAFE])
    if has_batch and batch_caution is None:
        batch_caution = len([p for p in batch_packages if p in CAUTION])
    focus = batch_packages if has_batch else sorted(
        listed_disabled, key=lambda p: app_label(p, online=False).lower())
    rows = [
        ("top",),
        ("center", f"ANDROID DEBLOATER  [ v{VERSION} ]"),
        ("center", T("card_title")),
        ("center", T("card_by")),
        ("center", T("tagline")),
        ("rule",),
        ("row", T("card_device"), device_label()),
        ("row", T("card_date"),
         datetime.now().strftime("%Y-%m-%d %H:%M")),
    ]
    if has_batch:
        rows.append(("section", T("card_batch_head")))
        rows.append(("row", T("card_batch"),
                     f"{(batch_safe or 0) + (batch_caution or 0) + (batch_uninstalled or 0)} "
                     f"{T('package_s')}"))
        rows.append(("line", T("card_split", safe=batch_safe or 0,
                               caution=batch_caution or 0), "    "))
        if batch_uninstalled:
            rows.append(("row", T("card_uninstalled"),
                         f"{batch_uninstalled} {T('package_s')}"))
        if failed:
            rows.append(("row", T("failed"), str(failed)))
        if cleared:
            rows.append(("row", T("data_cleared"),
                         f"{cleared} {T('package_s')}"))
        source_label = _card_source(source)
        if source_label:
            rows.append(("row", T("card_source"), source_label))
    rows.append(("section", T("card_total_head")))
    if disabled is None:
        rows.append(("row", T("card_total"), T("unknown_value")))
    else:
        rows.append(("row", T("card_total"),
                     f"{total_safe + total_caution} {T('package_s')}"))
        rows.append(("line", T("card_split", safe=total_safe,
                               caution=total_caution), "    "))
    rows.append(("row", T("keep_list"), str(keep_count())))
    if uninstalled_record():
        rows.append(("row", T("card_uninstalled_total"),
                     str(len(uninstalled_record()))))
    if protected_count:
        rows.append(("row", T("card_protected"), str(protected_count)))
    categories = [(cat, len([p for p in focus if categorize(p) == cat]))
                  for cat in CATEGORIES]
    categories = [(cat, n) for cat, n in categories if n]
    if categories:
        rows.append(("section", T("card_category_head")))
        for cat, n in categories:
            rows.append(("row", cat_name(cat), str(n)))
    rows.append(("section", T("card_top_batch") if has_batch
                 else T("card_top_now")))
    names = []
    for pkg in focus:
        name = app_label(pkg, online=False)
        if name not in names:
            names.append(name)
    if names:
        for name in names[:8]:
            rows.append(("line", "+ " + name, "  "))
        if len(names) > 8:
            rows.append(("line", T("card_more", n=len(names) - 8), "  "))
    elif disabled is None and not has_batch:
        rows.append(("line", T("unknown_value"), "  "))
    else:
        rows.append(("line", T("card_none"), "  "))
    total_disabled = total_safe + total_caution + len(uninstalled_record())
    badges = []
    if total_disabled >= 1:
        badges.append(T("badge_first"))
    for threshold, key in ((250, "badge_250"), (100, "badge_100"),
                           (50, "badge_50"), (10, "badge_10")):
        if total_disabled >= threshold:
            badges.append(T(key))
            break
    if has_batch and (batch_safe or 0) + (batch_caution or 0) > 0:
        src = str(source or "").lower()
        for word, key in (("privacy", "badge_privacy"),
                          ("gaming", "badge_gaming"),
                          ("aggressive", "badge_aggressive"),
                          ("balanced", "badge_balanced"),
                          ("light", "badge_light")):
            if word in src:
                badges.append(T(key))
                break
    if badges:
        rows.append(("section", T("badge_head")))
        for badge in badges:
            rows.append(("line", "* " + badge, "  "))
    rows.append(("section", T("card_device")))
    rows.append(("row", T("card_free"),
                 stats.get("free") or T("unknown_value")))
    rows.append(("row", T("battery"),
                 stats.get("battery") or T("unknown_value")))
    rows += [
        ("rule",),
        ("center", T("card_reversible")),
        ("center", f"{len(SAFE)} {T('safe')} | {len(CAUTION)} "
                   f"{T('caution')} | {len(NEVER)} {T('blocked')}"),
        ("bottom",),
    ]
    return _card_lines(rows)


def show_result_card(batch_safe=None, batch_caution=None, pause_after=False,
                     **batch_info):
    section("Result card", C.PURPLE)
    text = build_result_card(batch_safe, batch_caution, **batch_info)
    card_lines = text.splitlines()
    for line in card_lines:
        if WIDTH >= _visible(line):
            shown = [line]
        else:
            hang = "  " if line.startswith(("- ", "  ")) else ""
            shown = [hang + part if i else part for i, part in
                     enumerate(_wrap_text(line, max(10, WIDTH - len(hang))))]
        for part in shown:
            if part.startswith(">> ") or \
                    part.startswith("ANDROID DEBLOATER"):
                color = C.PURPLE + C.BOLD
            elif set(part.strip()) == {"-"}:
                color = C.PURPLE
            else:
                color = C.WHITE
            print(f"{color}{part}{C.RESET}")
        stagger_sleep(len(card_lines), 0.35)
        if LARGE_TEXT and line:
            print()
    saved = _write_to_sd(RESULT_CARD_SD, text)
    if saved:
        ok(T("card_saved_label"))
        dim(f"    {RESULT_CARD_SD}")
    else:
        warn(T("card_failed"))
    log_event("RESULT CARD")
    if pause_after:
        pause()
    return saved


def export_report():
    section("Export report", C.CYAN)
    disabled_result = disabled_packages_result()
    if disabled_result is None:
        err(T("query_failed"))
        pause()
        return False
    disabled = sorted(disabled_result)
    lines = _export_header(T("report_title"), [
        (T("report_lists"),
         f"{len(SAFE)} SAFE | {len(CAUTION)} CAUTION | {len(NEVER)} BLOCKED"),
        (T("backup_entries"), backup_count()),
        (T("keep_list"), keep_count()),
        (T("card_total"), len(disabled)),
        (T("uninstalled_record"), len(uninstalled_record())),
    ])
    lines += ["", ">> " + T("report_disabled_head", n=len(disabled))]
    if not disabled:
        lines.append("- " + T("card_none"))
    for pkg in disabled:
        tag = ("CAUTION" if pkg in CAUTION else
               "SAFE" if pkg in SAFE else "BLOCKED")
        _export_entry(lines, app_label(pkg, online=False), pkg,
                      f" [{tag}]")
    gone = sorted(uninstalled_record())
    lines += ["", ">> " + T("report_uninstalled_head", n=len(gone))]
    if not gone:
        lines.append("- " + T("card_none"))
    for pkg in gone:
        _export_entry(lines, app_label(pkg, online=False), pkg,
                      f" [{T('action_uninstall')}]")
    if gone:
        lines.append(T("restore_uninstalled_note", n=len(gone)))
    lines += ["", ">> " + T("report_log_head")]
    try:
        recent = LOG_FILE.read_text(errors="replace").splitlines()[-50:]
        lines += recent or [T("report_no_log")]
    except Exception:
        lines.append(T("report_no_log"))
    _export_footer(lines)
    text = "\n".join(lines) + "\n"
    home_ok = write_text_safe(REPORT_FILE, text)
    sd_ok = _write_to_sd(REPORT_SD, text)
    if home_ok or sd_ok:
        ok(T("report_exported"))
    else:
        warn(T("write_failed", path=str(REPORT_FILE)))
    dim(f"    {REPORT_FILE}" if home_ok else "    " + T("write_failed", path=str(REPORT_FILE)))
    dim(f"    {REPORT_SD}" if sd_ok else
        "    " + T("copy_failed"))
    show_result_card()
    pause()
    return bool(home_ok or sd_ok)


def create_keep_template():
    section("Keep list", C.CYAN)
    if KEEP_FILE.is_dir():
        warn(T("write_failed", path=str(KEEP_FILE)))
        pause()
        return False
    if KEEP_FILE.exists():
        info(T("keep_exists", path=str(KEEP_FILE)))
        for p in sorted(keep_list()):
            print(f"  {C.CYAN}*{C.RESET} {p}")
    else:
        if not write_text_safe(
                KEEP_FILE,
                f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
                "# Keep list - packages here are never disabled.\n"
                "# One package per line, for example:\n"
                "# com.heytap.market\n"):
            warn(T("write_failed", path=str(KEEP_FILE)))
            pause()
            return False
        ok(T("keep_created", path=str(KEEP_FILE)))
        dim("    " + T("keep_edit_hint"))
        dim("    " + T("keep_sd_hint"))
    pause()
    return True


def undo_last_session():
    section("Undo last session", C.CYAN)
    sessions = sorted(SESSION_DIR.glob("session-*.txt")) if SESSION_DIR.exists() else []
    if not sessions:
        warn(T("no_sessions"))
        pause()
        return False
    latest = None
    pkgs = []
    gone = []
    for candidate in reversed(sessions):
        cand_pkgs = [pkg for pkg in read_package_file(candidate)
                     if pkg not in uninstalled_record()
                     and (pkg in SAFE_SET or pkg in CAUTION_SET)]
        if cand_pkgs:
            latest = candidate
            pkgs = cand_pkgs
            gone = [line.split(":", 1)[1].strip()
                    for line in (read_text_safe(candidate) or "").splitlines()
                    if line.startswith("# uninstalled:")]
            break
    if latest is None:
        warn(T("undo_none_latest"))
        pause()
        return False
    info(T("undo_last", name=latest.name, n=len(pkgs)))
    if gone:
        warn(T("restore_uninstalled_note", n=len(gone)))
    for pkg in pkgs:
        list_row(f"  {C.CYAN}<{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
    if YES_MODE or prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('undo_q')}{C.RESET}").strip().lower() == "y":
        return restore_packages(pkgs, f"undo {latest.name}")
    warn(T("cancelled"))
    pause()
    return False


def verify_backup():
    section("Verify backup", C.CYAN)
    raw_backup = (read_package_lines_raw(BACKUP_FILE)
                  + read_package_lines_raw(BACKUP_SD))
    if any(not valid_package(pkg) for pkg in raw_backup):
        warn(T("verify_unknown"))
        log_event("BACKUP VERIFY GARBAGE")
        pause()
        return False
    backup = set(backup_record())
    disabled = disabled_packages_result()
    if disabled is None:
        warn(T("verify_unknown"))
        log_event("BACKUP VERIFY UNKNOWN")
        pause()
        return False
    listed_disabled = {pkg for pkg in disabled if pkg in SAFE or pkg in CAUTION}
    missing = sorted(backup - disabled - uninstalled_record())
    extra = sorted(listed_disabled - backup)
    info(T("verify_info", backup=len(backup), disabled=len(listed_disabled)))
    if missing:
        warn(T("verify_missing", n=len(missing)))
        for pkg in missing:
            list_row(f"  {C.YELLOW}!{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
    if extra:
        warn(T("verify_extra", n=len(extra)))
        for pkg in extra:
            list_row(f"  {C.YELLOW}!{C.RESET} {app_label(pkg)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
    if not missing and not extra:
        ok(T("verify_ok"))
        log_event("BACKUP VERIFY OK")
        pause()
        return True
    if YES_MODE or CLI_MODE:
        log_event(f"BACKUP VERIFY MISMATCH missing={len(missing)} extra={len(extra)}")
        pause()
        return False
    if prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('verify_repair_q')}{C.RESET}").strip().lower() == "y":
        repaired = sorted((backup | listed_disabled)
                          - uninstalled_record())
        home_ok = write_text_safe(
            BACKUP_FILE, "".join(pkg + "\n" for pkg in repaired))
        sd_ok = _write_record_sd(BACKUP_SD, repaired)
        if not home_ok or not sd_ok:
            warn(T("write_failed", path=str(BACKUP_FILE)))
            if not sd_ok:
                dim("    " + T("copy_failed"))
            pause()
            return False
        ok(T("verify_repaired", n=len(repaired)))
        log_event(f"BACKUP REPAIRED count={len(repaired)}")
        pause()
        return True
    pause()
    return False


_shizuku_cache = (0.0, "not set up")


def reset_shizuku_cache():
    global _shizuku_cache, _shizuku_uid
    _shizuku_cache = (0.0, "not set up")
    _shizuku_uid = None


def shizuku_live_status():
    global _shizuku_cache
    stamp, state = _shizuku_cache
    if time.time() - stamp < 30:
        return state
    if shutil.which("rish") is None:
        state = "not set up"
    else:
        out = probe_shizuku_id()
        state = "active" if shizuku_active_uid(out) is not None else "not running"
    _shizuku_cache = (time.time(), state)
    return state


def reboot_device(ask=True, mode="normal"):
    section("Reboot device", C.CYAN)
    if not check_rish():
        return False
    if ask and prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('reboot_q')}{C.RESET}").strip().lower() != "y":
        warn(T("cancelled"))
        return False
    warn(T("rebooting"))
    if anim_enabled() and not CLI_MODE and ask:
        for count in (3, 2, 1):
            frame = (f"  {C.YELLOW}{C.BOLD}>>{C.RESET} "
                     f"{gradient_phase('=' * (count * 4), count / 3)} "
                     f"{C.WHITE}{C.BOLD}{count}{C.RESET}")
            _anim_line(frame)
            if _anim_sleep(0.28):
                break
        _anim_line("", final=False)
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()
    commands = {
        "soft": ("sync; nohup sh -c 'stop; sleep 3; start' "
                 ">/dev/null 2>&1 &"),
        "normal": "reboot",
        "recovery": "reboot recovery",
        "bootloader": "reboot bootloader",
        "download": "reboot download",
        "fastboot": "reboot fastboot",
    }
    log_event(f"REBOOT {mode}")
    rc, out = rish_cmd(commands.get(mode, "reboot"))
    low_out = (out or "").lower()
    if rc != 0 or any(k in low_out for k in
                      ("error", "exception", "permission", "failed",
                       "failure", "not found")):
        err(T("reboot_failed"))
        if out:
            dim("    " + T("output_label", out=out.splitlines()[0]))
        return False
    return True



def reboot_menu():
    while True:
        header(T("rb_title"))
        section(T("rb_title"), C.CYAN)
        samsung = (getprop("ro.product.brand") or "").lower() == "samsung"
        choice_row(1, T("rb_soft"), T("rb_soft_hint"), note_below=True)
        choice_row(2, T("rb_normal"), T("rb_normal_hint"), note_below=True)
        choice_row(3, T("rb_recovery"), T("rb_recovery_hint"), note_below=True)
        choice_row(4, T("rb_fastboot"), T("rb_fastboot_hint"), note_below=True)
        if samsung:
            choice_row(5, T("rb_download"), T("rb_download_hint"),
                       note_below=True)
        else:
            choice_row(5, T("rb_bootloader"), T("rb_bootloader_hint"),
                       note_below=True)
        choice_row(0, T("back"), color=C.RED)
        choice = prompt(
            f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} "
        ).strip()
        modes = {"1": "soft", "2": "normal", "3": "recovery",
                 "4": "fastboot",
                 "5": "download" if samsung else "bootloader"}
        if choice in ("0", "q", ""):
            break
        if choice not in modes:
            warn(T("invalid")); pause(); continue
        reboot_device(ask=True, mode=modes[choice])
        pause()
        continue


def offer_reboot():
    if YES_MODE or CLI_MODE:
        return
    info(T("reboot_tip"))
    dim("    " + T("reboot_tip_note"))


_usage_cache = None


def parse_usagestats(text):
    result = {}
    for line in (text or "").splitlines():
        m = re.search(r"package=([\w.]+).*?lastTimeUsed=\"?([^\"\s]+(?: [^\"\s]+)?)", line)
        if not m:
            continue
        pkg, raw = m.group(1), m.group(2).strip()
        if not valid_package(pkg):
            continue
        stamp = None
        value = safe_int(raw, 0, 99999999999999)
        if value is not None:
            stamp = value / 1000 if value > 10_000_000_000 else value
        else:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    stamp = datetime.strptime(raw, fmt).timestamp()
                    break
                except Exception:
                    continue
        if stamp and 0 < stamp < time.time() + 86400:
            result[pkg] = max(stamp, result.get(pkg, 0))
    return result


def last_used_map():
    global _usage_cache
    if _usage_cache is None:
        _, out = rish_cmd("dumpsys usagestats")
        _usage_cache = parse_usagestats(out)
    return _usage_cache


def last_used_label(pkg, usage):
    stamp = usage.get(pkg)
    if not stamp:
        return T("never_used")
    days = int((time.time() - stamp) // 86400)
    if days <= 0:
        return T("today")
    if days == 1:
        return T("yesterday")
    if days < 365:
        return T("days_ago", d=days)
    return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d")


def system_packages():
    return _package_list_result("pm list packages -s")


def unknown_system_apps():
    system = system_packages()
    if system is None:
        return None
    listed = set(SAFE) | set(CAUTION)
    return sorted(p for p in system
                  if p not in listed and not is_never(p))


def export_unknown_system_apps():
    section("Unknown system apps", C.CYAN)
    if not check_rish():
        pause()
        return False
    unknown = unknown_system_apps()
    if unknown is None:
        err(T("query_failed"))
        pause()
        return False
    lines = _export_header(T("unknown_title"),
                           [(T("export_total"), len(unknown))])
    lines += ["", T("unknown_note"), "",
              ">> " + T("unknown_head", n=len(unknown))]
    if not unknown:
        lines.append("- " + T("none_found"))
    for pkg in unknown:
        _export_entry(lines, app_label(pkg, online=False), pkg)
    _export_footer(lines)
    text = "\n".join(lines) + "\n"
    home_ok = write_text_safe(UNKNOWN_FILE, text)
    sd_ok = _write_to_sd(UNKNOWN_SD, text)
    if home_ok or sd_ok:
        ok(T("unknown_exported", n=len(unknown)))
    else:
        warn(T("write_failed", path=str(UNKNOWN_FILE)))
    for pkg in unknown[:30]:
        list_row(f"  {C.GRAY}?{C.RESET} {app_label(pkg, online=False)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
    if len(unknown) > 30:
        dim("    " + T("unknown_more", n=len(unknown) - 30))
    dim(f"    {UNKNOWN_FILE}" if home_ok else "    " + T("write_failed", path=str(UNKNOWN_FILE)))
    dim(f"    {UNKNOWN_SD}" if sd_ok else "    " + T("copy_failed"))
    log_event(f"UNKNOWN EXPORT count={len(unknown)}")
    pause()
    return bool(home_ok or sd_ok)


def _is_sponsor_preload(pkg):
    low = pkg.lower()
    if low.startswith(("com.verizon", "com.vzw", "com.vcast", "com.tmobile",
                       "com.att", "com.sprint", "com.metropcs", "com.orange",
                       "com.vodafone", "es.vodafone", "com.disney", "in.startv",
                       "com.audible", "com.ucmobile", "com.brave", "com.apkpure",
                       "cm.aptoide", "com.huawei.appmarket", "com.xiaomi.mipicks",
                       "com.cleanmaster", "com.piriform", "com.playrix",
                       "com.dreamgames", "com.kiloo", "com.imangi", "com.ludo",
                       "com.ironsrc", "com.dti", "com.aura", "com.altice", "com.sfr",
                       "de.telekom.tsc", "com.opera.app.news", "com.opera.branding",
                       "com.opera.preinstall", "com.lenovo.anyshare", "shareit.lite",
                       "com.ebay.carrier", "com.block.puzzle", "com.crazy.juicer",
                       "com.aura.oobe.samsung", "com.aura.oobe.motorola", "com.aura.oobe.ml",
                       "com.transsnet.store", "net.bat.store", "com.talpa", "com.afmobi",
                       "com.ibimuyu", "de.axelspringer", "com.kddi.market", "com.lguplus.appstore",
                       "com.netflix", "com.spotify", "com.amazon", "com.digitalturbine",
                       "com.qiyi", "com.tencent.qqlive", "com.youku", "com.netease.cloudmusic",
                       "com.tencent.qqmusic", "com.kugou", "com.ximalaya", "com.ss.android.article",
                       "com.baidu.searchbox", "com.tencent.mtt", "com.wetter", "com.vidio",
                       "com.fta.rctitv", "tv.mola", "id.mncdigital", "org.detikcom",
                       "com.ertanto.kompas", "mobile.android.tribun", "com.skt",
                       "com.uplus", "com.nttdocomo", "com.inmobi", "com.newskyer",
                       "com.shoujiduoduo", "com.xtc", "com.newleaf", "com.rlk",
                       "com.funbase", "jp.co.softbank", "jp.co.yahoo", "com.zui.browser",
                       "com.zui.weather", "com.hotstar", "com.king", "com.avg",
                       "com.avast", "com.mcafee", "com.dropbox", "com.evernote",
                       "com.adobe", "com.cricketwireless", "com.mobitv", "com.synchronoss",
                       "com.matchboxmobile", "com.aetherpal")):
        return True
    if low.endswith((".themestore", ".appstore", ".neostore", ".palmstore",
                     ".pocostore", ".store", ".tips", ".gamecenter",
                     ".games", ".communitywidgets", ".pocobbs")):
        return True
    return "community" in low or "themestore" in low


def preset_packages(name):
    name = (name or "").lower()
    if name == "light":
        return [pkg for pkg in SAFE
                if categorize(pkg) in ("Ads & Analytics", "Microsoft & Sponsors")
                or _is_sponsor_preload(pkg)]
    if name == "balanced":
        return list(SAFE)
    if name == "aggressive":
        return [pkg for pkg in SAFE + CAUTION
                if categorize(pkg) != "Financing (paid off only)"
                and pkg not in FINANCING_PKGS
                and pkg not in ACCOUNT_LOCK_PKGS]
    if name == "privacy":
        return [pkg for pkg in SAFE + CAUTION
                if categorize(pkg) == "Ads & Analytics"]
    if name == "gaming":
        distractions = [pkg for pkg in CAUTION
                        if DEPENDENCY_WARNINGS.get(pkg, "").startswith(
                            ("social media", "e-commerce"))]
        game_hubs = ("gamecenter", "games", "ahagames", "gameinstaller",
                     "gamewatch", "minigamecenter", "glgm", "emapal")
        return [pkg for pkg in SAFE
                if not any(h in pkg.lower() for h in game_hubs)] + distractions
    return []


PRESETS = [
    ("light", "ads, analytics & sponsor preloads only (SAFE)"),
    ("balanced", "the full SAFE list (recommended)"),
    ("aggressive", "SAFE + CAUTION, financing/account apps excluded"),
    ("privacy", "ads, analytics, telemetry & tracking only"),
    ("gaming", "SAFE + social/e-commerce, game tools kept"),
]


def preset_menu(name=None):
    while True:
        header("Preset profiles")
        section("Preset profiles", C.PURPLE)
        if not check_rish():
            pause()
            break
        installed = installed_packages()
        if installed is None:
            err(T("query_failed"))
            pause()
            break
        if not name:
            counts = [len([p for p in preset_packages(key)
                           if p in installed and brand_relevant(p)])
                      for key, desc in PRESETS]
            def render():
                header("Preset profiles")
                section("Preset profiles", C.PURPLE)
                for i, (key, desc) in enumerate(PRESETS, 1):
                    choice_row(i, key.capitalize(), f"({counts[i - 1]} {T('installed')})")
                    dim("       " + T("preset_" + key))
                    if LARGE_TEXT:
                        print()
                choice_row(0, T("back"), color=C.RED)
            render()
            choice = menu_prompt(
                f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_preset')}{C.RESET}",
                render).strip()
            if choice in ("0", "q", ""):
                break
            picked = safe_int(choice, 1, len(PRESETS))
            if picked is None:
                warn(T("invalid")); pause(); continue
            name = PRESETS[picked - 1][0]
        targets = preset_packages(name)
        if not targets:
            err(T("unknown_preset", name=name))
            pause()
            break
        if name == "aggressive":
            warn(T("aggressive_warn"))
            dim("    " + T("aggressive_note"))
        _disable_batch(targets, f"Preset: {name.capitalize()}")
        name = None
        continue


def save_keep_list(pkgs):
    text = (f"# ANDROID DEBLOATER  [ v{VERSION} ]\n"
            "# Keep list - packages here are never disabled.\n"
            "# One package per line.\n"
            + "".join(pkg + "\n" for pkg in sorted(pkgs)
                      if valid_package(pkg)))
    home_ok = write_text_safe(KEEP_FILE, text)
    sd_ok = _write_to_sd(KEEP_SD, text)
    if KEEP_SD.parent.exists():
        return home_ok and sd_ok
    return home_ok


def keep_list_menu():
    while True:
        keep = keep_list()
        def render():
            section("Keep list manager", C.CYAN)
            if keep:
                info(T("keep_current", n=len(keep)))
                for pkg in sorted(keep):
                    list_row(f"  {C.CYAN}*{C.RESET} {app_label(pkg, online=False)} {C.DIM}{C.GRAY}{pkg}{C.RESET}")
            else:
                dim(T("keep_empty"))
            print()
            choice_row(1, T("keep_add"))
            choice_row(2, T("keep_remove"))
            choice_row(3, T("keep_template"))
            choice_row(0, T("back"), color=C.RED)
        render()
        choice = menu_prompt(
            f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
            render).strip()
        if choice == "1":
            installed = installed_packages()
            if installed is None:
                err(T("query_failed"))
                pause()
                continue
            pool = [p for p in SAFE + CAUTION
                    if p in installed and brand_relevant(p) and p not in keep]
            if not pool:
                warn(T("no_add_left"))
                pause()
                continue
            for i, pkg in enumerate(pool, 1):
                tag = "CAUTION" if pkg in CAUTION else "SAFE"
                list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {tag:7s} {app_label(pkg)}")
                list_row(f"       {C.DIM}{C.GRAY}{pkg}{C.RESET}")
            prompt_hint(T("numbers_hint"))
            answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('add_numbers')}{C.RESET}").strip()
            picked = parse_exclude(answer, len(pool))
            if not picked:
                warn(T("nothing_added"))
                pause()
                continue
            added = [pool[i - 1] for i in sorted(picked)]
            saved = save_keep_list(keep | set(added))
            if not saved:
                warn(T("write_failed", path=str(KEEP_FILE)))
            else:
                ok(T("added_keep", n=len(added)))
            log_event(f"KEEP LIST ADD {','.join(added)}")
            pause()
            continue
        elif choice == "2":
            if not keep:
                warn(T("keep_empty"))
                pause()
                continue
            current = sorted(keep)
            for i, pkg in enumerate(current, 1):
                list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {app_label(pkg, online=False)}")
                list_row(f"       {C.DIM}{C.GRAY}{pkg}{C.RESET}")
            prompt_hint(T("numbers_hint"))
            answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('remove_numbers')}{C.RESET}").strip()
            picked = parse_exclude(answer, len(current))
            if not picked:
                warn(T("nothing_removed"))
                pause()
                continue
            removed = [current[i - 1] for i in sorted(picked)]
            saved = save_keep_list(keep - set(removed))
            if not saved:
                warn(T("write_failed", path=str(KEEP_FILE)))
            else:
                ok(T("removed_keep", n=len(removed)))
            log_event(f"KEEP LIST REMOVE {','.join(removed)}")
            pause()
            continue
        elif choice == "3":
            create_keep_template()
            continue
        elif choice in ("0", "q", ""):
            break
        warn(T("invalid")); pause(); continue


SENSITIVE_PERMISSIONS = {
    "ACCESS_FINE_LOCATION": "location",
    "ACCESS_COARSE_LOCATION": "location",
    "ACCESS_BACKGROUND_LOCATION": "background location",
    "RECORD_AUDIO": "microphone",
    "CAMERA": "camera",
    "READ_CONTACTS": "contacts",
    "READ_CALL_LOG": "call log",
    "READ_SMS": "SMS",
    "RECEIVE_SMS": "SMS",
    "READ_EXTERNAL_STORAGE": "storage",
    "READ_MEDIA_IMAGES": "photos",
    "READ_MEDIA_VIDEO": "videos",
    "READ_MEDIA_AUDIO": "audio files",
    "BODY_SENSORS": "body sensors",
    "ACTIVITY_RECOGNITION": "activity",
    "READ_PHONE_STATE": "phone state",
    "CALL_PHONE": "phone calls",
    "SEND_SMS": "send SMS",
}


def parse_permission_dump(text, wanted):
    result = {}
    current = None
    granted_section = False
    for line in (text or "").splitlines():
        m = re.match(r"\s*Package \[([\w.]+)\]", line)
        if m:
            current = m.group(1) if m.group(1) in wanted else None
            granted_section = False
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith(("grantedPermissions:", "install permissions:",
                                "runtime permissions:")):
            granted_section = True
            continue
        if granted_section:
            m = re.search(r"android\.permission\.(\w+)", stripped)
            if m and m.group(1) in SENSITIVE_PERMISSIONS:
                if "granted=false" in stripped:
                    continue
                result.setdefault(current, set()).add(
                    SENSITIVE_PERMISSIONS[m.group(1)])
            elif stripped and not stripped.startswith(("android.permission", "com.")):
                if re.match(r"^[A-Za-z][\w ]*:$", stripped):
                    granted_section = False
    return result


def permission_audit():
    section("Permission audit", C.CYAN)
    if not check_rish():
        pause()
        return False
    installed = installed_packages()
    if installed is None:
        err(T("query_failed"))
        pause()
        return False
    wanted = {p for p in SAFE + CAUTION
              if p in installed and brand_relevant(p)}
    rc, out = run_with_spinner(T("perm_reading"),
                               lambda: rish_cmd("dumpsys package"))
    if rc != 0 or not re.search(r"(?m)^\s*(Packages:|Package \[)", out or ""):
        err(T("query_failed"))
        pause()
        return False
    found = parse_permission_dump(out, wanted)
    if not found:
        ok(T("perm_none"))
        dim("    " + T("perm_none_note"))
        pause()
        return True
    rows = sorted(found.items())
    lines = _export_header(T("perm_title"),
                           [(T("perm_total"), len(rows))])
    lines += ["", ">> " + T("perm_head", n=len(rows))]
    for i, (pkg, labels) in enumerate(rows, 1):
        tag = "CAUTION" if pkg in CAUTION else "SAFE"
        list_row(f"  {C.GRAY}{i:3d}.{C.RESET} {tag:7s} {app_label(pkg)} "
                 f"{C.YELLOW}{', '.join(sorted(labels))}{C.RESET}")
        list_row(f"       {C.DIM}{C.GRAY}{pkg}{C.RESET}")
        if LARGE_TEXT:
            print()
        _export_entry(lines, app_label(pkg, online=False), pkg,
                      f" [{tag}]")
        lines.append(f"  {T('perm_list')}: {', '.join(sorted(labels))}")
    _export_footer(lines)
    text = "\n".join(lines) + "\n"
    home_ok = write_text_safe(PERMISSION_FILE, text)
    sd_ok = _write_to_sd(PERMISSION_SD, text)
    if home_ok or sd_ok:
        dim("    " + T("perm_saved"))
        dim(f"    {PERMISSION_SD if sd_ok else PERMISSION_FILE}")
        if not sd_ok:
            dim("    " + T("copy_failed"))
    else:
        warn(T("write_failed", path=str(PERMISSION_FILE)))
    log_event(f"PERMISSION AUDIT apps={len(rows)}")
    if YES_MODE:
        return bool(home_ok or sd_ok)
    prompt_hint(T("perm_menu_hint"))
    answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('perm_disable_q')}{C.RESET}").strip()
    if answer.lower().startswith("only") or answer.startswith("+"):
        picked = parse_exclude(answer[4:] if answer.lower().startswith("only")
                               else answer[1:], len(rows))
        batch = [rows[i - 1][0] for i in sorted(picked)]
        if batch:
            return _disable_batch(batch, "Permission audit selection")
    pause()
    return bool(home_ok or sd_ok)


def app_detail(pkg, tag, protected, keep):
    if not valid_package(pkg):
        err(T("unknown_msg"))
        return
    section(f"App details - {app_label(pkg, online=(tag == 'UNKNOWN'))}",
            C.BLUE)
    disabled = disabled_packages_result()
    state = (T("unknown_value") if disabled is None else
             T("state_disabled") if pkg in disabled
             else T("state_enabled"))
    rows = [(T("detail_package"), pkg),
            (T("detail_class"), f"{tag} - {package_reason(pkg)}"),
            (T("detail_state"), state),
            (T("detail_last"), last_used_label(pkg, last_used_map()))]
    if pkg in protected:
        rows.append((T("detail_protected"), T("default_app")))
    if pkg in keep:
        rows.append((T("detail_protected"), T("keep_list")))
    user_pkgs = user_packages_result()
    kind = (T("unknown_value") if user_pkgs is None else
            T("detail_user_app") if pkg in user_pkgs
            else T("detail_system_app"))
    if tag == "BLOCKED" or is_never(pkg):
        act = T("blocked")
    elif tag == "UNKNOWN":
        act = T("unknown_value")
    elif pkg in protected or pkg in keep:
        act = T("action_disable_protected")
    elif user_pkgs is None:
        act = T("unknown_value")
    elif uninstall_eligible(pkg, user_pkgs):
        act = T("action_uninstall")
    else:
        act = T("action_disable")
    rows.append((T("detail_action"), f"{act} - {kind}"))
    _, out = rish_cmd(f"dumpsys package {pkg}")
    fields = [
        (T("detail_version"), r"versionName=([^\s]+)"),
        (T("detail_version_code"), r"versionCode=(\d+)"),
        (T("detail_installer"), r"installerPackageName=([^\s]+)"),
        (T("detail_first_installed"), r"firstInstallTime=([^\n]+)"),
        (T("detail_last_updated"), r"lastUpdateTime=([^\n]+)"),
        (T("detail_apk_path"), r"codePath=([^\s]+)"),
    ]
    field_rows = []
    for label, pattern in fields:
        m = re.search(pattern, out or "")
        value = m.group(1).strip() if m else ""
        if value in ("null", "None"):
            value = ""
        field_rows.append((label, value or T("unknown_value")))
    all_rows = rows + field_rows
    col = max(_visible(label) for label, _ in all_rows) + 1
    for label, value in all_rows:
        list_row(f"  {_pad(label, col)}: {value}")
    perms = parse_permission_dump(out, {pkg}).get(pkg)
    list_row(f"  {_pad(T('detail_sensitive'), col)}: "
             f"{C.YELLOW}{', '.join(sorted(perms)) if perms else T('none_found')}{C.RESET}")


_stats_cache = (0.0, {})


def _local_battery_level():
    try:
        supplies = sorted(Path("/sys/class/power_supply").glob("*"))
    except Exception:
        supplies = []
    for supply in supplies:
        try:
            kind = (supply / "type").read_text(errors="replace").strip()
            if kind and kind.lower() != "battery":
                continue
            level = int((supply / "capacity").read_text(
                errors="replace").strip())
            if 0 <= level <= 100:
                return level
        except Exception:
            continue
    exe = shutil.which("termux-battery-status")
    if exe:
        try:
            out = subprocess.run(
                [exe], text=True, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, timeout=4).stdout or ""
            m = re.search(r'"percentage"\s*:\s*(\d+)', out)
            if m and 0 <= int(m.group(1)) <= 100:
                return int(m.group(1))
        except Exception:
            pass
    return None


def _local_storage_stats():
    for path in ("/data", "/sdcard", str(Path.home())):
        try:
            usage = shutil.disk_usage(path)
        except Exception:
            continue
        if usage.total > 0:
            return {"free": format_gb(str(usage.free // 1024)),
                    "free_pct": max(0, min(
                        100, round(100 * usage.free / usage.total)))}
    return {}


def device_stats(allow_rish=False):
    global _stats_cache
    stamp, stats = _stats_cache
    if time.time() - stamp < 60 and stamp:
        return stats
    stats = {}
    level = _local_battery_level()
    if level is not None:
        stats["battery"] = f"{level}%"
    stats.update(_local_storage_stats())
    if allow_rish and ("battery" not in stats or "free" not in stats):
        if "battery" not in stats:
            _, out = run('rish -c "dumpsys battery | grep level"',
                         timeout=6)
            m = re.search(r"level:\s*(\d+)", out or "")
            if m:
                stats["battery"] = f"{m.group(1)}%"
        if "free" not in stats:
            _, out = run('rish -c "df /data | tail -1"', timeout=6)
            parts = (out or "").split()
            if len(parts) >= 4:
                stats["free"] = format_gb(parts[3])
            if len(parts) >= 5:
                m = re.match(r"(\d+)%", parts[4])
                if m:
                    stats["free_pct"] = max(
                        0, min(100, 100 - int(m.group(1))))
    _stats_cache = (time.time(), stats)
    return stats

def theme_menu(name=None):
    names = list(THEMES)
    if name is not None and str(name).lower() not in THEMES:
        err(T("invalid"))
        return False
    if not name:
        per_page = 6 if LARGE_TEXT else 10
        pages = [names[i:i + per_page]
                 for i in range(0, len(names), per_page)]
        state = {"page": 0}
        if CURRENT_THEME in names:
            state["page"] = names.index(CURRENT_THEME) // per_page
        def render():
            header("Theme / colours")
            section("Theme / colours", C.CYAN)
            page = state["page"]
            shown = pages[page]
            first_group = True
            for group_key, keys in THEME_GROUPS:
                group_keys = [k for k in keys if k in shown]
                if not group_keys:
                    continue
                group_row(T(group_key), blank=not first_group)
                first_group = False
                for key in group_keys:
                    i = names.index(key) + 1
                    mark = (" " + _pill(T("current"), C.YELLOW,
                                        filled=True)
                            if key == CURRENT_THEME else "")
                    primary, _, secondary = THEMES[key]
                    if key != "mono":
                        primary = _vivid(primary, 0.68, 0.78, force=True)
                        secondary = _vivid(secondary, 0.68, 0.78,
                                           force=True)
                    name_w = 15 if WIDTH >= 40 else max(len(k) for k in shown)
                    room = WIDTH - 12 - name_w - _visible(mark)
                    bar = "=" * min(10, room) if room >= 4 else ""
                    if USE_COLOR and key in THEME_STOPS:
                        preview = _stops_gradient(bar, THEME_STOPS[key])
                    elif USE_COLOR:
                        preview = gradient(bar, primary, secondary)
                    else:
                        preview = bar
                    gap = " " if bar else ""
                    chip = _chip(f"{i:>2}", _rgb(*primary),
                                 highlight=(key == CURRENT_THEME))
                    list_row(f" {_rail(_rgb(*primary))} {chip} "
                             f"{_tint(_rgb(*primary))}{C.BOLD}{key:<{name_w}s}{C.RESET}"
                             f"{gap}{preview}{mark}")
                    if LARGE_TEXT:
                        print()
            print()
            dim(f"    {page + 1}/{len(pages)}")
            dim("    " + T("theme_mono_note"))
            prompt_hint(T("theme_page_hint"))
        while True:
            render()
            choice = menu_prompt(
                f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_theme')}{C.RESET}",
                render).strip()
            low = choice.lower()
            if low in ("0", "q", ""):
                return
            if low == "n":
                state["page"] = (state["page"] + 1) % len(pages)
                clear()
                continue
            if low == "p":
                state["page"] = (state["page"] - 1) % len(pages)
                clear()
                continue
            picked = safe_int(choice, 1, len(names))
            if picked is None:
                warn(T("invalid"))
                pause()
                return
            name = names[picked - 1]
            break
    global AUTO_THEME
    applied = apply_theme(name)
    AUTO_THEME = False
    saved = write_ui_config(theme=applied, auto_theme=0)
    if anim_enabled() and not CLI_MODE:
        bar_width = max(10, min(30, WIDTH - 6))
        for k in range(1, 9):
            cut = max(1, bar_width * k // 8)
            frame = ("  " + gradient_phase("#" * cut, k / 8)
                     + f"{C.GRAY}{'-' * (bar_width - cut)}{C.RESET}")
            _anim_line(frame)
            if _anim_sleep(0.03):
                break
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()
        shimmer_line(applied, frames=5, delay=0.03, center=False)
        particle_burst()
    if saved:
        ok(T("theme_set", name=applied))
    else:
        warn(T("config_write_failed"))
    if applied == "mono" and USE_COLOR:
        dim("    " + T("theme_restart_note"))
    log_event(f"THEME {applied}")
    pause()
    return saved


def _wizard_step(number, total, title):
    print()
    nodes = []
    for i in range(1, total + 1):
        if i < number:
            nodes.append(_pill("+", C.GREEN, filled=True))
        elif i == number:
            nodes.append(_pill(str(i), C.PURPLE, filled=True))
        else:
            nodes.append(_pill(str(i), C.GRAY))
    track = gradient(_frame_chars()[4] * 3).join(nodes)
    for line in _wrap_ansi(f"  {track}", WIDTH, "  "):
        print(line)
    if not FOCUS_MODE and MASCOT_STYLE != "off":
        for row in mascot_rows("happy",
                               [(T("mascot_happy_line"), C.GRAY)],
                               WIDTH - 2):
            print("  " + row)
    typewriter_line(
        f"{C.BOLD}{gradient(T('step') + f' {number}/{total}')}{C.RESET} "
        f"{C.WHITE}{title}{C.RESET}")
    sweep_rule()


def setup_wizard():
    banner()
    section("Setup wizard", C.PURPLE)
    dim(T("wizard_intro"))
    prompt_hint(T("wizard_q_hint"))
    _wizard_step(1, 4, T("wiz_step1"))
    if shizuku_live_status() == "active":
        ok(T("wiz_active", uid=shizuku_uid_label(_shizuku_uid)))
    else:
        warn(T("wiz_not_active"))
        answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('wiz_run_setup_q')}{C.RESET}").strip().lower()
        if answer == "q":
            dim(T("wizard_stopped"))
            pause()
            return
        if answer == "y":
            setup_shizuku()
        if shizuku_live_status() != "active":
            err(T("wiz_still"))
            dim("    " + T("wiz_still_note"))
            pause()
            return
    _wizard_step(2, 4, T("wiz_step2"))
    answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('wiz_scan_q')}{C.RESET}").strip().lower()
    if answer == "q":
        dim(T("wizard_stopped"))
        pause()
        return
    if answer == "y":
        scan()
    _wizard_step(3, 4, T("wiz_step3"))
    dim(T("wiz_checklist_note"))
    answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('wiz_open_safe_q')}{C.RESET}").strip().lower()
    if answer == "q":
        dim(T("wizard_stopped"))
        pause()
        return
    if answer == "y":
        disable_safe()
    _wizard_step(4, 4, T("wiz_step4"))
    offer_reboot()
    if not write_ui_config(wizard_done=1):
        warn(T("config_write_failed"))
    ok(T("wizard_done"))
    pause()


def maybe_first_run_wizard():
    if CLI_MODE or str(read_ui_config().get("wizard_done") or "").lower() in ("1", "true", "yes", "on"):
        return
    def render():
        banner()
        section("Welcome", C.PURPLE)
        dim(T("welcome_intro"))
        prompt_hint(T("welcome_hint"))
    render()
    answer = menu_prompt(
        f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('welcome_q')}{C.RESET}",
        render).strip().lower()
    if answer in ("", "y", "yes"):
        setup_wizard()
    else:
        if not write_ui_config(wizard_done=1):
            warn(T("config_write_failed"))


LANG_NAMES = (("en", "English"), ("id", "Indonesia"),
              ("ko", "\ud55c\uad6d\uc5b4"), ("ja", "\u65e5\u672c\u8a9e"),
              ("zh", "\u7b80\u4f53\u4e2d\u6587"))


def language_menu():
    def render():
        header(T("language"), parent=T("tools"))
        section(T("language"), C.CYAN)
        for i, (code, name) in enumerate(LANG_NAMES, 1):
            choice_row(i, name,
                       f"({T('current')})" if LANG == code else "",
                       highlight=(LANG == code))
        choice_row(0, T("back"), color=C.RED)
    render()
    choice = menu_prompt(
        f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
        render).strip()
    if choice in ("1", "2", "3", "4", "5"):
        if apply_ui_prefs(lang=LANG_NAMES[int(choice) - 1][0],
                          persist=True):
            ok(T("lang_set"))
        else:
            warn(T("config_write_failed"))
        log_event(f"LANG {LANG}")
        pause()


def large_text_menu():
    def render():
        header(T("large_text"), parent=T("tools"))
        section(T("large_text"), C.CYAN)
        state = T("on") if LARGE_TEXT else T("off")
        info(f"{T('large_text')}: {state}")
        choice_row(1, T("large_enable"),
                   f"({T('current')})" if LARGE_TEXT else "",
                   highlight=LARGE_TEXT)
        choice_row(2, T("large_disable"),
                   f"({T('current')})" if not LARGE_TEXT else "",
                   highlight=not LARGE_TEXT)
        choice_row(0, T("back"), color=C.RED)
        prompt_hint(T("large_hint"))
    render()
    choice = menu_prompt(
        f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
        render).strip().lower()
    if choice in ("1", "y", "on"):
        saved = apply_ui_prefs(large=True, persist=True)
    elif choice in ("2", "n", "off"):
        saved = apply_ui_prefs(large=False, persist=True)
    elif choice in ("q", "0", ""):
        return
    else:
        warn(T("invalid"))
        pause()
        return
    if saved:
        ok(T("large_set", state=T("on") if LARGE_TEXT else T("off")))
    else:
        warn(T("config_write_failed"))
    log_event(f"LARGE_TEXT {int(LARGE_TEXT)}")
    pause()


def animations_menu():
    def render():
        header(T("animations"), parent=T("tools"))
        section(T("animations"), C.CYAN)
        state = T("on") if ANIM_PREF else T("off")
        info(f"{T('animations')}: {state}")
        choice_row(1, T("large_enable"),
                   f"({T('current')})" if ANIM_PREF else "",
                   highlight=ANIM_PREF)
        choice_row(2, T("large_disable"),
                   f"({T('current')})" if not ANIM_PREF else "",
                   highlight=not ANIM_PREF)
        choice_row(0, T("back"), color=C.RED)
        prompt_hint(T("anim_hint"))
    render()
    choice = menu_prompt(
        f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
        render).strip().lower()
    if choice in ("1", "y", "on"):
        saved = apply_ui_prefs(anim=True, persist=True)
    elif choice in ("2", "n", "off"):
        saved = apply_ui_prefs(anim=False, persist=True)
    elif choice in ("q", "0", ""):
        return
    else:
        warn(T("invalid"))
        pause()
        return
    if ANIM_PREF:
        shimmer_line(T("animations"), frames=6, delay=0.03, center=False)
    if saved:
        ok(T("anim_set", state=T("on") if ANIM_PREF else T("off")))
    else:
        warn(T("config_write_failed"))
    log_event(f"ANIMATIONS {int(ANIM_PREF)}")
    pause()


def _cute_choice(title_key, hint_key, options, current):
    def render():
        header(T(title_key), parent=T("appearance"))
        section(T(title_key), C.PURPLE)
        for i, (value, label, note) in enumerate(options, 1):
            mark = f"({T('current')})" if value == current else ""
            shown_note = " ".join(x for x in (note, mark) if x)
            choice_row(i, label, shown_note,
                       highlight=(value == current))
        choice_row(0, T("back"), color=C.RED)
        prompt_hint(T(hint_key))
    render()
    choice = menu_prompt(
        f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
        render).strip()
    picked = safe_int(choice, 1, len(options))
    if picked is None:
        return None
    return options[picked - 1][0]


def mascot_menu():
    options = [(style, T("mascot_" + style),
                MASCOT_FACES.get(style, {}).get("happy", ""))
               for style in MASCOT_STYLES]
    picked = _cute_choice("mascot", "mascot_hint", options, MASCOT_STYLE)
    if picked is None:
        return
    if apply_ui_prefs(mascot=picked, persist=True):
        ok(T("mascot_set", name=T("mascot_" + picked)))
    else:
        warn(T("config_write_failed"))
    print_mascot("celebrate", "mascot_done_line")
    particle_burst()
    log_event(f"MASCOT {picked}")
    pause()


def banner_style_menu():
    samples = {"rounded": "( title )", "block": "[ title ]",
               "minimal": "title", "cute": "<3 title <3"}
    options = [(style, T("banner_" + style), samples[style])
               for style in BANNER_STYLES]
    picked = _cute_choice("banner_style", "banner_hint", options,
                          BANNER_STYLE)
    if picked is None:
        return
    if apply_ui_prefs(banner_style=picked, persist=True):
        ok(T("banner_set", name=T("banner_" + picked)))
    else:
        warn(T("config_write_failed"))
    print(_center(f"{C.BOLD}{gradient(_banner_title())}{C.RESET}  "
                  f"{C.PURPLE}{C.BOLD}[ v{VERSION} ]{C.RESET}"))
    particle_burst()
    log_event(f"BANNER_STYLE {picked}")
    pause()


def progress_style_menu():
    samples = {"block": "[####----]", "heart": "[<3<3....]",
               "star": "[****....]", "arrow": "[====>---]",
               "wave": "[~^~^----]"}
    options = [(style, T("progress_" + style), samples[style])
               for style in PROGRESS_STYLES]
    picked = _cute_choice("progress_style", "progress_hint", options,
                          PROGRESS_STYLE)
    if picked is None:
        return
    if apply_ui_prefs(progress_style=picked, persist=True):
        ok(T("progress_set", name=T("progress_" + picked)))
    else:
        warn(T("config_write_failed"))
    progress(7, 10, T("progress_style"))
    particle_burst()
    log_event(f"PROGRESS_STYLE {picked}")
    pause()


def density_menu():
    samples = {"compact": "1 2 3", "normal": "1 . 2 . 3",
               "comfy": "1 . . 2 . . 3"}
    options = [(style, T("density_" + style), samples[style])
               for style in DENSITY_STYLES]
    picked = _cute_choice("density", "density_hint", options, UI_DENSITY)
    if picked is None:
        return
    if apply_ui_prefs(density=picked, persist=True):
        ok(T("density_set", name=T("density_" + picked)))
    else:
        warn(T("config_write_failed"))
    choice_row(1, T("scan"))
    choice_row(2, T("restore"))
    particle_burst()
    log_event(f"UI_DENSITY {picked}")
    pause()


def frame_menu():
    samples = {"rounded": ".--. |  | '--'", "double": "#==# |  | #==#",
               "minimal": "+--+ :  : +--+", "none": "no border"}
    options = [(style, T("frame_" + style), samples[style])
               for style in FRAME_STYLES]
    picked = _cute_choice("frame_style", "frame_hint", options,
                          FRAME_STYLE)
    if picked is None:
        return
    if apply_ui_prefs(frame=picked, persist=True):
        ok(T("frame_set", name=T("frame_" + picked)))
    else:
        warn(T("config_write_failed"))
    frame_top(T("frame_style"))
    frame_row(f"  {C.WHITE}{T('frame_' + picked)}{C.RESET}")
    frame_bottom()
    particle_burst()
    log_event(f"FRAME_STYLE {picked}")
    pause()


def appearance_menu():
    notice = ""
    while True:
        def render():
            header(T("appearance"), parent=T("tools"))
            section(T("appearance"), C.PURPLE)
            frame_top(T("live_preview"))
            inner = WIDTH - 4 if FRAME_STYLE != "none" else WIDTH
            if MASCOT_STYLE != "off":
                for row in mascot_rows(
                        "happy",
                        [(time_greeting(), C.WHITE + C.BOLD),
                         (T("mascot_happy_line"), C.GRAY)],
                        inner):
                    frame_row(row)
            else:
                for line in _wrap_text(time_greeting(), inner):
                    frame_row(f"{C.WHITE}{C.BOLD}{line}{C.RESET}")
            frame_row(f"{C.BOLD}{gradient(_banner_title())}{C.RESET} "
                      f"{_pill('v' + VERSION, C.PURPLE, filled=True)} "
                      f"{_pill(CURRENT_THEME, C.CYAN)}")
            frame_row(f"{meter(70, 10)} {_pill('70%', C.BLUE)} "
                      f"{gradient(_frame_chars()[4] * max(4, min(12, WIDTH - 34)))}")
            frame_bottom()
            choice_row(1, T("mascot"), f"({T('mascot_' + MASCOT_STYLE)})")
            choice_row(2, T("banner_style"),
                       f"({T('banner_' + BANNER_STYLE)})")
            choice_row(3, T("progress_style"),
                       f"({T('progress_' + PROGRESS_STYLE)})")
            choice_row(4, T("auto_theme"),
                       f"({T('on') if AUTO_THEME else T('off')})")
            choice_row(5, T("focus_mode"),
                       f"({T('on') if FOCUS_MODE else T('off')})")
            choice_row(6, T("density"),
                       f"({T('density_' + UI_DENSITY)})")
            choice_row(7, T("frame_style"),
                       f"({T('frame_' + FRAME_STYLE)})")
            choice_row(0, T("back"), color=C.RED)
            prompt_hint(T("appearance_hint") + ". "
                        + T("auto_theme_note"))
            if notice:
                ok(notice)
        render()
        choice = menu_prompt(
            f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ",
            render).strip().lower()
        notice = ""
        if choice == "1":
            mascot_menu()
        elif choice == "2":
            banner_style_menu()
        elif choice == "3":
            progress_style_menu()
        elif choice == "4":
            saved = apply_ui_prefs(auto_theme=not AUTO_THEME, persist=True)
            if AUTO_THEME:
                applied = apply_theme(auto_theme_name())
                particle_burst()
                notice = (T("auto_theme_set", state=T("on")) + " "
                          + T("theme_set", name=applied))
            else:
                saved = write_ui_config(theme=CURRENT_THEME) and saved
                notice = T("auto_theme_set", state=T("off"))
            if not saved:
                warn(T("config_write_failed"))
                notice = ""
            log_event(f"AUTO_THEME {int(AUTO_THEME)}")
        elif choice == "5":
            if apply_ui_prefs(focus=not FOCUS_MODE, persist=True):
                notice = T("focus_set",
                           state=T("on") if FOCUS_MODE else T("off"))
            else:
                warn(T("config_write_failed"))
                notice = ""
            log_event(f"FOCUS_MODE {int(FOCUS_MODE)}")
        elif choice == "6":
            density_menu()
        elif choice == "7":
            frame_menu()
        elif choice in ("0", "q", ""):
            return
        else:
            warn(T("invalid"))
            pause()


CHANGELOG_ID = """━━━━━━━━━━━━━━━━━━━━
ANDROID DEBLOATER: CHANGELOG LENGKAP
oleh GsmXteaM • Termux • Root + Shizuku
━━━━━━━━━━━━━━━━━━━━

Matikan aplikasi bawaan yang tidak pernah kamu pakai. Di perangkat
non-root semuanya berjalan lewat Shizuku: aplikasi sistem hanya
dinonaktifkan dan bisa dihidupkan lagi kapan saja dari Restore, dan
aplikasi sponsor non-sistem bisa di-uninstall beserta datanya untuk
mengosongkan penyimpanan, dengan label yang jelas sebelum kamu
konfirmasi. Di perangkat root, script mendeteksi root secara otomatis
dan membuka menu hapus permanen.

📖 CARA MEMBACA DAFTARNYA
• 🟢 SAFE: aman dimatikan, fungsi inti HP tetap berjalan
• 🟡 CAUTION: bisa dimatikan, tapi ada fitur yang berhenti; baca dulu, ketik DISABLE untuk konfirmasi
• 🔴 BLOCKED / LOCKED: tidak pernah disentuh, mematikannya bisa merusak HP
• [uninstall + delete data]: bukan aplikasi sistem, dihapus diam-diam beserta datanya setelah kamu ketik UNINSTALL
• [disable only]: aplikasi sistem, hanya dimatikan, Restore bisa mengembalikannya
• [blocked]: dikunci demi keamananmu

📊 RINGKASAN VERSI
• v1.0: awal ColorOS, disable yang bisa dibatalkan, daftar SAFE / CAUTION / BLOCKED, scan, preview, restore
• v1.1: multi-brand, 485 SAFE, 343 CAUTION, 145 LOCKED, 973 aplikasi, kategori, pencarian, keep list, fondasi preset, health check
• v1.2: nama aplikasi asli untuk semua, checklist lebih pintar mulai dari kosong, 464 SAFE, 364 CAUTION, 145 LOCKED, 973 aplikasi, 10 fitur baru, 11 peningkatan UI, tema pertama
• v1.3: lebih banyak brand, bahasa Inggris dan Indonesia, teks besar, kartu hasil, 685 SAFE, 644 CAUTION, 209 LOCKED, 1.538 aplikasi, 39 tema
• v1.4: bahasa Korea, Jepang, dan Mandarin, Verizon, manager dan game booster ke CAUTION, UI imut dan tampan, 635 SAFE, 700 CAUTION, 236 LOCKED, 1.571 aplikasi, 75 tema
• v1.5: 740 aplikasi baru, bloatware ROM region, uninstall diam-diam dengan label, daftar scan lengkap, 917 SAFE, 1.083 CAUTION, 311 LOCKED, 2.311 aplikasi, 75 tema, 5 bahasa
• v1.6: Root Mode, satu script untuk perangkat root dan non-root, deteksi backend otomatis
• v1.7: menu hapus permanen (Root), pasang ulang dari backup, menu reboot 5 mode, sinkronisasi bahasa penuh untuk menu baru
• v1.7 (build 20 Desember 2026): script dirilis tanpa obfuscation, source terbuka penuh; sinkronisasi bahasa tampilan penuh 5 bahasa (637 kunci sama, termasuk 431 peringatan dependensi); menu Pembaruan Sistem di Tools 21 untuk menonaktifkan aplikasi pembaruan sistem per brand (root maupun Shizuku); Hapus Folder mengecualikan debloat-disabled-backup.txt; changelog bawaan teks polos

━━━━━━━━━━━━━━━━━━━━
🚀 v1.0: AWAL MULA (ColorOS)
━━━━━━━━━━━━━━━━━━━━

✨ Fitur
• Rilis pertama: script Python untuk OPPO ColorOS, dijalankan di Termux dengan izin Shizuku
• Dibuat untuk satu tugas: mematikan bloatware sistem dengan aman, tanpa bootloop setelah restart
• Alur menu: siapkan Shizuku, scan paket, matikan SAFE, matikan CAUTION, restore, daftar yang dimatikan
• Scan dulu: lihat aplikasi terdaftar mana yang benar-benar terpasang di HP-mu sebelum mengubah apa pun
• Preview bernomor dengan nama aplikasi dan alasannya, supaya kamu tahu fungsi tiap aplikasi sebelum mencentangnya
• Pengecualian: hilangkan centang apa pun yang ingin kamu pertahankan, hanya aplikasi tercentang yang dimatikan
• Setiap aplikasi yang dimatikan dicatat, supaya Restore bisa menghidupkannya lagi nanti
• Hanya paket terpasang yang terdaftar yang disentuh; aplikasi tidak dikenal tidak pernah disentuh

🛡️ Keamanan
• Metode yang bisa dibatalkan saja: aplikasi dinonaktifkan untuk pengguna (pm disable-user), tidak pernah di-uninstall
• Tidak perlu root, tidak menghapus file sistem
• Tiga daftar sejak hari pertama: SAFE, CAUTION, dan BLOCKED
• BLOCKED mencakup bagian kritis saat boot: launcher, dialer, SMS, keyboard, inti keamanan/izin, telefoni, updater OTA, Play Services, Play Store, WebView, Google Messages, TalkBack
• Proteksi aplikasi default: launcher, keyboard, dialer, aplikasi SMS, dan browser yang sedang kamu pakai dilindungi
• Proteksi aplikasi terakhir: script tidak akan mematikan satu-satunya browser, galeri, file manager, kamera, keyboard, launcher, dialer, atau aplikasi SMS milikmu
• CAUTION perlu mengetik DISABLE, jadi tidak bisa terjadi tanpa sengaja
• Catatan ColorOS: kalau perintah gagal, aktifkan "Disable permission monitoring" di Opsi pengembang

🎨 UI
• Menu terminal bahasa Inggris sederhana, penanda ASCII yang tetap sejajar di font Termux
• Bagian SAFE / CAUTION / BLOCKED yang jelas dengan jumlahnya

━━━━━━━━━━━━━━━━━━━━
📱 v1.1: MULTI-BRAND
━━━━━━━━━━━━━━━━━━━━

📱 Brand & paket
• Tidak lagi khusus ColorOS: OPPO, OnePlus, Realme, Xiaomi, Samsung, Vivo, iQOO, Infinix, Tecno, itel, Google Pixel, ASUS ROG Phone, Black Shark, dan Red Magic
• Semua versi ColorOS didukung, termasuk paket OPPO lama
• Bloatware Google ditambahkan: aplikasi Google opsional SAFE, aplikasi Google utama/fitur CAUTION, Play Services / Play Store / WebView / Messages / TalkBack BLOCKED
• Aplikasi Microsoft dan preload sponsor ditambahkan
• Sapuan iklan, analitik, dan telemetri ditambahkan di semua brand
• Sapuan paket lama untuk HP lama dari brand yang sama
• Google Developer Verifier, Key Verifier, dan SafetyCore di SAFE; varian verifier Samsung SAFE, Samsung Auto Blocker / Device Security CAUTION
• Daftar: 485 SAFE • 343 CAUTION • 145 LOCKED (973 aplikasi)

✨ Fitur
• Deteksi brand + ROM otomatis: brand, nama ROM, dan versinya dideteksi untukmu (MIUI vs HyperOS, One UI, Funtouch vs OriginOS, dan lainnya); label umum ditampilkan alih-alih menebak saat versinya tidak diketahui
• Filter brand: hanya brand-mu plus preload Google/partner yang ditampilkan, brand lain tetap tersembunyi
• Kategori: Ads & Analytics, Google Extras, Social & Partner Preloads, Microsoft & Sponsors, Financing (hanya yang sudah lunas), OEM Extras
• Cari berdasarkan nama paket, matikan berdasarkan kategori
• Peringatan ketergantungan: aplikasi yang terkait notifikasi push, pembayaran, akun, atau personalisasi memperingatkanmu dulu
• Keep list dan pembelajaran pengecualian: aplikasi yang terus kamu hilangkan centangnya diingat
• Restore selektif, restore berdasarkan sesi, titik restore otomatis, undo sesi terakhir
• Health check, deteksi pengaktifan ulang OTA (aplikasi yang dihidupkan lagi oleh update), verifikasi backup
• Ekspor/impor profil, ekspor log dan laporan
• Pemeriksaan awal sebelum batch (baterai dan ruang kosong)
• Mode otomatis untuk yang lebih suka alur cepat daripada menu
• Opsi hapus data aplikasi per batch untuk mengosongkan penyimpanan: mati secara default, ditanyakan setiap kali, tidak bisa di-restore

🛡️ Keamanan / klasifikasi
• Game kompetitif/turnamen di CAUTION, supaya data unduhan besarnya tidak berisiko; game preload kasual seperti Candy Crush tetap SAFE
• Aplikasi pembiayaan dan kunci perangkat CAUTION hanya untuk HP yang sudah lunas penuh dan dilepas penyedia
• Samsung Knox Guard (kgclient) BLOCKED dengan sengaja: memaksanya mati bisa memicu kunci permanen; penyedia harus melepas pendaftarannya
• Paket yang menyentuh push, pembayaran, akun, atau personalisasi sistem tetap CAUTION

🎨 UI
• Menu berkelompok lebih bersih, status dashboard, progres saat menonaktifkan
• Teks bahasa Inggris di semua tempat, konfirmasi DISABLE untuk CAUTION

━━━━━━━━━━━━━━━━━━━━
✨ v1.2: CHECKLIST LEBIH PINTAR, LEBIH AMAN, LEBIH CANTIK
━━━━━━━━━━━━━━━━━━━━

🏷️ Nama aplikasi & daftar
• Nama aplikasi resmi asli untuk setiap aplikasi terdaftar, tertanam di script dan benar secara offline
• Nama deskriptif untuk komponen sistem yang tidak ada di store
• Pencarian sekarang cocok dengan nama aplikasi resmi maupun nama paketnya
• Cadangan nama online hanya untuk aplikasi tak terdaftar, dipercaya hanya pada kecocokan paket yang persis, dibatasi dan di-cache
• Aplikasi media sosial dan e-commerce dipindah SAFE → CAUTION (Facebook, Instagram, TikTok, Snapchat, Pinterest, X, LinkedIn, Shopee, Tokopedia, Lazada, Amazon, eBay, AliExpress, dan lainnya), karena data cache/unduhannya besar
• YouTube dan YouTube Music bawaan dipindah CAUTION → SAFE untuk pengguna Morphe
• Daftar: 464 SAFE • 364 CAUTION • 145 LOCKED (973 aplikasi, semua dengan nama asli)
• File backup, profil, laporan, dan scan sekarang tinggal di /sdcard/Debloater/

✨ Fitur (10 ditambahkan)
• Reboot di menu utama R; setelah batch script hanya menampilkan tips, tidak pernah memaksa prompt reboot
• Info terakhir dipakai di preview CAUTION dan scan: tidak pernah dipakai, hari ini, atau N hari lalu
• Ekspor aplikasi sistem tidak dikenal, supaya bloatware baru bisa dilaporkan untuk diklasifikasi
• Restore dari titik restore: hidupkan lagi semua yang dimatikan setelah titik itu
• Preset (menu P): Light (iklan/sponsor), Balanced (semua SAFE), Aggressive (SAFE + CAUTION minus pembiayaan), Privacy (iklan/analitik), Gaming (SAFE + sosial/e-commerce, alat game dipertahankan)
• Matikan batch langsung dari hasil pencarian
• Checklist pengelola keep list
• Status Shizuku langsung di menu utama
• Tampilan detail aplikasi di pencarian: versi, penginstal, tanggal, status, terakhir dipakai, izin sensitif
• Audit izin (Tools 11): aplikasi terdaftar yang memegang izin sensitif yang diberikan, dengan opsi matikan batch

🎨 UI (11 peningkatan)
• Header breadcrumb ringkas di submenu, banner penuh hanya di menu utama
• Menu utama berkelompok: DEBLOAT / MANAGE / SYSTEM
• Checklist toggle dengan kotak [x] / [ ], paginasi 15 per halaman (n/p), mode all / none / only 2,5 pilih-saja
• CAUTION diurutkan yang tidak pernah dipakai dulu
• Kotak ringkasan CONFIRM dan RESULT di setiap batch
• Kotak ringkasan scan dulu, scan penuh disimpan ke /sdcard/Debloater/debloat-scan.txt
• Status dinamis: jumlah dimatikan, jumlah keep, baterai, ruang kosong
• Progress bar menampilkan nama aplikasi
• Tema pertama: default, matrix, amber, ocean, mono (Tools 12), disimpan untuk run berikutnya
• Petunjuk prompt konsisten, q = kembali/batal di mana saja
• Wizard penyiapan 4 langkah saat pertama run (Shizuku, scan, SAFE, reboot), bisa dijalankan ulang dari Tools
• Desain Aurora: warna gradien, strip dashboard, menu kartu

🛡️ Keamanan & perbaikan
• Checklist mulai KOSONG di mana saja (SAFE, CAUTION, kategori, preset, pencarian, audit izin): centang aplikasi sendiri, Enter yang tidak sengaja tidak mematikan apa pun dan malah memperingatkan
• Keep list tidak bisa terhapus oleh Enter kosong; mode otomatis yang disengaja tidak berubah
• Penyiapan Shizuku sepenuhnya otomatis dan sederhana untuk pemula; kegagalan menampilkan checklist sederhana (internet menyala, Shizuku terpasang, Shizuku dijalankan)
• Shizuku mode root terdeteksi (emulator/ruang virtual, uid=0), koneksi pertama yang lambat dicoba ulang otomatis
• Ruang kosong ditampilkan dalam GB dengan satu desimal, bukan byte mentah
• UI di tengah layar, membaca ulang lebar terminal di setiap gambar, menggambar ulang otomatis saat pinch zoom / keyboard berubah ukuran; rapi sampai sekitar 32 kolom
• Audit penuh, 13 bug diperbaiki: tidak crash saat input tertutup, penyimpanan sdcard benar-benar terjadi dan kegagalan dilaporkan jujur, restore-all tidak lagi bisa menghidupkan ratusan aplikasi tanpa sengaja, restore memverifikasi tiap aplikasi benar-benar kembali, opsi tidak dikenal ditolak

━━━━━━━━━━━━━━━━━━━━
🌍 v1.3: LEBIH BANYAK BRAND, BAHASA, KARTU HASIL
━━━━━━━━━━━━━━━━━━━━

📱 Brand & paket
• Brand baru: Nokia/HMD, POCO, Honor (+ Huawei/EMUI lama), nubia/ZTE, Advan, Motorola, Nothing/CMF
• Diperluas: Realme, Redmi/Xiaomi, ASUS Zenfone/ZenUI (deteksi ASUS sekarang membedakan Zenfone, ROG Phone, dan ASUS umum)
• Telemetri/pembunuh latar belakang Nokia Evenwell di SAFE; kamera, radio FM, dan push tetap CAUTION; OTA dan face unlock BLOCKED
• POCO Store/Community SAFE, App Vault CAUTION, POCO Launcher BLOCKED
• Push Honor CAUTION; HONOR Home, HONOR ID, dan updater BLOCKED
• Iklan layar kunci Nothing Lock Glimpse SAFE; Glyph Composer dan Essential Space CAUTION; inti Glyph, launcher, dan OTA BLOCKED
• Daftar: 685 SAFE • 644 CAUTION • 209 LOCKED (1.538 aplikasi, nama asli untuk semua)
• Deteksi brand + ROM otomatis dan filter brand untuk setiap brand yang didukung

✨ Fitur
• Sakelar bahasa Inggris / Indonesia (Tools 14), disimpan untuk run berikutnya; konfirmasi DISABLE tetap sama di keduanya
• Mode teks besar (Tools 15): jarak lebih besar, 8 aplikasi per halaman checklist, pilihan on/off eksplisit
• Kartu hasil yang bisa dibagikan setelah tiap batch (Tools 16): perangkat, tanggal, pembagian batch, kegagalan, data dihapus, total, rincian kategori, aplikasi teratas, ruang kosong, baterai; disimpan ke /sdcard/Debloater/
• Kartu hasil dan file scan memakai format rata kiri rapi yang tetap terbaca di editor atau aplikasi chat mana pun

🌈 Tema (39 total, 6 grup)
• Classic: default, matrix, amber, ocean, mono
• Ice Cream: vanilla, strawberry, mint-choco, matcha, taro, mango, bubblegum, cookies
• Extra: sunset, sakura
• Neon/Sci-Fi: cyberpunk, tron, vaporwave, synthwave, nebula, lava, frost, hologram
• Tokyo: tokyo-night, shibuya, akihabara, shinjuku, asakusa, ginza, harajuku, sumida
• Night: midnight, moonlight, starlight, aurora, eclipse, twilight, night-drive, firefly
• Menu tema berpaginasi dengan bilah preview gradien, membuka di tema kamu saat ini

🎨 UI & perbaikan
• UI bahasa Indonesia diterjemahkan penuh dan sejajar; header di tengah; label dashboard tidak lagi menempel ke nilai
• Dashboard teks besar menampilkan perangkat, Shizuku, dimatikan, keep list, baterai, ruang kosong, dan jumlah daftar, satu per baris
• Pilihan menu bekerja sekali coba, q/0 kembali seketika, teks ketikan bertahan saat keyboard tampil/sembunyi
• Prompt pause tidak lagi berduplikasi saat keyboard tampil/sembunyi atau layar berubah ukuran
• Footer/prompt checklist tidak lagi menumpuk atau berduplikasi saat ganti halaman
• File scan dan ekspor aplikasi tidak dikenal dirapikan: perangkat, tanggal, jumlah, bagian, nama aplikasi dulu, paket di bawah kalau panjang, info terakhir dipakai CAUTION, penanda dimatikan/dilindungi

━━━━━━━━━━━━━━━━━━━━
🎨 v1.4: IMUT, TAMPAN & LEBIH AMAN
━━━━━━━━━━━━━━━━━━━━

🌍 Bahasa
• Bahasa Korea, Jepang, dan Mandarin Sederhana ditambahkan (Tools 14), terjemahan UI penuh, disimpan untuk run berikutnya
• Tata letak sadar karakter lebar (CJK) di mana saja: menu, dashboard, checklist, dan kotak tetap sejajar; ekspor dan kartu hasil mengikuti bahasa aktif; DISABLE tetap tidak berubah

📱 Brand & paket
• Aplikasi carrier Verizon ditambahkan (+31): promo/demo SAFE; My Verizon, Verizon Cloud, Verizon Messages, Call Filter, Protect, Digital Secure, Family, dan aplikasi akun CAUTION dengan peringatan; APN, provisioning, dan SIM-lock BLOCKED
• Preset sekarang mencakup brand baru dan Verizon seperti brand lama: Light, Balanced, Aggressive, Privacy, Gaming
• Daftar: 635 SAFE • 700 CAUTION • 236 LOCKED (1.571 aplikasi, nama asli untuk semua)

🔀 Klasifikasi lebih aman
• Manager HP/perangkat dipindah SAFE → CAUTION karena berguna untuk memeriksa kesehatan perangkat: Phone Manager, Transsion Phone Master Services, MIUI Cleaner, Mi Cleaner, realme Security Check, ColorOS Health Check, ASUS Device Health, nubia Process Manager dan Antivirus, Samsung Parental Controls, Honor Intelligent Diagnosis
• iManager (vivo/iQOO) dan Phone Master (Infinix/Tecno/itel) ditambahkan ke CAUTION
• Game booster/ruang game dipindah SAFE → CAUTION di ColorOS, OnePlus, vivo/iQOO, Black Shark, Transsion, Samsung, ASUS, Honor, Motorola, nubia, dan Xiaomi
• Google Play Games dipindah SAFE → CAUTION
• Toko/hub game murni, telemetri/pembunuh latar belakang, hub dukungan, dan antivirus percobaan pihak ketiga tetap SAFE

🔍 Audit keamanan penuh & perbaikan
• Wizard penyiapan, provisioning/OOBE, MDM/pengawasan, dan Samsung knoxguard dikunci (BLOCKED)
• Aplikasi pembiayaan memperingatkan di preview: hanya setelah lunas penuh dan dilepas penyedia; preset Aggressive benar-benar mengecualikan aplikasi pembiayaan dan kunci akun (kebocoran diperbaiki)
• Aplikasi akun memperingatkan untuk keluar dulu, supaya tidak ada kunci aktivasi berulang setelah reboot
• Batch memeriksa penyiapan HP sudah selesai dulu; di mode otomatis ia memblokir kalau penyiapan belum lengkap
• Proteksi launcher/keyboard diperkuat, plus grup aplikasi terakhir baru jam/alarm, kalender, dan kontak
• Brand tidak dikenal sekarang fail-closed: hanya preload Google/partner yang ditampilkan, bukan semua aplikasi
• Jalur penonaktifan ulang OTA dan restore difilter hanya ke aplikasi SAFE/CAUTION terdaftar; file backup/sesi divalidasi
• Matikan tunggal dari pencarian sekarang memakai proteksi yang sama dan membuat titik restore/sesi seperti batch
• Switch Access dan Sound Amplifier dipindah ke CAUTION; layanan aksesibilitas aktif dilindungi
• Input checklist tidak bisa menggantung atau crash; tombol panah tidak lagi mengetik ke prompt
• Restore-all bertanya dulu, hanya menghidupkan aplikasi yang benar-benar dimatikan, melewati sampah/BLOCKED dengan laporan
• Label preset yang salah diperbaiki: Privacy tidak lagi menyertakan Chrome, Light tidak lagi menyertakan aplikasi konfigurasi carrier
• Peringatan telefoni/IMS/carrier, autentikasi/biometrik/pembayaran, dan updater ekosistem ditambahkan
• Aplikasi yang sudah dimatikan tidak dihitung sebagai baru dimatikan; menjalankan batch dua kali aman
• Query paket yang gagal dibedakan dari hasil kosong
• Penulisan file gagal dengan jujur tanpa crash di tengah batch; hasil penyimpanan sdcard dilaporkan apa adanya di mana saja
• Pemeriksaan opsi ketat: opsi tidak dikenal atau berlebih dan pilihan bahasa atau tema tidak valid adalah error yang jelas
• Impor profil menghilangkan duplikat, membatasi ukuran, memvalidasi entri, dan mengutamakan file valid yang lebih baru

💫 Animasi
• Animasi cantik di mana saja dengan gradien tema: kilau banner, pembatas sapuan, header mesin tik, hitung naik dashboard/hasil, spinner gradien, progress bar gradien dengan nama aplikasi, animasi centang sukses, checklist bertahap, indikator langkah wizard, sapuan penerapan tema, hitung mundur reboot, guncangan opsi tidak valid, meter baterai
• Sakelar di Tools 17; mati otomatis untuk no-color, tema mono, dan output non-terminal; lebih singkat di teks besar
• Tekan tombol menyela animasi dan input ketikanmu tetap dipertahankan; batch lebih cepat

🌈 Tema (36 baru, 75 total, 11 grup)
• RGB: rgb-rainbow, rgb-wave, rgb-neon, rgb-fire, rgb-ice, rgb-sunset, rgb-galaxy, rgb-candy, rgb-toxic, rgb-royal, rgb-prism, rgb-laser
• Kawaii: sakura-milk, peach-soda, lavender-milk, mint-candy, strawberry-milk, blueberry, honey, marshmallow
• Anime: shonen, shojo, mecha, magical-girl, cyber-idol, retro-anime
• Nature: forest, ocean-depth, desert, volcano, glacier, thunderstorm
• Seasons: spring, summer, autumn, winter
• Semua terbaca di latar hitam, bilah preview di menu tema, disimpan untuk run berikutnya

🐱 Penampilan imut (Tools 18)
• Maskot ASCII kucing / kelinci / robot / mati, dengan ekspresi senang, mengantuk, terkejut, merayakan, dan berkedip
• Gaya seni banner: rounded, block, minimal, cute
• Ikon grup menu, efek partikel (bintang/hati ASCII) saat batch selesai dan tema berganti
• Sapaan waktu di dashboard dalam bahasamu
• Gaya progress bar: block, heart, star, arrow, wave (juga di meter baterai)
• Tema otomatis berdasarkan waktu: pagi sakura-milk, siang mint-candy, sore twilight, malam cyberpunk
• Lencana pencapaian kartu hasil: First Clean, 10/50/100/250 Apps Off, Privacy Hero, Gaming Ready, dan lainnya, dalam bahasamu
• Menu penampilan punya preview langsung maskot, banner, tema, dan gaya progress

🖼️ Tata letak tampan baru (semua menu)
• Kartu dashboard melayang: maskot, sapaan, perangkat, Shizuku, dimatikan, keep list, meter gradien baterai dan penyimpanan, jumlah daftar
• Menu utama dua kolom di terminal lebar dengan warna aksen per grup, jarak minimum, label singkat, dan cadangan satu kolom yang bersih
• Chip nomor pill berwarna, penanda menu terakhir dibuka, rel aksen, pembatas pudar gradien
• Header breadcrumb tab, prompt pill, footer berbingkai dengan petunjuk tombol dan status terpilih
• Baris checklist kartu aplikasi: kotak centang besar, nama aplikasi berwarna, paket redup, lencana SAFE/CAUTION, info terakhir dipakai
• Layar hasil trofi dengan maskot merayakan, angka hitung naik, lencana, dan partikel
• Bilah kategori ringkasan scan dengan jumlah dan persen; daftar scan di layar dibatasi per grup, daftar penuh di file
• Langkah wizard visual dengan langkah aktif menyala dan maskot di sampingnya
• Mode fokus dengan gaya rampingnya sendiri: header ramping, pill status, menu elegan dengan pill catatan, maskot kecil, tanpa partikel
• Kepadatan UI compact / normal / comfy dan bingkai layar rounded / double / minimal / none
• Pill status di mana saja: Shizuku, baterai, penyimpanan, dimatikan, keep list, jumlah daftar, lencana
• Semua menu konsisten di setiap bahasa dan lebar

🧰 Perbaikan dashboard & file
• Dashboard selalu menampilkan sapaan, Device, Shizuku, Disabled, Keep list, Battery, Storage, dan Lists, bahkan saat Shizuku mati
• Semua maskot dan ekspresi satu ukuran rapi sejajar di dashboard, banner, wizard, hasil, dan preview
• Info yang hilang dikembalikan di kartu hasil, ringkasan scan, health check, detail aplikasi, dan pemeriksaan awal
• Semua file .txt/.log yang dihasilkan dipercantik dalam satu format konsisten: scan, laporan, kartu hasil, audit izin, aplikasi tidak dikenal, dan log, rapi di editor mana pun, dalam bahasamu

━━━━━━━━━━━━━━━━━━━━
📦 v1.5: APLIKASI REGION, UNINSTALL DIAM-DIAM, SCAN LENGKAP
━━━━━━━━━━━━━━━━━━━━

✨ v1.5 sekilas
• 740 aplikasi baru ditambahkan, daftar sekarang 917 SAFE, 1.083 CAUTION, 311 BLOCKED, total 2.311 aplikasi dengan nama asli untuk semua
• 5 bahasa: Inggris, Indonesia, Korea, Jepang, Mandarin Sederhana
• Bloatware ROM region untuk Xiaomi dan brand lain, dengan region ditampilkan di nama perangkat
• Uninstall diam-diam untuk aplikasi non-sistem, setiap aplikasi berlabel, daftar scan lengkap dan tidak pernah terpotong
• 75 tema, animasi bersih, maskot imut, lencana, tata letak satu kolom tampan
• Aplikasi perbankan, paylater, kesehatan, belajar, dan sosial dipindah ke CAUTION
• Audit keamanan penuh dengan perbaikan fail-closed dan preset diperbarui

🌍 Bahasa dan region
• Bahasa Korea, Jepang, dan Mandarin Sederhana ditambahkan, terjemahan menu penuh, disimpan untuk run berikutnya
• Tata letak tetap rapi dengan karakter CJK lebar di setiap menu, dashboard, checklist, dan kotak
• File yang diekspor dan kartu hasil mengikuti bahasa yang kamu pilih
• Kata DISABLE tetap sama di setiap bahasa, jadi konfirmasi tidak pernah berubah
• Deteksi region: nama perangkat bisa menampilkan region ROM, contohnya OPPO ColorOS 16 (Indonesia), Samsung One UI (Indonesia), atau Xiaomi HyperOS (China)
• Region hanya dibaca dari kode build atau CSC yang meyakinkan. Kalau tidak bisa dibuktikan, tidak ada region ditampilkan alih-alih menebak
• Region Samsung berasal dari kode CSC-nya, dan region OPPO, Vivo, Honor, Motorola, Pixel Japan, ASUS, Nokia, Transsion, dan LG terdeteksi di mana HP melaporkannya dengan jelas

📱 740 aplikasi baru
• Lebih banyak carrier: Verizon, T-Mobile, AT&T, Metro, Cricket, UScellular, Vodafone, Orange, plus carrier Indonesia MyTelkomsel, myXL, myIM3, dan mySF
• Aplikasi promo dan demo carrier adalah SAFE, aplikasi akun, cloud, pesan, filter panggilan, dan keluarga adalah CAUTION dengan peringatan, bagian aktivasi, APN, provisioning, dan SIM-lock tetap BLOCKED
• Brand baru: Sony Xperia, LG, TCL, Sharp AQUOS, dan Fairphone, dengan deteksi brand dan bagian launcher, keyboard, dan penyiapannya dikunci
• Aplikasi AI ditambahkan: bagian Galaxy AI, Xiaomi HyperAI dan XiaoAi, Breeno, vivo BlueLM Copilot, Honor YOYO, Nothing Essential Space, Pixel Studio, dan preload gaya Microsoft Copilot, CAUTION karena fitur AI berhenti
• Preload Meta dan sponsor: Meta AI, WhatsApp dan WhatsApp Business, Disney+, JioHotstar, preload gaya Spotify dan Netflix
• Preload Microsoft dan Amazon: Xbox Game Pass, Amazon Alexa, Audible, Amazon Music, plus preload gaya Outlook, OneDrive, Teams, Office, dan Kindle yang sudah tercakup
• Browser dan toko pihak ketiga: UC Browser, Brave, APKPure, dan Aptoide, dengan proteksi browser supaya browser terakhirmu tidak pernah dihapus
• Percobaan antivirus dan cleaner: Norton 360, Kaspersky, Clean Master, dan CCleaner
• E-wallet dan keuangan: DANA, OVO, GoPay, ShopeePay, LinkAja, i.saku, Sakuku, paylater gaya Kredivo dan Akulaku, semua CAUTION dengan peringatan akun dan pembayaran
• Game preload: game kasual tetap SAFE, game kompetitif tetap CAUTION supaya unduhan besar dan progres terlindungi
• Hanya aplikasi asli terverifikasi yang ditambahkan. Nama paket tebakan dilewati, dan setiap aplikasi menampilkan nama store atau launcher aslinya

🗺️ Bloatware ROM region
• ROM Xiaomi China: aplikasi bawaan China, WeChat, QQ, Taobao, Pinduoduo, Alipay, Bilibili, Douyin, keyboard Baidu dan Sogou, Mi Wallet dan bagian pembayaran
• ROM Xiaomi Global: Mi Doc Viewer, SHAREit, Opera News, Mi Fitness, Zepp Life, dan preload sponsor global
• ROM Xiaomi Indonesia: J&T, JNE, SiCepat, Vidio, RCTI+, detikcom, Blibli, Bukalapak, BCA mobile, BRImo, Livin Mandiri, Halodoc, dan Ruangguru
• ROM Xiaomi EU: aplikasi AppCloud carrier Eropa, Zalando, Vinted, Ryanair, easyJet, DB Navigator, dan SNCF Connect
• Region Samsung: aplikasi Korea seperti KakaoTalk, NAVER, dan T map, aplikasi India seperti Samsung Pay mini dan My Galaxy, aplikasi Eropa seperti upday dan AppCloud
• Aplikasi China dan Global OPPO, OnePlus, dan Realme: layanan HeyTap, bagian Breeno, OPPO Store, OnePlus Store, dan preload sosial dan belanja China
• Aplikasi China Vivo dan iQOO OriginOS: vivo Wallet, iManager, Safety Center, App Clone, dan widget serta wallpaper China
• Aplikasi China Honor MagicOS: YOYO, Honor Video, Honor Music, Honor Translator, dan Quick App Center
• Aplikasi regional Transsion: Palm Store, AHA Games, Hi Browser, Boomplay, Infinix dan Tecno Wallet, Phone Master Security, dan XClub
• Aplikasi Motorola China MyUI, aplikasi carrier LG Korea, dan aplikasi Sony, Sharp, dan Pixel Japan dengan bagian pembayaran FeliCa dan Osaifu-Keitai
• Aplikasi region hanya tampil di brand miliknya. Brand tidak dikenal tetap fail-closed

🔀 Klasifikasi lebih aman
• Aplikasi perbankan dan paylater adalah CAUTION karena pengguna biasanya membutuhkannya, dengan peringatan akun dan pembayaran
• Aplikasi kesehatan adalah CAUTION: Digital Wellbeing, OPPO Health, Pixel Watch, Galaxy Wearable, detak jantung, dan widget kesehatan
• Aplikasi belajar dan pendidikan adalah CAUTION: Study Center, Translate, Play Books, Kindle, Mi Reader, Kids Mode, dan aplikasi membaca
• Aplikasi media sosial, komunitas, dan chat adalah CAUTION, termasuk aplikasi sosial region, Google Meet, Skype, XClub, Xiaomi Community, dan Samsung Members
• Manager HP dan perangkat adalah CAUTION: Phone Manager, iManager, Phone Master, MIUI Cleaner, Security Check, dan Health Check
• Aplikasi game booster dan ruang game adalah CAUTION: Game Space, Ultra Game Mode, Samsung Game Tools dan Gaming Hub, Armoury Crate, Moto Gametime, dan Google Play Games
• Game kecil non-kompetitif tetap SAFE, game kompetitif dan unduhan besar tetap CAUTION
• Promo, iklan, telemetri, toko, duplikat streaming, berita, dan aplikasi percobaan tetap SAFE

🗑️ Uninstall diam-diam dan label
• Aplikasi sponsor dan preload non-sistem bisa di-uninstall diam-diam lewat Shizuku, beserta datanya, supaya berhenti memakan penyimpanan
• Ini bekerja untuk aplikasi SAFE dan CAUTION yang terbukti aplikasi pengguna non-sistem. Kalau tidak bisa dibuktikan, script fail-closed dan hanya menonaktifkan
• Setiap aplikasi berlabel di mana saja: [uninstall + delete data], [disable only], atau [blocked], di checklist, preview, scan, pencarian, detail aplikasi, dan file scan
• Aplikasi terlindungi juga mempertahankan labelnya, jadi kamu selalu melihat apa yang akan terjadi sebelum mencentang apa pun
• Layar konfirmasi memisahkan jumlah Will uninstall dan Will disable, memperingatkan bahwa akun, data, dan progres CAUTION dihapus, dan memintamu mengetik UNINSTALL sekali
• Restore tidak bisa mengembalikan aplikasi yang di-uninstall. Pasang ulang dari store dan masuk lagi kalau kamu membutuhkannya
• Aplikasi sistem tidak pernah di-uninstall, dan aplikasi BLOCKED atau terlindungi tidak pernah di-uninstall
• Aplikasi yang di-uninstall dicatat di filenya sendiri, ditampilkan terpisah di hasil dan laporan, dan layar restore menjelaskan pemasangan ulang dari store dengan jelas
• Pencarian juga bisa meng-uninstall satu aplikasi non-sistem, dengan konfirmasi ketik yang sama

🔍 Scan, daftar lengkap
• Daftar scan tidak lagi terpotong. Daftar SAFE, CAUTION, dan BLOCKED lengkap ditampilkan, halaman demi halaman
• Ringkasan datang dulu dengan bilah daftar, bilah kategori, jumlah yang bisa di-uninstall, dan catatan file scan tersimpan
• Setiap baris scan menampilkan nama aplikasi, paket, label tindakan, dan penanda dimatikan atau dilindungi
• File scan penuh membawa label dan jumlah yang sama, rapi di editor mana pun

🎨 Tema, animasi, maskot, tata letak
• 36 tema baru, 75 tema dalam 11 grup: Classic, Ice Cream, Extra, Neon, Tokyo, Night, RGB, Kawaii, Anime, Nature, dan Seasons
• Warna tema konsisten dan hidup di setiap elemen: chip, label, nilai, dashboard, footer, dan bingkai semua mengikuti tema
• Animasi bersih: banner berkilau, progress gradien, hasil hitung naik, centang sukses, langkah wizard, hitung mundur reboot, dan spinner berputar rapi
• Maskot imut kucing, kelinci, atau robot dengan ekspresi, gaya banner, gaya progress, partikel, sapaan waktu, tema otomatis berdasarkan waktu, dan lencana hasil
• Menu utama satu kolom tampan dalam urutan numerik di dalam grup, chip nomor berwarna, pill catatan, breadcrumb tab, checklist kartu aplikasi, footer lengket, dan layar hasil trofi
• Dashboard selalu menampilkan sapaan, perangkat dengan region, Shizuku, dimatikan, keep list, baterai, penyimpanan, dan jumlah daftar, bahkan saat Shizuku mati
• Gaya bingkai rounded, double, minimal, dan none konsisten di setiap sisi, dan mode fokus mempertahankan menu dan informasi yang sama dengan dekorasi lebih sedikit
• Tidak ada teks terpotong atau hilang di 5 bahasa mana pun, di lebar sempit atau normal, di teks besar atau mode fokus

🛠️ Audit keamanan, preset, file
• Audit keamanan penuh dijalankan berkali-kali, dan setiap error nyata yang ditemukan diperbaiki
• Fail-closed di mana saja: kalau query paket gagal atau mengembalikan sampah, script berhenti dan melaporkannya alih-alih mengklaim sukses atau bertindak buta
• Kesuksesan dinilai dari status paket nyata setelah disable, enable, atau uninstall, tidak pernah dari teks output saja
• Pemeriksaan status Shizuku ketat, pencarian tidak bisa menghidupkan aplikasi BLOCKED, dan restore hanya menerima aplikasi SAFE dan CAUTION terdaftar
• Preset diperbarui untuk semua bloatware baru: Light 335, Balanced 917, Aggressive 1.889, Privacy 158, Gaming 996
• Aggressive mengecualikan aplikasi pembiayaan, paylater, perbankan, wallet, dan kunci akun, dengan kebocoran diperbaiki dan diperiksa
• Gaming mempertahankan alat dan manager game, Light menangkap preload sponsor dan promo, Privacy menangkap iklan, analitik, dan telemetri
• Checklist mulai kosong di mana saja, jadi Enter yang tidak sengaja tidak mematikan apa pun, dan keep list tidak bisa terhapus oleh Enter kosong
• Penyiapan Shizuku otomatis dan diam, dengan checklist sederhana kalau gagal, tanpa perintah untuk disalin ke browser
• File scan, laporan, kartu hasil, audit izin, aplikasi tidak dikenal, catatan uninstall, dan log dipercantik dalam satu format konsisten, dalam bahasamu
• Titik restore, sesi, undo sesi terakhir, verifikasi backup, health check, dan deteksi pengaktifan ulang OTA diperkeras, dengan pesan kegagalan yang jujur

━━━━━━━━━━━━━━━━━━━━
👑 v1.6: ROOT MODE
━━━━━━━━━━━━━━━━━━━━

✨ Satu script, root dan non-root
• Root Mode ditambahkan: script yang sama sekarang berjalan di perangkat root dan perangkat non-root
• Deteksi backend otomatis: root dicoba dulu lewat su (uid=0), dan kalau tidak ada root ia beralih ke Shizuku (rish) secara otomatis
• Deteksi di-cache, jadi popup izin Magisk / KernelSU / APatch hanya muncul sekali per run; ketuk Grant/Allow untuk Termux saat run pertama
• Dashboard menampilkan mode aktif: di Root Mode labelnya berbunyi Mode dengan ( Devices Root ), di mode non-root tetap Shizuku
• Paksa backend kapan saja: flag --root, --shizuku, atau --auto, atau variabel lingkungan DEBLOAT_MODE; flag bisa digabung dengan perintah yang ada seperti --dry-run dan --safe
• Setiap fitur yang ada bekerja di kedua mode: scan, matikan SAFE/CAUTION, uninstall diam-diam, restore, preset, pencarian, audit izin, health check
• Daftar kategori tidak berubah: 917 SAFE, 1.083 CAUTION, 311 BLOCKED, persis seperti v1.5

🎨 Kata-kata UI
• Petunjuk ":: 0 or q = back" yang ditampilkan dihapus; mengetik 0 atau q tetap kembali di mana saja
• Pill banner sekarang berbunyi (Multi-Brand) (Termux) (Shell-GsmXteaM)

━━━━━━━━━━━━━━━━━━━━
💀 v1.7: HAPUS PERMANEN, PASANG ULANG, MENU REBOOT
━━━━━━━━━━━━━━━━━━━━

🗑️ Menu hapus permanen (menu X, khusus Root Mode)
• Pasang Ulang sebagai aplikasi sistem kini lewat overlay modul KernelSU/Magisk untuk partisi EROFS, aktif setelah reboot
• Soft Reboot diperbaiki: restart framework penuh (stop/start terlepas) menggantikan ctl.restart zygote yang bisa stuck logo di Samsung
• Menu Hapus folder Debloater kini juga menghapus debloat-log.txt dan debloat-scan.txt dari home Termux
• Tools menu 20: Hapus folder Debloater (/sdcard/Debloater) dengan peringatan backup permanen ikut terhapus dan konfirmasi Enter
• Sapaan waktu diperbaiki: pagi 05-11, siang 11-15, sore 15-18, malam 18-05
• Audit navigasi lanjutan: checklist opsi 0 kini keluar, pilihan tidak valid di scan dan pencarian kini menampilkan peringatan
• Menu X: partisi EROFS read-only kini ditangani overlay whiteout modul KernelSU/Magisk plus bind mount, dan Pasang Ulang menghapus overlay itu lagi
• Menu X Hapus Permanen tampil di menu utama hanya saat Devices Root aktif; penanda terakhir dibuka kini juga mencatat menu X
• Hapus permanen daftar SAFE (direkomendasikan) atau daftar CAUTION (fitur bisa berhenti): file APK sistemnya sendiri yang dihapus, bukan hanya dinonaktifkan
• APK di-backup dulu ke /sdcard/Debloater/permanent-backup/ sebelum apa pun dihapus, satu folder per paket, termasuk split APK
• Backup wajib terverifikasi per APK sebelum penghapusan; kalau backup gagal, penghapusan dibatalkan dan tidak ada perintah destruktif yang dijalankan
• Sukses permanen hanya dicatat kalau semua file APK terverifikasi hilang; kalau file masih ada, tidak dicatat sebagai permanen
• Preview menampilkan berapa paket yang akan dihapus, dan konfirmasi mengharuskan mengetik HAPUS PERMANEN (Indonesia) atau DELETE PERMANENT (bahasa lain)
• Hanya paket SAFE/CAUTION terpasang yang disentuh; paket BLOCKED tidak pernah bisa dihapus permanen
• Paket yang dihapus dicatat di debloat-permanent.txt, dan reboot ditawarkan saat selesai
• Opsi baru: hapus permanen satu paket, dipilih dengan nomor dari daftar SAFE/CAUTION terpasang dengan paging, backup dan konfirmasi ketik yang sama, ideal untuk uji pertama yang aman di HP root
• Peringatan ditampilkan di awal: Restore tidak bisa mengembalikan ini, dan update OTA bisa gagal setelah file sistem dihapus

♻️ Pasang ulang dari backup
• Opsi baru di dalam menu X: Pasang ulang dari backup menampilkan setiap paket di folder permanent-backup dengan jumlah APK-nya
• Pasang ulang satu paket, atau ketik a untuk memasang ulang semuanya sekaligus
• Pasang sebagai aplikasi biasa (paling gampang, split APK ditangani otomatis) atau sebagai aplikasi sistem (APK disalin kembali ke /system/app, izin diatur, reboot ditawarkan)

🔁 Menu reboot (menu R, 5 mode)
• Menu R sekarang membuka submenu reboot alih-alih langsung reboot:
  1. Soft Reboot: restart UI/zygote saja, tanpa restart kernel, cepat setelah menonaktifkan aplikasi sistem
  2. Reboot Perangkat: restart normal
  3. Reboot Recovery: mode recovery
  4. Reboot Fastboot: mode fastbootd
  5. Reboot Bootloader: mode bootloader, dan di perangkat Samsung ini otomatis menjadi Reboot Download Mode untuk Odin
• Setiap mode meminta konfirmasi dulu dan bekerja di Root Mode maupun mode Shizuku

🌍 Sinkronisasi bahasa untuk menu baru
• Menu X dan menu R sepenuhnya mengikuti bahasa yang dipilih di kelima bahasa: Indonesia, Inggris, Korea, Jepang, dan Mandarin Sederhana
• Label, petunjuk, peringatan, jumlah, dan hasil diterjemahkan; pill catatan duduk rapi di bawah tiap label, sejajar dengan cara yang sama
• Kata konfirmasi hapus permanen juga mengikuti bahasa: HAPUS PERMANEN dalam bahasa Indonesia, DELETE PERMANENT dalam bahasa lainnya
• Gaya maskot bertambah dari 3 menjadi 20: kucing, kelinci, robot, burung hantu, serigala, naga, panda, hantu, tengkorak, penguin, alien, ninja, bug, hacker, terminal, rubah, kodok, beruang, gurita, dan roket, masing-masing 5 ekspresi dan nama di 5 bahasa; chip nomor menu disejajarkan sama lebar
• Menu Changelog baru di Tools (menu 19) dengan opsi bahasa Indonesia dan Inggris, bisa dibaca halaman demi halaman di dalam script, teks mengikuti lebar terminal dengan judul gradien dan bullet sejajar
• Perbaikan navigasi: menu 5 opsi 0/q kini kembali ke menu utama, preset tidak lagi mengulang tanpa henti, menu kategori/preset tidak terjebak saat backend gagal, dan pilihan tidak valid di menu X/R/Changelog/Kategori/Preset/Keep List memberi pesan invalid, bukan keluar diam-diam
• Navigasi menu diperbaiki di semua menu: selesai menjalankan fitur kembali ke menu fitur itu sendiri (Tools, menu X, menu R, Changelog, Kategori, Preset, Restore, Keep List), dan 0/q naik satu tingkat, tidak lagi langsung loncat ke menu utama

━━━━━━━━━━━━━━━━━━━━
📚 DETAIL REFERENSI (saat ini)
━━━━━━━━━━━━━━━━━━━━

🏷️ Aturan klasifikasi
• SAFE berarti aplikasinya adalah toko, browser dengan alternatif, tema, hub game, promo, iklan, analitik, telemetri, preload komunitas atau sponsor, duplikat media atau aplikasi hiburan, game kecil kasual, duplikat streaming, preload berita, percobaan antivirus/cleaner, atau aplikasi Google opsional yang kehilangannya tidak memengaruhi fungsi inti HP
• CAUTION berarti aplikasi utama atau berfitur: galeri, file manager, catatan, jam dan alarm, kalkulator, cuaca, kesehatan, cloud dan backup, wallet dan pembayaran, asisten dan pencarian, berbagi file, perekaman layar, aplikasi terkait aksesibilitas, perbankan, paylater, e-wallet, belajar dan pendidikan, media sosial, manager HP/perangkat, game booster, game kompetitif, dan apa pun yang menyentuh notifikasi push, pembayaran, akun, atau personalisasi sistem
• BLOCKED mencakup launcher bawaan, dialer, aplikasi SMS default, keyboard, pusat keamanan, pengontrol izin, penginstal paket, bagian telefoni dan konektivitas, updater OTA, komponen kritis saat boot, wizard penyiapan, provisioning, aplikasi MDM dan pengawasan, bagian inti akun dan autentikasi, Play Services, Play Store, WebView, Google Messages, TalkBack, kunci pendaftaran pembiayaan, dan bagian aktivasi/APN/provisioning/SIM-lock carrier
• Aplikasi tidak dikenal tidak pernah disentuh, dan hanya aplikasi terpasang, relevan dengan brand, dan terdaftar yang disentuh

🛡️ Proteksi
• Proteksi aplikasi default mencakup launcher, keyboard, dialer, aplikasi SMS, dan browser saat ini
• Proteksi aplikasi terakhir mencakup browser, galeri, file manager, kamera, keyboard, launcher, dialer, SMS, jam dan alarm, kalender, dan kontak
• Layanan aksesibilitas aktif dilindungi, dan Switch Access serta Sound Amplifier duduk di CAUTION
• Penyiapan harus selesai sebelum batch, supaya HP yang setengah disiapkan tidak di-debloat secara buta
• Brand tidak dikenal fail-closed: hanya preload Google dan partner yang ditampilkan, dengan peringatan
• Aplikasi bawaan region tetap di keluarga brand-nya sendiri
• Entri backup, sesi, profil, dan keep-list divalidasi, jadi baris yang ditanam tidak bisa menjalankan perintah
• Query paket yang gagal atau mengembalikan sampah diperlakukan sebagai error, tidak pernah sebagai daftar kosong atau sukses
• Kesuksesan disable, enable, dan uninstall dinilai dari status paket nyata sesudahnya
• Restore hanya menerima aplikasi SAFE dan CAUTION terdaftar, memverifikasi tiap aplikasi benar-benar kembali, dan melewati entri sampah atau BLOCKED dengan laporan
• Tindakan pencarian memakai proteksi, titik restore, dan aturan konfirmasi yang sama dengan batch
• Aplikasi yang sudah dimatikan tidak dihitung sebagai baru dimatikan, dan menjalankan batch dua kali tidak melakukan hal berbahaya pada kali kedua
• Hapus permanen (Root Mode) hanya menerima paket SAFE/CAUTION terpasang, mem-backup setiap APK dulu, dan memvalidasi path APK sebelum menghapus

🎛️ Preset (jumlah)
• Light, 335 aplikasi: iklan, sponsor, promo, demo, dan ekstra preload, titik awal paling lembut
• Balanced, 917 aplikasi: setiap aplikasi SAFE, pembersihan penuh yang direkomendasikan
• Aggressive, 1.889 aplikasi: SAFE plus CAUTION, minus aplikasi pembiayaan, paylater, perbankan, wallet, dan kunci akun, selalu dikecualikan dan diperiksa kebocorannya
• Privacy, 158 aplikasi: iklan, analitik, telemetri, pelacakan, rekomendasi, dan layanan log
• Gaming, 996 aplikasi: SAFE plus aplikasi CAUTION sosial dan e-commerce, sementara alat game, game booster, dan manager dipertahankan
• Setiap preset tetap membuka checklist kosong dan alur konfirmasi yang sama

🌈 Katalog tema (75 tema, 11 grup)
• Classic, 5: default, matrix, amber, ocean, mono
• Ice Cream, 8: vanilla, strawberry, mint-choco, matcha, taro, mango, bubblegum, cookies
• Extra, 2: sunset, sakura
• Neon and Sci-Fi, 8: cyberpunk, tron, vaporwave, synthwave, nebula, lava, frost, hologram
• Tokyo, 8: tokyo-night, shibuya, akihabara, shinjuku, asakusa, ginza, harajuku, sumida
• Night, 8: midnight, moonlight, starlight, aurora, eclipse, twilight, night-drive, firefly
• RGB, 12: rgb-rainbow, rgb-wave, rgb-neon, rgb-fire, rgb-ice, rgb-sunset, rgb-galaxy, rgb-candy, rgb-toxic, rgb-royal, rgb-prism, rgb-laser
• Kawaii, 8: sakura-milk, peach-soda, lavender-milk, mint-candy, strawberry-milk, blueberry, honey, marshmallow
• Anime, 6: shonen, shojo, mecha, magical-girl, cyber-idol, retro-anime
• Nature, 6: forest, ocean-depth, desert, volcano, glacier, thunderstorm
• Seasons, 4: spring, summer, autumn, winter
• Mono dan no-color tetap benar-benar polos, termasuk setelah restart

🌍 Bahasa
• Inggris, Indonesia, Korea, Jepang, dan Mandarin Sederhana, terjemahan menu penuh, disimpan untuk run berikutnya
• Karakter CJK lebar diukur dengan benar di menu, dashboard, checklist, kotak, pembungkusan, dan pemeriksaan pemotongan
• Ekspor scan, laporan, kartu hasil, audit izin, aplikasi tidak dikenal, catatan uninstall, dan log mengikuti bahasa aktif
• Nama aplikasi tetap sebagai nama store atau launcher aslinya di setiap bahasa
• Kata konfirmasi DISABLE dan UNINSTALL tetap sama di setiap bahasa; kata hapus permanen mengikuti bahasa (HAPUS PERMANEN / DELETE PERMANENT)

📱 Brand dan carrier yang tercakup
• OPPO, OnePlus, Realme, Xiaomi, Redmi, POCO, Samsung, Vivo, iQOO, Infinix, Tecno, dan itel
• Google Pixel, ASUS ROG Phone, ASUS Zenfone, Black Shark, Red Magic, nubia dan ZTE, Nokia dan HMD, Honor dengan Huawei lama, Advan, Motorola, dan Nothing dengan CMF
• Sony Xperia, LG, TCL, Sharp AQUOS, dan Fairphone
• Carrier termasuk Verizon, T-Mobile, AT&T, Metro, Cricket, UScellular, Vodafone, Orange, MyTelkomsel, myXL, myIM3, dan mySF
• Preload Google, Microsoft, Amazon, Meta, sponsor, periklanan, analitik, dan telemetri di semua brand
• Brand, nama ROM, versi, dan region terdeteksi otomatis, dengan label umum alih-alih tebakan saat tidak bisa dibuktikan

🗂️ Catatan dan file
• Aplikasi sistem yang dimatikan dicatat untuk Restore, dengan restore selektif, restore berdasarkan sesi, titik restore, dan undo sesi terakhir
• Aplikasi non-sistem yang di-uninstall dicatat terpisah dan tidak pernah diklaim bisa di-restore
• Aplikasi yang dihapus permanen dicatat di debloat-permanent.txt, dengan backup APK di /sdcard/Debloater/permanent-backup/ untuk Pasang ulang dari backup
• Keep list mengingat aplikasi yang ingin kamu biarkan, dan pembelajaran pengecualian mengingat aplikasi yang terus kamu hilangkan centangnya
• File scan, laporan, kartu hasil, audit izin, ekspor aplikasi tidak dikenal, dan log berbagi satu format yang dipercantik
• File backup, profil, keep-list, dan sesi tetap bisa dibaca mesin, satu paket per baris, dengan header rapi
• Penulisan file gagal dengan jujur: penyimpanan yang gagal dilaporkan sebagai gagal, tidak pernah sebagai sukses

━━━━━━━━━━━━━━━━━━━━
🛡️ KEAMANAN (setiap versi)
━━━━━━━━━━━━━━━━━━━━

• Non-root: tidak perlu root, tidak menghapus file sistem, aplikasi sistem hanya dinonaktifkan secara bisa-dibatalkan lewat Shizuku
• Root Mode bersifat opsional dan terdeteksi otomatis; penghapusan permanen hanya ada di sana, di balik menu X, dengan backup APK dulu dan konfirmasi ketik
• Aplikasi non-sistem berlabel uninstall dihapus diam-diam beserta datanya hanya setelah kamu mengetik UNINSTALL, pasang ulang dari store untuk mendapatkannya kembali
• Aplikasi BLOCKED tidak pernah bisa dinonaktifkan, di-uninstall, atau dihapus permanen; aplikasi tidak dikenal tidak pernah disentuh
• Hanya aplikasi terpasang, relevan dengan brand, dan terdaftar yang disentuh
• Checklist mulai kosong: centang aplikasi sendiri, Enter yang tidak sengaja tidak mematikan apa pun; CAUTION perlu mengetik DISABLE
• Proteksi aplikasi default dan aplikasi terakhir, keep list, peringatan ketergantungan
• Titik restore otomatis, restore selektif/sesi, undo sesi terakhir, verifikasi restore
• Health check, deteksi pengaktifan ulang OTA, verifikasi backup, pemeriksaan awal
• Aplikasi pembiayaan/kunci perangkat hanya untuk HP yang sudah lunas penuh dan dilepas penyedia; kunci pendaftaran tidak pernah dipaksa mati
• Menghapus data aplikasi bersifat opsional, mati secara default, dan tidak bisa di-restore
• Reboot hanya dari menu R, tidak pernah dipaksa di tengah alur
• Setelah setiap restart HP, Shizuku harus dijalankan lagi sebelum debloat di perangkat non-root; aplikasi yang dimatikan tetap dimatikan
"""
CHANGELOG_EN = """━━━━━━━━━━━━━━━━━━━━
ANDROID DEBLOATER: FULL CHANGELOG
by GsmXteaM • Termux • Root + Shizuku
━━━━━━━━━━━━━━━━━━━━

Turn off preinstalled apps you never use. On non-root devices everything
runs through Shizuku: system apps are only disabled and can be turned
back on anytime from Restore, and non-system sponsor apps can be
uninstalled with their data to free storage, clearly labeled before you
confirm. On rooted devices the script detects root automatically and
unlocks the permanent-delete menu.

📖 HOW TO READ THE LISTS
• 🟢 SAFE: ok to turn off, core phone functions keep working
• 🟡 CAUTION: you can turn it off, but a feature will stop; read first, type DISABLE to confirm
• 🔴 BLOCKED / LOCKED: never touched, turning it off could break the phone
• [uninstall + delete data]: not a system app, removed silently with its data after you type UNINSTALL
• [disable only]: system app, only turned off, Restore can bring it back
• [blocked]: locked for your safety

📊 VERSION SUMMARY
• v1.0: ColorOS beginning, reversible disable, SAFE / CAUTION / BLOCKED lists, scan, preview, restore
• v1.1: multi-brand, 485 SAFE, 343 CAUTION, 145 LOCKED, 973 apps, categories, search, keep list, presets groundwork, health check
• v1.2: real app names for all, smarter checklist starting empty, 464 SAFE, 364 CAUTION, 145 LOCKED, 973 apps, 10 new features, 11 UI upgrades, first themes
• v1.3: more brands, English and Indonesian, large-text, result card, 685 SAFE, 644 CAUTION, 209 LOCKED, 1,538 apps, 39 themes
• v1.4: Korean, Japanese, and Chinese, Verizon, managers and game boosters to CAUTION, cute and handsome UI, 635 SAFE, 700 CAUTION, 236 LOCKED, 1,571 apps, 75 themes
• v1.5: 740 new apps, region ROM bloatware, silent uninstall with labels, complete scan list, 917 SAFE, 1,083 CAUTION, 311 LOCKED, 2,311 apps, 75 themes, 5 languages
• v1.6: Root Mode, one script for rooted and non-rooted devices, automatic backend detection
• v1.7: permanent delete menu (Root), reinstall from backup, 5-mode reboot menu, full language sync for new menus
• v1.7 (20 December 2026 build): script released without obfuscation, fully open source; full display-language sync across 5 languages (637 matching keys, including 431 dependency warnings); System Updates menu in Tools 21 to disable system update apps per brand (root or Shizuku); Delete Folder keeps debloat-disabled-backup.txt; built-in changelog is plain text

━━━━━━━━━━━━━━━━━━━━
🚀 v1.0: THE BEGINNING (ColorOS)
━━━━━━━━━━━━━━━━━━━━

✨ Features
• First release: a Python script for OPPO ColorOS, run in Termux with Shizuku permission
• Made for one job: turn off system bloatware safely, with no bootloop after restart
• Menu flow: set up Shizuku, scan packages, disable SAFE, disable CAUTION, restore, list disabled
• Scan first: see which listed apps are actually installed on your phone before changing anything
• Numbered preview with app names and reasons, so you know what each app does before ticking it
• Exclusions: untick anything you want to keep, only ticked apps are disabled
• Every disabled app is recorded, so Restore can turn it back on later
• Only installed, listed packages are acted on; unknown apps are never touched

🛡️ Safety
• Reversible method only: apps are disabled for the user (pm disable-user), never uninstalled
• No root needed, no deleting system files
• Three lists from day one: SAFE, CAUTION, and BLOCKED
• BLOCKED covers boot-critical parts: launcher, dialer, SMS, keyboard, security/permission core, telephony, OTA updater, Play Services, Play Store, WebView, Google Messages, TalkBack
• Default-app protection: your current launcher, keyboard, dialer, SMS app, and browser are protected
• Last-app protection: the script will not turn off your only browser, gallery, file manager, camera, keyboard, launcher, dialer, or SMS app
• CAUTION needs typing DISABLE, so it cannot happen by accident
• ColorOS note: if commands fail, enable "Disable permission monitoring" in Developer options

🎨 UI
• Simple English terminal menu, ASCII markers that stay aligned in Termux fonts
• Clear SAFE / CAUTION / BLOCKED sections with counts

━━━━━━━━━━━━━━━━━━━━
📱 v1.1: MULTI-BRAND
━━━━━━━━━━━━━━━━━━━━

📱 Brands & packages
• No longer ColorOS-only: OPPO, OnePlus, Realme, Xiaomi, Samsung, Vivo, iQOO, Infinix, Tecno, itel, Google Pixel, ASUS ROG Phone, Black Shark, and Red Magic
• All ColorOS versions supported, including legacy OPPO packages
• Google bloatware added: optional Google apps SAFE, main/feature Google apps CAUTION, Play Services / Play Store / WebView / Messages / TalkBack BLOCKED
• Microsoft apps and sponsored preloads added
• Ads, analytics, and telemetry sweep added across brands
• Legacy package sweep for older phones from the same brands
• Google Developer Verifier, Key Verifier, and SafetyCore in SAFE; Samsung verifier variants SAFE, Samsung Auto Blocker / Device Security CAUTION
• Lists: 485 SAFE • 343 CAUTION • 145 LOCKED (973 apps)

✨ Features
• Auto brand + ROM detection: brand, ROM name, and version are detected for you (MIUI vs HyperOS, One UI, Funtouch vs OriginOS, and more); a generic label is shown instead of guessing when the version is unknown
• Brand filter: only your brand plus Google/partner preloads are shown, other brands stay hidden
• Categories: Ads & Analytics, Google Extras, Social & Partner Preloads, Microsoft & Sponsors, Financing (paid off only), OEM Extras
• Search by package name, disable by category
• Dependency warnings: apps tied to push notifications, payments, accounts, or personalization warn you first
• Keep list and exclusion learning: apps you keep unticking are remembered
• Selective restore, restore by session, automatic restore point, undo last session
• Health check, OTA re-enable detection (apps an update turned back on), backup verification
• Profile export/import, log and report export
• Pre-flight check before batches (battery and free space)
• Automatic mode for people who prefer a faster flow over menus
• Optional clear app data per batch to free storage: off by default, asked every time, cannot be restored

🛡️ Safety / classification
• Competitive/tournament games in CAUTION, so their big downloaded data is not put at risk; casual preload games like Candy Crush stay SAFE
• Financing and device-lock apps CAUTION for fully paid-off, provider-released phones only
• Samsung Knox Guard (kgclient) BLOCKED on purpose: force-disabling it can trigger a persistent lock; the provider must release enrollment instead
• Packages touching push, payments, accounts, or system personalization stay CAUTION

🎨 UI
• Cleaner grouped menus, dashboard status, progress while disabling
• English text throughout, DISABLE confirmation for CAUTION

━━━━━━━━━━━━━━━━━━━━
✨ v1.2: SMARTER, SAFER CHECKLIST, PRETTIER
━━━━━━━━━━━━━━━━━━━━

🏷️ App names & lists
• Real official app names for every listed app, embedded in the script and correct offline
• Descriptive names for system components that have no store listing
• Search now matches the official app name as well as the package name
• Online name fallback for unlisted apps only, trusted only on an exact package match, capped and cached
• Social media and e-commerce apps moved SAFE → CAUTION (Facebook, Instagram, TikTok, Snapchat, Pinterest, X, LinkedIn, Shopee, Tokopedia, Lazada, Amazon, eBay, AliExpress, and more), because their cached/downloaded data is large
• Stock YouTube and YouTube Music moved CAUTION → SAFE for Morphe users
• Lists: 464 SAFE • 364 CAUTION • 145 LOCKED (973 apps, all with real names)
• Backup, profile, report, and scan files now live in /sdcard/Debloater/

✨ Features (10 added)
• Reboot on main-menu R; after batches the script only shows a tip, never forces a reboot prompt
• Last-used info in CAUTION preview and scan: never used, today, or N days ago
• Unknown system apps export, so new bloatware can be reported for classification
• Restore from restore point: re-enable everything disabled after that point
• Presets (menu P): Light (ads/sponsors), Balanced (all SAFE), Aggressive (SAFE + CAUTION minus financing), Privacy (ads/analytics), Gaming (SAFE + social/e-commerce, game tools kept)
• Batch disable straight from search results
• Keep-list manager checklist
• Live Shizuku status in the main menu
• App detail view in search: version, installer, dates, state, last used, sensitive permissions
• Permission audit (Tools 11): listed apps holding granted sensitive permissions, with optional batch disable

🎨 UI (11 upgrades)
• Compact breadcrumb headers in submenus, full banner only on the main menu
• Grouped main menu: DEBLOAT / MANAGE / SYSTEM
• Toggle checklist with [x] / [ ] boxes, pagination 15 per page (n/p), all / none / only 2,5 pick-only mode
• CAUTION sorted never-used first
• CONFIRM and RESULT summary boxes around every batch
• Scan summary box first, full scan saved to /sdcard/Debloater/debloat-scan.txt
• Dynamic status: disabled count, keep count, battery, free space
• Progress bar showing app names
• First themes: default, matrix, amber, ocean, mono (Tools 12), saved for next runs
• Consistent prompt hints, q = back/cancel everywhere
• First-run 4-step setup wizard (Shizuku, scan, SAFE, reboot), rerunnable from Tools
• Aurora design: gradient colors, dashboard strip, card menus

🛡️ Safety & fixes
• Checklist starts EMPTY everywhere (SAFE, CAUTION, category, preset, search, permission audit): tick apps yourself, a stray Enter disables nothing and warns instead
• Keep list cannot be wiped by an empty Enter; deliberate automatic mode unchanged
• Shizuku setup fully automatic and beginner-simple; failure shows a simple checklist (internet on, Shizuku installed, Shizuku started)
• Root-mode Shizuku detected (emulators/virtual spaces, uid=0), slow first connection retried automatically
• Free space shown in GB with one decimal, not raw bytes
• UI centered on screen, re-reads terminal width on every draw, auto-redraws on pinch zoom / keyboard resize; tidy down to about 32 columns
• Full audit, 13 bugs fixed: no crash on closed input, sdcard saves really happen and failures are reported honestly, restore-all can no longer switch on hundreds of apps by accident, restore verifies each app really came back, unknown options rejected

━━━━━━━━━━━━━━━━━━━━
🌍 v1.3: MORE BRANDS, LANGUAGES, RESULT CARD
━━━━━━━━━━━━━━━━━━━━

📱 Brands & packages
• New brands: Nokia/HMD, POCO, Honor (+ legacy Huawei/EMUI), nubia/ZTE, Advan, Motorola, Nothing/CMF
• Expanded: Realme, Redmi/Xiaomi, ASUS Zenfone/ZenUI (ASUS detection now tells Zenfone, ROG Phone, and generic ASUS apart)
• Nokia Evenwell telemetry/background-killers in SAFE; cameras, FM radio, and push stay CAUTION; OTA and face unlock BLOCKED
• POCO Store/Community SAFE, App Vault CAUTION, POCO Launcher BLOCKED
• Honor push CAUTION; HONOR Home, HONOR ID, and updater BLOCKED
• Nothing Lock Glimpse lock-screen ads SAFE; Glyph Composer and Essential Space CAUTION; Glyph core, launcher, and OTA BLOCKED
• Lists: 685 SAFE • 644 CAUTION • 209 LOCKED (1,538 apps, real names for all)
• Auto brand + ROM detection and brand filter for every supported brand

✨ Features
• English / Indonesian language toggle (Tools 14), saved for next runs; DISABLE confirmation stays the same in both
• Large-text mode (Tools 15): bigger spacing, 8 apps per checklist page, explicit on/off choices
• Shareable result card after each batch (Tools 16): device, date, batch split, failures, data cleared, totals, category breakdown, top apps, free space, battery; saved to /sdcard/Debloater/
• Result card and scan file use a neat left-aligned format that stays readable in any editor or chat app

🌈 Themes (39 total, 6 groups)
• Classic: default, matrix, amber, ocean, mono
• Ice Cream: vanilla, strawberry, mint-choco, matcha, taro, mango, bubblegum, cookies
• Extra: sunset, sakura
• Neon/Sci-Fi: cyberpunk, tron, vaporwave, synthwave, nebula, lava, frost, hologram
• Tokyo: tokyo-night, shibuya, akihabara, shinjuku, asakusa, ginza, harajuku, sumida
• Night: midnight, moonlight, starlight, aurora, eclipse, twilight, night-drive, firefly
• Paginated theme menu with gradient preview bars, opens at your current theme

🎨 UI & fixes
• Indonesian UI fully translated and aligned; header centered; dashboard labels no longer stick to values
• Large-text dashboard shows device, Shizuku, disabled, keep list, battery, free space, and list counts, one per line
• Menu picks work first try, q/0 goes back instantly, typed text survives keyboard show/hide
• Pause prompt no longer duplicates when the keyboard shows/hides or the screen resizes
• Checklist footer/prompt no longer stacks or duplicates on page changes
• Scan file and unknown-apps export tidied: device, date, counts, sections, app name first, package below if long, CAUTION last-used info, disabled/protected markers

━━━━━━━━━━━━━━━━━━━━
🎨 v1.4: CUTE, HANDSOME & SAFER
━━━━━━━━━━━━━━━━━━━━

🌍 Languages
• Korean, Japanese, and Simplified Chinese added (Tools 14), full UI translation, saved for next runs
• Layout is wide-character (CJK) aware everywhere: menus, dashboard, checklist, and boxes stay aligned; exports and result card follow the active language; DISABLE stays unchanged

📱 Brands & packages
• Verizon carrier apps added (+31): promo/demo SAFE; My Verizon, Verizon Cloud, Verizon Messages, Call Filter, Protect, Digital Secure, Family, and account apps CAUTION with warnings; APN, provisioning, and SIM-lock BLOCKED
• Presets now cover newer brands and Verizon like older brands: Light, Balanced, Aggressive, Privacy, Gaming
• Lists: 635 SAFE • 700 CAUTION • 236 LOCKED (1,571 apps, real names for all)

🔀 Safer classification
• Phone/device managers moved SAFE → CAUTION because they are useful for checking device health: Phone Manager, Transsion Phone Master Services, MIUI Cleaner, Mi Cleaner, realme Security Check, ColorOS Health Check, ASUS Device Health, nubia Process Manager and Antivirus, Samsung Parental Controls, Honor Intelligent Diagnosis
• iManager (vivo/iQOO) and Phone Master (Infinix/Tecno/itel) added to CAUTION
• Game boosters/game space moved SAFE → CAUTION across ColorOS, OnePlus, vivo/iQOO, Black Shark, Transsion, Samsung, ASUS, Honor, Motorola, nubia, and Xiaomi
• Google Play Games moved SAFE → CAUTION
• Pure game stores/hubs, telemetry/background-killers, support hubs, and third-party trial antivirus stay SAFE

🔍 Full safety audit & fixes
• Setup wizards, provisioning/OOBE, MDM/supervision, and Samsung knoxguard locked (BLOCKED)
• Financing apps warn in preview: only after fully paid off and provider released; Aggressive preset truly excludes financing and account-lock apps (leak fixed)
• Account apps warn to sign out first, so no repeated activation lock after reboot
• Batch checks phone setup is finished first; in automatic mode it blocks if setup is incomplete
• Launcher/keyboard protection strengthened, plus new clock/alarm, calendar, and contacts last-app groups
• Unknown brand now fail-closed: only Google/partner preloads shown, not all apps
• OTA re-disable and restore paths filtered to listed SAFE/CAUTION apps only; backup/session files validated
• Search single-disable now uses the same protections and creates a restore point/session like batches
• Switch Access and Sound Amplifier moved to CAUTION; active accessibility services are protected
• Checklist input cannot hang or crash; arrow keys no longer type into prompts
• Restore-all asks first, only re-enables apps that are really disabled, skips garbage/BLOCKED with a report
• Preset mislabels fixed: Privacy no longer includes Chrome, Light no longer includes carrier-config apps
• Telephony/IMS/carrier, auth/biometric/payment, and ecosystem-updater warnings added
• Already-disabled apps are not counted as newly disabled; running a batch twice is safe
• Failed package queries are told apart from empty results
• File writes fail honestly without crashing mid-batch; sdcard save results reported truthfully everywhere
• Strict option checking: unknown or extra options and invalid language or theme choices are clear errors
• Profile import dedupes, caps size, validates entries, and prefers the valid newer file

💫 Animations
• Pretty animations everywhere with theme gradients: banner shimmer, sweep dividers, typewriter headers, dashboard/result count-up, gradient spinner, gradient progress bar with app names, success-check animation, checklist stagger, wizard step indicator, theme-apply sweep, reboot countdown, invalid-option shake, battery meter
• Toggle in Tools 17; off automatically for no-color, mono theme, and non-terminal output; shorter in large-text
• Keypress interrupts animations and your typed input is kept; batches are faster

🌈 Themes (36 new, 75 total, 11 groups)
• RGB: rgb-rainbow, rgb-wave, rgb-neon, rgb-fire, rgb-ice, rgb-sunset, rgb-galaxy, rgb-candy, rgb-toxic, rgb-royal, rgb-prism, rgb-laser
• Kawaii: sakura-milk, peach-soda, lavender-milk, mint-candy, strawberry-milk, blueberry, honey, marshmallow
• Anime: shonen, shojo, mecha, magical-girl, cyber-idol, retro-anime
• Nature: forest, ocean-depth, desert, volcano, glacier, thunderstorm
• Seasons: spring, summer, autumn, winter
• All readable on black, preview bars in the theme menu, saved for next runs

🐱 Cute appearance (Tools 18)
• ASCII mascot cat / bunny / robot / off, with happy, sleepy, surprised, celebrate, and blink expressions
• Banner art styles: rounded, block, minimal, cute
• Menu group icons, particle effects (ASCII stars/hearts) on batch finish and theme change
• Time greeting on the dashboard in your language
• Progress bar styles: block, heart, star, arrow, wave (also on the battery meter)
• Auto theme by time of day: morning sakura-milk, midday mint-candy, evening twilight, night cyberpunk
• Result-card achievement badges: First Clean, 10/50/100/250 Apps Off, Privacy Hero, Gaming Ready, and more, in your language
• Appearance menu has a live preview of mascot, banner, theme, and progress style

🖼️ New handsome layout (all menus)
• Floating dashboard card: mascot, greeting, device, Shizuku, disabled, keep list, battery and storage gradient meters, list counts
• Two-column main menu on wide terminals with per-group accent colors, minimum gap, short labels, and clean single-column fallback
• Colored pill number chips, last-opened menu marker, accent rails, gradient fade dividers
• Tab breadcrumb headers, pill prompt, framed footer with key hints and selected status
• App-card checklist rows: big checkbox, colored app name, dim package, SAFE/CAUTION badge, last-used info
• Trophy result screen with celebrating mascot, count-up numbers, badge, and particles
• Scan summary category bars with counts and percent; on-screen scan list capped per group, full list in the file
• Visual wizard steps with the active step lit and mascot beside it
• Focus mode with its own sleek style: slim header, status pills, elegant menu with note pills, small mascot, no particles
• UI density compact / normal / comfy and screen frame rounded / double / minimal / none
• Status pills everywhere: Shizuku, battery, storage, disabled, keep list, list counts, badges
• All menus consistent in every language and width

🧰 Dashboard & file fixes
• Dashboard always shows greeting, Device, Shizuku, Disabled, Keep list, Battery, Storage, and Lists, even when Shizuku is off
• All mascots and expressions one neat aligned size in dashboard, banner, wizard, result, and preview
• Missing info restored on result card, scan summary, health check, app detail, and pre-flight
• All generated .txt/.log files beautified in one consistent format: scan, report, result card, permission audit, unknown apps, and log, neat in any editor, in your language

━━━━━━━━━━━━━━━━━━━━
📦 v1.5: REGION APPS, SILENT UNINSTALL, COMPLETE SCAN
━━━━━━━━━━━━━━━━━━━━

✨ v1.5 at a glance
• 740 new apps added, lists are now 917 SAFE, 1,083 CAUTION, 311 BLOCKED, 2,311 apps total with real names for all
• 5 languages: English, Indonesian, Korean, Japanese, Simplified Chinese
• Region ROM bloatware for Xiaomi and other brands, with region shown in the device name
• Silent uninstall for non-system apps, every app labeled, scan list complete and never cut off
• 75 themes, clean animations, cute mascot, badges, handsome single-column layout
• Banking, paylater, health, learning, and social apps moved to CAUTION
• Full safety audits with fail-closed fixes and updated presets

🌍 Languages and region
• Korean, Japanese, and Simplified Chinese added, full menu translation, saved for next runs
• Layout stays neat with wide CJK characters in every menu, dashboard, checklist, and box
• Exported files and the result card follow the language you picked
• The word DISABLE stays the same in every language, so confirmations never change
• Region detection: the device name can show the ROM region, for example OPPO ColorOS 16 (Indonesia), Samsung One UI (Indonesia), or Xiaomi HyperOS (China)
• Region is read only from confident build or CSC codes. If it cannot be proven, no region is shown instead of guessing
• Samsung region comes from its CSC code, and OPPO, Vivo, Honor, Motorola, Pixel Japan, ASUS, Nokia, Transsion, and LG regions are detected where the phone reports them clearly

📱 740 new apps
• More carriers: Verizon, T-Mobile, AT&T, Metro, Cricket, UScellular, Vodafone, Orange, plus Indonesian carriers MyTelkomsel, myXL, myIM3, and mySF
• Carrier promo and demo apps are SAFE, account, cloud, messages, call filter, and family apps are CAUTION with warnings, activation, APN, provisioning, and SIM-lock parts stay BLOCKED
• New brands: Sony Xperia, LG, TCL, Sharp AQUOS, and Fairphone, with brand detection and their launcher, keyboard, and setup parts locked
• AI apps added: Galaxy AI parts, Xiaomi HyperAI and XiaoAi, Breeno, vivo BlueLM Copilot, Honor YOYO, Nothing Essential Space, Pixel Studio, and Microsoft Copilot style preloads, CAUTION because AI features stop
• Meta and sponsor preloads: Meta AI, WhatsApp and WhatsApp Business, Disney+, JioHotstar, Spotify and Netflix style preloads
• Microsoft and Amazon preloads: Xbox Game Pass, Amazon Alexa, Audible, Amazon Music, plus Outlook, OneDrive, Teams, Office, and Kindle style preloads already covered
• Third-party browsers and stores: UC Browser, Brave, APKPure, and Aptoide, with browser protection so your last browser is never removed
• Antivirus and cleaner trials: Norton 360, Kaspersky, Clean Master, and CCleaner
• E-wallets and finance: DANA, OVO, GoPay, ShopeePay, LinkAja, i.saku, Sakuku, Kredivo and Akulaku style paylater, all CAUTION with account and payment warnings
• Preload games: casual games stay SAFE, competitive games stay CAUTION so big downloads and progress are protected
• Only verified real apps were added. Guessed package names were skipped, and every app shows its real store or launcher name

🗺️ Region ROM bloatware
• Xiaomi China ROM: China stock apps, WeChat, QQ, Taobao, Pinduoduo, Alipay, Bilibili, Douyin, Baidu and Sogou keyboards, Mi Wallet and payment parts
• Xiaomi Global ROM: Mi Doc Viewer, SHAREit, Opera News, Mi Fitness, Zepp Life, and global sponsor preloads
• Xiaomi Indonesia ROM: J&T, JNE, SiCepat, Vidio, RCTI+, detikcom, Blibli, Bukalapak, BCA mobile, BRImo, Livin Mandiri, Halodoc, and Ruangguru
• Xiaomi EU ROM: European carrier AppCloud apps, Zalando, Vinted, Ryanair, easyJet, DB Navigator, and SNCF Connect
• Samsung regions: Korea apps like KakaoTalk, NAVER, and T map, India apps like Samsung Pay mini and My Galaxy, Europe apps like upday and AppCloud
• OPPO, OnePlus, and Realme China and Global apps: HeyTap services, Breeno parts, OPPO Store, OnePlus Store, and China social and shopping preloads
• Vivo and iQOO OriginOS China apps: vivo Wallet, iManager, Safety Center, App Clone, and China widgets and wallpapers
• Honor MagicOS China apps: YOYO, Honor Video, Honor Music, Honor Translator, and Quick App Center
• Transsion regional apps: Palm Store, AHA Games, Hi Browser, Boomplay, Infinix and Tecno Wallet, Phone Master Security, and XClub
• Motorola China MyUI apps, LG Korea carrier apps, and Sony, Sharp, and Pixel Japan apps with FeliCa and Osaifu-Keitai payment parts
• Region apps only show on the brands they belong to. Unknown brands stay fail-closed

🔀 Safer classification
• Banking and paylater apps are CAUTION because users usually need them, with account and payment warnings
• Health apps are CAUTION: Digital Wellbeing, OPPO Health, Pixel Watch, Galaxy Wearable, heart rate, and health widgets
• Learning and education apps are CAUTION: Study Center, Translate, Play Books, Kindle, Mi Reader, Kids Mode, and reading apps
• Social media, community, and chat apps are CAUTION, including region social apps, Google Meet, Skype, XClub, Xiaomi Community, and Samsung Members
• Phone and device managers are CAUTION: Phone Manager, iManager, Phone Master, MIUI Cleaner, Security Check, and Health Check
• Game boosters and game space apps are CAUTION: Game Space, Ultra Game Mode, Samsung Game Tools and Gaming Hub, Armoury Crate, Moto Gametime, and Google Play Games
• Small non-competitive games stay SAFE, competitive and large-download games stay CAUTION
• Promo, ads, telemetry, stores, streaming duplicates, news, and trial apps stay SAFE

🗑️ Silent uninstall and labels
• Non-system sponsor and preload apps can be uninstalled silently through Shizuku, together with their data, so they stop eating storage
• This works for SAFE and CAUTION apps that are proven non-system user apps. If that cannot be proven, the script fails closed and only disables
• Every app is labeled everywhere: [uninstall + delete data], [disable only], or [blocked], in checklists, preview, scan, search, app detail, and the scan file
• Protected apps keep their label too, so you always see what would happen before ticking anything
• The confirm screen separates Will uninstall and Will disable counts, warns that CAUTION accounts, data, and progress are deleted, and asks you to type UNINSTALL once
• Restore cannot bring uninstalled apps back. Reinstall them from the store and log in again if you need them
• System apps are never uninstalled, and BLOCKED or protected apps are never uninstalled
• Uninstalled apps are recorded in their own file, shown separately in the result and report, and restore screens explain the store reinstall clearly
• Search can uninstall a single non-system app too, with the same typed confirmation

🔍 Scan, complete list
• Scan list is no longer cut off. The complete SAFE, CAUTION, and BLOCKED list is shown, page by page
• Summary comes first with list bars, category bars, uninstallable count, and the saved scan file note
• Every scan row shows the app name, package, action label, and disabled or protected markers
• The full scan file carries the same labels and counts, neat in any editor

🎨 Themes, animations, mascot, layout
• 36 new themes, 75 themes in 11 groups: Classic, Ice Cream, Extra, Neon, Tokyo, Night, RGB, Kawaii, Anime, Nature, and Seasons
• Theme colors are consistent and vivid on every element: chips, labels, values, dashboard, footer, and frame all follow the theme
• Clean animations: shimmer banner, gradient progress, count-up results, success check, wizard steps, reboot countdown, and a tidy rotating spinner
• Cute mascot cat, bunny, or robot with expressions, banner styles, progress styles, particles, time greeting, auto theme by time of day, and result badges
• Handsome single-column main menu in numeric order inside groups, colored number chips, note pills, tab breadcrumbs, app-card checklist, sticky footer, and trophy result screen
• Dashboard always shows greeting, device with region, Shizuku, disabled, keep list, battery, storage, and list counts, even when Shizuku is off
• Frame styles rounded, double, minimal, and none are consistent on every side, and focus mode keeps the same menus and information with less decoration
• No text is truncated or missing in any of the 5 languages, at narrow or normal widths, in large-text or focus mode

🛠️ Safety audits, presets, files
• Full safety audits were run again and again, and every real error found was fixed
• Fail-closed everywhere: if a package query fails or returns garbage, the script stops and reports it instead of claiming success or acting blind
• Success is judged from the real package state after disable, enable, or uninstall, never from output text alone
• Shizuku status check is strict, search cannot enable BLOCKED apps, and restore only accepts listed SAFE and CAUTION apps
• Presets updated for all new bloatware: Light 335, Balanced 917, Aggressive 1,889, Privacy 158, Gaming 996
• Aggressive excludes financing, paylater, banking, wallet, and account-lock apps, with leaks fixed and checked
• Gaming keeps game tools and managers, Light catches sponsor and promo preloads, Privacy catches ads, analytics, and telemetry
• Checklist starts empty everywhere, so a stray Enter disables nothing, and the keep list cannot be wiped by an empty Enter
• Shizuku setup is automatic and silent, with a simple checklist if it fails, no commands to copy into a browser
• Scan, report, result card, permission audit, unknown apps, uninstalled record, and log files are beautified in one consistent format, in your language
• Restore points, sessions, undo last session, backup verification, health check, and OTA re-enable detection were hardened, with honest failure messages

━━━━━━━━━━━━━━━━━━━━
👑 v1.6: ROOT MODE
━━━━━━━━━━━━━━━━━━━━

✨ One script, rooted and non-rooted
• Root Mode added: the same script now runs on rooted devices and non-rooted devices
• Automatic backend detection: root is tried first through su (uid=0), and if there is no root it falls back to Shizuku (rish) automatically
• Detection is cached, so the Magisk / KernelSU / APatch grant popup appears only once per run; tap Grant/Allow for Termux on first run
• Dashboard shows the active mode: in Root Mode the label reads Mode with ( Devices Root ), in non-root mode it stays Shizuku
• Force a backend anytime: --root, --shizuku, or --auto flags, or the DEBLOAT_MODE environment variable; flags combine with existing commands like --dry-run and --safe
• Every existing feature works in both modes: scan, SAFE/CAUTION disable, silent uninstall, restore, presets, search, permission audit, health check
• Category lists unchanged: 917 SAFE, 1,083 CAUTION, 311 BLOCKED, exactly as v1.5

🎨 UI wording
• The displayed ":: 0 or q = back" hint was removed; typing 0 or q still goes back everywhere
• Banner pills now read (Multi-Brand) (Termux) (Shell-GsmXteaM)

━━━━━━━━━━━━━━━━━━━━
💀 v1.7: PERMANENT DELETE, REINSTALL, REBOOT MENU
━━━━━━━━━━━━━━━━━━━━

🗑️ Permanent delete menu (menu X, Root Mode only)
• Reinstall as system app now uses a KernelSU/Magisk module overlay for EROFS partitions, active after reboot
• Soft Reboot fixed: full framework restart (detached stop/start) replaces ctl.restart zygote which could stick at logo on Samsung
• Delete Debloater folder menu now also removes debloat-log.txt and debloat-scan.txt from Termux home
• Tools menu 20: Delete Debloater folder (/sdcard/Debloater) with permanent-backup warning and Enter confirmation
• Time greeting fixed: morning 05-11, afternoon 11-15, evening 15-18, night 18-05
• Follow-up navigation audit: checklist option 0 now exits, invalid choices in scan and search now show a warning
• Menu X: read-only EROFS partitions are now handled with a KernelSU/Magisk module whiteout overlay plus bind mount, and Reinstall removes that overlay again
• Menu X Permanent Delete is shown in the main menu only when Devices Root is active; the last-opened marker now also records menu X
• Permanently delete the SAFE list (recommended) or the CAUTION list (features may stop): the system APK files themselves are removed, not just disabled
• APKs are backed up first to /sdcard/Debloater/permanent-backup/ before anything is deleted, one folder per package, split APKs included
• Backup is verified per APK before deletion; if backup fails, deletion is cancelled and no destructive command runs
• Permanent success is recorded only when every APK file is verified gone; if files remain, it is not recorded as permanent
• Preview shows how many packages will be deleted, and confirmation requires typing HAPUS PERMANEN (Indonesian) or DELETE PERMANENT (other languages)
• Only installed SAFE/CAUTION packages are touched; BLOCKED packages can never be permanently deleted
• Deleted packages are recorded in debloat-permanent.txt, and a reboot is offered when finished
• New option: permanently delete one package, picked by number from the installed SAFE/CAUTION list with paging, same backup and typed confirmation, ideal for a safe first test on a rooted phone
• Warnings are shown up front: Restore cannot bring these back, and OTA updates may fail after system files are removed

♻️ Reinstall from backup
• New option inside menu X: Reinstall from backup lists every package in the permanent-backup folder with its APK count
• Reinstall one package, or type a to reinstall everything at once
• Install as a regular app (easiest, split APKs handled automatically) or as a system app (APK copied back to /system/app, permissions set, reboot offered)

🔁 Reboot menu (menu R, 5 modes)
• Menu R now opens a reboot submenu instead of rebooting directly:
  1. Soft Reboot: restart the UI/zygote only, no kernel restart, fast after disabling system apps
  2. Reboot Device: normal restart
  3. Reboot Recovery: recovery mode
  4. Reboot Fastboot: fastbootd mode
  5. Reboot Bootloader: bootloader mode, and on Samsung devices this automatically becomes Reboot Download Mode for Odin
• Every mode asks for confirmation first and works in both Root Mode and Shizuku mode

🌍 Language sync for new menus
• Menu X and menu R fully follow the selected language in all 5 languages: Indonesian, English, Korean, Japanese, and Simplified Chinese
• Labels, hints, warnings, counts, and results are translated; note pills sit neatly below each label, aligned the same way
• Mascot styles grew from 3 to 20: cat, bunny, robot, owl, wolf, dragon, panda, ghost, skull, penguin, alien, ninja, bug, hacker, terminal, fox, frog, bear, octopus, and rocket, each with 5 expressions and names in all 5 languages; menu number chips are aligned to the same width
• New Changelog menu in Tools (menu 19) with Indonesian and English options, readable page by page inside the script, wrapped to terminal width with gradient headings and aligned bullets
• Navigation fixes: menu 5 option 0/q now returns to the main menu, presets no longer repeat forever, category/preset menus no longer trap when the backend fails, and invalid choices in menu X/R/Changelog/Category/Preset/Keep List show an invalid message instead of silently exiting
• Menu navigation fixed everywhere: finishing a feature returns to that feature's own menu (Tools, menu X, menu R, Changelog, Category, Preset, Restore, Keep List), and 0/q goes up one level instead of jumping straight to the main menu
• The permanent-delete confirmation word follows the language too: HAPUS PERMANEN in Indonesian, DELETE PERMANENT in the others

━━━━━━━━━━━━━━━━━━━━
📚 REFERENCE DETAILS (current)
━━━━━━━━━━━━━━━━━━━━

🏷️ Classification rules
• SAFE means the app is a store, browser with alternatives, theme, game hub, promo, ad, analytics, telemetry, community or sponsor preload, duplicate media or entertainment app, casual small game, streaming duplicate, news preload, trial antivirus/cleaner, or optional Google app whose loss does not affect core phone functions
• CAUTION means a main or feature-bearing app: gallery, file manager, notes, clock and alarms, calculator, weather, health, cloud and backup, wallet and payment, assistant and search, file sharing, screen recording, accessibility-adjacent apps, banking, paylater, e-wallets, learning and education, social media, phone/device managers, game boosters, competitive games, and anything touching push notifications, payments, accounts, or system personalization
• BLOCKED covers the stock launcher, dialer, default SMS app, keyboard, security center, permission controller, package installer, telephony and connectivity parts, OTA updater, boot-critical components, setup wizards, provisioning, MDM and supervision apps, account and authentication core parts, Play Services, Play Store, WebView, Google Messages, TalkBack, financing enrollment locks, and carrier activation/APN/provisioning/SIM-lock parts
• Unknown apps are never touched, and only installed, brand-relevant, listed apps are acted on

🛡️ Protections
• Default-app protection covers the current launcher, keyboard, dialer, SMS app, and browser
• Last-app protection covers browser, gallery, file manager, camera, keyboard, launcher, dialer, SMS, clock and alarms, calendar, and contacts
• Active accessibility services are protected, and Switch Access and Sound Amplifier sit in CAUTION
• Setup must be finished before batches, so a half-set-up phone is not debloated blindly
• Unknown brand is fail-closed: only Google and partner preloads are shown, with a warning
• Region stock apps stay on their own brand family
• Backup, session, profile, and keep-list entries are validated, so a planted line cannot run commands
• Package queries that fail or return garbage are treated as errors, never as empty lists or success
• Disable, enable, and uninstall success is judged from the real package state afterwards
• Restore only accepts listed SAFE and CAUTION apps, verifies each app really came back, and skips garbage or BLOCKED entries with a report
• Search actions use the same protections, restore point, and confirmation rules as batches
• Already-disabled apps are not counted as newly disabled, and running a batch twice does nothing harmful the second time
• Permanent delete (Root Mode) only accepts installed SAFE/CAUTION packages, backs up every APK first, and validates APK paths before deleting

🎛️ Presets (counts)
• Light, 335 apps: ads, sponsors, promo, demo, and preload extras, the gentlest starting point
• Balanced, 917 apps: every SAFE app, the recommended full clean
• Aggressive, 1,889 apps: SAFE plus CAUTION, minus financing, paylater, banking, wallet, and account-lock apps, always excluded and checked for leaks
• Privacy, 158 apps: ads, analytics, telemetry, tracking, recommendation, and log services
• Gaming, 996 apps: SAFE plus social and e-commerce CAUTION apps, while game tools, game boosters, and managers are kept
• Every preset still opens the same empty checklist and confirmation flow

🌈 Theme catalogue (75 themes, 11 groups)
• Classic, 5: default, matrix, amber, ocean, mono
• Ice Cream, 8: vanilla, strawberry, mint-choco, matcha, taro, mango, bubblegum, cookies
• Extra, 2: sunset, sakura
• Neon and Sci-Fi, 8: cyberpunk, tron, vaporwave, synthwave, nebula, lava, frost, hologram
• Tokyo, 8: tokyo-night, shibuya, akihabara, shinjuku, asakusa, ginza, harajuku, sumida
• Night, 8: midnight, moonlight, starlight, aurora, eclipse, twilight, night-drive, firefly
• RGB, 12: rgb-rainbow, rgb-wave, rgb-neon, rgb-fire, rgb-ice, rgb-sunset, rgb-galaxy, rgb-candy, rgb-toxic, rgb-royal, rgb-prism, rgb-laser
• Kawaii, 8: sakura-milk, peach-soda, lavender-milk, mint-candy, strawberry-milk, blueberry, honey, marshmallow
• Anime, 6: shonen, shojo, mecha, magical-girl, cyber-idol, retro-anime
• Nature, 6: forest, ocean-depth, desert, volcano, glacier, thunderstorm
• Seasons, 4: spring, summer, autumn, winter
• Mono and no-color stay truly plain, including after a restart

🌍 Languages
• English, Indonesian, Korean, Japanese, and Simplified Chinese, full menu translation, saved for next runs
• Wide CJK characters are measured correctly in menus, dashboard, checklist, boxes, wrapping, and truncation checks
• Scan, report, result card, permission audit, unknown-apps, uninstalled record, and log exports follow the active language
• App names stay as their real store or launcher names in every language
• The confirmation words DISABLE and UNINSTALL stay the same in every language; the permanent-delete word follows the language (HAPUS PERMANEN / DELETE PERMANENT)

📱 Brands and carriers covered
• OPPO, OnePlus, Realme, Xiaomi, Redmi, POCO, Samsung, Vivo, iQOO, Infinix, Tecno, and itel
• Google Pixel, ASUS ROG Phone, ASUS Zenfone, Black Shark, Red Magic, nubia and ZTE, Nokia and HMD, Honor with legacy Huawei, Advan, Motorola, and Nothing with CMF
• Sony Xperia, LG, TCL, Sharp AQUOS, and Fairphone
• Carriers including Verizon, T-Mobile, AT&T, Metro, Cricket, UScellular, Vodafone, Orange, MyTelkomsel, myXL, myIM3, and mySF
• Google, Microsoft, Amazon, Meta, sponsor, advertising, analytics, and telemetry preloads across brands
• Brand, ROM name, version, and region are detected automatically, with a generic label instead of a guess when they cannot be proven

🗂️ Records and files
• Disabled system apps are recorded for Restore, with selective restore, restore by session, restore point, and undo last session
• Uninstalled non-system apps are recorded separately and never claimed as restorable
• Permanently deleted apps are recorded in debloat-permanent.txt, with APK backups in /sdcard/Debloater/permanent-backup/ for Reinstall from backup
• Keep list remembers apps you want left alone, and exclusion learning remembers apps you keep unticking
• Scan file, report, result card, permission audit, unknown-apps export, and log share one beautified format
• Backup, profile, keep-list, and session files stay machine-readable, one package per line, with neat headers
• File writes fail honestly: a failed save is reported as failed, never as success

━━━━━━━━━━━━━━━━━━━━
🛡️ SAFETY (every version)
━━━━━━━━━━━━━━━━━━━━

• Non-root: no root needed, no deleting system files, system apps are only disabled reversibly through Shizuku
• Root Mode is optional and detected automatically; permanent deletion exists only there, behind menu X, with APK backup first and a typed confirmation
• Non-system apps labeled uninstall are removed silently with their data only after you type UNINSTALL, reinstall from the store to get them back
• BLOCKED apps can never be disabled, uninstalled, or permanently deleted; unknown apps are never touched
• Only installed, brand-relevant, listed apps are acted on
• Checklist starts empty: tick apps yourself, a stray Enter disables nothing; CAUTION needs typing DISABLE
• Default-app and last-app protection, keep list, dependency warnings
• Automatic restore point, selective/session restore, undo last session, restore verification
• Health check, OTA re-enable detection, backup verification, pre-flight check
• Financing/device-lock apps only for fully paid-off, provider-released phones; enrollment locks are never force-disabled
• Clearing app data is optional, off by default, and cannot be restored
• Reboot only from menu R, never forced mid-flow
• After every phone restart, Shizuku must be started again before debloating on non-root devices; disabled apps stay disabled
"""


def changelog_menu():
    while True:
        header("Changelog")
        section("Changelog", C.CYAN)
        choice_row(1, "Bahasa Indonesia", "v1.0 - v1.7", note_below=True)
        choice_row(2, "English", "v1.0 - v1.7", note_below=True)
        choice_row(0, T("back"), color=C.RED)
        choice = prompt(
            f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} "
        ).strip()
        if choice in ("0", "q", ""):
            break
        if choice not in ("1", "2"):
            warn(T("invalid")); pause(); continue
        text = CHANGELOG_ID if choice == "1" else CHANGELOG_EN
        refresh_width()
        width = max(32, WIDTH - 2)
        merged = []
        for raw_line in text.splitlines():
            s = raw_line.strip()
            plain = (s and not s.startswith(("•", "━"))
                     and not (s[0].isdigit() and ". " in s[:4])
                     and not s.startswith(("ANDROID DEBLOATER", "v1.", "📖",
                                           "📊", "🚀", "📱", "✨", "🌍",
                                           "🎨", "📦", "👑", "💀", "📚",
                                           "🛡️", "🏷️", "🎛️", "🌈", "🗂️",
                                           "🗑️", "♻️", "🔁", "🔀", "🔍",
                                           "🛠️", "🗺️", "💫", "🐱", "🖼️",
                                           "🧰"))
                     and not s.isupper())
            prev = merged[-1].strip() if merged else ""
            prev_plain = (prev and not prev.startswith(
                ("•", "━", "ANDROID DEBLOATER", "v1.", "📖", "📊", "🚀",
                 "📱", "✨", "🌍", "🎨", "📦", "👑", "💀", "📚", "🛡️",
                 "🏷️", "🎛️", "🌈", "🗂️", "🗑️", "♻️", "🔁", "🔀", "🔍",
                 "🛠️", "🗺️", "💫", "🐱", "🖼️", "🧰"))
                and not prev.isupper())
            if plain and prev_plain:
                merged[-1] = merged[-1].rstrip() + " " + s
            else:
                merged.append(raw_line)
        rendered = []
        for line in merged:
            stripped = line.strip()
            if not stripped:
                if rendered and rendered[-1]:
                    rendered.append("")
                continue
            if set(stripped) == {"━"}:
                rendered.append(
                    f"{C.BOLD}{gradient('━' * width)}{C.RESET}")
                continue
            if stripped.startswith("•"):
                body = stripped[1:].strip()
                chunks = _wrap_text(body, width - 4)
                for i, chunk in enumerate(chunks):
                    mark = f"{C.CYAN}•{C.RESET}" if i == 0 else " "
                    rendered.append(f" {mark} {C.WHITE}{chunk}{C.RESET}")
                continue
            if stripped[0].isdigit() and ". " in stripped[:4]:
                body = stripped.split(". ", 1)[1]
                chunks = _wrap_text(body, width - 6)
                for i, chunk in enumerate(chunks):
                    mark = (f"{C.CYAN}{stripped.split('.')[0]}.{C.RESET}"
                            if i == 0 else "  ")
                    rendered.append(f" {mark} {C.WHITE}{chunk}{C.RESET}")
                continue
            is_heading = (
                stripped.startswith(("ANDROID DEBLOATER", "v1.", "📖", "📊",
                                     "🚀", "📱", "✨", "🌍", "🎨", "📦",
                                     "👑", "💀", "📚", "🛡️", "🏷️", "🎛️",
                                     "🌈", "🗂️", "🗑️", "♻️", "🔁", "🔀",
                                     "🔍", "🛠️", "🗺️", "💫", "🐱", "🖼️",
                                     "🧰", "🌍"))
                or stripped.isupper())
            for chunk in _wrap_text(stripped, width - 2):
                if is_heading:
                    rendered.append(
                        f" {C.BOLD}{gradient(chunk)}{C.RESET}")
                else:
                    rendered.append(f" {C.GRAY}{chunk}{C.RESET}")
        per_page = 22
        total = (len(rendered) + per_page - 1) // per_page
        for page in range(total):
            print()
            for line in rendered[page * per_page:(page + 1) * per_page]:
                print(line)
            print(f"{C.GRAY}{'─' * width}{C.RESET}")
            if page + 1 < total:
                answer = prompt(
                    f"{C.CYAN}>>{C.RESET} ( {page + 1}/{total} ) "
                    + T("changelog_page_prompt")).strip().lower()
                if answer == "q":
                    break
        pause()
        continue


def delete_debloater_folder():
    header(T("delete_folder"), parent=T("tools"))
    section(T("delete_folder"), C.RED)
    target = "/sdcard/Debloater"
    rc, out = rish_cmd(f"du -sh {target} 2>/dev/null")
    home_files = [f for f in (LOG_FILE, SCAN_FILE) if f.exists()]
    if (rc != 0 or not out) and not home_files:
        warn(T("delete_folder_none"))
        pause()
        return False
    warn(T("delete_folder_warn"))
    if rc == 0 and out:
        dim(f"    {out.split()[0]}  {target}")
    for f in home_files:
        dim(f"    {f}")
    # Pengecualian: record backup package yang dinonaktifkan tidak
    # ikut dihapus, supaya Restore tetap punya datanya.
    keep_name = "debloat-disabled-backup.txt"
    keep_path = f"{target}/{keep_name}"
    keep_existed = rish_cmd(f"test -f {keep_path}")[0] == 0
    if keep_existed:
        dim("    " + T("delete_folder_keep", path=keep_path))
    answer = prompt(f"{C.CYAN}>>{C.RESET} {C.BOLD}" + T("delete_folder_confirm") + f"{C.RESET}").strip().lower()
    if answer == "q":
        warn(T("cancelled"))
        pause()
        return False
    # Hapus isi folder satu per satu, lewati file pengecualian.
    # Nama entri divalidasi supaya tidak bisa keluar dari folder ini.
    failed = []
    rc_ls, out_ls = rish_cmd(f"ls -A {target} 2>/dev/null")
    entries = [line.strip() for line in (out_ls or "").splitlines()
               if line.strip()] if rc_ls == 0 else []
    for name in entries:
        if name == keep_name:
            continue
        if name in (".", "..") or "/" in name or "'" in name \
                or '"' in name:
            failed.append(name)
            continue
        if rish_cmd(f"rm -rf '{target}/{name}'")[0] != 0:
            failed.append(name)
    if not keep_existed:
        # Tidak ada file pengecualian: foldernya sekalian dihapus,
        # sama seperti perilaku sebelumnya.
        rish_cmd(f"rmdir {target} 2>/dev/null")
    for f in home_files:
        try:
            f.unlink()
        except OSError:
            pass
    rc_ls, out_ls = rish_cmd(f"ls -A {target} 2>/dev/null")
    remaining = [line.strip() for line in (out_ls or "").splitlines()
                 if line.strip() and line.strip() != keep_name] \
        if rc_ls == 0 else []
    keep_ok = (rish_cmd(f"test -f {keep_path}")[0] == 0
               if keep_existed else True)
    ok_done = (not remaining and not failed and keep_ok
               and not any(f.exists() for f in home_files))
    if ok_done:
        ok(T("delete_folder_done"))
    else:
        err(T("invalid"))
    pause()
    return ok_done



# --- Menu Pembaruan Perangkat Lunak/Firmware per brand ---
# Jalur khusus: package inti pembaruan memang ada di daftar NEVER
# supaya batch SAFE/CAUTION dan hapus permanen tidak menyentuhnya.
# Menu ini hanya boleh menonaktifkan/mengaktifkan daftar kurasi di
# bawah ini, tidak ada uninstall dan tidak ada hapus permanen.
OTA_BRANDS = [
    ("Samsung", ("samsung",),
     ("com.wssyncmldm", "com.sec.android.soagent", "com.ws.dm",
      "com.wsomacp")),
    ("Xiaomi / Redmi / POCO", ("xiaomi", "redmi", "poco", "blackshark"),
     ("com.android.updater", "com.miui.cotaservice")),
    ("OPPO / Realme / OnePlus", ("oppo", "realme", "oneplus"),
     ("com.oplus.ota", "com.oppo.ota", "com.oppo.otaui",
      "com.nearme.romupdate")),
    ("Vivo / iQOO", ("vivo", "iqoo"),
     ("com.bbk.updater",)),
    ("Honor", ("honor",),
     ("com.hihonor.ouc", "com.hihonor.systemappsupdater")),
    ("Huawei", ("huawei",),
     ("com.huawei.android.hwouc",)),
    ("Motorola", ("motorola",),
     ("com.motorola.ccc.ota", "com.motorola.android.fota")),
    ("Infinix / Tecno / itel", ("infinix", "tecno", "itel"),
     ("com.transsion.otaupdate",)),
    ("ASUS", ("asus",),
     ("com.asus.dm",)),
    ("Sony", ("sony",),
     ("com.sonymobile.updatecenter",)),
    ("LG", ("lg",),
     ("com.lge.updatecenter",)),
    ("Nokia / HMD", ("nokia", "hmd"),
     ("com.evenwell.OTAUpdate", "com.hmdglobal.app.fotaclient")),
    ("Nothing", ("nothing", "cmf"),
     ("com.nothing.OfflineOTAUpgradeApp",)),
    ("Nubia / ZTE", ("nubia", "redmagic", "zte"),
     ("cn.nubia.systemupdate", "com.nubia.otaupdate")),
    ("Lenovo", ("lenovo",),
     ("com.zui.ota",)),
    ("TCL", ("tcl",),
     ("com.tct.smart.cota",)),
]
OTA_PACKAGES = {pkg for _name, _brands, pkgs in OTA_BRANDS for pkg in pkgs}


def _ota_disable(pkg):
    """Nonaktifkan satu package pembaruan dari daftar kurasi OTA."""
    if pkg not in OTA_PACKAGES or not valid_package(pkg):
        return False
    rish_cmd(f"pm disable-user --user 0 {pkg}")
    disabled_now = disabled_packages_result()
    if disabled_now is None or pkg not in disabled_now:
        return False
    if not save_backup(pkg):
        warn(T("record_write_failed", pkg=pkg))
    log_event(f"OTA DISABLE {pkg}")
    return True


def _ota_brand_menu(brand_name, packages):
    while True:
        installed = installed_packages_result()
        disabled = disabled_packages_result()
        if installed is None or disabled is None:
            err(T("shizuku_not_running"))
            pause()
            return
        present = [pkg for pkg in packages if pkg in installed]
        header(T("ota_menu"), parent=T("tools"))
        section(brand_name, C.YELLOW)
        warn(T("ota_warn"))
        if not present:
            dim("    " + T("ota_none"))
            pause()
            return
        for i, pkg in enumerate(present, 1):
            state = T("ota_off") if pkg in disabled else T("ota_on")
            choice_row(i, app_label(pkg, online=False),
                       f"({state})", note_below=False)
            dim(f"       {pkg}")
        choice_row(0, T("back"), color=C.RED)
        answer = prompt(
            f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('ota_action')}{C.RESET} "
        ).strip().lower()
        if answer in ("0", "q", ""):
            return
        if answer == "a":
            targets = [pkg for pkg in present if pkg not in disabled]
            if not targets:
                continue
            confirm = prompt(
                f"{C.RED}{T('ota_confirm', n=len(targets))}{C.RESET} "
            ).strip().lower()
            if confirm != "y":
                warn(T("cancelled"))
                continue
            for pkg in targets:
                if _ota_disable(pkg):
                    ok(T("ota_done_disabled", pkg=pkg))
                else:
                    err(T("ota_failed", pkg=pkg))
            pause()
            continue
        if answer == "e":
            for pkg in [p for p in present if p in disabled]:
                if enable_pkg(pkg):
                    log_event(f"OTA ENABLE {pkg}")
                    ok(T("ota_done_enabled", pkg=pkg))
                else:
                    err(T("ota_failed", pkg=pkg))
            pause()
            continue
        if answer.isdigit() and 1 <= int(answer) <= len(present):
            pkg = present[int(answer) - 1]
            if pkg in disabled:
                if enable_pkg(pkg):
                    log_event(f"OTA ENABLE {pkg}")
                    ok(T("ota_done_enabled", pkg=pkg))
                else:
                    err(T("ota_failed", pkg=pkg))
            else:
                confirm = prompt(
                    f"{C.RED}{T('ota_confirm', n=1)}{C.RESET} "
                ).strip().lower()
                if confirm != "y":
                    warn(T("cancelled"))
                    continue
                if _ota_disable(pkg):
                    ok(T("ota_done_disabled", pkg=pkg))
                else:
                    err(T("ota_failed", pkg=pkg))
            pause()
            continue
        warn(T("invalid"))
        pause()


def ota_update_menu():
    detected = detect_device()[2]
    while True:
        header(T("ota_menu"), parent=T("tools"))
        section(T("ota_menu"), C.YELLOW)
        warn(T("ota_warn"))
        dim("    " + T("ota_pick_brand"))
        for i, (name, brands, _pkgs) in enumerate(OTA_BRANDS, 1):
            note = f"({T('ota_detected')})" if detected in brands else ""
            choice_row(i, name, note)
        choice_row(0, T("back"), color=C.RED)
        answer = prompt(
            f"{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} "
        ).strip().lower()
        if answer in ("0", "q", ""):
            return
        if answer.isdigit() and 1 <= int(answer) <= len(OTA_BRANDS):
            name, _brands, packages = OTA_BRANDS[int(answer) - 1]
            _ota_brand_menu(name, packages)
            continue
        warn(T("invalid"))
        pause()


def tools_menu():
    while True:
        def render():
            header("Tools & profile")
            section("Tools & profile", C.CYAN)
            choice_row(1, T("tools_ota"))
            choice_row(2, T("export_profile"))
            choice_row(3, T("import_profile"))
            choice_row(4, T("view_log"))
            choice_row(5, T("export_report"))
            choice_row(6, T("health"))
            choice_row(7, T("keep_list"))
            choice_row(8, T("undo_session"))
            choice_row(9, T("verify_backup"))
            choice_row(10, T("export_unknown"))
            choice_row(11, T("permission_audit"))
            choice_row(12, T("theme"))
            choice_row(13, T("run_wizard"))
            choice_row(14, T("language"), f"({LANG})")
            choice_row(15, T("large_text"),
                       f"({T('on') if LARGE_TEXT else T('off')})")
            choice_row(16, T("result_card"))
            choice_row(17, T("animations"),
                       f"({T('on') if ANIM_PREF else T('off')})")
            choice_row(18, T("appearance"),
                       f"({T('mascot_' + MASCOT_STYLE)})")
            choice_row(19, "Changelog", "(ID / EN)")
            choice_row(20, T("delete_folder"))
            choice_row(21, T("ota_menu") + f" ({T('ota_menu_hint')})")
            choice_row(0, T("back"), color=C.RED)
        render()
        choice = menu_prompt(f"\n{C.CYAN}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ", render).strip()
        if choice == "14":
            language_menu()
            continue
        if choice == "15":
            large_text_menu()
            continue
        if choice == "17":
            animations_menu()
            continue
        if choice == "18":
            appearance_menu()
            continue
        if choice == "19":
            changelog_menu()
            continue
        if choice == "20":
            delete_debloater_folder()
            continue
        if choice == "21":
            if check_rish():
                ota_update_menu()
            else:
                pause()
            continue
        if choice.lower() in ("0", "q", ""):
            break
        if choice == "12":
            theme_menu()
            continue
        if choice == "13":
            setup_wizard()
            continue
        if choice == "16":
            show_result_card(pause_after=True)
            continue
        if choice not in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"):
            warn(T("invalid"))
            pause()
            continue
        if not check_rish():
            pause()
            continue
        if choice == "1":
            check_reenabled()
        elif choice == "2":
            export_profile()
        elif choice == "3":
            import_profile()
        elif choice == "4":
            section("Log", C.BLUE)
            try:
                for line in LOG_FILE.read_text(errors="replace").splitlines()[-40:]:
                    list_row(f"  {C.GRAY}{line}{C.RESET}")
            except Exception:
                dim(T("no_log"))
            pause()
        elif choice == "5":
            export_report()
        elif choice == "6":
            health_check()
            pause()
        elif choice == "7":
            keep_list_menu()
        elif choice == "8":
            undo_last_session()
        elif choice == "9":
            verify_backup()
        elif choice == "10":
            export_unknown_system_apps()
        elif choice == "11":
            permission_audit()


def list_disabled():
    header("List disabled")
    section("Disabled packages", C.BLUE)
    if not check_rish():
        pause()
        return False
    disabled_result = disabled_packages_result()
    if disabled_result is None:
        err(T("query_failed"))
        pause()
        return False
    lines = sorted(disabled_result)
    if not lines:
        dim(T("no_disabled"))
    for p in lines:
        list_row(f"  {C.DIM}{C.GRAY}-{C.RESET} {p}")
    list_row(f"\n{C.CYAN}{T('total_disabled', n=len(lines))}{C.RESET}")
    if uninstalled_record():
        warn(T("restore_uninstalled_note", n=len(uninstalled_record())))
    pause()
    return True


def _render_menu_groups(groups, state_hint, focus=False):
    if UI_DENSITY == "comfy" and not LARGE_TEXT:
        print()
    for label, icon, color, items in groups:
        group_row(label, icon, color)
        for key, item_label, note in items:
            menu_row(key, "*", item_label, note, color)
    if UI_DENSITY != "comfy" and not LARGE_TEXT:
        print()
    status_parts = []
    if state_hint:
        status_parts.append(_pill(state_hint, C.YELLOW))
    if LAST_MENU:
        status_parts.append(_pill(f"* {T('last_opened')}: {LAST_MENU}",
                                  C.YELLOW))
    status = ""
    for part in status_parts:
        if status and _visible(status) + 1 + _visible(part) > WIDTH:
            status += "\n " + part
        else:
            status = status + " " + part if status else " " + part
    sticky_footer(status, T("menu_hint"))


def render_main_menu():
    global _dashboard_seen
    banner()
    _dashboard_seen = True
    rish_ok = shutil.which("rish") is not None
    backend = detect_backend()
    dash_label = "Mode" if backend == "root" else "Shizuku"
    shizuku_state = ("active" if backend else
                     shizuku_live_status() if rish_ok else "not set up")
    if backend == "root":
        state = _pill("Devices Root", C.GREEN, filled=True)
        state_plain = "[Devices] Root"
        state_color = C.GREEN
        state_hint = ""
        expression = "happy"
    elif shizuku_state == "active":
        state = _pill(f"OK {T('active')} "
                      f"{shizuku_uid_label(_shizuku_uid)}",
                      C.GREEN, filled=True)
        state_plain = f"[OK] {T('active')} ({shizuku_uid_label(_shizuku_uid)})"
        state_color = C.GREEN
        state_hint = ""
        expression = "happy"
    elif rish_ok:
        state = _pill(f"OFF {T('not_running')}", C.YELLOW, filled=True)
        state_plain = f"[OFF] {T('not_running')}"
        state_color = C.YELLOW
        state_hint = T("start_shizuku")
        expression = "sleepy"
    else:
        state = _pill(f"-- {T('not_set_up')}", C.YELLOW, filled=True)
        state_plain = f"[--] {T('not_set_up')}"
        state_color = C.YELLOW
        state_hint = T("run_menu1")
        expression = "sleepy"
    groups = [
        (T("debloat"), "[+]", C.CYAN, [
            ("2", T("scan"), T("scan_hint")),
            ("3", T("disable_safe"), T("recommended")),
            ("4", T("disable_caution"), T("features_stop")),
            ("6", T("by_category"), T("category_hint")),
            ("7", T("search"), T("one_by_one")),
            ("P", T("presets"), T("presets_hint")),
        ] + ([("X", T("perm_menu"), T("perm_menu_hint"))]
             if backend == "root" else [])),
        (T("manage"), "[*]", C.BLUE, [
            ("5", T("restore"), T("all_selected")),
            ("8", T("tools"), T("tools_hint")),
            ("9", T("list_disabled"), T("view_current")),
        ]),
        (T("system"), "[#]", C.PURPLE, [
            ("1", T("setup_shizuku"), T("install_rish")),
            ("R", T("reboot"), T("when_ready")),
            ("0", T("exit"), ""),
        ]),
    ]
    if FOCUS_MODE:
        if shizuku_state == "active":
            shizuku_word = T("active")
        elif rish_ok:
            shizuku_word = T("not_running")
        else:
            shizuku_word = T("not_set_up")
        stats = device_stats(allow_rish=shizuku_state == "active")
        battery_text = stats.get("battery") or T("unknown_value")
        storage_text = ((stats.get("free") + " " + T("free").lower())
                        if stats.get("free") else T("unknown_value"))
        pills = [_pill(device_label(), C.WHITE, compact=True),
                 _pill(f"{dash_label} {shizuku_word}", state_color,
                       filled=True, compact=True),
                 _pill(f"{backup_count()} {T('disabled').lower()}",
                       C.BLUE, compact=True),
                 _pill(f"{T('keep_list')} {keep_count()}",
                       C.BLUE, compact=True),
                 _pill(f"{T('battery')} {battery_text}",
                       C.GREEN, compact=True),
                 _pill(f"{T('storage')} {storage_text}",
                       C.CYAN, compact=True),
                 _pill(f"{T('lists')} {len(SAFE)} {T('safe')} "
                       f"{len(CAUTION)} {T('dash_caution')} "
                       f"{len(NEVER)} {T('blocked')}",
                       C.PURPLE, compact=True),
                 _pill(f"{T('focus_mode')} {T('on')}", C.PURPLE,
                       filled=True, compact=True)]
        line = " "
        for pill in pills:
            if _visible(pill) + 1 > WIDTH:
                if _visible(line) > 1:
                    print(line)
                    line = " "
                for wrapped in _wrap_ansi(" " + pill, WIDTH, " "):
                    print(wrapped)
            elif _visible(line) > 1 and _visible(line) + 1 \
                    + _visible(pill) > WIDTH:
                print(line)
                line = " " + pill
            elif _visible(line) > 1:
                line += " " + pill
            else:
                line += pill
        if _visible(line) > 1:
            print(line)
        _render_menu_groups(groups, state_hint, focus=True)
        return
    inner = WIDTH - 4 if FRAME_STYLE != "none" else WIDTH
    stats = device_stats(allow_rish=shizuku_state == "active")
    labels = [T("device"), dash_label, T("disabled"), T("keep_list"),
              T("battery"), T("storage"), T("lists")]
    col = max(_visible(label) for label in labels) + 1

    def field(label, value, plain=None, color=None):
        color = color or C.WHITE
        plain = ANSI_RE.sub("", str(value)) if plain is None else plain
        if col + _visible(value) <= inner:
            return [f"{C.GRAY}{_pad(label, col)}{C.RESET}{value}"]
        wrapped = _wrap_text(plain, max(8, inner - col))
        lines = [f"{C.GRAY}{_pad(label, col)}{C.RESET}"
                 f"{color}{wrapped[0]}{C.RESET}"]
        for extra in wrapped[1:]:
            lines.append(" " * col + f"{color}{extra}{C.RESET}")
        return lines

    rows = []
    if MASCOT_STYLE != "off":
        speech_key = ("mascot_happy_line" if expression == "happy"
                      else "mascot_sleepy_line")
        rows += mascot_rows(
            expression,
            [(time_greeting(), C.WHITE + C.BOLD),
             (T(speech_key), C.GRAY)],
            inner)
    else:
        rows += [f"{C.WHITE}{C.BOLD}{line}{C.RESET}"
                 for line in _wrap_text(time_greeting(), inner)]
    device_text = device_label()
    if " | " in device_text and col + _visible(device_text) > inner:
        head, tail = device_text.split(" | ", 1)
        if col + _visible(head) <= inner and \
                col + _visible(tail) <= inner:
            rows.append(f"{C.GRAY}{_pad(T('device'), col)}{C.RESET}"
                        f"{C.WHITE}{C.BOLD}{head}{C.RESET}")
            rows.append(" " * col
                        + f"{C.WHITE}{C.BOLD}{tail}{C.RESET}")
        else:
            rows += field(T("device"),
                          f"{C.WHITE}{C.BOLD}{device_text}{C.RESET}",
                          device_text, C.WHITE + C.BOLD)
    else:
        rows += field(T("device"),
                      f"{C.WHITE}{C.BOLD}{device_text}{C.RESET}",
                      device_text, C.WHITE + C.BOLD)
    if col + _visible(state) <= inner:
        rows.append(f"{C.GRAY}{_pad(dash_label, col)}{C.RESET}{state}")
    else:
        plain_state = state_plain.replace("[", "").replace("]", "")
        plain_state = plain_state.replace("(", "").replace(")", "")
        rows += field(dash_label,
                      f"{state_color}{C.BOLD}{plain_state}{C.RESET}",
                      plain_state, state_color + C.BOLD)
    disabled_text = f"{backup_count()} {T('packages')}"
    keep_text = f"{keep_count()} {T('keep_list').lower()}"
    combined_plain = f"{disabled_text}  {keep_text}"
    if not LARGE_TEXT and col + _visible(combined_plain) <= inner:
        rows.append(
            f"{C.GRAY}{_pad(T('disabled'), col)}{C.RESET}"
            f"{_pill(disabled_text, C.CYAN, compact=True)} "
            f"{_pill(keep_text, C.BLUE, compact=True)}"
            if col + _visible(disabled_text) + _visible(keep_text)
            + 7 <= inner else
            f"{C.GRAY}{_pad(T('disabled'), col)}{C.RESET}"
            f"{C.CYAN}{C.BOLD}{disabled_text}{C.RESET}  "
            f"{C.BLUE}{C.BOLD}{keep_text}{C.RESET}")
    else:
        rows += field(T("disabled"),
                      _pill(disabled_text, C.CYAN, compact=True),
                      disabled_text, C.CYAN)
        rows += field(T("keep_list"),
                      f"{C.WHITE}{C.BOLD}{keep_count()}{C.RESET}",
                      str(keep_count()))
    batt = stats.get("battery")
    m = re.match(r"(\d+)", str(batt)) if batt else None
    free_text = stats.get("free")
    free_label = (f"{free_text} {T('free').lower()}" if free_text
                  else T("unknown_value"))
    bar_w = max(2, min(10, inner - col - 3
                       - max(_visible(str(batt or T("unknown_value"))),
                             _visible(free_label))))
    if m:
        rows.append(f"{C.GRAY}{_pad(T('battery'), col)}{C.RESET}"
                    f"{meter(int(m.group(1)), bar_w)} "
                    f"{C.WHITE}{batt}{C.RESET}")
    else:
        rows += field(T("battery"),
                      _pill(T("unknown_value"), C.YELLOW, compact=True),
                      T("unknown_value"), C.YELLOW)
    if free_text and stats.get("free_pct") is not None:
        storage_val = (f"{meter(stats['free_pct'], bar_w)} "
                       f"{C.WHITE}{free_text} "
                       f"{T('free').lower()}{C.RESET}")
        if col + _visible(storage_val) <= inner:
            rows.append(f"{C.GRAY}{_pad(T('storage'), col)}{C.RESET}"
                        + storage_val)
        else:
            rows += field(T("storage"), storage_val,
                          f"{free_text} {T('free').lower()}")
    elif free_text:
        rows += field(T("storage"),
                      f"{C.WHITE}{C.BOLD}{free_text}{C.RESET} "
                      f"{C.GRAY}{T('free').lower()}{C.RESET}",
                      free_label)
    else:
        rows += field(T("storage"),
                      _pill(T("unknown_value"), C.YELLOW, compact=True),
                      T("unknown_value"), C.YELLOW)
    list_segs = [(C.GREEN, f"{len(SAFE)} {T('safe')}"),
                 (C.YELLOW, f"{len(CAUTION)} {T('dash_caution')}"),
                 (C.RED, f"{len(NEVER)} {T('blocked')}")]
    seg_texts = [f"{color}{C.BOLD}{text}{C.RESET}"
                 for color, text in list_segs]
    sep = "  "
    one_line = sep.join(seg_texts)
    if col + _visible(one_line) <= inner:
        rows.append(f"{C.GRAY}{_pad(T('lists'), col)}{C.RESET}"
                    + one_line)
    else:
        cur = ""
        first = True
        for seg in seg_texts:
            cand = seg if not cur else cur + sep + seg
            if cur and col + _visible(cand) > inner:
                rows.append(
                    (f"{C.GRAY}{_pad(T('lists'), col)}{C.RESET}"
                     if first else " " * col) + cur)
                first = False
                cur = seg
            else:
                cur = cand
        if cur:
            rows.append(
                (f"{C.GRAY}{_pad(T('lists'), col)}{C.RESET}"
                 if first else " " * col) + cur)
    frame_top(T("dashboard"))
    for row in rows:
        frame_row(row)
    frame_bottom()
    _render_menu_groups(groups, state_hint)


def main():
    global LAST_MENU
    install_resize_handler()
    maybe_first_run_wizard()
    while True:
        render_main_menu()
        previous = set_redraw(render_main_menu)
        try:
            menu = prompt(f"{C.CYAN}{C.BOLD}>>{C.RESET} {C.BOLD}{T('select_option')}{C.RESET} ").strip()
        finally:
            set_redraw(previous)
        if menu.lower() in ("1", "2", "3", "4", "5", "6", "7", "8",
                            "9", "p", "r", "x"):
            LAST_MENU = menu.upper() if menu.lower() in ("p", "r", "x") else menu
            write_ui_config(last_menu=LAST_MENU)
        if menu == "1":
            setup_shizuku()
        elif menu == "2":
            scan()
        elif menu == "3":
            disable_safe()
        elif menu == "4":
            disable_caution()
        elif menu == "5":
            restore_menu()
        elif menu == "6":
            category_menu()
        elif menu == "7":
            search_package()
        elif menu == "8":
            tools_menu()
        elif menu == "9":
            list_disabled()
        elif menu.lower() == "p":
            preset_menu()
        elif menu.lower() == "x":
            permanent_menu()
        elif menu.lower() == "r":
            reboot_menu()
        elif menu.lower() in ("0", "q"):
            shimmer_line(T("exit") + ".", frames=6, delay=0.03,
                         center=False)
            break
        else:
            shake_line(T("invalid"))
            if not anim_enabled():
                time.sleep(0.6)


def cli(argv):
    global CLI_MODE, YES_MODE, CLEAR_DATA_MODE, ANIM_PREF, _ANIM_EXPLICIT, BACKEND_MODE, _backend_cache
    CLI_MODE = True
    install_resize_handler()
    args = []
    i = 0
    pref_changed = False
    pending_lang = None
    pending_large = False
    while i < len(argv):
        a = argv[i]
        if a in ("--root", "--shizuku", "--auto"):
            BACKEND_MODE = a[2:]
            _backend_cache = None
        elif a in ("--yes", "--clear-data", "--no-color"):
            pass
        elif a == "--no-anim":
            ANIM_PREF = False
            _ANIM_EXPLICIT = True
        elif a == "--anim":
            ANIM_PREF = True
            _ANIM_EXPLICIT = True
        elif a == "--large-text":
            pending_large = True
            pref_changed = True
        elif a == "--lang":
            if i + 1 >= len(argv) or argv[i + 1].lower() not in (
                    "en", "id", "ko", "ja", "zh"):
                err(T("usage_lang"))
                return 2
            pending_lang = argv[i + 1].lower()
            pref_changed = True
            i += 1
        elif a.startswith("--lang="):
            code = a.split("=", 1)[1].lower()
            if code not in ("en", "id", "ko", "ja", "zh"):
                err(T("usage_lang"))
                return 2
            pending_lang = code
            pref_changed = True
        else:
            args.append(a)
        i += 1
    YES_MODE = "--yes" in argv
    CLEAR_DATA_MODE = "--clear-data" in argv
    expanded = []
    for a in args:
        if a.startswith(("--preset=", "--search=", "--theme=")):
            k, _, v = a.partition("=")
            expanded.extend([k, v])
        else:
            expanded.append(a)
    args = expanded
    if not args and not pref_changed:
        if set(argv) <= {"--no-color", "--no-anim", "--anim",
                             "--root", "--shizuku", "--auto"}:
            CLI_MODE = False
            apply_ui_prefs()
            main()
            return 0
        if set(argv) <= {"--yes", "--clear-data", "--no-color",
                         "--no-anim", "--anim"} and argv:
            err(T("usage_modifier"))
            return 2
    if not args and pref_changed:
        saved = apply_ui_prefs(
            lang=pending_lang, large=True if pending_large else None,
            persist=True)
        if not saved:
            warn(T("config_write_failed"))
            return 1
        if pending_lang:
            ok(T("lang_set"))
        if pending_large:
            ok(T("large_set", state=T("on") if LARGE_TEXT else T("off")))
        return 0
    if args and args[0] in ("-h", "--help") and pref_changed:
        if not apply_ui_prefs(
                lang=pending_lang,
                large=True if pending_large else None, persist=True):
            warn(T("config_write_failed"))
    if not args or args[0] in ("-h", "--help"):
        if len(args) > 1:
            err(T("unknown_option", opt=args[1]))
            return 2
        indent = "                  " if WIDTH >= 44 else "  "
        def _help(line):
            for chunk in _wrap_ansi(_ensure_color(line), WIDTH, indent):
                print(chunk)
        _help(T("help_by", version=VERSION))
        _help(T("help_usage", version=VERSION))
        _help(T("help_none"))
        _help(T("help_root"))
        _help(T("help_shizuku"))
        _help(T("help_auto"))
        _help(T("help_scan"))
        _help(T("help_dry_run"))
        _help(T("help_safe"))
        _help(T("help_caution"))
        _help(T("help_restore"))
        _help(T("help_search"))
        _help(T("help_health"))
        _help(T("help_undo"))
        _help(T("help_verify"))
        _help(T("help_preset"))
        _help(T("help_export_unknown"))
        _help(T("help_audit"))
        _help(T("help_reboot"))
        _help(T("help_theme") + "|".join(THEMES))
        _help(T("help_lang"))
        _help(T("help_large"))
        _help(T("help_card"))
        _help(T("help_no_color"))
        _help(T("help_no_anim"))
        _help(T("help_anim"))
        _help(T("help_yes"))
        _help(T("help_clear"))
        return 0
    cmd = args[0]
    no_arg = ("--scan", "--dry-run", "--safe", "--caution", "--restore",
              "--health", "--undo-last", "--verify-backup",
              "--export-unknown", "--audit-permissions", "--result-card",
              "--reboot")
    one_arg = ("--search", "--preset", "--theme")
    if cmd in no_arg and len(args) > 1:
        err(T("unknown_option", opt=args[1]))
        return 2
    if cmd in one_arg and len(args) != 2:
        err(T("usage_value", cmd=cmd))
        return 2
    if cmd in one_arg and not args[1].strip():
        err(T("usage_value", cmd=cmd))
        return 2
    if cmd == "--preset" and args[1].lower() not in (
            "light", "balanced", "aggressive", "privacy", "gaming"):
        err(T("unknown_preset", name=args[1]))
        return 2
    if cmd == "--theme" and args[1].lower() not in THEMES:
        err(T("unknown_theme", name=args[1]))
        return 2
    if cmd not in no_arg and cmd not in one_arg:
        err(T("unknown_option", opt=cmd))
        return 2
    if pref_changed and not apply_ui_prefs(
            lang=pending_lang, large=True if pending_large else None,
            persist=True):
        warn(T("config_write_failed"))
    if cmd == "--scan":
        if not check_rish():
            return 1
        return 0 if scan() else 1
    elif cmd == "--dry-run":
        if not check_rish():
            return 1
        return 0 if disable_safe(dry_run=True) else 1
    elif cmd == "--safe":
        if not check_rish():
            return 1
        return 0 if disable_safe() else 1
    elif cmd == "--caution":
        if not check_rish():
            return 1
        return 0 if disable_caution() else 1
    elif cmd == "--restore":
        if not check_rish():
            return 1
        return 0 if restore_menu() else 1
    elif cmd == "--search":
        if not check_rish():
            return 1
        return 0 if search_package(args[1].lower()) else 1
    elif cmd == "--undo-last":
        banner()
        if not check_rish():
            return 1
        return 0 if undo_last_session() else 1
    elif cmd == "--verify-backup":
        banner()
        if not check_rish():
            return 1
        return 0 if verify_backup() else 1
    elif cmd == "--preset":
        return 0 if preset_menu(args[1].lower()) else 1
    elif cmd == "--export-unknown":
        if not check_rish():
            return 1
        return 0 if export_unknown_system_apps() else 1
    elif cmd == "--audit-permissions":
        if not check_rish():
            return 1
        return 0 if permission_audit() else 1
    elif cmd == "--result-card":
        return 0 if show_result_card() else 1
    elif cmd == "--theme":
        return 0 if theme_menu(args[1].lower()) else 1
    elif cmd == "--reboot":
        return 0 if reboot_device(ask=False) else 1
    elif cmd == "--health":
        banner()
        if not check_rish():
            return 1
        return 0 if health_check() else 1
    else:
        err(T("unknown_option", opt=cmd))
        return 2
    return 0


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            sys.exit(cli(sys.argv[1:]))
        else:
            main()
    except KeyboardInterrupt:
        print(f"\n{C.GRAY}{T('cancelled')}{C.RESET}")
        sys.exit(1 if len(sys.argv) > 1 else 0)
    except EOFError:
        print(f"\n{C.GRAY}{T('input_closed')}{C.RESET}")
        sys.exit(1 if len(sys.argv) > 1 else 0)
