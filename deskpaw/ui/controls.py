"""A persistent menu-bar entry and a small fallback control window."""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyleFactory,
    QSystemTrayIcon,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from deskpaw.core.bond import ACTIVITIES, CARE_INTERVAL
from deskpaw.pet.constants import IDLE_PLAY
from deskpaw.platform.windows_update import packaged_windows
from deskpaw.ui import actions
from deskpaw.ui.panel_art import action_icon, meadow, play_icon
from deskpaw.ui.theme import PANEL_STYLE, STYLE, icon, label
from deskpaw.ui.updates import UpdateDialog


def paw_icon() -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#514137"))
    for rect in ((4, 9, 6, 9), (10, 3, 6, 10), (18, 3, 6, 10), (24, 9, 6, 9), (8, 17, 18, 12)):
        painter.drawEllipse(QRectF(*rect))
    painter.end()
    icon = QIcon(pixmap)
    icon.setIsMask(True)
    return icon


class PetPortrait(QPushButton):
    """Mirror the pet's current pose and let the user respond from the panel."""

    def __init__(self, pet) -> None:
        super().__init__()
        self.pet = pet
        self.setFixedSize(280, 180)
        self.setAutoDefault(False)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("摸摸宠物")
        self.setToolTip("点一下摸摸它，也可以回应握爪")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: pet.pet_once(head=True))
        pet.tick_timer.timeout.connect(self.update)

    def paintEvent(self, event) -> None:  # noqa: N802
        pet = self.pet
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.hasFocus():
                painter.setPen(QColor("#dca77b"))
                painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)
            now = time.monotonic()
            # Reserve room above the ears for the double hop and below the paws for speech.
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(94, 85, 45, 34))
            stage = QRectF(self.rect()).adjusted(33, 16, -33, -30)
            painter.drawEllipse(QRectF(stage.center().x() - 55, stage.bottom() - 7, 110, 13))
            pet.paint_portrait(painter, stage, now)
            if pet.bubble and now < pet.bubble_until:
                font = painter.font()
                font.setPixelSize(12)
                painter.setFont(font)
                painter.setPen(QColor("#76513a"))
                caption = painter.fontMetrics().elidedText(
                    pet.bubble.replace("\n", " "), Qt.TextElideMode.ElideRight, self.width() - 10
                )
                painter.drawText(
                    self.rect().adjusted(5, self.height() - 23, -5, -2),
                    Qt.AlignmentFlag.AlignCenter,
                    caption,
                )


class ControlDialog(QDialog):
    def __init__(self, pet) -> None:
        super().__init__()
        self.pet = pet
        self.setWindowTitle("DeskPaw · 宠物管理")
        self.setObjectName("PetPanel")
        self.setFixedWidth(438)
        self.setStyleSheet(PANEL_STYLE)
        layout = QVBoxLayout(self)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        layout.setContentsMargins(0, 0, 0, 12)
        layout.setSpacing(0)
        self._add_scene(layout)
        commands = actions.interactions(pet)
        self._add_stats(layout, commands["mood"])

        self.tabs = QTabBar()
        self.tabs.setObjectName("Activities")
        self.tabs.setAccessibleName("操作分类")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(True)
        self.tabs.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pages = QStackedWidget()
        self._daily(self._page("日常"), commands)
        self._solo(self._page("自己玩"))
        games = self._page("小游戏")
        self.games = actions.games(pet)
        self.game_buttons = [self._shortcut(games, cmd) for cmd in self.games]
        magic = self._page("魔法")
        self.spell_buttons = [(self._shortcut(magic, cmd), cmd.hint) for cmd in actions.spells(pet)]
        self._desktop(self._page("桌面"))
        self.tabs.currentChanged.connect(self.pages.setCurrentIndex)
        controls = QVBoxLayout()
        controls.setContentsMargins(18, 0, 18, 0)
        controls.setSpacing(10)
        controls.addWidget(self.tabs)
        controls.addWidget(self.pages)
        layout.addLayout(controls)
        pet.controls_changed.connect(self.refresh)
        self.refresh()

    def _add_scene(self, layout: QVBoxLayout) -> None:
        scene = QLabel()
        scene.setFixedSize(self.width(), 224)
        scene.setPixmap(meadow(scene.width(), scene.height()))
        body = QVBoxLayout(scene)
        body.setContentsMargins(20, 12, 16, 0)
        body.setSpacing(0)
        header = QHBoxLayout()
        header.setSpacing(8)
        self.pet_label = label("", "Title")
        header.addWidget(self.pet_label)
        self.dot = QFrame()
        self.dot.setFixedSize(7, 7)
        header.addWidget(self.dot)
        self.state_label = label("", "Presence")
        header.addWidget(self.state_label)
        header.addStretch()
        self.stop = QPushButton(icon("stop"), "结束游戏")
        self.stop.clicked.connect(self.pet.stop_game)
        self.restore_button = QPushButton()
        self.restore_button.clicked.connect(self._restore)
        settings = QPushButton(icon("settings"), "")
        settings.setStyleSheet("QPushButton#Header { padding: 0; }")
        settings.setAccessibleName("设置")
        settings.setToolTip("设置")
        settings.setFixedWidth(32)
        settings.setIconSize(QSize(18, 18))
        settings.clicked.connect(self.pet.open_settings)
        for button in (self.stop, self.restore_button, settings):
            button.setObjectName("Header")
            button.setFixedHeight(32)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            header.addWidget(button)
        body.addLayout(header)
        self.portrait = PetPortrait(self.pet)
        body.addWidget(self.portrait, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(scene)

    def _add_stats(self, layout: QVBoxLayout, mood: actions.Command) -> None:
        stats = QHBoxLayout()
        stats.setContentsMargins(22, 17, 22, 13)
        stats.setSpacing(22)
        self.mood_button = QPushButton()
        self.mood_button.setObjectName("Metric")
        self.mood_button.setAutoDefault(False)
        self.mood_button.setAccessibleName(mood.title)
        self.mood_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mood_button.clicked.connect(mood.run)
        self.satiety_label = label("", "Metric")
        self.mood_bar = QProgressBar()
        self.satiety_bar = QProgressBar()
        self.satiety_bar.setObjectName("Satiety")
        self.satiety_bar.setToolTip(
            f"每 {CARE_INTERVAL // 60} 分钟消耗 1 点，正餐补 {ACTIVITIES['feed'].satiety} 点，"
            f"找到零食补 {ACTIVITIES['snack'].satiety} 点"
        )
        self.closeness_bar = QProgressBar()
        self.closeness_bar.setObjectName("Closeness")
        self.mood_value = label("", "MetricValue")
        self.satiety_value = label("", "MetricValue")
        self.closeness_value = label("", "MetricValue")
        for title, value, bar, name in (
            (self.mood_button, self.mood_value, self.mood_bar, "心情"),
            (self.satiety_label, self.satiety_value, self.satiety_bar, "饱食度"),
            (label("亲密度", "Metric"), self.closeness_value, self.closeness_bar, "亲密度"),
        ):
            metric = QVBoxLayout()
            metric.setSpacing(7)
            row = QHBoxLayout()
            row.setSpacing(3)
            row.addWidget(title, 1)
            row.addWidget(value)
            metric.addLayout(row)
            bar.setAccessibleName(name)
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            metric.addWidget(bar)
            stats.addLayout(metric, 1)
        layout.addLayout(stats)
        self.save_warning = label(actions.SAVE_WARNING, "Badge")
        layout.addWidget(self.save_warning, 0, Qt.AlignmentFlag.AlignHCenter)

    def _page(self, name: str) -> QHBoxLayout:
        page = QWidget()
        page.setAccessibleName(name)
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.tabs.addTab(name)
        self.pages.addWidget(page)
        return row

    @staticmethod
    def _shortcut(row: QHBoxLayout, command: actions.Command) -> QToolButton:
        button = QToolButton()
        button.setObjectName("Shortcut")
        button.setAccessibleName(command.title)
        button.setText(command.title)
        button.setToolTip(command.hint)
        button.setIcon(action_icon(command.symbol))
        button.setIconSize(QSize(48, 48))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.setFixedHeight(84)
        button.clicked.connect(lambda checked=False: command.run())
        row.addWidget(button, 1)
        return button

    def _daily(self, row: QHBoxLayout, commands: dict[str, actions.Command]) -> None:
        self._shortcut(row, commands["chat"])
        self.feed_button = self._shortcut(row, commands["feed"])
        self._shortcut(row, commands["handshake"])
        button = self.sleep_button = self._shortcut(row, commands["sleep"])
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        # The native macOS style omits the arrow on styled split buttons.
        style = QStyleFactory.create("Fusion")
        style.setParent(button)
        button.setStyle(style)
        button.setToolTip("睡觉时自动换姿，点右侧箭头可指定睡姿")
        self.sleep_menu = actions.sleep_menu(button, self.pet)
        button.setMenu(self.sleep_menu)

    def _solo(self, row: QHBoxLayout) -> None:
        self.play_buttons = {}
        for key, command in actions.solo_actions(self.pet).items():
            button = self._shortcut(row, command)
            pose = IDLE_PLAY[key]
            frame = (
                pose.loop.alternate if pose.loop else ("run" if key == "zoomies" else pose.sprite)
            )
            source = self.pet._sources[frame]
            if not source.isNull():
                button.setIcon(play_icon(source))
                button.setIconSize(QSize(56, 48))
            if key == "chew_cable":
                button.setText("咬数据线")
            self.play_buttons[key] = button

    def _desktop(self, row: QHBoxLayout) -> None:
        pet = self.pet
        self.visibility = self._shortcut(
            row, actions.Command("隐藏", "hide", pet.toggle_visibility)
        )
        self.pause = self._shortcut(
            row, actions.Command("暂停", "pause", lambda: pet.set_paused(not pet.desktop.paused))
        )
        self.lock = self._shortcut(
            row, actions.Command("锁定", "lock", lambda: pet.set_locked(not pet.desktop.locked))
        )
        self.more = self._shortcut(row, actions.Command("停靠", "window", self._more))

    def _restore(self) -> None:
        if not self.pet.isVisible():
            self.pet.show_pet()
        elif self.pet.desktop.paused:
            self.pet.set_paused(False)
        elif self.pet.desktop.locked:
            self.pet.set_locked(False)

    def _refresh_desktop(self) -> None:
        visible = self.pet.isVisible()
        paused, locked = self.pet.desktop.paused, self.pet.desktop.locked
        for button, text, symbol in (
            (self.visibility, "隐藏" if visible else "显示", "hide" if visible else "show"),
            (self.pause, "恢复" if paused else "暂停", "resume" if paused else "pause"),
            (self.lock, "解锁" if locked else "锁定", "unlock" if locked else "lock"),
        ):
            button.setText(text)
            button.setAccessibleName(text)
            button.setIcon(action_icon(symbol))
        self.more.setEnabled(not locked)
        playing = self.pet.game_mode != "off"
        self.stop.setVisible(playing)
        self.restore_button.setVisible(not visible or paused or locked)
        self.restore_button.setText("显示" if not visible else "恢复" if paused else "解锁")
        self.state_label.setText(
            "已隐藏"
            if not visible
            else "已暂停"
            if paused
            else "玩耍中"
            if playing
            else self.pet.state_label
        )
        color = "#9e9284" if not visible or paused else "#528863"
        self.dot.setStyleSheet(f"background: {color}; border-radius: 3px;")

    def refresh(self) -> None:
        self._refresh_desktop()
        name = self.pet.settings.pet_name
        self.pet_label.setText(
            self.pet_label.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 128)
        )
        self.pet_label.setToolTip(name)
        bond = self.pet.bond
        self.save_warning.setVisible(bond.save_failed)
        self.mood_button.setText(f"心情 · {bond.mood_name}")
        self.mood_button.setToolTip(f"看看心情 · {bond.mood} / 100")
        appetite = " · 饿了" if bond.hungry else " · 饱了" if bond.full else ""
        self.satiety_label.setText(f"饱食度{appetite}")
        self.satiety_label.setToolTip(f"{bond.appetite} · {bond.satiety} / 100")
        self.mood_bar.setValue(bond.mood)
        self.satiety_bar.setValue(bond.satiety)
        self.closeness_bar.setValue(bond.intimacy)
        self.mood_value.setText(str(bond.mood))
        self.satiety_value.setText(str(bond.satiety))
        self.closeness_value.setText(str(bond.intimacy))
        gain = min(ACTIVITIES["feed"].satiety, 100 - bond.satiety)
        self.feed_button.setToolTip("已经吃饱啦" if bond.full else f"喂一份正餐，饱食度 +{gain}")
        for action in self.sleep_menu.actions():
            action.setChecked(action.data() == self.pet.sleep_choice)
        self.portrait.update()
        reason = self.pet.action_block_reason()
        for button, hint in self.spell_buttons:
            button.setEnabled(not reason)
            button.setToolTip(
                reason or (hint if self.pet.settings.effects else "特效已关闭，仅播放动作")
            )
        for key, button in self.play_buttons.items():
            blocked = actions.solo_block_reason(self.pet, key)
            button.setEnabled(not blocked)
            button.setToolTip(blocked or button.accessibleName())
        reason = self.pet.game_block_reason()
        for button, command in zip(self.game_buttons, self.games, strict=True):
            button.setEnabled(not reason)
            button.setToolTip(reason or command.hint)

    def _more(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(STYLE)
        self.pet.add_placement_actions(menu)
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))
        menu.deleteLater()

    def showEvent(self, event) -> None:  # noqa: N802
        self.refresh()
        super().showEvent(event)

    def reject(self) -> None:
        # Closing the panel or pressing Escape must leave one way back to the pet.
        controls = self.pet.desktop_controls
        if not self.pet.isVisible() and (controls is None or not controls.tray.isVisible()):
            self.pet.show_pet()
        super().reject()


class DesktopControls(QObject):
    def __init__(self, pet) -> None:
        super().__init__(pet)
        self.pet = pet
        self.panel = ControlDialog(pet)
        self.tray = QSystemTrayIcon(paw_icon(), self)
        self.updater = UpdateDialog(pet, self.tray) if packaged_windows() else None
        self.tray.setToolTip("DeskPaw · 点击爪印打开快速控制")
        self.menu = QMenu()
        self.menu.setStyleSheet(STYLE)
        self.menu.aboutToShow.connect(self._populate)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._activated)
        self._populate()

    def start(self) -> None:
        if self.updater is not None:
            self.updater.start()
        self.panel.refresh()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        else:
            self.panel.show()

    def _populate(self) -> None:
        self.menu.clear()
        self.pet.populate_menu(self.menu)

    def show_panel(self) -> None:
        self.panel.refresh()
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()

    def _activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.pet.toggle_visibility()
