"""Paw contacts, rebounds and the actual desktop rendering of solo play."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from deskpaw.config import Settings
from deskpaw.pet.constants import TIMED_TRANSITIONS
from deskpaw.pet.solo_ball import ball_pose, solo_ball_motion
from deskpaw.pet.window import PetWindow


class SoloBallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_throws_spin_and_bounces_settle_on_the_floor(self):
        duration, successor = TIMED_TRANSITIONS["solo_ball"]
        self.assertEqual(successor, "idle")
        for t in (0, duration):
            self.assertEqual(ball_pose(t).opacity, 0)
            self.assertEqual(solo_ball_motion(t, 100).tilt, 0)
        self.assertGreater(ball_pose(1.51).height, 200)
        self.assertNotEqual(ball_pose(1.4).angle, ball_pose(1.6).angle)
        landings = [ball_pose(t) for t in (3.28, 3.64, 3.82, 3.91)]
        for impact in landings:
            self.assertAlmostEqual(impact.height, 22 * (1 - impact.squash))
        self.assertGreater(landings[0].squash, landings[-1].squash)
        for frame in range(round(120 * duration) + 1):
            sample = ball_pose(frame / 120)
            self.assertGreaterEqual(sample.height - 22 * (1 - sample.squash), -1e-6)
            self.assertLess(abs(sample.x) + 22 * (1 + 0.6 * sample.squash), 160)
            self.assertLess(sample.height + 22, 260)

    def test_ball_meets_the_rendered_paw_and_disappears_when_interrupted(self):
        clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        pet = PetWindow(Settings(roam=False, effects=False))
        self.addCleanup(pet.close)
        self.addCleanup(pet.shutdown)
        pet.show()
        pet.tick_timer.stop()
        for scale in (30, 42, 100, 120):
            pet.settings.scale = scale
            pet._resize_pet()
            pet._set_state("solo_ball")
            floor = pet.normal_height - pet.floor_padding
            for elapsed in (0.38, 1.10, 1.92, 2.84, 3.15):
                with self.subTest(scale=scale, elapsed=elapsed):
                    clock.return_value = pet.state_since + elapsed
                    pet._tick()
                    sample = ball_pose(elapsed)
                    x = round(pet.width() / 2 + sample.x * scale / 100)
                    y = floor - sample.height * scale / 100
                    # Bottom of the ball meets the toes on the tosses. The top
                    # meets the underside of the paw on both downward taps.
                    edge = 22 * (1 - sample.squash) * scale / 100
                    touch = round(y + (edge if elapsed < 2 else -edge))
                    paw = pet._pose_snapshot(clock.return_value).toImage()
                    self.assertGreater(paw.pixelColor(x, touch).alpha(), 128)
                    image = pet.grab().toImage()
                    ratio = image.devicePixelRatio()
                    color = image.pixelColor(round(x * ratio), round(y * ratio))
                    self.assertGreater(color.blue(), color.red())
            self.assertEqual(pet.game_mode, "off")
            pet._interact("idle")
            after = pet.grab().toImage()
            self.assertLess(after.pixelColor(round(x * ratio), round(y * ratio)).alpha(), 128)
            self.assertEqual(pet.state, "idle")
