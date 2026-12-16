"""Verify duplicate launches and recovery after a process crashes."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deskpaw.__main__ import main
from deskpaw.platform.instance import acquire_instance_lock


class InstanceTests(unittest.TestCase):
    def test_repeat_launch_exits_without_loading_widgets(self):
        script = """
import runpy, sys
sys.modules["PySide6.QtWidgets"] = None
runpy.run_module("deskpaw", run_name="__main__")
"""
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            if sys.platform != "win32":
                base /= ".config"
            path = base / "DeskPaw" / "desktop.lock"
            owner = acquire_instance_lock(path)
            self.assertIsNotNone(owner)
            try:
                result = subprocess.run(
                    [sys.executable, "-c", script],
                    env=dict(
                        os.environ, HOME=directory, APPDATA=directory, QT_QPA_PLATFORM="offscreen"
                    ),
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIsNone(acquire_instance_lock(path))
            finally:
                owner.unlock()

    def test_startup_error_releases_lock_for_next_launch(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch(
                "deskpaw.config.paths.settings_path", return_value=Path(directory) / "settings.json"
            ),
            patch("deskpaw.__main__._run_desktop", side_effect=[RuntimeError("startup"), 0]),
        ):
            with self.assertRaisesRegex(RuntimeError, "startup"):
                main()
            self.assertFalse((Path(directory) / "desktop.lock").exists())
            self.assertEqual(main(), 0)

    def test_duplicate_is_rejected_until_owner_releases_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config" / "desktop.lock"
            owner = acquire_instance_lock(path)
            self.assertIsNotNone(owner)
            try:
                self.assertEqual(owner.staleLockTime(), 0)
                self.assertIsNone(acquire_instance_lock(path))
            finally:
                owner.unlock()
            next_owner = acquire_instance_lock(path)
            self.assertIsNotNone(next_owner)
            next_owner.unlock()

    def test_other_process_is_rejected_and_crashed_owner_is_recovered(self):
        script = """
import os
import sys
from pathlib import Path
from deskpaw.platform.instance import acquire_instance_lock
lock = acquire_instance_lock(Path(sys.argv[1]))
print('locked' if lock is not None else 'duplicate', flush=True)
sys.stdin.readline()
os._exit(0)
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "desktop.lock"
            with subprocess.Popen(
                [sys.executable, "-c", script, str(path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            ) as process:
                try:
                    self.assertEqual(process.stdout.readline().strip(), "locked")
                    self.assertIsNone(acquire_instance_lock(path))
                finally:
                    process.communicate("exit\n", timeout=10)
            owner = acquire_instance_lock(path)
            self.assertIsNotNone(owner)
            owner.unlock()
