"""Spell input, timing and actual two-layer rendering in an offscreen window."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication, QMenu

from deskpaw.config import Settings
from deskpaw.pet.constants import SPELLS
from deskpaw.pet.motion import BodyMotion, gesture_motion
from deskpaw.pet.window import PetWindow
from deskpaw.platform.surfaces import WindowSurface
from deskpaw.services.ai import ChatResponse, parse_response
from deskpaw.ui.controls import DesktopControls


class SpellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        self.pet = PetWindow(Settings(roam=False, ambient_chatter=False))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.show()
        self.pet.tick_timer.stop()
        self.pet.hovered = False

    def advance(self, seconds):
        self.clock.return_value += seconds
        self.pet._tick()

    def test_commands_and_panel_match_the_menu_without_care_rewards(self):
        pet = self.pet
        panel = DesktopControls(pet).panel
        self.addCleanup(panel.close)
        menu = QMenu()
        pet.populate_menu(menu)
        magic = next(item.menu() for item in menu.actions() if item.text() == "魔法")
        self.assertEqual(len(magic.actions()), len(SPELLS))
        initial = (pet.bond.intimacy, pet.bond.mood, pet.bond.satiety)
        for name, action, (button, _) in zip(
            SPELLS, magic.actions(), panel.spell_buttons, strict=True
        ):
            label = SPELLS[name].label
            self.assertEqual((action.text(), button.text()), (label, label))
            self.assertFalse(action.icon().isNull())
            for start in (
                action.trigger,
                button.click,
                lambda: pet._chat_answered(parse_response("好呀！", label)),
            ):
                with self.subTest(spell=name):
                    pet.say("旧气泡")
                    start()
                    self.assertEqual(pet.state, name)
                    self.assertEqual(panel.state_label.text(), label)
                    self.assertFalse(pet.bubble)
                    self.advance(SPELLS[name].duration + 0.01)
                    self.assertEqual(pet.state, "idle")
                    self.assertEqual((pet.bond.intimacy, pet.bond.mood, pet.bond.satiety), initial)

    def test_rendered_effects_toggle_and_never_leak_into_the_next_action(self):
        pet = self.pet
        panel = DesktopControls(pet).panel
        self.addCleanup(panel.close)
        panel.show()
        for scale in (30, 42, 100, 120):
            pet._apply_settings(Settings(scale=scale, roam=False, ambient_chatter=False))
            for name, pose in SPELLS.items():
                with self.subTest(scale=scale, name=name):
                    pet.cast_spell(name)
                    self.advance(pose.duration * 0.6)
                    on = pet.grab().toImage()
                    portrait = panel.portrait.grab().toImage()
                    motion = pet._body_motion(self.clock.return_value)
                    pet.set_effects_enabled(False)
                    self.assertNotEqual(on, pet.grab().toImage())
                    self.assertNotEqual(portrait, panel.portrait.grab().toImage())
                    self.assertEqual(motion, pet._body_motion(self.clock.return_value))
                    pet.set_effects_enabled(True)
                    self.assertEqual(on, pet.grab().toImage())
                    pet._interact("look")
                    self.advance(0.35)
                    after = pet.grab().toImage()
                    pet.set_effects_enabled(False)
                    self.assertEqual(after, pet.grab().toImage())
                    pet.set_effects_enabled(True)

    def test_paused_game_and_locked_ledge_do_not_get_interrupted(self):
        pet = self.pet
        pet.set_paused(True)
        pet.cast_spell("meteor")
        self.assertEqual(pet.state, "idle")
        pet.set_paused(False)
        pet.start_snack_game()
        pet._chat_answered(ChatResponse("花开了", "bloom"))
        self.assertEqual(pet.game_mode, "snack_wait")
        pet.stop_game()
        ledge = WindowSurface(7, 8, "Notes", "Notes", QRect(40, 220, 360, 200))
        pet.perch_on(ledge)
        pet.set_locked(True)
        pet.cast_spell("levitate")
        self.assertEqual((pet.perch, pet.state), (ledge, "perch"))
        pet.set_locked(False)
        pet.cast_spell("levitate")
        self.assertIsNone(pet.perch)
        self.assertEqual(pet.state, "levitate")

    def test_switch_spell_then_interrupt_and_resume_after_hiding(self):
        pet = self.pet
        pet.cast_spell("bloom")
        self.advance(0.07)
        pet.cast_spell("levitate")
        self.advance(1.8)
        self.assertLess(pet._body_motion(self.clock.return_value).y_offset, -15)
        pet._interact("drag")
        self.advance(0.3)
        self.assertEqual(pet.state, "drag")
        pet.dragging = True
        pet.cast_spell("meteor")
        self.assertEqual(pet.state, "drag")
        pet._finish_drag(QPoint(200, 200))
        pet.hide_pet()
        pet.cast_spell("meteor")
        self.assertTrue(pet.isVisible())
        self.assertEqual(pet.state, "meteor")
        self.advance(3.7)
        self.assertEqual(pet.state, "idle")

    def test_new_chat_marks_follow_the_pose_and_clear_on_interrupt(self):
        for emotion, kind in (
            ("shy", "blush"),
            ("worried", "sweat"),
            ("proud", "crown"),
            ("sleepy", "snot"),
        ):
            with self.subTest(emotion=emotion):
                self.pet._chat_answered(ChatResponse("你好", emotion=emotion))
                self.advance(0.7)
                self.assertEqual(self.pet.emotion.kind, kind)
                self.assertTrue(self.pet._has_face_mark())
                self.assertFalse(self.pet.grab().isNull())
                self.pet._set_state("idle")
                self.assertIsNone(self.pet.emotion)


class SpellMotionTests(unittest.TestCase):
    def test_each_spell_has_distinct_motion_and_returns_to_rest(self):
        samples = set()
        for name, pose in SPELLS.items():
            for t in (0, pose.duration):
                self.assertTrue(gesture_motion(name, t, t, 100).is_close(BodyMotion()))
            halfway = pose.duration / 2
            full = gesture_motion(name, halfway, halfway, 100)
            samples.add(full)
            small = gesture_motion(name, halfway, halfway, 42)
            self.assertAlmostEqual(full.y_offset * 0.42, small.y_offset)
            if name == "levitate":
                self.assertLess(full.y_offset, -50)
        self.assertEqual(len(samples), len(SPELLS))
