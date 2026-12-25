# Download Manager

Run downloads on a Linux server, choose where each file lands and follow the entire queue from your browser. The interface supports English and French.

![Three files sharing a queue with two active transfers](images/queue.png)

[Docker Compose](docker.md){ .md-button .md-button--primary }
[Install on Linux](install.md){ .md-button .md-button--primary }
[Explore the interface](gallery.md){ .md-button }

## Your first transfer

1. Create your administrator account on a trusted network.
2. Open **Settings → Destinations and storage**. Choose a directory on a mounted disk that the service can write to.
3. Add your AllDebrid key for torrent or debrid workflows. For a first check, use a small file you own.
4. Open **Downloads**, paste a link, check the destination and choose **Add**. Watch the queue, then check History and the output file.

If the queue pauses, start with [storage and engine diagnostics](troubleshooting.md). See the [transfer guide](downloads.md) for retry behavior and the [administration guide](admin.md) before upgrading.
