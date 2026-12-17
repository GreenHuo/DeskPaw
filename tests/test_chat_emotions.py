"""One emotion vocabulary for model responses, tool results and chat badges."""

import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QFrame, QLabel

from deskpaw.config import Settings
from deskpaw.core.emotions import EMOTION_NAMES
from deskpaw.pet.constants import SPELLS
from deskpaw.services.ai import ChatResponse, parse_response
from deskpaw.services.prompts import system_prompt
from deskpaw.services.tool_loop import final_response
from deskpaw.ui.chat import ChatDialog


class ChatEmotionTests(unittest.TestCase):
    def test_prompt_and_parser_share_emotion_codes(self):
        prompt = system_prompt()
        for code, name in EMOTION_NAMES.items():
            with self.subTest(code=code):
                self.assertIn(code, prompt)
                self.assertIn(name, prompt)
                content = json.dumps({"reply": "给你看看！", "emotion": code})
                response = parse_response(f"```json\n{content}\n```")
                self.assertEqual(response, ChatResponse("给你看看！", emotion=code))

    def test_non_string_or_unknown_fields_keep_reply_and_use_safe_defaults(self):
        for value in (None, 1, ["meteor"], {"value": "shy"}, "unknown"):
            with self.subTest(value=value):
                content = json.dumps({"reply": "陪你。", "emotion": value, "action": value})
                self.assertEqual(parse_response(content), ChatResponse("陪你。"))

    def test_explicit_spell_takes_priority_over_plain_text_or_wrong_model_action(self):
        for message, expected in (
            *((pose.label, key) for key, pose in SPELLS.items()),
            ("请你给我变个魔法吧！", "levitate"),
            ("来一场流星雨", "meteor"),
            ("狗狗快给我变朵花！", "bloom"),
        ):
            with self.subTest(message=message):
                self.assertEqual(parse_response("看好了！", message).action, expected)
                content = '{"reply":"看好了！","action":"sleep","emotion":"proud"}'
                history = [{"role": "user", "content": message}]
                self.assertEqual(
                    final_response(content, history), ChatResponse("看好了！", expected, "proud")
                )

    def test_model_cannot_cast_unrequested_magic_or_repeat_a_previous_request(self):
        for action in SPELLS:
            content = json.dumps({"reply": "好。", "action": action, "emotion": "shy"})
            for message in ("", "不要变个魔法", "流星许愿？", "别施展繁花绽放", "我喜欢流星雨"):
                with self.subTest(action=action, message=message):
                    history = [
                        {"role": "user", "content": "变个魔法"},
                        {"role": "assistant", "content": "看好了！"},
                        {"role": "user", "content": message},
                    ]
                    self.assertEqual(
                        final_response(content, history), ChatResponse("好。", emotion="shy")
                    )


class ChatBadgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_badges_use_localized_names_and_preserve_reply_history(self):
        chat = ChatDialog(Settings())
        self.addCleanup(chat.close)
        for code, name in {**EMOTION_NAMES, "unknown": EMOTION_NAMES["neutral"]}.items():
            with self.subTest(emotion=code):
                chat._answered(ChatResponse("我在呢。", emotion=code))
                row = chat.messages[-1]
                badge = row.findChild(QFrame, "EmotionBadge")
                self.assertIsNotNone(badge)
                self.assertIn(name, [label.text() for label in badge.findChildren(QLabel)])
                self.assertEqual(chat.history[-1], {"role": "assistant", "content": "我在呢。"})
