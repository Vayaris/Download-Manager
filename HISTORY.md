# Download Manager · Earlier versions

[Current guide](README.md) · [GitHub releases](https://github.com/Vayaris/Download-Manager/releases)

This English guide consolidates the older READMEs and release notes. Each version links to its original source snapshot. Some snapshots contain French documentation. Historical commands and dependency versions may be obsolete.

## Using the earlier releases

**1.x** — Run the web interface on the Linux server that owns the download paths. Connect AllDebrid, select a destination and add a supported source. aria2 writes the files locally. Configure notifications and media refresh separately. The entries below identify when SMB, Signal, batch controls and duplicate protection became available.

**2.x** — Use the sidebar to switch between downloads, the media server and settings. The modern layout became the default. Choose a destination visible to the service account. If a library refresh succeeds but media is missing, check file readability and directory traversal permissions. Version 2.2.4 corrected restrictive permissions and leftover control files.

**3.x** — Open Settings to choose a palette, display mode or download limit. The limit uses MiB/s. Interface priority can temporarily reserve bandwidth for uncached folder scans. Direct YouTube downloads use separate tools. Version 3.0.2 fixed installation across filesystems.

Before upgrading, back up configuration, the SQLite database and aria2 session privately. Follow the [current update guide](README.md#updates) for supported installations.

## Release archive

### [v3.0.3](https://github.com/Vayaris/Download-Manager/tree/v3.0.3)

#### Security fixes

- Update Brotli to 1.2.1 and Certifi to 2026.10.23 to address dependency audit findings.
- Generate two-factor authentication QR codes with PyPNG instead of Pillow. The QR code remains a PNG, and Python 3.10 is still supported.

Includes the Deno installer fix from v3.0.2.

**Full changelog:** https://github.com/Vayaris/Download-Manager/compare/v3.0.2...v3.0.3

### [v3.0.2](https://github.com/Vayaris/Download-Manager/tree/v3.0.2)

#### Fixes

- Fix YouTube dependency installation failing with `Invalid cross-device link` when the service uses a private temporary mount. Deno is staged in its destination directory so it can be installed atomically.
- Keep archive checksum verification and systemd temporary directory isolation.

Verified by installing Deno with `PrivateTmp` enabled and checking that Download Manager detected Deno, yt-dlp, and FFmpeg.

### [v3.0.1](https://github.com/Vayaris/Download-Manager/tree/v3.0.1)

#### Changes

Maintenance release following v3.0.0.

- Update the application version and repository documentation to 3.0.1.
- Refresh the PWA cache namespace for this release.
- Retain the fixes and features already published in v3.0.0; no additional application behavior changes.

Validation: 95 backend tests and 14 JavaScript tests passed; Bash syntax and git diff checks passed.

### [v3.0.0](https://github.com/Vayaris/Download-Manager/tree/v3.0.0)

#### Interface and themes

- Preserve the original Amber colors in both light and dark modes; add Ocean and Forest as optional palettes.
- Add independent Light, Dark and System modes, browser-local preferences, and migration of existing light/dark choices.
- Apply appearance before the first paint and update the browser/PWA theme color.
- Keep the classic interface as a fallback and retain English/French support.
- Organize Settings into nine categories with desktop navigation, a compact mobile selector, direct fragment links, and preserved unsaved fields when switching categories.

#### Download responsiveness

- Move filesystem browsing and path resolution outside the API event loop.
- Use two dedicated browsing workers, shared scans, a bounded queue and the existing cache; timed-out scans retain their slot until they actually finish.
- Show loading promptly and prevent obsolete folder responses from replacing the current view.
- Add optional interface priority for aria2: uncached exploration temporarily reserves up to 20% of a positive speed limit, then restores it gradually.
- Distinguish configured limits, effective limits and measured throughput in MiB/s; direct YouTube limits remain separate.
- Apply the aria2 limit at startup and periodically verify it after engine restarts.

#### Reliability and security

- Preserve the v2.2.4 fix: completed media remains readable by Plex/Jellyfin, while finished `.aria2` control files are removed normally.
- Keep resume state and logs in private directories.
- Update pinned cryptography, PyJWT and urllib3 dependencies.
- Installation and updates do not reconfigure or restart Plex/Jellyfin.

#### Validation

- 95 backend tests and 14 frontend Node tests passed.
- Python dependency audit reported no known vulnerabilities at validation time.
- Desktop/mobile checks covered the three palettes, light/dark modes, system preference, persistence and navigation.
- Controlled transfer tests verified cached browsing, simultaneous submissions and temporary-limit recovery.

Aria2 can report transient speed estimates above its configured limit. The tests distinguish measured average throughput from instantaneous estimates and do not guarantee an exact cap at every instant.

### [v2.2.4](https://github.com/Vayaris/Download-Manager/tree/v2.2.4)

#### Fixes

- Files downloaded by aria2 are now readable by Plex and Jellyfin without manually changing permissions.
- `.aria2` control files are removed normally after a download completes.
- Resume support and control files are preserved for unfinished downloads.

#### Security and reliability

- Resume data and logs remain in private directories.
- The fix was verified with a real download and file access by the Plex account.
- The fix does not require changes to Plex/Jellyfin configuration or a media server restart.

### [v2.2.3](https://github.com/Vayaris/Download-Manager/tree/v2.2.3)

#### New setting

- Added the "Check existing files" switch under Settings > Downloads > Advanced settings.
- Protection remains enabled by default.
- When disabled, pending file conflicts resume and aria2 can overwrite a file with the same name without another prompt.
- Duplicate URLs and duplicate sources within batches are still detected.

#### Security and reliability

- Explicit confirmation is required before disabling protection.
- Conflict recovery persists across restarts.
- Test databases and configurations must be isolated.
- Tests fail immediately if they attempt to target the production database.

### [v2.2.2](https://github.com/Vayaris/Download-Manager/tree/v2.2.2)

#### New feature

- Added an "Always apply" checkbox to the existing-file conflict dialog.
- A single action can now ignore, download anyway, or replace all displayed conflicts.
- A global confirmation is still required before overwriting files.

#### Reliability

- Batch resolution only applies to conflicts explicitly displayed in the dialog.
- Replacement validates every path before deleting any file.
- Added backend and frontend tests covering all three batch actions.

### [v2.2.1](https://github.com/Vayaris/Download-Manager/tree/v2.2.1)

#### Jellyfin fix

- Added Docker path mappings to translate a Download Manager path such as `/mnt/films` into the path visible to Jellyfin, for example `/media/films`.
- Fixed automatic Jellyfin library refresh when Download Manager and the container use different paths.
- Jellyfin's internal paths are now displayed below each library.
- Added a clear warning when a destination matches no library, without starting a global scan.
- Automatic refresh is rearmed after correcting a path mapping.
- Existing Plex behavior is preserved.

#### Configuration

Under **Settings > Media server > Jellyfin**, add a mapping:

```text
Download Manager path: /mnt/films
Jellyfin path        : /media/films
```

The expected Jellyfin path is now shown on the libraries tab.

#### Validation

- 75 backend tests passed.
- 6 frontend tests passed.
- No changes were made to the Plex service.

### [v2.2.0](https://github.com/Vayaris/Download-Manager/tree/v2.2.0)

#### Highlights

- Reduced idle load with revised queue snapshots and WebSocket updates sent only when state changes.
- Batched aria2 calls and a persistent HTTP client reduce repeated connections and processing.
- aria2 is now supervised by a separate systemd service with a persistent resume session.
- AllDebrid and aria2 network calls no longer hold open SQLite connections.
- Atomic batch finalization prevents duplicate notifications; media refresh state survives restarts.
- Hardened updates with immutable releases, versioned Python environments, atomic switching, health checks, and automatic rollback.
- Lightweight HTTP fallback when WebSocket is interrupted, with clearer reverse proxy diagnostics.
- Separate diagnostics router, isolated torrent tracking, and recorded webhook errors.
- French storage units are displayed as Ko, Mo, Go, and To.

#### Installation and updates

New installations use two services: `download-manager.service` and `download-manager-aria2.service`. Existing installations remain compatible through the built-in transition mode. To fully migrate to the new topology, use the integrated updater or `install.sh --upgrade`.

#### Validation

- 71 backend tests passed.
- Frontend Node tests passed.
- Python, JavaScript, and shell script validation passed.
- Python dependency audit: no known vulnerabilities at release time.

Installation and updates do not configure, restart, or modify Plex or Jellyfin.

### [v2.1.0](https://github.com/Vayaris/Download-Manager/tree/v2.1.0)

#### New features

- Support for YouTube videos, Shorts, playlists, and channels in the main composer.
- Searchable selection of up to 500 videos, duplicate detection, and automatic batch grouping.
- AllDebrid downloads with streaming and delayed-link handling.
- Optional direct yt-dlp engine with compatible MP4 or multi-audio/subtitle MKV profiles.
- Secure `cookies.txt` import, filtered to YouTube domains and stored server-side with mode `0600`.
- Verified installation of an application-local Deno runtime and bundled ffmpeg.
- New favicon matching the v2 interface.

#### Reliability and security

- yt-dlp runs in isolated processes to avoid blocking the main queue.
- Automatic fallback when AllDebrid does not support a YouTube URL.
- Fallback format selectors for videos without the standard MP4 format.
- Clear messages when YouTube requires valid cookies.
- Built-in five-step guide with direct links for exporting cookies.

#### Validation

- 60 backend tests passed.
- 5 JavaScript tests passed.
- `pip-audit` reported no known vulnerabilities at release time.
- Bandit reported no medium- or high-severity findings.
- Real YouTube analysis and transfer were validated.

### [v2.0.0](https://github.com/Vayaris/Download-Manager/tree/v2.0.0)

#### Download Manager v2.0.0

Version 2 stabilizes the new interface and strengthens the architecture while retaining FastAPI, Vanilla JS, SQLite, aria2, and AllDebrid.

#### Interface

- Modern interface enabled by default on mobile, 16:9, and ultrawide screens.
- Sidebar navigation, clearer download workspace, and an improved destination explorer.
- The old v1 look remains temporarily available in account settings.
- Interface preference synchronized server-side.
- Assets and fonts served locally.

#### Reliability

- Centralized SQLite access with busy timeout and foreign keys.
- Cached configuration with atomic writes.
- Input limits for batches, paths, and forms.
- WAL-consistent SQLite backups.
- Tag installation by exact commit and automatic rollback if the service fails to return.
- CSRF fix validated for download submissions.

#### Security

- HttpOnly, SameSite browser sessions, revoked after password changes.
- Cookie-authenticated WebSocket with transitional bearer-client compatibility.
- Migration from python-jose to PyJWT.
- Locked Python/npm dependencies audited without known vulnerabilities at release time.
- CSP, anti-framing, no-sniff headers, and private permissions.

#### Quality

- 45 backend tests and 5 JavaScript tests.
- Python 3.10/3.12 CI.
- pip-audit, npm audit, and Bandit audits.
- Responsive Playwright tests for mobile, desktop, and ultrawide screens.

#### Updating

Sign in again after migration to create the new HttpOnly session. Existing databases and configurations are migrated automatically. Old look v1 remains available during the v2.1 stabilization period.

### [v2.0.0-rc.2](https://github.com/Vayaris/Download-Manager/tree/v2.0.0-rc.2)

#### v2 release candidate — revision 2

Includes all improvements from v2.0.0-rc.1 and fixes the updater runner's exit code: a failed update followed by a successful rollback now returns a nonzero status to the calling system.

#### Validation

- 44 backend tests and 5 JavaScript tests passed.
- Python/npm audits reported no known vulnerabilities at release time.
- Bandit reported no medium- or high-severity findings.
- GitHub Actions Python 3.10/3.12 and responsive Playwright checks passed.
- rc.1 rollback was exercised on the active instance, returning cleanly to v1.14.2 while Plex remained active.

### [v2.0.0-rc.1](https://github.com/Vayaris/Download-Manager/tree/v2.0.0-rc.1)

#### v2 release candidate

This preview prepares the stable v2 release without adding new application features.

#### Interface

- Modern interface enabled by default on mobile, 16:9, and ultrawide screens.
- The old v1 look remains temporarily available and synchronized with the account.
- Fonts served locally, without a Google Fonts dependency.
- A one-time sign-in is required to migrate the browser session.

#### Reliability and architecture

- Centralized SQLite access with consistent timeouts and foreign keys.
- Atomic configuration writes protected against concurrent updates.
- Leaner Settings router and isolated update service.
- WAL-consistent SQLite backups.
- Installation of a tag verified by its exact commit, with automatic rollback.

#### Security and quality

- HttpOnly, SameSite sessions, revocation after password changes, and cookie-authenticated WebSocket.
- Input limits, fail-closed disk navigation, security headers, and private permissions.
- Migration from python-jose to PyJWT and locked dependencies with no known vulnerabilities at release time.
- Python 3.10/3.12 CI, Bandit, pip-audit, npm audit, and responsive Playwright tests.

#### Validation

- 43 backend tests and 5 JavaScript tests passed.
- GitHub Actions validated before publication.
- This RC still requires testing on the active instance before promotion to stable v2.0.0.

### [v1.14.2](https://github.com/Vayaris/Download-Manager/tree/v1.14.2)

#### Improvements

- Added a compact queue completion estimate and known remaining volume.
- New global storage summary with capacity, free space, and weighted utilization.
- Per-destination space warnings based on remaining download volume.
- Direct link and magnet paste with Ctrl+V on the Downloads page.
- Recent activity expanded to five entries, with panels better suited to wide screens.
- Dedicated frontend tests added to the quality workflow.

The explorer and destination selector retain their existing behavior.

### [v1.14.1](https://github.com/Vayaris/Download-Manager/tree/v1.14.1)

#### New features

- Added the optional **Minimal premium (Beta)** interface with desktop sidebar navigation, light/dark themes, and instant return to the classic interface.
- Full-width responsive layout, 21:9 support, and better use of large screens.
- Download dashboard enhanced with available storage and six recent activities, kept visible during transfers.
- Magnets and torrents resolving to multiple files now automatically create a single batch.

#### Fixes

- Fixed magnet submission to the AllDebrid API while preserving useful error messages.
- Reduced false warnings during transient aria2 interruptions.
- Storage and SMB share checks use a time limit to avoid blocking the interface.
- My account dialog is scrollable at high zoom levels.

#### Validation

- 32 automated tests passed.
- The classic interface remains the default. The new interface stays in beta during the v1.x series before potential approval for v2.0.0.

### [v1.14.0](https://github.com/Vayaris/Download-Manager/tree/v1.14.0)

#### New features

- New structured composer for links, magnets, and `.torrent` files, with identified sources, individual removal, and a collapsible list.
- One-click favorite and recent destinations with associated disk and available free space.
- Startup dashboard showing the three latest activities when the queue is empty.
- Reliable aggregate summary of active and pending transfers and total speed.
- Discreet warnings only when WebSocket, the queue, or aria2 becomes unavailable.
- Responsive interface optimized for mobile and desktop, fully translated into French and English.

#### Technical changes

- Added a lightweight authenticated runtime-status endpoint.
- Explicit WebSocket connection-state tracking.
- New targeted tests for the Downloads workspace and health states.

#### Validation

- JavaScript and Python syntax checks passed.
- 6 targeted tests passed.
- Download Manager and aria2 validated after restart, without interrupting Plex.

### [v1.13.0](https://github.com/Vayaris/Download-Manager/tree/v1.13.0)

#### Unified submissions

- A single form now accepts direct links, magnets, and `.torrent` files.
- Multiple selection and drag-and-drop across the whole card.
- Editable torrent list before submission.
- Optional batch name from two sources onward, with automatic creation of a single batch.
- Duplicate detection and safe resolution preserved.

#### New history

- In progress and History tabs suited to mobile and desktop screens.
- Chronological grouping with collapsible batch cards.
- Summaries of successes, failures, sizes, and destinations.
- All, Today, and Failed filters with progressive loading.
- Adaptive details panel and controlled retries.
- Safe multiple selection: bulk removal always preserves downloaded files.
- Disk deletion remains an explicit individual action.

#### Technical changes

- Additive SQLite migration with history `package_id` tracking and new indexes.
- New backend service dedicated to grouped history.
- Updated PWA cache and French/English documentation.
- 22 automated tests passed.

### [v1.12.0](https://github.com/Vayaris/Download-Manager/tree/v1.12.0)

#### Safe duplicate detection

- Preflight detection of active URLs, previously downloaded files, existing destination files, and duplicate sources within batches.
- Explicit per-item resolution: ignore, download anyway, or replace.
- No automatic replacement; additional confirmation before overwriting.
- Collision handling after aria2 resolves the final filename.
- Dedicated desktop and mobile interface.
- Hardened WebSocket logs to mask JWT tokens.

#### Validation

- 15 automated tests.
- Python, JavaScript, Bash, and installation checks integrated into CI.

### [v1.11.1](https://github.com/Vayaris/Download-Manager/tree/v1.11.1)

#### Technical stabilization

- Structured, persistent diagnostics with sensitive-data masking.
- Hardened SQLite with WAL, timeouts, and concurrency tests.
- Safe updates with backups, health checks, and automatic rollback.
- Initial gradual separation of services by responsibility.
- Added GitHub CI and expanded automated coverage.

### [v1.11.0](https://github.com/Vayaris/Download-Manager/tree/v1.11.0)

#### New features

- Automatic batch creation when at least two valid sources are submitted, including mixed direct links, magnets, and `.torrent` files.
- One batch progress view and one final notification, even for large numbers of files.
- New wide destination explorer with favorites, recent paths, search, breadcrumbs, and drag-and-drop ordering.
- Favorites and recent paths now persist server-side per account and are shared between desktop and mobile.
- Dedicated mobile interface with Favorites, Explorer, and Recent tabs.

#### Reliability and settings

- Folder browsing runs outside the FastAPI event loop, with a cache and time limit to reduce blocking on slow disks or mounts.
- Read-back verification of the actual aria2 global limit, separate from the remote AllDebrid cache.
- Webhooks master switch always visible and saved immediately.
- Protection against premature batch finalization during assembly.

#### Documentation and installation

- Restructured, condensed README covering workflows, limits, paths, commands, and security precautions.
- Configuration generated by install.sh aligned with v1.11.0 settings: segments, speed, retries, NFO filtering, watchdog, Plex/Jellyfin, and automatic refresh.
- Removed the old auth.enabled setting from new configurations; authentication remains mandatory.

#### Validation

- 5 v1.11.0 automated tests passed.
- install.sh and start.sh syntax validated.
- Download Manager and Plex services checked as active; Plex was not restarted or modified.

### [v1.10.22](https://github.com/Vayaris/Download-Manager/tree/v1.10.22)

#### Fixes

- Added a configurable watchdog for downloads stuck at 100% in the In progress state.
- Verified the actual final state with aria2 before marking a download complete.
- Default timeout of 3 hours without progress, disabled with a value of 0.
- Careful cleanup of local partial files without deleting a valid final file.
- Still-active AllDebrid torrents are retained to avoid premature removal.
- Consistent finalization of partially failed batches with one final notification.

#### Validation

- Download Manager checked as active after deployment.
- Plex checked as active and unchanged.

### [v1.10.21](https://github.com/Vayaris/Download-Manager/tree/v1.10.21)

#### New feature

- Added an option, disabled by default, to automatically refresh recommended Plex/Jellyfin libraries.
- Automatic refresh starts only when the entire queue has finished: downloads, packages, and active torrents.
- Failed downloads do not block automatic refresh; only successfully completed downloads contribute to recommendations.
- Automatic refresh uses the same logic as manual recommendations already shown on the media page.

#### Interface

- New switch in media server settings.
- New Plex/Jellyfin page banner showing that automatic refresh is enabled and displaying the latest automatic refresh.
- Added French/English translations.

#### Validation

- Python AST syntax checks.
- JavaScript checks with node --check.
- Routes and public media data shape verified.
- download-manager service restarted and checked.
- Plex verified active and not directly modified.

### [v1.10.20](https://github.com/Vayaris/Download-Manager/tree/v1.10.20)

#### Fixes

- The history Clear button now clears the history table instead of being intercepted by the dynamic download deletion route.
- Clearing history removes only history entries and does not delete downloaded files from disk.
- A single `.torrent` or magnet added from the torrent dialog no longer automatically creates a package.
- Batches of two or more torrents/magnets remain grouped into a single package.
- Plex/Jellyfin recommendations are deduplicated for packages: a completed package no longer produces multiple identical recommendations for the same library.
- Stabilized the file browser's folder creation field on mobile to prevent reversed input.

#### UX

- Confirmation messages now distinguish a single torrent submission from a package submission.

#### Validation

- Python AST syntax checks.
- FastAPI route ordering verified for /api/downloads/history.
- JavaScript syntax checks with node --check.
- download-manager service restarted and checked.
- Plex verified active and unchanged.

### [v1.10.18](https://github.com/Vayaris/Download-Manager/tree/v1.10.18)

#### Changes

- Add Jellyfin as an alternative media server integration to Plex.
- Add a media server selector in Settings with one active provider at a time.
- Add Jellyfin API key help text and server-side token storage.
- Add generic media refresh endpoints and dynamic media library page labels.
- Keep Plex compatibility while allowing Jellyfin library refresh by selected library.

### [v1.10.17](https://github.com/Vayaris/Download-Manager/tree/v1.10.17)

#### Changes

- Add batch upload support for multiple .torrent files from the torrent modal.
- Group .torrent files and magnets submitted together into one automatic package.
- Send only the final package notification for downloads inside packages, including Signal and other webhook formats.
- Update VERSION and README for v1.10.17.

### [v1.10.16](https://github.com/Vayaris/Download-Manager/tree/v1.10.16)

#### Changes

- Add a default-enabled setting to silently skip .nfo files from torrents and link batches.
- Filter .nfo files before queue/database insertion so they do not appear as blocked, failed, or pending downloads.
- Update README documentation for the new setting.

### [v1.10.15](https://github.com/Vayaris/Download-Manager/tree/v1.10.15)

#### Changes

- Move the update card to the top of Settings and compare installed version against GitHub tags.
- Simplify diagnostics by removing Git details and improving readable health explanations.
- Move language selection into My account below 2FA.

### [v1.10.14](https://github.com/Vayaris/Download-Manager/tree/v1.10.14)

#### Changes

- Add Plex refresh suggestions based on recent completed downloads and Plex library paths.
- Improve Plex page UX with cleaner server metadata, favorites layout, and spacing.
- Keep Plex refresh manual while making the likely library faster to identify.

### [v1.10.13](https://github.com/Vayaris/Download-Manager/tree/v1.10.13)

#### Changes

Plex tab dedicated, settings simplified, and Plex refresh reliability improvements.

### [v1.10.12](https://github.com/Vayaris/Download-Manager/tree/v1.10.12)

#### Changes

- Fix the speed-limit unit labels to MB/s / Mo/s.
- Raise simultaneous downloads from 10 to 20.
- Align segments per file with the backend limit of 16.
- Add configurable max retries and retry delay for new downloads.
- Show AllDebrid account hosters in Settings with compact search.

### [v1.10.11](https://github.com/Vayaris/Download-Manager/tree/v1.10.11)

#### Changes

- Refresh the responsive web interface.
- Switch to a cleaner light default theme while preserving dark mode.
- Improve mobile download and history card layouts.
- Add collapsible settings sections and update PWA visual identity.

### [v1.10.10](https://github.com/Vayaris/Download-Manager/tree/v1.10.10)

#### Changes

- Add fast destination path input for links, packages, and torrents.
- Allow direct paste of `/mnt/...` paths without opening the file browser.
- Keep the file browser responsive by using lightweight directory listing.
- Update README for the new destination workflow.

### [v1.10.9](https://github.com/Vayaris/Download-Manager/tree/v1.10.9)

#### Changes

Stability improvements:
- Adds structured aria2 RPC error classification.
- Hardens queue state transitions around pause/resume/remove and active GIDs.
- Improves AllDebrid torrent import states and failure visibility.
- Adds queue runtime health to diagnostics.
- Adds a diagnostics panel in Settings.

### [v1.10.8](https://github.com/Vayaris/Download-Manager/tree/v1.10.8)

#### Changes

Fixes and hardening:
- Stabilizes queue submission with a dedicated submitting state.
- Prevents transient aria2 RPC errors from marking active downloads as failed.
- Keeps .torrent / AllDebrid downloads from being falsely failed after successful transfer.
- Hardens update behavior, config writes, trusted proxy handling, and AllDebrid key display.

### [v1.10.6](https://github.com/Vayaris/Download-Manager/tree/v1.10.6)

#### Signal — complete UX refresh

#### Automatic compact view

When Signal is operational, the interface switches to a minimal view:

- **Signal active** badge with an animated green dot.
- Monospace `source → destination` display.
- **Send a test** button for one-click end-to-end verification.
- Recipient field editable directly without reopening the full panel.
- **Edit configuration** button to access the full panel.

#### Automatic detection on load

The Settings page now detects whether Signal is already configured and automatically switches to the compact view without user action.

#### Registration stepper

Replaces the accordion with a visual four-step flow:

1. **Check the service** — Check button with direct feedback.
2. **Captcha token** — unlocked after step 1.
3. **Send SMS** — unlocked when the captcha is valid.
4. **SMS code** — unlocked after the SMS is sent.

Each step shows a progress state: pending, active, or done.

#### New backend endpoints

- `GET /api/settings/signal-status` — registration state and numbers.
- `POST /api/settings/signal-test` — sends a Signal test message.

### [v1.10.5](https://github.com/Vayaris/Download-Manager/tree/v1.10.5)

#### Signal webhook UI — polish and fixes

#### UI fixes

- **Layout:** the Signal block now appears below the format selector.
- **Dropdown:** Signal is the first option.
- **Badges:** Recommended and 100% end-to-end encrypted.
- **Run/Copy buttons:** placed above the code block.

#### Internationalization

- Success messages always use the current language, without an English fallback.
- Two new keys: signal_recommended and signal_e2e (English and French).

#### Security

- /opt/signal is created with permissions 700 (root only).

### [v1.10.4](https://github.com/Vayaris/Download-Manager/tree/v1.10.4)

#### Changes

Always remove stopped container before recreating — AppArmor flag was ignored on docker start

### [v1.10.3](https://github.com/Vayaris/Download-Manager/tree/v1.10.3)

#### Changes

Docker run --security-opt apparmor=unconfined for AppArmor-restricted hosts

### [v1.10.2](https://github.com/Vayaris/Download-Manager/tree/v1.10.2)

#### Changes

Deploy-signal — pull image separately with 10min timeout, strip progress noise from errors

### [v1.10.1](https://github.com/Vayaris/Download-Manager/tree/v1.10.1)

#### Changes

Signal — unregister number from Signal's servers on reset

### [v1.10.0](https://github.com/Vayaris/Download-Manager/tree/v1.10.0)

#### Changes

Signal — run register/verify from UI, persistent status badge, reset button

### [v1.9.5](https://github.com/Vayaris/Download-Manager/tree/v1.9.5)

#### Changes

Install Signal without Docker — native binary and systemd, with remote machine support

### [v1.9.4](https://github.com/Vayaris/Download-Manager/tree/v1.9.4)

#### Changes

Signal webhook setup wizard — host/port/number fields, deploy & check buttons

### [v1.9.3](https://github.com/Vayaris/Download-Manager/tree/v1.9.3)

#### Changes

Parse FastAPI JSON errors in toast — no more raw magnet URI in error box

### [v1.9.2](https://github.com/Vayaris/Download-Manager/tree/v1.9.2)

#### Changes

Storage row layout — delete button moved to far right, subtle icon

### [v1.9.1](https://github.com/Vayaris/Download-Manager/tree/v1.9.1)

#### Changes

Manual storage path management — add/remove folders to monitor

### [v1.9.0](https://github.com/Vayaris/Download-Manager/tree/v1.9.0)

#### Changes

Disk space monitoring — Storage section in Settings

### [v1.8.9](https://github.com/Vayaris/Download-Manager/tree/v1.8.9)

#### Changes

SMB mount error(22) — invalid vers option + improved form

### [v1.8.8](https://github.com/Vayaris/Download-Manager/tree/v1.8.8)

#### Changes

SMB/CIFS network share support

### [v1.8.7](https://github.com/Vayaris/Download-Manager/tree/v1.8.7)

#### Changes

Fix install.sh — robust cross-platform installation
