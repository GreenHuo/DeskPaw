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
    QMenu,
    QProgressBar,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
)

from deskpaw.core.bond import ACTIVITIES, CARE_INTERVAL
from deskpaw.ui import actions
from deskpaw.ui.theme import STYLE, icon, label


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
        self.setFixedSize(154, 158)
        self.setAccessibleName("摸摸宠物")
        self.setToolTip("点一下摸摸它，也可以回应握爪")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(pet.pet_once)
        pet.tick_timer.timeout.connect(self.update)

    def paintEvent(self, event) -> None:  # noqa: N802
        pet = self.pet
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.hasFocus() or self.underMouse():
                painter.setPen(QColor("#dca77b"))
                painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)
            now = time.monotonic()
            # Reserve room above the ears for the double hop and below the paws for speech.
            pet.paint_portrait(painter, QRectF(self.rect()).adjusted(4, 18, -4, -24), now)
            if pet.bubble and now < pet.bubble_until:
                font = painter.font()
                font.setPixelSize(11)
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
        self.setFixedWidth(438)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 20)
        layout.setSpacing(14)

        commands = actions.interactions(pet)
        self._add_header(layout, commands["mood"])
        self._add_profile(layout)
        self._add_interactions(layout, commands)
        self._add_games(layout)
        self._add_desktop_controls(layout)
        pet.controls_changed.connect(self.refresh)
        self.refresh()

    def _add_header(self, layout: QVBoxLayout, mood: actions.Command) -> None:
        header = QHBoxLayout()
        paw = QLabel()
        paw.setPixmap(icon("paw", "#ba5928", 23).pixmap(QSize(23, 23)))
        header.addWidget(paw)
        header.addWidget(label("DeskPaw", "Brand"), 1)
        self.mood_button = QPushButton(icon(mood.symbol), mood.title)
        self.mood_button.setObjectName("Quiet")
        self.mood_button.clicked.connect(mood.run)
        header.addWidget(self.mood_button)
        settings = QPushButton(icon("settings"), "设置")
        settings.setObjectName("Quiet")
        settings.clicked.connect(self.pet.open_settings)
        header.addWidget(settings)
        layout.addLayout(header)

    def _add_profile(self, layout: QVBoxLayout) -> None:
        profile = QFrame()
        profile.setObjectName("Profile")
        body = QHBoxLayout(profile)
        body.setContentsMargins(19, 14, 12, 12)
        stats = QVBoxLayout()
        stats.setSpacing(8)
        identity = QHBoxLayout()
        self.pet_label = label("", "Title")
        self.state_label = label("", "Presence")
        identity.addWidget(self.pet_label)
        identity.addWidget(self.state_label)
        identity.addStretch()
        stats.addLayout(identity)
        stats.addSpacing(4)
        self.mood_label = label("", "Metric")
        self.closeness_label = label("亲密度", "Metric")
        self.satiety_label = label("", "Metric")
        self.satiety_bar = QProgressBar()
        self.satiety_bar.setObjectName("Satiety")
        self.satiety_bar.setToolTip(
            f"每 {CARE_INTERVAL // 60} 分钟消耗 1 点，正餐补 {ACTIVITIES['feed'].satiety} 点，"
            f"找到零食补 {ACTIVITIES['snack'].satiety} 点"
        )
        self.satiety_value = label("", "MetricValue")
        self.mood_bar = QProgressBar()
        self.closeness_bar = QProgressBar()
        self.closeness_bar.setObjectName("Closeness")
        self.mood_value = label("", "MetricValue")
        self.closeness_value = label("", "MetricValue")
        for title, value, bar in (
            (self.mood_label, self.mood_value, self.mood_bar),
            (self.satiety_label, self.satiety_value, self.satiety_bar),
            (self.closeness_label, self.closeness_value, self.closeness_bar),
        ):
            metric = QHBoxLayout()
            metric.addWidget(title)
            metric.addStretch()
            metric.addWidget(value)
            stats.addLayout(metric)
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            stats.addWidget(bar)
        stats.addSpacing(5)
        body.addLayout(stats, 1)
        self.portrait = PetPortrait(self.pet)
        body.addWidget(self.portrait)
        layout.addWidget(profile)
        self.save_warning = label(actions.SAVE_WARNING, "Badge")
        layout.addWidget(self.save_warning)

    def _add_interactions(self, layout: QVBoxLayout, commands: dict[str, actions.Command]) -> None:
        interactions = QHBoxLayout()
        interactions.setSpacing(8)
        for key in ("chat", "feed", "handshake", "sleep"):
            command = commands[key]
            color = "#ffffff" if key == "chat" else "#9b623c"
            button = QPushButton(icon(command.symbol, color), command.title)
            button.clicked.connect(command.run)
            button.setMinimumHeight(42)
            if key == "chat":
                button.setObjectName("Primary")
            if key == "feed":
                self.feed_button = button
            interactions.addWidget(button, 4 if key == "chat" else 3)
        layout.addLayout(interactions)

    def _add_games(self, layout: QVBoxLayout) -> None:
        games_title = QHBoxLayout()
        self.games_title = label("小游戏", "SectionTitle")
        games_title.addWidget(self.games_title)
        games_title.addStretch()
        self.stop = QPushButton(icon("stop"), "结束游戏")
        self.stop.setObjectName("StopGame")
        self.stop.clicked.connect(self.pet.stop_game)
        games_title.addWidget(self.stop)
        layout.addLayout(games_title)
        games = QHBoxLayout()
        games.setSpacing(8)
        self.game_buttons = []
        colors = {
            "ball": ("#ffebd5", "#bd5726"),
            "frisbee": ("#e2f2f4", "#227c84"),
            "light": ("#fff1c9", "#a06b12"),
            "snack": ("#fce6e6", "#b35257"),
            "gomoku": ("#e8e7f9", "#645497"),
        }
        for command in actions.games(self.pet):
            button = QPushButton()
            button.setObjectName("GameTile")
            button.setFixedHeight(84)
            button.setAccessibleName(command.title)
            button.setToolTip(command.hint)
            tile = QVBoxLayout(button)
            tile.setContentsMargins(2, 10, 2, 9)
            tile.setSpacing(6)
            background, stroke = colors[command.symbol]
            image = QLabel()
            image.setFixedSize(36, 36)
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setStyleSheet(f"background: {background}; border-radius: 18px;")
            image.setPixmap(icon(command.symbol, stroke).pixmap(QSize(22, 22)))
            tile.addWidget(image, 0, Qt.AlignmentFlag.AlignHCenter)
            tile.addWidget(label(command.title, "GameName"), 0, Qt.AlignmentFlag.AlignHCenter)
            for child in button.findChildren(QLabel):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            button.clicked.connect(lambda checked=False, run=command.run: run())
            games.addWidget(button, 1)
            self.game_buttons.append(button)
        layout.addLayout(games)

    def _add_desktop_controls(self, layout: QVBoxLayout) -> None:
        pet = self.pet
        layout.addWidget(label("桌面控制", "SectionTitle"))
        row = QHBoxLayout()
        self.visibility = QPushButton()
        self.visibility.clicked.connect(pet.toggle_visibility)
        self.pause = QPushButton()
        self.pause.clicked.connect(lambda: pet.set_paused(not pet.desktop.paused))
        self.lock = QPushButton()
        self.lock.clicked.connect(lambda: pet.set_locked(not pet.desktop.locked))
        self.more = QPushButton(icon("window"), "停靠")
        self.more.clicked.connect(self._more)
        for button in (self.visibility, self.pause, self.lock, self.more):
            row.addWidget(button, 1)
        layout.addLayout(row)

    def refresh(self) -> None:
        name = self.pet.settings.pet_name
        self.pet_label.setText(
            self.pet_label.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 116)
        )
        self.pet_label.setToolTip(name)
        visible = self.pet.isVisible()
        paused, locked = self.pet.desktop.paused, self.pet.desktop.locked
        self.visibility.setText("隐藏" if visible else "显示")
        self.visibility.setIcon(icon("hide" if visible else "show"))
        self.pause.setText("恢复" if paused else "暂停")
        self.pause.setIcon(icon("resume" if paused else "pause"))
        self.lock.setText("解锁" if locked else "锁定")
        self.lock.setIcon(icon("unlock" if locked else "lock"))
        bond = self.pet.bond
        self.save_warning.setVisible(bond.save_failed)
        self.mood_label.setText(f"心情 · {bond.mood_name}")
        self.satiety_label.setText(f"饱食度 · {bond.appetite}")
        self.satiety_bar.setValue(bond.satiety)
        self.satiety_value.setText(f"{bond.satiety} / 100")
        gain = min(ACTIVITIES["feed"].satiety, 100 - bond.satiety)
        self.feed_button.setToolTip("已经吃饱啦" if bond.full else f"喂一份正餐，饱食度 +{gain}")
        self.mood_value.setText(f"{bond.mood} / 100")
        self.closeness_value.setText(f"{bond.intimacy} / 100")
        self.mood_bar.setValue(bond.mood)
        self.closeness_bar.setValue(bond.intimacy)
        playing = self.pet.game_mode != "off"
        self.state_label.setText(
            "已隐藏"
            if not visible
            else "已暂停"
            if paused
            else "玩耍中"
            if playing
            else self.pet.state_label
        )
        self.portrait.update()
        self.stop.setVisible(playing)
        self.stop.setEnabled(playing)
        reason = self.pet.game_block_reason()
        self.games_title.setText(actions.game_title(reason))
        for button in self.game_buttons:
            button.setEnabled(not reason)
        self.more.setEnabled(not locked)

    def _more(self) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(STYLE)
        self.pet.add_placement_actions(menu)
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))
        menu.deleteLater()

    def showEvent(self, event) -> None:  # noqa: N802
        self.refresh()
        super().showEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        controls = self.pet.desktop_controls
        if not self.pet.isVisible() and (controls is None or not controls.tray.isVisible()):
            self.pet.show_pet()
        super().closeEvent(event)


class DesktopControls(QObject):
    def __init__(self, pet) -> None:
        super().__init__(pet)
        self.pet = pet
        self.panel = ControlDialog(pet)
        self.tray = QSystemTrayIcon(paw_icon(), self)
        self.tray.setToolTip("DeskPaw · 点击爪印打开快速控制")
        self.menu = QMenu()
        self.menu.setStyleSheet(STYLE)
        self.menu.aboutToShow.connect(self._populate)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._activated)
        self._populate()

    def start(self) -> None:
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
