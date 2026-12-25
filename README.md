<p align="center">
  <img src="docs/images/mark.svg" width="88" alt="">
</p>

<h1 align="center">Download Manager</h1>

<p align="center">
  <strong>Manage downloads on your Linux server from a browser or phone.</strong><br>
  Queue links, magnets and torrent files, choose a destination and refresh your media library when the queue finishes.
</p>

<p align="center">
  <a href="https://github.com/Vayaris/Download-Manager/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Vayaris/Download-Manager?color=b7663f"></a>
  <a href="https://github.com/Vayaris/Download-Manager/actions/workflows/quality.yml"><img alt="Quality checks" src="https://github.com/Vayaris/Download-Manager/actions/workflows/quality.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-b7663f"></a>
</p>

<p align="center">
  <a href="docs/docker.md"><strong>Docker Compose</strong></a> · <a href="#install">Native Linux</a> ·
  <a href="https://vayaris.github.io/Download-Manager/">Documentation</a> ·
  <a href="#interface-tour">Screenshots</a> ·
  <a href="docs/changelog.md">What's new in v4</a> ·
  <a href=".github/SUPPORT.md">Get help</a>
</p>

![The download queue in dark mode with two active transfers and a third waiting for a slot](docs/images/queue.png)

## From a link to your library

Paste several links, drop a torrent file onto the same form and give the batch a name. Pick a folder on your server and review any duplicates. You can close the browser once the jobs are queued. The server keeps working.

| Source | What happens next |
| --- | --- |
| Direct links | Submit one file or group several links into a single batch. |
| Magnets and `.torrent` files | AllDebrid resolves the source remotely. Once links are ready, aria2 downloads the files to your server. |
| YouTube videos and Shorts | Choose AllDebrid or enable the optional direct engine powered by yt-dlp. |
| Playlists and channels | Search the list, skip duplicates and select up to 500 videos in source order. |

A single source with multiple files becomes a package automatically. You get one progress view and, if enabled, one final notification for the package.

> **Do I need AllDebrid?** Magnets, torrents and debrid links require an AllDebrid API key. The optional direct YouTube engine has its own dependencies and settings. Plex and Jellyfin are optional.

## What changes with v4?

### See how long the whole queue will take

Suppose you add **ten files** and allow **two simultaneous transfers**. The remaining-time estimate includes the eight waiting files as well as the two in progress. You can also check each batch separately.

When a file size is missing, Download Manager can estimate it from at least two comparable files in the batch. Blocked jobs are excluded. Estimates help you plan, while storage checks and file operations use separate safeguards.

### Keep working when a disk goes offline

If a destination is missing, full or read-only, jobs that need it wait while eligible transfers continue. Download Manager rechecks storage every 15 seconds. After a restart it reconciles the queue with aria2 and preserves manual pauses.

A retry that never created a file can proceed without an overwrite prompt. When a real file conflict exists, keep both copies or explicitly confirm replacement. If the application cannot identify a partial file reliably, it protects the existing data.

### Browse folders during a transfer

Set an aggregate aria2 limit in MiB/s and enable adaptive interface priority. Repeated slow folder scans can temporarily reserve up to 20% of that limit. With a **50 MiB/s** cap, the effective limit can fall to **40 MiB/s** and then return in **2.5 MiB/s** steps. Direct YouTube downloads have separate limits.

[Read the complete v4 release notes](docs/changelog.md) · [Browse previous releases](docs/history.md)

## Interface tour

The screenshots and animation use fictional files and libraries. The interface is available in **English and French**.

![Animated tour showing the queue, destination browser, appearance settings and Plex libraries](docs/images/tour.gif)

### Choose a destination

Browse allowed local folders and mounted shares. Pin frequently used destinations, reorder them and revisit recent folders from another device. Favorites belong to your account.

![Folder picker showing a sample media library with four destination folders](docs/images/folders.png)

### Make it yours

Choose **Amber**, **Ocean** or **Forest** independently of light, dark or system mode. Appearance preferences stay in each browser. Switch between Downloads, media libraries and Settings without losing a draft.

| Ocean · Light | Forest · Dark |
| --- | --- |
| [![Ocean palette in light mode](docs/images/ocean.png)](docs/images/ocean.png) | [![Forest palette in dark mode](docs/images/foret.png)](docs/images/foret.png) |

<details>
<summary>Preview the mobile layout and appearance controls</summary>

<p align="center"><img src="docs/images/mobile.png" width="290" alt="Mobile download queue"></p>

![Palette, mode and layout controls](docs/images/settings.png)

</details>

## Integrations

### Plex and Jellyfin

Connect one media server at a time. Pin libraries for quick access or refresh them manually. Automatic refresh is off by default. When enabled, it waits until the queue finishes and targets suggested libraries.

For example, if Download Manager writes to `/mnt/movies` and Jellyfin sees the same directory as `/media/movies`, add a path mapping so the application can match completed files to the right library.

![Plex library view with a pinned library and individual refresh controls](docs/images/plex.png)

### YouTube

The direct engine offers a compatible MP4 profile and an MKV profile that can retain multiple audio languages and subtitles. A video link that includes a playlist lets you choose between that video and the full list.

[Configure YouTube and its dependencies](docs/integrations.md#youtube-downloads)

### Notifications

The notification bell keeps up to 50 grouped events per browser. Browser notifications require permission and a secure context. For server-side delivery, choose Discord, Slack, Telegram, Gotify, ntfy, Signal or a generic JSON webhook.

[Set up integrations](docs/integrations.md) · [Explore all screenshots](docs/gallery.md)

## Install

### Docker Compose

Run the web interface and aria2 together on Linux AMD64 or ARM64. Keep state in a private folder and store media separately. The default web port is bound to localhost.

[Docker quick start and updates](docs/docker.md) · [Compose file](compose.yaml) · [Container checks](https://github.com/Vayaris/Download-Manager/actions/workflows/container.yml)

### Native Linux

Use a Debian or Ubuntu server with systemd, Git, Python 3.10 or newer and a writable destination. Review the [Linux installation guide](docs/install.md) and [installer](install.sh) before granting root access.

```bash
git clone https://github.com/Vayaris/Download-Manager.git
cd Download-Manager
sudo bash install.sh
```

The installer asks for a port and sets up two services, Download Manager and aria2. The default web address is `http://<server-ip>:40320`.

### Your first download

1. Open the web interface on a trusted network and create the administrator account.
2. In **Settings → Destinations and storage**, select a writable folder. Check that the intended disk is mounted.
3. In **Settings → AllDebrid**, enter your key if your source requires it.
4. Open **Downloads**, paste a link to a small file you own, confirm the destination and select **Add**.
5. Check **History** and verify the file on disk before enabling automatic library refresh.

## Configuration

Most options are available in Settings. The server configuration lives in `/etc/download-manager/config.yml`.

| Setting | Purpose |
| --- | --- |
| `downloads.allowed_paths` | Limit the locations users can browse and select. |
| `downloads.required_mounts` | Identify mount points that must be present before writing. |
| `downloads.simultaneous` | Allow 1 to 20 concurrent local downloads. |
| `downloads.speed_limit` | Set the shared aria2 limit in MiB/s. Zero means unlimited. |
| `downloads.priority_interface_enabled` | Allow temporary bandwidth reservation when a positive cap is set. |
| `youtube.max_concurrent` | Run 1 to 4 direct YouTube workers independently of aria2. |

[Configuration reference and service paths](docs/admin.md) · [Queue and duplicate handling](docs/downloads.md)

## Updates

For Docker installations, use the [Compose upgrade instructions](docs/docker.md#updates-and-recovery). The following procedure applies to native installations.

Back up the configuration, SQLite database and aria2 session before upgrading. A portable settings export can transfer preferences and favorites, but omits credentials and source URLs.

Open **Settings → Updates and diagnostics** to check for releases and review the changes. See the [upgrade and recovery guide](docs/admin.md#updates) for manual updates and rollback behavior.

## Troubleshooting

<details>
<summary>How do I check that both services are running?</summary>

```bash
systemctl is-active download-manager download-manager-aria2
```

Both should report `active`. If transfers are still progressing during a brief warning, check Services under **Settings → Updates and diagnostics** before submitting the same source again.

</details>

<details>
<summary>Why is a transfer waiting for storage?</summary>

Verify the mounted device, available space and write permissions. A directory can remain visible after its disk has been disconnected. Confirm the mount before changing permissions or creating folders.

</details>

<details>
<summary>Why is a completed file missing from my media library?</summary>

Check that the media server can traverse the parent directories and read the completed file. Confirm that the library points to the same storage, then refresh it. An `.aria2` file contains transfer state, not playable media.

</details>

[More troubleshooting steps](docs/troubleshooting.md) · [Ask for help](.github/SUPPORT.md) · [Report a security issue privately](.github/SECURITY.md)

## Development

FastAPI serves the browser interface and sends queue updates over WebSocket. SQLite stores application state. A separately supervised aria2 service handles local transfers through RPC.

- [Architecture and API](docs/architecture.md) — follow a submission from the browser to disk.
- [Contributing](docs/contributing.md) — run the Python, JavaScript and browser tests.
- [Validation scenarios](docs/validation.md) — reproduce storage, interruption and upgrade checks.
- [Roadmap](docs/roadmap.md) · [Code of conduct](.github/CODE_OF_CONDUCT.md) · [MIT license](LICENSE)
