<p align="center"><img src="docs/images/mark.svg" width="84" alt=""></p>

# Download Manager

**One queue for your self-hosted library.** Send links, magnets and torrent files to a Linux server. Choose a destination, follow the time left across batches and refresh Plex or Jellyfin when files arrive.

[![Quality](https://github.com/Vayaris/Download-Manager/actions/workflows/quality.yml/badge.svg)](https://github.com/Vayaris/Download-Manager/actions/workflows/quality.yml)
[![Latest release](https://img.shields.io/github/v/release/Vayaris/Download-Manager)](https://github.com/Vayaris/Download-Manager/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-b7663f)](LICENSE)

[Install](#install) · [Documentation](https://vayaris.github.io/Download-Manager/) · [Interface tour](docs/gallery.md) · [Release notes](CHANGELOG.md) · [Get help](SUPPORT.md)

![Download Manager showing two active files and one waiting for a slot](docs/images/queue.png)

## What you can do

| Task | How it works |
| --- | --- |
| Plan a batch | Resolve sources through AllDebrid, review duplicates and estimate time across pending and active files. |
| Keep the queue moving | Skip unavailable storage temporarily, recover after interruptions and protect uncertain partial files. |
| Browse during transfers | Set a limit in MiB/s and opt into adaptive bandwidth reservation for slow folder scans. |
| Organize a library | Save favorite destinations and refresh [Plex or Jellyfin](docs/integrations.md) after completion. |
| Work from a phone | Use the installable web interface in English or French with three palettes and automatic light or dark mode. |

<details>
<summary>Watch the interface tour with sample data</summary>

![Animated walkthrough of the destination picker, settings and media libraries](docs/images/tour.gif)

</details>

## Install

Use a Debian or Ubuntu server with systemd and Python 3.10+. Review the [requirements and installer](docs/install.md) before running as root.

```bash
git clone https://github.com/Vayaris/Download-Manager.git
cd Download-Manager
sudo bash install.sh
```

Open `http://<server-ip>:40320` on your trusted network and create the administrator account. Configure writable storage and add an AllDebrid key for debrid and torrent workflows.

## Configuration

Start with [destinations and downloads](docs/downloads.md), [media and YouTube](docs/integrations.md) or the [configuration reference](docs/admin.md).

## Updates

Back up your state, then open **Settings → Updates and diagnostics**. Review the [upgrade procedure](docs/admin.md#updates) and [earlier versions](HISTORY.md).

## Troubleshooting

See [common problems](docs/troubleshooting.md). Keep keys, cookies, logs and private paths out of public issues. [Report a security concern privately](SECURITY.md).

## Development

[Architecture](ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [MIT license](LICENSE)
