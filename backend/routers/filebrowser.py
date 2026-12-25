import asyncio
import os
import re
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import json
from services.interface_priority import interface_priority
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from auth import get_current_user
from config import get_config
from database import db_session
from models import FileBrowserPathRequest, FileBrowserReorderRequest, MkdirRequest

router = APIRouter()

_BROWSE_TIMEOUT_SECONDS = 5
_CACHE_TTL_SECONDS = 10
_CACHE_MAX_ENTRIES = 128
_RECENT_MAX = 10
_FAVORITE_MAX = 50
_browse_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dm-browse")
_browse_inflight = {}
_browse_started = {}
_browse_metrics = {"completed": 0, "last_scan_seconds": 0, "cache_hits": 0}
_cache_generation = 0
_MAX_PENDING_SCANS = 8
_RESPONSE_WAIT_SECONDS = 0.6
_browse_cache: OrderedDict[tuple[str, str], tuple[float, dict]] = OrderedDict()


def _get_allowed_roots(config: dict | None = None) -> list[Path]:
    """Return browseable roots without exposing unrelated server paths."""
    cfg = config if config is not None else get_config()
    allowed = [Path(p).resolve() for p in cfg["downloads"].get("allowed_paths", [])]
    default_dest = cfg["downloads"].get("default_destination", "")
    if default_dest:
        allowed.append(Path(default_dest).resolve())
    allowed.extend(Path(share["mount_point"]).resolve()
                   for share in cfg.get("smb_shares", []) if share.get("mount_point"))

    unique = []
    seen = set()
    for root in allowed:
        key = str(root)
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def _is_path_allowed(target: Path, allowed_roots: list[Path]) -> bool:
    """Allow navigation inside a root and through parents leading to a root."""
    for root in allowed_roots:
        try:
            target.relative_to(root)
            return True
        except ValueError:
            pass
        try:
            root.relative_to(target)
            return True
        except ValueError:
            pass
    return False


def _is_destination_allowed(target: Path, allowed_roots: list[Path]) -> bool:
    for root in allowed_roots:
        try:
            target.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def _breadcrumbs(target: Path) -> list[dict]:
    parts = target.parts
    return [
        {"name": part, "path": str(Path(*parts[:index + 1]))}
        for index, part in enumerate(parts)
    ]


def _scan_directory(target: Path) -> dict:
    if not target.exists() or not target.is_dir():
        return {"error": "Folder not found", "directories": []}

    directories = []
    try:
        with os.scandir(target) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                except (OSError, PermissionError):
                    continue
                directories.append({
                    "name": entry.name,
                    "path": os.path.join(str(target), entry.name),
                    "has_children": None,
                })
    except PermissionError:
        return {"error": "Permission denied", "directories": []}
    except OSError as exc:
        return {"error": str(exc), "directories": []}

    directories.sort(key=lambda item: item["name"].casefold())
    return {"directories": directories}


def _cache_get(key: tuple[str, str]) -> dict | None:
    cached = _browse_cache.get(key)
    if not cached:
        return None
    expires_at, payload = cached
    if expires_at <= time.monotonic():
        _browse_cache.pop(key, None)
        return None
    _browse_cache.move_to_end(key)
    return dict(payload)


def _cache_put(key: tuple[str, str], payload: dict):
    _browse_cache[key] = (time.monotonic() + _CACHE_TTL_SECONDS, dict(payload))
    _browse_cache.move_to_end(key)
    while len(_browse_cache) > _CACHE_MAX_ENTRIES:
        _browse_cache.popitem(last=False)


def _invalidate_cache(path: Path):
    global _cache_generation
    _cache_generation += 1
    _browse_cache.clear()


def _decode_mount_path(value: str) -> str:
    return (
        value.replace("\\040", " ")
        .replace("\\011", "\t")
        .replace("\\012", "\n")
        .replace("\\134", "\\")
    )


def _mounts() -> list[tuple[Path, str]]:
    mounts = []
    try:
        with open("/proc/self/mountinfo", "r", encoding="utf-8") as handle:
            for line in handle:
                fields = line.rstrip().split()
                separator = fields.index("-")
                mount_point = Path(_decode_mount_path(fields[4]))
                source = _decode_mount_path(fields[separator + 2])
                label = mount_point.name or source.rsplit("/", 1)[-1] or str(mount_point)
                mounts.append((mount_point, label))
    except (OSError, ValueError, IndexError):
        pass
    mounts.sort(key=lambda item: len(str(item[0])), reverse=True)
    return mounts


def _storage_label(path: Path, mounts: list[tuple[Path, str]]) -> str:
    for mount_point, label in mounts:
        try:
            path.relative_to(mount_point)
            return label
        except ValueError:
            continue
    return path.anchor or "/"


def _enrich_places(rows: list[dict]) -> list[dict]:
    mounts = _mounts()
    enriched = []
    for row in rows:
        path = Path(row["path"])
        enriched.append({
            **row,
            "name": path.name or str(path),
            "storage_label": _storage_label(path, mounts),
            "available": path.is_dir(),
        })
    return enriched


def _normalize_place(path: str, allowed_roots: list[Path] | None = None) -> Path:
    value = path.strip()
    if not value:
        raise HTTPException(status_code=400, detail="Path cannot be empty")
    try:
        target = Path(value).expanduser().resolve()
    except (OSError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid path")
    if not _is_destination_allowed(target, allowed_roots or _get_allowed_roots()):
        raise HTTPException(status_code=403, detail="Access denied for this path")
    return target


def _permission_scope(cfg):
    return json.dumps([cfg["downloads"].get("allowed_paths", []),
                       cfg["downloads"].get("default_destination", ""),
                       [share.get("mount_point") for share in cfg.get("smb_shares", [])]], sort_keys=True)


def _browse_sync(path: str, cfg: dict | None = None) -> dict:
    started = time.monotonic()
    target = Path(path).expanduser().resolve()
    roots = _get_allowed_roots(cfg)
    if not _is_path_allowed(target, roots):
        return {"path": str(target), "directories": [], "breadcrumbs": [],
                "parent": None, "selectable": False, "error": "Access denied for this path"}
    payload = _scan_directory(target)
    return {"path": str(target),
            "parent": str(target.parent) if target != target.parent else None,
            "selectable": _is_destination_allowed(target, roots),
            "directories": payload.get("directories", []),
            "breadcrumbs": _breadcrumbs(target), "error": payload.get("error"),
            "scan_seconds": round(time.monotonic() - started, 4)}


async def _run_scan(key, path, generation, cfg):
    interface_priority.begin()
    try:
        # Applying a reserve must never prevent the filesystem task from finishing.
        future = asyncio.get_running_loop().run_in_executor(_browse_executor, _browse_sync, path, cfg)
        if interface_priority.snapshot()["priority_interface_active"]:
            try:
                await interface_priority.apply()
            except Exception:
                pass
        payload = await future
        _browse_metrics["completed"] += 1
        _browse_metrics["last_scan_seconds"] = payload.get("scan_seconds", 0)
        if not payload.get("error") and generation == _cache_generation and _permission_scope(get_config()) == key[0]:
            _cache_put(key, payload)
        return payload
    except Exception as exc:
        return {"path": path, "directories": [], "breadcrumbs": [], "parent": None,
                "selectable": False, "error": str(exc)}
    finally:
        interface_priority.end(locals().get("payload", {}).get("scan_seconds", 0))
        _browse_inflight.pop(key, None)
        _browse_started.pop(key, None)


def browse_diagnostics():
    return {**_browse_metrics, "pending": len(_browse_inflight), "workers": 2,
            "maximum_pending": _MAX_PENDING_SCANS}


@router.get("/browse")
async def browse(path: str = Query(default="/"), refresh: bool = Query(default=False),
                 _=Depends(get_current_user)):
    # Lexical keys only: resolving paths or mounts on the API loop can block it.
    cfg = get_config()
    scope = _permission_scope(cfg)
    key = (scope, path)
    payload = None if refresh else _cache_get(key)
    if payload is not None:
        _browse_metrics["cache_hits"] += 1
        return {**payload, "cached": True, "loading": False}
    task = _browse_inflight.get(key)
    if task is None:
        if len(_browse_inflight) >= _MAX_PENDING_SCANS:
            return {"path": path, "directories": [], "breadcrumbs": [], "parent": None,
                    "selectable": False, "cached": False, "loading": False,
                    "error": "Storage is busy; retry shortly"}
        task = asyncio.create_task(_run_scan(key, path, _cache_generation, cfg))
        _browse_inflight[key] = task
        _browse_started[key] = time.monotonic()
    try:
        # Shielding preserves the occupied slot when clients time out or disconnect.
        payload = await asyncio.wait_for(asyncio.shield(task), _RESPONSE_WAIT_SECONDS)
        if _permission_scope(get_config()) != scope:
            return {"path": path, "directories": [], "breadcrumbs": [], "parent": None,
                    "selectable": False, "cached": False, "loading": False,
                    "error": "Folder permissions changed; retry"}
        return {**payload, "cached": False, "loading": False}
    except asyncio.TimeoutError:
        return {"path": path, "directories": [], "breadcrumbs": [], "parent": None,
                "selectable": False, "cached": False, "loading": True, "retry_after": 1,
                "elapsed_seconds": round(time.monotonic() - _browse_started.get(key, time.monotonic()), 1)}


@router.get("/preferences")
async def get_preferences(user=Depends(get_current_user)):
    async with db_session(row_factory=True) as db:
        cursor = await db.execute(
            """SELECT path, kind, position, last_used_at
               FROM filebrowser_places WHERE username = ?
               ORDER BY kind, position, last_used_at DESC""",
            (user["username"],),
        )
        rows = [dict(row) for row in await cursor.fetchall()]

    try:
        enriched = await asyncio.wait_for(
            asyncio.to_thread(_enrich_places, rows), timeout=_BROWSE_TIMEOUT_SECONDS
        )
    except asyncio.TimeoutError:
        enriched = [{
            **row,
            "name": Path(row["path"]).name or row["path"],
            "storage_label": Path(row["path"]).anchor or "/",
            "available": False,
        } for row in rows]

    return {
        "favorites": [row for row in enriched if row["kind"] == "favorite"],
        "recents": [row for row in enriched if row["kind"] == "recent"][:_RECENT_MAX],
    }


@router.post("/favorites")
async def add_favorite(body: FileBrowserPathRequest, user=Depends(get_current_user)):
    target = await asyncio.to_thread(_normalize_place, body.path)
    async with db_session() as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM filebrowser_places WHERE username = ? AND kind = 'favorite'",
            (user["username"],),
        )
        (count,) = await cursor.fetchone()
        if count >= _FAVORITE_MAX:
            raise HTTPException(status_code=400, detail="Favorite limit reached")
        await db.execute(
            """INSERT OR IGNORE INTO filebrowser_places
               (username, path, kind, position, last_used_at)
               VALUES (?, ?, 'favorite', ?, ?)""",
            (user["username"], str(target), count, datetime.now(timezone.utc).isoformat()),
        )
        await db.commit()
    return {"status": "added", "path": str(target)}


@router.delete("/favorites")
async def remove_favorite(
    path: str = Query(...), user=Depends(get_current_user)
):
    target = await asyncio.to_thread(_normalize_place, path)
    async with db_session() as db:
        await db.execute(
            "DELETE FROM filebrowser_places WHERE username = ? AND path = ? AND kind = 'favorite'",
            (user["username"], str(target)),
        )
        await db.commit()
    return {"status": "removed"}


@router.put("/favorites/reorder")
async def reorder_favorites(
    body: FileBrowserReorderRequest, user=Depends(get_current_user)
):
    def normalize_all():
        roots = _get_allowed_roots()
        return [str(_normalize_place(path, roots)) for path in body.paths]
    normalized = await asyncio.to_thread(normalize_all)
    if len(normalized) != len(set(normalized)):
        raise HTTPException(status_code=400, detail="Duplicate favorite path")

    async with db_session() as db:
        cursor = await db.execute(
            "SELECT path FROM filebrowser_places WHERE username = ? AND kind = 'favorite'",
            (user["username"],),
        )
        existing = {row[0] for row in await cursor.fetchall()}
        if existing != set(normalized):
            raise HTTPException(status_code=409, detail="Favorite list changed; reload and retry")
        for position, path in enumerate(normalized):
            await db.execute(
                """UPDATE filebrowser_places SET position = ?
                   WHERE username = ? AND path = ? AND kind = 'favorite'""",
                (position, user["username"], path),
            )
        await db.commit()
    return {"status": "reordered"}


@router.post("/recents")
async def add_recent(body: FileBrowserPathRequest, user=Depends(get_current_user)):
    target = await asyncio.to_thread(_normalize_place, body.path)
    now = datetime.now(timezone.utc).isoformat()
    async with db_session() as db:
        await db.execute(
            """INSERT INTO filebrowser_places
               (username, path, kind, position, last_used_at)
               VALUES (?, ?, 'recent', 0, ?)
               ON CONFLICT(username, path, kind)
               DO UPDATE SET last_used_at = excluded.last_used_at""",
            (user["username"], str(target), now),
        )
        await db.execute(
            """DELETE FROM filebrowser_places
               WHERE username = ? AND kind = 'recent' AND path NOT IN (
                   SELECT path FROM filebrowser_places
                   WHERE username = ? AND kind = 'recent'
                   ORDER BY last_used_at DESC LIMIT ?
               )""",
            (user["username"], user["username"], _RECENT_MAX),
        )
        await db.commit()
    return {"status": "saved", "path": str(target)}


@router.post("/mkdir")
async def mkdir(body: MkdirRequest, _=Depends(get_current_user)):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Folder name cannot be empty")
    if re.search(r'[/\\<>:"|?*\x00-\x1f]', name):
        raise HTTPException(status_code=400, detail="Name contains invalid characters")
    if name in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid folder name")

    parent = await asyncio.to_thread(_normalize_place, body.path)

    def create_directory() -> Path:
        if not parent.exists() or not parent.is_dir():
            raise ValueError("Parent folder does not exist")
        new_dir = parent / name
        new_dir.mkdir(parents=False, exist_ok=False)
        return new_dir

    try:
        new_dir = await asyncio.wait_for(
            asyncio.to_thread(create_directory), timeout=_BROWSE_TIMEOUT_SECONDS
        )
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Folder creation timed out")
    except FileExistsError:
        raise HTTPException(status_code=400, detail="Folder already exists")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    _invalidate_cache(parent)
    return {"status": "created", "path": str(new_dir)}
