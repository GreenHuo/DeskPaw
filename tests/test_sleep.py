import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QBitmap, QPixmap, QRegion
from PySide6.QtWidgets import QApplication

from deskpaw.config import Settings
from deskpaw.pet.sleep import SLEEP_CHOICES, SLEEP_POSES
from deskpaw.pet.window import PetWindow
from deskpaw.services.ai import ChatResponse


class SleepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        self.pet = PetWindow(Settings(roam=False))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.show()
        self.pet.tick_timer.stop()

    def advance(self, seconds):
        self.clock.return_value += seconds
        self.pet._tick()

    def test_auto_cycles_without_restarting_nap_or_waking_for_chat(self):
        pet = self.pet
        pet.sleep()
        self.advance(1.3)
        self.assertEqual(pet.state, "lie")
        self.advance(1.2)
        self.assertEqual((pet.state, pet.sleep_pose), ("sleep", "prone"))
        started = pet.state_since
        for pose in ("flat", "belly", "curl", "prone"):
            self.advance(pet.next_sleep_turn - self.clock.return_value + 0.01)
            self.assertEqual(pet.sleep_pose, pose)
            self.assertEqual(pet.state_label, SLEEP_CHOICES[pose])
            self.advance(0.2)
            transition, deadline = pet._pose_transition, pet.next_sleep_turn
            pet._chat_answered(ChatResponse("好梦。", "none", "happy"))
            self.assertEqual((pet.state, pet.state_since), ("sleep", started))
            self.assertIs(pet._pose_transition, transition)
            self.assertEqual(pet.next_sleep_turn, deadline)

    def test_belly_roll_starts_flat_and_can_be_interrupted_mid_turn(self):
        pet = self.pet
        pet.sleep_in("belly")
        self.advance(0.39)
        self.assertIs(pet._active_pixmap(), pet.sleep_flat_pixmap)
        self.advance(0.01)
        self.assertEqual(pet.sleep_pose, "belly")
        self.advance(pet._pose_transition.duration / 2)
        now = self.clock.return_value
        layers = pet._pose_layers(pet._active_pixmap(), now)
        self.assertEqual([layer.sprite for layer in layers], [pet.sleep_turn_pixmap])
        visible = pet._pose_snapshot(now).toImage()
        pet.offer_handshake()
        self.assertEqual(pet.state, "handshake_offer")
        self.assertEqual(pet._pose_snapshot(now).toImage(), visible)
        self.assertEqual(pet.sleep_choice, "auto")

    def test_fixed_pose_lasts_until_waking_even_with_effects_off(self):
        pet = self.pet
        pet.set_effects_enabled(False)
        pet.sleep_in("curl")
        self.advance(240)
        self.assertIs(pet._active_pixmap(), pet.sleep_curl_pixmap)
        pet.sleep_in("belly")
        self.advance(240)
        self.assertIs(pet._active_pixmap(), pet.sleep_belly_pixmap)
        self.assertIsNone(pet.emotion)
        pet.set_effects_enabled(True)
        self.assertEqual(pet.emotion.kind, "snot")
        pet.pet_once()
        self.assertEqual((pet.sleep_choice, pet.sleep_pose), ("auto", "prone"))

    def test_sleep_frames_and_turn_stay_grounded_at_each_scale(self):
        pet = self.pet
        for scale in (30, 42, 100, 120):
            pet._apply_settings(Settings(scale=scale, roam=False))
            for pose, spec in SLEEP_POSES.items():
                with self.subTest(scale=scale, pose=pose):
                    pet.sleep_in(pose)
                    if pose == "belly":
                        self.advance(pet._pose_transition.duration / 2)
                        self.assert_grounded("sleep_turn")
                    self.advance(2)
                    self.assertIs(pet._active_pixmap(), pet.sprites.frames[spec.sprite])
                    self.assert_grounded(spec.sprite)

    def assert_grounded(self, name):
        frame = self.pet.sprites.frames[name]
        self.assertFalse(frame.isNull())
        self.assertEqual(self.pet.pose_families[frame.cacheKey()], "lie")
        snapshot = self.pet._pose_snapshot(self.clock.return_value)
        # Ignore almost transparent pixels at the edges of antialiased fur.
        mask = snapshot.toImage().createAlphaMask(Qt.ImageConversionFlag.ThresholdAlphaDither)
        bounds = QRegion(QBitmap.fromImage(mask)).boundingRect()
        floor = self.pet.normal_height - self.pet.floor_padding
        self.assertAlmostEqual(bounds.bottom() + 1, floor, delta=1)

    def test_missing_optional_sleep_frame_falls_back_to_prone(self):
        self.pet.sprites.frames["sleep_curl"] = QPixmap()
        self.pet.sleep_in("curl")
        self.assertIs(self.pet._active_pixmap(), self.pet.sleep_pixmap)
