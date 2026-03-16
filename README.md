# FiveM Server Manager

A desktop application for monitoring and managing FiveM (FXServer) installations on Windows. Runs locally or connects over SSH to a remote host.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-green)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## Features

- **Live resource charts** — CPU, RAM, and network usage for both the system and the FXServer process, with hover tooltips showing exact timestamps and values
- **Server controls** — Start, Restart, and Stop buttons directly from the dashboard
- **Uptime counter** — tracks how long the current FXServer session has been running
- **CFG editor** — open and edit `.cfg` files inline with a structured table view; add, delete, and modify directives without touching raw text
- **Resource explorer** — browse the `resources/` folder, view file contents, rename and delete entries
- **Artifact updates** — checks the FiveM artifact server for new builds; supports release, optional, and latest channels
- **Auto-install** — optionally download and extract new artifacts automatically once the server is offline, with live progress logging
- **Auto-restart watchdog** — restarts the server on crash, on a daily schedule, or when RAM exceeds a threshold; pre-restart warnings configurable
- **Local and SSH** — all features work against a server on the same machine or a remote host over SSH

---

## Requirements

- Windows 10 or 11
- Python 3.10 or newer ([python.org](https://www.python.org/downloads/))

---

## Installation

```bat
git clone https://github.com/yourname/fivem-server-manager.git
cd fivem-server-manager
pip install -r requirements.txt
python main.py
```

Or double-click `launch.bat` — it installs dependencies and starts the app automatically.

---

## Configuration

On first launch the app creates `%USERPROFILE%\.fivem_manager\config.json` with defaults. All settings are editable from the **Settings** tab inside the app.

**Required settings to configure on first run:**

| Setting | Description |
|---|---|
| FXServer folder | Path to the directory containing `FXServer.exe` |
| server.cfg path | Full path to your `server.cfg` file |
| FXServer process name | Usually `FXServer.exe` |

---

## SSH setup

1. Open **Settings → Connection**, set mode to `ssh`
2. Enter your host, port (default 22), username, and either a password or path to a private key
3. Click **Test Connection** to verify before saving

---

## Auto-install

When a new artifact build is detected:

1. Open the **Updates** tab
2. Click **Install Now** (or enable **Auto-install** to do this automatically)
3. The manager will wait for the server to stop (or stop it after a timeout), download the `.7z` archive, extract it into the FXServer folder, and restart the server
4. All steps are logged in the activity log

Requires `py7zr` (`pip install py7zr`) — included in `requirements.txt`.

---

## Project structure

```
fivem_manager/
├── main.py                 Entry point
├── launch.bat              Windows launcher (installs deps, starts app)
├── requirements.txt
├── core/
│   ├── auto_restart.py     Crash/schedule/memory watchdog
│   ├── auto_updater.py     Download, extract, and reinstall artifacts
│   ├── cfg_parser.py       .cfg file parser and writer
│   ├── config.py           Config load/save (JSON, ~/.fivem_manager/)
│   ├── connection.py       Local and SSH connection abstraction
│   ├── metrics.py          System and process metrics (psutil / SSH)
│   ├── server_control.py   Start / stop / restart FXServer
│   └── updater.py          Artifact version checker
└── ui/
    ├── main_window.py      Top-level window
    ├── tab_dashboard.py    Resource charts, server controls, event log
    ├── tab_cfg.py          CFG file editor
    ├── tab_resources.py    Resource folder explorer
    ├── tab_updates.py      Artifact update checker and installer
    ├── tab_settings.py     Settings panel
    ├── theme.py            Dark theme stylesheet and colour palette
    └── widgets.py          Shared UI components
```

---

## Dependencies

| Package | Purpose |
|---|---|
| PyQt6 | GUI framework |
| pyqtgraph | Real-time charts |
| psutil | Local system metrics |
| paramiko | SSH transport |
| requests | HTTP for artifact version checks |
| py7zr | Extracting `.7z` artifact archives |

---

## License

MIT
