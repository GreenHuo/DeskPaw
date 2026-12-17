"""Regression checks using the desktop renderer and the real corgi sprites."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QBitmap, QImage, QRegion
from PySide6.QtWidgets import QApplication

from deskpaw.config import Settings
from deskpaw.pet.constants import POSES
from deskpaw.pet.window import PetWindow


class PoseContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        self.pet = PetWindow(Settings(scale=120, roam=False, effects=False))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.tick_timer.stop()

    def settle(self, state):
        self.clock.return_value += 5
        self.pet._set_state(state)
        self.clock.return_value += 1
        self.pet._pose_snapshot(self.clock.return_value)

    def test_waking_passes_through_a_grounded_head_lift(self):
        pet = self.pet
        for pose in ("prone", "flat", "curl", "belly"):
            with self.subTest(pose=pose):
                self.settle("idle")
                pet.sleep_in(pose)
                self.clock.return_value += 0.41
                pet._tick()
                self.clock.return_value += 1
                self.assertEqual(pet.sleep_pose, pose)
                pet._set_state("idle")
                transition = pet._pose_transition
                expected = [pet.wake_pixmap, pet.side_sit_pixmap]
                if pose == "belly":
                    expected.insert(0, pet.sleep_turn_pixmap)
                self.assertEqual(list(transition.turn_frames), expected)
                progress = (1 + expected.index(pet.wake_pixmap)) / (len(expected) + 1)
                now = self.clock.return_value = transition.started + transition.duration * progress
                layers = pet._pose_layers(pet._active_pixmap(now), now)
                self.assertEqual([layer.sprite for layer in layers], [pet.wake_pixmap])
                image = pet._pose_snapshot(now).toImage()
                mask = image.createAlphaMask(Qt.ImageConversionFlag.ThresholdAlphaDither)
                bounds = QRegion(QBitmap.fromImage(mask)).boundingRect()
                self.assertAlmostEqual(
                    bounds.bottom() + 1, pet.normal_height - pet.floor_padding, delta=1
                )
                self.assertLess(pet._bubble_rect(now).bottom() + 10, bounds.top())
                pet.offer_handshake()
                self.assertEqual(pet._pose_snapshot(now).toImage(), image)

    def test_loop_starts_on_first_sprite_and_keeps_the_caption_still(self):
        pet = self.pet
        for name in ("chew_cable", "chew_slipper", "rummage", "sneak_snack", "handshake"):
            with self.subTest(name=name):
                self.settle("idle")
                pet._set_state(name)
                pose = POSES[name]
                end = pet.state_since + pet._pose_transition.duration
                for stamp in (end - 0.0001, end + 0.0001):
                    layers = pet._pose_layers(pet._active_pixmap(stamp), stamp)
                    self.assertIs(layers[0].sprite, pet.sprites.frames[pose.sprite])
                    self.assertGreater(layers[0].opacity, 0.999)
                change = pet.state_since + pet._loop_delay + pose.loop.period
                self.assertIs(
                    pet._active_pixmap(change + 0.001), pet.sprites.frames[pose.loop.alternate]
                )
                self.assertEqual(pet._bubble_rect(change - 0.001), pet._bubble_rect(change + 0.001))

    def test_rightward_walk_pivots_before_left_facing_actions(self):
        pet = self.pet
        for state in ("eat", "lie", "chew_cable"):
            with self.subTest(state=state):
                self.settle("idle")
                pet.roam_until = self.clock.return_value + 1
                pet.direction = 1
                pet.walk_distance = 19
                now = self.clock.return_value
                stride = pet._pose_snapshot(now).toImage()
                pet._set_state(state)
                self.assertIs(pet._pose_transition.via, pet.sit_pixmap)
                self.assertEqual(pet._pose_snapshot(now).toImage(), stride)

    def test_interruption_retains_both_picture_and_caption_position(self):
        pet = self.pet
        for state in ("chew_cable", "rummage"):
            for elapsed in (0.2, 0.6):
                with self.subTest(state=state, elapsed=elapsed):
                    self.settle("idle")
                    pet.play_alone(state)
                    self.clock.return_value += elapsed
                    now = self.clock.return_value
                    before = pet._pose_snapshot(now).toImage()
                    speech = pet._bubble_rect(now)
                    pet.pet_once()
                    self.assertEqual(pet.state, "annoyed")
                    self.assertEqual(pet._bubble_rect(now), speech)
                    self.assertEqual(pet._pose_snapshot(now).toImage(), before)
                    for step in range(19):
                        stamp = now + step / 60
                        image = (
                            pet._pose_snapshot(stamp)
                            .toImage()
                            .convertToFormat(QImage.Format.Format_RGBA8888)
                        )
                        alpha = bytes(image.constBits())[3::4]
                        width = image.width()
                        self.assertLess(max(alpha[::width] + alpha[width - 1 :: width]), 32)
