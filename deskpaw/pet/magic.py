"""Two-pass spell artwork in pet-local coordinates. The paws are at (0, 0)."""

from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from .effects import symbol_path
from .motion import smoothstep

TAU = math.tau


def _color(tint: str, alpha: float) -> QColor:
    color = QColor(tint)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


def _glow(p: QPainter, x: float, y: float, radius: float, tint: str) -> None:
    gradient = QRadialGradient(x, y, radius)
    gradient.setColorAt(0, _color(tint, 0.84))
    gradient.setColorAt(0.42, _color(tint, 0.39))
    gradient.setColorAt(1, _color(tint, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(gradient)
    p.drawEllipse(QPointF(x, y), radius, radius)


@lru_cache(maxsize=2)
def _star_path(five_points: bool) -> QPainterPath:
    return symbol_path("star" if five_points else "sparkle")


def _star(
    p: QPainter, x: float, y: float, size: float, tint: str, angle: float = 0, *, five: bool = False
) -> None:
    if size < 0.5:
        return
    p.save()
    _glow(p, x, y, size * 2, tint)
    p.translate(x, y)
    p.rotate(angle)
    p.scale(size, size)
    rim = QPen(QColor(tint), 0.22)
    rim.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(rim)
    p.setBrush(QColor("#fffcd9" if five else "#ffffff"))
    p.drawPath(_star_path(five))
    p.restore()


def _circle(p: QPainter, t: float) -> None:
    """Expand a rotating seal on the floor, seen in perspective."""
    radius = smoothstep(t / 0.2) * smoothstep((1 - t) / 0.18)
    if not radius:
        return
    p.save()
    p.translate(0, -28 * radius)
    p.scale(radius, 0.18 * radius)
    _glow(p, 0, 0, 166, "#7454ff")
    p.rotate(t * 115)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for r, width, color in [
        (137, 9, "#8154f9"),
        (137, 3, "#fff4ff"),
        (123, 4, "#acdeff"),
        (96, 3, "#ffffff"),
    ]:
        p.setPen(QPen(QColor(color), width))
        p.drawEllipse(QPointF(), r, r)
    p.setPen(QPen(QColor("#ccafff"), 3))
    for _ in range(8):
        p.drawLine(QPointF(0, -122), QPointF(122, 0))
        p.rotate(45)
    p.restore()
    for i in range(8):
        angle = i * TAU / 8 + math.radians(115 * t)
        _star(
            p,
            radius * 137 * math.cos(angle),
            radius * (-28 + 24.66 * math.sin(angle)),
            radius * (8 if i % 2 else 5),
            "#9171ff" if i % 2 else "#6edfff",
        )


def _levitate(p: QPainter, t: float, lift: float, front: bool) -> None:
    if not front:
        _circle(p, t)
        _glow(p, 0, -135 - lift, 158, "#855bff")
        # Points of light rise from the seal at different speeds.
        for i in range(22):
            age = (0.618 * i + t * (1.6 + i % 3 * 0.34)) % 1
            x = (-1 if i % 2 else 1) * (73 + (i * 37) % 64 + 10 * math.sin(age * TAU + i))
            y = -22 - age * (246 + i % 5 * 17)
            _star(
                p,
                x,
                y,
                (4 + i % 4 * 2) * math.sin(math.pi * age),
                ("#9d6bff", "#59d7ff", "#ffaaca")[i % 3],
                60 * age,
            )
    # A tilted orbit. Split the arc at the two crossings of the pet's plane.
    p.save()
    p.translate(0, -92 - lift)
    p.rotate(-14)
    p.setBrush(Qt.BrushStyle.NoBrush)
    arc = QRectF(-129, -36, 258, 72)
    for width, tint, alpha in [(12, "#7b51ec", 0.23), (5, "#9164ff", 0.78), (2, "#f9f5ff", 1)]:
        p.setPen(QPen(_color(tint, alpha), width))
        p.drawArc(arc, (180 if front else 0) * 16, 180 * 16)
    for i in range(3):
        angle = TAU * (t * 1.65 + i / 3)
        if (math.sin(angle) > 0) == front:
            _star(
                p,
                129 * math.cos(angle),
                36 * math.sin(angle),
                15 if i == 0 else 10,
                ("#ffb942", "#49c9ff", "#fd9ad9")[i],
                angle * 25,
                five=i == 0,
            )
    p.restore()


def _meteor(p: QPainter, t: float, front: bool) -> None:
    if front:
        return
    # The constellation lights from left to right above the ears.
    sky = (
        (-140, -161),
        (-124, -242),
        (-80, -303),
        (-19, -283),
        (39, -327),
        (108, -306),
        (138, -229),
    )
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i, (x, y) in enumerate(sky):
        progress = smoothstep((t - i * 0.056) / 0.11)
        if i:
            a, b = sky[i - 1]
            end = QPointF(a + (x - a) * progress, b + (y - b) * progress)
            p.setPen(QPen(_color("#5d75d9", 0.48), 4))
            p.drawLine(QPointF(a, b), end)
            p.setPen(QPen(QColor("#fff3b1"), 1.6))
            p.drawLine(QPointF(a, b), end)
        _star(p, x, y, progress * (7 + 2.5 * math.sin(t * TAU * 3 + i)), "#ffad32")
    for i, (start, x0, y0, x1, y1, size) in enumerate(
        (
            (0.03, 24, -352, -137, -95, 15),
            (0.16, 143, -336, -104, -200, 12),
            (0.31, 132, -320, -114, -155, 25),
            (0.41, 156, -258, 68, -37, 16),
            (0.55, 105, -347, -99, -258, 13),
            (0.59, 158, -201, 108, -58, 12),
        )
    ):
        u = (t - start) / 0.36
        if not 0 < u < 1:
            continue
        tint = ("#ffad31", "#9083ff", "#ffb029", "#68ceff")[i % 4]
        x, y = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
        p.save()
        p.setOpacity(p.opacity() * smoothstep(u / 0.15) * smoothstep((1 - u) / 0.32))
        p.translate(x, y)
        p.rotate(math.degrees(math.atan2(y0 - y1, x0 - x1)))
        length = min(math.hypot(x1 - x0, y1 - y0) * u, 6.4 * size)
        trail = QLinearGradient(0, 0, length, 0)
        trail.setColorAt(0, QColor("#fff8b8"))
        trail.setColorAt(0.35, _color(tint, 0.96))
        trail.setColorAt(1, _color(tint, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(trail)
        path = QPainterPath()
        path.moveTo(0, -size * 0.45)
        path.lineTo(length, 0)
        path.lineTo(0, size * 0.45)
        p.drawPath(path)
        p.setPen(QPen(trail, 1.8))
        for sign in (-1, 1):
            p.drawLine(QPointF(0, sign * size * 0.64), QPointF(length * 0.8, sign * size * 0.32))
        _star(p, 0, 0, size, tint, 140 * u, five=True)
        p.restore()
    # A large wish star hangs above the gaze, then bursts into little rays.
    wish = smoothstep((t - 0.31) / 0.18) * smoothstep((0.84 - t) / 0.12)
    _star(p, -104, -273, 26 * wish, "#ffad31", t * 65, five=True)
    burst = (t - 0.68) / 0.29
    if 0 < burst < 1:
        for i in range(10):
            angle = TAU * i / 10
            radius = 59 * (1 - (1 - burst) ** 2)
            _star(
                p,
                -104 + radius * math.cos(angle),
                -273 + radius * math.sin(angle),
                9 * math.sin(math.pi * burst),
                "#ffb432",
                i * 15,
            )


def _flower(p: QPainter, size: float, color: str, turn: float) -> None:
    p.save()
    p.rotate(turn)
    _glow(p, 0, 0, size * 1.7, color)
    p.setBrush(QColor(color))
    p.setPen(QPen(QColor("#fff3da"), 1.6))
    for _ in range(5):
        p.drawEllipse(QRectF(-size * 0.36, -size, size * 0.72, size * 0.84))
        p.rotate(72)
    p.setBrush(QColor("#ffb52e"))
    p.drawEllipse(QPointF(), size * 0.31, size * 0.31)
    p.restore()


def _bloom(p: QPainter, t: float, front: bool) -> None:
    if not front:
        _glow(p, 0, -115, 124, "#ff8ab5")
    else:
        # Gather light at the raised paw, then send it down into the flower bed.
        pulse = smoothstep((t - 0.09) / 0.12) * smoothstep((0.46 - t) / 0.12)
        drop = smoothstep((t - 0.27) / 0.18)
        _star(p, -123 + drop * 16, -108 + drop * 86, 23 * pulse, "#ff639e", 200 * t)
    colors = ("#ff689e", "#ffa775", "#ff93c1", "#b790ff")
    for i, (x, height, size) in enumerate(
        (
            (-141, 91, 24),
            (-105, 56, 17),
            (-70, 31, 20),
            (-17, 48, 21),
            (32, 26, 15),
            (79, 50, 22),
            (139, 109, 24),
            (115, 32, 18),
            (123, 160, 19),
            (-135, 140, 15),
        )
    ):
        if (i not in (6, 8, 9)) != front:
            continue
        growth = smoothstep((t - 0.31 - i * 0.026) / 0.17)
        if not growth:
            continue
        sway = math.sin(t * TAU * 3 + i) * 5
        bend = (12 if i % 2 else -12) + sway
        y = -height * growth
        p.save()
        p.translate(x - bend + sway, -2)
        stem = QPainterPath()
        stem.moveTo(0, 0)
        stem.quadTo(-sway, 0.55 * y, bend * growth, y)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#439975"), 3.4))
        p.drawPath(stem)
        for sign in (-1, 1):
            p.save()
            p.translate(stem.pointAtPercent(0.36 + sign * 0.12))
            p.scale(sign * growth, growth)
            p.rotate(-33)
            p.setBrush(QColor("#6dd19a" if sign > 0 else "#42bc91"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(0, -5, 21, 10))
            p.restore()
        p.translate(bend * growth, y)
        opening = smoothstep((growth - 0.36) / 0.64)
        if opening:
            _flower(p, size * opening, colors[i % 4], sway * 3 + 60 * (1 - opening))
        p.restore()
    # Swirling petals alternate in front of and behind the ears.
    for i in range(22):
        u = (t - 0.18 - (i * 0.237) % 0.37) / 0.55
        if not 0 < u < 1:
            continue
        angle = i * 2.4 + u * 5.5
        x = 145 * math.cos(angle)
        y = -42 - u * (195 + (i * 23) % 110) + 16 * math.sin(angle)
        if (math.sin(angle) > 0 and (abs(x) > 78 or y > -112)) != front:
            continue
        p.save()
        p.translate(x, y)
        p.rotate(320 * u + 31 * i)
        s = math.sin(math.pi * u)
        p.scale(s, s * (0.45 + 0.55 * abs(math.sin(angle * 2))))
        p.setPen(QPen(QColor("#ffe1ec"), 1))
        p.setBrush(QColor(colors[i % 4]))
        p.drawEllipse(QRectF(-9, -4, 18, 8))
        p.restore()
        if i % 3 == 0:
            _star(p, x + 8, y - 16, 7 * s, "#ffbe42")


def paint_spell(p: QPainter, spell: str, t: float, lift: float, *, front: bool) -> None:
    """Draw one depth layer. Sampling by phase keeps the portrait and desktop in sync."""
    opacity = smoothstep(t / 0.14) * smoothstep((1 - t) / 0.14)
    if not opacity:
        return
    p.save()
    p.setOpacity(p.opacity() * opacity)
    if spell == "levitate":
        _levitate(p, t, lift, front)
    elif spell == "meteor":
        _meteor(p, t, front)
    elif spell == "bloom":
        _bloom(p, t, front)
    p.restore()
