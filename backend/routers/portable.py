"""Versioned, secret-free exports. Never import credentials or expand allowed roots."""
import asyncio
import sqlite3
import tempfile
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from auth import get_current_user
from config import CONFIG_PATH, get_config, update_config
from database import DB_PATH, db_session
from utils import validate_destination

router = APIRouter()
lock = asyncio.Lock()
LIMITS = {"simultaneous": (1,20), "download_segments": (1,16), "speed_limit": (0,1000000),
          "max_retries": (0,20), "retry_delay_seconds": (0,3600), "stalled_timeout_hours": (0,168)}
FLAGS = {"priority_interface_enabled", "skip_nfo_files"}


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(max_length=1024)
    size: int = Field(ge=0, le=2**63-1)
    status: str = Field(pattern="^(complete|failed)$")
    completed_at: str = Field(max_length=64)


class Archive(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int
    downloads: dict
    favorites: list[str] = Field(max_length=500)
    history: list[Entry] = Field(default_factory=list, max_length=20000)


def validate(a):
    if a.version != 1 or not a.downloads:
        raise HTTPException(422,"Unsupported backup")
    for key,value in a.downloads.items():
        if key in LIMITS and type(value) is int and LIMITS[key][0] <= value <= LIMITS[key][1]:
            continue
        if key in FLAGS and type(value) is bool:
            continue
        if key == "default_destination" and isinstance(value,str) and Path(value).is_absolute():
            validate_destination(value)
            continue
        raise HTTPException(422,"Invalid preference")
    for path in a.favorites:
        if not Path(path).is_absolute() or len(path)>4096:
            raise HTTPException(422,"Invalid favorite")
        validate_destination(path)


def checkpoint():
    folder = Path(tempfile.mkdtemp(prefix="before-restore-", dir=DB_PATH.parent))
    with sqlite3.connect(DB_PATH) as source, sqlite3.connect(folder/"downloads.db") as target:
        source.backup(target)
        if target.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise HTTPException(500,"Could not verify backup")
    (folder/"config.yml").write_bytes(CONFIG_PATH.read_bytes())


@router.get("/backup")
async def export(history: bool=False, user=Depends(get_current_user)):
    cfg=get_config()["downloads"]
    async with db_session(row_factory=True) as db:
        fav=await (await db.execute("SELECT path FROM filebrowser_places WHERE username=? AND kind='favorite' ORDER BY position",(user["username"],))).fetchall()
        rows=[]
        if history:
            rows=await (await db.execute("SELECT name,size,status,completed_at FROM history WHERE status IN ('complete','failed') ORDER BY completed_at DESC LIMIT 20001")).fetchall()
            if len(rows)>20000:
                raise HTTPException(413,"Export without history")
    return {"version":1,"downloads":{k:cfg[k] for k in set(LIMITS)|FLAGS|{"default_destination"} if k in cfg},
            "favorites":[f["path"] for f in fav],
            "history":[{"name":Path(r["name"] or "").name.split("?")[0],"size":r["size"] or 0,
                        "status":r["status"],"completed_at":r["completed_at"] or ""} for r in rows]}


@router.post("/restore")
async def restore(body: Archive, confirm: bool=False,user=Depends(get_current_user)):
    import hashlib
    await asyncio.to_thread(validate,body)
    if not confirm:
        return {"favorites":len(body.favorites),"history":len(body.history),"settings":len(body.downloads)}
    async with lock:
        await asyncio.to_thread(checkpoint)
        async with db_session() as db:
            await db.execute("DELETE FROM filebrowser_places WHERE username=? AND kind='favorite'",(user["username"],))
            await db.executemany("INSERT INTO filebrowser_places(username,path,kind,position) VALUES(?,?,'favorite',?)",
                                 [(user["username"],v,i) for i,v in enumerate(dict.fromkeys(body.favorites))])
            for entry in body.history:
                key=hashlib.sha256(entry.model_dump_json().encode()).hexdigest()[:32]
                await db.execute("""INSERT OR IGNORE INTO history(id,name,size,status,created_at,completed_at,url,destination)
                  SELECT ?,?,?,?,?,?,'','' WHERE NOT EXISTS(SELECT 1 FROM history WHERE name=? AND completed_at=? AND size=?)""",
                  (key,entry.name,entry.size,entry.status,entry.completed_at,entry.completed_at,entry.name,entry.completed_at,entry.size))
            old=get_config()["downloads"]
            update_config(lambda c:c["downloads"].update(body.downloads))
            try:
                await db.commit()
            except (Exception, asyncio.CancelledError):
                update_config(lambda c:c["downloads"].update(old))
                raise
    return {"restored":True}
