import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
if "config" not in sys.modules and "database" not in sys.modules:
    TEST_ROOT = tempfile.TemporaryDirectory()
    os.environ["DM_DB"] = str(Path(TEST_ROOT.name) / "downloads.db")
    os.environ["DM_CONFIG"] = str(Path(TEST_ROOT.name) / "config.yml")

import unittest
from services.transfer_policy import reason, delay, verify_output, match_task
from services.diagnostics import _redact


class BetaThree(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual([delay(n,5) for n in range(1,7)],[5,15,30,60,300,300])
        self.assertEqual(delay(5,0),0)
        self.assertEqual(delay(5,60),3600)

    def test_cause(self):
        self.assertEqual(reason("2",""),"timeout")
        self.assertEqual(reason("9",""),"space")
        self.assertEqual(reason("","HTTP 403"),"access")
        self.assertEqual(reason("","Cookies expired"),"cookies")
        self.assertEqual(reason("","permission denied"),"permission")

    def test_privacy(self):
        for s in ["https://example.invalid/a?signature=hidden","Cookie: id=hidden","Bearer hidden","magnet:?xt=hidden","X-Plex-Token: hidden"]:
            self.assertNotIn("hidden",_redact(s))

    def test_output(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"file.bin"
            row=dict(destination=d,size=4)
            raw=dict(files=[dict(path=str(f))])
            parsed=dict(size=4,downloaded=4)
            self.assertFalse(verify_output(row,raw,parsed))
            f.write_bytes(b"1234")
            self.assertTrue(verify_output(row,raw,parsed))
            self.assertFalse(verify_output(dict(row,size=5),raw,parsed))
            self.assertFalse(verify_output(dict(row,volume_id="other"),raw,parsed))
            self.assertFalse(verify_output(row,raw,dict(parsed,downloaded=3)))
            f.rename(Path(d)/"elsewhere")
            f.symlink_to(Path(d)/"elsewhere")
            self.assertFalse(verify_output(row,raw,parsed))

    def test_matching(self):
        r=dict(destination="/tmp",url="https://example.invalid/a")
        task=dict(dir="/tmp",gid="a",files=[dict(uris=[dict(uri=r["url"])])])
        self.assertEqual(match_task(r,[task]),"a")
        self.assertIsNone(match_task(r,[task,task]))
        self.assertIsNone(match_task(r,[dict(task,dir="/other")]))


class Integration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import database
        from unittest.mock import patch
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.db=database
        self.enter_patch = patch.object(database,"DB_PATH",self.root/"queue.db")
        self.enter_patch.start()
        self.addCleanup(self.enter_patch.stop)
        await database.init_db()

    async def test_cancelled_restore(self):
        import asyncio
        from routers import portable
        from unittest.mock import AsyncMock,patch
        import aiosqlite
        cfg={"downloads":{"speed_limit":10}}
        archive=portable.Archive(version=1,downloads={"speed_limit":50},favorites=[])
        async with self.db.db_session() as db:
            await db.execute("INSERT INTO filebrowser_places(username,path,kind) VALUES('u','/tmp','favorite')")
            await db.commit()
        import copy
        with (patch.object(portable,"checkpoint"),patch.object(portable,"get_config",side_effect=lambda:copy.deepcopy(cfg)),
              patch.object(portable,"update_config",side_effect=lambda f:f(cfg)),
              patch.object(aiosqlite.Connection,"commit",AsyncMock(side_effect=asyncio.CancelledError))):
            with self.assertRaises(asyncio.CancelledError):
                await portable.restore(archive,True,{"username":"u"})
        self.assertEqual(cfg["downloads"]["speed_limit"],10)
        async with self.db.db_session() as db:
            self.assertEqual((await (await db.execute("SELECT COUNT(*) FROM filebrowser_places")).fetchone())[0],1)

    async def test_orphan_and_pause(self):
        from services import queue_manager as q
        from unittest.mock import AsyncMock,patch
        manager=q.QueueManager()
        async with self.db.db_session() as db:
            await db.execute("INSERT INTO downloads(id,url,destination,status) VALUES('a','source','/tmp','paused')")
            await db.commit()
        task=dict(dir="/tmp",gid="a",files=[dict(uris=[dict(uri="source")])])
        with patch.object(q.aria2,"_call",AsyncMock(side_effect=[[task],[]])):
            await manager._reconcile_engine()
            await manager._reconcile_engine()
        async with self.db.db_session() as db:
            self.assertEqual(await (await db.execute("SELECT status,aria2_gid FROM downloads")).fetchall(),[("paused","a")])

    async def test_expired_link_fresh_identity(self):
        from services import queue_manager as q
        from services.alldebrid import SizedLink
        from unittest.mock import AsyncMock,patch
        manager=q.QueueManager()
        dest=str(self.root)
        (self.root/"part.bin").write_bytes(b"abc")
        (self.root/"part.bin.aria2").write_bytes(b"control")
        async with self.db.db_session(row_factory=True) as db:
            await db.execute("""INSERT INTO downloads(id,url,name,status,destination,downloaded,size,resume_tag)
                VALUES('id','https://example.invalid/original','part.bin','submitting',?,3,10,?)""",(dest,'"same"'))
            await db.commit()
            row=dict(await (await db.execute("SELECT * FROM downloads")).fetchone())
        cfg={"downloads":{"allowed_paths":[dest]}}
        fresh=SizedLink("https://example.invalid/part.bin?new",10)
        with (patch.object(q,"get_config",return_value=cfg),patch.object(q.alldebrid,"process_url",AsyncMock(return_value=fresh)) as resolve,
              patch.object(q,"content_identity",AsyncMock(return_value=('"same"',10))),
              patch.object(q.aria2,"add_uri",AsyncMock(return_value="gid")) as add):
            await manager._submit_to_aria2(row,1)
            resolve.assert_awaited_once_with(row["url"])
            self.assertTrue(add.await_args.kwargs["resume"])
            self.assertEqual(add.await_args.args[0],fresh)
        self.assertEqual((self.root/"part.bin").read_bytes(),b"abc")
