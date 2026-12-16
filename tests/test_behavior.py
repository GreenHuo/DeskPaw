"""Local behavior can be exercised without creating windows or starting any timers."""

import unittest
from unittest.mock import Mock

from deskpaw.core.bond import MOODS, Bond
from deskpaw.pet import behavior
from deskpaw.pet.constants import EVENT_EFFECTS, MOOD_GESTURES, POSES, TIMED_TRANSITIONS


class BehaviorTests(unittest.TestCase):
    def test_every_mood_has_a_reachable_gesture_and_matching_dialogue(self):
        rng = Mock()
        rng.random.return_value = 0
        rng.choice.side_effect = lambda responses: responses[0]
        for tier in MOODS:
            with self.subTest(level=tier.level):
                bond = Bond(mood=tier.minimum)
                self.assertIs(bond.current_mood, tier)
                state, text = behavior.MOOD_REACTIONS[tier.level]
                self.assertTrue(text)
                self.assertIn(state, MOOD_GESTURES)
                speech = behavior.ambient_response(bond, hunger_due=False, rng=rng)
                self.assertEqual(speech.state, state)
                self.assertTrue(speech.reply)
                self.assertEqual(TIMED_TRANSITIONS[state][1], "idle")
                self.assertIsNotNone(POSES[state].mark)

    def test_dialogue_and_invitation_boundaries(self):
        bond = Bond(mood=60, intimacy=30)
        rng = Mock()
        rng.choice.side_effect = lambda responses: responses[-1]
        rng.random.return_value = 0.69
        speech = behavior.ambient_response(bond, hunger_due=False, rng=rng)
        self.assertEqual((speech.text, speech.reply), behavior.CLOSE_DIALOGUES[-1])
        for chance, state in ((0.7, "handshake_offer"), (0.9, "play")):
            rng.random.return_value = chance
            speech = behavior.ambient_response(bond, hunger_due=False, rng=rng)
            self.assertEqual((speech.state, speech.reply), (state, ""))
        bond.satiety = 20
        self.assertEqual(behavior.ambient_response(bond, hunger_due=True, rng=rng).state, "sniff")

    def test_idle_pool_uses_current_appetite_and_skips_previous_pose(self):
        rng = Mock()
        rng.choice.side_effect = lambda options: options[-1]
        for satiety, last in ((25, "sniff"), (26, "listen"), (89, "listen"), (90, "satisfied")):
            with self.subTest(satiety=satiety):
                bond = Bond(satiety=satiety)
                self.assertEqual(behavior.idle_gesture(bond, "", rng), last)
                self.assertNotEqual(behavior.idle_gesture(bond, last, rng), last)

    def test_timed_gestures_finish_and_only_emit_known_events_in_order(self):
        for name, pose in POSES.items():
            with self.subTest(state=name):
                self.assertEqual(tuple(sorted(pose.events)), pose.events)
                for age, event in pose.events:
                    self.assertGreaterEqual(age, 0)
                    if pose.duration is not None:
                        self.assertLess(age, pose.duration)
                    self.assertIn(event, EVENT_EFFECTS)
                state = name
                visited = set()
                while state in TIMED_TRANSITIONS:
                    self.assertNotIn(state, visited)
                    visited.add(state)
                    duration, state = TIMED_TRANSITIONS[state]
                    self.assertGreater(duration, 0)
                    self.assertIn(state, POSES)
                if visited:
                    self.assertIn(state, {"sleep", "idle"})

    def test_chat_pose_preserves_rest_and_uses_specific_emotions_when_awake(self):
        for state in ("perch", "lie", "sleep"):
            self.assertEqual(behavior.chat_pose(state, "happy", "excited"), state)
        self.assertEqual(behavior.chat_pose("idle", "happy", "excited"), "skip")
        self.assertEqual(behavior.chat_pose("idle", "happy"), "happy")
        self.assertEqual(behavior.chat_pose("idle"), "look")
