# File Monitor

Watches a folder, records every created / modified / deleted file with its SHA-256 hash, and shows it all on a login-protected web dashboard (with CSV / Excel export).

## For users: running it

1. Unzip the download anywhere (e.g. your Desktop).
2. Double-click **FileMonitor** (`FileMonitor.exe` on Windows).
3. Your browser opens the dashboard (the address, with an automatically chosen port, is also printed in the console window). The first time, the black console window shows your **admin** and **viewer** passwords (also saved in `initial_passwords.txt`). Save them, then delete that file.
4. Drop files into the `watched_folder` that appears next to the program. They show up on the dashboard.
5. To stop: close the console window (or Ctrl+C).

No Python, no installs, no internet needed. Everything it creates (`config.json`, `database.db`, `logs/`, `reports/`, `watched_folder/`) sits next to the program.

**First-launch warnings**
- *Windows:* SmartScreen may say "unknown publisher" -> **More info -> Run anyway**. Firewall prompt: choose Cancel/Block; it only uses your own machine.
- *macOS:* if blocked, right-click the file -> **Open** -> Open. If it won't run: `chmod +x FileMonitor` in Terminal first.
- *Linux:* `chmod +x FileMonitor && ./FileMonitor`

**Settings** are in `config.json` (watched folder, port, which extensions count as high risk). Restart after editing.

**Forgot a password?** Run `FileMonitor --reset-password admin` from a terminal; it prints a new one.

**Port:** `server_port` is `0` by default, meaning a free port is picked every launch. Set a number (e.g. `8080`) if you want a fixed address you can bookmark.

**Other modes** (optional): `--server-only` (dashboard only), `--agent-only` (watcher only; needs a fixed `server_port`, sends to `server_host` in config.json), `--no-browser`.

## For the developer: building

PyInstaller can only build for the OS it runs on.

- **All three at once (easiest):** push this folder to a GitHub repo -> *Actions* tab -> *Build executables* -> *Run workflow*. Download the Windows / macOS / Linux zips from the run's artifacts. (Free.)
- **Locally:** `build.bat` on Windows, `./build.sh` on macOS/Linux. Output is in `dist/`.
- **Run from source:** `pip install -r requirements.txt` then `python main.py`.

Project layout: `main.py` (launcher), `server.py` (Flask dashboard + API), `agent.py` (folder watcher), `common.py` (paths/config), `templates/`, `static/` (Bootstrap bundled for offline use).

## Notes
- The dashboard listens on 127.0.0.1 only (this machine). HTTPS was removed because a self-signed certificate on localhost adds a large dependency and no real protection.
- Existing files in the watched folder when the program starts are treated as the baseline, not logged as "created".
