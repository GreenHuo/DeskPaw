"""Preferences editor and credential-management actions."""

from __future__ import annotations

import os
from urllib.parse import urlparse

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from deskpaw import __version__
from deskpaw.config import (
    Settings,
    credential_store_name,
    delete_api_key,
    delete_mcp_token,
    get_api_key,
    save_api_key,
    save_mcp_token,
)
from deskpaw.config.settings import MAX_REST_MINUTES
from deskpaw.platform.windows_update import packaged_windows
from deskpaw.ui.theme import STYLE, card, label

from .mcp_settings import MCPDraft, MCPServerPage


class SettingsDialog(QDialog):
    def __init__(
        self, settings: Settings, parent: QWidget | None = None, initial_tab: str = "pet"
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("DeskPaw · 设置")
        self.setMinimumWidth(620)
        self.resize(520, 580)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(label("让陪伴更合心意", "Title"))
        layout.addWidget(label("调整小狗的习惯，或连接你的聊天服务。"))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.mcp = MCPDraft(settings)
        self.mcp_page = MCPServerPage(self.mcp)
        self.http_mcp_page = MCPServerPage(self.mcp, http=True)
        self.mcp_list = self.mcp_page.server_list
        self.http_mcp_list = self.http_mcp_page.server_list
        self.mcp_servers = self.mcp.stdio
        self.http_mcp_servers = self.mcp.http
        self._pending_http_tokens = self.mcp.pending_tokens
        indices = {
            "pet": self.tabs.addTab(self._pet_page(), "宠物偏好"),
            "persona": self.tabs.addTab(self._persona_page(), "宠物设定"),
            "ai": self.tabs.addTab(self._ai_page(), "AI 聊天"),
            "mcp": self.tabs.addTab(self.mcp_page, "MCP 工具"),
            "http_mcp": self.tabs.addTab(self.http_mcp_page, "HTTP MCP"),
        }
        self.tabs.setCurrentIndex(indices.get(initial_tab, indices["pet"]))

        buttons = QHBoxLayout()
        self.check_updates = QCheckBox("自动检查更新")
        self.check_updates.setChecked(settings.check_updates)
        self.check_updates.setToolTip(
            "启动后及运行期间每天检查 GitHub 正式版，由你决定是否下载和重启。"
        )
        if packaged_windows():
            buttons.addWidget(self.check_updates)
            buttons.addWidget(label(f"v{__version__}"))
        buttons.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存设置")
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        self._update_key_status()

    def _pet_page(self) -> QWidget:
        pet_page = QWidget()
        pet_layout = QVBoxLayout(pet_page)
        pet_layout.setContentsMargins(0, 0, 0, 0)
        pet_layout.setSpacing(14)
        appearance, appearance_layout = card()
        appearance_layout.addWidget(label("外观与活动", "SectionTitle"))
        self.scale = QSlider(Qt.Orientation.Horizontal)
        self.scale.setRange(30, 120)
        self.scale.setValue(self.settings.scale)
        self.scale_label = label(f"{self.settings.scale}%", "Badge")
        self.scale.valueChanged.connect(lambda value: self.scale_label.setText(f"{value}%"))
        scale_row = QHBoxLayout()
        scale_row.addWidget(label("宠物大小", "SectionTitle"))
        scale_row.addWidget(self.scale, 1)
        scale_row.addWidget(self.scale_label)
        appearance_layout.addLayout(scale_row)
        self.roam = QCheckBox("允许在桌面散步")
        self.roam.setChecked(self.settings.roam)
        self.effects = QCheckBox("显示表情、粒子和魔法特效")
        self.effects.setChecked(self.settings.effects)
        options = QHBoxLayout()
        options.addWidget(self.roam)
        options.addWidget(self.effects)
        appearance_layout.addLayout(options)
        pet_layout.addWidget(appearance)
        habits, habits_layout = card()
        habits_layout.addWidget(label("陪伴习惯", "SectionTitle"))
        self.ambient = QCheckBox("空闲时主动说话、邀你一起玩")
        self.ambient.setChecked(self.settings.ambient_chatter)
        habits_layout.addWidget(self.ambient)
        self.idle = QSpinBox()
        self.idle.setRange(15, 600)
        self.idle.setSuffix(" 秒")
        self.idle.setValue(self.settings.idle_seconds)
        idle_row = QHBoxLayout()
        idle_row.addWidget(label("多久没互动后睡觉", "SectionTitle"), 1)
        idle_row.addWidget(self.idle)
        habits_layout.addLayout(idle_row)
        rest_row = QHBoxLayout()
        self.rest_reminders = QCheckBox("提醒我休息")
        self.rest_reminders.setChecked(self.settings.rest_reminders)
        self.rest_minutes = QSpinBox()
        self.rest_minutes.setRange(1, MAX_REST_MINUTES)
        self.rest_minutes.setSuffix(" 分钟")
        self.rest_minutes.setAccessibleName("休息提醒间隔")
        self.rest_minutes.setValue(self.settings.rest_minutes)
        self.rest_minutes.setEnabled(self.settings.rest_reminders)
        self.rest_reminders.toggled.connect(self.rest_minutes.setEnabled)
        rest_row.addWidget(self.rest_reminders, 1)
        rest_row.addWidget(label("每隔"))
        rest_row.addWidget(self.rest_minutes)
        habits_layout.addLayout(rest_row)
        habits_layout.addWidget(label("休息提醒独立于主动说话。隐藏或暂停时会推迟提醒。", "Muted"))
        pet_layout.addWidget(habits)
        pet_layout.addStretch()
        return pet_page

    def _persona_page(self) -> QWidget:
        persona_page = QScrollArea()
        persona_page.setWidgetResizable(True)
        persona_page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        persona_body = QWidget()
        persona_layout = QVBoxLayout(persona_body)
        persona_layout.setContentsMargins(0, 0, 8, 0)
        identity, identity_layout = card()
        identity_layout.setContentsMargins(16, 12, 16, 12)
        identity_layout.setSpacing(6)
        identity_layout.addWidget(label("认识你的专属小狗", "SectionTitle"))
        names = QHBoxLayout()
        self.pet_name = QLineEdit(self.settings.pet_name)
        self.pet_name.setMaxLength(40)
        self.pet_name.setPlaceholderText("给小狗起个名字")
        self.owner_name = QLineEdit(self.settings.owner_name)
        self.owner_name.setMaxLength(40)
        self.owner_name.setPlaceholderText("小狗怎么称呼你")
        for title, field in (("宠物姓名", self.pet_name), ("你的称呼", self.owner_name)):
            column = QVBoxLayout()
            column.addWidget(label(title))
            column.addWidget(field)
            names.addLayout(column)
        identity_layout.addLayout(names)
        self.personality = QPlainTextEdit(self.settings.personality)
        self.personality.setFixedHeight(52)
        self.personality.setPlaceholderText("例如：慢热、好奇、嘴硬心软，喜欢鼓励人。")
        self.background = QPlainTextEdit(self.settings.background)
        self.background.setFixedHeight(52)
        self.background.setPlaceholderText("年龄、爱好、生活背景，或你们之间的小故事。")
        self.custom_prompt = QPlainTextEdit(self.settings.custom_prompt)
        self.custom_prompt.setFixedHeight(80)
        self.custom_prompt.setPlaceholderText(
            "例如：你叫奶糖，喜欢称呼我阿乐。说话简短、温柔；我疲惫时先陪伴，再给一个小建议。"
        )
        for title, field in (
            ("性格", self.personality),
            ("背景与其他信息", self.background),
            ("自定义提示词", self.custom_prompt),
        ):
            identity_layout.addWidget(label(title))
            identity_layout.addWidget(field)
        identity_layout.addWidget(label("保存后，下一条 AI 回复就会使用这些设定。"))
        persona_layout.addWidget(identity)
        persona_layout.addStretch()
        persona_page.setWidget(persona_body)
        return persona_page

    def _ai_page(self) -> QWidget:
        ai_page = QWidget()
        ai_layout = QVBoxLayout(ai_page)
        ai_layout.setContentsMargins(0, 0, 0, 0)
        service, service_layout = card()
        service_layout.addWidget(label("聊天服务", "SectionTitle"))
        self.url = QLineEdit(self.settings.base_url)
        self.url.setPlaceholderText("https://api.deepseek.com")
        self.model = QLineEdit(self.settings.model)
        self.model.setPlaceholderText("deepseek-flash")
        service_layout.addWidget(label("服务地址"))
        service_layout.addWidget(self.url)
        service_layout.addWidget(label("模型名称"))
        service_layout.addWidget(self.model)
        service_layout.addWidget(label("API Key"))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("输入 API Key")
        self.key_visibility = QPushButton("显示")
        self.key_visibility.setCheckable(True)
        self.key_visibility.toggled.connect(self._toggle_key_visibility)
        key_row = QHBoxLayout()
        key_row.addWidget(self.key, 1)
        key_row.addWidget(self.key_visibility)
        service_layout.addLayout(key_row)
        self.key_status = label("")
        self.key_status.setWordWrap(True)
        service_layout.addWidget(self.key_status)
        self.delete_key = QPushButton("删除保存的密钥")
        self.delete_key.setObjectName("Quiet")
        self.delete_key.clicked.connect(self._delete_key)
        service_layout.addWidget(self.delete_key, alignment=Qt.AlignmentFlag.AlignLeft)
        self.key.textChanged.connect(self._update_key_status)
        self.url.editingFinished.connect(self._update_key_status)
        ai_layout.addWidget(service)
        note = label(
            f"密钥保存在{credential_store_name()}，留空可保留已配置的密钥。\n支持兼容 OpenAI 的聊天服务；也可通过环境变量配置密钥。"
        )
        note.setWordWrap(True)
        ai_layout.addWidget(note)
        ai_layout.addStretch()
        return ai_page

    def _toggle_key_visibility(self, visible: bool) -> None:
        self.key.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.key_visibility.setText("隐藏" if visible else "显示")

    def _update_key_status(self) -> None:
        if self.key.text():
            self.key_status.setText("新密钥尚未保存")
            return
        base_url = self.url.text().strip().rstrip("/")
        host = urlparse(base_url).hostname
        env_name = "DEEPSEEK_API_KEY" if host == "api.deepseek.com" else "DESKPAW_API_KEY"
        if os.environ.get(env_name, "").strip():
            status = f"已通过环境变量 {env_name} 配置；密钥不会显示"
        else:
            try:
                saved = get_api_key(base_url)
            except RuntimeError:
                self.key_status.setText("系统密钥存储暂不可用，请检查当前用户登录状态。")
                return
            if saved:
                status = f"已保存在{credential_store_name()}；密钥不会显示"
            elif host in {"localhost", "127.0.0.1", "::1"}:
                status = "本地服务可不填 API Key"
            else:
                status = "未配置 API Key"
        self.key_status.setText(status)
        self.key.setPlaceholderText(
            "留空则保持现有密钥" if status.startswith("已") else "输入 API Key"
        )

    def _delete_key(self) -> None:
        try:
            deleted = delete_api_key(self.url.text().strip().rstrip("/"))
        except RuntimeError as exc:
            QMessageBox.warning(self, "无法删除密钥", str(exc))
            return
        self.key.clear()
        self._update_key_status()
        if not deleted:
            self.key_status.setText("系统存储中没有此服务的密钥")
        elif self.key_status.text().startswith("已通过环境变量"):
            self.key_status.setText("保存的密钥已删除；环境变量仍生效")

    def _save(self) -> None:
        from deskpaw.services.ai import completion_url

        try:
            completion_url(self.url.text())
            if not self.model.text().strip():
                raise ValueError("请填写模型名称")
            if not self.pet_name.text().strip():
                raise ValueError("请给宠物填写一个姓名")
            for title, field, limit in (
                ("性格", self.personality, 500),
                ("背景", self.background, 1500),
                ("自定义提示词", self.custom_prompt, 4000),
            ):
                if len(field.toPlainText()) > limit:
                    raise ValueError(f"{title}请控制在 {limit} 字以内")
            new_settings = Settings(
                base_url=self.url.text().strip().rstrip("/"),
                model=self.model.text().strip(),
                scale=self.scale.value(),
                roam=self.roam.isChecked(),
                ambient_chatter=self.ambient.isChecked(),
                effects=self.effects.isChecked(),
                idle_seconds=self.idle.value(),
                rest_reminders=self.rest_reminders.isChecked(),
                rest_minutes=self.rest_minutes.value(),
                check_updates=self.check_updates.isChecked(),
                pet_name=self.pet_name.text().strip(),
                owner_name=self.owner_name.text().strip(),
                personality=self.personality.toPlainText().strip(),
                background=self.background.toPlainText().strip(),
                custom_prompt=self.custom_prompt.toPlainText().strip(),
                mcp_servers=self.mcp_servers,
                mcp_http_servers=self.http_mcp_servers,
            )
            new_settings.validate_mcp_servers()
            for url, token in self._pending_http_tokens.items():
                save_mcp_token(url, token)
            if self.key.text().strip():
                save_api_key(new_settings.base_url, self.key.text().strip())
            new_settings.save()
            for url in self.mcp.removed_urls:
                delete_mcp_token(url)
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "无法保存设置", str(exc))
            return
        self.settings = new_settings
        self.accept()
