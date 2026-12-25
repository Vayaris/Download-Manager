# Linux installation

For a container installation, follow the [Docker Compose guide](docker.md).

## Requirements

- Ubuntu 20.04+ or Debian 11+
- Python 3.10 or newer
- Root access and systemd recommended
- A reachable download destination, usually under `/mnt` or `/opt/download-manager/downloads`
- An AllDebrid API key for debrid and torrent workflows
- Docker only when using the optional Signal integration
- A bundled ffmpeg and an application-local Deno only when using the optional direct YouTube engine; no system multimedia package is required

## Install

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/Vayaris/download-manager/main/install.sh)
```

The installer asks for the HTTP port (`40320` by default), installs system dependencies, prepares an immutable release with its own Python environment, configures `download-manager.service` and `download-manager-aria2.service`, then starts the application. It does not configure, restart or modify Plex/Jellyfin services.

Open `http://<SERVER_IP>:40320` and create the administrator account on first launch.

To install from a local clone:

```bash
git clone https://github.com/Vayaris/Download-Manager.git
cd Download-Manager
sudo bash install.sh
```

## First-run checks

Keep the port private until you have set an administrator password. Use a TLS reverse proxy for remote access and forward WebSocket upgrades. Keep the aria2 RPC port private.

Verify both units with `systemctl is-active download-manager download-manager-aria2`. Open the UI and check **Settings → Updates and diagnostics**. If the interface loads but transfers do not start, check [Troubleshooting](troubleshooting.md).
