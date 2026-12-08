"""Shared paths and config. Works both from source and as a PyInstaller exe."""
import os
import sys
import json
import secrets

FROZEN = getattr(sys, "frozen", False)
# Where the user's data lives (config, database, logs, reports): next to the exe.
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
# Where bundled read-only files live (templates, static): inside the exe.
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)

CONFIG_PATH = os.path.join(APP_DIR, "config.json")

DEFAULT_CONFIG = {
    "server_host": "127.0.0.1",
    "server_port": 0,  # 0 = pick a free port automatically
    "watch_directory": "./watched_folder",
    "reports_directory": "./reports",
    "logs_directory": "./logs",
    "secret_key": "",
    "high_risk_extensions": [".exe", ".sh", ".bat", ".ps1", ".dll", ".py"],
}


def _save(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    # Generate a real secret key on first run (or if the placeholder is still there).
    key = cfg.get("secret_key", "")
    if not key or key.startswith("change-this"):
        cfg["secret_key"] = secrets.token_hex(32)
        _save(cfg)
    elif not os.path.exists(CONFIG_PATH):
        _save(cfg)
    return cfg


def resolve(path_from_config: str) -> str:
    return os.path.abspath(os.path.join(APP_DIR, path_from_config))


config = load_config()
WATCH_DIR = resolve(config["watch_directory"])
REPORTS_DIR = resolve(config["reports_directory"])
LOGS_DIR = resolve(config["logs_directory"])
for _d in (WATCH_DIR, REPORTS_DIR, LOGS_DIR):
    os.makedirs(_d, exist_ok=True)
