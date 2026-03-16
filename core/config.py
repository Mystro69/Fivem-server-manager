"""Application configuration — load and save JSON config from ~/.fivem_manager/config.json."""
import json
import copy
from pathlib import Path

DEFAULT_CONFIG = {
    "connection": {
        "mode": "local",
        "ssh_host": "",
        "ssh_port": 22,
        "ssh_user": "",
        "ssh_password": "",
        "ssh_key_path": "",
    },
    "server": {
        "fxserver_path": "C:/FXServer/server",
        "server_cfg_path": "C:/FXServer/server-data/server.cfg",
        "txadmin_port": 40120,
    },
    "monitoring": {
        "poll_interval_sec": 2,
        "history_seconds": 300,
        "fxserver_process_name": "FXServer.exe",
    },
    "updates": {
        "auto_check": True,
        "check_interval_hours": 6,
        "channel": "release",
        "notify_only": True,
        "last_known_build": 0,
        "auto_install": False,
        "auto_install": False,        # download + install when new build found
        "auto_install_wait_stop": True, # wait for server to stop before installing
    },
    "auto_restart": {
        "enabled": False,
        "on_crash": True,
        "crash_delay_sec": 5,
        "scheduled": [],          # list of "HH:MM" strings
        "warn_minutes": [10, 5, 1],
        "memory_restart": False,
        "memory_threshold_mb": 4096,
    },
    "ui": {
        "theme": "dark",
        "accent_color": "#00D4FF",
        "window_width": 1280,
        "window_height": 800,
    },
}

CONFIG_PATH = Path.home() / ".fivem_manager" / "config.json"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH) as f:
                stored = json.load(f)
            return _deep_merge(DEFAULT_CONFIG, stored)
        except Exception:
            pass
    return dict_deep_copy(DEFAULT_CONFIG)


def save_config(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


def _deep_merge(base: dict, override: dict) -> dict:
    result = dict_deep_copy(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def dict_deep_copy(d: dict) -> dict:
    return copy.deepcopy(d)
