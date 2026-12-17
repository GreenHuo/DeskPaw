"""Local turns vary with the bond and have a matching, temporary expression."""

import unittest
from unittest.mock import Mock

from deskpaw.core.bond import MOODS, Bond
from deskpaw.core.emotions import EMOTION_NAMES
from deskpaw.pet import behavior
from deskpaw.pet.constants import POSES


class LocalDialogueTests(unittest.TestCase):
    def test_dialogue_and_invitation_openings_do_not_repeat_even_with_the_same_roll(self):
        for mood in MOODS:
            for roll, hunger_due in ((0, False), (0.95, False), (0.99, False), (0, True)):
                with self.subTest(level=mood.level, roll=roll, hunger=hunger_due):
                    rng = Mock()
                    rng.random.return_value = roll
                    rng.choice.side_effect = lambda options: options[0]
                    bond = Bond(mood=mood.minimum, satiety=20 if hunger_due else 65)
                    opening = behavior.ambient_response(bond, hunger_due=hunger_due, rng=rng)
                    follow = behavior.ambient_response(
                        bond, hunger_due=hunger_due, previous=opening.text, rng=rng
                    )
                    self.assertNotEqual(opening.text, follow.text)
                    if hunger_due:
                        self.assertEqual((opening.state, follow.state), ("sniff", "sniff"))
                        rng.random.assert_not_called()

    def test_meal_and_friendship_unlock_independent_conversations(self):
        def choices(bond):
            rng = Mock()
            rng.random.return_value = 0
            rng.choice.side_effect = lambda options: options[0]
            behavior.ambient_response(bond, hunger_due=False, rng=rng)
            return set(rng.choice.call_args.args[0])

        for mood in MOODS:
            with self.subTest(level=mood.level):
                regular = choices(Bond(mood=mood.minimum))
                full = choices(Bond(mood=mood.minimum, satiety=90))
                close = choices(Bond(mood=mood.minimum, intimacy=30))
                both = choices(Bond(mood=mood.minimum, satiety=90, intimacy=30))
                self.assertLess(regular, full)
                self.assertLess(regular, close)
                self.assertEqual(full & close, regular)
                self.assertEqual(full | close, both)
                self.assertTrue(all(line.state == "cuddle" for line in close - regular))
                for line in both:
                    self.assertTrue(line.text and line.reply)
                    self.assertEqual(POSES[line.state].after, "idle")
                    self.assertIsNotNone(POSES[line.state].duration)

    def test_temporary_emotions_are_available_locally_and_from_chat(self):
        emotions = set(EMOTION_NAMES) - {"neutral"}
        self.assertEqual(set(behavior.CHAT_GESTURES), emotions)
        self.assertEqual(set(behavior.CHAT_MARKS), emotions)
        seen = set()
        for mood in MOODS:
            rng = Mock()
            rng.choice.side_effect = lambda choices: choices[0]
            behavior.idle_gesture(Bond(mood=mood.minimum, intimacy=30), "", rng)
            seen.update(rng.choice.call_args.args[0])
            seen.update(line.state for line in behavior.MOOD_DIALOGUES[mood.level])
        for emotion in emotions:
            with self.subTest(emotion=emotion):
                state = behavior.chat_pose("idle", emotion=emotion)
                self.assertIn(state, seen)
                self.assertEqual(POSES[state].after, "idle")
                self.assertIsNotNone(POSES[state].duration)
                self.assertEqual(behavior.chat_pose("sleep", emotion=emotion), "sleep")
                self.assertEqual(behavior.chat_pose("perch", emotion=emotion), "perch")

    def test_pets_respond_to_familiarity_and_low_spirits(self):
        self.assertEqual(behavior.click_reaction("normal", 3, intimacy=29)[0], "look")
        self.assertEqual(behavior.click_reaction("normal", 3, intimacy=30)[0], "cuddle")
        self.assertEqual(behavior.click_reaction("quiet", 2)[0], "worried")
        self.assertEqual(behavior.click_reaction("cheerful", 2)[0], "bounce")
        for mood in MOODS:
            with self.subTest(level=mood.level):
                reactions = [
                    behavior.click_reaction(mood.level, index)
                    for index in range(len(behavior.CLICK_REACTIONS))
                ]
                for state, line in reactions:
                    self.assertIn(state, POSES)
                    self.assertTrue(line)
                if mood.level in {"sad", "quiet"}:
                    self.assertFalse({"bounce", "surprised", "proud"} & {s for s, _ in reactions})
