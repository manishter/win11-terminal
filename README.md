<div align="center">

<img src="screenshots/banner.png" alt="Win11 Terminal: a Windows 11 style terminal for Windows 10, written in Python" width="100%">

# Win11 Terminal: Windows 11 Style Terminal for Windows 10

**A free, open-source terminal for Windows in a single Python file.**
Tabs in the title bar, five hacker themes and a Kali-style prompt, running the real Command Prompt, PowerShell, Git Bash and WSL.

[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)](#-requirements)
[![Python](https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-none-22c55e)](#-quick-start)
[![License: MIT](https://img.shields.io/badge/license-MIT-6366f1)](LICENSE)
[![Stars](https://img.shields.io/github/stars/manishter/win11-terminal?style=flat&color=f59e0b)](https://github.com/manishter/win11-terminal/stargazers)

[Features](#-features) · [Screenshots](#-screenshots) · [Quick start](#-quick-start) · [Shortcuts](#-keyboard-shortcuts) · [Settings](#-settings) · [FAQ](#-faq)

</div>

---

## 🚀 Why Win11 Terminal?

On Windows 10, Command Prompt and PowerShell still open in the old console window: no tabs, and it looks dated next to Windows 11.

**Win11 Terminal** gives you the Windows 11 look on Windows 10: tabs in the title bar, rounded corners, a thin scrollbar and the Cascadia Mono font. It is one Python file that uses only the standard library, so there is nothing to `pip install`.

It is not a copy of the command line. Each tab runs the real `cmd.exe` or PowerShell through **ConPTY**, the same Windows console API that Windows Terminal uses. Tab completion, command history, colours, `ssh`, Python and Node all work as they normally do.

## ✨ Features

| | Feature | What it does |
|---|---|---|
| 🗂️ | **Tabs in the title bar** | Open, duplicate, close and jump between tabs with the mouse or keyboard |
| 🖥️ | **Your real shells** | Finds Command Prompt, Windows PowerShell, PowerShell 7, Git Bash, your WSL distros and Python automatically |
| 🟢 | **Five hacker themes** | Hacker Green, Matrix, Amber CRT, Cyber Blue and Red Team recolour the whole window, including tabs, menus and settings |
| 🎨 | **Classic colour schemes** | Campbell, One Half Dark, Dark+, Solarized Dark, Tango Dark and Vintage, plus any Windows Terminal scheme you paste in |
| 💀 | **Kali-style prompt** | Command Prompt tabs get a `┌──(you@pc)-[folder]` prompt. One switch turns it off |
| 🌈 | **Full colour** | 16, 256 and 24-bit colours, and full-screen programs such as `vim` and `less` |
| 🔍 | **Find in the output** | `Ctrl+Shift+F` searches the current tab, including what has scrolled away |
| 👁️ | **Opacity, zoom and full screen** | See-through window, `Ctrl` + mouse wheel zoom, and `F11` |
| 📄 | **One file** | Python standard library only (`tkinter` and `ctypes`) |

## 📸 Screenshots

<div align="center">

**Hacker Green, the default theme**
<img src="screenshots/terminal.png" alt="Win11 Terminal with three tabs, the Hacker Green theme and a Kali-style prompt" width="900">

<br><br>

| Matrix | Amber CRT |
|:---:|:---:|
| <img src="screenshots/theme-matrix.png" alt="Matrix theme: green text on black with bright ANSI colours" width="440"> | <img src="screenshots/theme-amber-crt.png" alt="Amber CRT theme: amber text like an old monitor" width="440"> |

| Cyber Blue | Red Team |
|:---:|:---:|
| <img src="screenshots/theme-cyber-blue.png" alt="Cyber Blue theme: cyan text on dark blue" width="440"> | <img src="screenshots/theme-red-team.png" alt="Red Team theme: red text on black" width="440"> |

| Full-screen programs (vim) | Settings |
|:---:|:---:|
| <img src="screenshots/vim.png" alt="The vim editor with syntax colours running in a Win11 Terminal tab" width="440"> | <img src="screenshots/settings.png" alt="Settings window with profile, colour scheme, font, cursor and opacity options" width="380"> |

<sub>Screenshots were taken with the app running on Linux, so the tabs show Bash and Python. On Windows, new tabs open Command Prompt by default.</sub>

</div>

## ⚡ Quick start

1. Install **Python 3.8 or newer** from [python.org](https://www.python.org/downloads/). The default options include `tkinter`, which the app needs.
2. Download [`win11_terminal.pyw`](win11_terminal.pyw), or clone the repo:
   ```bash
   git clone https://github.com/manishter/win11-terminal.git
   ```
3. Double-click **`win11_terminal.pyw`**.

You can also start it from a command line:

```bat
pythonw win11_terminal.pyw
python win11_terminal.pyw -d C:\Projects -p "Windows PowerShell"
```

| Option | What it does |
|---|---|
| `-d`, `--startingDirectory` | Folder to start in |
| `-p`, `--profile` | Profile to open, for example `"Windows PowerShell"` |
| `--native-frame` | Use the normal Windows title bar |

## 🎹 Keyboard shortcuts

These are the same as in Windows Terminal.

| Shortcut | Action |
|---|---|
| `Ctrl+Shift+T` | New tab |
| `Ctrl+Shift+W` | Close tab |
| `Ctrl+Shift+D` | Duplicate tab |
| `Ctrl+Shift+1` to `9` | New tab with profile 1 to 9 |
| `Ctrl+Alt+1` to `9` | Go to tab 1 to 9 |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Next / previous tab |
| `Ctrl+C` | Copy when text is selected, otherwise stop the running command |
| `Ctrl+V` or `Shift+Insert` | Paste |
| Right-click | Copy the selection, or paste |
| `Ctrl+Shift+F` | Find |
| `Ctrl+,` | Settings |
| `Ctrl+=` / `Ctrl+-` / `Ctrl+0` | Bigger / smaller / default text |
| `Ctrl+Shift` + mouse wheel | Window opacity |
| `F11` or `Alt+Enter` | Full screen |
| `Ctrl+Shift+N` | New window |

## 🔧 Settings

Press `Ctrl+,` to change the default profile, colour scheme, prompt, font, text size, cursor and opacity.

Everything is saved in `%APPDATA%\Win11Terminal\settings.json`. You can add your own profiles there:

```json
"profiles": [
    { "name": "Node", "commandline": "node.exe", "colorScheme": "One Half Dark" }
]
```

Colour schemes made for Windows Terminal work too. Paste them into the `"schemes"` list in the same file.

## 🧰 Requirements

- Windows 11, or Windows 10 version 1809 or newer. Older versions have no ConPTY, so the app falls back to a basic mode
- Python 3.8 or newer with `tkinter`
- Optional: the [Cascadia Mono](https://github.com/microsoft/cascadia-code) font. Without it, the app uses Consolas

## 🔒 Privacy

The app has no network code. It only starts the shells you open, and it keeps its settings and error log in `%APPDATA%\Win11Terminal` on your PC.

## 🧠 How it works

```
win11_terminal.pyw
 ├─ ctypes  → Windows ConPTY        starts cmd, PowerShell, Git Bash, WSL...
 ├─ Python  → VT100/xterm emulator  colours, cursor, scrollback, full-screen programs
 └─ tkinter → the window            tabs, menus, settings and themes
```

## ❓ FAQ

<details>
<summary><b>How do I get the Windows 11 terminal look on Windows 10?</b></summary>

Install Python, download <code>win11_terminal.pyw</code> and double-click it. It opens with Windows 11 style tabs and rounded corners on Windows 10 version 1809 or newer.
</details>

<details>
<summary><b>Is this Microsoft's Windows Terminal?</b></summary>

No. Windows Terminal is Microsoft's own app, and it runs on Windows 10 too. Win11 Terminal is an independent project: a small Python app you can read and change, with hacker themes built in.
</details>

<details>
<summary><b>Do I need to install any Python packages?</b></summary>

No. It uses only the Python standard library.
</details>

<details>
<summary><b>Can I turn off the hacker look?</b></summary>

Yes. In Settings, choose the <b>Campbell</b> colour scheme for the classic Windows colours, and switch off <b>Hacker prompt in cmd</b>.
</details>

<details>
<summary><b>Does it work on Linux or macOS?</b></summary>

It has a Linux and macOS mode that helps with development, and the screenshots above were taken that way. It is built for Windows.
</details>

## 👤 Author

**Manish Ter**: digital marketer with a technical background, building tools for real problems.

[![Website](https://img.shields.io/badge/website-manishter.com.np-3b82f6)](https://manishter.com.np)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-manishter-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/manishter)
[![GitHub](https://img.shields.io/badge/GitHub-manishter-181717?logo=github)](https://github.com/manishter)

Read [how Win11 Terminal was built](https://manishter.com.np/projects/win11-terminal/), or [open an issue](https://github.com/manishter/win11-terminal/issues) if you find a bug. If the app is useful to you, a ⭐ helps other people find it.

## 📄 License

Released under the [MIT License](LICENSE).

Independent project, not affiliated with or endorsed by Microsoft. Windows and Windows Terminal belong to Microsoft.
