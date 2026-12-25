"""Run the API and local-only aria2 together under tini."""
import copy
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import time
from urllib.request import Request, urlopen

import yaml


def health():
    cfg = yaml.safe_load(Path(os.environ["DM_CONFIG"]).read_text())
    with urlopen("http://127.0.0.1:40320/manifest.json", timeout=2) as response:
        if not json.load(response).get("name"):
            raise RuntimeError("Missing web manifest")
    rpc = cfg["aria2"]
    body = json.dumps({"jsonrpc": "2.0", "id": "health", "method": "aria2.getVersion",
                       "params": ["token:" + rpc["rpc_secret"]]}).encode()
    request = Request(f"http://127.0.0.1:{int(rpc['rpc_port'])}/jsonrpc",
                      data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=2) as response:
        if not json.load(response).get("result", {}).get("version"):
            raise RuntimeError("aria2 RPC unavailable")


def initialize():
    sys.path.insert(0, str(Path.cwd() / "backend"))
    from config import CONFIG_PATH, DEFAULT_CONFIG, save_config
    if not os.getuid() or not os.getgid():
        sys.exit("Set nonzero PUID and PGID.")
    os.umask(0o077)
    for folder in ("/config", "/downloads"):
        if not os.access(folder, os.W_OK | os.X_OK):
            sys.exit(f"Check ownership of {folder} for {os.getuid()}:{os.getgid()}")
    for folder in ("tools", "logs"):
        (CONFIG_PATH.parent / folder).mkdir(mode=0o700, exist_ok=True)
    if not CONFIG_PATH.exists():
        if Path(os.environ["DM_DB"]).exists():
            sys.exit("Database exists without configuration. Restore the matching config.yml.")
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["downloads"].update(default_destination="/downloads", allowed_paths=["/downloads"],
                                priority_interface_enabled=True, priority_decided=True)
        cfg["auth"]["jwt_secret"] = secrets.token_hex(32)
        cfg["aria2"]["rpc_secret"] = secrets.token_hex(32)
        save_config(cfg)
    else:
        cfg = yaml.safe_load(CONFIG_PATH.read_text())
        if not cfg["auth"].get("jwt_secret") or cfg["aria2"].get("rpc_secret") in (
                None, "", "download-manager-secret"):
            sys.exit("Restore a valid configuration with private secrets.")
    if cfg["server"]["port"] != 40320:
        sys.exit("Keep the internal port at 40320. Set DM_PORT on the host.")


def main():
    initialize()
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    children = []
    try:
        children.append(subprocess.Popen(["/bin/bash", "start-aria2.sh"]))
        children.append(subprocess.Popen([sys.executable, "main.py"], cwd="backend"))
        while not stopping:
            if any(child.poll() is not None for child in children):
                print("A service exited unexpectedly. Stopping the container.", file=sys.stderr)
                return 1
            time.sleep(0.3)
        return 0
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=25)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    if sys.argv[1:] == ["health"]:
        health()
    else:
        sys.exit(main())
