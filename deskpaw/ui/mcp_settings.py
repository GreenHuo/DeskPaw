"""Shared MCP settings draft and the two transport-specific service lists."""

from __future__ import annotations

from copy import deepcopy

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from deskpaw.config.settings import (
    MCP_SERVER_LIMIT,
    MCPConfig,
    MCPHTTPServerConfig,
    Settings,
    mcp_server_conflicts,
)

from .mcp_dialogs import MCPHTTPServerDialog, MCPServerDialog
from .theme import label


class MCPDraft:
    """Keep edits local to the settings dialog until the user saves."""

    def __init__(self, settings: Settings) -> None:
        self.stdio = deepcopy(settings.mcp_servers)
        self.http = deepcopy(settings.mcp_http_servers)
        self.pending_tokens: dict[str, str] = {}
        self._saved_urls = {server.url for server in self.http}

    @property
    def removed_urls(self) -> set[str]:
        # The credential store normalizes URL case. A spelling change must
        # never delete the credential that the replacement still uses.
        active = {server.url.strip().lower() for server in self.http}
        return {url for url in self._saved_urls if url.strip().lower() not in active}

    def put(self, server: MCPConfig, row: int | None = None, token: str = "") -> int:
        """Add or replace a service, checking both lists before mutating either."""
        servers = self.http if isinstance(server, MCPHTTPServerConfig) else self.stdio
        previous = servers[row] if row is not None else None
        server.validate()
        if row is None and len(servers) >= MCP_SERVER_LIMIT:
            raise ValueError(f"最多可配置 {MCP_SERVER_LIMIT} 个服务")
        others = (entry for entry in (*self.stdio, *self.http) if entry is not previous)
        if mcp_server_conflicts(server, others):
            if isinstance(server, MCPHTTPServerConfig):
                raise ValueError("服务名称或地址已存在")
            raise ValueError("请给 MCP 服务使用不同的名称")
        if isinstance(server, MCPHTTPServerConfig):
            if isinstance(previous, MCPHTTPServerConfig) and previous.url != server.url:
                self.pending_tokens.pop(previous.url, None)
            if token:
                self.pending_tokens[server.url] = token
        if row is None:
            row = len(servers)
            servers.append(server)
        else:
            servers[row] = server
        return row

    def remove(self, server: MCPConfig) -> None:
        if isinstance(server, MCPHTTPServerConfig):
            self.http.remove(server)
            self.pending_tokens.pop(server.url, None)
        else:
            self.stdio.remove(server)


class MCPServerPage(QWidget):
    """List, selection and editor controls shared by the stdio and HTTP tabs."""

    def __init__(self, draft: MCPDraft, *, http: bool = False) -> None:
        super().__init__()
        self.draft = draft
        self.http = http
        self.servers = draft.http if http else draft.stdio
        if http:
            intro = "连接远程 Streamable HTTP MCP 服务。外部工具每次调用前都会请你确认。"
            hint = "当前支持无需认证及 Bearer Token 服务；OAuth 登录暂未接入。"
        else:
            intro = (
                "添加本地 stdio MCP 服务，宠物会在聊天中发现其工具。每次调用外部工具前会请你确认。"
            )
            hint = "支持 PDF、Word 等能力取决于所连接服务提供的工具。"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        note = label(intro)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.server_list = QListWidget()
        self.server_list.currentRowChanged.connect(self._update_buttons)
        layout.addWidget(self.server_list, 1)
        buttons = QHBoxLayout()
        self.add_button = QPushButton("添加服务")
        self.add_button.clicked.connect(lambda: self._edit(None))
        self.edit_button = QPushButton("编辑")
        self.edit_button.clicked.connect(lambda: self._edit(self.server_list.currentRow()))
        self.remove_button = QPushButton("移除")
        self.remove_button.clicked.connect(self._remove)
        for button in (self.add_button, self.edit_button, self.remove_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        layout.addWidget(label(hint))
        self.refresh()

    def refresh(self, row: int = 0) -> None:
        self.server_list.clear()
        for server in self.servers:
            state = "已启用" if server.enabled else "已停用"
            endpoint = server.url if isinstance(server, MCPHTTPServerConfig) else server.command
            self.server_list.addItem(f"{server.name} · {state} · {endpoint}")
        self.server_list.setCurrentRow(min(row, len(self.servers) - 1))
        self._update_buttons()

    def _update_buttons(self) -> None:
        selected = self.server_list.currentRow() >= 0
        self.edit_button.setEnabled(selected)
        self.remove_button.setEnabled(selected)
        self.add_button.setEnabled(len(self.servers) < MCP_SERVER_LIMIT)

    def _edit(self, row: int | None) -> None:
        if row is not None and row < 0:
            return
        editor = MCPHTTPServerDialog if self.http else MCPServerDialog
        dialog = editor(self.servers[row] if row is not None else None, self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.server is None:
                return
            selected = self.draft.put(dialog.server, row, dialog.token)
            self.refresh(selected)
        except ValueError as exc:
            QMessageBox.warning(self, "配置重复" if self.http else "名称重复", str(exc))
        finally:
            dialog.deleteLater()

    def _remove(self) -> None:
        row = self.server_list.currentRow()
        if row >= 0:
            self.draft.remove(self.servers[row])
            self.refresh(row)
