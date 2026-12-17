"""Spontaneous play, manual previews and interruptions."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMenu

from deskpaw.config import Settings
from deskpaw.pet.constants import IDLE_PLAY
from deskpaw.pet.window import PetWindow

MISCHIEF = {"chew_slipper", "chew_cable", "rummage", "sneak_snack"}


class IdlePlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        self.pet = PetWindow(Settings(roam=True, ambient_chatter=False, idle_seconds=60))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.tick_timer.stop()
        self.pet.next_roam = float("inf")
        self.pet.last_interaction = 95.0

    def draw(self, preferred):
        """Exercise the actual random pool, choosing only actions offered by the pet."""
        self.pet.next_idle_action = 0
        candidates = set()

        def choose(options):
            candidates.update(options)
            return preferred if preferred in options else options[0]

        with patch("random.choice", side_effect=choose):
            self.pet._tick()
        return candidates.intersection(IDLE_PLAY)

    def test_silent_automatic_play_finishes_calmly_and_keeps_sleep_deadline(self):
        pet = self.pet
        self.assertEqual(set(IDLE_PLAY), MISCHIEF | {"solo_ball", "zoomies"})
        previous = ""
        for name, pose in IDLE_PLAY.items():
            with self.subTest(action=name):
                offered = self.draw(name)
                self.assertNotIn(previous, offered)
                self.assertEqual(pet.state, name)
                self.assertFalse(pet.bubble)
                self.clock.return_value += pose.duration + 0.01
                pet._tick()
                self.assertEqual(pet.state, "idle")
                self.assertEqual(pet.last_interaction, 95.0)
                previous = name
        self.clock.return_value = 95 + pet.settings.idle_seconds - 3.5
        offered = self.draw("solo_ball")
        self.assertIn("chew_cable", offered)
        self.assertNotIn("solo_ball", offered)
        self.clock.return_value += 3.51
        pet._tick()
        self.assertEqual(pet.state, "yawn")

    def test_full_locked_roaming_and_paused_constraints(self):
        pet = self.pet
        for full, locked, roam, blocked in (
            (True, False, True, "sneak_snack"),
            (False, True, True, "zoomies"),
            (False, False, False, "zoomies"),
        ):
            with self.subTest(full=full, locked=locked, roam=roam):
                pet.bond.satiety = 100 if full else 60
                pet.desktop.locked = locked
                pet.settings.roam = roam
                self.assertEqual(self.draw(blocked), set(IDLE_PLAY) - {blocked})
                pet._set_state("idle")
        pet.desktop.paused = True
        self.assertFalse(self.draw("chew_slipper"))
        self.assertEqual(pet.state, "idle")

    def test_context_menu_previews_and_only_caught_mischief_makes_pet_angry(self):
        menu = QMenu()
        self.pet.populate_menu(menu)
        group = next(a.menu() for a in menu.actions() if a.text() == "互动")
        play = next(a.menu() for a in group.actions() if a.text() == "自己玩")
        actions = {a.text(): a for a in play.actions()}
        for name, pose in IDLE_PLAY.items():
            with self.subTest(action=name):
                actions[pose.label].trigger()
                self.assertEqual(self.pet.state, name)
                self.pet.pet_once()
                self.assertEqual(self.pet.state == "annoyed", name in MISCHIEF)
