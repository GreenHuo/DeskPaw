"""Two quick laps in the available desktop space, starting and ending at home."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from PySide6.QtCore import QPoint, QRect

from .constants import TIMED_TRANSITIONS
from .motion import BodyMotion, smoothstep, stride_motion


@dataclass(frozen=True)
class ZoomLoop:
    home: QPoint
    cx: float
    cy: float
    rx: float
    ry: float
    direction: int
    start: float

    @classmethod
    def fit(cls, home: QPoint, area: QRect, scale: int) -> ZoomLoop:
        """Fit the window's top-left corner into the usable range on this monitor."""
        rx = min(max(90, 2 * scale), (area.right() - area.left()) / 2)
        radius = min(max(36, 0.75 * scale), (area.bottom() - area.top()) / 2)
        cx = min(area.right() - rx, max(area.left() + rx, home.x()))
        direction = 1 if home.x() < area.center().x() else -1
        # A pet near a side starts partway around the oval, running inward.
        start = math.asin(direction * (home.x() - cx) / rx) if rx else 0.0
        ry = radius if home.y() >= area.center().y() else -radius
        cy = home.y() - ry * math.cos(start)
        cy = min(area.bottom() - radius, max(area.top() + radius, cy))
        return cls(home, cx, cy, rx, ry, direction, start)

    def sample(self, progress: float) -> tuple[QPoint, int, float]:
        """Position, horizontal facing and perspective size at a normalized time."""
        if progress <= 0 or progress >= 1:
            return self.home, self.direction, 1.0
        # Integrate a linear ramp in speed, keeping a steady pace between ramps.
        ramp = 0.12
        distance = (
            min(progress, ramp) ** 2 / (2 * ramp)
            + max(0, progress - ramp)
            - max(0, progress - (1 - ramp)) ** 2 / (2 * ramp)
        ) / (1 - ramp)
        angle = self.start + 2 * math.tau * distance
        x = self.cx + self.direction * self.rx * math.sin(angle)
        y = self.cy + self.ry * math.cos(angle)
        # A corner cannot lie on an inscribed oval. Join it smoothly on launch
        # and again at the finish, without flattening the far end of the run.
        weight = smoothstep(min(distance, 1 - distance) * 10)
        y = self.home.y() + (y - self.home.y()) * weight
        facing = self.direction if math.cos(angle) >= 0 else -self.direction
        depth = (self.cy + abs(self.ry) - y) / max(1, 2 * abs(self.ry))
        return QPoint(round(x), round(y)), facing, 1 - 0.16 * weight * depth


class ZoomiesMixin:
    """Keep the real window, its contact shadow and the running gait in sync."""

    def _start_zoomies(self) -> None:
        screen = self._screen().availableGeometry()
        area = screen.adjusted(0, 0, 1 - self.width(), 1 - self.normal_height)
        # An extra-small monitor may leave no travel on one or both axes.
        area.setRight(max(area.left(), area.right()))
        area.setBottom(max(area.top(), area.bottom()))
        self._zoomies_home = QPoint(
            max(area.left(), min(area.right(), self.x())),
            max(area.top(), min(area.bottom(), self.y())),
        )
        self._zoomies_rest_y = self._rest_y
        self._zoom_loop = ZoomLoop.fit(self._zoomies_home, area, self.settings.scale)
        self.direction = self._zoom_loop.direction
        self._zoom_size = 1.0
        self.walk_distance = 0.0

    def _advance_zoomies(self, now: float) -> None:
        progress = (now - self.state_since) / TIMED_TRANSITIONS["zoomies"][0]
        position, direction, size = self._zoom_loop.sample(progress)
        turning = direction != self.direction and progress < 1
        if turning:
            previous, motion, snapshot = self._transition_source(now)
            self.direction = direction
        dx, dy = position.x() - self.x(), position.y() - self.y()
        # Longer galloping strides than in the short fetch chase.
        self.walk_distance += 0.45 * math.hypot(dx, dy)
        self._zoom_size = size
        self._rest_y = self._zoomies_rest_y if progress >= 1 else position.y()
        self.move(position)
        if turning:
            self._begin_pose_transition(previous, motion, snapshot=snapshot, started=now)
            # Show the rump on the far turn, the face on the near turn.
            turn = self._pose_transition
            if dy < 0 and turn and turn.via is self.sit_pixmap and not self.back_pixmap.isNull():
                self._pose_transition = replace(turn, via=self.back_pixmap)

    def _zoomies_motion(self, now: float) -> BodyMotion:
        stride = stride_motion(
            self._run_phase(), self.settings.scale, self.direction, now, running=True
        )
        return stride.scaled(self._zoom_size, self._zoom_size)
