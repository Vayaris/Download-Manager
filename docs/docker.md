# Docker Compose

Download Manager runs its web server and aria2 in one Linux container. Both processes use the same user and see the same destination paths. Only the web port is published. The aria2 RPC endpoint stays on the container's loopback interface.

## First installation

Use a Linux AMD64 or ARM64 machine with Docker Engine and Docker Compose v2. Run the following as a regular user with permission to use Docker. Use an empty directory on a local disk.

```bash
mkdir download-manager
cd download-manager
curl -fsSLo compose.yaml https://raw.githubusercontent.com/Vayaris/Download-Manager/main/compose.yaml
mkdir -m 700 config
mkdir -m 755 downloads
printf 'PUID=%s\nPGID=%s\n' "$(id -u)" "$(id -g)" > .env
docker compose config --quiet
docker compose pull
docker compose up -d --wait
docker compose ps
```

Open [the local web interface](http://127.0.0.1:40320) on the Docker host. Create the first administrator before sharing access. On a headless server, use an SSH tunnel from your computer, replacing `user@server` with the SSH account.

```bash
ssh -N -L 40320:127.0.0.1:40320 user@server
```

For access on a trusted LAN, set `DM_BIND` to the server's LAN address in `.env` and run `docker compose up -d` again. Use a TLS reverse proxy for remote access. Do not expose aria2 or mount the Docker socket.

## Settings and persistence

| Variable | Default | Purpose |
| --- | --- | --- |
| PUID / PGID | 1000 / 1000 | Numeric non-root user and group with write access to both directories |
| DM_BIND | 127.0.0.1 | Host address for the web interface |
| DM_PORT | 40320 | Published host port. Keep the internal server port at 40320. |
| TZ | Etc/UTC | Time zone, for example Europe/Paris |
| DM_CONFIG_DIR | ./config | Private state mapped to /config |
| DM_DOWNLOAD_DIR | ./downloads | Media directory mapped to /downloads |
| DM_IMAGE | ghcr.io/vayaris/download-manager:latest | Image or pinned digest |

On first boot the container generates independent secrets for web sessions and aria2. Configuration, SQLite, the aria2 session, cookies, tools and logs live under `/config`. Keep that folder private. Never expose it as a download destination. Do not point two installations at the same state.

The app can write only to mounted storage and temporary space. Create the host directories before startup. The container does not recursively change media ownership. If permissions fail, compare `id` with `ls -ldn config downloads`.

## Libraries and network storage

Mount SMB or NFS on the host first. Verify the actual filesystem with `findmnt -T /path/to/media` before starting Docker. An empty directory can still exist if a disk is offline. Set `DM_DOWNLOAD_DIR` to the mounted path. To use multiple disks, add individual bind mounts under `/downloads` and keep their host mounts available while the service runs.

Use the media server's reachable hostname or LAN address. Inside the container, localhost refers to Download Manager. Ensure the media service can read the files. Map paths in Jellyfin if it sees a different directory. The native SMB mounting and Signal container provisioning tools require host administration and are unavailable in this container.

## Updates and recovery

The latest tag follows successful container builds from main. To keep a known version, record the image digest with `docker image inspect ghcr.io/vayaris/download-manager:latest --format '{{index .RepoDigests 0}}'` and set `DM_IMAGE` to that value. Versioned image tags are created on future stable Git tags.

Wait for the queue to finish. Stop the container and back up the entire private configuration directory before updating. Keep a separate backup of your downloads.

```bash
docker compose stop
# Back up the configured state directory now.
docker compose pull
docker compose up -d --wait
```

To roll back, stop the container, restore compatible state if necessary and set `DM_IMAGE` to the previous digest before starting it again. The native systemd updater is disabled. A process exit stops the container so Docker can restart it. An unhealthy check alone does not trigger a restart.

## Build locally

From a repository checkout, prepare the same directories and user settings as above. Build a local image without pulling a prebuilt application image.

```bash
docker build -t download-manager:local .
DM_IMAGE=download-manager:local docker compose up -d --wait --pull never
```

For an isolated smoke test use `bash deploy/docker/smoke.sh download-manager:local` on a disposable Linux host with port 41329 available. The test creates temporary state, checks a real local transfer and recreates the container.
