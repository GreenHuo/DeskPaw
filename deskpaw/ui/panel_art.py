"""Static artwork for the pet management panel, drawn at high DPI."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from .theme import icon


def meadow(width: int, height: int) -> QPixmap:
    """Leave the centre and the top bar clear for the live pet and its name."""
    canvas = QPixmap(width * 2, height * 2)
    canvas.setDevicePixelRatio(2)
    with QPainter(canvas) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        sky = QLinearGradient(0, 0, 0, height * 0.7)
        sky.setColorAt(0, QColor("#fdf4e7"))
        sky.setColorAt(1, QColor("#ffefd1"))
        p.fillRect(canvas.rect(), sky)
        p.setBrush(QColor("#ffdb94"))
        p.drawEllipse(QPointF(width - 89, 94), 23, 23)
        p.setBrush(QColor("#fffcf6"))
        for x, y, scale in ((62, 93, 1.0), (width - 60, 109, 0.7)):
            p.save()
            p.translate(x, y)
            p.scale(scale, scale)
            for rect in ((-40, -8, 80, 14), (-29, -18, 26, 22), (-12, -26, 36, 31)):
                p.drawRoundedRect(QRectF(*rect), 18, 18)
            p.restore()

        for color, start, mid, end in (
            ("#f3dfae", 156, 111, 150),
            ("#d6dfb6", 144, 184, 121),
            ("#c2d5a5", 125, 188, 172),
            ("#e5ebca", 173, 152, 169),
        ):
            hill = QPainterPath(QPointF(0, start))
            hill.cubicTo(width * 0.36, mid, width * 0.64, mid, width, end)
            hill.lineTo(width, height)
            hill.lineTo(0, height)
            hill.closeSubpath()
            p.fillPath(hill, QColor(color))

        for x, y, size in ((35, 183, 4), (76, 199, 3), (width - 55, 186, 4), (width - 35, 178, 3)):
            p.setPen(QPen(QColor("#a4b87f"), 1.5))
            p.drawLine(QPointF(x, y), QPointF(x, y + size * 2.5))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#fffef7"))
            for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                p.drawEllipse(QPointF(x + dx * size, y + dy * size), size * 0.8, size * 0.8)
            p.setBrush(QColor("#efb457"))
            p.drawEllipse(QPointF(x, y), size * 0.65, size * 0.65)
    return canvas


@lru_cache(maxsize=32)
def action_icon(symbol: str) -> QIcon:
    """Give the panel shortcuts a common size without changing menu icons."""
    fill, stroke = {
        "chat": ("#b95324", "#ffffff"),
        "feed": ("#fff0d9", "#a45621"),
        "paw": ("#f9e6db", "#a34a23"),
        "sleep": ("#eceaf9", "#67569c"),
        "levitate": ("#efeafc", "#7252c3"),
        "meteor": ("#fff0d9", "#a05b18"),
        "bloom": ("#fbe5ed", "#ae3b68"),
        "ball": ("#ffebd5", "#bd5726"),
        "frisbee": ("#e2f2f4", "#227c84"),
        "light": ("#fff1c9", "#a06b12"),
        "snack": ("#fce6e6", "#b35257"),
        "gomoku": ("#e8e7f9", "#645497"),
    }.get(symbol, ("#f3eee8", "#76513a"))
    surface = QPixmap(96, 96)
    surface.setDevicePixelRatio(2)
    surface.fill(Qt.GlobalColor.transparent)
    with QPainter(surface) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(fill))
        p.drawEllipse(QRectF(2, 0, 44, 44))
        icon(symbol, stroke, 24).paint(p, 12, 10, 24, 24)
    return QIcon(surface)


def play_icon(frame: QPixmap) -> QIcon:
    """Use an actual action frame for each of the six solo activities."""
    surface = QPixmap(112, 96)
    surface.setDevicePixelRatio(2)
    surface.fill(Qt.GlobalColor.transparent)
    thumb = frame.scaled(
        108, 84, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    thumb.setDevicePixelRatio(2)
    with QPainter(surface) as p:
        p.drawPixmap(QPointF(28 - thumb.width() / 4, 44 - thumb.height() / 2), thumb)
    return QIcon(surface)
