"""Conservative filesystem checks for queued transfers."""
import os
import shutil
from pathlib import Path


def available_name(path):
    for i in range(1, 10001):
        other = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not os.path.lexists(other) and not os.path.lexists(f"{other}.aria2"):
            return other.name
    raise FileExistsError("No unused name")


def allocation(item, directory):
    size = int(item.get("size") or 0)
    if not size:
        return 64 * 1024**2
    name = item.get("name")
    if name and Path(name).name == name and item.get("downloaded"):
        target = directory / name
        if not target.is_symlink() and target.is_file() and Path(str(target)+".aria2").is_file():
            return max(0, size - target.stat().st_blocks * 512)
    return size


def storage_issue(item, config, reservations=None, active=False):
    try:
        path = Path(item["destination"]).resolve()
        directory = path
        roots = list(config["downloads"].get("allowed_paths", []))
        roots.append(config["downloads"].get("default_destination"))
        for share in config.get("smb_shares", []):
            root = share.get("mount_point")
            if root and path.is_relative_to(Path(root).resolve()) and not Path(root).is_mount():
                return "Storage offline"
            roots.append(root)
        if "allowed_paths" in config["downloads"] and not any(
                path.is_relative_to(Path(root).resolve()) for root in roots if root):
            return "Storage not authorized"
        for root in config["downloads"].get("required_mounts", []):
            volume = Path(root)
            if path.is_relative_to(volume) and not volume.is_mount():
                return "Storage offline"
        if path.parts[:2] in (("/", "mnt"), ("/", "media")) and len(path.parts) >= 3:
            root = Path(*path.parts[:3])
            if not root.is_mount() and not any(p.is_mount() for p in (path, *path.parents) if p != Path("/")):
                return "Storage offline"
        while not path.exists() and path.parent != path:
            path = path.parent
        if not path.is_dir() or not os.access(path, os.W_OK | os.X_OK):
            return "Storage not writable"
        device = path.stat().st_dev
        if item.get("volume_id") and str(device) != item["volume_id"]:
            return "Storage changed"
        required = allocation(item, directory)
        free = shutil.disk_usage(path).free
        reserved = reservations.get(device, 0) if reservations is not None else 0
        if reservations is not None and active:
            reservations[device] = reserved + required
        if free < required + reserved:
            return "Storage full"
        if reservations is not None and not active:
            reservations[device] = reserved + required
        item["volume_id"] = str(device)
    except (OSError, RuntimeError):
        return "Storage unavailable"
    return None


def partial_identity(status):
    from services.queue_utils import aria2_file_path
    path = aria2_file_path(status)
    if not path or len(status.get("files", [])) != 1:
        return None
    try:
        if path.is_symlink() or not path.is_file():
            return None
        info = path.stat()
        return (path.resolve(), info.st_dev, info.st_ino)
    except OSError:
        return None


def cleanup_partial(row, status, config, expected=None):
    from services.queue_utils import aria2_file_path
    path = aria2_file_path(status)
    if not path or len(status.get("files", [])) != 1 or status.get("status") != "removed":
        return False
    if row["status"] == "complete" or int(status.get("completedLength",0)) >= int(status.get("totalLength",0)):
        return False
    if expected is not None and partial_identity(status) != expected:
        return False
    control = Path(str(path) + ".aria2")
    if path.parent.resolve() != Path(row["destination"]).resolve():
        return False
    if row.get("volume_id") and str(path.parent.stat().st_dev)!=row["volume_id"]:
        return False
    if row.get("name") and row["name"]!=path.name:
        return False
    roots = config["downloads"].get("allowed_paths", [])
    if not any(path.resolve().is_relative_to(Path(r).resolve()) for r in roots if r):
        return False
    if any(p.is_symlink() or not p.is_file() for p in (path, control)):
        return False
    path.unlink()
    control.unlink()
    return True


async def content_identity(url, expected=None):
    """Only trust a strong validator on a verified byte range. Never follow redirects."""
    import httpx
    import re
    from urllib.parse import urlsplit
    try:
        if urlsplit(url).scheme != "https":
            return None
        headers = {"Range":"bytes=0-0", "Accept-Encoding":"identity"}
        if expected:
            headers["If-Match"] = expected
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            async with client.stream("GET", url, headers=headers) as response:
                tag = response.headers.get("etag", "")
                span = response.headers.get("content-range","")
                if (response.status_code == 206 and re.fullmatch(r'"[!#-~]{1,160}"',tag)
                        and re.fullmatch(r"bytes 0-0/[1-9][0-9]{0,17}",span)
                        and (not expected or tag == expected)):
                    return tag, int(span.split("/")[1])
    except (httpx.HTTPError, ValueError):
        pass
    return None
