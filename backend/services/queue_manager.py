import asyncio
import json
import sys
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional


def log(msg):
    print(f"[queue] {_redact(msg)}", flush=True)

from config import get_config
from database import db_session
from services.aria2_service import aria2
from services.alldebrid import AllDebridError, alldebrid
from services.media_refresh import auto_refresh_recommended_libraries
from services.diagnostics import record_event_nowait, _redact
from services.transfer_policy import reason, delay, verify_output, match_task
from services.duplicates import inferred_name, resume_pending_file_conflicts, source_key
from services.webhook import send_webhook
from services.youtube_download import YouTubeDownloadService
from services.youtube_setup import status as youtube_direct_status
from services.youtube import canonical_video_url, youtube_video_id
from services.queue_utils import (
    aria2_file_path as _aria2_file_path,
    file_matches_size as _file_matches_size,
    is_missing_aria2_gid_error as _is_missing_aria2_gid_error,
    is_transient_aria2_error as _is_transient_aria2_error,
    looks_like_nfo as _looks_like_nfo,
    parse_datetime as _parse_datetime,
    path_is_allowed as _path_is_allowed,
)
from services.queue_snapshot import load_queue_revision, load_queue_snapshot
from services.torrent_tracker import check_torrents
from services.recovery import partial_identity, available_name, storage_issue, cleanup_partial, content_identity


class QueueManager:
    def __init__(self):
        self._task: Optional[asyncio.Task] = None
        self._submission_tasks: dict[str, asyncio.Task] = {}
        self.youtube_downloads = YouTubeDownloadService(self)
        self._ws_manager = None
        self._outcomes = set()
        self._running = False
        self._last_torrent_check = 0
        self._snapshot = {"revision": 0, "downloads": [], "packages": [], "torrents": []}
        self._snapshot_db_revision = -1
        self._control_lock = asyncio.Lock()
        self._snapshot_lock = asyncio.Lock()
        self._media_auto_refresh_pending = False
        self._media_auto_refresh_running = False
        self._media_auto_refresh_retry_at = 0.0
        self._stall_checks = {}
        self._recent_errors = deque(maxlen=20)
        self._health = {
            "running": False,
            "last_tick_at": None,
            "last_tick_seconds": 0,
            "last_aria2_batch_seconds": 0,
            "last_tick_error": "",
            "tick_errors": 0,
            "temporary_aria2_errors": 0,
            "active_downloads": 0,
            "pending_downloads": 0,
            "torrent_errors": 0,
            "recent_errors": self._recent_errors,
        }

    def register_ws_manager(self, ws_manager):
        self._ws_manager = ws_manager

    def health_snapshot(self):
        snapshot = dict(self._health)
        snapshot["recent_errors"] = list(self._recent_errors)
        return snapshot

    async def schedule_media_auto_refresh(self):
        """Persist and arm a media refresh request outside the download finalizer."""
        now = datetime.now(timezone.utc).isoformat()
        self._media_auto_refresh_pending = True
        self._media_auto_refresh_retry_at = 0.0
        async with db_session() as db:
            await db.execute(
                "UPDATE media_refresh_state SET pending = 1, retry_at = NULL, updated_at = ? WHERE id = 1",
                (now,),
            )
            await db.commit()

    def _record_error(self, source: str, message: str):
        self._recent_errors.appendleft({
            "at": datetime.now(timezone.utc).isoformat(),
            "source": source,
            "message": _redact(message)[:200],
        })
        record_event_nowait("queue", source, message)

    @staticmethod
    def log_torrent_failure(torrent_id: str, exc: Exception):
        log(f"Torrent check failed for {torrent_id}: {exc}")

    async def _finalize_download(self, db, row, parsed: dict, now: str):
        cursor = await db.execute(
            """UPDATE downloads SET
                   name = ?, status = 'complete', progress = 100,
                   speed = 0, size = ?, downloaded = ?,
                   error_msg = NULL, updated_at = ?, last_progress_at = ?
               WHERE id = ? AND aria2_gid = ? AND status NOT IN ('complete', 'failed')""",
            (
                parsed["name"] or row["name"],
                parsed["size"],
                parsed["downloaded"],
                now,
                now,
                row["id"],
                row["aria2_gid"],
            ),
        )
        if cursor.rowcount == 0:
            return

        await self._move_to_history(db, row["id"], now)
        if not row["package_id"]:
            await db.execute("DELETE FROM downloads WHERE id = ?", (row["id"],))
            asyncio.create_task(send_webhook("download_complete", {
                "name": parsed["name"] or row["name"],
                "destination": row["destination"],
                "size": parsed["size"],
                "status": "complete",
            }))
        else:
            await self._check_package_complete(db, row["package_id"], now)

    async def _expire_download(self, db, row, parsed: dict, raw_status: dict, now: str, timeout_hours: int):
        # A timeout is not consent to delete a partial download.
        error_msg = f"No progress for {timeout_hours} hours (timeout)"
        cursor = await db.execute(
            """UPDATE downloads SET
                   name = ?, status = 'failed', progress = ?,
                   speed = 0, size = ?, downloaded = ?,
                   error_msg = ?, aria2_gid = NULL, updated_at = ?
               WHERE id = ? AND aria2_gid = ? AND status NOT IN ('complete', 'failed')""",
            (
                parsed["name"] or row["name"],
                parsed["progress"],
                parsed["size"],
                parsed["downloaded"],
                error_msg,
                now,
                row["id"],
                row["aria2_gid"],
            ),
        )
        if cursor.rowcount == 0:
            return

        await self._move_to_history(db, row["id"], now)
        if not row["package_id"]:
            await db.execute("DELETE FROM downloads WHERE id = ?", (row["id"],))
            asyncio.create_task(send_webhook("download_failed", {
                "name": parsed["name"] or row["name"],
                "destination": row["destination"],
                "size": parsed["size"],
                "error_msg": error_msg,
                "status": "failed",
            }))
        else:
            await self._check_package_complete(db, row["package_id"], now)

    async def start(self):
        # A service restart kills in-flight resolver tasks. Requeue them immediately.
        if not get_config()["downloads"].get("existing_file_check_enabled", True):
            await resume_pending_file_conflicts()
        async with db_session() as db:
            count = (await (await db.execute("SELECT COUNT(*) FROM downloads WHERE status IN ('submitting','downloading','postprocessing')")).fetchone())[0]
            self._reconcile = True
            self._health["recovery_count"] = count
            self._health["boot_id"] = uuid.uuid4().hex
            await db.execute(
                "UPDATE packages SET status = 'active' WHERE status = 'finalizing'"
            )
            await db.execute(
                "UPDATE downloads SET status = 'pending', error_msg = 'Recovered after restart' "
                "WHERE status IN ('submitting', 'postprocessing') AND aria2_gid IS NULL"
            )
            await db.execute(
                "UPDATE downloads SET status = 'pending', speed = 0, error_msg = 'Recovered after restart' "
                "WHERE engine = 'youtube' AND status = 'downloading'"
            )
            state = await (await db.execute(
                "SELECT pending, retry_at FROM media_refresh_state WHERE id = 1"
            )).fetchone()
            await db.commit()
        if state:
            self._media_auto_refresh_pending = bool(state[0])
            retry_at = _parse_datetime(state[1])
            if retry_at:
                remaining = max(
                    0.0,
                    (retry_at - datetime.now(timezone.utc)).total_seconds(),
                )
                self._media_auto_refresh_retry_at = time.monotonic() + remaining
        self._running = True
        self._health["running"] = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self):
        self._running = False
        self._health["running"] = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        tasks = list(self._submission_tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._submission_tasks.clear()
        await self.youtube_downloads.stop()
        await aria2.close()

    async def refresh_snapshot(self, *, force: bool = False) -> tuple[dict, bool]:
        async with self._snapshot_lock:
            current_revision = await load_queue_revision()
            if not force and current_revision == self._snapshot_db_revision:
                return self._snapshot, False
            snapshot = await load_queue_snapshot()
            db_revision = snapshot.pop("db_revision")
            revision = self._snapshot["revision"] + 1
            self._snapshot = {"revision": revision, **snapshot,
                              "recovery": {"count": self._health.get("recovery_count",0), "boot": self._health.get("boot_id")}}
            self._snapshot_db_revision = db_revision
            return self._snapshot, True

    async def get_snapshot(self) -> dict:
        if self._snapshot["revision"] == 0:
            await self.refresh_snapshot(force=True)
        return self._snapshot

    def _start_submission(self, item: dict, segments: int):
        download_id = item["id"]
        if download_id in self._submission_tasks:
            return
        task = asyncio.create_task(self._submit_to_aria2(item, segments))
        self._submission_tasks[download_id] = task

        def finished(done):
            self._submission_tasks.pop(download_id, None)
            if not done.cancelled() and done.exception():
                self._record_error("submission_task", done.exception())

        task.add_done_callback(finished)

    async def _submit_to_aria2(self, item: dict, segments: int):
        """Resolve one source without holding a SQLite connection or blocking the tick."""
        try:
            direct_url = await alldebrid.process_url(item["url"])
            resolved_size = getattr(direct_url,"byte_count",0)
            if resolved_size and not item.get("size"):
                item["size"] = resolved_size
            issue = await asyncio.to_thread(storage_issue, item, get_config())
            if issue:
                async with db_session() as db:
                    await db.execute("UPDATE downloads SET status='storage_wait', error_msg=?, updated_at=? WHERE id=? AND status='submitting'", (issue,datetime.now(timezone.utc).isoformat(),item["id"]))
                    await db.commit()
                return
            resolved_name = inferred_name(direct_url) or inferred_name(item["url"])
            target_path = Path(item["destination"]) / resolved_name if resolved_name else None
            if target_path and (target_path.is_symlink() or Path(str(target_path)+".aria2").is_symlink()):
                raise ValueError("Unsafe destination")
            now = datetime.now(timezone.utc).isoformat()
            check_existing_files = bool(
                get_config()["downloads"].get("existing_file_check_enabled", True)
            )
            identity = None
            if resolved_name and str(direct_url).startswith("https://"):
                identity = await content_identity(direct_url,item.get("resume_tag"))
            can_resume = bool(
                target_path and item.get("downloaded", 0) > 0
                and item.get("name") == resolved_name
                and item.get("size")
                and identity and identity == (item.get("resume_tag"), item["size"])
                and await asyncio.to_thread(Path(str(target_path) + ".aria2").is_file)
                and await asyncio.to_thread(target_path.is_file)
                and not Path(str(target_path) + ".aria2").is_symlink()
                and not target_path.is_symlink()
            )
            if (
                not can_resume and check_existing_files and target_path and (await asyncio.to_thread(target_path.is_file) or await asyncio.to_thread(Path(str(target_path)+".aria2").exists))
                and not item["overwrite_confirmed"]
            ):
                async with db_session() as db:
                    await db.execute(
                        """UPDATE downloads SET status = 'duplicate_pending', name = ?,
                               target_path = ?, error_msg = 'A file with this name already exists', updated_at = ?
                           WHERE id = ? AND status = 'submitting'""",
                        (resolved_name, str(target_path), now, item["id"]),
                    )
                    await db.commit()
                return

            options = {"split": segments}
            if identity:
                if not item.get("size"):
                    item["size"] = identity[1]
                    issue = await asyncio.to_thread(storage_issue,item,get_config())
                    if issue:
                        async with db_session() as db:
                            await db.execute("UPDATE downloads SET status='storage_wait',size=?,error_msg=?,updated_at=? WHERE id=? AND status='submitting'",(identity[1],issue,now,item["id"]))
                            await db.commit()
                        return
                if item.get("size") and item["size"]!=identity[1] and not item.get("overwrite_confirmed"):
                    raise ValueError("Source size changed")
                options["validator"] = identity[0]
            if can_resume:
                options.update(filename=resolved_name, resume=True)
            if not can_resume and (item["overwrite_confirmed"] or not check_existing_files) and target_path and (await asyncio.to_thread(target_path.exists) or await asyncio.to_thread(Path(str(target_path)+".aria2").exists)):
                options["filename"] = await asyncio.to_thread(available_name, target_path)
            # Journal the GID before RPC so a lost response cannot create a second transfer.
            token = uuid.uuid4().hex[:16]
            async with db_session() as db:
                claim = await db.execute("UPDATE downloads SET aria2_gid=?,resume_tag=?,size=COALESCE(?,size) WHERE id=? AND status='submitting' AND aria2_gid IS NULL", (token,identity[0] if identity else None,identity[1] if identity else item.get("size"),item["id"]))
                await db.commit()
                if not claim.rowcount:
                    return
            try:
                gid = await aria2.add_uri(direct_url, item["destination"], gid=token, **options)
            except Exception as exc:
                if isinstance(exc, (TimeoutError, ConnectionError)) or _is_transient_aria2_error(exc):
                    return
                async with db_session() as db:
                    await db.execute("UPDATE downloads SET aria2_gid=NULL WHERE id=? AND aria2_gid=?", (item["id"],token))
                    await db.commit()
                raise
            async with db_session() as db:
                cursor = await db.execute(
                    """UPDATE downloads SET aria2_gid = ?, status = 'downloading', name = ?,
                           error_msg = NULL, updated_at = ? WHERE id = ? AND status = 'submitting'""",
                    (gid, resolved_name or item["name"], now, item["id"]),
                )
                await db.commit()
            if cursor.rowcount == 0:
                try:
                    await aria2.remove(gid)
                except Exception:
                    pass
        except asyncio.CancelledError:
            async with db_session() as db:
                await db.execute(
                    "UPDATE downloads SET status = 'pending', updated_at = ? WHERE id = ? AND status = 'submitting'",
                    (datetime.now(timezone.utc).isoformat(), item["id"]),
                )
                await db.commit()
            raise
        except Exception as exc:
            now = datetime.now(timezone.utc).isoformat()
            async with db_session(row_factory=True) as db:
                current = await (await db.execute(
                    "SELECT status FROM downloads WHERE id = ?", (item["id"],)
                )).fetchone()
                if not current or current["status"] != "submitting":
                    return
                is_youtube = str(item.get("source_key") or "").startswith("youtube:")
                permanent_alldebrid_error = (
                    isinstance(exc, AllDebridError)
                    and exc.code in {"LINK_HOST_NOT_SUPPORTED", "LINK_NOT_SUPPORTED"}
                )
                if is_youtube and permanent_alldebrid_error and youtube_direct_status()["ready"]:
                    await db.execute(
                        """UPDATE downloads SET engine = 'youtube', output_profile = 'mp4',
                               status = 'pending', retry_count = 0,
                               error_msg = 'AllDebrid unavailable; automatic direct fallback', updated_at = ?
                           WHERE id = ? AND status = 'submitting' AND engine = 'aria2'""",
                        (now, item["id"]),
                    )
                    await db.commit()
                    return
                retry_count = (item["retry_count"] or 0) + 1
                max_retries = 1 if is_youtube and permanent_alldebrid_error else (item["max_retries"] if item.get("max_retries") is not None else 5)
                if isinstance(exc, AllDebridError) and exc.code in {"AUTH_BAD_APIKEY","AUTH_USER_BANNED","LINK_DOWN","LINK_HOST_NOT_SUPPORTED","LINK_NOT_SUPPORTED"}:
                    max_retries = 1
                error_detail = _redact(exc)
                if is_youtube and permanent_alldebrid_error:
                    error_detail += ". Install the local direct YouTube tools in Settings to enable automatic fallback"
                if retry_count >= max_retries:
                    await db.execute(
                        """UPDATE downloads SET status = 'failed', error_msg = ?, retry_count = ?, updated_at = ?
                           WHERE id = ? AND status = 'submitting'""",
                        (f"Max retries ({max_retries}) reached. Last error: {error_detail[:400]}", retry_count, now, item["id"]),
                    )
                    await self._move_to_history(db, item["id"], now)
                    if not item["package_id"]:
                        await db.execute("DELETE FROM downloads WHERE id = ? AND status = 'failed'", (item["id"],))
                        asyncio.create_task(send_webhook("download_failed", {
                            "name": item["name"] or item["url"],
                            "destination": item["destination"],
                            "error_msg": error_detail[:400], "status": "failed",
                        }))
                else:
                    await db.execute(
                        """UPDATE downloads SET status = 'error', error_msg = ?, retry_count = ?, updated_at = ?
                           WHERE id = ? AND status = 'submitting'""",
                        (f"Retry {retry_count}/{max_retries} - {error_detail[:400]}", retry_count, now, item["id"]),
                    )
                await db.commit()

    # ------------------------------------------------------------------ #
    #  Main worker loop                                                    #
    # ------------------------------------------------------------------ #

    async def _loop(self):
        # Wait for aria2 to be ready before processing
        for attempt in range(30):
            if not self._running:
                return
            if await aria2.is_alive():
                log("aria2 RPC is ready")
                break
            log(f"Waiting for aria2 RPC... (attempt {attempt + 1}/30)")
            await asyncio.sleep(2)
        else:
            log("aria2 RPC not available after 60s, starting loop anyway")

        while self._running:
            started = time.monotonic()
            try:
                await self._tick()
                self._health["last_tick_error"] = ""
            except Exception as e:
                self._health["tick_errors"] += 1
                self._health["last_tick_error"] = type(e).__name__
                self._record_error("queue_tick", e)
                import traceback; log(f"Queue tick error: {e}\n{traceback.format_exc()}")
            finally:
                self._health["last_tick_at"] = datetime.now(timezone.utc).isoformat()
                self._health["last_tick_seconds"] = round(time.monotonic() - started, 3)
            await asyncio.sleep(1)

    async def _reconcile_engine(self):
        async with db_session(row_factory=True) as db:
            rows = await (await db.execute("SELECT id,url,destination,status FROM downloads WHERE engine='aria2' AND aria2_gid IS NULL AND status IN ('pending','paused','downloading')")).fetchall()
        if not rows:
            return
        tasks = await aria2._call("aria2.tellActive")
        offset = 0
        while True:
            page = await aria2._call("aria2.tellWaiting",[offset,100])
            tasks.extend(page)
            if len(page)<100:
                break
            offset += len(page)
        async with db_session() as db:
            for row in rows:
                gid = match_task(row,tasks)
                if gid:
                    await db.execute("""UPDATE downloads SET aria2_gid=?,status=CASE WHEN status='paused' THEN 'paused' ELSE 'downloading' END
                      WHERE id=? AND aria2_gid IS NULL AND status=? AND NOT EXISTS (SELECT 1 FROM downloads WHERE aria2_gid=?)""",
                      (gid,row["id"],row["status"],gid))
            await db.commit()

    async def _wake_storage(self, now):
        if time.monotonic() < getattr(self, "_storage_next", 0):
            return
        self._storage_next = time.monotonic() + 15
        async with db_session() as db:
            held = await (await db.execute("SELECT id,aria2_gid,destination,size,downloaded,name,volume_id FROM downloads WHERE status='storage_wait' AND aria2_gid IS NOT NULL")).fetchall()
            for entry in held:
                row = dict(zip(("id","gid","destination","size","downloaded","name","volume_id"),entry))
                if not await asyncio.to_thread(storage_issue,row,get_config()):
                    try:
                        await aria2.resume(row["gid"])
                    except Exception:
                        continue
                    await db.execute("UPDATE downloads SET status='downloading',error_msg=NULL WHERE id=? AND status='storage_wait'",(row["id"],))
                    await db.commit()
            waiting = await (await db.execute("SELECT id,destination,size,downloaded,volume_id,name FROM downloads WHERE status='storage_wait' AND aria2_gid IS NULL")).fetchall()
            config = get_config()
            ready = []
            for key, destination, size, done, volume, name in waiting:
                if not await asyncio.to_thread(storage_issue,dict(destination=destination,size=size,downloaded=done,volume_id=volume,name=name),config):
                    ready.append((now,key))
            if not ready:
                return
            await db.executemany("UPDATE downloads SET status='pending', error_msg=NULL, updated_at=? WHERE id=? AND status='storage_wait'", ready)
            await db.commit()

    async def _tick(self):
        from services.interface_priority import interface_priority
        try:
            await interface_priority.apply()
        except Exception as exc:
            self._record_error("speed_limit", exc)
        async with self._control_lock:
            await self._sync_transfers()
        await self._publish_updates()

    async def _sync_transfers(self):
        config = get_config()
        max_concurrent = config["downloads"]["simultaneous"]
        now = datetime.now(timezone.utc).isoformat()
        now_dt = datetime.now(timezone.utc)
        stalled_timeout_hours = max(0, min(168, int(config["downloads"].get("stalled_timeout_hours", 3) or 0)))

        if getattr(self,"_reconcile",False):
            await self._reconcile_engine()
            self._reconcile = False
        await self._wake_storage(now)
        # Never hold SQLite while waiting for the local RPC engine. One JSON-RPC
        # batch keeps tick cost nearly constant as the active queue grows.
        async with db_session(row_factory=True) as db:
            cursor = await db.execute(
                "SELECT * FROM downloads WHERE aria2_gid IS NOT NULL AND status NOT IN ('complete', 'error', 'failed')"
            )
            active_rows = [r for r in await cursor.fetchall() if r["id"] not in self._submission_tasks]
        rpc_started = time.monotonic()
        try:
            aria2_results = await aria2.tell_status_many([row["aria2_gid"] for row in active_rows])
        except Exception as exc:
            aria2_results = {row["aria2_gid"]: exc for row in active_rows}
        if active_rows and any(isinstance(v, dict) for v in aria2_results.values()):
            self._last_rpc_success = time.monotonic()
        self._health["last_aria2_batch_seconds"] = round(time.monotonic() - rpc_started, 3)
        aria2_cleanup: list[tuple[str, str]] = []
        self._stall_checks = {r["id"]: self._stall_checks[r["id"]] for r in active_rows if r["id"] in self._stall_checks}
        for row in active_rows:
            raw = aria2_results.get(row["aria2_gid"])
            if not isinstance(raw,dict) or row["status"]!="downloading" or raw.get("status")!="active":
                continue
            if (not stalled_timeout_hours or int(raw.get("downloadSpeed",0)) or not int(raw.get("totalLength",0))
                    or int(raw.get("completedLength",0))!=row["downloaded"] or raw.get("verifyIntegrityPending")=="true"):
                self._stall_checks.pop(row["id"],None)
                continue
            since, stage = self._stall_checks.setdefault(row["id"],(time.monotonic(),0))
            idle = time.monotonic()-since
            if idle>=120 and stage==0 and int(raw.get("connections",0))==0:
                if await asyncio.to_thread(storage_issue,dict(row),config):
                    continue
                try:
                    fresh=await aria2.tell_status(row["aria2_gid"])
                    if fresh.get("status")=="active" and fresh.get("completedLength")==raw.get("completedLength") and not int(fresh.get("downloadSpeed",0)):
                        await aria2.pause(row["aria2_gid"])
                        self._stall_checks[row["id"]]=(since,1)
                        await aria2.resume(row["aria2_gid"])
                except Exception as exc:
                    self._record_error("recovery",type(exc).__name__)
            elif idle>=300 and stage==1 and (row["resume_tag"] or not row["downloaded"]):
                if await asyncio.to_thread(storage_issue,dict(row),config):
                    continue
                try:
                    fresh=await aria2.tell_status(row["aria2_gid"])
                    if fresh.get("status")=="active" and fresh.get("completedLength")==raw.get("completedLength") and not int(fresh.get("downloadSpeed",0)):
                        await aria2._call("aria2.remove",[row["aria2_gid"]])
                        self._stall_checks[row["id"]]=(since,2)
                except Exception as exc:
                    self._record_error("recovery",type(exc).__name__)

        async with db_session(row_factory=True) as db:

            # ---- Update status for downloads submitted to aria2 ---- #
            for row in active_rows:
                try:
                    data = aria2_results[row["aria2_gid"]]
                    if isinstance(data, Exception):
                        raise data
                    parsed = aria2.parse_status(data)
                    if parsed["status"]=="paused" and row["status"]=="downloading" and self._stall_checks.get(row["id"],(0,0))[1]==1:
                        await aria2.resume(row["aria2_gid"])
                        continue

                    if row["status"] == "paused" and parsed["status"] != "complete":
                        if parsed["status"] == "downloading":
                            await aria2.pause(row["aria2_gid"])
                        continue
                    if parsed["status"] == "downloading" and row["status"] == "downloading":
                        issue = await asyncio.to_thread(storage_issue, dict(row), config)
                        if issue:
                            await aria2.pause(row["aria2_gid"])
                            await db.execute("UPDATE downloads SET status='storage_wait',speed=0,error_msg=? WHERE id=? AND status='downloading'",(issue,row["id"]))
                            continue
                    if row["status"] == "storage_wait":
                        continue
                    name_update = parsed["name"] if parsed["name"] else row["name"]
                    progressed = parsed["downloaded"] > (row["downloaded"] or 0)
                    last_progress_at = now if progressed else (
                        row["last_progress_at"] or row["created_at"] or now
                    )
                    last_progress_dt = _parse_datetime(last_progress_at) or now_dt

                    if (
                        stalled_timeout_hours > 0
                        and parsed["status"] == "downloading"
                        and parsed["progress"] < 100
                        and now_dt - last_progress_dt >= timedelta(hours=stalled_timeout_hours)
                    ):
                        aria2_cleanup.append(("remove", row["aria2_gid"]))
                        await self._expire_download(
                            db, row, parsed, data, now, stalled_timeout_hours
                        )
                        continue

                    if parsed["status"] == "complete" and not await asyncio.to_thread(verify_output,dict(row),data,parsed):
                        parsed.update(status="error",error_msg="integrity")
                    if parsed["status"] == "error":
                        parsed["error_msg"] = ("integrity" if parsed["error_msg"] == "integrity"
                            else reason(str(data.get("errorCode")),parsed["error_msg"]))
                        if parsed["error_msg"] in ("space","permission"):
                            await db.execute("UPDATE downloads SET status='storage_wait', aria2_gid=NULL, speed=0,error_msg=?,updated_at=? WHERE id=? AND aria2_gid=?", (parsed['error_msg'],now,row["id"],row["aria2_gid"]))
                            aria2_cleanup.append(("result",row["aria2_gid"]))
                            continue
                        # Retry logic
                        retry_count = (row["retry_count"] or 0) + 1
                        max_retries = row["max_retries"] if row["max_retries"] is not None else 5

                        aria2_cleanup.append(("result", row["aria2_gid"]))

                        if retry_count >= max_retries or parsed["error_msg"] in ("missing","authentication","integrity","cookies"):
                            # Max retries reached — mark as failed definitively
                            cursor = await db.execute(
                                """UPDATE downloads SET
                                       name = ?, status = 'failed', progress = ?,
                                       speed = 0, size = ?, downloaded = ?,
                                       error_msg = ?, retry_count = ?,
                                       aria2_gid = NULL, updated_at = ?
                                   WHERE id = ? AND aria2_gid = ? AND status NOT IN ('complete', 'failed')""",
                                (name_update, parsed["progress"], parsed["size"],
                                 parsed["downloaded"],
                                 f"Max retries ({max_retries}) reached. Last error: {parsed['error_msg']}",
                                 retry_count, now, row["id"], row["aria2_gid"]),
                            )
                            if cursor.rowcount == 0:
                                continue
                            # Move to history and remove from active queue
                            await self._move_to_history(db, row["id"], now)
                            if not row["package_id"]:
                                await db.execute("DELETE FROM downloads WHERE id = ?", (row["id"],))
                            if not row["package_id"]:
                                asyncio.create_task(send_webhook("download_failed", {
                                    "name": name_update, "destination": row["destination"],
                                    "size": parsed["size"], "error_msg": parsed["error_msg"],
                                    "status": "failed",
                                }))
                        else:
                            # Retry: reset to pending
                            await db.execute(
                                """UPDATE downloads SET
                                       name = ?, status = 'error', downloaded = ?, size = ?,
                                       speed = 0, aria2_gid = NULL,
                                       retry_count = ?,
                                       error_msg = ?,
                                       updated_at = ?
                                   WHERE id = ? AND aria2_gid = ? AND status NOT IN ('complete', 'failed')""",
                                (name_update, parsed["downloaded"] or row["downloaded"], parsed["size"] or row["size"], retry_count,
                                 f"Retry {retry_count}/{max_retries} - {parsed['error_msg']}",
                                 now, row["id"], row["aria2_gid"]),
                            )
                    elif parsed["status"] == "complete":
                        aria2_cleanup.append(("result", row["aria2_gid"]))
                        await self._finalize_download(db, row, parsed, now)
                    else:
                        unchanged = (name_update,parsed["status"],parsed["progress"],parsed["speed"],
                                     parsed["size"] or row["size"],parsed["downloaded"])
                        if unchanged == tuple(row[k] for k in ("name","status","progress","speed","size","downloaded")):
                            continue
                        await db.execute(
                            """UPDATE downloads SET
                                   name = ?, status = ?, progress = ?,
                                   speed = ?, size = ?, downloaded = ?,
                                   updated_at = ?, last_progress_at = ?
                               WHERE id = ? AND aria2_gid = ? AND status NOT IN ('complete', 'failed')""",
                            (name_update, parsed["status"], parsed["progress"],
                             parsed["speed"], parsed["size"] or row["size"], parsed["downloaded"],
                             now, last_progress_at, row["id"], row["aria2_gid"]),
                        )

                except Exception as e:
                    log(f"aria2 status check failed for {row['id']} (gid={row['aria2_gid']}): {type(e).__name__}: {e}")
                    if _is_transient_aria2_error(e):
                        self._health["temporary_aria2_errors"] += 1
                        self._record_error("aria2_temporary", f"{type(e).__name__}: {e}")
                        # Keep the GID: aria2 may still be downloading while RPC is slow.
                        await db.execute(
                            """UPDATE downloads SET
                                   error_msg = ?, updated_at = ?
                               WHERE id = ? AND status NOT IN ('complete', 'failed')""",
                            (f"Temporary aria2 status check failed: {type(e).__name__}", now, row["id"]),
                        )
                        continue

                    if _is_missing_aria2_gid_error(e) and row["status"] != "paused":
                        # aria2 really doesn't know this GID anymore — reset to pending.
                        await db.execute(
                            """UPDATE downloads SET
                                   aria2_gid = NULL, status = 'pending', speed = 0, updated_at = ?
                               WHERE id = ? AND status NOT IN ('complete', 'error', 'failed')""",
                            (now, row["id"]),
                        )
                    else:
                        self._record_error("aria2_status", f"{type(e).__name__}: {e}")
                        await db.execute(
                            """UPDATE downloads SET
                                   error_msg = ?, updated_at = ?
                               WHERE id = ? AND status NOT IN ('complete', 'failed')""",
                            (f"aria2 status check failed: {type(e).__name__}", now, row["id"]),
                        )

            await db.commit()

            # Recover abandoned submissions, but never reset a live resolver task.
            stale_rows = await (await db.execute(
                """SELECT id FROM downloads
                   WHERE status = 'submitting' AND aria2_gid IS NULL
                   AND datetime(updated_at) <= datetime('now', '-5 minutes')"""
            )).fetchall()
            live_submissions = set(self._submission_tasks) | set(self.youtube_downloads.tasks)
            for stale in stale_rows:
                if stale["id"] in live_submissions:
                    continue
                await db.execute(
                    """UPDATE downloads SET status = 'pending',
                           error_msg = 'Recovered stale submission', updated_at = ?
                       WHERE id = ? AND status = 'submitting'""",
                    (now, stale["id"]),
                )
            await db.commit()

            # ---- Submit new downloads if slots are available ---- #
            cursor = await db.execute(
                """SELECT COUNT(*) FROM downloads
                   WHERE status IN ('submitting', 'downloading', 'postprocessing')
                   OR (aria2_gid IS NOT NULL AND status NOT IN ('complete', 'failed'))"""
            )
            (active_count,) = await cursor.fetchone()
            self._health["active_downloads"] = active_count

            cursor = await db.execute("SELECT COUNT(*) FROM downloads WHERE status = 'pending'")
            (pending_count,) = await cursor.fetchone()
            self._health["pending_downloads"] = pending_count

            slots = max_concurrent - active_count
            if slots > 0 and pending_count:
                reservations = {}
                running = await (await db.execute(
                    "SELECT * FROM downloads WHERE status IN ('submitting','downloading','postprocessing')"
                )).fetchall()
                for current in running:
                    await asyncio.to_thread(storage_issue, dict(current), config, reservations, True)
                candidates = await db.execute(
                    """SELECT * FROM downloads WHERE status='pending' AND aria2_gid IS NULL
                       ORDER BY position, created_at, id"""
                )
                segments = config["downloads"].get("download_segments", 1)
                started = 0
                async for item in candidates:
                    if started >= slots:
                        break
                    item = dict(item)
                    if item["engine"] == "youtube" and not self.youtube_downloads.can_start():
                        continue
                    issue = await asyncio.to_thread(storage_issue, item, config, reservations)
                    if issue:
                        await db.execute("UPDATE downloads SET status='storage_wait', error_msg=?, updated_at=? WHERE id=? AND status='pending'", (issue, now, item["id"]))
                        await db.commit()
                        continue
                    cursor = await db.execute(
                        """UPDATE downloads SET status = 'submitting', volume_id = ?, updated_at = ?
                           WHERE id = ? AND status = 'pending' AND aria2_gid IS NULL""",
                        (item.get("volume_id"), now, item["id"]),
                    )
                    if cursor.rowcount == 0:
                        continue
                    await db.commit()
                    started += 1
                    if item["engine"] == "youtube":
                        if not self.youtube_downloads.start(dict(item)):
                            await db.execute(
                                "UPDATE downloads SET status = 'pending' WHERE id = ? AND status = 'submitting'",
                                (item["id"],),
                            )
                            await db.commit()
                            started -= 1
                    else:
                        self._start_submission(dict(item), segments)

            # ---- Auto-retry errored downloads after a delay ---- #
            retry_delay = max(0, min(3600, int(config["downloads"].get("retry_delay_seconds", 5) or 0)))
            cursor = await db.execute(
                """SELECT id,retry_count,updated_at FROM downloads
                   WHERE status = 'error' AND retry_count > 0
                   AND retry_count < COALESCE(max_retries, 5)
                   AND aria2_gid IS NULL"""
            )
            retry_rows = [r for r in await cursor.fetchall()
                          if (now_dt - (_parse_datetime(r["updated_at"]) or now_dt)).total_seconds()
                          >= delay(r["retry_count"],retry_delay)]
            for row in retry_rows:
                await db.execute(
                    "UPDATE downloads SET status = 'pending', speed = 0, updated_at = ? WHERE id = ? AND status='error'",
                    (now, row["id"]),
                )
            if retry_rows:
                await db.commit()

            # ---- Update package statuses ---- #
            await self._update_package_statuses(db, now)

        for action, gid in aria2_cleanup:
            try:
                if action == "remove":
                    await aria2.remove(gid)
                else:
                    await aria2.remove_result(gid)
            except Exception as exc:
                self._record_error("aria2_cleanup", exc)

    async def _publish_updates(self):
        now = datetime.now(timezone.utc).isoformat()
        now_ts = time.time()
        if now_ts - self._last_torrent_check >= 5:
            self._last_torrent_check = now_ts
            await check_torrents(self, now)

        snapshot, changed = await self.refresh_snapshot()
        if changed and self._ws_manager:
            await self._ws_manager.broadcast({
                "type": "downloads_update",
                "revision": snapshot["revision"],
                "data": snapshot["downloads"],
                "outcomes": sorted(self._outcomes),
                "packages": snapshot["packages"],
                "recovery": snapshot.get("recovery"),
                "queue_stats": snapshot.get("queue_stats"),
                "torrents": snapshot["torrents"],
            })

        self._outcomes.clear()
        await self._maybe_auto_refresh_media()

    async def _is_media_auto_refresh_idle(self) -> bool:
        async with db_session() as db:
            cursor = await db.execute("SELECT COUNT(*) FROM downloads WHERE status NOT IN ('complete', 'failed')")
            (download_count,) = await cursor.fetchone()
            if download_count:
                return False

            cursor = await db.execute("SELECT COUNT(*) FROM packages")
            (package_count,) = await cursor.fetchone()
            if package_count:
                return False

            cursor = await db.execute(
                "SELECT COUNT(*) FROM torrents WHERE status IN ('processing', 'ready_importing')"
            )
            (torrent_count,) = await cursor.fetchone()
            return torrent_count == 0

    async def _maybe_auto_refresh_media(self):
        if (
            not self._media_auto_refresh_pending
            or self._media_auto_refresh_running
            or time.monotonic() < self._media_auto_refresh_retry_at
        ):
            return
        if not await self._is_media_auto_refresh_idle():
            return

        self._media_auto_refresh_running = True
        try:
            # Re-check immediately before the external media API calls.
            if not await self._is_media_auto_refresh_idle():
                return
            result = await auto_refresh_recommended_libraries()
            refreshed = result.get("refreshed", [])
            errors = result.get("errors", [])
            if refreshed:
                names = ", ".join(item.get("library_title") or item.get("library_key", "") for item in refreshed)
                log(f"Media auto-refresh completed for: {names}")
            if errors:
                self._media_auto_refresh_retry_at = time.monotonic() + 300
                retry_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
                async with db_session() as db:
                    await db.execute(
                        "UPDATE media_refresh_state SET pending = 1, retry_at = ?, updated_at = ? WHERE id = 1",
                        (retry_at, datetime.now(timezone.utc).isoformat()),
                    )
                    await db.commit()
                for item in errors:
                    self._record_error("media_auto_refresh", item.get("error", "Unknown media refresh error"))
                return
            self._media_auto_refresh_pending = False
            self._media_auto_refresh_retry_at = 0.0
            async with db_session() as db:
                await db.execute(
                    "UPDATE media_refresh_state SET pending = 0, retry_at = NULL, updated_at = ? WHERE id = 1",
                    (datetime.now(timezone.utc).isoformat(),),
                )
                await db.commit()
        except Exception as e:
            self._media_auto_refresh_retry_at = time.monotonic() + 300
            retry_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
            async with db_session() as db:
                await db.execute(
                    "UPDATE media_refresh_state SET pending = 1, retry_at = ?, updated_at = ? WHERE id = 1",
                    (retry_at, datetime.now(timezone.utc).isoformat()),
                )
                await db.commit()
            self._record_error("media_auto_refresh", f"{type(e).__name__}: {e}")
        finally:
            self._media_auto_refresh_running = False

    async def _move_torrent_to_history(self, db, row, now: str, error_msg: str):
        pkg_name = None
        if row["package_id"]:
            cursor = await db.execute(
                "SELECT name FROM packages WHERE id = ?", (row["package_id"],)
            )
            package = await cursor.fetchone()
            if package:
                pkg_name = package["name"]

        await db.execute(
            """INSERT OR REPLACE INTO history
               (id, name, url, destination, size, status, error_msg, package_name,
                created_at, completed_at, package_id, source_key)
               VALUES (?, ?, ?, ?, ?, 'failed', ?, ?, ?, ?, ?, ?)""",
            (
                row["id"],
                row["name"],
                f"alldebrid://magnet/{row['alldebrid_id']}",
                row["destination"],
                row["size"],
                error_msg,
                pkg_name,
                row["created_at"],
                now,
                row["package_id"],
                row["source_key"],
            ),
        )

    async def _fail_torrent(self, db, row, now: str, error_msg: str):
        cursor = await db.execute(
            """UPDATE torrents SET
                   status = 'error', speed = 0,
                   status_message = ?, updated_at = ?
               WHERE id = ? AND status IN ('processing', 'ready_importing')""",
            (error_msg, now, row["id"]),
        )
        if cursor.rowcount == 0:
            return

        await self._move_torrent_to_history(db, row, now, error_msg)
        if row["package_id"]:
            await self._check_package_complete(db, row["package_id"], now)
        else:
            await db.execute("DELETE FROM torrents WHERE id = ?", (row["id"],))
            asyncio.create_task(send_webhook("download_failed", {
                "name": row["name"] or "Torrent",
                "destination": row["destination"],
                "size": row["size"],
                "error_msg": error_msg,
                "status": "failed",
            }))
        await db.commit()

    async def _move_to_history(self, db, download_id: str, now: str):
        cursor = await db.execute("SELECT * FROM downloads WHERE id = ?", (download_id,))
        row = await cursor.fetchone()
        if not row:
            return

        pkg_name = None
        if row["package_id"]:
            pcur = await db.execute("SELECT name FROM packages WHERE id = ?", (row["package_id"],))
            prow = await pcur.fetchone()
            if prow:
                pkg_name = prow["name"]

        await db.execute(
            """INSERT OR REPLACE INTO history
               (id, name, url, destination, size, status, error_msg, package_name,
                created_at, completed_at, source_key, package_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (row["id"], row["name"], row["url"], row["destination"],
             row["size"], row["status"], row["error_msg"], pkg_name,
             row["created_at"], now, row["source_key"], row["package_id"]),
        )
        await db.execute("UPDATE history SET downloaded=?,resume_tag=? WHERE id=?", (row["downloaded"],row["resume_tag"],download_id))
        self._storage_next = 0
        self._outcomes.add(row["status"])
        if row["status"] == "complete":
            self._media_auto_refresh_pending = True
            await db.execute(
                "UPDATE media_refresh_state SET pending = 1, retry_at = NULL, updated_at = ? WHERE id = 1",
                (now,),
            )
        await db.commit()

    async def _check_package_complete(self, db, package_id: str, now: str):
        pcur = await db.execute("SELECT * FROM packages WHERE id = ?", (package_id,))
        pkg = await pcur.fetchone()
        if not pkg or pkg["status"] != "active":
            return

        cursor = await db.execute(
            "SELECT COUNT(*) FROM torrents WHERE package_id = ? AND status IN ('processing', 'ready_importing')",
            (package_id,),
        )
        (pending_torrents,) = await cursor.fetchone()
        if pending_torrents:
            return

        cursor = await db.execute(
            "SELECT COUNT(*) FROM downloads WHERE package_id = ? AND status NOT IN ('complete', 'failed')",
            (package_id,),
        )
        (remaining,) = await cursor.fetchone()
        if remaining == 0:
            claim = await db.execute(
                """UPDATE packages SET status = 'finalizing', updated_at = ?
                   WHERE id = ? AND status = 'active'""",
                (now, package_id),
            )
            if claim.rowcount == 0:
                return
            await db.commit()

            cursor = await db.execute(
                "SELECT COUNT(*) FROM downloads WHERE package_id = ?",
                (package_id,),
            )
            (total_downloads,) = await cursor.fetchone()

            # All downloads in package are done
            cursor = await db.execute(
                "SELECT COUNT(*) FROM downloads WHERE package_id = ? AND status = 'failed'",
                (package_id,),
            )
            (failed_downloads,) = await cursor.fetchone()
            cursor = await db.execute(
                "SELECT COUNT(*) FROM torrents WHERE package_id = ? AND status IN ('error', 'import_failed')",
                (package_id,),
            )
            (failed_torrents,) = await cursor.fetchone()
            failed_sources = pkg["failed_sources"] or 0
            pkg_status = "complete" if failed_downloads == 0 and failed_torrents == 0 and failed_sources == 0 else "partial"

            # Remove all package downloads from active table
            await db.execute("DELETE FROM downloads WHERE package_id = ?", (package_id,))
            await db.execute("DELETE FROM torrents WHERE package_id = ?", (package_id,))
            # Delete the package itself so it disappears from the UI
            await db.execute("DELETE FROM packages WHERE id = ?", (package_id,))
            await db.commit()

            # Webhook
            if total_downloads > 0 or failed_torrents > 0 or failed_sources > 0:
                asyncio.create_task(send_webhook("package_complete", {
                    "name": pkg["name"], "package_name": pkg["name"],
                    "destination": pkg["destination"], "status": pkg_status,
                }))

    async def _update_package_statuses(self, db, now: str):
        cursor = await db.execute("SELECT id FROM packages WHERE status = 'active'")
        pkgs = await cursor.fetchall()
        for pkg in pkgs:
            await self._check_package_complete(db, pkg["id"], now)

    async def finalize_youtube(self, item: dict, event: dict):
        path = Path(str(event.get("path") or ""))
        try:
            path.resolve().relative_to(Path(item["destination"]).resolve())
        except (ValueError, OSError):
            await self.fail_youtube(item, "YouTube worker returned a file outside the destination")
            return
        if not path.is_file():
            await self.fail_youtube(item, "YouTube final file is missing")
            return
        now = datetime.now(timezone.utc).isoformat()
        async with db_session(row_factory=True) as db:
            cursor = await db.execute(
                """UPDATE downloads SET name = ?, status = 'complete', progress = 100, speed = 0,
                       size = ?, downloaded = ?, error_msg = NULL, updated_at = ?, last_progress_at = ?
                   WHERE id = ? AND engine = 'youtube' AND status IN ('submitting', 'downloading', 'postprocessing')""",
                (path.name, path.stat().st_size, path.stat().st_size, now, now, item["id"]),
            )
            if cursor.rowcount == 0:
                return
            await self._move_to_history(db, item["id"], now)
            if not item["package_id"]:
                await db.execute("DELETE FROM downloads WHERE id = ?", (item["id"],))
                asyncio.create_task(send_webhook("download_complete", {
                    "name": path.name, "destination": item["destination"],
                    "size": path.stat().st_size, "status": "complete",
                }))
            else:
                await self._check_package_complete(db, item["package_id"], now)
            await db.commit()

    async def fail_youtube(self, item: dict, message: str):
        now = datetime.now(timezone.utc).isoformat()
        async with db_session(row_factory=True) as db:
            current = await (await db.execute(
                "SELECT status FROM downloads WHERE id = ?", (item["id"],)
            )).fetchone()
            if not current or current["status"] in ("paused", "complete", "failed"):
                return
            retry_count = (item["retry_count"] or 0) + 1
            max_retries = item["max_retries"] if item["max_retries"] is not None else 3
            message = _redact(message)
            if "cookie" in message.lower() and any(word in message.lower() for word in ("invalid","expired","rotated")):
                max_retries=1
                message="cookies"
            if retry_count >= max_retries:
                await db.execute(
                    """UPDATE downloads SET status = 'failed', speed = 0, error_msg = ?, retry_count = ?, updated_at = ?
                       WHERE id = ? AND engine = 'youtube'""",
                    (f"Max retries ({max_retries}) reached. Last error: {message[:400]}", retry_count, now, item["id"]),
                )
                await self._move_to_history(db, item["id"], now)
                if not item["package_id"]:
                    await db.execute("DELETE FROM downloads WHERE id = ?", (item["id"],))
                    asyncio.create_task(send_webhook("download_failed", {
                        "name": item["name"] or item["url"], "destination": item["destination"],
                        "error_msg": message[:400], "status": "failed",
                    }))
                else:
                    await self._check_package_complete(db, item["package_id"], now)
            else:
                await db.execute(
                    """UPDATE downloads SET status = 'error', speed = 0, error_msg = ?, retry_count = ?, updated_at = ?
                       WHERE id = ? AND engine = 'youtube'""",
                    (f"Retry {retry_count}/{max_retries} - {message[:400]}", retry_count, now, item["id"]),
                )
            await db.commit()

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    async def add_downloads(
        self, urls: list, destination: str, package_id: str = None,
        allow_duplicates: bool = False,
    ) -> list:
        now = datetime.now(timezone.utc).isoformat()
        ids = []
        seen = set()
        skip_nfo = bool(get_config()["downloads"].get("skip_nfo_files", True))
        async with db_session(row_factory=True) as db:
            cursor = await db.execute("SELECT COALESCE(MAX(position), 0) FROM downloads")
            (max_pos,) = await cursor.fetchone()
            pos = max_pos + 1
            max_retries = max(0, min(20, int(get_config()["downloads"].get("max_retries", 3) or 0)))

            for url in urls:
                byte_count = getattr(url, "byte_count", 0)
                url = url.strip()
                if not url or (url in seen and not allow_duplicates) or (skip_nfo and _looks_like_nfo(url)):
                    continue
                seen.add(url)
                video_id = youtube_video_id(url)
                item_source_key = f"youtube:{video_id}" if video_id else source_key("url", url)
                stored_url = canonical_video_url(video_id) if video_id else url

                # Skip if this URL is already in the active queue
                if not allow_duplicates:
                    cursor = await db.execute(
                        """SELECT id FROM downloads
                           WHERE (url = ? OR source_key = ?)
                           AND status IN ('pending', 'submitting', 'downloading', 'postprocessing', 'debrid', 'paused', 'error', 'duplicate_pending')""",
                        (stored_url, item_source_key),
                    )
                    if await cursor.fetchone():
                        continue

                dl_id = str(uuid.uuid4())
                await db.execute(
                    """INSERT INTO downloads
                       (id, url, status, destination, created_at, updated_at, position,
                        package_id, max_retries, last_progress_at, source_key,
                        engine, source_id, output_profile, size)
                       VALUES (?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, 'aria2', ?, ?, ?)""",
                    (
                        dl_id, stored_url, destination, now, now, pos, package_id,
                        max_retries, now, item_source_key, video_id or None,
                        "alldebrid_mp4" if video_id else None, byte_count,
                    ),
                )
                if not video_id:
                    await db.execute("""UPDATE downloads SET (name,size,downloaded,resume_tag) =
                        (SELECT name,size,downloaded,resume_tag FROM history WHERE url=? AND destination=? AND status='failed'
                         AND downloaded>0 ORDER BY completed_at DESC LIMIT 1)
                        WHERE id=? AND EXISTS (SELECT 1 FROM history WHERE url=? AND destination=? AND status='failed' AND downloaded>0)""",
                        (stored_url,destination,dl_id,stored_url,destination))
                ids.append(dl_id)
                pos += 1
            await db.commit()

        return ids

    async def add_youtube_downloads(
        self, items: list[dict], destination: str, *, engine: str,
        output_profile: str = "mp4", package_id: str | None = None,
    ) -> list[str]:
        now = datetime.now(timezone.utc).isoformat()
        ids = []
        async with db_session(row_factory=True) as db:
            (position,) = await (await db.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM downloads"
            )).fetchone()
            max_retries = max(0, min(20, int(get_config()["downloads"].get("max_retries", 3) or 0)))
            for item in items:
                video_id = str(item.get("id") or "")
                key = f"youtube:{video_id}"
                exists = await (await db.execute(
                    "SELECT 1 FROM downloads WHERE source_key = ? LIMIT 1", (key,)
                )).fetchone()
                if exists:
                    continue
                dl_id = str(uuid.uuid4())
                await db.execute(
                    """INSERT INTO downloads
                       (id, url, name, status, destination, created_at, updated_at, position,
                        package_id, max_retries, last_progress_at, source_key, engine,
                        source_id, output_profile, source_metadata)
                       VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        dl_id, item["url"], item.get("title") or video_id, destination,
                        now, now, position, package_id, max_retries, now, key,
                        "youtube" if engine == "youtube" else "aria2", video_id,
                        output_profile if engine == "youtube" else "alldebrid_mp4",
                        json.dumps(item, ensure_ascii=True),
                    ),
                )
                ids.append(dl_id)
                position += 1
            await db.commit()
        return ids

    async def create_package(
        self,
        name: str,
        destination: str,
        status: str = "active",
        source_count: int = 0,
    ) -> str:
        now = datetime.now(timezone.utc).isoformat()
        pkg_id = str(uuid.uuid4())

        async with db_session() as db:
            await db.execute(
                """INSERT INTO packages
                   (id, name, destination, status, source_count, failed_sources, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 0, ?, ?)""",
                (pkg_id, name, destination, status, source_count, now, now),
            )
            await db.commit()

        return pkg_id

    async def activate_package(self, package_id: str, failed_sources: int = 0):
        now = datetime.now(timezone.utc).isoformat()
        async with db_session(row_factory=True) as db:
            await db.execute(
                """UPDATE packages SET status = 'active', failed_sources = ?, updated_at = ?
                   WHERE id = ? AND status = 'assembling'""",
                (max(0, failed_sources), now, package_id),
            )
            await db.commit()
            await self._check_package_complete(db, package_id, now)

    async def add_package(self, name: str, urls: list, destination: str) -> dict:
        pkg_id = await self.create_package(name, destination, source_count=len(urls))
        ids = await self.add_downloads(urls, destination, package_id=pkg_id)
        return {"package_id": pkg_id, "download_ids": ids}

    async def import_torrent_links(
        self,
        name: str,
        links: list[str],
        destination: str,
        package_id: str | None = None,
    ) -> dict:
        """Import resolved torrent files, grouping multi-file contents."""
        if package_id:
            ids = await self.add_downloads(links, destination, package_id=package_id)
            return {"package_id": package_id, "download_ids": ids}
        if len(links) > 1:
            return await self.add_package(name or "Torrent", links, destination)
        ids = await self.add_downloads(links, destination)
        return {"package_id": None, "download_ids": ids}

    @staticmethod
    async def _confirm_pause(gid):
        state = await aria2.tell_status(gid)
        if state.get("status") == "paused":
            return
        await aria2.pause(gid)
        for _ in range(24):
            await asyncio.sleep(.2)
            state = await aria2.tell_status(gid)
            if state.get("status") == "paused":
                return
            if state.get("status") in ("complete", "removed", "error"):
                break
        raise RuntimeError("Pause not confirmed")

    async def _stop_transfer(self, row):
        from fastapi import HTTPException
        gid = row["aria2_gid"]
        try:
            before = await aria2.tell_status(gid)
        except Exception as exc:
            if _is_missing_aria2_gid_error(exc):
                # No proof of ownership. Remove only the stale queue entry.
                return False
            raise
        state = before.get("status")
        if state in ("complete", "error", "removed"):
            await aria2.remove_result(gid)
            return state == "complete"
        if state not in ("active", "waiting", "paused"):
            raise RuntimeError("Unknown engine state")
        identity = await asyncio.to_thread(partial_identity, before)
        if await aria2._call("aria2.remove", [gid]) != gid:
            raise RuntimeError("Unexpected removal acknowledgement")
        # Keep a stopped item out of automatic retries if confirmation or cleanup fails.
        async with db_session() as db:
            await db.execute(
                "UPDATE downloads SET status='paused' WHERE id=? AND aria2_gid=?",
                (row["id"], gid),
            )
            await db.commit()
        for _ in range(25):
            await asyncio.sleep(.2)
            try:
                after = await aria2.tell_status(gid)
            except Exception as exc:
                if not _is_missing_aria2_gid_error(exc):
                    raise
                # A paused job can disappear without a stopped-result record.
                after = dict(before, status="removed")
            if after.get("status") in ("removed", "complete", "error"):
                break
        else:
            raise RuntimeError("Still active")
        cleaned = after["status"] != "removed"
        if after["status"] == "removed" and identity:
            async with db_session() as db:
                other = await (await db.execute(
                    "SELECT 1 FROM downloads WHERE id!=? AND (aria2_gid=? OR (destination=? AND name=?))",
                    (row["id"], gid, row["destination"], identity[0].name))).fetchone()
            if other is None:
                try:
                    cleaned = await asyncio.to_thread(
                        cleanup_partial, dict(row), after, get_config(), identity
                    )
                except OSError as exc:
                    raise HTTPException(409, "DM_CLEANUP_FAILED") from exc
        await aria2.remove_result(gid)
        return cleaned

    async def pause_download(self, download_id: str):
        async with self._control_lock:
            return await self._pause_download(download_id)

    async def _pause_download(self, download_id: str):
        async with db_session(row_factory=True) as db:
            row = await (await db.execute(
                "SELECT aria2_gid, status, engine FROM downloads WHERE id = ?", (download_id,)
            )).fetchone()
        if row and row["status"] == "submitting":
            from fastapi import HTTPException
            raise HTTPException(409, "Submission in progress. Try again shortly.")
        if row and row["engine"] == "youtube":
            await self.youtube_downloads.cancel(download_id)
        elif row and row["status"] in ("pending", "downloading") and row["aria2_gid"]:
            self._stall_checks.pop(download_id,None)
            try:
                await self._confirm_pause(row["aria2_gid"])
            except Exception as exc:
                from fastapi import HTTPException
                raise HTTPException(409, "DM_PAUSE_PENDING") from exc
        async with db_session() as db:
            now = datetime.now(timezone.utc).isoformat()
            await db.execute(
                """UPDATE downloads SET status = 'paused', speed = 0, updated_at = ?
                   WHERE id = ? AND status IN ('pending', 'submitting', 'downloading', 'postprocessing', 'error')""",
                (now, download_id),
            )
            await db.commit()

    async def resume_download(self, download_id: str):
        async with self._control_lock:
            return await self._resume_download(download_id)

    async def _resume_download(self, download_id: str):
        async with db_session(row_factory=True) as db:
            row = await (await db.execute(
                "SELECT * FROM downloads WHERE id = ?", (download_id,)
            )).fetchone()
        if not row or row["status"] not in ("paused", "error", "failed"):
            return

        issue = await asyncio.to_thread(storage_issue,dict(row),get_config())
        if issue:
            async with db_session() as db:
                await db.execute("UPDATE downloads SET status='storage_wait',error_msg=? WHERE id=? AND status='paused'",(issue,download_id))
                await db.commit()
            return
        new_status = "pending"
        clear_gid = False
        if row["aria2_gid"]:
            try:
                await aria2.resume(row["aria2_gid"])
                new_status = "downloading"
            except Exception as exc:
                if not _is_missing_aria2_gid_error(exc):
                    from fastapi import HTTPException
                    raise HTTPException(409, "DM_RESUME_PENDING") from exc
                clear_gid = True

        async with db_session() as db:
            if clear_gid:
                await db.execute(
                    "UPDATE downloads SET aria2_gid = NULL WHERE id = ?", (download_id,)
                )
            now = datetime.now(timezone.utc).isoformat()
            if row["status"] == "failed":
                await db.execute(
                    "UPDATE downloads SET status = ?, retry_count = 0, error_msg = NULL, updated_at = ? WHERE id = ?",
                    (new_status, now, download_id),
                )
            else:
                await db.execute(
                    "UPDATE downloads SET status = ?, updated_at = ? WHERE id = ? AND status IN ('paused', 'error', 'failed')",
                    (new_status, now, download_id),
                )
            await db.commit()

    async def remove_download(self, download_id: str):
        async with self._control_lock:
            return await self._remove_download(download_id)

    async def _remove_download(self, download_id: str):
        retained = False
        async with db_session(row_factory=True) as db:
            row = await (await db.execute(
                "SELECT * FROM downloads WHERE id = ?", (download_id,)
            )).fetchone()
        if row and row["status"] == "submitting":
            from fastapi import HTTPException
            raise HTTPException(409, "Submission in progress. Try again shortly.")
        if row and row["engine"] == "youtube":
            await self.youtube_downloads.cancel(download_id)
            source_id = str(row["source_id"] or "")
            destination = Path(row["destination"])
            if source_id and destination.is_dir() and not await asyncio.to_thread(storage_issue,dict(row),get_config()):
                for partial in destination.glob("*.part*"):
                    if partial.is_file() and not partial.is_symlink() and partial.name.endswith(".part") and f"[{source_id}]" in partial.name:
                        try:
                            partial.unlink()
                        except OSError:
                            pass
        elif row and row["aria2_gid"]:
            from fastapi import HTTPException
            try:
                retained = await self._stop_transfer(row) is False
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(409, "DM_STOP_PENDING") from exc
            self._stall_checks.pop(download_id, None)
        async with db_session() as db:
            self._storage_next = 0
            await db.execute("DELETE FROM downloads WHERE id = ?", (download_id,))
            await db.commit()
        return retained

    async def pause_all(self):
        async with db_session(row_factory=True) as db:
            cursor = await db.execute(
                "SELECT id FROM downloads WHERE status = 'downloading'"
            )
            rows = await cursor.fetchall()
        for row in rows:
            await self.pause_download(row["id"])

    async def resume_all(self):
        async with db_session(row_factory=True) as db:
            cursor = await db.execute(
                "SELECT id FROM downloads WHERE status IN ('paused', 'error')"
            )
            rows = await cursor.fetchall()
        for row in rows:
            await self.resume_download(row["id"])

    async def remove_all(self):
        async with db_session() as db:
            rows = await (await db.execute("SELECT id FROM downloads")).fetchall()
        for row in rows:
            await self.remove_download(row[0])
        async with db_session() as db:
            await db.execute("DELETE FROM packages WHERE NOT EXISTS (SELECT 1 FROM downloads WHERE package_id=packages.id) AND NOT EXISTS (SELECT 1 FROM torrents WHERE package_id=packages.id)")
            await db.commit()

    async def clear_completed(self):
        now = datetime.now(timezone.utc).isoformat()
        async with db_session(row_factory=True) as db:
            # Move completed/failed to history before deleting
            cursor = await db.execute(
                "SELECT id FROM downloads WHERE status IN ('complete', 'failed')"
            )
            rows = await cursor.fetchall()
            for row in rows:
                await self._move_to_history(db, row["id"], now)

            await db.execute(
                "DELETE FROM downloads WHERE status IN ('complete', 'failed')"
            )
            await db.commit()

    async def reorder(self, ids: list):
        async with db_session() as db:
            for i, dl_id in enumerate(ids):
                await db.execute(
                    "UPDATE downloads SET position = ? WHERE id = ?", (i, dl_id)
                )
            await db.commit()

    async def remove_package(self, package_id: str):
        async with db_session(row_factory=True) as db:
            cursor = await db.execute(
                "SELECT id, aria2_gid, engine FROM downloads WHERE package_id = ?", (package_id,)
            )
            rows = await cursor.fetchall()
        for row in rows:
            await self.remove_download(row["id"])
        async with db_session() as db:
            await db.execute("DELETE FROM packages WHERE id = ? AND NOT EXISTS (SELECT 1 FROM downloads WHERE package_id=?)", (package_id, package_id))
            await db.commit()
