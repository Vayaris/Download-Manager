"""Decisions shared by the queue and recovery tests. No network or database access."""
from pathlib import Path


def delay(attempt, base):
    return min(3600, max(0,base) * (1,3,6,12,60)[min(4,max(0,attempt-1))])


def reason(code, message):
    text = str(message).lower()
    if "cookie" in text:
        return "cookies"
    if "permission denied" in text or "read-only file system" in text:
        return "permission"
    if code == "9" or "no space left" in text:
        return "space"
    if code in ("3","4") or "404" in text:
        return "missing"
    if code == "24" or "401" in text:
        return "authentication"
    if "403" in text or "expired" in text:
        return "access"
    if code == "32" or "checksum" in text:
        return "integrity"
    if "timeout" in text or code == "2":
        return "timeout"
    return "interrupted"


def verify_output(row, raw, parsed):
    files = raw.get("files",[])
    if len(files)!=1 or not files[0].get("path"):
        return False
    path = Path(files[0]["path"])
    try:
        if path.is_symlink() or path.parent.resolve()!=Path(row["destination"]).resolve():
            return False
        if row.get("volume_id") and str(path.stat().st_dev)!=row["volume_id"]:
            return False
        size = parsed["size"] or row["size"] or parsed["downloaded"]
        return bool(size and path.is_file() and path.stat().st_size==size==parsed["downloaded"]
                    and (not row["size"] or row["size"]==size))
    except (OSError, RuntimeError):
        return False


def match_task(row, tasks):
    matches = [task for task in tasks if task.get("dir")==row["destination"]
               and len(task.get("files",[]))==1 and task.get("gid")
               and any(u.get("uri")==row["url"] for u in task["files"][0].get("uris",[]))]
    return matches[0]["gid"] if len(matches)==1 else None
