"""Offline checks for Windows update scheduling, handoff and interactive consent."""

import hashlib
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from deskpaw.config import Settings
from deskpaw.pet.window import PetWindow
from deskpaw.platform import windows_update as windows
from deskpaw.services.updates import Release, UpdateError
from deskpaw.ui.controls import DesktopControls
from deskpaw.ui.settings import SettingsDialog
from deskpaw.ui.updates import UpdateDialog

DATA = b"test installer"
RELEASE = Release("9.1.0", "<b>新的睡姿</b>", len(DATA), hashlib.sha256(DATA).hexdigest(), "")


class WindowsUpdateTests(unittest.TestCase):
    def setUp(self):
        self.cache = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Updates"
        self.enterContext(patch.object(windows, "_cache", return_value=self.cache))
        self.installer = windows.new_installer_path()

    def test_cleanup_keeps_unrelated_files(self):
        self.installer.write_bytes(DATA)
        other = self.installer.with_name("notes.txt")
        other.write_text("keep")
        another = self.cache / self.installer.name
        another.write_bytes(DATA)
        windows.clear_old_installers()
        self.assertFalse(self.installer.exists())
        self.assertTrue(other.is_file())
        self.assertTrue(another.is_file())

    def test_handoff_preserves_directory_and_mode(self):
        app = self.cache.parent / "小八 桌宠" / "DeskPaw.exe"
        for installed, mode in [(True, "installed"), (False, "portable")]:
            with patch.object(windows, "_is_installed", return_value=installed):
                cmd = windows._command(self.installer, app)
            self.assertEqual(cmd[0], str(self.installer))
            self.assertIn(f"/DIR={app.parent}", cmd)
            self.assertIn(f"/DESKPAWUPDATE={mode}", cmd)
            self.assertIn("/DESKPAWRELAUNCH=1", cmd)
            self.assertIn("/NORESTART", cmd)
        with self.assertRaises(UpdateError):
            windows._command(self.installer, app.with_name("Renamed.exe"))

    def test_reverify_immediately_before_launch_and_restore_dll_directory(self):
        self.enterContext(patch.object(windows, "packaged_windows", return_value=True))
        self.enterContext(patch.object(windows, "_is_installed", return_value=True))
        self.enterContext(
            patch.object(
                windows, "sys", executable=str(self.cache / "DeskPaw.exe"), _MEIPASS="runtime"
            )
        )
        dll = self.enterContext(patch.object(windows.ctypes, "windll", create=True))
        start = self.enterContext(patch.object(windows.subprocess, "Popen"))
        self.installer.write_bytes(b"x" * len(DATA))
        with self.assertRaises(UpdateError):
            windows.launch_update(self.installer, RELEASE)
        start.assert_not_called()
        self.installer.write_bytes(DATA)
        windows.launch_update(self.installer, RELEASE)
        start.assert_called_once()
        self.assertEqual(start.call_args.args[0][0], str(self.installer))
        self.assertEqual(start.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        dll.kernel32.SetDllDirectoryW.assert_called_with("runtime")


class UpdateDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = SimpleNamespace(
            settings=Settings(), chat=None, game_mode="off", isVisible=lambda: False
        )
        self.tray = QSystemTrayIcon()
        self.dialog = UpdateDialog(self.pet, self.tray)
        self.addCleanup(self.dialog.close)
        self.addCleanup(self.dialog.daily.stop)
        self.check = self.enterContext(
            patch("deskpaw.ui.updates.check_for_update", return_value=RELEASE)
        )
        self.download = self.enterContext(patch("deskpaw.ui.updates.download_update"))
        self.launch = self.enterContext(patch("deskpaw.ui.updates.launch_update"))
        self.path = Path("mock installer.exe")
        self.enterContext(patch("deskpaw.ui.updates.new_installer_path", return_value=self.path))

    def wait_finished(self):
        deadline = time.monotonic() + 4
        while self.dialog.poll.isActive() and time.monotonic() < deadline:
            QTest.qWait(15)
        self.assertFalse(self.dialog.poll.isActive())

    def test_manual_check_download_and_restart_are_separate(self):
        d = self.dialog
        self.pet.settings.check_updates = False
        d._automatic()
        self.check.assert_not_called()
        d.show_status()
        d.show_status()
        self.wait_finished()
        self.check.assert_called_once()
        self.download.assert_not_called()
        self.assertEqual(d.notes.toPlainText(), RELEASE.notes)
        self.assertEqual(d.action.text(), "下载更新")
        d.action.click()
        self.wait_finished()
        self.download.assert_called_once()
        self.launch.assert_not_called()
        self.assertEqual(d.action.text(), "重启并更新")
        self.pet.chat = Mock()
        d.action.click()
        self.pet.chat = None
        self.pet.game_mode = "light"
        d.action.click()
        self.launch.assert_not_called()
        self.pet.game_mode = "off"
        with patch("deskpaw.ui.updates.QApplication") as qt:
            d.action.click()
            self.launch.assert_called_once_with(self.path, RELEASE)
            qt.instance().quit.assert_called_once()

    def test_background_check_never_opens_dialog_or_installs(self):
        with patch("deskpaw.ui.updates.clear_old_installers"):
            self.dialog.start()
        self.assertEqual(self.dialog.daily.interval(), 15_000)
        self.dialog._automatic()
        self.wait_finished()
        self.assertEqual(self.dialog.daily.interval(), 86_400_000)
        self.assertFalse(self.dialog.isVisible())
        self.assertIn(RELEASE.version, self.dialog.menu_title())
        self.download.assert_not_called()
        self.launch.assert_not_called()

    def test_clicking_a_rest_notification_does_not_open_the_updater(self):
        self.tray.setProperty("notificationKind", "rest")
        self.tray.messageClicked.emit()
        self.assertFalse(self.dialog.isVisible())
        self.check.assert_not_called()
        self.dialog._finish(RELEASE)
        self.tray.setProperty("notificationKind", "update")
        self.tray.messageClicked.emit()
        self.assertTrue(self.dialog.isVisible())
        self.download.assert_not_called()

    def test_retry_and_cancellation_during_download(self):
        d = self.dialog
        self.check.side_effect = [UpdateError("离线"), RELEASE]
        d.show_status()
        self.wait_finished()
        self.assertEqual(d.info.text(), "离线")
        d.action.click()
        self.wait_finished()
        resume = threading.Event()
        self.download.side_effect = lambda *_: resume.wait(2)
        d.action.click()
        d.action.click()
        resume.set()
        self.wait_finished()
        self.assertIsNone(d.installer)
        self.assertEqual(d.action.text(), "重新下载")
        self.launch.assert_not_called()

    def test_no_new_release_is_quiet_and_check_can_be_repeated(self):
        self.check.return_value = None
        self.dialog._automatic()
        self.wait_finished()
        self.assertFalse(self.dialog.isVisible())
        self.dialog.show_status()
        self.wait_finished()
        self.assertEqual(self.check.call_count, 2)
        self.assertEqual(self.dialog.title.text(), "暂无新版本")
        self.assertFalse(self.dialog.action.isVisible())

    def test_preference_and_menu_entry_in_packaged_windows(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(directory) / "settings.json"
        self.enterContext(patch("deskpaw.config.settings.settings_path", return_value=path))
        self.enterContext(patch("deskpaw.ui.settings.packaged_windows", return_value=True))
        self.enterContext(patch("deskpaw.ui.controls.packaged_windows", return_value=True))
        self.enterContext(patch("deskpaw.ui.settings.get_api_key", return_value=""))
        settings = SettingsDialog(Settings.load())
        self.addCleanup(settings.close)
        self.assertTrue(settings.check_updates.isChecked())
        settings.check_updates.click()
        settings._save()
        self.assertFalse(Settings.load().check_updates)
        pet = PetWindow(Settings.load())
        self.addCleanup(pet.close)
        self.addCleanup(pet.shutdown)
        pet.desktop_controls = DesktopControls(pet)
        self.addCleanup(pet.desktop_controls.panel.close)
        self.addCleanup(pet.desktop_controls.updater.close)
        menu = QMenu()
        pet.populate_menu(menu)
        self.assertIn("检查更新…", [a.text() for a in menu.actions()])
