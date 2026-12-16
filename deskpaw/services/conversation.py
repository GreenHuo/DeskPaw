"""Capture one chat turn and dispatch it without depending on the UI toolkit."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from deskpaw.config import Settings
from deskpaw.core.bond import Bond
from deskpaw.knowledge import KnowledgeService

from .agent import run_excel_agent, run_tool_agent
from .ai import ChatResponse, chat_response
from .prompts import last_user_message


class ConversationRequest:
    """Capture UI-owned values at send time, deferring retrieval and I/O to run()."""

    def __init__(
        self,
        settings: Settings,
        key: str,
        history: list[dict[str, str]],
        bond: Bond | None = None,
        workbook_path: Path | None = None,
        *,
        knowledge: KnowledgeService | None = None,
    ) -> None:
        # Server definitions contain mutable argument lists. A shallow copy would
        # still let settings edits redirect a request after it has been sent.
        self._settings = deepcopy(settings)
        self._key = key
        self._history = [message.copy() for message in history]
        self._file = workbook_path
        state = bond if bond is not None else Bond()
        self._mood = state.mood
        self._intimacy = state.intimacy
        self._satiety = state.satiety
        self._knowledge = knowledge if knowledge is not None else KnowledgeService()

    def run(
        self,
        approve: Callable[[str], bool],
        progress: Callable[[str], None] | None = None,
    ) -> ChatResponse:
        context = self._knowledge.context_for(last_user_message(self._history))
        settings = self._settings
        external = any(
            server.enabled for server in (*settings.mcp_servers, *settings.mcp_http_servers)
        )
        if self._file is None and not external:
            return chat_response(
                settings.base_url,
                settings.model,
                self._key,
                self._history,
                self._mood,
                self._intimacy,
                settings.persona(),
                satiety=self._satiety,
                knowledge_context=context,
            )

        excel_only = (
            not external and self._file is not None and self._file.suffix.lower() == ".xlsx"
        )
        agent = run_excel_agent if excel_only else run_tool_agent
        return agent(
            settings,
            self._key,
            self._history,
            self._file,
            approve,
            progress,
            self._mood,
            self._intimacy,
            satiety=self._satiety,
            knowledge_context=context,
        )
