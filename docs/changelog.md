# Changelog

## [4.0.1](https://github.com/Vayaris/Download-Manager/releases/tag/v4.0.1)

### Download controls

- Pause and remove active aria2 downloads more reliably. Download Manager now checks the engine state before reporting success and ignores duplicate clicks while an action is pending.
- Handle paused transfers that disappear from aria2 immediately after removal. If the engine has already forgotten a task, remove the stale queue entry and leave its files untouched.
- Verify file identity before cleaning up partial downloads. Keep completed files and report when cleanup cannot be confirmed.

### Security and maintenance

- Check AllDebrid links against the parsed hostname.
- Generate a unique aria2 RPC secret when a legacy default or missing value is detected.
- Return a short diagnostic reference instead of exposing internal error details in service and settings responses.
- Pin GitHub Actions dependencies to specific commits and add regression tests for download controls and error handling.

## [4.0.0](https://github.com/Vayaris/Download-Manager/releases/tag/v4.0.0)

### Queue and recovery

- See remaining time for the whole queue and each batch, including files waiting for a free slot. When sizes are missing, the estimate can use the median of at least two comparable files in the batch. Blocked transfers are excluded. Estimates never authorize a file operation.
- Keep other jobs moving when a disk is missing, full or read-only. Check mounts, permissions and reservations per volume, then retry storage checks every 15 seconds. For nonstandard mount points, list absolute paths in `downloads.required_mounts`.
- Reconcile aria2 tasks after a restart, preserve manual pauses and report recovery results. Transient engine delays no longer immediately trigger a failure alert.
- Retry stalled transfers with increasing delays (1×, 3×, 6×, 12× and 60× the configured delay, capped at one hour). Refresh source links when possible.

### File protection

- Retry a transfer that never created a file without an unnecessary overwrite prompt. For a real conflict, keep both files or explicitly confirm replacement.
- Remove identified partial files when cancelling an incomplete transfer. Protect ambiguous files. Reopening an incomplete transfer requires range support, a matching strong validator and its aria2 control file.
- Check completed aria2 output on disk. A matching size does not establish content integrity.

### Performance and navigation

- Switch between Downloads, media libraries and Settings without reloading the document. Views load on demand and share a live connection. Browser history, form drafts and scroll position survive navigation.
- Reduce font changes during page loads. Improve notification icon contrast and alignment in light and dark modes. Find Services under Settings → Diagnostics.
- New installations enable adaptive interface priority by default. Existing users can opt in to reserve up to 20% of a configured aria2 speed limit during repeated slow folder scans. Capacity returns in five-point steps. Direct YouTube transfers keep their own settings.

### Settings and privacy

- Track unsaved edits and export portable preferences, appearance, favorites and optional history summaries from Settings → Diagnostics. Import replaces favorites and merges history summaries.
- Exports omit credentials, cookies and source URLs. **Paths and names can still be private.** Keep a separate backup of your database and configuration.
- Review up to 50 grouped events per browser without file names or links. Opening the bell marks events as read. Browser notifications require permission and a secure context.
- Redact sensitive details in diagnostics. English and French remain available throughout the app.

[Earlier releases](history.md)
