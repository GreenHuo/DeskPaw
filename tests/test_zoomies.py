import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication

from deskpaw.config import Settings
from deskpaw.pet.constants import TIMED_TRANSITIONS
from deskpaw.pet.window import PetWindow
from deskpaw.pet.zoomies import ZoomLoop


class ZoomLoopTests(unittest.TestCase):
    def test_edge_starts_stay_on_the_same_monitor_and_close_two_laps(self):
        for area in (QRect(-1320, -300, 990, 750), QRect(20, 40, 48, 31), QRect(0, 0, 1, 1)):
            for start in (area.topLeft(), area.bottomRight(), area.center()):
                for scale in (30, 42, 120):
                    with self.subTest(area=area, start=start, scale=scale):
                        loop = ZoomLoop.fit(start, area, scale)
                        samples = [loop.sample(step / 300) for step in range(301)]
                        self.assertEqual(samples[0][0], start)
                        self.assertEqual(samples[-1][0], start)
                        self.assertTrue(all(area.contains(p) for p, _, _ in samples))
                        self.assertTrue(all(0.84 <= size <= 1 for _, _, size in samples))
                        if area.width() > 1:
                            turns = sum(a[1] != b[1] for a, b in zip(samples, samples[1:]))
                            self.assertEqual(turns, 4)
                            self.assertGreater(len({p.x() for p, _, _ in samples}), 20)
                            self.assertGreater(len({p.y() for p, _, _ in samples}), 20)


class ZoomiesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch("time.monotonic", return_value=100.0))
        pet = self.pet = PetWindow(Settings(roam=True, scale=42))
        self.addCleanup(pet.close)
        self.addCleanup(pet.shutdown)
        pet.show()
        pet.tick_timer.stop()
        self.app.processEvents()
        pet.move(pet.pos() - QPoint(0, 80))
        pet._rest_y = pet.y()
        self.home = pet.pos()
        pet._set_state("zoomies")

    def tick(self, progress):
        self.clock.return_value = 100 + progress * TIMED_TRANSITIONS["zoomies"][0]
        self.pet._tick()

    def test_window_and_shadow_run_together_then_return_to_the_saved_height(self):
        pet = self.pet
        for step in range(1, 100):
            self.tick(step / 100)
            self.assertEqual(pet._floor_y(), pet.y())
            self.assertTrue(pet._screen().availableGeometry().contains(pet.geometry()))
            self.assertEqual(pet.pose_families[pet._active_pixmap().cacheKey()], "run")
            self.assertFalse(pet._pose_snapshot(self.clock.return_value).isNull())
        self.assertGreater(pet.walk_distance, 100)
        self.tick(1.01)
        self.assertEqual(pet.state, "idle")
        self.assertEqual(pet.pos(), self.home)
        self.assertEqual(pet._rest_y, self.home.y())

    def test_position_save_uses_home_and_an_interaction_stops_at_the_current_spot(self):
        pet = self.pet
        self.tick(0.27)
        current = pet.pos()
        self.assertNotEqual(current, self.home)
        pet._save_position()
        self.assertEqual(pet.desktop.restore([pet._screen()], pet.size()), self.home)
        pet.sleep_in("curl")
        self.tick(0.52)
        self.assertEqual(pet.pos(), current)
        self.assertEqual(pet._floor_y(), current.y())
        self.assertEqual(pet.state, "sleep")
