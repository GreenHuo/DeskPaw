"""Run one conversation request in a Qt thread and relay approval decisions."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from deskpaw.config import Settings
from deskpaw.core.bond import Bond
from deskpaw.knowledge import KnowledgeService
from deskpaw.services.conversation import ConversationRequest


class ChatWorker(QThread):
    answered = Signal(object)
    failed = Signal(str)
    approval_requested = Signal(str)
    progress = Signal(str)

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
        super().__init__()
        self._request = ConversationRequest(
            settings, key, history, bond, workbook_path, knowledge=knowledge
        )
        self._approval_event = threading.Event()
        self._approved: bool | None = None

    def _await_approval(self, description: str) -> bool:
        self._approval_event.clear()
        # Shutdown can decline a pending turn before the model requests a tool.
        if self._approved is False:
            return False
        self.approval_requested.emit(description)
        return self._approval_event.wait(300) and self._approved is True

    def resolve_approval(self, approved: bool) -> None:
        self._approved = approved
        self._approval_event.set()

    def run(self) -> None:
        try:
            response = self._request.run(self._await_approval, self.progress.emit)
            self.answered.emit(response)
        except Exception as exc:  # Keep network failures in the chat window.
            self.failed.emit(str(exc))
