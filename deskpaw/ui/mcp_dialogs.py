"""Editors for stdio and HTTP MCP service connections."""

from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from deskpaw.config import MCPHTTPServerConfig, MCPServerConfig, credential_store_name
from deskpaw.config.settings import MCPConfig
from deskpaw.ui.theme import STYLE, label


class _ServerDialog(QDialog):
    """Keep credentials separate from the validated service configuration."""

    def __init__(
        self, server: MCPConfig | None, parent: QWidget | None, title: str, name_hint: str
    ) -> None:
        super().__init__(parent)
        self.server: MCPConfig | None = None
        self.token = ""
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.setStyleSheet(STYLE)
        self.form = QVBoxLayout(self)
        self.form.addWidget(label("服务名称"))
        self.name = QLineEdit(server.name if server else "")
        self.name.setPlaceholderText(name_hint)
        self.form.addWidget(self.name)
        self.enabled = QCheckBox("启用此服务")
        self.enabled.setChecked(server.enabled if server else True)

    def _add_footer(self, hint: str) -> None:
        self.form.addWidget(self.enabled)
        note = label(hint)
        note.setWordWrap(True)
        self.form.addWidget(note)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        save = QPushButton("确定")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        self.form.addLayout(buttons)

    def _read_fields(self) -> tuple[MCPConfig, str]:
        raise NotImplementedError

    def _save(self) -> None:
        try:
            server, token = self._read_fields()
            server.validate()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, f"无法保存 {self.windowTitle()}", str(exc))
            return
        self.server = server
        self.token = token
        self.accept()


class MCPServerDialog(_ServerDialog):
    def __init__(
        self, server: MCPServerConfig | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(server, parent, "MCP 服务", "例如：文档工具")
        self.form.addWidget(label("启动命令"))
        self.command = QLineEdit(server.command if server else "")
        self.command.setPlaceholderText("例如：python 或绝对路径；不会经过 shell")
        self.form.addWidget(self.command)
        self.form.addWidget(label("参数（JSON 字符串数组）"))
        self.args = QPlainTextEdit(json.dumps(server.args if server else [], ensure_ascii=False))
        self.args.setFixedHeight(72)
        self.args.setPlaceholderText('["-m", "my_document_mcp"]')
        self.form.addWidget(self.args)
        self._add_footer("服务以当前用户权限运行。密钥请通过系统环境变量提供，不要写进参数。")

    def _read_fields(self) -> tuple[MCPServerConfig, str]:
        server = MCPServerConfig(
            self.name.text().strip(),
            self.command.text().strip(),
            json.loads(self.args.toPlainText()),
            self.enabled.isChecked(),
        )
        return server, ""


class MCPHTTPServerDialog(_ServerDialog):
    def __init__(
        self, server: MCPHTTPServerConfig | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(server, parent, "HTTP MCP 服务", "例如：远程文档工具")
        self.form.addWidget(label("Streamable HTTP 地址"))
        self.url = QLineEdit(server.url if server else "")
        self.url.setPlaceholderText("https://example.com/mcp")
        self.form.addWidget(self.url)
        self.form.addWidget(label("Bearer Token（可选）"))
        self.token_input = QLineEdit()
        self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_input.setPlaceholderText("留空则使用已保存的 Token")
        self.form.addWidget(self.token_input)
        self._add_footer(
            f"远程地址须使用 HTTPS，本机地址可用 HTTP。Token 保存在{credential_store_name()}，不会写入设置文件。"
        )

    def _read_fields(self) -> tuple[MCPHTTPServerConfig, str]:
        server = MCPHTTPServerConfig(
            self.name.text().strip(), self.url.text().strip(), self.enabled.isChecked()
        )
        return server, self.token_input.text().strip()
