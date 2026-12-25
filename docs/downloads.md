# Managing downloads

## How downloads are grouped

Links, magnets and `.torrent` files share the same submission area. Torrent files can be selected or dropped anywhere on the form, reviewed before submission and mixed with pasted links. A custom batch name appears only when at least two sources are present.

| Submission | Result |
|---|---|
| One direct link, single-file magnet or single-file `.torrent` | Standalone download |
| One magnet or `.torrent` resolving to multiple files | One automatic package |
| Two or more valid sources, including mixed source types | One automatic package |
| Package members | One aggregate progress view and one final webhook |

AllDebrid resolves magnets and torrents before aria2 downloads the returned files. Remote AllDebrid caching is separate from the local aria2 speed limit. When `.nfo` filtering is enabled, matching files are ignored silently and never appear as failed or blocked items.

## Destination explorer

You can paste an allowed path such as `/mnt/media/Movies` directly or open the file browser. On desktop, the browser shows favorites, the folder tree and recent destinations side by side. On mobile, the same areas become tabs.

Favorites, their order and recent destinations are stored server-side for the authenticated account. Directory scans run outside the FastAPI event loop and use a bounded timeout/cache so a slow disk or mount is less likely to freeze the interface.

Only paths listed in `downloads.allowed_paths` can be browsed or selected.

![Selecting a directory](images/folders.png)

## Duplicate protection

Every web submission runs through a preflight check. Conflicts include an identical active URL, a successful history entry, a file already present in the selected destination, or a repeated source inside the same batch. The resolution dialog supports **Ignore**, **Download anyway**, and **Replace** per item, plus an apply-to-all control. Overwriting an existing destination always requires an additional explicit confirmation.

Some final filenames are only known after AllDebrid resolves a source. Those downloads remain in a `duplicate_pending` state and prompt for a decision before aria2 starts the local transfer.

## Download history

The Downloads page separates active work from history with dedicated tabs. History entries are grouped by date, and package members stay under one expandable summary showing their aggregate status, size and destination. Quick filters cover all entries, today's completions and failures.

Item details expose the source, destination, timestamps and full error without leaving the page. Entries can be removed individually or through a safe selection mode; bulk history removal and the global clear action always preserve downloaded files. Disk deletion remains an explicit per-file action.

## Queue and recovery

- See remaining time for the whole queue and each batch, including files waiting for a free slot. When sizes are missing, the estimate can use the median of at least two comparable files in the batch. Blocked transfers are excluded. Estimates never authorize a file operation.
- Keep other jobs moving when a disk is missing, full or read-only. Check mounts, permissions and reservations per volume, then retry storage checks every 15 seconds. For nonstandard mount points, list absolute paths in `downloads.required_mounts`.
- Reconcile aria2 tasks after a restart, preserve manual pauses and report recovery results. Transient engine delays no longer immediately trigger a failure alert.
- Retry stalled transfers with increasing delays (1×, 3×, 6×, 12× and 60× the configured delay, capped at one hour). Refresh source links when possible.

## File protection

- Retry a transfer that never created a file without an unnecessary overwrite prompt. For a real conflict, keep both files or explicitly confirm replacement.
- Remove identified partial files when cancelling an incomplete transfer. Protect ambiguous files. Reopening an incomplete transfer requires range support, a matching strong validator and its aria2 control file.
- Check completed aria2 output on disk. A matching size does not establish content integrity.
