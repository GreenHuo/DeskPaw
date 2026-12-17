"""Screen placement, visibility controls and native-window perching."""

from __future__ import annotations

import time

from PySide6.QtCore import QPoint, QSize
from PySide6.QtWidgets import QApplication

from deskpaw.platform.surfaces import WindowSurface


def snap_target(
    surfaces: list[WindowSurface], anchors: list[tuple[float, int]], width: int
) -> tuple[WindowSurface, float] | None:
    """Try the pointer before the paws. Occluded title bars cannot receive drops."""
    for x, y in anchors:
        for index, surface in enumerate(surfaces):
            rect = surface.rect
            if rect.width() < width or not rect.left() <= x <= rect.right():
                continue
            edge = QPoint(round(x), rect.top())
            if abs(y - edge.y()) > 40 or any(
                front.rect.contains(edge) for front in surfaces[:index]
            ):
                continue
            ratio = (x - width / 2 - rect.left()) / max(1, rect.width() - width)
            return surface, ratio
    return None


class PetPlacementMixin:
    """Internal behavior of PetWindow; state and Qt lifetime belong to the window."""

    def _init_placement(self) -> None:
        self.perch: WindowSurface | None = None
        self.perch_ratio = self.desktop.perch_ratio
        self.perch_overlap = 0
        self._rest_y: int | None = None
        self._position_ready = False
        self._hidden = False
        self.drop_from_y: int | None = None
        self.drop_started = 0.0
        self.drop_duration = 0.36

    def _screen(self):
        body_y = (
            self.normal_height // 2 if self.perch else self.pet_y + self.pet_pixmap.height() // 2
        )
        center = self.pos() + QPoint(self.width() // 2, body_y)
        return QApplication.screenAt(center) or QApplication.primaryScreen()

    def _floor_y(self) -> int:
        if self.perch is not None:
            return self._perch_position(self.perch).y()
        if self._rest_y is not None:
            return self._rest_y
        return self._screen().availableGeometry().bottom() - self.normal_height + 1

    def _sync_ground_span(self) -> None:
        """Keep the physical floor inside this same window during drag/drop."""
        height = self.normal_height + max(0, self._floor_y() - self.y())
        if self.height() != height:
            self.resize(self.width(), height)
        self._update_mask()

    def _find_perch(self, identifier: int, pid: int) -> WindowSurface | None:
        return next(
            (
                window
                for window in self.window_provider.windows()
                if window.identifier == identifier and window.pid == pid
            ),
            None,
        )

    def _place_initially(self) -> None:
        if not self.desktop.positioned:
            rect = QApplication.primaryScreen().availableGeometry()
            self.move(rect.right() - self.width() - 60, rect.bottom() - self.height() + 1)
            return
        self.move(self.desktop.restore(QApplication.screens(), self.size()))
        self._rest_y = self.y()
        if not self.desktop.perch_id:
            return
        self.perch = self._find_perch(self.desktop.perch_id, self.desktop.perch_pid)
        if self.perch is None:
            self._rest_y = None
            self.move(self.x(), self._floor_y())
            return
        self._resize_pet()
        self.move(self._perch_position(self.perch))
        self._set_state("perch")
        self._clear_pose_transition()

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if self._position_ready:
            self.position_timer.start(500)

    def _save_position(self) -> None:
        home = self._zoomies_home if self.state == "zoomies" else self.pos()
        self.desktop.capture(self._screen(), home, QSize(self.width(), self.normal_height))
        self.desktop.perch_id = self.perch.identifier if self.perch else 0
        self.desktop.perch_pid = self.perch.pid if self.perch else 0
        self.desktop.perch_ratio = self.perch_ratio
        try:
            self.desktop.save()
            self.setToolTip("DeskPaw 桌面柯基")
        except OSError:
            self.setToolTip("位置暂时无法保存，请检查 DeskPaw 配置目录的写入权限")

    def _screen_added(self, screen) -> None:
        screen.availableGeometryChanged.connect(self._screens_changed)
        self._screens_changed()

    def _screens_changed(self, *args) -> None:
        if not self._position_ready:
            return
        screens = QApplication.screens()
        if not screens:
            return
        if self.state == "zoomies":
            self._set_state("idle")
        self._cancel_game()
        self.drop_from_y = None
        self.dragging = False
        self._update_cursor()
        self.press_global = None
        self.roam_until = 0
        if self.perch is not None:
            self._follow_perch()
        elif not any(s.availableGeometry().contains(self.geometry()) for s in screens):
            self.move(self.desktop.restore(screens, QSize(self.width(), self.normal_height)))
            self._rest_y = self.y()
            self._sync_ground_span()
        self._save_position()

    def _stop_movement(self) -> None:
        if self.state == "zoomies":
            self._set_state("idle")
        self._cancel_game()
        self.drop_from_y = None
        self.dragging = False
        self.press_global = None
        if self.perch is None:
            self._rest_y = self.y()
        self._sync_ground_span()
        self._update_cursor()

    def hide_pet(self) -> None:
        self._stop_movement()
        # Pause and lock let _interact capture the walking frame before it clears roaming.
        self.roam_until = 0
        self._save_position()
        self._hidden = True
        self.tick_timer.stop()
        self.hide()
        if self.chat is not None:
            self.chat.hide()
        if self.desktop_controls is not None and not self.desktop_controls.tray.isVisible():
            self.desktop_controls.show_panel()
        self.controls_changed.emit()

    def show_pet(self) -> None:
        self._hidden = False
        self._update_cursor()
        self.last_tick_at = time.monotonic()
        self._follow_perch()
        self._interact("perch" if self.perch else "idle")
        self.show()
        self.raise_()
        self.tick_timer.start()
        self.controls_changed.emit()

    def toggle_visibility(self) -> None:
        self.hide_pet() if self.isVisible() else self.show_pet()

    def set_paused(self, paused: bool) -> None:
        self.desktop.paused = paused
        self._stop_movement()
        self._interact("perch" if self.perch else "idle")
        self.say("活动已暂停。" if paused else "我回来啦，继续陪你！")
        self._save_position()
        self.controls_changed.emit()

    def set_locked(self, locked: bool) -> None:
        self.desktop.locked = locked
        if locked:
            self._stop_movement()
            self._interact("perch" if self.perch else "idle")
        else:
            self._update_cursor()
        self.say("位置已锁定。" if locked else "现在可以拖动我啦！")
        self._save_position()
        self.controls_changed.emit()

    def _peek_width(self) -> int:
        return max(72, self.pose_bounds[self.peek_pixmap.cacheKey()].width() + 24)

    def available_perches(self) -> list[WindowSurface]:
        width = self._peek_width()
        return [
            surface for surface in self.window_provider.windows() if surface.rect.width() >= width
        ]

    def can_return_to_desktop(self) -> bool:
        return not self.desktop.locked and (self.perch is not None or self._rest_y is not None)

    def _perch_position(self, surface: WindowSurface) -> QPoint:
        screen = QApplication.screenAt(surface.rect.center()) or self._screen()
        available = screen.availableGeometry()
        x = surface.rect.left() + round(
            self.perch_ratio * max(0, surface.rect.width() - self.width())
        )
        x = max(available.left(), min(available.right() - self.width() + 1, x))
        y = max(
            available.top(),
            surface.rect.top() + self.floor_padding + self.perch_overlap - self.normal_height,
        )
        y = min(available.bottom() - self.normal_height + 1, y)
        return QPoint(x, y)

    def perch_on(self, surface: WindowSurface, ratio: float | None = None) -> None:
        if self.desktop.locked:
            self.say("先解锁位置，再选择窗口吧。")
            return
        self._cancel_game()
        self.drop_from_y = None
        self.roam_until = 0
        self._rest_y = None
        self.perch = surface
        if ratio is not None:
            self.perch_ratio = max(0, min(1, ratio))
        self._resize_pet()
        self.move(self._perch_position(surface))
        self._sync_ground_span()
        self._interact("perch")
        self._clear_pose_transition()
        self._save_position()
        self.controls_changed.emit()

    def _leave_perch(self, to_desktop: bool = True) -> None:
        foot = self.y() + self.normal_height
        center_x = self.x() + self.width() // 2
        self.perch = None
        self._rest_y = None
        self._resize_pet()
        self.move(
            self.x() if to_desktop else center_x - self.width() // 2,
            self._floor_y() if to_desktop else foot - self.normal_height,
        )
        self._sync_ground_span()
        self._set_state("idle")
        self.controls_changed.emit()

    def return_to_desktop(self) -> None:
        if self.desktop.locked:
            self.say("先解锁位置，就能回到桌面啦。")
            return
        self._cancel_game()
        self._leave_perch()
        self._interact("idle")
        self._save_position()

    def _follow_perch(self) -> None:
        if self.perch is None or self._hidden or self.dragging:
            return
        surface = self._find_perch(self.perch.identifier, self.perch.pid)
        if surface is None:
            self._leave_perch()
            self._interact("idle")
            self._save_position()
            return
        self.perch = surface
        self.move(self._perch_position(surface))

    def _advance_drop(self, now: float) -> None:
        if self.drop_from_y is None:
            return
        progress = min(1.0, (now - self.drop_started) / self.drop_duration)
        eased = progress**2
        floor = self._floor_y()
        self.move(self.x(), round(self.drop_from_y + (floor - self.drop_from_y) * eased))
        self._sync_ground_span()
        if progress >= 1:
            self.drop_from_y = None
            if self.state == "tumble":
                self._set_state("dizzy")
                self._landing_impact(1.6)
                self.say("晕乎乎…", 1.2)
            else:
                self._set_state("idle")
                self._landing_impact()

    def _finish_drag(self, release_point: QPoint | None = None) -> None:
        self.dragging = False
        self._update_cursor()
        if self.desktop.locked:
            return
        anchors = [(release_point.x(), release_point.y())] if release_point is not None else []
        anchors.append(
            (self.x() + self.width() / 2, self.y() + self.normal_height - self.floor_padding)
        )
        target = snap_target(self.window_provider.windows(), anchors, self._peek_width())
        if target is not None:
            self.perch_on(*target)
            return
        bounds = self._screen().availableGeometry()
        position = QPoint(
            max(bounds.left(), min(bounds.right() - self.width() + 1, self.x())),
            max(bounds.top(), min(bounds.bottom() - self.normal_height + 1, self.y())),
        )
        self.drop_from_y = None
        self._rest_y = position.y()
        self.move(position)
        self._sync_ground_span()
        self._interact("idle")
        self._squash = (time.monotonic(), 0.08, 0.28, "y")
        self.say("就在这里陪你。", 1.4)
        self.position_timer.stop()
        self._save_position()
