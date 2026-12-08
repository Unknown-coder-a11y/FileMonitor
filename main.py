"""File Monitor launcher: starts the web server and the file-watching agent together."""
import sys
import time
import socket
import argparse
import threading
import webbrowser

# Make Mongolian text print correctly on any Windows console.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

from common import APP_DIR, WATCH_DIR, config  # noqa: E402


def port_in_use(host, port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def main():
    ap = argparse.ArgumentParser(description="File Monitor")
    ap.add_argument("--server-only", action="store_true", help="run only the web dashboard/server")
    ap.add_argument("--agent-only", action="store_true", help="run only the file watcher (sends to server in config.json)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    ap.add_argument("--reset-password", metavar="USERNAME", help="set a new random password for a user and exit")
    args = ap.parse_args()

    host, port = config["server_host"], int(config["server_port"])

    if args.reset_password:
        import server
        server.init_db()
        pw = server.reset_password(args.reset_password)
        print("No such user." if pw is None else f"New password for '{args.reset_password}': {pw}")
        return

    print("=" * 60)
    print(" File Monitor")
    print(f" Data folder: {APP_DIR}")
    print("=" * 60)

    if not args.agent_only:
        if port != 0 and port_in_use(host, port):
            print(f"\nPort {port} is already in use (is File Monitor already running?).")
            print("Close the other copy, or change 'server_port' in config.json.")
            input("Press Enter to exit...")
            return
        import server
        from werkzeug.serving import make_server
        creds = server.init_db()
        httpd = make_server(host, port, server.app, threaded=True)
        port = httpd.server_port  # the real port (matters when config says 0 = auto)
        url = f"http://{host}:{port}"
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        print(f"\nDashboard: {url}")
        if creds:
            print("\n*** FIRST RUN - login details (also saved to initial_passwords.txt) ***")
            for k, v in creds.items():
                print(f"    {k}  /  {v}")
            print("***********************************************************************")
        if not args.no_browser:
            threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    if not args.server_only:
        if port == 0:
            print("--agent-only needs a fixed 'server_port' (not 0) in config.json.")
            input("Press Enter to exit...")
            return
        import agent
        agent.start_agent(port)

    print("\nRunning. Press Ctrl+C (or close this window) to stop.\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping...")


if __name__ == "__main__":
    main()
