#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Win11 Terminal - a Windows 11 style terminal (like "Windows Terminal") for Windows 10, in Python.

What you get
  * The REAL cmd.exe (and PowerShell, Git Bash, WSL, Python ...) running through the Windows
    pseudo console API "ConPTY" - the same API Windows Terminal uses. Everything works like the
    normal Command Prompt: Tab completion, Up/Down history, F7, colours, cls, pause, python and
    node REPLs, ssh, pip progress bars ...
  * Windows 11 look: tabs in the title bar, rounded corners, thin scrollbar, Cascadia Mono font.
  * Hacker themes: Hacker Green (default), Matrix, Amber CRT, Cyber Blue and Red Team - black
    screen, glowing text, tinted window frame, blinking block cursor and a Kali-style cmd prompt
    ┌──(you@pc)-[folder]. The classic Windows Terminal colour schemes are there too.
  * Only needs Python 3.8+ (tkinter + ctypes from the standard library). Nothing to pip install.

Run
  pythonw win11_terminal.pyw                 (or just double-click the file)
  python  win11_terminal.pyw -d C:\Projects -p "Windows PowerShell"

Keyboard shortcuts (the same as Windows Terminal)
  Ctrl+Shift+T  new tab            Ctrl+Shift+W  close tab          Ctrl+Shift+D  duplicate tab
  Ctrl+Shift+1..9  new tab with profile 1..9       Ctrl+Alt+1..9  go to tab 1..9
  Ctrl+Tab / Ctrl+Shift+Tab  next / previous tab
  Ctrl+C  copy (when text is selected - otherwise it stops the running command)
  Ctrl+V / Shift+Insert  paste     Right click: copy the selection, or paste
  Ctrl+Shift+F  find               Ctrl+,  settings                 Ctrl+Shift+N  new window
  Ctrl+= / Ctrl+- / Ctrl+0 / Ctrl+wheel  font size       Ctrl+Shift+wheel  window opacity
  F11 / Alt+Enter  full screen     Shift+PgUp / Shift+PgDn  scroll

Settings live in %APPDATA%\Win11Terminal\settings.json (errors are logged to terminal.log there).
"""

import argparse
import base64
import codecs
import ctypes
import functools
import json
import math
import os
import queue
import re
import shlex
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
import zlib
from ctypes import (POINTER, Structure, byref, c_int, c_int16, c_int32, c_size_t,
                    c_uint16, c_uint32, c_void_p, c_wchar_p, sizeof)

import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox

APP_NAME = "Terminal"
APP_ID = "Win11Terminal"
VERSION = "1.0"
IS_WIN = sys.platform == "win32"


# ============================================================================ config + log
def _config_dir():
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, APP_ID)
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return os.path.dirname(os.path.abspath(__file__))


CONFIG_DIR = _config_dir()
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")
LOG_PATH = os.path.join(CONFIG_DIR, "terminal.log")


def log(msg):
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 1000000:
            os.replace(LOG_PATH, LOG_PATH + ".old")
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S  ") + str(msg).rstrip() + "\n")
    except OSError:
        pass


# ============================================================================ colours
def _scheme(bg, fg, cursor, colors):
    return {"background": bg, "foreground": fg, "cursorColor": cursor, "colors": colors.split()}


_CAMPBELL = ("#0C0C0C #C50F1F #13A10E #C19C00 #0037DA #881798 #3A96DD #CCCCCC "
             "#767676 #E74856 #16C60C #F9F1A5 #3B78FF #B4009E #61D6D6 #F2F2F2")


def _chrome(accent, mid, dim, line, line2, row, hover, card, bg):
    """Window colours (tabs, menus, settings) tinted with one accent colour - hacker style."""
    return {"tabrow": row, "tab_hover": hover, "text": accent, "text2": mid, "dim": dim,
            "border": line, "sep": line, "btn_hover": hover, "btn_press": card,
            "fly_bg": bg, "fly_border": line2, "fly_hover": hover, "fly_sub": mid,
            "accent": accent, "win_bg": bg, "card": card, "card_border": line,
            "ctl": row, "ctl_hover": hover, "ctl_border": line2, "entry_bg": bg,
            "sb": dim, "sb_hover": accent, "icon": (row, bg, accent, line2)}


def _hacker(bg, fg, selection, colors, chrome):
    s = _scheme(bg, fg, fg, colors)
    s["selectionBackground"] = selection
    s["chrome"] = chrome
    return s


SCHEMES = {
    # ---- hacker themes: black screen, glowing text, matching window frame
    "Hacker Green": _hacker(
        "#000000", "#00FF41", "#0B4F1E",
        "#000000 #7FFF00 #00C832 #C6FF00 #00A84F #2EE88A #00FFAA #8BFFAD "
        "#1A8C3A #B6FF4D #00FF41 #E0FF7A #22D46B #5CFFA8 #6BFFD0 #D2FFDF",
        _chrome("#00FF41", "#19C24A", "#149A3B", "#0F3D1E", "#1B6B34", "#06140A", "#124620", "#04110A",
                "#000000")),
    "Matrix": _hacker(
        "#0D0208", "#00FF41", "#0F4A21",
        "#0D0208 #FF3355 #00FF41 #E8FF3B #2E9BFF #C04DFF #00F0FF #B8FFC8 "
        "#3A6B45 #FF6B81 #6BFF8E #F3FF8A #6BBAFF #D68CFF #6BF7FF #E6FFE9",
        _chrome("#00FF41", "#22C653", "#17A042", "#133D22", "#1E6B38", "#0A120C", "#164628", "#08140D",
                "#0D0208")),
    "Amber CRT": _hacker(
        "#0A0600", "#FFB000", "#4D3300",
        "#0A0600 #FF5E00 #D99A00 #FFCC33 #B37400 #FF8C1A #FFD166 #FFC94D "
        "#7A5500 #FF7A1A #FFB000 #FFE08A #E09A1A #FFA94D #FFE6A3 #FFF2CC",
        _chrome("#FFB000", "#D99A1A", "#B07E12", "#3D2A00", "#6B4A00", "#120B00", "#523800", "#100B02",
                "#0A0600")),
    "Cyber Blue": _hacker(
        "#000814", "#00E5FF", "#003B5C",
        "#000814 #FF3D6E #00FFA3 #F7FF5E #0096FF #B967FF #00E5FF #B3F3FF "
        "#29506B #FF6E91 #5CFFC6 #FAFF9E #4DB8FF #D3A1FF #7AF2FF #E6FCFF",
        _chrome("#00E5FF", "#1FB8CC", "#17909F", "#00384D", "#005F7A", "#00101F", "#00425F", "#00121F",
                "#000814")),
    "Red Team": _hacker(
        "#0A0000", "#FF3B30", "#5C0A0A",
        "#0A0000 #FF1A1A #E04A3F #FF8A65 #B32424 #FF5C8A #FF9E8F #FFB3AD "
        "#7A2020 #FF5252 #FF7A6E #FFB199 #E05050 #FF8AAE #FFC2B8 #FFE0DD",
        _chrome("#FF3B30", "#E0473D", "#B8453D", "#4D0D0D", "#7A1A1A", "#140000", "#661616", "#140303",
                "#0A0000")),
    # ---- the classic Windows Terminal schemes
    "Campbell": _scheme("#0C0C0C", "#CCCCCC", "#FFFFFF", _CAMPBELL),
    "Campbell Powershell": _scheme("#012456", "#CCCCCC", "#FFFFFF", _CAMPBELL),
    "One Half Dark": _scheme(
        "#282C34", "#DCDFE4", "#FFFFFF",
        "#282C34 #E06C75 #98C379 #E5C07B #61AFEF #C678DD #56B6C2 #DCDFE4 "
        "#5A6374 #E06C75 #98C379 #E5C07B #61AFEF #C678DD #56B6C2 #DCDFE4"),
    "Dark+": _scheme(
        "#1E1E1E", "#CCCCCC", "#808080",
        "#000000 #CD3131 #0DBC79 #E5E510 #2472C8 #BC3FBC #11A8CD #E5E5E5 "
        "#666666 #F14C4C #23D18B #F5F543 #3B8EEA #D670D6 #29B8DB #E5E5E5"),
    "Solarized Dark": _scheme(
        "#002B36", "#839496", "#FFFFFF",
        "#002B36 #DC322F #859900 #B58900 #268BD2 #D33682 #2AA198 #EEE8D5 "
        "#073642 #CB4B16 #586E75 #657B83 #839496 #6C71C4 #93A1A1 #FDF6E3"),
    "Tango Dark": _scheme(
        "#000000", "#D3D7CF", "#FFFFFF",
        "#000000 #CC0000 #4E9A06 #C4A000 #3465A4 #75507B #06989A #D3D7CF "
        "#555753 #EF2929 #8AE234 #FCE94F #729FCF #AD7FA8 #34E2E2 #EEEEEC"),
    "Vintage": _scheme(
        "#000000", "#C0C0C0", "#FFFFFF",
        "#000000 #800000 #008000 #808000 #000080 #800080 #008080 #C0C0C0 "
        "#808080 #FF0000 #00FF00 #FFFF00 #0000FF #FF00FF #00FFFF #FFFFFF"),
}

_WT_COLOR_KEYS = ["black", "red", "green", "yellow", "blue", "purple", "cyan", "white",
                  "brightBlack", "brightRed", "brightGreen", "brightYellow", "brightBlue",
                  "brightPurple", "brightCyan", "brightWhite"]


def load_custom_schemes(items):
    """Extra schemes from settings.json, in the same format Windows Terminal uses."""
    for s in items or []:
        try:
            cols = [s[k] for k in _WT_COLOR_KEYS]
            SCHEMES[s["name"]] = {"background": s.get("background", cols[0]),
                                  "foreground": s.get("foreground", cols[7]),
                                  "cursorColor": s.get("cursorColor", "#FFFFFF"),
                                  "colors": cols}
        except (KeyError, TypeError) as e:
            log("bad colour scheme in settings.json: %r" % (e,))


# Colours of the window chrome (Windows 11 dark theme)
TH = {
    "tabrow": "#202020", "tab_hover": "#2D2D2D", "text": "#FFFFFF", "text2": "#C8C8C8",
    "dim": "#8A8A8A", "border": "#3C3C3C", "sep": "#404040",
    "btn_hover": "#2D2D2D", "btn_press": "#292929", "close_hover": "#C42B1C", "close_press": "#B3261A",
    "fly_bg": "#2C2C2C", "fly_border": "#484848", "fly_hover": "#383838", "fly_sub": "#A3A3A3",
    "accent": "#4CC2FF", "win_bg": "#202020", "card": "#2B2B2B", "card_border": "#1D1D1D",
    "ctl": "#373737", "ctl_hover": "#3E3E3E", "ctl_border": "#474747",
    "entry_bg": "#1E1E1E", "sb": "#6F6F6F", "sb_hover": "#A6A6A6",
}
BASE_TH = dict(TH)
_NO_CHROME = {}      # shared "no tint" marker, so theme changes can be detected by identity


def set_chrome(scheme):
    """Recolour the window chrome: Windows 11 grey, or the tint of a hacker theme."""
    TH.clear()
    TH.update(BASE_TH)
    TH.update(scheme.get("chrome") or {})
KEY = "#010203"  # colour made transparent on Windows -> rounded window corners


def hex2rgb(c):
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def blend(c1, c2, t):
    try:
        a, b = hex2rgb(c1), hex2rgb(c2)
    except ValueError:
        return c1
    return "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def palette256(scheme, i):
    i = max(0, min(255, int(i)))
    if i < 16:
        return scheme["colors"][i]
    if i < 232:
        i -= 16
        lv = (0, 95, 135, 175, 215, 255)
        return "#%02x%02x%02x" % (lv[i // 36], lv[(i // 6) % 6], lv[i % 6])
    v = 8 + (i - 232) * 10
    return "#%02x%02x%02x" % (v, v, v)


# ============================================================================ settings
DEFAULT_SETTINGS = {
    "defaultProfile": "Command Prompt",
    "colorScheme": "Hacker Green",
    "fontFace": "",
    "fontSize": 12,
    "cursorShape": "filledBox",
    "hackerPrompt": True,
    "themeVersion": 2,
    "opacity": 100,
    "useCustomTitleBar": True,
    "padding": 8,
    "historySize": 9001,
    "initialCols": 120,
    "initialRows": 30,
    "closeOnExit": "graceful",
    "bell": True,
    "profiles": [],
    "schemes": [],
}


class Settings:
    def __init__(self, path=SETTINGS_PATH):
        self.path = path
        self.readonly = False
        self.data = json.loads(json.dumps(DEFAULT_SETTINGS))
        try:
            with open(path, encoding="utf-8") as f:
                user = json.load(f)
            if isinstance(user, dict):
                self.data.update(user)
                if user.get("themeVersion", 1) < 2:
                    # version 2 = hacker look; switch over unless the user picked something else
                    if user.get("colorScheme", "Campbell") == "Campbell":
                        self.data["colorScheme"] = "Hacker Green"
                    if user.get("cursorShape", "bar") == "bar":
                        self.data["cursorShape"] = "filledBox"
                    self.data["themeVersion"] = 2
                    self.save()
        except FileNotFoundError:
            self.save()
        except (OSError, ValueError) as e:
            self.readonly = True  # never overwrite a file the user is editing
            log("settings.json could not be read (%s) - using defaults" % e)

    def __getitem__(self, key):
        return self.data.get(key, DEFAULT_SETTINGS.get(key))

    def __setitem__(self, key, value):
        self.data[key] = value

    def num(self, key, lo, hi):
        try:
            v = float(self[key])
        except (TypeError, ValueError):
            v = float(DEFAULT_SETTINGS[key])
        return max(lo, min(hi, v))

    def save(self):
        if self.readonly:
            return
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4)
            os.replace(tmp, self.path)
        except OSError as e:
            log("could not save settings: %s" % e)


# ============================================================================ profiles
def _q(path):
    return '"%s"' % path


def first_token(cmdline):
    cmdline = (cmdline or "").strip()
    if cmdline.startswith('"'):
        end = cmdline.find('"', 1)
        return cmdline[1:end] if end > 0 else cmdline[1:]
    return cmdline.split(" ", 1)[0]


def _wsl_distros():
    names = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Lxss") as key:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(key, sub) as sk:
                        name = str(winreg.QueryValueEx(sk, "DistributionName")[0])
                    if name and not name.startswith("docker-desktop"):
                        names.append(name)
                except OSError:
                    pass
    except (OSError, ImportError):
        pass
    return names


def detect_profiles(settings):
    profiles = []
    if IS_WIN:
        sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        cmd = os.path.join(sys32, "cmd.exe")
        profiles.append({"name": "Command Prompt", "icon": "cmd",
                         "commandline": _q(cmd) if os.path.exists(cmd) else "cmd.exe"})
        ps = os.path.join(sys32, "WindowsPowerShell", "v1.0", "powershell.exe")
        if os.path.exists(ps):
            profiles.append({"name": "Windows PowerShell", "commandline": _q(ps), "icon": "ps",
                             "classicScheme": "Campbell Powershell"})   # blue, only with Campbell
        pwsh = shutil.which("pwsh")
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
            cand = os.path.join(base, "PowerShell", "7", "pwsh.exe") if base else ""
            if not pwsh and cand and os.path.exists(cand):
                pwsh = cand
        if pwsh:
            profiles.append({"name": "PowerShell", "commandline": _q(pwsh), "icon": "pwsh"})
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                     os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
            bash = os.path.join(base, "Git", "bin", "bash.exe") if base else ""
            if bash and os.path.exists(bash):
                profiles.append({"name": "Git Bash", "commandline": _q(bash) + " --login -i",
                                 "icon": "git"})
                break
        wsl = os.path.join(sys32, "wsl.exe")
        if os.path.exists(wsl):
            for d in _wsl_distros():
                profiles.append({"name": d, "commandline": '%s -d "%s"' % (_q(wsl), d), "icon": "wsl"})
        py = os.path.join(os.path.dirname(sys.executable), "python.exe")
        if os.path.exists(py):
            profiles.append({"name": "Python", "commandline": _q(py), "icon": "py"})
    else:
        sh = os.environ.get("SHELL") or "/bin/bash"
        profiles.append({"name": os.path.basename(sh), "commandline": sh, "icon": "sh"})
        py = shutil.which("python3")
        if py:
            profiles.append({"name": "Python", "commandline": py, "icon": "py"})
    # extra / changed profiles from settings.json, e.g.
    #   {"name": "Node", "commandline": "node.exe", "colorScheme": "One Half Dark"}
    for p in settings["profiles"] or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        existing = next((q for q in profiles if q["name"] == p["name"]), None)
        if p.get("hidden"):
            if existing:
                profiles.remove(existing)
        elif existing:
            existing.update(p)
        elif p.get("commandline"):
            q = {"icon": "custom"}
            q.update(p)
            profiles.append(q)
    return profiles or [{"name": "Command Prompt", "commandline": "cmd.exe", "icon": "cmd"}]


# ============================================================================ Win32 API
GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_EX_APPWINDOW, WS_EX_TOOLWINDOW, WS_MINIMIZEBOX = 0x00040000, 0x00000080, 0x00020000
SW_MINIMIZE = 6
PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
STARTF_USESTDHANDLES = 0x00000100
CREATE_UNICODE_ENVIRONMENT = 0x00000400
CREATE_NO_WINDOW = 0x08000000
INFINITE = 0xFFFFFFFF


class COORD(Structure):
    _fields_ = [("X", c_int16), ("Y", c_int16)]


class STARTUPINFOW(Structure):
    _fields_ = [("cb", c_uint32), ("lpReserved", c_wchar_p), ("lpDesktop", c_wchar_p),
                ("lpTitle", c_wchar_p), ("dwX", c_uint32), ("dwY", c_uint32),
                ("dwXSize", c_uint32), ("dwYSize", c_uint32), ("dwXCountChars", c_uint32),
                ("dwYCountChars", c_uint32), ("dwFillAttribute", c_uint32), ("dwFlags", c_uint32),
                ("wShowWindow", c_uint16), ("cbReserved2", c_uint16), ("lpReserved2", c_void_p),
                ("hStdInput", c_void_p), ("hStdOutput", c_void_p), ("hStdError", c_void_p)]


class STARTUPINFOEXW(Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", c_void_p)]


class PROCESS_INFORMATION(Structure):
    _fields_ = [("hProcess", c_void_p), ("hThread", c_void_p),
                ("dwProcessId", c_uint32), ("dwThreadId", c_uint32)]


class RECT(Structure):
    _fields_ = [("left", c_int32), ("top", c_int32), ("right", c_int32), ("bottom", c_int32)]


class MONITORINFO(Structure):
    _fields_ = [("cbSize", c_uint32), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", c_uint32)]


class _Win32:
    """The few Win32 functions we need, with exact argument types (safe on 64-bit)."""

    def __init__(self):
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        u32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
        H = c_void_p

        def fn(dll, name, res, *args):
            f = getattr(dll, name)
            f.restype = res
            f.argtypes = list(args)
            return f

        self.CreatePipe = fn(k32, "CreatePipe", c_int32, POINTER(H), POINTER(H), c_void_p, c_uint32)
        self.CloseHandle = fn(k32, "CloseHandle", c_int32, H)
        self.ReadFile = fn(k32, "ReadFile", c_int32, H, c_void_p, c_uint32, POINTER(c_uint32), c_void_p)
        self.WriteFile = fn(k32, "WriteFile", c_int32, H, c_void_p, c_uint32, POINTER(c_uint32), c_void_p)
        self.InitializeProcThreadAttributeList = fn(
            k32, "InitializeProcThreadAttributeList", c_int32, c_void_p, c_uint32, c_uint32, POINTER(c_size_t))
        self.UpdateProcThreadAttribute = fn(
            k32, "UpdateProcThreadAttribute", c_int32, c_void_p, c_uint32, c_size_t, c_void_p, c_size_t,
            c_void_p, c_void_p)
        self.DeleteProcThreadAttributeList = fn(k32, "DeleteProcThreadAttributeList", None, c_void_p)
        self.CreateProcessW = fn(
            k32, "CreateProcessW", c_int32, c_wchar_p, c_void_p, c_void_p, c_void_p, c_int32, c_uint32,
            c_void_p, c_wchar_p, POINTER(STARTUPINFOEXW), POINTER(PROCESS_INFORMATION))
        self.WaitForSingleObject = fn(k32, "WaitForSingleObject", c_uint32, H, c_uint32)
        self.GetExitCodeProcess = fn(k32, "GetExitCodeProcess", c_int32, H, POINTER(c_uint32))
        self.TerminateProcess = fn(k32, "TerminateProcess", c_int32, H, c_uint32)
        self.GetOEMCP = fn(k32, "GetOEMCP", c_uint32)
        self.has_conpty = hasattr(k32, "CreatePseudoConsole")
        if self.has_conpty:
            self.CreatePseudoConsole = fn(k32, "CreatePseudoConsole", c_int32, COORD, H, H, c_uint32, POINTER(H))
            self.ResizePseudoConsole = fn(k32, "ResizePseudoConsole", c_int32, H, COORD)
            self.ClosePseudoConsole = fn(k32, "ClosePseudoConsole", None, H)
        self.GetParent = fn(u32, "GetParent", H, H)
        self.GetWindowLongW = fn(u32, "GetWindowLongW", c_int32, H, c_int)
        self.SetWindowLongW = fn(u32, "SetWindowLongW", c_int32, H, c_int, c_int32)
        self.ShowWindow = fn(u32, "ShowWindow", c_int32, H, c_int)
        self.MonitorFromWindow = fn(u32, "MonitorFromWindow", H, H, c_uint32)
        self.GetMonitorInfoW = fn(u32, "GetMonitorInfoW", c_int32, H, POINTER(MONITORINFO))
        try:
            dwm = ctypes.WinDLL("dwmapi")  # type: ignore[attr-defined]
            self.DwmSetWindowAttribute = fn(dwm, "DwmSetWindowAttribute", c_int32, H, c_uint32, c_void_p, c_uint32)
        except (OSError, AttributeError):
            self.DwmSetWindowAttribute = None


WIN = None
if IS_WIN:
    try:
        WIN = _Win32()
    except Exception as _e:  # pragma: no cover
        log("Win32 init failed: %r" % (_e,))


def dark_title_bar(win):
    """Dark native title bar on Windows 10 1809+ / 11 (settings window, classic frame).
    Call it while the window is still withdrawn: Windows 10 only reads the setting when it
    next paints the frame, so a window that is already showing would keep a white title bar."""
    if WIN is None or WIN.DwmSetWindowAttribute is None:
        return
    try:
        win.update_idletasks()      # makes Tk create the (hidden) frame window we need
        hwnd = WIN.GetParent(win.winfo_id()) or win.winfo_id()
        on = c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new / old builds)
            if WIN.DwmSetWindowAttribute(hwnd, attr, byref(on), sizeof(on)) == 0:
                break
    except Exception as e:
        log("dark title bar: %r" % (e,))


# ============================================================================ shell backends
class ConPtyBackend:
    """A real Windows console session (ConPTY, Windows 10 1809+)."""
    encoding = "utf-8"
    local_echo = False

    def __init__(self, commandline, cols, rows, cwd=None, env=None):
        w = WIN
        assert w is not None
        self._lock = threading.Lock()
        self._done = threading.Event()
        self.exit_code = None
        self.hpc = None
        self.hin = self.hout = self.hproc = None
        in_r, in_w, out_r, out_w = c_void_p(), c_void_p(), c_void_p(), c_void_p()
        if not w.CreatePipe(byref(in_r), byref(in_w), None, 0):
            raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]
        if not w.CreatePipe(byref(out_r), byref(out_w), None, 0):
            err = ctypes.get_last_error()  # type: ignore[attr-defined]
            w.CloseHandle(in_r)
            w.CloseHandle(in_w)
            raise ctypes.WinError(err)  # type: ignore[attr-defined]
        hpc = c_void_p()
        hr = w.CreatePseudoConsole(COORD(cols, rows), in_r, out_w, 0, byref(hpc))
        if hr != 0:
            for h in (in_r, in_w, out_r, out_w):
                w.CloseHandle(h)
            raise OSError("CreatePseudoConsole failed (HRESULT 0x%08X)" % (hr & 0xFFFFFFFF))
        self.hpc = hpc
        attr_list = None
        inited = False
        try:
            size = c_size_t(0)
            w.InitializeProcThreadAttributeList(None, 1, 0, byref(size))
            attr_list = (ctypes.c_byte * size.value)()
            if not w.InitializeProcThreadAttributeList(attr_list, 1, 0, byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]
            inited = True
            # note: the pseudo console handle itself is passed as the value (not a pointer to it)
            if not w.UpdateProcThreadAttribute(attr_list, 0, PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                                               hpc, sizeof(c_void_p), None, None):
                raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]
            si = STARTUPINFOEXW()
            si.StartupInfo.cb = sizeof(STARTUPINFOEXW)
            # flag set + NULL handles => the child does not inherit our std handles
            si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
            si.lpAttributeList = ctypes.addressof(attr_list)
            pi = PROCESS_INFORMATION()
            cmd = ctypes.create_unicode_buffer(commandline)
            if cwd and not os.path.isdir(cwd):
                cwd = None
            flags, env_buf = EXTENDED_STARTUPINFO_PRESENT, None
            if env:   # "NAME=value\0...\0\0", sorted by name as Windows expects
                block = "".join("%s=%s\0" % kv for kv in sorted(env.items(), key=lambda kv: kv[0].upper()))
                env_buf = ctypes.create_unicode_buffer(block + "\0")
                flags |= CREATE_UNICODE_ENVIRONMENT
            if not w.CreateProcessW(None, cmd, None, None, False, flags,
                                    env_buf, cwd, byref(si), byref(pi)):
                raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]
        except Exception:
            for h in (in_r, in_w, out_r, out_w):   # close our pipe ends first so the
                w.CloseHandle(h)                     # console host can never block on them
            w.ClosePseudoConsole(hpc)
            self.hpc = None
            raise
        finally:
            if attr_list is not None and inited:
                w.DeleteProcThreadAttributeList(attr_list)
        w.CloseHandle(in_r)   # the pseudo console has its own copies of these two
        w.CloseHandle(out_w)
        w.CloseHandle(pi.hThread)
        self.hproc = pi.hProcess
        self.pid = pi.dwProcessId
        self.hin, self.hout = in_w, out_r
        self._buf = ctypes.create_string_buffer(65536)
        threading.Thread(target=self._wait_exit, daemon=True).start()

    def _wait_exit(self):
        w = WIN
        assert w is not None
        w.WaitForSingleObject(self.hproc, INFINITE)
        code = c_uint32(0)
        w.GetExitCodeProcess(self.hproc, byref(code))
        self.exit_code = code.value
        self._close_pc()          # makes the output pipe end -> reader thread finishes
        self._done.set()

    def _close_pc(self):
        with self._lock:
            hpc, self.hpc = self.hpc, None
        if hpc and WIN is not None:
            WIN.ClosePseudoConsole(hpc)

    def read(self):
        n = c_uint32(0)
        w = WIN
        assert w is not None
        if not self.hout or not w.ReadFile(self.hout, self._buf, 65536, byref(n), None) or not n.value:
            return b""
        return ctypes.string_at(self._buf, n.value)

    def write(self, data):
        n = c_uint32(0)
        w = WIN
        assert w is not None
        while data and self.hin:
            if not w.WriteFile(self.hin, data, len(data), byref(n), None):
                return
            data = data[n.value:]

    def resize(self, cols, rows):
        with self._lock:
            if self.hpc and WIN is not None:
                WIN.ResizePseudoConsole(self.hpc, COORD(cols, rows))

    def wait(self):
        self._done.wait()
        return self.exit_code

    def kill(self):
        """Closing the pseudo console ends cmd.exe and everything still running in it."""
        t = threading.Thread(target=self._close_pc, daemon=True)
        t.start()
        try:
            if self.hproc and WIN is not None:
                WIN.TerminateProcess(self.hproc, 1)
        except Exception:
            pass
        return t

    def close(self):
        w = WIN
        for name in ("hin", "hout", "hproc"):
            h = getattr(self, name)
            setattr(self, name, None)
            if h and w is not None:
                w.CloseHandle(h)


class PipeBackend:
    """Fallback without a real console (only used when ConPTY is not available)."""
    local_echo = True

    def __init__(self, commandline, cols, rows, cwd=None, env=None):
        self.encoding = "utf-8"
        if IS_WIN and WIN is not None:
            self.encoding = "cp%d" % WIN.GetOEMCP()
            try:
                codecs.lookup(self.encoding)
            except LookupError:
                self.encoding = "utf-8"
        args = commandline if IS_WIN else shlex.split(commandline)
        self.proc = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=cwd if cwd and os.path.isdir(cwd) else None, bufsize=0, env=env,
            creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        self.exit_code = None

    def read(self):
        try:
            out = self.proc.stdout
            return out.read(65536) if out else b""
        except (OSError, ValueError):
            return b""

    def write(self, data):
        try:
            inp = self.proc.stdin
            while data and inp:
                n = inp.write(data)
                data = data[n or len(data):]
            if inp:
                inp.flush()
        except (OSError, ValueError):
            pass

    def resize(self, cols, rows):
        pass

    def wait(self):
        self.exit_code = self.proc.wait()
        return self.exit_code

    def kill(self):
        try:
            self.proc.kill()
        except OSError:
            pass

    def close(self):
        pass


class UnixPtyBackend:
    """Linux / macOS pseudo terminal (handy for development; Windows uses ConPTY)."""
    encoding = "utf-8"
    local_echo = False

    def __init__(self, commandline, cols, rows, cwd=None, env=None):
        import fcntl
        import pty
        import termios
        argv = shlex.split(commandline)
        master, slave = pty.openpty()
        self.fd = master
        self.resize(cols, rows)
        env = dict(env or os.environ, TERM="xterm-256color", COLORTERM="truecolor")
        env.pop("COLUMNS", None)
        env.pop("LINES", None)

        def child_setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, env=env,
                                     cwd=cwd if cwd and os.path.isdir(cwd) else None,
                                     preexec_fn=child_setup, close_fds=True)
        os.close(slave)
        self.exit_code = None

    def read(self):
        try:
            return os.read(self.fd, 65536)
        except OSError:
            return b""

    def write(self, data):
        try:
            while data:
                n = os.write(self.fd, data)
                data = data[n:]
        except OSError:
            pass

    def resize(self, cols, rows):
        import fcntl
        import termios
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass

    def wait(self):
        self.exit_code = self.proc.wait()
        return self.exit_code

    def kill(self):
        try:
            self.proc.kill()
        except OSError:
            pass

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


def create_backend(commandline, cols, rows, cwd, env=None):
    """Returns (backend, warning or None). env=None: same environment as this program."""
    if not IS_WIN:
        return UnixPtyBackend(commandline, cols, rows, cwd, env), None
    if WIN is not None and WIN.has_conpty:
        try:
            return ConPtyBackend(commandline, cols, rows, cwd, env), None
        except Exception as e:
            log("ConPTY failed: %r" % (e,))
            warning = "ConPTY failed (%s) - running in basic mode" % e
    else:
        warning = "this Windows has no ConPTY (needs Windows 10 1809 or newer) - basic mode"
    return PipeBackend(commandline, cols, rows, cwd, env), warning


def hacker_prompt():
    """cmd PROMPT in Kali Linux style:  ┌──(user@pc)-[C:\\folder]  /  └─$"""
    user = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    host = (os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "pc").lower()
    dark, bright, white, reset = "$E[0;32m", "$E[1;32m", "$E[0;37m", "$E[0m"
    return (dark + "\u250c\u2500\u2500(" + bright + user + "@" + host + dark + ")-[" + white + "$P" + dark + "]"
            + "$_" + dark + "\u2514\u2500" + bright + "$$" + reset + " ")


# ============================================================================ VT emulator
DEFAULT_ATTR = (None, None, 0)        # (foreground, background, flags)
BOLD, DIM, ITALIC, UNDERLINE, BLINK, REVERSE, HIDDEN, STRIKE = 1, 2, 4, 8, 16, 32, 64, 128

_PRINTABLE_RE = re.compile(r"[^\x00-\x1f\x7f]+")
_CSI_RE = re.compile(r"\x1b\[([\x30-\x3f]*)([\x20-\x2f]*)([\x40-\x7e])")

DEC_GRAPHICS = str.maketrans({
    "`": "\u25c6", "a": "\u2592", "b": "\u2409", "c": "\u240c", "d": "\u240d", "e": "\u240a",
    "f": "\u00b0", "g": "\u00b1", "h": "\u2424", "i": "\u240b", "j": "\u2518", "k": "\u2510",
    "l": "\u250c", "m": "\u2514", "n": "\u253c", "o": "\u23ba", "p": "\u23bb", "q": "\u2500",
    "r": "\u23bc", "s": "\u23bd", "t": "\u251c", "u": "\u2524", "v": "\u2534", "w": "\u252c",
    "x": "\u2502", "y": "\u2264", "z": "\u2265", "{": "\u03c0", "|": "\u2260", "}": "\u00a3",
    "~": "\u00b7",
})


@functools.lru_cache(maxsize=16384)
def char_width(ch):
    """Cells used by a character: -1 (ignore), 0 (combining), 1, or 2 (wide)."""
    o = ord(ch)
    if o < 0x7F:
        return 1
    if o < 0xA0:
        return -1
    if o < 0x300:
        return 1
    cat = unicodedata.category(ch)
    if cat in ("Mn", "Me", "Cf"):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


class Line:
    __slots__ = ("chars", "attrs", "wrapped")

    def __init__(self, cols, attr=DEFAULT_ATTR):
        self.chars = [" "] * cols     # "" marks the right half of a wide character
        self.attrs = [attr] * cols
        self.wrapped = False          # True when the text continues on the next line

    def resize(self, cols):
        n = len(self.chars)
        if cols < n:
            cut_half = self.chars[cols] == ""
            del self.chars[cols:]
            del self.attrs[cols:]
            if cut_half and cols > 0:
                self.chars[cols - 1] = " "
            self.wrapped = False
        elif cols > n:
            self.chars.extend([" "] * (cols - n))
            self.attrs.extend([DEFAULT_ATTR] * (cols - n))

    def text(self):
        return "".join(self.chars).rstrip()

    def is_blank(self):
        return not "".join(self.chars).strip() and all(a[1] is None for a in self.attrs)


class Screen:
    """A VT100/xterm compatible screen: enough for ConPTY, cmd, PowerShell, vim, less, htop ..."""

    def __init__(self, cols, rows, history_max=9001):
        self.cols = max(2, int(cols))
        self.rows = max(2, int(rows))
        self.history_max = history_max
        self.main = self._blank_lines(self.rows)
        self.alt = self._blank_lines(self.rows)
        self.lines = self.main
        self.in_alt = False
        self.history = []          # lines scrolled off the top since the last render
        self.clear_history = False
        self.dirty = set()
        self.all_dirty = True
        self.responses = []        # answers to send back to the program (cursor reports ...)
        self.title = ""
        self.title_changed = False
        self.bell = False
        self.cursor_style = 0
        self.color_query = None
        self._pending = ""
        self._reset_modes()

    # ----------------------------------------------------------------- helpers
    def _blank_lines(self, n, attr=DEFAULT_ATTR):
        return [Line(self.cols, attr) for _ in range(n)]

    def _reset_modes(self):
        self.cx = self.cy = 0
        self.attr = DEFAULT_ATTR
        self.wrap_pending = False
        self.top, self.bottom = 0, self.rows - 1
        self.autowrap = True
        self.origin = False
        self.insert_mode = False
        self.newline_mode = False
        self.cursor_visible = True
        self.app_cursor = False
        self.app_keypad = False
        self.bracketed_paste = False
        self.focus_events = False
        self.mouse_mode = 0
        self.charsets = ["B", "B"]
        self.gl = 0
        self.saved = None
        self.tabstops = set(range(8, self.cols, 8))
        self.last_char = ""

    def _blank(self):
        bg = self.attr[1]
        return DEFAULT_ATTR if bg is None else (None, bg, 0)

    def _reply(self, s):
        self.responses.append(s)

    @staticmethod
    def _fix_wide(line, x0, x1):
        """Before overwriting cells [x0, x1): erase halves of wide characters cut at the edges."""
        chars = line.chars
        if 0 < x0 < len(chars) and chars[x0] == "":
            chars[x0 - 1] = " "
        if x1 < len(chars) and chars[x1] == "":
            chars[x1] = " "

    def snapshot(self):
        return [ln.text() for ln in self.lines]

    # ----------------------------------------------------------------- input
    def feed(self, data):
        if self._pending:
            data = self._pending + data
            self._pending = ""
        i, n = 0, len(data)
        while i < n:
            ch = data[i]
            if ch == "\x1b":
                used = self._escape(data, i, n)
                if used == 0:
                    rest = data[i:]
                    if len(rest) < 65536:
                        self._pending = rest
                    break
                i += used
            elif ch < " " or ch == "\x7f":
                self._control(ch)
                i += 1
            else:
                m = _PRINTABLE_RE.match(data, i)
                end = m.end() if m else i + 1
                self._print(data[i:end])
                i = end

    def _escape(self, s, i, n):
        if i + 1 >= n:
            return 0
        c = s[i + 1]
        if c == "[":
            m = _CSI_RE.match(s, i)
            if m:
                self._csi(m.group(1), m.group(2), m.group(3))
                return m.end() - i
            j = i + 2
            while j < n and "\x20" <= s[j] <= "\x3f":
                j += 1
            if j >= n:
                return 0              # incomplete: wait for more data
            return j - i              # malformed: drop it
        if c == "]":
            bel = s.find("\x07", i + 2)
            st = s.find("\x1b\\", i + 2)
            if bel < 0 and st < 0:
                return 0 if n - i < 65536 else n - i
            if bel >= 0 and (st < 0 or bel < st):
                self._osc(s[i + 2:bel])
                return bel + 1 - i
            self._osc(s[i + 2:st])
            return st + 2 - i
        if c in "P_^X":               # DCS / APC / PM / SOS: ignored
            st = s.find("\x1b\\", i + 2)
            if st < 0:
                return 0 if n - i < 65536 else n - i
            return st + 2 - i
        if c in "()*+":
            if i + 2 >= n:
                return 0
            if c == "(":
                self.charsets[0] = s[i + 2]
            elif c == ")":
                self.charsets[1] = s[i + 2]
            return 3
        if c in "#% ":
            if i + 2 >= n:
                return 0
            if c == "#" and s[i + 2] == "8":
                for y in range(self.rows):
                    self.lines[y] = Line(self.cols)
                    self.lines[y].chars = ["E"] * self.cols
                self.all_dirty = True
            return 3
        self._esc(c)
        return 2

    def _esc(self, c):
        if c == "7":
            self._save_cursor()
        elif c == "8":
            self._restore_cursor()
        elif c == "D":
            self._index()
        elif c == "E":
            self._index()
            self.cx = 0
        elif c == "M":
            self._reverse_index()
        elif c == "H":
            self.tabstops.add(self.cx)
        elif c == "c":
            self._reset_modes()
            self.main = self._blank_lines(self.rows)
            self.alt = self._blank_lines(self.rows)
            self.lines = self.main
            self.in_alt = False
            self.all_dirty = True
        elif c == "=":
            self.app_keypad = True
        elif c == ">":
            self.app_keypad = False

    def _control(self, ch):
        if ch == "\r":
            self.cx = 0
            self.wrap_pending = False
        elif ch in "\n\x0b\x0c":
            self._index()
            if self.newline_mode:
                self.cx = 0
        elif ch == "\x08":
            self.wrap_pending = False
            if self.cx > 0:
                self.cx -= 1
        elif ch == "\t":
            self._tab()
        elif ch == "\x07":
            self.bell = True
        elif ch == "\x0e":
            self.gl = 1
        elif ch == "\x0f":
            self.gl = 0

    def _osc(self, body):
        num, _, rest = body.partition(";")
        if num in ("0", "2"):
            self.title = rest
            self.title_changed = True
        elif num in ("10", "11", "12") and rest == "?" and self.color_query:
            c = self.color_query(int(num))
            if c:
                r, g, b = hex2rgb(c)
                self._reply("\x1b]%s;rgb:%02x%02x/%02x%02x/%02x%02x\x1b\\" % (num, r, r, g, g, b, b))

    # ----------------------------------------------------------------- printing
    def _print(self, s):
        if self.charsets[self.gl] == "0":
            s = s.translate(DEC_GRAPHICS)
        if s.isascii() and not self.insert_mode:
            self._print_ascii(s)
        else:
            for ch in s:
                self._print_char(ch)
        self.last_char = s[-1]

    def _print_ascii(self, s):
        cols, attr = self.cols, self.attr
        i, n = 0, len(s)
        while i < n:
            if self.wrap_pending:
                self.wrap_pending = False
                if self.autowrap:
                    self._wrap()
            line = self.lines[self.cy]
            x = self.cx
            k = min(cols - x, n - i)
            end = x + k
            self._fix_wide(line, x, end)
            line.chars[x:end] = s[i:i + k]
            line.attrs[x:end] = [attr] * k
            self.dirty.add(self.cy)
            i += k
            if end >= cols:
                self.cx = cols - 1
                if self.autowrap:
                    self.wrap_pending = True
                elif i < n:
                    line.chars[cols - 1] = s[n - 1]
                    i = n
            else:
                self.cx = end

    def _print_char(self, ch):
        w = char_width(ch)
        if w < 0:
            return
        if w == 0:                      # combining mark: attach to the previous cell
            x = self.cx if self.wrap_pending else self.cx - 1
            line = self.lines[self.cy]
            if x >= 0:
                if line.chars[x] == "" and x > 0:
                    x -= 1
                line.chars[x] += ch
                self.dirty.add(self.cy)
            return
        if self.wrap_pending:
            self.wrap_pending = False
            if self.autowrap:
                self._wrap()
        cols = self.cols
        if w == 2 and self.cx >= cols - 1:
            if not self.autowrap:
                return
            line = self.lines[self.cy]
            self._fix_wide(line, self.cx, cols)
            line.chars[self.cx] = " "
            self._wrap()
        line = self.lines[self.cy]
        x = self.cx
        if self.insert_mode:
            self._fix_wide(line, x, x)
            line.chars[x:x] = [" "] * w
            line.attrs[x:x] = [self._blank()] * w
            del line.chars[cols:]
            del line.attrs[cols:]
            last = line.chars[cols - 1]
            if last and char_width(last[0]) == 2:
                line.chars[cols - 1] = " "
        self._fix_wide(line, x, x + w)
        line.chars[x] = ch
        line.attrs[x] = self.attr
        if w == 2:
            line.chars[x + 1] = ""
            line.attrs[x + 1] = self.attr
        self.dirty.add(self.cy)
        x += w
        if x >= cols:
            self.cx = cols - 1
            if self.autowrap:
                self.wrap_pending = True
        else:
            self.cx = x

    def _wrap(self):
        self.lines[self.cy].wrapped = True
        self.cx = 0
        self._index()

    # ----------------------------------------------------------------- movement / scrolling
    def _move_to(self, x, y):
        self.cx = max(0, min(self.cols - 1, x))
        if self.origin:
            self.cy = max(self.top, min(self.bottom, y))
        else:
            self.cy = max(0, min(self.rows - 1, y))
        self.wrap_pending = False

    def _index(self):
        self.wrap_pending = False
        if self.cy == self.bottom:
            self._scroll_up(1)
        elif self.cy < self.rows - 1:
            self.cy += 1

    def _reverse_index(self):
        self.wrap_pending = False
        if self.cy == self.top:
            self._scroll_down(1)
        elif self.cy > 0:
            self.cy -= 1

    def _scroll_up(self, n):
        top, bottom = self.top, self.bottom
        n = max(1, min(n, bottom - top + 1))
        lines = self.lines
        blank = self._blank()
        to_history = top == 0 and not self.in_alt
        for _ in range(n):
            ln = lines.pop(top)
            if to_history:
                self.history.append(ln)
            lines.insert(bottom, Line(self.cols, blank))
        if to_history:
            if len(self.history) > self.history_max:
                del self.history[:len(self.history) - self.history_max]
            self.all_dirty = True
        else:
            self.dirty.update(range(top, bottom + 1))

    def _scroll_down(self, n):
        top, bottom = self.top, self.bottom
        n = max(1, min(n, bottom - top + 1))
        blank = self._blank()
        for _ in range(n):
            del self.lines[bottom]
            self.lines.insert(top, Line(self.cols, blank))
        self.dirty.update(range(top, bottom + 1))

    def _tab(self):
        x = self.cx + 1
        while x < self.cols - 1 and x not in self.tabstops:
            x += 1
        self.cx = min(x, self.cols - 1)
        self.wrap_pending = False

    def _back_tab(self):
        x = self.cx - 1
        while x > 0 and x not in self.tabstops:
            x -= 1
        self.cx = max(0, x)
        self.wrap_pending = False

    def _save_cursor(self):
        self.saved = (self.cx, self.cy, self.attr, self.wrap_pending, self.origin, self.autowrap,
                      tuple(self.charsets), self.gl)

    def _restore_cursor(self):
        if not self.saved:
            self._move_to(0, 0)
            self.attr = DEFAULT_ATTR
            return
        cx, cy, self.attr, wp, self.origin, self.autowrap, cs, self.gl = self.saved
        self.charsets = list(cs)
        self.cx = min(cx, self.cols - 1)
        self.cy = min(cy, self.rows - 1)
        self.wrap_pending = wp

    def _switch_alt(self, on, save_cursor):
        if on == self.in_alt:
            return
        if on:
            if save_cursor:
                self._save_cursor()
            self.alt = self._blank_lines(self.rows)
            self.lines = self.alt
            self.in_alt = True
        else:
            self.lines = self.main
            self.in_alt = False
            if save_cursor:
                self._restore_cursor()
        self.all_dirty = True

    # ----------------------------------------------------------------- erasing / editing
    def _erase_range(self, y, x0, x1):
        x1 = min(x1, self.cols)
        x0 = max(0, x0)
        if x0 >= x1:
            return
        line = self.lines[y]
        self._fix_wide(line, x0, x1)
        b = self._blank()
        line.chars[x0:x1] = [" "] * (x1 - x0)
        line.attrs[x0:x1] = [b] * (x1 - x0)
        if x1 >= self.cols:
            line.wrapped = False
        self.dirty.add(y)

    def _erase_display(self, mode):
        b = self._blank()
        if mode == 0:
            self._erase_range(self.cy, self.cx, self.cols)
            for y in range(self.cy + 1, self.rows):
                self.lines[y] = Line(self.cols, b)
                self.dirty.add(y)
        elif mode == 1:
            for y in range(self.cy):
                self.lines[y] = Line(self.cols, b)
                self.dirty.add(y)
            self._erase_range(self.cy, 0, self.cx + 1)
        elif mode == 2:
            for y in range(self.rows):
                self.lines[y] = Line(self.cols, b)
            self.all_dirty = True
        elif mode == 3:
            self.history = []
            self.clear_history = True

    def _erase_line(self, mode):
        if mode == 0:
            self._erase_range(self.cy, self.cx, self.cols)
        elif mode == 1:
            self._erase_range(self.cy, 0, self.cx + 1)
        elif mode == 2:
            self._erase_range(self.cy, 0, self.cols)

    def _insert_chars(self, n):
        line, x, cols = self.lines[self.cy], self.cx, self.cols
        n = min(n, cols - x)
        self._fix_wide(line, x, x)
        line.chars[x:x] = [" "] * n
        line.attrs[x:x] = [self._blank()] * n
        del line.chars[cols:]
        del line.attrs[cols:]
        last = line.chars[cols - 1]
        if last and char_width(last[0]) == 2:
            line.chars[cols - 1] = " "
        self.dirty.add(self.cy)
        self.wrap_pending = False

    def _delete_chars(self, n):
        line, x, cols = self.lines[self.cy], self.cx, self.cols
        n = min(n, cols - x)
        self._fix_wide(line, x, x + n)
        del line.chars[x:x + n]
        del line.attrs[x:x + n]
        line.chars.extend([" "] * n)
        line.attrs.extend([self._blank()] * n)
        self.dirty.add(self.cy)
        self.wrap_pending = False

    def _insert_lines(self, n):
        if not self.top <= self.cy <= self.bottom:
            return
        n = min(n, self.bottom - self.cy + 1)
        b = self._blank()
        for _ in range(n):
            del self.lines[self.bottom]
            self.lines.insert(self.cy, Line(self.cols, b))
        self.dirty.update(range(self.cy, self.bottom + 1))
        self.cx = 0
        self.wrap_pending = False

    def _delete_lines(self, n):
        if not self.top <= self.cy <= self.bottom:
            return
        n = min(n, self.bottom - self.cy + 1)
        b = self._blank()
        for _ in range(n):
            del self.lines[self.cy]
            self.lines.insert(self.bottom, Line(self.cols, b))
        self.dirty.update(range(self.cy, self.bottom + 1))
        self.cx = 0
        self.wrap_pending = False

    # ----------------------------------------------------------------- CSI sequences
    def _csi(self, prm, inter, final):
        priv = ""
        if prm and prm[0] in "<=>?":
            priv, prm = prm[0], prm[1:]
        if final == "m" and not priv and not inter:
            self._sgr(prm)
            return
        ps = []
        if prm:
            for p in prm.split(";"):
                p = p.split(":", 1)[0]
                ps.append(int(p) if p.isdigit() else 0)
        p0 = ps[0] if ps else 0
        n = p0 or 1
        if inter:
            if inter == " " and final == "q":
                self.cursor_style = p0
            elif inter == "!" and final == "p":
                self.cursor_visible, self.origin, self.autowrap, self.insert_mode = True, False, True, False
                self.top, self.bottom = 0, self.rows - 1
                self.attr, self.charsets, self.gl, self.saved = DEFAULT_ATTR, ["B", "B"], 0, None
                self.app_cursor = False
            return
        if priv == "?":
            if final in "hl":
                self._set_modes(ps, final == "h")
            elif final == "n" and p0 == 6:
                self._reply("\x1b[?%d;%dR" % (self.cy + 1, self.cx + 1))
            elif final == "J":
                self._erase_display(p0)
            elif final == "K":
                self._erase_line(p0)
            return
        if priv == ">":
            if final == "c":
                self._reply("\x1b[>0;10;1c")
            return
        if priv:
            return
        cx, cy = self.cx, self.cy
        if final == "A":
            self._move_to(cx, max(self.top if cy >= self.top else 0, cy - n))
        elif final in "Be":
            self._move_to(cx, min(self.bottom if cy <= self.bottom else self.rows - 1, cy + n))
        elif final in "Ca":
            self._move_to(cx + n, cy)
        elif final == "D":
            self._move_to(cx - n, cy)
        elif final == "E":
            self._move_to(0, min(self.bottom if cy <= self.bottom else self.rows - 1, cy + n))
        elif final == "F":
            self._move_to(0, max(self.top if cy >= self.top else 0, cy - n))
        elif final in "G`":
            self._move_to(n - 1, cy)
        elif final in "Hf":
            row = (ps[0] if len(ps) > 0 and ps[0] else 1) - 1
            col = (ps[1] if len(ps) > 1 and ps[1] else 1) - 1
            self._move_to(col, row + (self.top if self.origin else 0))
        elif final == "d":
            self._move_to(cx, n - 1 + (self.top if self.origin else 0))
        elif final == "J":
            self._erase_display(p0)
        elif final == "K":
            self._erase_line(p0)
        elif final == "X":
            self._erase_range(cy, cx, cx + n)
        elif final == "@":
            self._insert_chars(n)
        elif final == "P":
            self._delete_chars(n)
        elif final == "L":
            self._insert_lines(n)
        elif final == "M":
            self._delete_lines(n)
        elif final == "S":
            self._scroll_up(n)
        elif final == "T" and len(ps) <= 1:
            self._scroll_down(n)
        elif final == "r":
            top = (ps[0] if len(ps) > 0 and ps[0] else 1) - 1
            bot = (ps[1] if len(ps) > 1 and ps[1] else self.rows) - 1
            top, bot = max(0, min(top, self.rows - 1)), max(0, min(bot, self.rows - 1))
            if top < bot:
                self.top, self.bottom = top, bot
                self._move_to(0, self.top if self.origin else 0)
        elif final == "s" and not ps:
            self._save_cursor()
        elif final == "u" and not ps:
            self._restore_cursor()
        elif final == "n":
            if p0 == 5:
                self._reply("\x1b[0n")
            elif p0 == 6:
                row = cy - (self.top if self.origin else 0)
                self._reply("\x1b[%d;%dR" % (row + 1, cx + 1))
        elif final == "c":
            if p0 == 0:
                self._reply("\x1b[?1;2c")
        elif final in "hl":
            for p in ps:
                if p == 4:
                    self.insert_mode = final == "h"
                elif p == 20:
                    self.newline_mode = final == "h"
        elif final == "g":
            if p0 == 0:
                self.tabstops.discard(cx)
            elif p0 == 3:
                self.tabstops.clear()
        elif final == "I":
            for _ in range(n):
                self._tab()
        elif final == "Z":
            for _ in range(n):
                self._back_tab()
        elif final == "b":
            if self.last_char:
                self._print(self.last_char * min(n, 65536))
        elif final == "t":
            if p0 == 18:
                self._reply("\x1b[8;%d;%dt" % (self.rows, self.cols))

    def _set_modes(self, ps, on):
        for p in ps:
            if p == 1:
                self.app_cursor = on
            elif p == 6:
                self.origin = on
                self._move_to(0, self.top if on else 0)
            elif p == 7:
                self.autowrap = on
            elif p == 25:
                self.cursor_visible = on
            elif p in (47, 1047):
                self._switch_alt(on, False)
            elif p == 1048:
                if on:
                    self._save_cursor()
                else:
                    self._restore_cursor()
            elif p == 1049:
                self._switch_alt(on, True)
            elif p == 2004:
                self.bracketed_paste = on
            elif p == 1004:
                self.focus_events = on
            elif p in (9, 1000, 1002, 1003):
                self.mouse_mode = p if on else 0

    def _sgr(self, prm):
        params = [[int(x) if x.isdigit() else 0 for x in p.split(":")] for p in prm.split(";")] if prm else [[0]]
        fg, bg, fl = self.attr
        i = 0
        while i < len(params):
            p = params[i]
            code = p[0]
            if code == 0:
                fg, bg, fl = None, None, 0
            elif code == 1:
                fl |= BOLD
            elif code == 2:
                fl |= DIM
            elif code == 3:
                fl |= ITALIC
            elif code == 4:
                fl = (fl | UNDERLINE) if len(p) < 2 or p[1] else (fl & ~UNDERLINE)
            elif code in (5, 6):
                fl |= BLINK
            elif code == 7:
                fl |= REVERSE
            elif code == 8:
                fl |= HIDDEN
            elif code == 9:
                fl |= STRIKE
            elif code == 21:
                fl |= UNDERLINE
            elif code == 22:
                fl &= ~(BOLD | DIM)
            elif code == 23:
                fl &= ~ITALIC
            elif code == 24:
                fl &= ~UNDERLINE
            elif code == 25:
                fl &= ~BLINK
            elif code == 27:
                fl &= ~REVERSE
            elif code == 28:
                fl &= ~HIDDEN
            elif code == 29:
                fl &= ~STRIKE
            elif 30 <= code <= 37:
                fg = code - 30
            elif code in (38, 48):
                color, used = self._ext_color(params, i)
                i += used
                if color is not None:
                    if code == 38:
                        fg = color
                    else:
                        bg = color
            elif code == 39:
                fg = None
            elif 40 <= code <= 47:
                bg = code - 40
            elif code == 49:
                bg = None
            elif 90 <= code <= 97:
                fg = code - 90 + 8
            elif 100 <= code <= 107:
                bg = code - 100 + 8
            i += 1
        self.attr = (fg, bg, fl)

    @staticmethod
    def _ext_color(params, i):
        """38;5;n / 38;2;r;g;b (and the colon forms). Returns (colour, extra params used)."""
        p = params[i]
        if len(p) > 1:                     # colon form inside one parameter
            if p[1] == 5 and len(p) > 2:
                return p[2], 0
            if p[1] == 2 and len(p) >= 5:
                r, g, b = p[-3:]
                return "#%02x%02x%02x" % (min(r, 255), min(g, 255), min(b, 255)), 0
            return None, 0
        if i + 1 < len(params):
            kind = params[i + 1][0]
            if kind == 5 and i + 2 < len(params):
                return params[i + 2][0], 2
            if kind == 2 and i + 4 < len(params):
                r, g, b = params[i + 2][0], params[i + 3][0], params[i + 4][0]
                return "#%02x%02x%02x" % (min(r, 255), min(g, 255), min(b, 255)), 4
        return None, 0

    # ----------------------------------------------------------------- size
    def resize(self, cols, rows):
        cols, rows = max(2, int(cols)), max(2, int(rows))
        if cols == self.cols and rows == self.rows:
            return
        if cols != self.cols:
            for buf in (self.main, self.alt):
                for ln in buf:
                    ln.resize(cols)
            self.cols = cols
            self.tabstops = set(range(8, cols, 8))
        if rows != self.rows:
            for name in ("main", "alt"):
                buf = getattr(self, name)
                active = buf is self.lines
                if rows < self.rows:
                    # keep the cursor visible: drop empty lines at the bottom first,
                    # then move lines from the top into the scrollback
                    push = max(0, self.cy - (rows - 1)) if active else 0
                    if push:
                        gone = buf[:push]
                        del buf[:push]
                        if name == "main":
                            self.history.extend(gone)
                        self.cy -= push
                    del buf[rows:]
                else:
                    buf.extend(Line(self.cols) for _ in range(rows - len(buf)))
            self.rows = rows
        if len(self.history) > self.history_max:
            del self.history[:len(self.history) - self.history_max]
        self.top, self.bottom = 0, self.rows - 1
        self.cx = min(self.cx, self.cols - 1)
        self.cy = max(0, min(self.cy, self.rows - 1))
        self.wrap_pending = False
        self.all_dirty = True

    def push_screen_to_history(self):
        """Used when a tab is restarted: keep the old output in the scrollback."""
        if self.in_alt:
            self._switch_alt(False, False)
        last = self.cy
        for y in range(self.rows - 1, -1, -1):
            if not self.main[y].is_blank():
                last = max(last, y)
                break
        n = last + 1
        self.history.extend(self.main[:n])
        del self.main[:n]
        self.main.extend(self._blank_lines(n))
        self.lines = self.main
        self.cx = self.cy = 0
        self.wrap_pending = False
        self.attr = DEFAULT_ATTR
        self.all_dirty = True


# ============================================================================ Screen -> tk.Text
class Renderer:
    """Mirrors a Screen into a tk.Text widget: scrollback lines first, then the live screen rows."""

    def __init__(self, text, screen, scheme, italic_font, history_max):
        self.text = text
        self.screen = screen
        self.scheme = scheme
        self.italic_font = italic_font
        self.history_max = history_max
        self.hist = 0                 # scrollback lines currently in the widget
        self.rendered_rows = 0
        self.tags = {}                # attribute tuple -> tag name
        self.last_cursor_row = 0

    def set_scheme(self, scheme):
        self.scheme = scheme
        for attr, name in self.tags.items():
            self._configure_tag(name, attr)

    def _color(self, c, default):
        if c is None:
            return default
        if isinstance(c, int):
            return palette256(self.scheme, c)
        return c

    def _configure_tag(self, name, attr):
        fg, bg, fl = attr
        sch = self.scheme
        if fl & BOLD and isinstance(fg, int) and fg < 8:
            fg += 8                       # Windows Terminal style: bold = bright colour
        fgc = self._color(fg, sch["foreground"])
        bgc = self._color(bg, None)
        if fl & REVERSE:
            fgc, bgc = (bgc or sch["background"]), fgc
        if fl & DIM:
            fgc = blend(fgc, bgc or sch["background"], 0.45)
        if fl & HIDDEN:
            fgc = bgc or sch["background"]
        self.text.tag_configure(name, foreground=fgc, background=bgc or "",
                                underline=bool(fl & UNDERLINE), overstrike=bool(fl & STRIKE),
                                font=self.italic_font if fl & ITALIC else "")

    def tag_for(self, attr):
        if attr == DEFAULT_ATTR:
            return ""
        name = self.tags.get(attr)
        if name is None:
            name = "a%d" % len(self.tags)
            self.tags[attr] = name
            self._configure_tag(name, attr)
            self.text.tag_lower(name, "sel")
        return name

    def row_args(self, line, upto=0):
        """Text/tag pairs for one line, without invisible trailing blanks."""
        chars, attrs = line.chars, line.attrs
        end = len(chars)
        while end > upto:
            a = attrs[end - 1]
            if chars[end - 1] == " " and a[1] is None and not a[2] & (REVERSE | UNDERLINE | STRIKE):
                end -= 1
            else:
                break
        args = []
        i = 0
        tag_for = self.tag_for
        while i < end:
            a = attrs[i]
            j = i + 1
            while j < end and attrs[j] == a:
                j += 1
            args.append("".join(chars[i:j]))
            args.append(tag_for(a))
            i = j
        return args

    def render(self, force=False):
        scr, t = self.screen, self.text
        if scr.clear_history:
            scr.clear_history = False
            if self.hist:
                t.delete("1.0", "%d.0" % (self.hist + 1))
                self.hist = 0
            force = True
        new_hist = scr.history
        if new_hist:
            scr.history = []
        rows, cy = scr.rows, scr.cy
        if force or scr.all_dirty or new_hist or self.rendered_rows != rows:
            # rewrite the live screen (and append the lines that scrolled into the scrollback)
            t.delete("%d.0" % (self.hist + 1), "end-1c")
            lines = new_hist + scr.lines
            cursor_k = len(new_hist) + cy
            args = []
            for k, ln in enumerate(lines):
                if k:
                    args.append("\n")
                    args.append("wrapnl" if lines[k - 1].wrapped else "")
                args.extend(self.row_args(ln, scr.cx + 1 if k == cursor_k else 0))
            if args:
                t.insert("%d.0" % (self.hist + 1), *args)
            self.hist += len(new_hist)
            self.rendered_rows = rows
            excess = self.hist - self.history_max
            if excess > 0:
                t.delete("1.0", "%d.0" % (excess + 1))
                self.hist -= excess
        else:
            dirty = scr.dirty
            dirty.add(cy)
            if self.last_cursor_row < rows:
                dirty.add(self.last_cursor_row)
            for r in sorted(dirty):
                if r >= rows:
                    continue
                ln_no = self.hist + 1 + r
                t.delete("%d.0" % ln_no, "%d.end" % ln_no)
                args = self.row_args(scr.lines[r], scr.cx + 1 if r == cy else 0)
                if args:
                    t.insert("%d.0" % ln_no, *args)
                if r < rows - 1:
                    t.tag_remove("wrapnl", "%d.end" % ln_no)
                    if scr.lines[r].wrapped:
                        t.tag_add("wrapnl", "%d.end" % ln_no)
        scr.dirty.clear()
        scr.all_dirty = False
        self.last_cursor_row = cy

    def cursor_index(self):
        scr = self.screen
        ln = scr.lines[scr.cy]
        col = scr.cx - ln.chars[:scr.cx].count("")
        return "%d.%d" % (self.hist + 1 + scr.cy, col)

    def selection_text(self):
        """Selected text; soft-wrapped lines are joined and trailing blanks removed."""
        t = self.text
        rng = t.tag_ranges("sel")
        if not rng:
            return ""
        start, end = str(rng[0]), str(rng[-1])
        parts = []
        pos = start
        while True:
            nxt = t.tag_nextrange("wrapnl", pos, end)
            if not nxt:
                break
            parts.append(t.get(pos, str(nxt[0])))
            pos = str(nxt[1])
        parts.append(t.get(pos, end))
        # no trailing newline: pasting "dir\n" into cmd would run it straight away
        return "\n".join(ln.rstrip() for ln in "".join(parts).split("\n")).rstrip("\n")


# ============================================================================ keyboard -> VT
_SHIFT, _CTRL = 0x0001, 0x0004
_ALT = 0x20000 if IS_WIN else 0x0008

_CURSOR_KEYS = {"Up": "A", "Down": "B", "Right": "C", "Left": "D", "Home": "H", "End": "F",
                "KP_Up": "A", "KP_Down": "B", "KP_Right": "C", "KP_Left": "D", "KP_Home": "H", "KP_End": "F"}
_TILDE_KEYS = {"Insert": 2, "Delete": 3, "Prior": 5, "Next": 6, "KP_Insert": 2, "KP_Delete": 3,
               "KP_Prior": 5, "KP_Next": 6, "F5": 15, "F6": 17, "F7": 18, "F8": 19, "F9": 20,
               "F10": 21, "F11": 23, "F12": 24}
_SS3_KEYS = {"F1": "P", "F2": "Q", "F3": "R", "F4": "S"}
_CTRL_SYMBOLS = {"space": "\x00", "at": "\x00", "2": "\x00", "bracketleft": "\x1b", "3": "\x1b",
                 "backslash": "\x1c", "4": "\x1c", "bracketright": "\x1d", "5": "\x1d",
                 "asciicircum": "\x1e", "6": "\x1e", "underscore": "\x1f", "minus": "\x1f",
                 "7": "\x1f", "question": "\x7f", "slash": "\x1f", "8": "\x7f"}
_SHIFT_DIGITS = {"exclam": 1, "at": 2, "numbersign": 3, "dollar": 4, "percent": 5,
                 "asciicircum": 6, "ampersand": 7, "asterisk": 8, "parenleft": 9}


def key_to_vt(event, app_cursor=False):
    """Translate a tkinter key event into the bytes a terminal would send (as str)."""
    ks, ch, st = event.keysym, event.char, event.state
    shift, ctrl, alt = bool(st & _SHIFT), bool(st & _CTRL), bool(st & _ALT)
    mod = 1 + shift + 2 * alt + 4 * ctrl
    if ks in _CURSOR_KEYS:
        c = _CURSOR_KEYS[ks]
        if mod > 1:
            return "\x1b[1;%d%s" % (mod, c)
        return ("\x1bO" if app_cursor else "\x1b[") + c
    if ks in _TILDE_KEYS:
        n = _TILDE_KEYS[ks]
        return "\x1b[%d;%d~" % (n, mod) if mod > 1 else "\x1b[%d~" % n
    if ks in _SS3_KEYS:
        return "\x1b[1;%d%s" % (mod, _SS3_KEYS[ks]) if mod > 1 else "\x1bO" + _SS3_KEYS[ks]
    if ks in ("Return", "KP_Enter"):
        return "\x1b\r" if alt else "\r"
    if ks == "BackSpace":
        if ctrl:
            return "\x08"
        return "\x1b\x7f" if alt else "\x7f"
    if ks in ("Tab", "ISO_Left_Tab", "KP_Tab"):
        return "\x1b[Z" if (shift or ks == "ISO_Left_Tab") else "\t"
    if ks == "Escape":
        return "\x1b"
    if not ch:
        if ctrl and ks in ("space", "at", "2"):
            return "\x00"
        return None
    if ctrl and alt and ch >= " " and ch != "\x7f":
        return ch                               # AltGr on European keyboards
    if ctrl:
        if len(ch) == 1 and ord(ch) < 32:
            c = ch
        else:
            k = ks.lower() if len(ks) == 1 else ks
            if len(k) == 1 and "a" <= k <= "z":
                c = chr(ord(k) - 96)
            else:
                c = _CTRL_SYMBOLS.get(k, ch)
        return ("\x1b" if alt else "") + c
    if alt:
        return "\x1b" + ch
    return ch


def key_digit(event):
    """1..9 for the digit keys (also with Shift held), else 0."""
    if IS_WIN and 0x31 <= getattr(event, "keycode", 0) <= 0x39:
        return event.keycode - 0x30
    ks = event.keysym
    if len(ks) == 1 and "1" <= ks <= "9":
        return int(ks)
    return _SHIFT_DIGITS.get(ks, 0)


def to_utf8(text):
    try:
        text = text.encode("utf-16", "surrogatepass").decode("utf-16")
    except UnicodeError:
        pass
    return text.encode("utf-8", "replace")


# ============================================================================ drawing helpers
def arc_pts(cx, cy, r, a0, a1, steps=8):
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append(cx + r * math.cos(a))
        pts.append(cy + r * math.sin(a))
    return pts


def round_rect_pts(x0, y0, x1, y1, r):
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if r <= 0:
        return [x0, y0, x1, y0, x1, y1, x0, y1]
    return (arc_pts(x0 + r, y0 + r, r, 180, 270) + arc_pts(x1 - r, y0 + r, r, 270, 360)
            + arc_pts(x1 - r, y1 - r, r, 0, 90) + arc_pts(x0 + r, y1 - r, r, 90, 180))


def top_round_pts(x0, y0, x1, y1, r):
    return [x0, y1] + arc_pts(x0 + r, y0 + r, r, 180, 270) + arc_pts(x1 - r, y0 + r, r, 270, 360) + [x1, y1]


def bottom_round_pts(x0, y0, x1, y1, r):
    return [x1, y0] + arc_pts(x1 - r, y1 - r, r, 0, 90) + arc_pts(x0 + r, y1 - r, r, 90, 180) + [x0, y0]


def tab_pts(x0, y0, x1, y1, r, flare):
    """Selected tab: rounded top corners, small outward curves at the bottom (like Windows 11)."""
    pts = arc_pts(x0 - flare, y1 - flare, flare, 90, 0) if flare else [x0, y1]
    pts += arc_pts(x0 + r, y0 + r, r, 180, 270) + arc_pts(x1 - r, y0 + r, r, 270, 360)
    pts += arc_pts(x1 + flare, y1 - flare, flare, 180, 90) if flare else [x1, y1]
    return pts


def fit_text(font, text, max_w):
    if max_w <= 0:
        return ""
    if font.measure(text) <= max_w:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font.measure(text[:mid] + "\u2026") <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "\u2026" if lo else "\u2026"


# ---- tiny PNG painter for anti-aliased icons (tab icons + taskbar icon)
ICON_STYLES = {  # kind: (top colour, bottom colour, glyph colour, border)
    "app": ("#3A3A3A", "#121212", "#FFFFFF", "#5E5E5E"),
    "cmd": ("#2B2B2B", "#0C0C0C", "#FFFFFF", "#8C8C8C"),
    "ps": ("#3185D6", "#1D5A9E", "#FFFFFF", None),
    "pwsh": ("#2E2E3C", "#191922", "#5CB8F5", "#4C4C5C"),
    "git": ("#F4643F", "#D24326", "#FFFFFF", None),
    "wsl": ("#F2703A", "#C9441A", "#FFFFFF", None),
    "py": ("#3F82C2", "#2A5A88", "#FFD43B", None),
    "sh": ("#3A3A3A", "#1E1E1E", "#8AE234", "#5A5A5A"),
    "custom": ("#5C5C5C", "#383838", "#FFFFFF", None),
}


def _png(w, h, rgba):
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def _seg_dist(px, py, ax, ay, bx, by):
    vx, vy, wx, wy = bx - ax, by - ay, px - ax, py - ay
    ll = vx * vx + vy * vy
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / ll)) if ll else 0.0
    return math.hypot(wx - t * vx, wy - t * vy)


def _in_rrect(x, y, x0, y0, x1, y1, r):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def make_icon_png(size, top, bottom, glyph, border=None):
    """A rounded square with a '>_' prompt, anti-aliased by supersampling. Returns PNG bytes."""
    W = H = max(8, int(size))
    ss = 4 if W <= 24 else 3
    n = ss * ss
    r = W * 0.22
    lw = max(1.3, W * 0.1)
    hw = lw / 2.0
    ax, ay, bx, by, cx, cy = 0.25 * W, 0.29 * H, 0.47 * W, 0.50 * H, 0.25 * W, 0.71 * H
    ux0, ux1, uy0, uy1 = 0.53 * W, 0.77 * W, 0.71 * H - lw * 0.5, 0.71 * H + lw * 0.5
    gx0, gx1, gy0, gy1 = ax - lw, ux1 + 1, ay - lw, uy1 + lw
    tc, bc_, gc_ = hex2rgb(top), hex2rgb(bottom), hex2rgb(glyph)
    bd = hex2rgb(border) if border else None
    offs = [(i + 0.5) / ss for i in range(ss)]
    out = bytearray(W * H * 4)
    for y in range(H):
        f = y / max(1, H - 1)
        base = [tc[k] + (bc_[k] - tc[k]) * f for k in range(3)]
        for x in range(W):
            corner = (x < r or x >= W - r) and (y < r or y >= H - r)
            edge = bd is not None and (corner or x < 2 or y < 2 or x >= W - 2 or y >= H - 2)
            in_g = gx0 <= x + 1 and x <= gx1 and gy0 <= y + 1 and y <= gy1
            if not (corner or edge or in_g):
                inside, gcount, bcount = n, 0, 0
            else:
                inside = gcount = bcount = 0
                for oy in offs:
                    py = y + oy
                    for ox in offs:
                        px = x + ox
                        if corner and not _in_rrect(px, py, 0, 0, W, H, r):
                            continue
                        inside += 1
                        if in_g and (_seg_dist(px, py, ax, ay, bx, by) <= hw
                                     or _seg_dist(px, py, bx, by, cx, cy) <= hw
                                     or (ux0 <= px <= ux1 and uy0 <= py <= uy1)):
                            gcount += 1
                        elif edge and not _in_rrect(px, py, 1, 1, W - 1, H - 1, max(0.0, r - 1)):
                            bcount += 1
            if not inside:
                continue
            col = base
            if bcount and bd:
                k = bcount / inside
                col = [col[i] + (bd[i] - col[i]) * k for i in range(3)]
            if gcount:
                k = gcount / inside
                col = [col[i] + (gc_[i] - col[i]) * k for i in range(3)]
            o = (y * W + x) * 4
            out[o] = int(col[0] + 0.5)
            out[o + 1] = int(col[1] + 0.5)
            out[o + 2] = int(col[2] + 0.5)
            out[o + 3] = int(255 * inside / n + 0.5)
    return _png(W, H, out)


# ============================================================================ small widgets
class Flyout(tk.Toplevel):
    """Dark rounded popup menu, like the Windows 11 / Windows Terminal flyouts."""

    def __init__(self, app, items, x, y, min_width=0, return_focus=None):
        super().__init__(app.root)
        self.app = app
        self.items = items
        self.return_focus = return_focus
        self._closed = False
        S = app.S
        self.withdraw()
        self.overrideredirect(True)
        self.rounded = IS_WIN
        outer = KEY if self.rounded else TH["fly_bg"]
        if self.rounded:
            try:
                self.attributes("-transparentcolor", KEY)
            except tk.TclError:
                self.rounded = False
                outer = TH["fly_bg"]
        self.configure(bg=outer)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        f = app.ui_font
        self.item_h, self.sep_h, self.pad = S(34), S(9), S(4)
        label_w = max([f.measure(it["label"]) for it in items if it] or [0])
        accel_w = max([f.measure(it.get("accel", "")) for it in items if it and it.get("accel")] or [0])
        self.w = max(int(min_width), S(44) + label_w + (S(40) + accel_w if accel_w else S(24)))
        self.h = 2 * self.pad + sum(self.item_h if it else self.sep_h for it in items)
        mx, my, mw, mh = app.monitor_area(work=True)
        x = max(mx + 4, min(int(x), mx + mw - self.w - 4))
        y = int(y)
        if y + self.h > my + mh - 4:
            y = max(my + 4, y - self.h - S(44))
        self.geometry("%dx%d+%d+%d" % (self.w, self.h, x, y))
        self.cv = tk.Canvas(self, width=self.w, height=self.h, bg=outer, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.slots = []
        yy = self.pad
        for it in items:
            hh = self.item_h if it else self.sep_h
            self.slots.append((yy, yy + hh))
            yy += hh
        self.hover = -1
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(-1))
        self.cv.bind("<ButtonRelease-1>", self._click)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Up>", lambda e: self._step(-1))
        self.bind("<Down>", lambda e: self._step(1))
        self.bind("<Return>", lambda e: self._activate(self.hover))
        self.bind("<FocusOut>", lambda e: app.root.after(80, self._check_focus))
        self._draw()
        self.deiconify()
        self.lift()
        app.root.after(15, self._grab_focus)

    def _grab_focus(self):
        if not self._closed:
            try:
                self.focus_force()
            except tk.TclError:
                pass

    def _check_focus(self):
        if self._closed:
            return
        try:
            f = self.focus_get()
        except (KeyError, tk.TclError):
            f = None
        if f is None or not str(f).startswith(str(self)):
            self.close(refocus=False)

    def _index_at(self, y):
        for i, (a, b) in enumerate(self.slots):
            if a <= y < b and self.items[i] and not self.items[i].get("info"):
                return i
        return -1

    def _motion(self, e):
        self._set_hover(self._index_at(e.y))

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self._draw()

    def _step(self, d):
        idxs = [i for i, it in enumerate(self.items) if it and not it.get("disabled") and not it.get("info")]
        if not idxs:
            return
        if self.hover not in idxs:
            self._set_hover(idxs[0] if d > 0 else idxs[-1])
        else:
            self._set_hover(idxs[(idxs.index(self.hover) + d) % len(idxs)])

    def _click(self, e):
        self._activate(self._index_at(e.y))

    def _activate(self, i):
        if not 0 <= i < len(self.items):
            return
        it = self.items[i]
        if not it or it.get("disabled") or it.get("info"):
            return
        cmd = it.get("command")
        self.close()
        if cmd:
            self.app.root.after_idle(cmd)

    def close(self, refocus=True):
        if self._closed:
            return
        self._closed = True
        self.app.on_flyout_closed(self)
        try:
            self.destroy()
        except tk.TclError:
            pass
        if refocus:
            target = self.return_focus
            try:
                if target is not None and target.winfo_exists():
                    target.focus_force()
                else:
                    self.app.focus_terminal(force=True)
            except tk.TclError:
                pass

    def _draw(self):
        cv, app = self.cv, self.app
        S = app.S
        cv.delete("all")
        w, h = self.w, self.h
        if self.rounded:
            cv.create_polygon(round_rect_pts(0, 0, w - 1, h - 1, S(8)), fill=TH["fly_bg"], outline=TH["fly_border"])
        else:
            cv.create_rectangle(0, 0, w - 1, h - 1, fill=TH["fly_bg"], outline=TH["fly_border"])
        for i, it in enumerate(self.items):
            y0, y1 = self.slots[i]
            mid = (y0 + y1) / 2.0
            if not it:
                cv.create_line(S(1), mid, w - S(1), mid, fill=TH["fly_border"])
                continue
            disabled = bool(it.get("disabled"))
            if i == self.hover and not disabled:
                cv.create_polygon(round_rect_pts(S(4), y0 + 1, w - S(5), y1 - 1, S(4)),
                                  fill=TH["fly_hover"], outline="")
            fg = TH["dim"] if disabled else TH["text"]
            ix = S(22)
            if it.get("image") is not None:
                cv.create_image(ix, mid, image=it["image"])
            elif it.get("glyph"):
                app.draw_glyph(cv, ix, mid, it["glyph"], 13, fg)
            elif it.get("checked"):
                app.draw_glyph(cv, ix, mid, "\ue73e", 12, TH["accent"])
            cv.create_text(S(44), mid, text=it["label"], anchor="w", font=app.ui_font, fill=fg)
            if it.get("accel"):
                cv.create_text(w - S(14), mid, text=it["accel"], anchor="e", font=app.ui_font, fill=TH["fly_sub"])


class ThinScrollbar(tk.Canvas):
    """Windows 11 style overlay scrollbar: a thin line that gets wider under the mouse."""

    def __init__(self, master, app, target, grips=True):
        self.app = app
        self.target = target
        self.grips = grips      # False outside the main window: its resize edges are not ours
        self.first, self.last = 0.0, 1.0
        self.hovering = False
        self.grab = None
        super().__init__(master, width=app.S(12), highlightthickness=0, bd=0, bg=master.cget("bg"))
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        if grips:
            self.bind("<Motion>", lambda e: app.grip_motion(e, self))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<MouseWheel>", lambda e: target.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        self.bind("<Button-4>", lambda e: target.yview_scroll(-3, "units"))
        self.bind("<Button-5>", lambda e: target.yview_scroll(3, "units"))

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.redraw()

    def _hover(self, on):
        self.hovering = on
        self.redraw()

    def _geom(self):
        S = self.app.S
        pad = S(4)
        track = max(1, self.winfo_height() - 2 * pad)
        y0, y1 = pad + self.first * track, pad + self.last * track
        minlen = S(28)
        if y1 - y0 < minlen:
            y0 = max(pad, min((y0 + y1 - minlen) / 2.0, pad + track - minlen))
            y1 = y0 + minlen
        return track, y0, y1

    def redraw(self):
        self.delete("all")
        if self.last - self.first >= 0.9999 or self.winfo_height() < 20:
            return
        S = self.app.S
        _, y0, y1 = self._geom()
        wide = self.hovering or self.grab is not None
        w = S(6) if wide else S(3)
        x = self.winfo_width() - S(6)
        self.create_line(x, y0 + w / 2.0, x, y1 - w / 2.0, width=w, capstyle="round",
                         fill=TH["sb_hover"] if wide else TH["sb"])

    def _press(self, e):
        if self.grips and self.app.grip_begin(e):
            return "break"
        if self.last - self.first >= 0.9999:
            return None
        _, y0, y1 = self._geom()
        if y0 <= e.y <= y1:
            self.grab = (e.y, self.first)
        else:
            self.target.yview_scroll(-1 if e.y < y0 else 1, "pages")
        self.redraw()
        return None

    def _drag(self, e):
        if (self.grips and self.app.grip_drag(e)) or self.grab is None:
            return
        track = self._geom()[0]
        y_start, f0 = self.grab
        self.target.yview_moveto(max(0.0, f0 + (e.y - y_start) / float(track)))

    def _release(self, e):
        if self.grips and self.app.grip_end(e):
            return
        self.grab = None
        self.redraw()


class CanvasControl(tk.Canvas):
    """Base for the small custom-drawn Windows 11 style controls."""

    def __init__(self, master, app, w, h, cursor="hand2"):
        self.app = app
        self.cw, self.ch = int(w), int(h)
        self.hovering = False
        self.pressed = False
        super().__init__(master, width=self.cw, height=self.ch, bg=master.cget("bg"),
                         highlightthickness=0, bd=0, cursor=cursor)
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))

    def _hover(self, on):
        self.hovering = on
        self.redraw()

    def redraw(self):
        pass

    def _click_press(self, e):
        self.pressed = True
        self.hovering = True
        self.redraw()

    def _click_release(self, e):
        # fire only if the mouse is still over the button (decided from the event position,
        # not from Enter/Leave events, which Tk can miss after a popup closes)
        inside = 0 <= e.x < self.cw and 0 <= e.y < self.ch
        fire = self.pressed and inside
        self.pressed = False
        self.hovering = inside
        self.redraw()
        if fire:
            self.command()


class GlyphButton(CanvasControl):
    def __init__(self, master, app, glyph, command, size=28, px=12):
        self.glyph, self.command, self.px = glyph, command, px
        super().__init__(master, app, app.S(size), app.S(size))
        self.bind("<ButtonPress-1>", self._click_press)
        self.bind("<ButtonRelease-1>", self._click_release)
        self.redraw()

    def redraw(self):
        self.delete("all")
        if self.hovering:
            self.create_polygon(round_rect_pts(1, 1, self.cw - 1, self.ch - 1, self.app.S(4)),
                                fill=TH["btn_press"] if self.pressed else TH["fly_hover"], outline="")
        self.app.draw_glyph(self, self.cw / 2.0, self.ch / 2.0, self.glyph, self.px, TH["text"])


class PushButton(CanvasControl):
    def __init__(self, master, app, label, command, accent=False):
        self.label, self.command, self.accent = label, command, accent
        super().__init__(master, app, app.ui_font.measure(label) + app.S(36), app.S(32))
        self.bind("<ButtonPress-1>", self._click_press)
        self.bind("<ButtonRelease-1>", self._click_release)
        self.redraw()

    def redraw(self):
        self.delete("all")
        if self.accent:
            fill = blend(TH["accent"], "#000000", 0.2 if self.pressed else (0.1 if self.hovering else 0))
            fg, outline = "#000000", fill
        else:
            fill = TH["ctl_hover"] if self.hovering else TH["ctl"]
            fg, outline = TH["text"], TH["ctl_border"]
        self.create_polygon(round_rect_pts(0, 0, self.cw - 1, self.ch - 1, self.app.S(4)), fill=fill, outline=outline)
        self.create_text(self.cw / 2.0, self.ch / 2.0, text=self.label, font=self.app.ui_font, fill=fg)


class ChoiceControl(CanvasControl):
    """A Windows 11 style combo box that opens a flyout."""

    def __init__(self, master, app, values, value, on_change, width=220):
        self.values, self.value, self.on_change = list(values), value, on_change
        super().__init__(master, app, app.S(width), app.S(32))
        self.bind("<ButtonRelease-1>", self._open)
        self.redraw()

    def redraw(self):
        self.delete("all")
        S = self.app.S
        self.create_polygon(round_rect_pts(0, 0, self.cw - 1, self.ch - 1, S(4)),
                            fill=TH["ctl_hover"] if self.hovering else TH["ctl"], outline=TH["ctl_border"])
        label = fit_text(self.app.ui_font, str(self.value), self.cw - S(44))
        self.create_text(S(11), self.ch / 2.0, text=label, anchor="w", font=self.app.ui_font, fill=TH["text"])
        self.app.draw_glyph(self, self.cw - S(17), self.ch / 2.0, "\ue70d", 10, TH["text2"])

    def _open(self, e=None):
        items = [{"label": v, "checked": v == self.value, "command": (lambda v=v: self._choose(v))}
                 for v in self.values]
        self.app.show_flyout(items, self.winfo_rootx(), self.winfo_rooty() + self.ch + self.app.S(2),
                             min_width=self.cw, return_focus=self)

    def _choose(self, v):
        self.value = v
        self.redraw()
        self.on_change(v)


class Stepper(CanvasControl):
    def __init__(self, master, app, value, lo, hi, on_change):
        self.value, self.lo, self.hi, self.on_change = int(value), lo, hi, on_change
        self.zone = 0
        super().__init__(master, app, app.S(132), app.S(32))
        self.bind("<Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._click)
        self.redraw()

    def _zone_at(self, x):
        S = self.app.S
        return -1 if x < S(40) else (1 if x > self.cw - S(40) else 0)

    def _motion(self, e):
        z = self._zone_at(e.x)
        if z != self.zone:
            self.zone = z
            self.redraw()

    def _click(self, e):
        z = self._zone_at(e.x)
        v = max(self.lo, min(self.hi, self.value + z))
        if z and v != self.value:
            self.value = v
            self.redraw()
            self.on_change(v)

    def set_value(self, v):
        self.value = int(v)
        self.redraw()

    def redraw(self):
        self.delete("all")
        S = self.app.S
        self.create_polygon(round_rect_pts(0, 0, self.cw - 1, self.ch - 1, S(4)), fill=TH["ctl"],
                            outline=TH["ctl_border"])
        if self.hovering and self.zone:
            x0 = 2 if self.zone < 0 else self.cw - S(40)
            self.create_polygon(round_rect_pts(x0, 2, x0 + S(38), self.ch - 3, S(3)), fill=TH["ctl_hover"], outline="")
        mid = self.ch / 2.0
        self.create_text(S(20), mid, text="\u2212", font=self.app.ui_font_md, fill=TH["text"])
        self.create_text(self.cw / 2.0, mid, text=str(self.value), font=self.app.ui_font_md, fill=TH["text"])
        self.create_text(self.cw - S(20), mid, text="+", font=self.app.ui_font_md, fill=TH["text"])


class Slider(CanvasControl):
    def __init__(self, master, app, value, lo, hi, on_change, suffix="%"):
        self.value, self.lo, self.hi, self.on_change, self.suffix = int(value), lo, hi, on_change, suffix
        super().__init__(master, app, app.S(250), app.S(32))
        self.bind("<ButtonPress-1>", lambda e: self._set_from(e.x))
        self.bind("<B1-Motion>", lambda e: self._set_from(e.x))
        self.bind("<ButtonRelease-1>", lambda e: self.on_change(self.value, True))
        self.redraw()

    def _track(self):
        S = self.app.S
        return S(12), self.cw - S(64)

    def _set_from(self, x):
        x0, x1 = self._track()
        t = min(1.0, max(0.0, (x - x0) / float(max(1, x1 - x0))))
        v = int(round(self.lo + t * (self.hi - self.lo)))
        if v != self.value:
            self.value = v
            self.redraw()
            self.on_change(v, False)

    def redraw(self):
        self.delete("all")
        S = self.app.S
        x0, x1 = self._track()
        cy = self.ch / 2.0
        tx = x0 + (self.value - self.lo) / float(max(1, self.hi - self.lo)) * (x1 - x0)
        self.create_line(x0, cy, x1, cy, width=S(4), fill="#9A9A9A", capstyle="round")
        self.create_line(x0, cy, tx, cy, width=S(4), fill=TH["accent"], capstyle="round")
        r = S(10)
        self.create_oval(tx - r, cy - r, tx + r, cy + r, fill="#454545", outline="#5A5A5A")
        ri = S(7) if self.hovering else S(5)
        self.create_oval(tx - ri, cy - ri, tx + ri, cy + ri, fill=TH["accent"], outline="")
        self.create_text(self.cw - S(4), cy, text="%d%s" % (self.value, self.suffix), anchor="e",
                         font=self.app.ui_font, fill=TH["text"])


class Toggle(CanvasControl):
    def __init__(self, master, app, value, on_change):
        self.value, self.on_change = bool(value), on_change
        super().__init__(master, app, app.S(96), app.S(28))
        self.bind("<ButtonRelease-1>", lambda e: self._flip())
        self.redraw()

    def _flip(self):
        self.value = not self.value
        self.redraw()
        self.on_change(self.value)

    def redraw(self):
        self.delete("all")
        S = self.app.S
        cy = self.ch / 2.0
        pw, ph = S(40), S(20)
        x1 = self.cw - S(2)
        x0 = x1 - pw
        self.create_text(x0 - S(12), cy, text="On" if self.value else "Off", anchor="e",
                         font=self.app.ui_font, fill=TH["text"])
        a, b = x0 + ph / 2.0, x1 - ph / 2.0
        if self.value:
            self.create_line(a, cy, b, cy, width=ph, capstyle="round", fill=TH["accent"])
            kx, kr, kfill = b, S(6), "#000000"
        else:
            self.create_line(a, cy, b, cy, width=ph, capstyle="round", fill="#9A9A9A")
            self.create_line(a, cy, b, cy, width=ph - 2, capstyle="round", fill=self.cget("bg"))
            kx, kr, kfill = a, S(5), "#D0D0D0"
        if self.hovering:
            kr += 1
        self.create_oval(kx - kr, cy - kr, kx + kr, cy + kr, fill=kfill, outline="")


class FindBar(tk.Frame):
    """Search box in the top-right corner of a tab (Ctrl+Shift+F)."""

    def __init__(self, view):
        app = view.app
        S = app.S
        super().__init__(view, bg=TH["fly_bg"], highlightthickness=1, bd=0,
                         highlightbackground=TH["fly_border"], highlightcolor=TH["fly_border"])
        self.view, self.app = view, app
        self.var = tk.StringVar(self)
        self.entry = tk.Entry(self, textvariable=self.var, width=26, bg=TH["entry_bg"], fg=TH["text"],
                              insertbackground=TH["text"], relief="flat", bd=0, font=app.ui_font_md,
                              highlightthickness=1, highlightbackground="#454545",
                              highlightcolor=TH["accent"])
        self.entry.pack(side="left", padx=(S(8), S(6)), pady=S(7), ipady=S(4), ipadx=S(4))
        self.info = tk.Label(self, text="", width=9, bg=TH["fly_bg"], fg=TH["fly_sub"], font=app.ui_font_small)
        self.info.pack(side="left")
        for glyph, cmd in (("\ue70e", lambda: self.step(-1)), ("\ue70d", lambda: self.step(1)),
                           ("\ue711", self.hide)):
            GlyphButton(self, app, glyph, cmd, size=28, px=11).pack(side="left", padx=(0, S(4)))
        self.matches = []
        self.cur = -1
        self.var.trace_add("write", lambda *a: self.search())
        self.entry.bind("<Return>", lambda e: self.step(-1))
        self.entry.bind("<KP_Enter>", lambda e: self.step(-1))
        self.entry.bind("<Shift-Return>", lambda e: self.step(1))
        self.entry.bind("<Escape>", lambda e: self.hide())

    def show(self):
        S = self.app.S
        self.place(relx=1.0, x=-S(24), y=S(8), anchor="ne")
        self.lift()
        self.entry.focus_set()
        self.entry.select_range(0, "end")
        self.search()

    def hide(self):
        t = self.view.text
        t.tag_remove("found", "1.0", "end")
        t.tag_remove("foundcur", "1.0", "end")
        self.place_forget()
        self.view.scroll_to_bottom()
        t.focus_set()

    def search(self):
        t = self.view.text
        t.tag_remove("found", "1.0", "end")
        t.tag_remove("foundcur", "1.0", "end")
        self.matches = []
        pat = self.var.get()
        if pat:
            count = tk.IntVar(self)
            idx = "1.0"
            while len(self.matches) < 5000:
                pos = t.search(pat, idx, stopindex="end", nocase=True, count=count)
                if not pos:
                    break
                end = "%s+%dc" % (pos, max(1, count.get()))
                t.tag_add("found", pos, end)
                self.matches.append((pos, end))
                idx = end
        self.cur = len(self.matches)
        self.step(-1)

    def step(self, d):
        t = self.view.text
        t.tag_remove("foundcur", "1.0", "end")
        if not self.matches:
            self.info.configure(text="No results" if self.var.get() else "")
            return
        self.cur = (self.cur + d) % len(self.matches)
        a, b = self.matches[self.cur]
        t.tag_add("foundcur", a, b)
        t.see(a)
        self.info.configure(text="%d / %d" % (self.cur + 1, len(self.matches)))


# ============================================================================ terminal view
class TerminalView(tk.Frame):
    """One tab's terminal area: a tk.Text showing the emulated screen + scrollback."""

    def __init__(self, master, app, session):
        self.app, self.session = app, session
        S = app.S
        sch = session.scheme
        super().__init__(master, bg=sch["background"], bd=0, highlightthickness=0)
        pad = S(int(app.settings.num("padding", 0, 40)))
        t = tk.Text(self, wrap="none", bd=0, highlightthickness=0, padx=0, pady=0, undo=False,
                    font=app.term_font, width=1, height=1, cursor="xterm", exportselection=False,
                    insertwidth=max(2, S(2)), insertofftime=530, insertontime=530)
        self.text = t
        try:
            t.configure(insertunfocussed="hollow")
        except tk.TclError:
            pass
        self.sb = ThinScrollbar(self, app, t)
        t.configure(yscrollcommand=self.sb.set)
        t.grid(row=0, column=0, sticky="nsew", padx=(pad, 0), pady=(pad, 0))
        self.sb.grid(row=0, column=1, sticky="ns")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        t.tag_configure("cursor_ul", underline=True)
        t.tag_configure("found", background="#6B5500")
        t.tag_configure("foundcur", background="#F9F1A5", foreground="#0C0C0C")
        for tag in ("found", "foundcur", "cursor_ul"):
            t.tag_raise(tag)
        self.renderer = Renderer(t, session.screen, sch, app.term_font_italic, app.history_max)
        self.find = None
        self._resize_job = None
        self._last_state = None
        self._cursor_cfg = None
        self.apply_scheme(sch)
        t.bind("<Key>", session.on_key)
        t.bind("<Configure>", self._on_configure)
        t.bind("<ButtonRelease-1>", lambda e: app.root.after_idle(self.place_cursor), add="+")
        t.bind("<Button-3>", self._right_click)
        t.bind("<ButtonRelease-2>", self._middle_click)
        t.bind("<MouseWheel>", self._wheel)
        t.bind("<Shift-MouseWheel>", self._wheel)
        t.bind("<Control-MouseWheel>", lambda e: self._zoom(e.delta > 0))
        t.bind("<Control-Shift-MouseWheel>", lambda e: self._fade(e.delta > 0))
        t.bind("<Button-4>", lambda e: self._wheel_x11(e, True))
        t.bind("<Button-5>", lambda e: self._wheel_x11(e, False))
        t.bind("<FocusIn>", lambda e: session.focus_changed(True))
        t.bind("<FocusOut>", lambda e: session.focus_changed(False))
        app.attach_grip(self)

    # ---- colours / size
    def apply_scheme(self, sch):
        bg, fg = sch["background"], sch["foreground"]
        sel = sch.get("selectionBackground") or blend(bg, "#FFFFFF", 0.28)
        self.configure(bg=bg)
        self.sb.configure(bg=bg)
        t = self.text
        t.configure(bg=bg, fg=fg, insertbackground=sch.get("cursorColor", fg),
                    selectbackground=sel, inactiveselectbackground=sel)
        try:
            t.configure(selectforeground="")     # keep the text colours inside the selection
        except tk.TclError:
            t.configure(selectforeground=fg)
        self.renderer.set_scheme(sch)

    def measure_grid(self):
        t = self.text
        w, h = t.winfo_width(), t.winfo_height()
        if w < 20 or h < 10:
            return None
        return max(10, int(w / self.app.cell_w)), max(3, int(h / self.app.cell_h))

    def _on_configure(self, e):
        if self._resize_job is not None:
            self.app.root.after_cancel(self._resize_job)
        self._resize_job = self.app.root.after(40, self.apply_size)

    def apply_size(self):
        self._resize_job = None
        if self.session.closed:
            return
        g = self.measure_grid()
        if g:
            self.session.resize(*g)

    def close(self):
        if self._resize_job is not None:
            try:
                self.app.root.after_cancel(self._resize_job)
            except tk.TclError:
                pass
            self._resize_job = None
        try:
            self.destroy()
        except tk.TclError:
            pass

    # ---- painting
    def paint(self, force=False):
        scr = self.session.screen
        state = (scr.cx, scr.cy, scr.cursor_visible, scr.cursor_style)
        if not (force or scr.all_dirty or scr.dirty or scr.history or scr.clear_history
                or state != self._last_state):
            return False
        follow = self.is_at_bottom()
        self.renderer.render(force)
        self.place_cursor()
        if follow:
            self.text.yview_moveto(1.0)
        if self.text.xview()[0] > 0:
            self.text.xview_moveto(0)
        self._last_state = state
        return True

    def cursor_shape(self):
        style = self.session.screen.cursor_style
        if style in (1, 2):
            return "filledBox"
        if style in (3, 4):
            return "underscore"
        if style in (5, 6):
            return "bar"
        return str(self.app.settings["cursorShape"])

    def place_cursor(self):
        if self.session.closed:
            return
        scr, t = self.session.screen, self.text
        idx = self.renderer.cursor_index()
        shape = self.cursor_shape()
        t.tag_remove("cursor_ul", "1.0", "end")
        if shape == "underscore":
            cfg = (0, False)
            if scr.cursor_visible:
                t.tag_add("cursor_ul", idx)
        else:
            cfg = (530 if scr.cursor_visible else 0, shape == "filledBox")
        t.mark_set("insert", idx)
        if cfg != self._cursor_cfg:
            self._cursor_cfg = cfg
            t.configure(insertontime=cfg[0], blockcursor=cfg[1])

    # ---- scrolling
    def is_at_bottom(self):
        t = self.text
        h = t.winfo_height()
        if h <= 1:
            return True
        last_visible = int(t.index("@0,%d" % (h - 1)).split(".")[0])
        total = int(t.index("end-1c").split(".")[0])
        return last_visible >= total

    def scroll_to_bottom(self):
        self.text.yview_moveto(1.0)

    def scroll(self, n, what="units"):
        self.text.yview_scroll(n, what)

    def _wheel(self, e):
        scr = self.session.screen
        if scr.in_alt and not scr.mouse_mode:     # full-screen apps (less, vim): send arrows
            up = e.delta > 0
            key = "A" if up else "B"
            self.session.send_input((("\x1bO" if scr.app_cursor else "\x1b[") + key) * 3)
            return "break"
        if e.state & 0x0001:                     # Shift+wheel: still scroll vertically
            self.text.yview_scroll(-3 if e.delta > 0 else 3, "units")
            return "break"
        return None                              # let tk.Text scroll

    def _wheel_x11(self, e, up):
        if e.state & 0x0004:
            return self._zoom(up)
        scr = self.session.screen
        if scr.in_alt and not scr.mouse_mode:
            self.session.send_input((("\x1bO" if scr.app_cursor else "\x1b[") + ("A" if up else "B")) * 3)
        else:
            self.text.yview_scroll(-3 if up else 3, "units")
        return "break"

    def _zoom(self, up):
        self.app.change_font_size(1 if up else -1)
        return "break"

    def _fade(self, up):
        self.app.change_opacity(5 if up else -5)
        return "break"

    # ---- selection / clipboard
    def has_selection(self):
        return bool(self.text.tag_ranges("sel"))

    def clear_selection(self):
        self.text.tag_remove("sel", "1.0", "end")

    def select_all(self):
        self.text.tag_add("sel", "1.0", "end-1c")

    def copy_selection(self):
        txt = self.renderer.selection_text()
        if txt:
            self.app.root.clipboard_clear()
            self.app.root.clipboard_append(txt)
        return bool(txt)

    def _right_click(self, e):
        if self.has_selection():
            self.copy_selection()
            self.clear_selection()
        else:
            self.session.paste()
        return "break"

    def _middle_click(self, e):
        self.session.paste()
        return "break"

    def open_find(self):
        if self.find is None:
            self.find = FindBar(self)
        self.find.show()


# ============================================================================ title bar with tabs
class TitleBar(tk.Canvas):
    """The Windows 11 style tab row: tabs, + and v buttons, and the window caption buttons."""

    def __init__(self, master, app):
        self.app = app
        self.bar_h = app.S(40)
        super().__init__(master, height=self.bar_h, highlightthickness=0, bd=0,
                         bg=KEY if app.rounded else TH["tabrow"])
        self.hover = None
        self.pressed = None
        self.hits = []
        self.tab_x0, self.tab_w = 0, 1
        self.dropdown_rect = (0, 0, 0, 0)
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._b1_motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Double-Button-1>", self._double)
        self.bind("<ButtonRelease-2>", self._middle)
        self.bind("<ButtonRelease-3>", self._right)

    def _hit(self, x, y):
        for x0, y0, x1, y1, kind, payload in self.hits:
            if x0 <= x < x1 and y0 <= y < y1:
                return kind, payload
        return None

    def _motion(self, e):
        zone = self.app.grip_motion(e, self)
        hv = None if zone else self._hit(e.x, e.y)
        if hv != self.hover:
            self.hover = hv
            self.redraw()

    def _leave(self, e):
        try:
            self.configure(cursor="")
        except tk.TclError:
            pass
        if self.hover is not None and self.pressed is None:
            self.hover = None
            self.redraw()

    def _press(self, e):
        if self.app.grip_begin(e):
            return
        h = self._hit(e.x, e.y)
        self.pressed = h
        if h is None:
            self.app.drag_begin(e)
        elif h[0] == "tab":
            self.app.select_session(h[1])
        self.redraw()

    def _b1_motion(self, e):
        if self.app.grip_drag(e):
            return
        p = self.pressed
        if p is None:
            self.app.drag_move(e)
        elif p[0] == "tab" and len(self.app.sessions) > 1:
            idx = int((e.x - self.tab_x0) // max(1, self.tab_w))
            self.app.move_session(p[1], max(0, min(len(self.app.sessions) - 1, idx)))
        else:
            hv = self._hit(e.x, e.y)
            if hv != self.hover:
                self.hover = hv
                self.redraw()

    def _release(self, e):
        if self.app.grip_end(e):
            return
        p, self.pressed = self.pressed, None
        if p is None:
            self.app.drag_end(e)
        elif self._hit(e.x, e.y) == p:
            kind, payload = p
            if kind == "tabclose":
                self.app.close_session(payload)
            elif kind == "new":
                self.app.new_tab()
            elif kind == "dropdown":
                self.app.toggle_dropdown()
            elif kind == "min":
                self.app.minimize()
            elif kind == "max":
                self.app.toggle_maximize()
            elif kind == "close":
                self.app.quit()
        self.hover = self._hit(e.x, e.y)
        self.redraw()

    def _double(self, e):
        if self._hit(e.x, e.y) is None and self.app.custom_chrome:
            self.app.toggle_maximize()

    def _middle(self, e):
        h = self._hit(e.x, e.y)
        if h and h[0] in ("tab", "tabclose"):
            self.app.close_session(h[1])

    def _right(self, e):
        h = self._hit(e.x, e.y)
        if h and h[0] in ("tab", "tabclose"):
            self.app.tab_menu(h[1], e.x_root, e.y_root)

    def redraw(self):
        self.delete("all")
        self.hits = []
        app = self.app
        S = app.S
        W, H = self.winfo_width(), self.bar_h
        if W < 20:
            return
        framed = app.custom_chrome and not app.maximized and not app.fullscreen
        r = S(8) if (app.rounded and framed) else 0
        if r:
            self.create_polygon(top_round_pts(0, 0, W - 1, H, r), fill=TH["tabrow"], outline="")
        else:
            self.create_rectangle(0, 0, W, H, fill=TH["tabrow"], width=0)
        hover_kind = self.hover[0] if self.hover else None
        right = W
        if app.custom_chrome:
            bw = S(46)
            for kind, glyph in (("close", "\ue8bb"), ("max", "\ue923" if app.maximized else "\ue922"),
                                ("min", "\ue921")):
                x0, x1 = right - bw, right
                hv = hover_kind == kind
                down = hv and self.pressed is not None and self.pressed[0] == kind
                fg = TH["text"] if app.window_active else TH["dim"]
                if kind == "close" and hv:
                    fill = TH["close_press"] if down else TH["close_hover"]
                    if r:
                        pts = [x0, 0] + arc_pts(x1 - 1 - r, r, r, 270, 360) + [x1 - 1, H, x0, H]
                        self.create_polygon(pts, fill=fill, outline="")
                    else:
                        self.create_rectangle(x0, 0, x1, H, fill=fill, width=0)
                    fg = "#FFFFFF"
                elif hv:
                    self.create_rectangle(x0, 0, x1, H, fill=TH["btn_press"] if down else TH["btn_hover"], width=0)
                app.draw_glyph(self, (x0 + x1) / 2.0, H / 2.0, glyph, 10, fg)
                self.hits.append((x0, 0, x1, H, kind, None))
                right = x0
        # tabs
        sessions = app.sessions
        n = max(1, len(sessions))
        left = S(8)
        reserve = S(46) if app.custom_chrome else S(8)       # keep an area to drag the window
        avail = right - left - S(72) - reserve
        tw = int(max(S(48), min(S(240), avail / float(n))))
        self.tab_x0, self.tab_w = left, tw
        y0, y1 = S(8), H
        cy = (y0 + y1) / 2.0
        cur = app.current
        hovered = self.hover[1] if self.hover and self.hover[0] in ("tab", "tabclose") else None
        x = left
        for i, s in enumerate(sessions):
            sel, hov = s is cur, s is hovered
            if sel:
                base = s.scheme["background"]
                self.create_polygon(tab_pts(x, y0, x + tw, y1, S(8), S(6)), fill=base, outline="")
            elif hov:
                base = TH["tab_hover"]
                self.create_polygon(round_rect_pts(x + S(2), y0 + S(1), x + tw - S(2), y1 - S(4), S(6)),
                                    fill=base, outline="")
            else:
                base = TH["tabrow"]
                nxt = sessions[i + 1] if i + 1 < len(sessions) else None
                if nxt is not None and nxt is not cur and nxt is not hovered:
                    self.create_line(x + tw, y0 + S(9), x + tw, y1 - S(9), fill=TH["sep"])
            ix = x + S(12)
            img = app.profile_icon(s.profile)
            show_close = tw >= S(100) or sel
            if tw >= S(64) or sel:
                self.create_image(ix, cy, image=img, anchor="w")
                tx = ix + S(16) + S(9)
            else:
                tx = x + S(8)
            maxw = x + tw - tx - (S(34) if show_close else S(8))
            title = fit_text(app.ui_font, s.display_title(), maxw)
            self.create_text(tx, cy, text=title, anchor="w", font=app.ui_font,
                             fill=TH["text"] if sel else TH["text2"])
            if show_close:
                bx = x + tw - S(20)
                chv = hover_kind == "tabclose" and hovered is s
                if chv:
                    self.create_polygon(round_rect_pts(bx - S(12), cy - S(12), bx + S(12), cy + S(12), S(4)),
                                        fill=blend(base, "#FFFFFF", 0.12), outline="")
                app.draw_glyph(self, bx, cy, "\ue8bb", 9, TH["text"] if (sel or chv) else TH["text2"])
                self.hits.append((bx - S(12), cy - S(12), bx + S(12), cy + S(12), "tabclose", s))
            self.hits.append((x, y0, x + tw, y1, "tab", s))
            x += tw
        # "+" and "v" buttons
        bx = x + S(6)
        for kind, glyph, bw, px in (("new", "\ue710", S(38), 12), ("dropdown", "\ue70d", S(30), 10)):
            if hover_kind == kind:
                down = self.pressed is not None and self.pressed[0] == kind
                self.create_polygon(round_rect_pts(bx + S(2), y0 + S(2), bx + bw - S(2), y1 - S(6), S(4)),
                                    fill=TH["btn_press"] if down else TH["btn_hover"], outline="")
            app.draw_glyph(self, bx + bw / 2.0, cy - S(2), glyph, px, TH["text"])
            self.hits.append((bx, y0, bx + bw, y1, kind, None))
            if kind == "dropdown":
                self.dropdown_rect = (bx, y0, bx + bw, y1)
            bx += bw
        if framed:
            if r:
                self.create_line(top_round_pts(0, 0, W - 1, H, r), fill=TH["border"])
            else:
                self.create_line(0, H, 0, 0, W - 1, 0, W - 1, H, fill=TH["border"])


# ============================================================================ settings window
class SettingsWindow(tk.Toplevel):
    def __init__(self, app, place=None, scroll=0.0):
        super().__init__(app.root)
        self.app = app
        S = app.S
        st = app.settings
        self.title("Settings - " + APP_NAME)
        self.configure(bg=TH["win_bg"])
        self.withdraw()               # shown once it has its final size (see the end)
        self.minsize(S(520), S(300))
        app.set_icon(self)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        tk.Label(self, text="Settings", font=app.font_title, bg=TH["win_bg"], fg=TH["text"],
                 anchor="w").pack(side="top", fill="x", padx=S(28), pady=(S(14), S(8)))
        # the buttons are packed at the bottom first, so they stay visible on small screens
        tk.Label(self, text="Version %s  •  %s" % (VERSION, SETTINGS_PATH), bg=TH["win_bg"], fg=TH["dim"],
                 font=app.ui_font_small, anchor="w").pack(side="bottom", fill="x", padx=S(28), pady=(0, S(10)))
        footer = tk.Frame(self, bg=TH["win_bg"])
        footer.pack(side="bottom", fill="x", padx=S(28), pady=S(12))
        PushButton(footer, app, "Done", self.close, accent=True).pack(side="right")
        PushButton(footer, app, "Open settings.json", app.open_settings_file).pack(side="left")
        self.keys_btn = PushButton(footer, app, "Keyboard shortcuts", self._shortcuts)
        self.keys_btn.pack(side="left", padx=S(8))
        # the rows scroll, so none is cut off on a small or high-DPI screen
        area = tk.Frame(self, bg=TH["win_bg"])
        area.pack(side="top", fill="both", expand=True, padx=(S(28), S(16)))
        self.canvas = cv = tk.Canvas(area, bg=TH["win_bg"], highlightthickness=0, bd=0, yscrollincrement=S(24))
        self.sb = ThinScrollbar(area, app, cv, grips=False)
        cv.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self.body = body = tk.Frame(cv, bg=TH["win_bg"])
        self._body_item = cv.create_window(0, 0, window=body, anchor="nw")
        body.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(self._body_item, width=e.width))
        self.bind("<MouseWheel>", self._wheel)       # the wheel scrolls anywhere in the window
        self.bind("<Button-4>", self._wheel)
        self.bind("<Button-5>", self._wheel)
        names = [p["name"] for p in app.profiles]
        cur_prof = st["defaultProfile"] if st["defaultProfile"] in names else names[0]
        shapes = {"bar": "Bar", "filledBox": "Filled box", "underscore": "Underscore"}
        rev = {v: k for k, v in shapes.items()}
        self._row(body, "Default profile", "Opens with the + button and Ctrl+Shift+T.",
                  lambda p: ChoiceControl(p, app, names, cur_prof,
                                          lambda v: app.set_setting("defaultProfile", v, apply=False)))
        self._row(body, "Color scheme", "Hacker Green, Matrix, Amber CRT, Cyber Blue, Red Team - or the "
                  "classic Windows colours.",
                  lambda p: ChoiceControl(p, app, list(SCHEMES), st["colorScheme"],
                                          lambda v: app.set_setting("colorScheme", v)))
        self._row(body, "Hacker prompt in cmd", "┌──(you@pc)-[folder] prompt, like Kali Linux. "
                  "Used by new Command Prompt tabs.",
                  lambda p: Toggle(p, app, bool(st["hackerPrompt"]),
                                   lambda v: app.set_setting("hackerPrompt", v, apply=False)))
        self._row(body, "Font face", "Cascadia Mono is the Windows 11 font (Consolas if missing).",
                  lambda p: ChoiceControl(p, app, app.mono_font_choices(), app.term_font.actual("family"),
                                          lambda v: app.set_setting("fontFace", v)))
        self.size_ctl = None

        def make_size(p):
            self.size_ctl = Stepper(p, app, int(st.num("fontSize", 6, 48)), 6, 48,
                                    lambda v: app.set_setting("fontSize", v))
            return self.size_ctl
        self._row(body, "Font size", "Also Ctrl + mouse wheel, Ctrl+= and Ctrl+-.", make_size)
        self._row(body, "Cursor shape", "How the text cursor looks.",
                  lambda p: ChoiceControl(p, app, list(shapes.values()),
                                          shapes.get(str(st["cursorShape"]), "Bar"),
                                          lambda v: app.set_setting("cursorShape", rev.get(v, "bar"))))
        self._row(body, "Window opacity", "See-through window. Also Ctrl+Shift + mouse wheel.",
                  lambda p: Slider(p, app, int(st.num("opacity", 20, 100)), 20, 100,
                                   lambda v, final: app.set_setting("opacity", v, save=final)))
        if IS_WIN:
            self._row(body, "Windows 11 title bar", "Tabs in the title bar + rounded corners (after restart).",
                      lambda p: Toggle(p, app, bool(st["useCustomTitleBar"]),
                                       lambda v: app.set_setting("useCustomTitleBar", v, apply=False)))
        # size the window to its content, but never larger than the screen (high-DPI laptops)
        self.update_idletasks()
        cv.configure(width=body.winfo_reqwidth(), height=body.winfo_reqheight())
        self.update_idletasks()
        mx, my, mw, mh = app.monitor_area(work=True)
        w = min(max(S(620), self.winfo_reqwidth()), mw - S(24))
        h = min(self.winfo_reqheight(), mh - S(60))      # leave room for the title bar
        x = mx + max(0, (mw - w) // 2)
        y = my + max(S(8), (mh - h - S(32)) // 2)
        if place:                                   # rebuilt after a theme change: stay put
            x = max(mx, min(place[0], mx + mw - w))
            y = max(my, min(place[1], my + mh - h - S(32)))
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))
        dark_title_bar(self)          # while still hidden - see dark_title_bar
        self.deiconify()
        self.lift()
        self.focus_force()
        if scroll:                    # rebuilt after a theme change: keep the scroll position
            def restore():
                try:
                    if cv.winfo_exists():
                        cv.yview_moveto(scroll)
                except tk.TclError:
                    pass
            app.root.after(30, restore)

    def _wheel(self, e):
        if e.widget is self.sb:       # the scrollbar scrolls by itself
            return
        first, last = self.canvas.yview()
        if last - first >= 0.9999:   # everything fits
            return
        num = getattr(e, "num", None)
        down = num == 5 if num in (4, 5) else e.delta < 0
        self.canvas.yview_scroll(3 if down else -3, "units")

    def rebuild(self):
        """Recreate the window in the new theme colours, at the same place."""
        place = None
        m = re.match(r"\d+x\d+\+(-?\d+)\+(-?\d+)", str(self.geometry()))
        if m:
            place = (int(m.group(1)), int(m.group(2)))
        scroll = self.canvas.yview()[0]
        app = self.app
        app.settings_win = None
        try:
            self.destroy()
        except tk.TclError:
            pass
        app.settings_win = SettingsWindow(app, place, scroll)

    def _row(self, parent, title, desc, make_control):
        S = self.app.S
        card = tk.Frame(parent, bg=TH["card"], highlightthickness=1, highlightbackground=TH["card_border"],
                        highlightcolor=TH["card_border"])
        card.pack(fill="x", pady=(0, S(4)))
        ctl = make_control(card)
        ctl.pack(side="right", padx=S(16), pady=S(9))
        left = tk.Frame(card, bg=TH["card"])
        left.pack(side="left", fill="x", expand=True, padx=S(16), pady=S(8))
        tk.Label(left, text=title, font=self.app.ui_font_md, bg=TH["card"], fg=TH["text"], anchor="w").pack(fill="x")
        if desc:
            tk.Label(left, text=desc, font=self.app.ui_font_small, bg=TH["card"], fg=TH["dim"], anchor="w",
                     justify="left", wraplength=S(300)).pack(fill="x")

    def _shortcuts(self):
        rows = [("New tab", "Ctrl+Shift+T"), ("Close tab", "Ctrl+Shift+W"), ("Duplicate tab", "Ctrl+Shift+D"),
                ("New tab with profile 1-9", "Ctrl+Shift+1..9"), ("Go to tab 1-9", "Ctrl+Alt+1..9"),
                ("Next / previous tab", "Ctrl+Tab / Ctrl+Shift+Tab"), ("Copy selection", "Ctrl+C"),
                ("Paste", "Ctrl+V"), ("Find", "Ctrl+Shift+F"), ("Settings", "Ctrl+,"),
                ("Font size", "Ctrl+= / Ctrl+- / Ctrl+0"), ("Window opacity", "Ctrl+Shift+Wheel"),
                ("Full screen", "F11 / Alt+Enter"), ("Scroll", "Shift+PgUp / PgDn"),
                ("New window", "Ctrl+Shift+N")]
        items = [{"label": a, "accel": b, "info": True} for a, b in rows]
        b = self.keys_btn
        self.app.show_flyout(items, b.winfo_rootx(), b.winfo_rooty() - self.app.S(4), return_focus=self)

    def close(self):
        self.app.settings.save()
        self.app.settings_win = None
        try:
            self.destroy()
        except tk.TclError:
            pass
        self.app.focus_terminal()


# ============================================================================ session (= one tab)
class Session:
    def __init__(self, app, profile, cwd=None):
        self.app = app
        self.profile = profile
        self.scheme = app.scheme_for(profile)
        cwd = cwd or profile.get("startingDirectory") or app.start_dir
        self.cwd = os.path.expandvars(os.path.expanduser(cwd))
        self.title = ""
        self.closed = False
        self.exited = False
        self.backend = None
        self.wq = None
        self.gen = 0
        self.linebuf = ""
        self.expect_echo = None
        self.last_render = 0.0
        cols, rows = app.default_grid()
        self.screen = Screen(cols, rows, app.history_max)
        self.screen.color_query = self._color_query
        self.q = queue.SimpleQueue()
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.view = TerminalView(app.content, app, self)
        self.view.grid(row=0, column=0, sticky="nsew")
        self.start()

    # ---- process
    def start(self):
        self.gen += 1
        gen = self.gen
        g = self.view.measure_grid()
        if g:
            self.screen.resize(*g)
        scr = self.screen
        self.exited = False
        self.linebuf = ""
        self.expect_echo = None
        try:
            be, warning = create_backend(self.profile["commandline"], scr.cols, scr.rows, self.cwd,
                                         self.app.child_env(self.profile))
        except Exception as e:
            log("could not start %r: %r" % (self.profile.get("commandline"), e))
            scr.feed("\x1b[91m[error] could not start %s\r\n%s\x1b[0m\r\n" % (self.profile.get("commandline"), e))
            self.exited = True
            scr.feed("Press Enter to try again, or Ctrl+D to close this tab.\r\n")
            return
        if warning:
            scr.feed("\x1b[93m[%s]\x1b[0m\r\n" % warning)
        self.backend = be
        self.decoder = codecs.getincrementaldecoder(be.encoding)("replace")
        self.wq = queue.SimpleQueue()
        threading.Thread(target=self._reader, args=(be, gen), daemon=True).start()
        threading.Thread(target=self._writer, args=(be, self.wq), daemon=True).start()

    def _reader(self, be, gen):
        try:
            while True:
                data = be.read()
                if not data:
                    break
                self.q.put((gen, data))
        except Exception as e:
            log("reader: %r" % (e,))
        code = None
        try:
            code = be.wait()
        except Exception:
            pass
        try:
            be.close()
        except Exception:
            pass
        self.q.put((gen, ("exit", code)))

    @staticmethod
    def _writer(be, q):
        while True:
            data = q.get()
            if data is None:
                break
            try:
                be.write(data)
            except Exception as e:
                log("writer: %r" % (e,))
                break

    def pump(self, budget=1 << 19):
        """Move output from the reader thread into the screen (runs on the Tk thread)."""
        chunks, size, ended = [], 0, None
        while size < budget:
            try:
                gen, item = self.q.get_nowait()
            except queue.Empty:
                break
            if gen != self.gen:
                continue
            if isinstance(item, tuple):
                ended = item
                break
            chunks.append(item)
            size += len(item)
        if chunks:
            text = self.decoder.decode(b"".join(chunks))
            if self.expect_echo is not None:
                text = self._strip_echo(text)
            scr = self.screen
            scr.feed(text)
            if scr.responses:
                self.send_raw(to_utf8("".join(scr.responses)))
                scr.responses = []
            if scr.title_changed:
                scr.title_changed = False
                self.title = scr.title
                self.app.on_title_changed(self)
            if scr.bell:
                scr.bell = False
                self.app.ring_bell()
        if ended:
            self._on_exit(ended[1])
        return bool(chunks)

    def _on_exit(self, code):
        self.exited = True
        if self.wq is not None:
            self.wq.put(None)
            self.wq = None
        self.backend = None
        policy = str(self.app.settings["closeOnExit"])
        if policy == "always" or (policy == "graceful" and code == 0):
            self.app.close_session(self)
            return
        code_txt = "?" if code is None else "%d (0x%08x)" % (code, code & 0xFFFFFFFF)
        self.screen.feed("\x1b[0m\r\n[process exited with code %s]\r\n"
                         "Press Enter to restart, or Ctrl+D to close this tab.\r\n" % code_txt)

    def restart(self):
        self.screen.push_screen_to_history()
        self.view.paint(force=True)
        self.start()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.gen += 1
        if self.wq is not None:
            self.wq.put(None)
            self.wq = None
        be, self.backend = self.backend, None
        closer = None
        if be is not None:
            try:
                closer = be.kill()
            except Exception:
                pass
        self.view.close()
        return closer

    # ---- input
    def on_key(self, e):
        try:
            if self.app.handle_shortcut(e, self):
                return "break"
            if self.exited:
                if e.keysym in ("Return", "KP_Enter"):
                    self.restart()
                elif e.state & _CTRL and e.keysym.lower() == "d":
                    self.app.close_session(self)
                return "break"
            data = key_to_vt(e, self.screen.app_cursor)
            if data:
                self.view.clear_selection()
                self.view.scroll_to_bottom()
                self.send_input(data)
        except Exception:
            self.app.report_error(*sys.exc_info())
        return "break"

    def send_input(self, text):
        be = self.backend
        if be is None or self.exited:
            return
        if be.local_echo:
            self._local_input(text)
        else:
            self.send_raw(to_utf8(text))

    def send_raw(self, data):
        if self.wq is not None and data:
            self.wq.put(data)

    def paste(self):
        try:
            txt = self.app.root.clipboard_get()
        except tk.TclError:
            return
        if not txt:
            return
        txt = txt.replace("\r\n", "\r").replace("\n", "\r")
        if self.screen.bracketed_paste:
            txt = "\x1b[200~" + txt + "\x1b[201~"
        self.view.clear_selection()
        self.view.scroll_to_bottom()
        self.send_input(txt)

    def focus_changed(self, on):
        if self.screen.focus_events and self.backend is not None and not self.backend.local_echo:
            self.send_raw(b"\x1b[I" if on else b"\x1b[O")

    # ---- basic line editing for the fallback mode without a console
    def _local_input(self, text):
        be = self.backend
        if be is None or text.startswith("\x1b"):
            return
        for ch in text:
            if ch == "\r":
                line, self.linebuf = self.linebuf, ""
                self.screen.feed("\r\n")
                self.expect_echo = line
                self.send_raw((line + "\r\n").encode(be.encoding, "replace"))
            elif ch in "\x7f\x08":
                if self.linebuf:
                    self.linebuf = self.linebuf[:-1]
                    self.screen.feed("\b \b")
            elif ch == "\x03":
                self.linebuf = ""
                self.screen.feed("^C\r\n")
            elif ch >= " " or ch == "\t":
                self.linebuf += ch
                self.screen.feed(ch)

    def _strip_echo(self, text):
        echo, self.expect_echo = self.expect_echo, None
        if echo and text.startswith(echo):
            text = text[len(echo):]
            if text.startswith("\r\n"):
                text = text[2:]
        return text

    # ---- misc
    def resize(self, cols, rows):
        scr = self.screen
        if (cols, rows) == (scr.cols, scr.rows):
            return
        scr.resize(cols, rows)
        be = self.backend
        if be is not None:
            try:
                be.resize(scr.cols, scr.rows)
            except Exception as e:
                log("resize: %r" % (e,))
        self.view.paint(force=True)

    def set_scheme(self, scheme):
        self.scheme = scheme
        self.view.apply_scheme(scheme)

    def _color_query(self, which):
        sch = self.scheme
        return {10: sch["foreground"], 11: sch["background"], 12: sch.get("cursorColor", "#FFFFFF")}.get(which)

    def display_title(self):
        name = self.profile["name"]
        raw = (self.title or "").strip()
        if not raw:
            return name
        exe = first_token(self.profile.get("commandline", "")).lower().replace("/", "\\")
        low = raw.lower().replace("/", "\\")
        if exe and low.startswith(exe):
            return name + raw[len(exe):]
        base = os.path.basename(exe)
        if base and (low == base or low.startswith(base + " ")):
            return name + raw[len(base):]
        return raw


# ============================================================================ the application
MONO_CANDIDATES = ["Cascadia Mono", "Cascadia Code", "Consolas", "Lucida Console", "Courier New",
                   "JetBrains Mono", "Fira Code", "Fira Mono", "Source Code Pro", "Hack", "Ubuntu Mono",
                   "Roboto Mono", "IBM Plex Mono", "Inconsolata", "DejaVu Sans Mono", "Liberation Mono",
                   "Menlo", "Monaco", "Courier"]

if IS_WIN:
    _GRIP_CURSORS = {"n": "size_ns", "s": "size_ns", "e": "size_we", "w": "size_we",
                     "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw"}
else:
    _GRIP_CURSORS = {"n": "top_side", "s": "bottom_side", "e": "right_side", "w": "left_side",
                     "nw": "top_left_corner", "se": "bottom_right_corner", "ne": "top_right_corner",
                     "sw": "bottom_left_corner"}


class App:
    def __init__(self, args):
        self.args = args
        self.settings = Settings()
        load_custom_schemes(self.settings["schemes"])
        self.profiles = detect_profiles(self.settings)
        root = tk.Tk(className=APP_ID)
        self.root = root
        root.withdraw()
        root.report_callback_exception = self.report_error
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        st = self.settings
        custom = bool(st["useCustomTitleBar"]) and IS_WIN
        if args.native_frame:
            custom = False
        if args.custom_frame:
            custom = True
        self.custom_chrome = custom
        self.rounded = custom and IS_WIN
        self.maximized = self.fullscreen = False
        self.normal_geometry = None
        self.pre_fullscreen = None
        self.window_active = True
        self.sessions = []
        self.current = None
        self.flyout = None
        self._flyout_closed_at = 0.0
        self.settings_win = None
        self._grip = None
        self._drag = None
        self._quitting = False
        self._last_bell = 0.0
        self._errors_shown = 0
        self._icons = {}
        self.history_max = int(st.num("historySize", 100, 100000))
        self.start_dir = os.path.abspath(args.startingDirectory) if args.startingDirectory else os.path.expanduser("~")
        first = self.scheme_for(self.default_profile())     # window colours before anything is drawn
        set_chrome(first)
        self._chrome = first.get("chrome") or _NO_CHROME
        self._init_fonts()
        self._build()
        self._show()

    # ---- helpers
    def S(self, px):
        return int(round(px * self.scale))

    def _init_fonts(self):
        root = self.root
        self.families = set(tkfont.families(root))

        def first(*names):
            for n in names:
                if n in self.families:
                    return n
            return None

        ui = (first("Segoe UI Variable Text", "Segoe UI", "Helvetica Neue", "Ubuntu", "DejaVu Sans",
                    "Liberation Sans", "Arial") or tkfont.nametofont("TkDefaultFont").actual("family"))
        self.ui_font = tkfont.Font(root=root, family=ui, size=9)
        self.ui_font_md = tkfont.Font(root=root, family=ui, size=10)
        self.ui_font_small = tkfont.Font(root=root, family=ui, size=8)
        semibold = first("Segoe UI Semibold", "Segoe UI Variable Display Semib")
        self.font_title = tkfont.Font(root=root, family=semibold or ui, size=20,
                                      weight="normal" if semibold else "bold")
        self.icon_family = first("Segoe Fluent Icons", "Segoe MDL2 Assets")
        fam = self.pick_mono(self.settings["fontFace"])
        size = int(self.settings.num("fontSize", 6, 48))
        self.term_font = tkfont.Font(root=root, family=fam, size=size)
        self.term_font_italic = tkfont.Font(root=root, family=fam, size=size, slant="italic")
        self._measure_cell()

    def _measure_cell(self):
        self.cell_w = max(1.0, self.term_font.measure("M" * 50) / 50.0)
        self.cell_h = max(1, int(self.term_font.metrics("linespace")))

    def pick_mono(self, preferred=""):
        for f in [preferred] + MONO_CANDIDATES:
            if f and f in self.families:
                return f
        return tkfont.nametofont("TkFixedFont").actual("family")

    def mono_font_choices(self):
        out = [f for f in MONO_CANDIDATES if f in self.families]
        cur = self.term_font.actual("family")
        if cur not in out:
            out.insert(0, cur)
        return out

    def scheme_for(self, profile):
        name = profile.get("colorScheme")            # set by the user for this profile
        if not name:
            name = self.settings["colorScheme"]
            if name == "Campbell" and profile.get("classicScheme"):
                name = profile["classicScheme"]       # e.g. PowerShell's classic blue
        return SCHEMES.get(name) or SCHEMES.get(self.settings["colorScheme"]) or SCHEMES["Campbell"]

    def icon_image(self, kind, size):
        px = self.S(size)
        style = TH.get("icon") or ICON_STYLES.get(kind, ICON_STYLES["custom"])   # hacker themes tint all icons
        key = (style, px)
        img = self._icons.get(key)
        if img is None:
            top, bottom, glyph, border = style
            data = base64.b64encode(make_icon_png(px, top, bottom, glyph, border)).decode("ascii")
            img = tk.PhotoImage(master=self.root, data=data)
            self._icons[key] = img
        return img

    def child_env(self, profile):
        """Environment for a new shell: cmd gets the hacker PROMPT when that setting is on."""
        exe = first_token(profile.get("commandline", "")).replace("\\", "/").rsplit("/", 1)[-1].lower()
        if not self.settings["hackerPrompt"] or exe not in ("cmd.exe", "cmd"):
            return None
        env = dict(os.environ)
        env["PROMPT"] = hacker_prompt()
        return env

    def apply_chrome(self, force=False):
        """Recolour tabs, borders, menus and settings to match the active tab's colour scheme."""
        s = self.current
        sch = s.scheme if s is not None else self.scheme_for(self.default_profile())
        chrome = sch.get("chrome") or _NO_CHROME
        if chrome is self._chrome and not force:
            return
        self._chrome = chrome
        set_chrome(sch)
        if not self.rounded:
            self.root.configure(bg=TH["tabrow"])
            self.titlebar.configure(bg=TH["tabrow"])
        self.body.configure(bg=TH["border"])
        self.titlebar.redraw()
        self.draw_bottom()
        for t in self.sessions:
            t.view.sb.redraw()
            fb = t.view.find
            if fb is not None and not fb.winfo_ismapped():
                fb.destroy()            # rebuilt with the new colours the next time it opens
                t.view.find = None
        if self.settings_win is not None:
            self.settings_win.rebuild()

    def profile_icon(self, profile):
        return self.icon_image(profile.get("icon", "custom"), 16)

    def set_icon(self, win):
        try:
            win.iconphoto(win is self.root, *[self.icon_image("app", s) for s in (16, 32, 48)])
        except tk.TclError as e:
            log("icon: %r" % (e,))

    def draw_glyph(self, cv, x, y, code, px, color):
        """Draw a Segoe MDL2 / Fluent icon (or a simple line drawing if that font is missing)."""
        if self.icon_family:
            cv.create_text(x, y, text=code, font=(self.icon_family, -self.S(px)), fill=color)
            return
        s = self.S(px) * 0.42
        w = max(1, self.S(1))
        if code == "\ue710":
            cv.create_line(x - s, y, x + s, y, fill=color, width=w)
            cv.create_line(x, y - s, x, y + s, fill=color, width=w)
        elif code == "\ue70d":
            cv.create_line(x - s, y - s / 2, x, y + s / 2, x + s, y - s / 2, fill=color, width=w)
        elif code == "\ue70e":
            cv.create_line(x - s, y + s / 2, x, y - s / 2, x + s, y + s / 2, fill=color, width=w)
        elif code == "\ue921":
            cv.create_line(x - s, y, x + s, y, fill=color, width=w)
        elif code == "\ue922":
            cv.create_rectangle(x - s, y - s, x + s, y + s, outline=color, width=w)
        elif code == "\ue923":
            d = max(2, s / 2.5)
            cv.create_rectangle(x - s, y - s + d, x + s - d, y + s, outline=color, width=w)
            cv.create_line(x - s + d, y - s + d, x - s + d, y - s, x + s, y - s, x + s, y + s - d, fill=color, width=w)
        elif code in ("\ue8bb", "\ue711"):
            cv.create_line(x - s, y - s, x + s, y + s, fill=color, width=w)
            cv.create_line(x - s, y + s, x + s, y - s, fill=color, width=w)
        elif code == "\ue73e":
            cv.create_line(x - s, y, x - s / 3, y + s * 0.6, x + s, y - s * 0.6, fill=color, width=w)
        elif code == "\ue721":
            cv.create_oval(x - s, y - s, x + s / 3, y + s / 3, outline=color, width=w)
            cv.create_line(x + s / 5, y + s / 5, x + s, y + s, fill=color, width=w)
        else:
            cv.create_oval(x - s * 0.7, y - s * 0.7, x + s * 0.7, y + s * 0.7, outline=color, width=w)

    # ---- window construction
    def _build(self):
        root, S = self.root, self.S
        root.title(APP_NAME)
        root.configure(bg=KEY if self.rounded else TH["tabrow"])
        root.minsize(S(420), S(240))
        self.titlebar = TitleBar(root, self)
        self.titlebar.pack(side="top", fill="x")
        self.bottom = tk.Canvas(root, height=S(8), highlightthickness=0, bd=0,
                                bg=KEY if self.rounded else "#0C0C0C")
        self.bottom.pack(side="bottom", fill="x")
        self.body = tk.Frame(root, bg=TH["border"], bd=0, highlightthickness=0)
        self.body.pack(side="top", fill="both", expand=True)
        self.content = tk.Frame(self.body, bg="#0C0C0C", bd=0, highlightthickness=0)
        self.content.pack(fill="both", expand=True, padx=self._border_px())
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        self.bottom.bind("<Configure>", lambda e: self.draw_bottom())
        self.attach_grip(self.bottom)
        self.attach_grip(self.body)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.bind("<FocusIn>", lambda e: self.set_window_active(True), add="+")
        root.bind("<FocusOut>", lambda e: root.after(120, self._check_active), add="+")

    def _border_px(self):
        return 1 if (self.custom_chrome and not self.maximized and not self.fullscreen) else 0

    def _initial_geometry(self):
        S, st = self.S, self.settings
        cols, rows = int(st.num("initialCols", 20, 400)), int(st.num("initialRows", 5, 200))
        pad = S(int(st.num("padding", 0, 40)))
        w = int(cols * self.cell_w) + pad + S(12) + 2
        h = int(rows * self.cell_h) + pad + S(8) + self.titlebar.bar_h + 2
        ax, ay, aw, ah = self.monitor_area(work=True)
        w, h = min(w, int(aw * 0.92)), min(h, int(ah * 0.92))
        return w, h, ax + (aw - w) // 2, ay + (ah - h) // 2

    def _show(self):
        root = self.root
        w, h, x, y = self._initial_geometry()
        pos = getattr(self.args, "pos", None)
        if pos:        # "New window": open slightly offset from the window that asked for it
            try:
                px, py = (int(v) for v in str(pos).split(",", 1))
                ax, ay, aw, ah = self.monitor_area(work=True)
                if px + w > ax + aw or py + h > ay + ah:
                    px, py = ax + self.S(24), ay + self.S(24)     # wrap back to the top-left
                x, y = max(ax, px), max(ay, py)
            except ValueError:
                pass
        root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        if self.custom_chrome:
            root.overrideredirect(True)
            if self.rounded:
                try:
                    root.attributes("-transparentcolor", KEY)
                except tk.TclError:
                    self.rounded = False
                    root.configure(bg=TH["tabrow"])
                    self.titlebar.configure(bg=TH["tabrow"])
        self._apply_opacity()
        self.set_icon(root)
        if not self.custom_chrome:
            dark_title_bar(root)    # before showing - see dark_title_bar
        root.deiconify()
        root.update()
        want = self.args.profile or self.settings["defaultProfile"]
        prof = next((p for p in self.profiles if p["name"].lower() == str(want).lower()), self.profiles[0])
        self.new_tab(prof)
        if IS_WIN and self.custom_chrome:
            root.after(10, self._make_app_window)
        else:
            root.after(50, lambda: self.focus_terminal(force=True))
        root.after(20, self._poll)

    def _make_app_window(self):
        """Give the borderless window a taskbar button + Alt+Tab entry (Windows)."""
        w = WIN
        hwnd = self.hwnd()
        if w is not None and hwnd:
            try:
                ex = w.GetWindowLongW(hwnd, GWL_EXSTYLE)
                w.SetWindowLongW(hwnd, GWL_EXSTYLE, (ex & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
                style = w.GetWindowLongW(hwnd, GWL_STYLE)
                w.SetWindowLongW(hwnd, GWL_STYLE, style | WS_MINIMIZEBOX)
            except Exception as e:
                log("app window style: %r" % (e,))
        self.root.withdraw()
        self.root.after(10, self._reshow)

    def _reshow(self):
        self.root.deiconify()
        self.root.lift()
        self.root.after(30, lambda: self.focus_terminal(force=True))

    def hwnd(self):
        if WIN is None:
            return None
        try:
            h = WIN.GetParent(self.root.winfo_id())
            if h:
                return h
        except Exception:
            pass
        try:
            return int(self.root.wm_frame(), 16)
        except (tk.TclError, ValueError):
            return None

    def monitor_area(self, work=True):
        if WIN is not None:
            try:
                hmon = WIN.MonitorFromWindow(self.hwnd(), 2)
                mi = MONITORINFO()
                mi.cbSize = sizeof(MONITORINFO)
                if hmon and WIN.GetMonitorInfoW(hmon, byref(mi)):
                    rc = mi.rcWork if work else mi.rcMonitor
                    return rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top
            except Exception:
                pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def draw_bottom(self):
        cv, S = self.bottom, self.S
        cv.delete("all")
        W, H = cv.winfo_width(), cv.winfo_height()
        bg = self.current.scheme["background"] if self.current else "#0C0C0C"
        framed = self.custom_chrome and not self.maximized and not self.fullscreen
        if self.rounded and framed:
            cv.create_polygon(bottom_round_pts(0, -S(16), W - 1, H - 1, S(8)), fill=bg, outline=TH["border"])
        else:
            cv.configure(bg=bg)
            if framed:
                cv.create_line(0, 0, 0, H - 1, W - 1, H - 1, W - 1, -1, fill=TH["border"])

    def _chrome_changed(self):
        self.content.pack_configure(padx=self._border_px())
        self.titlebar.redraw()
        self.draw_bottom()

    # ---- focus
    def focus_terminal(self, force=False):
        s = self.current
        if s is None or s.closed or self._quitting:
            return
        try:
            if force:
                self.root.focus_force()
            s.view.text.focus_set()
        except tk.TclError:
            pass

    def set_window_active(self, on):
        if on != self.window_active:
            self.window_active = on
            self.titlebar.redraw()

    def _check_active(self):
        try:
            f = self.root.focus_get()
        except (KeyError, tk.TclError):
            f = None
        self.set_window_active(f is not None)

    # ---- move / resize / maximize (custom title bar)
    def drag_begin(self, e):
        if self.custom_chrome and not self.fullscreen:
            self._drag = [e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y(), False]

    def drag_move(self, e):
        d = self._drag
        if not d:
            return
        x0r, y0r, wx, wy, moved = d
        dx, dy = e.x_root - x0r, e.y_root - y0r
        if not moved and abs(dx) < 4 and abs(dy) < 4:
            return
        if self.maximized:   # dragging a maximized window restores it under the mouse
            frac = (x0r - wx) / float(max(1, self.root.winfo_width()))
            if self.normal_geometry:
                nw, nh = self.normal_geometry[2], self.normal_geometry[3]
            else:
                nw, nh = self._initial_geometry()[:2]
            self.maximized = False
            nx, ny = int(e.x_root - frac * nw), e.y_root - (y0r - wy)
            self.root.geometry("%dx%d+%d+%d" % (nw, nh, nx, ny))
            self._drag = [e.x_root, e.y_root, nx, ny, True]
            self._chrome_changed()
            return
        d[4] = True
        self.root.geometry("+%d+%d" % (wx + dx, wy + dy))

    def drag_end(self, e):
        d, self._drag = self._drag, None
        if d and d[4] and not self.maximized:
            ax, ay, aw, ah = self.monitor_area(work=True)
            if e.y_root <= ay + 1:              # dropped on the top edge -> maximize
                self.maximize()

    def grip_zone(self, e):
        if not self.custom_chrome or self.maximized or self.fullscreen:
            return None
        r = self.root
        x, y = e.x_root - r.winfo_rootx(), e.y_root - r.winfo_rooty()
        W, H = r.winfo_width(), r.winfo_height()
        g, c = self.S(6), self.S(14)
        z = ""
        if y < self.S(4):
            z = "n"
        elif y >= H - g:
            z = "s"
        if x < g:
            z += "w"
        elif x >= W - g:
            z += "e"
        if z in ("n", "s"):
            z += "w" if x < c else ("e" if x >= W - c else "")
        elif z in ("w", "e"):
            z = ("n" if y < c else ("s" if y >= H - c else "")) + z
        return z or None

    def grip_motion(self, e, widget, default=""):
        z = self.grip_zone(e)
        cur = _GRIP_CURSORS.get(z, default) if z else default
        try:
            if str(widget.cget("cursor")) != cur:
                widget.configure(cursor=cur)
        except tk.TclError:
            pass
        return z

    def grip_begin(self, e):
        z = self.grip_zone(e)
        if not z:
            return False
        r = self.root
        self._grip = (z, e.x_root, e.y_root, r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height())
        return True

    def grip_drag(self, e):
        if not self._grip:
            return False
        z, x0r, y0r, gx, gy, gw, gh = self._grip
        dx, dy = e.x_root - x0r, e.y_root - y0r
        minw, minh = self.S(420), self.S(240)
        x, y, w, h = gx, gy, gw, gh
        if "e" in z:
            w = max(minw, gw + dx)
        if "s" in z:
            h = max(minh, gh + dy)
        if "w" in z:
            w = max(minw, gw - dx)
            x = gx + gw - w
        if "n" in z:
            h = max(minh, gh - dy)
            y = gy + gh - h
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        return True

    def grip_end(self, e):
        if self._grip:
            self._grip = None
            return True
        return False

    def attach_grip(self, widget):
        widget.bind("<Motion>", lambda e: self.grip_motion(e, widget), add="+")
        widget.bind("<ButtonPress-1>", lambda e: "break" if self.grip_begin(e) else None, add="+")
        widget.bind("<B1-Motion>", lambda e: "break" if self.grip_drag(e) else None, add="+")
        widget.bind("<ButtonRelease-1>", lambda e: "break" if self.grip_end(e) else None, add="+")

    def maximize(self):
        if self.maximized or self.fullscreen:
            return
        r = self.root
        if not self.custom_chrome:
            try:
                r.state("zoomed")
            except tk.TclError:
                r.attributes("-zoomed", True)
            return
        self.normal_geometry = (r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height())
        x, y, w, h = self.monitor_area(work=True)
        self.maximized = True
        r.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self._chrome_changed()

    def restore(self):
        if not self.maximized:
            return
        self.maximized = False
        g = self.normal_geometry
        if g:
            self.root.geometry("%dx%d+%d+%d" % (g[2], g[3], g[0], g[1]))
        else:
            w, h, x, y = self._initial_geometry()
            self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self._chrome_changed()

    def toggle_maximize(self):
        if self.custom_chrome:
            self.restore() if self.maximized else self.maximize()
        else:
            try:
                self.root.state("normal" if self.root.state() == "zoomed" else "zoomed")
            except tk.TclError:
                pass

    def minimize(self):
        h = self.hwnd() if (IS_WIN and self.custom_chrome) else None
        if WIN is not None and h:
            WIN.ShowWindow(h, SW_MINIMIZE)
            return
        try:
            self.root.iconify()
        except tk.TclError:
            pass

    def toggle_fullscreen(self):
        r = self.root
        if not self.fullscreen:
            self.pre_fullscreen = (r.winfo_x(), r.winfo_y(), r.winfo_width(), r.winfo_height())
            self.fullscreen = True
            self.titlebar.pack_forget()
            if self.custom_chrome:
                x, y, w, h = self.monitor_area(work=False)
                r.geometry("%dx%d+%d+%d" % (w, h, x, y))
            else:
                r.attributes("-fullscreen", True)
        else:
            self.fullscreen = False
            self.titlebar.pack(side="top", fill="x", before=self.bottom)
            if self.custom_chrome and self.pre_fullscreen:
                x, y, w, h = self.pre_fullscreen
                r.geometry("%dx%d+%d+%d" % (w, h, x, y))
            elif not self.custom_chrome:
                r.attributes("-fullscreen", False)
        self._chrome_changed()

    # ---- tabs
    def default_grid(self):
        S = self.S
        pad = S(int(self.settings.num("padding", 0, 40)))
        w, h = self.content.winfo_width(), self.content.winfo_height()
        if w > 60 and h > 40:
            cols, rows = int((w - pad - S(12)) / self.cell_w), int((h - pad) / self.cell_h)
        else:
            cols = int(self.settings.num("initialCols", 20, 400))
            rows = int(self.settings.num("initialRows", 5, 200))
        return max(10, cols), max(3, rows)

    def default_profile(self):
        want = str(self.settings["defaultProfile"]).lower()
        return next((p for p in self.profiles if p["name"].lower() == want), self.profiles[0])

    def new_tab(self, profile=None, cwd=None):
        s = Session(self, profile or self.default_profile(), cwd)
        self.sessions.append(s)
        self.select_session(s)
        return s

    def new_tab_index(self, i):
        if 0 <= i < len(self.profiles):
            self.new_tab(self.profiles[i])

    def select_session(self, s):
        if s not in self.sessions:
            return
        self.current = s
        s.view.tkraise()
        self.content.configure(bg=s.scheme["background"])
        self.apply_chrome()
        self.titlebar.redraw()
        self.draw_bottom()
        self.root.title(s.display_title())
        s.view.paint()
        self.root.after_idle(self.focus_terminal)

    def move_session(self, s, idx):
        i = self.sessions.index(s)
        if i != idx:
            self.sessions.insert(idx, self.sessions.pop(i))
            self.titlebar.redraw()

    def cycle_tab(self, d):
        if self.sessions and self.current in self.sessions:
            i = self.sessions.index(self.current)
            self.select_session(self.sessions[(i + d) % len(self.sessions)])

    def goto_tab(self, n):
        if 0 <= n < len(self.sessions):
            self.select_session(self.sessions[n])

    def close_session(self, s):
        if s not in self.sessions:
            return
        idx = self.sessions.index(s)
        was_current = s is self.current
        s.close()
        self.sessions.remove(s)
        if not self.sessions:
            self.quit()
            return
        if was_current:
            self.select_session(self.sessions[min(idx, len(self.sessions) - 1)])
        else:
            self.titlebar.redraw()

    def close_others(self, keep):
        for s in list(self.sessions):
            if s is not keep:
                self.close_session(s)

    def close_right(self, s):
        if s in self.sessions:
            for t in list(self.sessions[self.sessions.index(s) + 1:]):
                self.close_session(t)

    def on_title_changed(self, s):
        self.titlebar.redraw()
        if s is self.current:
            self.root.title(s.display_title())

    # ---- flyouts
    def show_flyout(self, items, x, y, min_width=0, return_focus=None):
        self.close_flyout()
        self.flyout = Flyout(self, items, x, y, min_width, return_focus)

    def close_flyout(self):
        if self.flyout is not None:
            self.flyout.close(refocus=False)

    def on_flyout_closed(self, f):
        if self.flyout is f:
            self.flyout = None
            self._flyout_closed_at = time.monotonic()

    def toggle_dropdown(self):
        if self.flyout is not None:
            self.close_flyout()
            self.focus_terminal()
            return
        if time.monotonic() - self._flyout_closed_at < 0.3:
            return    # the click that closed the menu should not reopen it
        items = []
        for i, p in enumerate(self.profiles):
            items.append({"label": p["name"], "image": self.profile_icon(p),
                          "accel": "Ctrl+Shift+%d" % (i + 1) if i < 9 else "",
                          "command": (lambda p=p: self.new_tab(p))})
        items += [None,
                  {"label": "Settings", "glyph": "\ue713", "accel": "Ctrl+,", "command": self.open_settings},
                  {"label": "Find", "glyph": "\ue721", "accel": "Ctrl+Shift+F", "command": self.open_find},
                  {"label": "Full screen", "glyph": "\ue740", "accel": "F11", "command": self.toggle_fullscreen},
                  {"label": "New window", "glyph": "\ue8a7", "accel": "Ctrl+Shift+N", "command": self.new_window}]
        tb = self.titlebar
        x0, _, _, y1 = tb.dropdown_rect
        self.show_flyout(items, tb.winfo_rootx() + x0, tb.winfo_rooty() + y1 - self.S(4), min_width=self.S(260))

    def tab_menu(self, s, x, y):
        last = self.sessions[-1] is s
        items = [{"label": "Duplicate tab", "glyph": "\ue8c8", "accel": "Ctrl+Shift+D",
                  "command": lambda: self.new_tab(s.profile, s.cwd)},
                 None,
                 {"label": "Close tab", "glyph": "\ue711", "accel": "Ctrl+Shift+W",
                  "command": lambda: self.close_session(s)},
                 {"label": "Close other tabs", "command": lambda: self.close_others(s),
                  "disabled": len(self.sessions) < 2},
                 {"label": "Close tabs to the right", "command": lambda: self.close_right(s), "disabled": last}]
        self.show_flyout(items, x, y)

    def open_find(self):
        if self.current is not None:
            self.current.view.open_find()

    # ---- settings
    def open_settings(self):
        if self.settings_win is not None:
            try:
                self.settings_win.deiconify()
                self.settings_win.lift()
                self.settings_win.focus_force()
                return
            except tk.TclError:
                self.settings_win = None
        self.settings_win = SettingsWindow(self)

    def open_settings_file(self):
        self.settings.save()
        try:
            if IS_WIN:
                subprocess.Popen(["notepad.exe", SETTINGS_PATH])
            else:
                subprocess.Popen(["xdg-open", SETTINGS_PATH])
        except OSError as e:
            log("open settings: %r" % (e,))

    def set_setting(self, key, value, apply=True, save=True):
        self.settings[key] = value
        if apply:
            self.apply_settings(key)
        if save:
            self.settings.save()

    def apply_settings(self, key=None):
        st = self.settings
        if key in (None, "colorScheme"):
            for s in self.sessions:
                s.set_scheme(self.scheme_for(s.profile))
            if self.current is not None:
                self.content.configure(bg=self.current.scheme["background"])
            self.apply_chrome()
            self.titlebar.redraw()
            self.draw_bottom()
        if key in (None, "fontFace", "fontSize"):
            fam, size = self.pick_mono(st["fontFace"]), int(st.num("fontSize", 6, 48))
            self.term_font.configure(family=fam, size=size)
            self.term_font_italic.configure(family=fam, size=size, slant="italic")
            self._measure_cell()
            for s in self.sessions:
                s.view.apply_size()
                s.view.paint(force=True)
            if self.settings_win is not None and getattr(self.settings_win, "size_ctl", None) is not None:
                try:
                    self.settings_win.size_ctl.set_value(size)
                except tk.TclError:
                    pass
        if key in (None, "cursorShape"):
            for s in self.sessions:
                s.view.paint(force=True)
        if key in (None, "opacity"):
            self._apply_opacity()

    def change_font_size(self, d):
        size = int(self.settings.num("fontSize", 6, 48)) + d
        self.set_setting("fontSize", max(6, min(48, size)))

    def change_opacity(self, d):
        v = int(self.settings.num("opacity", 20, 100)) + d
        self.set_setting("opacity", max(20, min(100, v)))

    def _apply_opacity(self):
        try:
            self.root.attributes("-alpha", self.settings.num("opacity", 20, 100) / 100.0)
        except tk.TclError:
            pass

    # ---- keyboard shortcuts (Windows Terminal defaults)
    def handle_shortcut(self, e, s):
        ks, st = e.keysym, e.state
        ctrl, shift, alt = bool(st & _CTRL), bool(st & _SHIFT), bool(st & _ALT)
        k = ks.lower() if len(ks) == 1 else ks
        v = s.view
        if ctrl and shift and not alt:
            if k == "t":
                self.new_tab()
            elif k == "w":
                self.close_session(s)
            elif k == "d":
                self.new_tab(s.profile, s.cwd)
            elif k == "n":
                self.new_window()
            elif k == "c":
                v.copy_selection()
                v.clear_selection()
            elif k == "v":
                s.paste()
            elif k == "f":
                v.open_find()
            elif k == "a":
                v.select_all()
            elif k == "space":
                self.toggle_dropdown()
            elif k in ("Tab", "ISO_Left_Tab"):
                self.cycle_tab(-1)
            elif k == "Up":
                v.scroll(-1)
            elif k == "Down":
                v.scroll(1)
            elif k == "Prior":
                v.scroll(-1, "pages")
            elif k == "Next":
                v.scroll(1, "pages")
            elif k == "Home":
                v.text.yview_moveto(0)
            elif k == "End":
                v.scroll_to_bottom()
            elif key_digit(e):
                self.new_tab_index(key_digit(e) - 1)
            else:
                return False
            return True
        if ctrl and not shift and not alt:
            if k == "c" and v.has_selection():
                v.copy_selection()
                v.clear_selection()
            elif k == "v":
                s.paste()
            elif k == "Tab":
                self.cycle_tab(1)
            elif k in ("equal", "plus", "KP_Add"):
                self.change_font_size(1)
            elif k in ("minus", "KP_Subtract"):
                self.change_font_size(-1)
            elif k in ("0", "KP_0", "KP_Insert"):
                self.set_setting("fontSize", 12)
            elif k == "comma":
                self.open_settings()
            elif k == "Insert" and v.has_selection():
                v.copy_selection()
                v.clear_selection()
            else:
                return False
            return True
        if ctrl and alt and not shift and key_digit(e) and not (e.char and e.char >= " "):
            self.goto_tab(key_digit(e) - 1)
            return True
        if shift and not ctrl and not alt:
            if k == "Insert":
                s.paste()
            elif k == "Prior":
                v.scroll(-1, "pages")
            elif k == "Next":
                v.scroll(1, "pages")
            else:
                return False
            return True
        if alt and not ctrl and not shift and k in ("Return", "KP_Enter"):
            self.toggle_fullscreen()
            return True
        if alt and k == "F4" and not ctrl:
            self.quit()
            return True
        if k == "F11" and not (ctrl or alt or shift):
            self.toggle_fullscreen()
            return True
        return False

    # ---- misc
    def new_window(self):
        exe = sys.executable
        if IS_WIN:
            pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.exists(pw):
                exe = pw
        if self.maximized and self.normal_geometry:
            x, y = self.normal_geometry[0], self.normal_geometry[1]
        else:
            x, y = self.root.winfo_x(), self.root.winfo_y()
        pos = "%d,%d" % (x + self.S(32), y + self.S(32))
        try:
            subprocess.Popen([exe, os.path.abspath(__file__), "--pos", pos], cwd=self.start_dir,
                             creationflags=CREATE_NO_WINDOW if IS_WIN else 0)
        except OSError as e:
            log("new window: %r" % (e,))

    def ring_bell(self):
        if self.settings["bell"] and time.monotonic() - self._last_bell > 0.5:
            self._last_bell = time.monotonic()
            self.root.bell()

    def report_error(self, exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        log(text)
        if self._errors_shown < 2 and not self._quitting:
            self._errors_shown += 1
            try:
                messagebox.showerror(APP_NAME, "Something went wrong:\n\n%s\nDetails were saved to:\n%s"
                                     % (text[-1500:], LOG_PATH), parent=self.root)
            except tk.TclError:
                pass

    def _poll(self):
        if self._quitting:
            return
        try:
            now = time.monotonic()
            for s in list(self.sessions):
                if not s.closed:
                    s.pump()
            for s in list(self.sessions):
                if s.closed:
                    continue
                if s is self.current or now - s.last_render > 0.25:
                    s.view.paint()
                    s.last_render = now
        except Exception:
            self.report_error(*sys.exc_info())
        if not self._quitting:
            self.root.after(12, self._poll)

    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        self.settings.save()
        closers = []
        for s in list(self.sessions):
            try:
                closers.append(s.close())
            except Exception:
                pass
        deadline = time.monotonic() + 1.5      # let the consoles shut their programs down
        for t in closers:
            if t is not None:
                t.join(max(0.0, deadline - time.monotonic()))
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.root.mainloop()


# ============================================================================ start
def main(argv=None):
    parser = argparse.ArgumentParser(description="Windows 11 style terminal")
    parser.add_argument("-d", "--startingDirectory", help="folder to start in")
    parser.add_argument("-p", "--profile", help='profile to open, e.g. "Windows PowerShell"')
    parser.add_argument("--native-frame", action="store_true", help="use the normal Windows title bar")
    parser.add_argument("--custom-frame", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--pos", help=argparse.SUPPRESS)
    args, _ = parser.parse_known_args(argv)
    if IS_WIN:
        try:   # crisp text on high-DPI screens
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
            except Exception:
                pass
        try:   # own taskbar group + icon instead of python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)  # type: ignore[attr-defined]
        except Exception:
            pass
    try:
        app = App(args)
        app.run()
    except Exception:
        text = traceback.format_exc()
        log(text)
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror(APP_NAME, "Could not start:\n\n%s\nDetails: %s" % (text[-1500:], LOG_PATH))
            r.destroy()
        except Exception:
            print(text, file=sys.stderr)
    try:
        if sys.stdout:
            sys.stdout.flush()
    except OSError:
        pass
    os._exit(0)   # don't wait for shell processes that are still closing


if __name__ == "__main__":
    main()
