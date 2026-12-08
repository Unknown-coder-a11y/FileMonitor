import os
import json
import hashlib
import logging
import threading
import urllib.request

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from common import APP_DIR, WATCH_DIR, LOGS_DIR, config

logger = logging.getLogger("agent")
_h = logging.FileHandler(os.path.join(LOGS_DIR, "agent.log"), encoding="utf-8")
_h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(_h)
logger.setLevel(logging.INFO)

SERVER_URL = None  # set by start_agent()
DEBOUNCE_SECONDS = 0.6  # editors fire several events per save; wait until they settle


def calculate_sha256(path):
    if not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def send_log(event_type, file_path, file_hash):
    body = json.dumps({"event_type": event_type, "file_path": file_path,
                       "file_hash": file_hash}).encode("utf-8")
    req = urllib.request.Request(SERVER_URL, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status not in (200, 201):
                logger.warning(f"Сервер буцаасан төлөв: {resp.status} | {body!r}")
    except Exception as e:
        logger.error(f"Сервер рүү илгээхэд алдаа гарлаа: {e}")
        print(f"[АЛДАА] Сервер рүү холбогдож чадсангүй: {e}")


class FileMonitorHandler(FileSystemEventHandler):
    """Collapses bursts of raw events into one real created/modified/deleted event."""

    def __init__(self):
        self.lock = threading.Lock()
        self.timers = {}
        self.known = {}  # path -> last known hash
        self._baseline()

    def _baseline(self):
        # Remember files already present so they aren't reported as "created" on startup.
        for root, _, files in os.walk(WATCH_DIR):
            for name in files:
                p = os.path.join(root, name)
                self.known[p] = calculate_sha256(p)

    @staticmethod
    def _rel(path):
        try:
            return "./" + os.path.relpath(path, APP_DIR).replace("\\", "/")
        except ValueError:
            return path

    def _schedule(self, path):
        with self.lock:
            old = self.timers.pop(path, None)
            if old:
                old.cancel()
            t = threading.Timer(DEBOUNCE_SECONDS, self._process, (path,))
            t.daemon = True
            self.timers[path] = t
            t.start()

    def _process(self, path):
        with self.lock:
            self.timers.pop(path, None)
        rel = self._rel(path)
        if not os.path.isfile(path):
            if path in self.known:
                del self.known[path]
                print(f"[УСТГАСАН] {rel}")
                send_log("deleted", rel, None)
            return
        new_hash = calculate_sha256(path)
        if new_hash is None:
            return  # file locked/unreadable right now
        old_hash = self.known.get(path)
        self.known[path] = new_hash
        if old_hash is None:
            print(f"[ҮҮСГЭСЭН] {rel} | SHA-256: {new_hash}")
            send_log("created", rel, new_hash)
        elif old_hash != new_hash:
            print(f"[ӨӨРЧЛӨГДСӨН] {rel} | SHA-256: {new_hash}")
            send_log("modified", rel, new_hash)

    def on_created(self, e):
        if not e.is_directory:
            self._schedule(e.src_path)

    def on_modified(self, e):
        if not e.is_directory:
            self._schedule(e.src_path)

    def on_deleted(self, e):
        if not e.is_directory:
            self._schedule(e.src_path)

    def on_moved(self, e):
        if not e.is_directory:
            self._schedule(e.src_path)
            self._schedule(e.dest_path)


def start_agent(port):
    global SERVER_URL
    SERVER_URL = f"http://{config['server_host']}:{port}/api/log"
    observer = Observer()
    observer.schedule(FileMonitorHandler(), path=WATCH_DIR, recursive=True)
    observer.daemon = True
    observer.start()
    print(f"Агент ажиллаж эхэллээ. Хянаж буй хавтас: '{WATCH_DIR}'")
    return observer
