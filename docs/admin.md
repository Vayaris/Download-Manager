# Administration

## Configuration

The main configuration file is `/etc/download-manager/config.yml`. Most values should be managed from the web Settings page.

```yaml
server:
  host: "0.0.0.0"
  port: 40320
  cors_origins: []
  trusted_proxies: []

alldebrid:
  enabled: false
  api_key: ""

downloads:
  simultaneous: 3
  download_segments: 1
  speed_limit: 0
  priority_interface_enabled: true
  max_retries: 3
  retry_delay_seconds: 5
  skip_nfo_files: true
  existing_file_check_enabled: true
  stalled_timeout_hours: 3
  default_destination: "/opt/download-manager/downloads"
  allowed_paths:
    - "/mnt"
    - "/opt/download-manager/downloads"

youtube:
  direct_enabled: false
  max_concurrent: 2
  speed_limit: 0
```

Important ranges and behavior:

| Setting | Accepted value | Notes |
|---|---|---|
| `simultaneous` | `1` to `20` | Concurrent local downloads |
| `download_segments` | `1` to `16` | Connections per file |
| `speed_limit` | `0` or MiB/s | Aggregate local aria2 limit; `0` is unlimited |
| `max_retries` | `0` to `20` | Captured when a new download is created |
| `retry_delay_seconds` | `0` to `3600` | Base delay for progressive retries |
| `existing_file_check_enabled` | `true` or `false` | Protect existing destination files; disabling it permits overwrite without another prompt |
| `stalled_timeout_hours` | `0` to `168` | No-progress timeout; `0` disables the watchdog |
| `youtube.max_concurrent` | `1` to `4` | Concurrent direct yt-dlp workers; default `2` |
| `youtube.speed_limit` | `0` or MiB/s | Per direct YouTube download; `0` is unlimited |

Existing installations keep their configuration during installer updates. Missing keys are supplied by application defaults and saved when changed through the interface.

## Paths and service

| Path | Purpose |
|---|---|
| `/opt/download-manager/current` | Atomic link to the active immutable release |
| `/opt/download-manager/releases` | Current and previous application releases |
| `/opt/download-manager/venvs` | Versioned Python environments |
| `/opt/download-manager/config/downloads.db` | SQLite database |
| `/opt/download-manager/config/aria2.session` | aria2 recovery session |
| `/opt/download-manager/config/youtube-cookies.txt` | Optional YouTube authentication cookies; mode `0600` |
| `/etc/download-manager/config.yml` | Runtime configuration and integration secrets |
| `/var/lib/download-manager/repository.git` | Private bare repository used by verified updates |
| `/var/backups/download-manager` | Update configuration and SQLite backups |
| `/var/log/download-manager` | aria2/application logs |
| `/opt/download-manager/tools/deno/deno` | Verified Deno runtime for optional direct YouTube downloads |

Useful commands:

```bash
systemctl status download-manager
systemctl status download-manager-aria2
systemctl restart download-manager
journalctl -u download-manager -f
journalctl -u download-manager-aria2 -f
```

Admin CLI:

```bash
cd /opt/download-manager/current/backend
/opt/download-manager/venv/bin/python dm-cli.py reset-admin
/opt/download-manager/venv/bin/python dm-cli.py list-ips
/opt/download-manager/venv/bin/python dm-cli.py unblock 1.2.3.4
/opt/download-manager/venv/bin/python dm-cli.py unblock-all
```

## Storage and backups

Check the mounted volume with `findmnt -T /path/to/destination` before granting write access. For nonstandard disks, list mount points in `downloads.required_mounts`. A directory that remains after unmounting can belong to the system disk.

For a consistent private backup, wait for an empty queue, stop the two Download Manager units during a maintenance window, then copy configuration and application state including the SQLite database and aria2 session. Preserve ownership and permissions. Restart aria2 before the application. Test restoration on a separate machine before you rely on the backup.

A portable settings export excludes credentials and source links. It can contain private paths. Import replaces favorites and merges optional history summaries.

## Updates

Using Docker? Follow the [container upgrade procedure](docker.md#updates-and-recovery). The steps below apply to native installations.

Use **Settings > Updates > Check for updates**. When a newer GitHub release is available, the interface shows its changelog, installs it, restarts Download Manager if required, and reloads the page.

Updates run in an independent systemd unit. The requested GitHub tag and commit are verified, then a fresh release and Python environment are prepared before the short service interruption. Download Manager snapshots the configuration, SQLite database and service units before switching atomic links. If FastAPI or aria2 does not pass its health check, the previous links, database, configuration and units are restored automatically. The two previous runtimes and three most recent update backups are retained.


For a manual update:

```bash
git clone https://github.com/Vayaris/Download-Manager.git
cd Download-Manager
sudo bash install.sh --upgrade
```

Back up `/etc/download-manager/config.yml` and `/opt/download-manager/config/downloads.db` before a manual recovery or migration.

## Security notes

- Authentication is mandatory; TOTP 2FA can be enabled per account.
- Five failed login attempts within 15 minutes block the source IP for four hours.
- Browser sessions use HttpOnly, SameSite cookies; bearer JWTs remain available for the admin CLI. Sessions currently last seven days and are revoked after a password change.
- File operations are constrained to configured allowed paths.
- Webhook targets are checked to reduce SSRF risk.
- Dependencies are locked and audited in CI; browser assets, including fonts, are served locally.
- CORS is disabled by default. Configure explicit origins and trusted proxies when using a reverse proxy.
- Imported YouTube cookies are account credentials. They stay server-side with mode `0600`; use a dedicated account and delete them when no longer required.
- The service runs as `root` to support mounts and arbitrary configured destinations. Do not expose port `40320` directly to the public Internet; use a firewall and a properly configured HTTPS reverse proxy.
