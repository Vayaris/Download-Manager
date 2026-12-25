from database import db_session


async def load_queue_revision() -> int:
    async with db_session() as db:
        row = await (await db.execute(
            "SELECT revision FROM queue_revision WHERE id = 1"
        )).fetchone()
        return int(row[0]) if row else 0


async def load_queue_snapshot() -> dict:
    """Read the complete queue view without holding the connection afterwards."""
    async with db_session(row_factory=True) as db:
        await db.execute("BEGIN")
        revision_row = await (await db.execute(
            "SELECT revision FROM queue_revision WHERE id = 1"
        )).fetchone()
        cursor = await db.execute(
            "SELECT id,url,name,status,progress,speed,size,downloaded,destination,"
            "created_at,updated_at,error_msg,position,aria2_gid,retry_count,max_retries,"
            "package_id,last_progress_at,source_key,target_path,overwrite_confirmed,"
            "engine,source_id,output_profile,source_metadata FROM downloads "
            "ORDER BY position, created_at"
        )
        columns = tuple(field[0] for field in cursor.description)
        active, finished = [], []
        for record in await cursor.fetchall():
            target = finished if record[3] in ("complete","failed") else active
            target.append(dict(zip(columns,record)))
        finished.sort(key=lambda r:r["updated_at"] or "",reverse=True)
        packages = [dict(row) for row in await (
            await db.execute("SELECT * FROM packages ORDER BY created_at DESC")
        ).fetchall()]
        torrents = [dict(row) for row in await (
            await db.execute("SELECT * FROM torrents ORDER BY created_at DESC")
        ).fetchall()]

    downloads = active + finished
    by_package: dict[str, list[dict]] = {}
    from services.transfer_policy import delay
    from config import get_config
    retry_base = int(get_config()["downloads"].get("retry_delay_seconds",5))
    for download in downloads:
        if download["status"]=="error":
            download["retry_after"] = delay(download["retry_count"] or 1,retry_base)
        package_id = download.get("package_id")
        if package_id:
            by_package.setdefault(package_id, []).append(download)

    def stats(rows):
        remaining = unknown = speed = 0
        for row in rows:
            status = row["status"]
            if status not in ("pending","submitting","downloading","debrid"):
                continue
            if status == "downloading":
                speed += row["speed"] or 0
            if row["size"]:
                remaining += max(0,row["size"]-(row["downloaded"] or 0))
            else:
                unknown += 1
        return {"known_remaining":remaining,"unknown_files":unknown,"speed":speed}

    for package in packages:
        members = by_package.get(package["id"], [])
        package["downloads"] = members
        package["queue_stats"] = stats(members)
        package["total_files"] = len(members)
        package["completed_files"] = sum(
            item["status"] == "complete" for item in members
        )
        package["active_files"] = sum(
            item["status"] == "downloading" for item in members
        )
        package["total_size"] = sum(item.get("size") or 0 for item in members)
        package["total_downloaded"] = sum(
            item.get("downloaded") or 0 for item in members
        )
        package["progress"] = (
            round(package["total_downloaded"] / package["total_size"] * 100, 1)
            if package["total_size"] > 0 else 0
        )

    return {
        "db_revision": int(revision_row[0]) if revision_row else 0,
        "downloads": downloads,
        "queue_stats": stats(active),
        "packages": packages,
        "torrents": torrents,
    }
