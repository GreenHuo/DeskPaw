"""Scene-specific lines and click classification from actual Qt mouse events."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from deskpaw.config import Settings
from deskpaw.pet import behavior
from deskpaw.pet.constants import IDLE_PLAY
from deskpaw.pet.window import PetWindow
from deskpaw.services.prompts import system_prompt


class PlayfulLinesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        pet = self.pet = PetWindow(Settings(roam=False))
        self.addCleanup(pet.close)
        self.addCleanup(pet.shutdown)
        pet.show()
        pet.tick_timer.stop()
        self.app.processEvents()
        pet.hovered = False

    def test_pat_and_poke_on_the_seated_pet_have_independent_lines(self):
        pet = self.pet
        for height, expected in [
            (0.68, behavior.HEAD_PATS[0]),
            (0.15, behavior.CLICK_REACTIONS[0]),
            (0.7, behavior.HEAD_PATS[1]),
        ]:
            pet._set_state("idle")
            self.clock.return_value += 1
            bounds = pet.pose_bounds[pet.sit_pixmap.cacheKey()]
            pos = QPoint(
                pet.width() // 2, pet.height() - pet.floor_padding - round(height * bounds.height())
            )
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=pos)
            pet._resolve_click(pet.last_click)
            self.assertEqual((pet.state, pet.bubble), expected)
        self.assertIn("公狗", system_prompt())

    def test_interrupted_on_last_frame_before_single_click_delay(self):
        pet = self.pet
        pet.play_alone("sneak_snack")
        self.clock.return_value += IDLE_PLAY["sneak_snack"].duration - 0.05
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
        self.clock.return_value += 0.1
        pet._tick()
        pet._resolve_click(pet.last_click)
        self.assertEqual(pet.state, "annoyed")
        self.assertEqual(pet.bubble, behavior.CAUGHT_LINES["sneak_snack"])

    def test_dragging_away_from_the_bin_is_an_interruption(self):
        pet = self.pet
        pet.play_alone("rummage")
        center = pet.rect().center()
        end = center - QPoint(30, 25)
        QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(pet, end)
        self.assertEqual(pet.state, "drag")
        QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=center)
        self.assertEqual((pet.state, pet.bubble), ("annoyed", behavior.CAUGHT_LINES["rummage"]))
        self.assertFalse(pet.dragging)

    def test_long_wait_invites_a_reply_once_then_yawns_on_time(self):
        pet = self.pet
        pet.next_ambient = pet.next_idle_action = float("inf")
        self.clock.return_value += 45
        pet._tick()
        self.assertIn(pet.bubble, {line.text for line in behavior.MISSED_YOU})
        self.assertTrue(pet.ambient_reply)
        self.clock.return_value += 5
        pet._tick()
        self.assertEqual((pet.state, pet.bubble), ("idle", ""))
        self.clock.return_value += 11
        pet._tick()
        self.assertEqual(pet.state, "yawn")
        self.assertIn(pet.bubble, behavior.SCENE_LINES["yawn"])
