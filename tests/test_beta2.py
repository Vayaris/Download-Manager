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
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from services.interface_priority import InterfacePriority
from services.recovery import storage_issue, allocation, content_identity
from services.aria2_service import Aria2Service


class BetaTwo(unittest.IsolatedAsyncioTestCase):
    def test_reservations_alias_and_skip(self):
        with tempfile.TemporaryDirectory() as d, patch("shutil.disk_usage",return_value=SimpleNamespace(free=10*2**30)):
            other = Path(d)/"other"
            other.mkdir()
            reservations = {}
            rows = [dict(destination=str(other if i else d), size=n*2**30) for i,n in enumerate([6]+[6]*120+[2])]
            result = [storage_issue(row,{"downloads":{}},reservations) for row in rows]
            self.assertEqual(result,[None]+["Storage full"]*120+[None])
            self.assertEqual(sum(reservations.values()),8*2**30)
            rows[0]["volume_id"]="wrong"
            self.assertEqual(storage_issue(rows[0],{"downloads":{}}),"Storage changed")

    def test_unauthorized_destination(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(storage_issue({"destination":d},{"downloads":{"allowed_paths":[d+"/child"]}}),"Storage not authorized")

    def test_preallocation(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"x"
            f.write_bytes(b"x"*8192)
            Path(str(f)+".aria2").touch()
            row=dict(name="x",size=16384,downloaded=1)
            self.assertEqual(allocation(row,Path(d)),max(0,16384-f.stat().st_blocks*512))

    def test_cooldown(self):
        now=[0]
        c=InterfacePriority(lambda:now[0])
        with patch("services.interface_priority.get_config",return_value={"downloads":{"speed_limit":50,"priority_interface_enabled":True}}):
            for expected in [100,95,95,100,100,100]:
                c.begin()
                c.end(.4)
                self.assertEqual(c.factor,expected)
            now[0]=61
            for _ in range(2):
                c.begin()
                c.end(.4)
            self.assertEqual(c.factor,95)

    async def test_range_identity(self):
        with patch("httpx.AsyncClient.stream") as stream:
            for status,tag,ok in [(200,'"x"',False),(206,'W/"x"',False),(206,'"z"',False),(206,'"x"',True)]:
                stream.return_value.__aenter__.return_value=SimpleNamespace(status_code=status,headers={"etag":tag,"content-range":"bytes 0-0/123"})
                value=await content_identity("https://example.invalid/x.bin",'"x"')
                self.assertEqual(value,('"x"',123) if ok else None)

    async def test_resume_options(self):
        client=Aria2Service()
        client._call=AsyncMock()
        await client.add_uri("https://example.invalid/test","/tmp",resume=True,gid="a"*16,validator='"x"')
        opts=client._call.await_args.args[1][1]
        self.assertEqual(opts["gid"],"a"*16)
        self.assertEqual(opts["allow-overwrite"],"false")
        self.assertEqual(opts["header"],['If-Match: "x"'])
