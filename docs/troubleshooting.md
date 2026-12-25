# Troubleshooting

```bash
systemctl status download-manager
journalctl -u download-manager -n 100 --no-pager
tail -n 100 /var/log/download-manager/aria2.log
```

If a destination is unavailable, verify the mount first and confirm that its path is included in `downloads.allowed_paths`. For speed-limit issues, use the status shown in Settings: it reports the value effectively read back from aria2, not the speed of AllDebrid's remote cache.

If the interface reports that only the real-time connection is unavailable while downloads still work, enable WebSocket forwarding for `/ws/downloads` in the reverse proxy. In Nginx Proxy Manager, turn on **Websockets Support** for the proxy host. The Downloads page falls back to a lightweight three-second HTTP snapshot poll after five seconds, but WebSocket support remains the preferred configuration.

## The engine is slow to respond

Check whether bytes are still increasing. Open Services in Settings and compare queue status with the aria2 unit. Do not start a duplicate job while an existing transfer is progressing.

## A file is waiting for storage

Confirm the mount source and available bytes, then check directory permissions as the service account. Other eligible jobs can continue while storage is rechecked every 15 seconds. Never create a replacement directory on an unmounted volume.

## Plex cannot see completed files

Confirm that the library points to the same storage. Check directory traversal and file read access for the media service before refreshing the library. Avoid recursive permission changes. A control file ending in `.aria2` is not a playable video.

## A retry requests confirmation

Compare the existing path and job state before overwriting. Choose a separate name when ownership is uncertain. Keep partial data and control files together while investigating.
