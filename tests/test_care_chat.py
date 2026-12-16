"""Care state shared by chat, Excel and external tool requests."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deskpaw.config import MCPServerConfig, Settings
from deskpaw.core.bond import FULL_AT, HUNGRY_AT, Bond
from deskpaw.services.ai import parse_response
from deskpaw.services.prompts import system_prompt
from deskpaw.ui.worker import ChatWorker


class CareChatTests(unittest.TestCase):
    def test_worker_sends_current_state_through_each_chat_path(self):
        history = [{"role": "user", "content": "今天感觉怎么样？"}]
        bond = Bond(mood=32, intimacy=42, satiety=HUNGRY_AT)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("deskpaw.services.agent.MCPClient") as client_type,
        ):
            workbook = Path(folder) / "source.xlsx"
            workbook.touch()
            client = client_type.return_value.__enter__.return_value
            client.list_tools.return_value = [{"name": "inspect", "inputSchema": {}}]
            external = Settings(mcp_servers=[MCPServerConfig("测试", "unused")])
            for settings, source, module in (
                (Settings(), None, "ai"),
                (Settings(), workbook, "agent"),
                (external, None, "agent"),
            ):
                with (
                    self.subTest(source=source, module=module),
                    patch(
                        f"deskpaw.services.{module}.completion_message",
                        return_value={"content": "有点饿啦。"},
                    ) as model,
                ):
                    worker = ChatWorker(settings, "", history, bond, source)
                    errors = []
                    worker.failed.connect(errors.append)
                    worker.run()
                    self.assertFalse(errors)
                    prompt = model.call_args.args[3][0]["content"]
                    self.assertIn(f"心情 32/100，亲密度 42/100，饱食度 {HUNGRY_AT}/100", prompt)
                    self.assertIn(bond.mood_name, prompt)
                    self.assertIn(bond.appetite, prompt)
                    self.assertNotIn("婉拒", prompt)

    def test_prompt_declines_food_only_when_full(self):
        self.assertNotIn("婉拒", system_prompt(satiety=FULL_AT - 1))
        self.assertIn("婉拒", system_prompt(satiety=FULL_AT))
        self.assertIn("饱食度 100/100", system_prompt(satiety=145))
        self.assertIn("饱食度 0/100", system_prompt(satiety=-1))

    def test_explicit_meal_commands_and_negation(self):
        self.assertEqual(parse_response("来啦！", "狗狗快来吃饭吧！").action, "eat")
        self.assertEqual(parse_response("嗯嗯。", "我去吃饭了").action, "none")
        for message in ("先别吃了", "你饿了吗？", "喂食？"):
            with self.subTest(message=message):
                response = parse_response('{"reply":"好","action":"eat"}', message)
                self.assertEqual(response.action, "none")
