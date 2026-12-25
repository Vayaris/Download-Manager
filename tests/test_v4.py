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
from unittest.mock import patch
from fastapi import HTTPException
from routers.portable import Archive,validate
from services.recovery import storage_issue, cleanup_partial, available_name
from services.alldebrid import SizedLink


class RecoveryTests(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(SizedLink("link","5368709120").byte_count,5368709120)
        self.assertEqual(SizedLink("link",-1).byte_count,0)

    def test_mount(self):
        with tempfile.TemporaryDirectory() as d:
            row={"destination":d}
            self.assertEqual(storage_issue(row,{"downloads":{"required_mounts":[d]}}),"Storage offline")
            self.assertIsNone(storage_issue(row,{"downloads":{}}))
            self.assertEqual(storage_issue(dict(row,size=2**62),{"downloads":{}}),"Storage full")

    def test_partial(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"file.bin"
            p.write_bytes(b"x")
            marker=Path(str(p)+".aria2")
            cfg={"downloads":{"allowed_paths":[d]}}
            row={"destination":d,"status":"paused"}
            status={"files":[{"path":str(p)}],"status":"removed","completedLength":"1","totalLength":"2"}
            self.assertFalse(cleanup_partial(row,status,cfg))
            marker.touch()
            self.assertEqual(available_name(p),"file (1).bin")
            self.assertFalse(cleanup_partial(row,dict(status,status="complete"),cfg))
            self.assertTrue(cleanup_partial(row,status,cfg))
            self.assertFalse(p.exists() or marker.exists())

    def test_preferences(self):
        validate(Archive(version=1,downloads={"speed_limit":50},favorites=[]))
        for prefs in [{"speed_limit":-1},{"allowed_paths":["/"]},{"jwt_secret":"secret"}]:
            with self.assertRaises(HTTPException):
                validate(Archive(version=1,downloads=prefs,favorites=[]))
