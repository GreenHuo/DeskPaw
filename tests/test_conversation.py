"""Routing, ownership and failure handling for a single chat turn."""

import unittest
from pathlib import Path
from unittest.mock import DEFAULT, Mock, patch

from deskpaw.config import MCPHTTPServerConfig, MCPServerConfig, Settings
from deskpaw.core.bond import Bond
from deskpaw.knowledge import KnowledgeContext, KnowledgeService
from deskpaw.services.ai import ChatResponse
from deskpaw.services.conversation import ConversationRequest
from deskpaw.ui.worker import ChatWorker


class ConversationTests(unittest.TestCase):
    def test_route_respects_enabled_servers_and_file_type(self):
        plain = Settings(
            mcp_servers=[MCPServerConfig("本地", "unused", enabled=False)],
            mcp_http_servers=[MCPHTTPServerConfig("远程", "https://example.org", enabled=False)],
        )
        local = Settings(mcp_servers=[MCPServerConfig("本地", "unused")])
        remote = Settings(mcp_http_servers=[MCPHTTPServerConfig("远程", "https://example.org")])
        workbook = Path("sales.XLSX")
        for settings, source, route in (
            (plain, None, "chat_response"),
            (plain, workbook, "run_excel_agent"),
            (local, None, "run_tool_agent"),
            (local, Path("report.docx"), "run_tool_agent"),
            (remote, workbook, "run_tool_agent"),
        ):
            with (
                self.subTest(route=route, source=source),
                patch.multiple(
                    "deskpaw.services.conversation",
                    chat_response=DEFAULT,
                    run_excel_agent=DEFAULT,
                    run_tool_agent=DEFAULT,
                ) as handlers,
            ):
                request = ConversationRequest(settings, "", [], workbook_path=source)
                response = request.run(Mock())
                self.assertIs(response, handlers[route].return_value)
                self.assertEqual(sum(handler.call_count for handler in handlers.values()), 1)

    def test_worker_captures_settings_history_and_bond_before_retrieval(self):
        settings = Settings(
            pet_name="奶糖",
            mcp_servers=[MCPServerConfig("本地", "python", ["doc.py"])],
            mcp_http_servers=[MCPHTTPServerConfig("远程", "https://example.org")],
        )
        history = [
            {"role": "user", "content": "第一题"},
            {"role": "user", "content": "第二题"},
            {"role": "assistant", "content": "好的"},
        ]
        bond = Bond(mood=75, intimacy=33, satiety=90)
        knowledge = Mock(spec=KnowledgeService)
        knowledge.context_for.return_value = KnowledgeContext()
        worker = ChatWorker(settings, "key", history, bond, knowledge=knowledge)
        knowledge.context_for.assert_not_called()
        settings.pet_name = "别的名字"
        settings.mcp_servers[0].args.append("new")
        settings.mcp_http_servers[0].url = "https://changed.example.org"
        history[1]["content"] = "改写的问题"
        history.clear()
        bond.mood, bond.intimacy, bond.satiety = 0, 0, 0
        with patch(
            "deskpaw.services.conversation.run_tool_agent", return_value=ChatResponse("完成")
        ) as agent:
            worker.run()
        knowledge.context_for.assert_called_once_with("第二题")
        snapshot, key, messages, _, _, _, mood, intimacy = agent.call_args.args
        self.assertEqual((snapshot.pet_name, key), ("奶糖", "key"))
        self.assertEqual(snapshot.mcp_servers[0].args, ["doc.py"])
        self.assertEqual(snapshot.mcp_http_servers[0].url, "https://example.org")
        self.assertEqual(messages[1]["content"], "第二题")
        self.assertEqual((mood, intimacy, agent.call_args.kwargs["satiety"]), (75, 33, 90))
        self.assertIs(
            agent.call_args.kwargs["knowledge_context"], knowledge.context_for.return_value
        )

    def test_approval_progress_and_denial_reach_the_agent(self):
        worker = ChatWorker(Settings(), "", [], workbook_path=Path("a.xlsx"))
        events = []
        answers = []
        worker.progress.connect(events.append)
        worker.approval_requested.connect(events.append)
        worker.approval_requested.connect(lambda desc: worker.resolve_approval(desc == "查看"))
        worker.answered.connect(answers.append)

        def agent(settings, key, history, source, approve, progress, *args, **kwargs):
            progress("正在准备")
            if approve("查看") and not approve("写入"):
                return ChatResponse("已取消")
            return ChatResponse("未按要求处理")

        with patch("deskpaw.services.conversation.run_excel_agent", side_effect=agent):
            worker.run()
        self.assertEqual(events, ["正在准备", "查看", "写入"])
        self.assertEqual(answers, [ChatResponse("已取消")])

    def test_shutdown_before_approval_does_not_prompt_or_wait(self):
        worker = ChatWorker(Settings(), "", [])
        prompts = []
        worker.approval_requested.connect(prompts.append)
        worker.resolve_approval(False)
        with patch.object(worker._approval_event, "wait") as wait:
            self.assertFalse(worker._await_approval("生成文件"))
            wait.assert_not_called()
        self.assertEqual(prompts, [])

    def test_retrieval_failure_emits_only_the_error(self):
        knowledge = Mock(spec=KnowledgeService)
        knowledge.context_for.side_effect = RuntimeError("检索失败")
        worker = ChatWorker(Settings(), "", [], knowledge=knowledge)
        errors, answers = [], []
        worker.failed.connect(errors.append)
        worker.answered.connect(answers.append)
        with patch("deskpaw.services.conversation.chat_response") as chat:
            worker.run()
            chat.assert_not_called()
        self.assertEqual(errors, ["检索失败"])
        self.assertEqual(answers, [])
