#!/usr/bin/env bash
# Run only against a disposable, freshly built image.
set -euo pipefail
export DM_IMAGE="${1:?Pass the local test image name}"
export PUID=$(id -u) PGID=$(id -g)
test "$PUID" -ne 0
root=$(mktemp -d)
export DM_CONFIG_DIR="$root/state" DM_DOWNLOAD_DIR="$root/files"
mkdir -m 700 "$DM_CONFIG_DIR" "$DM_DOWNLOAD_DIR"
export DM_BIND=127.0.0.1 DM_PORT=41329
unset COMPOSE_FILE
dc=(docker compose -f compose.yaml -p "dmcheck$$")
cleanup() {
  "${dc[@]}" down --timeout 55
  rm -rf -- "$root"
}
trap cleanup EXIT
"${dc[@]}" config --quiet
"${dc[@]}" up -d --wait --wait-timeout 90 --pull never
curl -fsS "http://127.0.0.1:$DM_PORT/manifest.json" >/dev/null
test -z "$("${dc[@]}" port download-manager 6800 2>/dev/null || true)"
"${dc[@]}" exec -T download-manager python - <<'PY'
import os, pathlib, yaml, json, time, urllib.request
from urllib.error import HTTPError
assert os.getuid() != 0
cfg = yaml.safe_load(pathlib.Path("/config/config.yml").read_text())
assert len(cfg["auth"]["jwt_secret"]) >= 32
secret = cfg["aria2"]["rpc_secret"]
assert len(secret) >= 32 and secret != cfg["auth"]["jwt_secret"]
def rpc(method, args):
    data = json.dumps(dict(id=1, jsonrpc="2.0", method="aria2."+method,
                           params=["token:"+secret] + args)).encode()
    return json.load(urllib.request.urlopen("http://127.0.0.1:6800/jsonrpc", data, timeout=4))["result"]
url = "http://127.0.0.1:40320/manifest.json"
gid = rpc("addUri", [[url], {"out":"fixture.json","dir":"/downloads"}])
for _ in range(50):
    if rpc("tellStatus",[gid])["status"] == "complete":
        break
    time.sleep(.2)
p = pathlib.Path("/downloads/fixture.json")
assert p.read_bytes() == urllib.request.urlopen(url,timeout=3).read()
assert p.stat().st_mode & 0o004 and not pathlib.Path(str(p)+".aria2").exists()
PY
test -s "$root/state/downloads.db"
test "$(stat -c %a "$root/state/config.yml")" = 600
test "$(stat -c %u "$root/files/fixture.json")" = "$PUID"
cp "$root/state/config.yml" "$root/before"
db=$(stat -c %i "$root/state/downloads.db")
"${dc[@]}" up -d --force-recreate --wait --wait-timeout 90 --pull never
cmp -s "$root/before" "$root/state/config.yml"
test "$db" = "$(stat -c %i "$root/state/downloads.db")"
test -s "$root/files/fixture.json"
echo "Health, transfer, permissions and persistence passed."
