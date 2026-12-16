"""Fetch physics on an offset display, independent of Qt and the event loop."""

import unittest
from unittest.mock import patch

from deskpaw.pet.fetch import FetchArea, Flight, can_catch, running_step


class FetchPhysicsTests(unittest.TestCase):
    def setUp(self):
        self.area = FetchArea(-1000, 20, -1, 719, 32, 32)

    def test_drag_launch_clamps_position_and_keeps_zero_velocity(self):
        self.assertEqual(self.area.launch(-1100, 900, -600, 0), Flight(-1000, 688, -600, 0))
        frisbee = self.area._replace(toy_width=52)
        self.assertEqual(frisbee.launch(10, 0, 0, -300), Flight(-52, 20, 0, -300))

    def test_auto_throw_away_from_nearby_edge_and_randomly_in_center(self):
        with (
            patch("deskpaw.pet.fetch.random.choice", return_value=-1) as choose,
            patch("deskpaw.pet.fetch.random.uniform", side_effect=[400, 800] * 3),
        ):
            self.assertEqual(self.area.launch(-950, 200), Flight(-950, 200, 400, -800))
            self.assertEqual(self.area.launch(-100, 200), Flight(-100, 200, -400, -800))
            choose.assert_not_called()
            self.assertEqual(self.area.launch(-500, 200), Flight(-500, 200, -400, -800))
            choose.assert_called_once_with((-1, 1))

    def test_gravity_changes_velocity_before_position(self):
        flight = Flight(-500, 300, 200, -100)
        self.assertEqual(self.area.advance(flight, 0.1, frisbee=False), Flight(-480, 297, 200, -30))
        self.assertEqual(
            self.area.advance(flight, 0.1, frisbee=True), Flight(-480, 293.6, 200, -64)
        )

    def test_wall_and_ceiling_rebound_only_after_crossing_an_edge(self):
        corner = self.area.advance(Flight(-999, 21, -100, -170), 0.1, frisbee=False)
        self.assertEqual(corner, Flight(-1000, 20, 65, 50))
        edge = self.area.advance(Flight(-42, 150, 100, -70), 0.1, frisbee=False)
        self.assertEqual(edge, Flight(-32, 150, 100, 0))
        rebound = self.area.advance(edge, 0.1, frisbee=False)
        self.assertEqual(rebound, Flight(-32, 157, -65, 70))

    def test_floor_is_resolved_after_flight_and_only_slow_impacts_stop(self):
        flight = self.area.advance(Flight(-510, 680, 100, 130), 0.1, frisbee=False)
        self.assertEqual(flight, Flight(-500, 700, 100, 200))
        rebound, stopped = flight.land(self.area.floor)
        self.assertFalse(stopped)
        self.assertEqual(rebound, Flight(-500, 688, 72, -64))
        slow = Flight(-500, 688, 100, 110)
        self.assertEqual(slow.land(self.area.floor), (Flight(-500, 688, 0, 0), True))
        self.assertEqual(slow.land(689), (slow, False))

    def test_catch_delay_and_head_distance_are_strict_and_scale_with_height(self):
        self.assertFalse(can_catch(0.2, 0, 0, 60))
        self.assertFalse(can_catch(0.3, -24, 0, 60))
        self.assertFalse(can_catch(0.3, 0, 36, 60))
        self.assertTrue(can_catch(0.3, -23, -35, 60))
        self.assertTrue(can_catch(0.3, 0, 53, 120))
        self.assertFalse(can_catch(0.3, 0, -54, 120))

    def test_running_step_preserves_speed_floor_and_stops_without_overshoot(self):
        self.assertIsNone(running_step((10, 10), (13, 14), 42, 0.1))
        self.assertEqual(running_step((10, 10), (110, 10), 42, 0.1), (32, 10))
        self.assertEqual(running_step((10, 10), (10, -90), 100, 0.1), (10, -18))
        self.assertEqual(running_step((10, 10), (16, 18), 100, 0.1), (16, 18))
