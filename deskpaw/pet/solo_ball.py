"""A short paw juggling routine, drawn entirely inside the pet's window."""

from __future__ import annotations

import math
from itertools import pairwise
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient

from .constants import TIMED_TRANSITIONS
from .motion import BodyMotion, smoothstep

# At 100% the raised pads of corgi-paw.png are 120 px left of the pet's
# centre and span heights 76–110 above the floor. First toss the ball from
# the toes, then tap it twice from above as the bounces lose energy.
_RADIUS = 22
_GRAVITY = 1040  # design pixels per second squared
_END = TIMED_TRANSITIONS["solo_ball"][0]
_TOSSES = (0.38, 1.10, 1.92)
_TAPS = (2.84, 3.15)
_CONTACTS = (
    (_TOSSES[0], -125, 126),
    (_TOSSES[1], -116, 126),
    (_TOSSES[2], -128, 126),
    (2.68, -122, _RADIUS),
    (_TAPS[0], -119, 54),
    (2.97, -115, _RADIUS),
    (_TAPS[1], -109, 49),
    (3.28, -104, _RADIUS),
    (3.64, -86, _RADIUS),
    (3.82, -77, _RADIUS),
    (3.91, -73, _RADIUS),
    (_END, -69, _RADIUS),
)
# Each floor impact compresses the ball in proportion to its arrival speed.
_LANDINGS = tuple(
    (end, (h0 - h1) / (end - start) + 0.5 * _GRAVITY * (end - start))
    for (start, _, h0), (end, _, h1) in pairwise(_CONTACTS[:-1])
    if h1 == _RADIUS
)


def _pulse(time: float, half_width: float) -> float:
    return smoothstep(1 - abs(time) / half_width)


def _catch(elapsed: float) -> float:
    return sum(_pulse(elapsed - t, 0.16) for t in _TOSSES)


def solo_ball_motion(elapsed: float, scale: int) -> BodyMotion:
    """Flex the shoulder to catch the ball, then press through each low tap."""
    tap = sum(_pulse(elapsed - t - 0.035, 0.14) for t in _TAPS)
    dip = _catch(elapsed) + tap
    lift = sum(_pulse(elapsed - t - 0.22, 0.16) for t in _TOSSES)
    return BodyMotion(
        -4.3 * dip + 0.9 * lift,
        -3 * dip * scale / 100,
        1 + 0.012 * dip,
        1 - 0.05 * dip + 0.004 * lift,
    )


class BallPose(NamedTuple):
    x: float
    height: float
    angle: float
    squash: float
    opacity: float


def ball_pose(elapsed: float) -> BallPose:
    """Sample ballistic arcs at absolute time, even when the event loop skips frames."""
    elapsed = min(_END, max(0, elapsed))
    x, height = _CONTACTS[0][1:]
    for (start, x0, h0), (end, x1, h1) in pairwise(_CONTACTS):
        if not start <= elapsed <= end:
            continue
        t = elapsed - start
        duration = end - start
        phase = t / duration
        if end == _END:
            # Roll to a stop after the last bounce.
            x, height = x1 - (x1 - x0) * (1 - phase) ** 2, _RADIUS
        else:
            x = x0 + (x1 - x0) * phase
            height = h0 + (h1 - h0) * phase + 0.5 * _GRAVITY * t * (duration - t)
        break

    catch = _catch(elapsed)
    # Flatten briefly on impact without lifting the underside off the floor.
    impact = max(_pulse(elapsed - t, 0.05) * speed for t, speed in _LANDINGS)
    squeeze = 0.15 * impact / _LANDINGS[0][1]
    squash = 0.06 * catch + squeeze
    height -= 10 * catch + _RADIUS * squeeze
    angle = 230 * min(elapsed, _TOSSES[-1]) + math.degrees(x / _RADIUS)
    opacity = smoothstep((elapsed - 0.19) / 0.16) * smoothstep((_END - elapsed) / 0.23)
    return BallPose(x, height, angle, squash, opacity)


def paint_solo_ball(
    painter: QPainter, elapsed: float, scale: int, center_x: float, floor_y: float
) -> None:
    ball = ball_pose(elapsed)
    if not ball.opacity:
        return
    painter.save()
    painter.translate(center_x, floor_y)
    painter.scale(scale / 100, scale / 100)
    painter.translate(ball.x, 0)
    painter.setOpacity(painter.opacity() * ball.opacity)
    painter.setPen(Qt.PenStyle.NoPen)
    proximity = min(1, _RADIUS / ball.height)
    painter.setBrush(QColor(53, 41, 29, round(70 * proximity)))
    painter.drawEllipse(QPointF(), 12 + 9 * proximity, 3)

    painter.translate(0, -ball.height)
    painter.scale(1 + 0.6 * ball.squash, 1 - ball.squash)
    rubber = QRadialGradient(-8, -10, 33)
    rubber.setColorAt(0, QColor("#a6f7f1"))
    rubber.setColorAt(0.45, QColor("#2ac6c5"))
    rubber.setColorAt(0.83, QColor("#087e94"))
    rubber.setColorAt(1, QColor("#125a79"))
    painter.setBrush(rubber)
    painter.setPen(QPen(QColor("#15566f"), 1.4))
    painter.drawEllipse(QPointF(), _RADIUS - 0.7, _RADIUS - 0.7)
    # Only the seams spin. Keep the highlight on the studio light side.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 165))
    painter.drawEllipse(QRectF(-11, -15, 8, 4))
    painter.rotate(ball.angle)
    painter.setPen(QPen(QColor("#fffbda"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for sign in (-1, 1):
        seam = QPainterPath(QPointF(13 * sign, -15))
        seam.cubicTo(3 * sign, -9, 3 * sign, 9, 13 * sign, 15)
        painter.drawPath(seam)
    painter.restore()
