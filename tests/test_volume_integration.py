import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from services.recovery import available_name, storage_issue


class VolumeIntegration(unittest.TestCase):
    def test_partial_and_final_collisions_preserve_both_files(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / "clip.mp4"
            target.write_bytes(b"finished")
            control = Path(root) / "clip (1).mp4.aria2"
            control.write_bytes(b"checkpoint")
            self.assertEqual(available_name(target), "clip (2).mp4")
            self.assertEqual(target.read_bytes(), b"finished")
            self.assertEqual(control.read_bytes(), b"checkpoint")

    def test_volume_reservations_release_and_recheck(self):
        with tempfile.TemporaryDirectory() as root:
            config = {"downloads": {"allowed_paths": [root]}}
            item = {"destination": root, "size": 1024}
            device = Path(root).stat().st_dev
            self.assertEqual(storage_issue(item, config, {device: 2**62}), "Storage full")
            self.assertIsNone(storage_issue(item, config, {}))
            item["volume_id"] = "previous-volume"
            self.assertEqual(storage_issue(item, config), "Storage changed")

    def test_missing_mount_does_not_create_destination(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / "library"
            config = {"downloads": {"allowed_paths": [root], "required_mounts": [root]}}
            self.assertEqual(storage_issue({"destination": str(target)}, config), "Storage offline")
            self.assertFalse(target.exists())
