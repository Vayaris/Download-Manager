import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
if "config" not in sys.modules:
    ROOT = tempfile.TemporaryDirectory()
    os.environ["DM_DB"] = str(Path(ROOT.name) / "test.db")
    os.environ["DM_CONFIG"] = str(Path(ROOT.name) / "test.yml")

import config
import database
from services.aria2_service import Aria2RpcError, Aria2Service
from services.alldebrid import AllDebridService, AllDebridError
from services.diagnostics import public_error
from services.queue_manager import QueueManager, aria2


class Controls(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for obj, name, value in [(database, "DB_PATH", root/"db"), (config, "CONFIG_PATH", root/"cfg"),
                                 (config, "_CONFIG_CACHE", None), (config, "_CONFIG_MTIME_NS", None)]:
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        await database.init_db()
        cfg = config.get_config()
        cfg["downloads"]["allowed_paths"] = [str(root)]
        config.save_config(cfg)
        self.q = QueueManager()
        self.file = root/"sample"
        self.control = root/"sample.aria2"
        self.file.write_bytes(b"partial")
        self.control.write_bytes(b"resume")
        self.status = dict(status="paused", files=[{"path":str(self.file)}],
                           totalLength="100", completedLength="7")
        async with database.db_session() as db:
            await db.execute("INSERT INTO downloads(id,url,aria2_gid,destination,name,status) "
                             "VALUES('demo','http://example.test','123',?,'sample','downloading')", (str(root),))
            await db.commit()

    async def state(self):
        async with database.db_session() as db:
            return await (await db.execute("SELECT status FROM downloads WHERE id='demo'")).fetchone()

    async def test_pause_must_be_confirmed(self):
        with patch.object(aria2,"tell_status",return_value={"status":"active"}), patch.object(
                aria2,"pause",side_effect=TimeoutError):
            with self.assertRaises(HTTPException):
                await self.q.pause_download("demo")
        self.assertEqual((await self.state())[0], "downloading")

    async def test_pause_resume(self):
        with patch.object(aria2,"tell_status",return_value=self.status):
            await self.q.pause_download("demo")
        self.assertEqual((await self.state())[0], "paused")
        with patch.object(aria2,"resume",return_value="123"):
            await self.q.resume_download("demo")
        self.assertEqual((await self.state())[0], "downloading")

    async def test_acknowledged_removal_then_missing(self):
        missing = Aria2RpcError("gone", category="missing_gid")
        with patch.object(aria2,"tell_status",side_effect=[self.status,missing]), patch.object(
                aria2,"_call",return_value="123") as rpc, patch.object(aria2,"remove_result"):
            await asyncio.gather(self.q.remove_download("demo"),self.q.remove_download("demo"))
            rpc.assert_awaited_once()
        self.assertFalse(self.file.exists() or self.control.exists())
        self.assertIsNone(await self.state())

    async def test_stale_id_preserves_files(self):
        with patch.object(aria2,"tell_status",side_effect=Aria2RpcError("gone", category="missing_gid")):
            self.assertTrue(await self.q.remove_download("demo"))
        self.assertTrue(self.file.exists() and self.control.exists())

    async def test_completion_wins(self):
        with patch.object(aria2,"tell_status",side_effect=[self.status,{"status":"complete"}]), patch.object(
                aria2,"_call",return_value="123"), patch.object(aria2,"remove_result"):
            await self.q.remove_download("demo")
        self.assertTrue(self.file.exists())

    async def test_replaced_file_survives(self):
        async def change(*args):
            self.file.rename(self.file.with_suffix(".old"))
            self.file.write_bytes(b"keep")
            return "123"
        with patch.object(aria2,"tell_status",side_effect=[self.status,dict(self.status,status="removed")]), patch.object(
                aria2,"_call",side_effect=change), patch.object(aria2,"remove_result"):
            self.assertTrue(await self.q.remove_download("demo"))
        self.assertEqual(self.file.read_bytes(),b"keep")

    async def test_unconfirmed_stop_retains_job(self):
        with patch.object(aria2,"tell_status",return_value=self.status), patch.object(
                aria2,"_call",side_effect=TimeoutError):
            with self.assertRaises(HTTPException):
                await self.q.remove_download("demo")
        self.assertTrue(self.file.exists())
        self.assertIsNotNone(await self.state())

    async def test_rpc_http_error_preserves_category(self):
        service = Aria2Service()
        response = httpx.Response(400,request=httpx.Request("POST","http://localhost"),json={"id":"1","error":{"code":1,"message":"GID not found"}})
        with patch.object(service,"_get_client",return_value=AsyncMock(post=AsyncMock(return_value=response))):
            with self.assertRaises(Aria2RpcError) as caught:
                await service.tell_status("123")
        self.assertEqual(caught.exception.category,"missing_gid")

    async def test_provider_host(self):
        provider = AllDebridService()
        with patch("services.alldebrid.get_config",return_value={"alldebrid":{"api_key":"test","enabled":True}}), patch.object(
                provider,"is_stream_url",return_value=False), patch.object(
                provider,"unrestrict",side_effect=AllDebridError("LINK_NOT_SUPPORTED","unsupported")):
            with self.assertRaises(AllDebridError):
                await provider.process_url("https://www.alldebrid.com/example")
            url = "https://example.test/alldebrid.com/sample"
            self.assertEqual(await provider.process_url(url),url)

    async def test_rpc_secret_persistence(self):
        first = config.get_config()["aria2"]["rpc_secret"]
        self.assertEqual(len(first),64)
        config._CONFIG_CACHE = None
        self.assertEqual(config.get_config()["aria2"]["rpc_secret"],first)

    async def test_public_error_reference(self):
        with patch("services.diagnostics.record_event_nowait") as event:
            detail = public_error("media")
            self.assertRegex(detail,r"^DM_SERVICE:media:[a-f0-9]{8}$")
            self.assertEqual(event.call_args.args[-1],detail.split(":")[-1])
