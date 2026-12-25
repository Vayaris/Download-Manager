# Media and integrations

## AllDebrid

Enter the API key in Settings → AllDebrid. Keep the key private. Torrent resolution happens remotely. Local transfers start when direct links are available.

## Plex and Jellyfin

Settings supports one active media provider at a time:

- **Plex:** server URL and Plex token
- **Jellyfin:** server URL and API key

The media tab lists libraries, allows favorites with drag-and-drop ordering, and suggests likely libraries from completed download destinations. Automatic refresh is disabled by default; when enabled, recommended libraries are refreshed only after the entire download queue has reached a terminal state.

If Jellyfin runs in Docker and sees different paths from Download Manager, add a path mapping in the Jellyfin settings. For example, map the host destination `/mnt/movies` to the container path `/media/movies`. Unmatched destinations are reported on the media page instead of triggering a global library scan.

Media credentials are stored server-side and are never returned to the browser. Download Manager calls the configured API but does not restart or reconfigure the media server.

![Example library list](images/plex.png)

## Notifications

The Webhooks section has a master on/off switch. Supported formats are Discord, Slack, Telegram, Gotify, ntfy, Signal and generic JSON. Events can be enabled for completed downloads, failed downloads and completed packages.

Members of a package do not emit individual completion notifications. The package sends one final event after all members have completed or failed.

## YouTube downloads

Paste one public YouTube video, Short, playlist or channel URL in the regular download composer. Download Manager first analyzes the source and opens a searchable selection dialog. Duplicate videos already active or completed are unchecked by default, the source order is preserved, and at most 500 videos can be submitted at once. Two or more selected videos become one package and therefore emit one final package notification.

A `watch` URL containing a playlist lets you choose between the current video and the full playlist. Channel URLs can be filtered to videos, Shorts, or both. Live, upcoming, private and otherwise unavailable entries are ignored.

Two engines are available:

- **AllDebrid:** attempted first when selected. Download Manager handles streaming choices and delayed links, then automatically falls back to its local direct engine when AllDebrid explicitly reports that YouTube is unsupported.
- **Direct (yt-dlp):** disabled by default. Enable it under **Settings > YouTube** after installing the checked dependencies. The compatible profile favors MP4/H.264 with audio; the enriched MKV profile keeps the best video, one best non-descriptive audio track per available language, all manual subtitles, and French/English automatic subtitles.

The direct engine defaults to two concurrent jobs and has a separate per-download speed limit in MiB/s. Most public videos work anonymously, but YouTube can require authentication for selected videos or server IP addresses. In that case, import a Netscape-format `cookies.txt` under **Settings > YouTube**. Download Manager stores it as `/opt/download-manager/config/youtube-cookies.txt` with mode `0600`, never returns its contents through the API, and gives each yt-dlp worker a private temporary copy.

Cookie setup takes five steps:

1. Install [Get cookies.txt LOCALLY for Chrome/Chromium](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) or [cookies.txt for Firefox](https://addons.mozilla.org/firefox/addon/cookies-txt/).
2. Open a private/incognito window and sign in to YouTube, preferably with a dedicated account.
3. In the same tab, open [youtube.com/robots.txt](https://www.youtube.com/robots.txt).
4. Export `cookies.txt` with the extension, then close the private window without reopening that session.
5. Import the file under **Settings > YouTube**.

Download Manager validates the Netscape format and discards every non-YouTube cookie before storing the file. Follow the [official yt-dlp YouTube guide](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies) when renewing it. Do not install the obsolete Chrome extension named **Get cookies.txt** without **LOCALLY**; the yt-dlp project reports that old extension as malware.
