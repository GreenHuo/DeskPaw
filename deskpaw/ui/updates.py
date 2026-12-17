"""A non-modal Windows update window. Only the user can start installation."""

from __future__ import annotations

import threading
from pathlib import Path
from queue import Empty, SimpleQueue

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
)

from deskpaw import __version__
from deskpaw.platform.windows_update import clear_old_installers, launch_update, new_installer_path
from deskpaw.services.updates import (
    Release,
    UpdateCancelled,
    UpdateError,
    check_for_update,
    download_update,
)

from .theme import STYLE, label


def _work(release: Release | None, events: SimpleQueue, cancel: threading.Event) -> None:
    """No Qt objects in the network thread, including when the app exits offline."""
    try:
        if release is None:
            events.put(check_for_update(__version__))
        else:
            path = new_installer_path()
            download_update(release, path, events.put, cancel.is_set)
            events.put(path)
    except UpdateError as exc:
        events.put(exc)
    except Exception:
        events.put(UpdateError("更新失败，请检查网络与磁盘空间后重试。"))


class UpdateDialog(QDialog):
    def __init__(self, pet, tray: QSystemTrayIcon) -> None:
        super().__init__()
        self.pet, self.tray = pet, tray
        self.release: Release | None = None
        self.installer: Path | None = None
        self.events = SimpleQueue()
        self.cancel = threading.Event()
        self.daily = QTimer(self)
        self.daily.timeout.connect(self._automatic)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self._poll)
        self.tray.messageClicked.connect(self._notification_clicked)
        self.setWindowTitle("DeskPaw · 软件更新")
        self.setStyleSheet(STYLE)
        self.setFixedWidth(406)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 20)
        layout.setSpacing(12)
        self.title = label("检查更新", "Title")
        self.info = label("")
        self.info.setWordWrap(True)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setAccessibleName("更新内容")
        self.notes.setFixedHeight(128)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        for item in (
            self.title,
            label(f"当前版本  v{__version__}   ·   Windows x64"),
            self.notes,
            self.info,
            self.progress,
        ):
            layout.addWidget(item)
        row = QHBoxLayout()
        self.later = QPushButton("稍后")
        self.later.clicked.connect(self.reject)
        self.action = QPushButton()
        self.action.setAutoDefault(False)
        self.action.setObjectName("Primary")
        self.action.clicked.connect(self._act)
        row.addStretch()
        row.addWidget(self.later)
        row.addWidget(self.action)
        layout.addLayout(row)
        self.notes.hide()
        self.progress.hide()

    def start(self) -> None:
        clear_old_installers()
        QApplication.instance().aboutToQuit.connect(self.cancel.set)
        self.daily.start(15_000)

    def _automatic(self) -> None:
        self.daily.start(24 * 60 * 60 * 1000)
        if (
            self.pet.settings.check_updates
            and not self.isVisible()
            and not self.poll.isActive()
            and not self.installer
        ):
            self._begin()

    def menu_title(self) -> str:
        if self.installer:
            return "重启并更新…"
        if self.poll.isActive():
            return "正在下载更新…" if self.release else "正在检查更新…"
        return f"发现新版 v{self.release.version}" if self.release else "检查更新…"

    def show_status(self) -> None:
        self.tray.setProperty("notificationKind", None)
        if not self.poll.isActive() and self.release is None:
            self._begin()
        self.show()
        self.raise_()
        self.activateWindow()

    def _begin(self, release: Release | None = None) -> None:
        if self.poll.isActive():
            return
        self.release = release
        self.cancel.clear()
        self.later.setText("后台运行")
        self.action.setVisible(release is not None)
        self.action.setEnabled(True)
        self.action.setText("取消下载")
        self.progress.setVisible(release is not None)
        self.progress.setValue(0)
        if not release:
            self.title.setText("正在检查更新")
            self.notes.hide()
            self.info.setText("正在查询 GitHub 上的 DeskPaw 正式版…")
        else:
            self.title.setText(f"正在下载 v{release.version}")
            self.info.setText("正在准备下载…")
        self.adjustSize()
        self.poll.start(100)
        threading.Thread(
            target=_work, args=(release, self.events, self.cancel), daemon=True
        ).start()

    def _poll(self) -> None:
        while True:
            try:
                result = self.events.get_nowait()
            except Empty:
                return
            if isinstance(result, int):
                self.progress.setValue(result)
                self.info.setText(f"正在下载  {result}%" if result < 100 else "已校验安装包")
                continue
            self.poll.stop()
            self._finish(result)
            return

    def _finish(self, result: Release | Path | UpdateError | None) -> None:
        self.progress.hide()
        self.later.setText("稍后")
        self.action.show()
        self.action.setEnabled(True)
        if self.cancel.is_set() or isinstance(result, UpdateCancelled):
            self.title.setText("下载已取消")
            self.info.setText("已取消下载，当前版本未变。")
            self.action.setText("重新下载")
        elif isinstance(result, UpdateError):
            self.title.setText("暂时无法更新")
            self.info.setText(str(result))
            self.action.setText("重试")
        elif isinstance(result, Release):
            self.release = result
            self.title.setText(f"发现新版 v{result.version}")
            self.notes.setPlainText(result.notes[:4000])
            self.notes.setVisible(bool(result.notes))
            self.info.setText(f"下载约 {result.size / 1024**2:.1f} MB。下载后由你决定何时重启。")
            self.action.setText("下载更新")
            if self.pet.settings.check_updates:
                self._notify("点击查看更新内容，或稍后右键小八查看。")
        elif isinstance(result, Path):
            self.installer = result
            self.title.setText("更新已就绪")
            self.info.setText("安装会重启小八。设置和养成数据将保留，当前聊天会结束。")
            self.action.setText("重启并更新")
            self._notify("下载已完成，点击查看并决定是否重启小八。")
        else:
            self.title.setText("暂无新版本")
            self.info.setText("没有发现比当前版本更新的正式版。")
            self.action.hide()
            self.later.setText("完成")
        self.adjustSize()

    def _notification_clicked(self) -> None:
        # Rest reminders share this tray icon.
        if self.tray.property("notificationKind") == "update":
            self.show_status()

    def _notify(self, message: str) -> None:
        if self.isVisible():
            return
        if self.tray.isVisible() and self.tray.supportsMessages():
            self.tray.setProperty("notificationKind", "update")
            self.tray.showMessage(f"DeskPaw · {self.title.text()}", message)
        elif self.pet.isVisible():
            self.pet.say("有更新啦，右键看看吧！")

    def _act(self) -> None:
        if self.poll.isActive():
            self.cancel.set()
            self.action.setEnabled(False)
            self.info.setText("正在取消下载…")
        elif self.installer is None:
            self._begin(self.release)
        else:
            self._install()

    def _install(self) -> None:
        chat = self.pet.chat
        if chat and (chat.worker is not None or chat.input.toPlainText().strip()):
            self.info.setText("请等聊天完成并处理未发送的内容，再重启更新。")
            return
        if self.pet.game_mode != "off":
            self.info.setText("请先结束小游戏，再重启更新。")
            return
        self.action.setEnabled(False)
        try:
            launch_update(self.installer, self.release)
        except (UpdateError, OSError) as exc:
            self.installer = None
            message = str(exc) if isinstance(exc, UpdateError) else "无法启动安装程序，请重新下载。"
            self._finish(UpdateError(message))
            return
        QApplication.instance().quit()
