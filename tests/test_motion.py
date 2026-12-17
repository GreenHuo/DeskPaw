"""Frame and transition rules exercised without a QApplication or image assets."""

import unittest
from unittest.mock import sentinel

from deskpaw.pet.constants import MOOD_GESTURES, POSES, TIMED_TRANSITIONS
from deskpaw.pet.motion import (
    BodyMotion,
    PoseTransition,
    TransitionSpec,
    deformation,
    gesture_motion,
    loop_blend,
    skip_headroom,
    squash_scale,
    stride_motion,
    transition_spec,
)


class TransitionTests(unittest.TestCase):
    def test_same_frame_can_hold_ease_or_turn(self):
        def next_step(target):
            return transition_spec(
                "run",
                "run",
                state="fetch",
                snapshot=False,
                same_sprite=True,
                previous_motion=BodyMotion(),
                target_motion=target,
            )

        self.assertIsNone(next_step(BodyMotion(tilt=0.0009)))
        self.assertEqual(next_step(BodyMotion(tilt=2)), TransitionSpec("motion", 0.16))
        self.assertEqual(next_step(BodyMotion(x_scale=-1)), TransitionSpec("bridge", 0.16, "sit"))

    def test_interrupted_pose_and_drag_snapshots_use_different_transitions(self):
        def resume(source):
            return transition_spec(
                source,
                "sit",
                state="idle",
                snapshot=True,
                same_sprite=False,
                previous_motion=BodyMotion(),
                target_motion=BodyMotion(),
            )

        self.assertEqual(resume(None), TransitionSpec("fade", 0.12))
        self.assertEqual(resume("air"), TransitionSpec("bridge", 0.28, "side_sit"))

    def test_mirroring_preserves_width_and_clock_is_bounded(self):
        initial, target = BodyMotion(tilt=8, x_scale=-1.2), BodyMotion()
        turn = PoseTransition(sentinel.stride, 5, 1, "bridge", initial)
        self.assertEqual(turn.motion_at(4, target), initial)
        middle = turn.motion_at(5.5, target)
        self.assertAlmostEqual(middle.tilt, 4)
        self.assertAlmostEqual(abs(middle.x_scale), 1.1)
        self.assertIs(turn.motion_at(6, target), target)

    def test_lying_down_and_standing_are_reverse_blends_with_room_for_speech(self):
        sit, side, lie = sentinel.sit, sentinel.side, sentinel.lie
        down = PoseTransition(sit, 0, 1, "bridge", via=side)
        up = PoseTransition(lie, 0, 1, "bridge", via=side)
        for step in range(33):
            phase = step / 32
            forward = down.layers(lie, lie, phase)
            reverse = up.layers(sit, lie, 1 - phase)
            self.assertAlmostEqual(sum(layer.opacity for layer in forward), 1)
            for first, last in zip(forward, reversed(reverse), strict=True):
                self.assertIs(first.sprite, last.sprite)
                self.assertAlmostEqual(first.opacity, last.opacity)
                self.assertAlmostEqual(first.height_scale, last.height_scale)
                self.assertAlmostEqual(first.width_scale, last.width_scale)
        self.assertEqual(down.height_at(0.5, 100, 40), 100)
        self.assertEqual(up.height_at(0.5, 40, 100), 100)


class MotionTests(unittest.TestCase):
    def test_loop_hold_and_blend_are_relative_to_each_frame(self):
        for pose in (POSES["drag"], POSES["handshake"]):
            period = pose.loop.period
            self.assertEqual(loop_blend(period * 0.5, period), 0)
            self.assertAlmostEqual(loop_blend(period * 0.775, period), 0.5)
            self.assertAlmostEqual(loop_blend(period * 1.775, period), 0.5)
            self.assertEqual(loop_blend(period * 2, period), 0)

    def test_stride_uses_distance_for_lift_and_direction_for_lean(self):
        right = stride_motion(0.25, 50, 1, 0, running=True)
        left = stride_motion(0.25, 50, -1, 10, running=True)
        self.assertEqual(right.y_offset, -7)
        self.assertEqual(right.y_offset, left.y_offset)
        self.assertEqual(right.tilt, -left.tilt)
        self.assertEqual(right.x_scale, -left.x_scale)
        self.assertEqual(stride_motion(0.75, 50, 1, 0, running=True).y_offset, 0)
        self.assertAlmostEqual(stride_motion(0.5, 50, 1, 0, running=False).y_offset, -0.6)

    def test_mood_gestures_settle_and_double_hop_fits_below_speech(self):
        for state in MOOD_GESTURES:
            with self.subTest(state=state):
                duration, _ = TIMED_TRANSITIONS[state]
                for elapsed in (0, duration):
                    motion = gesture_motion(state, 5, elapsed, 100)
                    self.assertTrue(motion.is_close(BodyMotion()))
        for step in range(171):
            elapsed = step / 100
            motion = gesture_motion("skip", 5, elapsed, 100)
            self.assertGreaterEqual(skip_headroom(elapsed), -motion.y_offset)

    def test_bounce_lift_and_stretch_share_the_effect_timeline(self):
        (takeoff, _), (landing, _) = POSES["bounce"].events
        for elapsed in (takeoff, landing):
            self.assertEqual(gesture_motion("bounce", 0, elapsed, 100).y_offset, 0)
            self.assertEqual(deformation("bounce", elapsed), (1, 1))
        peak = (takeoff + landing) / 2
        self.assertAlmostEqual(gesture_motion("bounce", 0, peak, 50).y_offset, -21)
        self.assertEqual(deformation("bounce", peak), (0.96, 1.08))

    def test_surprise_crouches_then_lifts_and_lands_at_each_scale(self):
        duration = MOOD_GESTURES["surprised"].duration
        for scale in (30, 42, 100, 120):
            with self.subTest(scale=scale):
                crouch, jump, land = (
                    gesture_motion("surprised", 0, phase * duration, scale)
                    for phase in (0.1, 0.3, 0.49)
                )
                self.assertLess(crouch.y_scale, 1)
                self.assertGreater(jump.y_scale, 1)
                self.assertAlmostEqual(jump.y_offset, -22 * scale / 100)
                self.assertLess(land.y_scale, 1)
                self.assertEqual(land.y_offset, 0)

    def test_expressions_keep_ground_contact_and_repeat_at_the_same_phase(self):
        def at(state, phase, clock=0):
            return gesture_motion(state, clock, MOOD_GESTURES[state].duration * phase, 100)

        for state in ("shy", "proud", "worried", "cuddle", "doze"):
            with self.subTest(state=state):
                for phase in (0.3, 0.5, 0.7):
                    motion = at(state, phase)
                    self.assertEqual(motion, at(state, phase, 1234))
                    self.assertEqual(motion.y_offset, 0)
                self.assertFalse(at(state, 0.3).is_close(BodyMotion()))
        self.assertGreater(at("proud", 0.5).y_scale, 1)
        self.assertLess(at("shy", 0.5).y_scale, 1)
        self.assertLess(at("doze", 0.85).y_scale, at("doze", 0.34).y_scale)
        self.assertLess(at("cuddle", 0.31).tilt, at("cuddle", 0.76).tilt)

    def test_landing_and_state_stretch_can_overlap_without_changing_facing(self):
        pose = BodyMotion(x_scale=-1)
        crouch = pose.scaled(*deformation("bounce", 0))
        self.assertAlmostEqual(crouch.y_scale, 0.94)
        landed = crouch.scaled(*squash_scale(0, 0.14, "y"))
        self.assertAlmostEqual(landed.y_scale, 0.94 * 0.86)
        self.assertLess(landed.x_scale, -1)
        self.assertEqual(pose.scaled(*squash_scale(1, 0.14, "y")), pose)
