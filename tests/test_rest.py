"""Offline checks for break reminders, driven by a simulated monotonic clock."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from deskpaw.config import Settings
from deskpaw.pet.window import REST_LINES, PetWindow
from deskpaw.platform.surfaces import WindowSurface
from deskpaw.ui.settings import SettingsDialog


class RestSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "settings.json"
        self.enterContext(patch("deskpaw.config.settings.settings_path", return_value=self.path))

    def test_missing_or_invalid_preferences_use_hourly_default(self):
        for minutes in (None, 0, -1, 1441, True, "10", 1.5):
            with self.subTest(minutes=minutes):
                data = {"pet_name": "小八"}
                if minutes is not None:
                    data.update(rest_minutes=minutes, rest_reminders="false")
                self.path.write_text(json.dumps(data), encoding="utf-8")
                loaded = Settings.load()
                self.assertEqual(loaded.pet_name, "小八")
                self.assertIs(loaded.rest_reminders, True)
                self.assertEqual(loaded.rest_minutes, 60)

    def test_settings_preserve_interval_while_off_and_accept_both_limits(self):
        self.enterContext(patch("deskpaw.ui.settings.os", environ={}))
        self.enterContext(patch("deskpaw.ui.settings.get_api_key", return_value=""))
        self.enterContext(patch("deskpaw.ui.settings.save_api_key"))
        self.enterContext(patch.object(QMessageBox, "warning", side_effect=AssertionError))
        dialog = SettingsDialog(Settings())
        self.addCleanup(dialog.close)
        self.assertTrue(dialog.rest_reminders.isChecked())
        interval = dialog.rest_minutes
        self.assertEqual((interval.minimum(), interval.value(), interval.maximum()), (1, 60, 1440))
        interval.setValue(1440)
        dialog.rest_reminders.click()
        self.assertFalse(interval.isEnabled())
        dialog._save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        saved = Settings.load()
        self.assertEqual((saved.rest_reminders, saved.rest_minutes), (False, 1440))

        reopened = SettingsDialog(saved)
        self.addCleanup(reopened.close)
        self.assertFalse(reopened.rest_minutes.isEnabled())
        reopened.rest_reminders.click()
        self.assertTrue(reopened.rest_minutes.isEnabled())
        reopened.rest_minutes.setValue(1)
        reopened._save()
        saved = Settings.load()
        self.assertEqual((saved.rest_reminders, saved.rest_minutes), (True, 1))


class RestReminderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        self.pet = PetWindow(Settings(roam=False, ambient_chatter=False))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.tick_timer.stop()
        self.deadline = self.clock.return_value + 3600

    def tick(self, at):
        self.clock.return_value = at
        self.pet._tick()

    def test_sleeping_pet_displays_reminder_then_returns_to_sleep_caption(self):
        pet = self.pet
        self.assertEqual(pet.next_rest, self.deadline)
        pet._set_state("sleep")
        started = pet.state_since
        # Retain only the text. Keeping a QPainter in a mock outlives its paint device.
        captions = []
        with patch.object(pet, "_draw_bubble", lambda painter, text, area: captions.append(text)):
            self.tick(self.deadline - 0.01)
            pet.grab()
            self.assertEqual(captions[-1], "Zzz…")
            self.tick(self.deadline)
            pet.grab()
            self.assertEqual(captions[-1], REST_LINES[0])
            self.assertEqual(pet.next_rest, self.deadline + 3600)
            self.tick(pet.bubble_until)
            pet.grab()
            self.assertEqual(captions[-1], "Zzz…")
        self.assertEqual((pet.state, pet.state_since), ("sleep", started))

    def test_multiple_intervals_while_hidden_and_paused_produce_one_reminder(self):
        pet = self.pet
        pet.hide_pet()
        self.tick(self.deadline)
        self.assertEqual(pet.next_rest, self.deadline)
        pet.set_paused(True)
        pet.show_pet()
        resumed = self.deadline + 3 * 3600 + 7
        self.tick(resumed)
        self.assertEqual(pet.next_rest, self.deadline)
        pet.set_paused(False)
        self.tick(resumed)
        self.assertNotIn(pet.bubble, REST_LINES)
        sent = pet.bubble_until + 0.01
        self.tick(sent)
        self.assertEqual(pet.bubble, REST_LINES[0])
        self.assertEqual(pet.next_rest, sent + 3600)
        self.tick(sent + 15)
        self.assertNotIn(pet.bubble, REST_LINES)
        self.assertEqual(pet.rest_index, 1)
        self.tick(sent + 3600)
        self.assertEqual(pet.bubble, REST_LINES[1])

    def test_busy_interactions_delay_notification_until_quiet(self):
        pet = self.pet
        pet.last_interaction = self.deadline
        pet.next_idle_action = self.deadline + 60
        for attribute, busy in (
            ("press_global", QPoint(50, 60)),
            ("dragging", True),
            ("game_mode", "gomoku"),
        ):
            with self.subTest(attribute=attribute), patch.object(pet, attribute, busy):
                self.tick(self.deadline)
                self.assertEqual(pet.next_rest, self.deadline)
        pet.click_timer.start(400)
        self.tick(self.deadline)
        self.assertEqual(pet.next_rest, self.deadline)
        pet.click_timer.stop()
        pet._set_state("paw")
        self.tick(self.deadline + 1)
        self.assertEqual(pet.next_rest, self.deadline)
        pet.say("你好呀", 3)
        self.tick(self.deadline + 2)
        self.assertEqual(pet.bubble, "你好呀")
        self.tick(self.deadline + 4)
        self.assertEqual(pet.bubble, REST_LINES[0])
        self.assertEqual(pet.next_rest, self.deadline + 4 + 3600)

    def test_hunger_chatter_waits_for_active_reminder(self):
        pet = self.pet
        pet.settings.ambient_chatter = True
        pet.bond.satiety = 10
        self.tick(self.deadline)
        self.assertEqual(pet.bubble, REST_LINES[0])
        expires = pet.bubble_until
        self.tick(self.deadline + 5)
        self.assertEqual(pet.bubble, REST_LINES[0])
        self.tick(expires)
        self.assertEqual(pet.state, "sniff")

    def test_changing_reminder_settings_resets_only_its_own_schedule(self):
        pet = self.pet
        self.clock.return_value += 10
        pet._apply_settings(replace(pet.settings, scale=60))
        self.assertEqual(pet.next_rest, self.deadline)
        pet._apply_settings(replace(pet.settings, rest_minutes=1))
        self.assertEqual(pet.next_rest, self.clock.return_value + 60)
        pet._apply_settings(replace(pet.settings, rest_reminders=False))
        pet._set_state("sleep")
        self.tick(self.deadline)
        self.assertEqual(pet.rest_index, 0)
        pet._apply_settings(replace(pet.settings, rest_reminders=True))
        self.assertEqual(pet.next_rest, self.deadline + 60)
        self.tick(self.deadline + 59)
        self.assertEqual(pet.rest_index, 0)
        self.tick(self.deadline + 60)
        self.assertEqual(pet.bubble, REST_LINES[0])

    def test_perched_pet_uses_only_the_tray_without_moving(self):
        pet = self.pet
        pet.desktop_controls = Mock()
        tray = pet.desktop_controls.tray
        tray.isVisible.return_value = True
        tray.supportsMessages.return_value = True
        ledge = WindowSurface(7, 8, "Notes", "Notes", QRect(50, 220, 350, 200))
        pet.perch_on(ledge)
        position = pet.pos()
        self.tick(self.deadline)
        self.tick(self.deadline + 1)
        tray.showMessage.assert_called_once_with(
            f"{pet.settings.pet_name} · 休息提醒", REST_LINES[0]
        )
        self.assertEqual(
            (pet.state, pet.pos(), pet.perch, pet.bubble), ("perch", position, ledge, "")
        )
        self.assertEqual(pet.next_rest, self.deadline + 3600)

    def test_unavailable_tray_defers_without_retrying_every_frame(self):
        pet = self.pet
        pet.desktop_controls = Mock()
        tray = pet.desktop_controls.tray
        tray.isVisible.return_value = True
        tray.supportsMessages.return_value = False
        pet.perch_on(WindowSurface(7, 8, "Notes", "Notes", QRect(50, 220, 350, 200)))
        self.tick(self.deadline)
        self.tick(self.deadline + 0.016)
        tray.supportsMessages.assert_called_once()
        tray.showMessage.assert_not_called()
        self.assertEqual(pet.rest_index, 0)
        self.assertLess(pet.next_rest, self.deadline + 60)
        pet.return_to_desktop()
        self.tick(pet.next_rest)
        self.assertEqual(pet.bubble, REST_LINES[0])
