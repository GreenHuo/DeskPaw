"""Short, grounded walking cycle made from the original corgi artwork."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
    QTransform,
)


@dataclass(frozen=True)
class Leg:
    name: str
    shin: tuple[int, int, int, int]
    hip: tuple[int, int]
    paw: tuple[int, int]
    offset: float


# Shin bounds (left, top, right, ankle) on the supplied 1374 × 1145 artwork.
# The crop continues below the ankle to include the entire paw.
LEGS = (
    Leg("far_front", (200, 873, 446, 1000), (330, 910), (320, 1070), 0.5),
    Leg("near_front", (452, 873, 650, 1028), (535, 910), (520, 1100), 0.0),
    Leg("far_hind", (880, 853, 1075, 965), (965, 905), (945, 1030), 0.0),
    Leg("near_hind", (1075, 853, 1374, 1010), (1190, 910), (1215, 1080), 0.5),
)


def foot_motion(leg: Leg, phase: float) -> tuple[float, float, float, float, float]:
    """Return translation, rotation and paw coordinates for one stride phase.

    The stance half sweeps the paw backwards along the ground. During swing it
    travels forwards with at most 14 source pixels of lift (about 1–4 screen
    pixels across the supported scale range). Rotation is compensated at the paw.
    """
    angle = 2 * math.pi * (phase + leg.offset)
    stride = math.cos(angle)
    radians = math.radians(-6 * stride)
    dx = 28 * stride
    paw_x, paw_y = leg.paw
    hip_x, hip_y = leg.hip
    rotated_y = math.sin(radians) * (paw_x - hip_x) + math.cos(radians) * (paw_y - hip_y)
    delta_y = rotated_y - (paw_y - hip_y)
    lift = 14 * max(0, math.sin(angle))
    dy = -delta_y - lift
    rotated_x = math.cos(radians) * (paw_x - hip_x) - math.sin(radians) * (paw_y - hip_y)
    return dx, dy, math.degrees(radians), hip_x + rotated_x + dx, paw_y - lift


def running_foot_motion(leg: Leg, phase: float) -> tuple[float, float, float, float, float]:
    """Bound with the hind pair pushing off before the front pair reaches out."""
    # The slight delay between near and far paws keeps each pair readable in
    # the small desktop sprite. The larger forward reach and lift distinguish
    # fetching from the grounded walk without changing the dog's upper body.
    offsets = {
        "far_hind": 0.04,
        "near_hind": -0.04,
        "far_front": 0.49,
        "near_front": 0.57,
    }
    angle = 2 * math.pi * (phase + offsets[leg.name])
    stride = math.cos(angle)
    radians = math.radians(-14 * stride)
    dx = 62 * stride
    paw_x, paw_y = leg.paw
    hip_x, hip_y = leg.hip
    rotated_y = math.sin(radians) * (paw_x - hip_x) + math.cos(radians) * (paw_y - hip_y)
    lift = 54 * max(0, math.sin(angle))
    dy = (paw_y - hip_y) - rotated_y - lift
    rotated_x = math.cos(radians) * (paw_x - hip_x) - math.sin(radians) * (paw_y - hip_y)
    return dx, dy, math.degrees(radians), hip_x + rotated_x + dx, paw_y - lift


class WalkingGait:
    FRAME_COUNT = 24
    motion = staticmethod(foot_motion)

    def __init__(self, source: QPixmap, size: QSize) -> None:
        if source.isNull():
            raise ValueError("Walking source image is empty")
        self.source = source
        self.size = size
        self.frames = self._render_frames()

    def frame_at(self, phase: float) -> QPixmap:
        return self.frames[int(phase * self.FRAME_COUNT) % self.FRAME_COUNT]

    def _render_frames(self) -> tuple[QPixmap, ...]:
        source = self.source
        ratio_x, ratio_y = source.width() / 1374, source.height() / 1145

        # Feather along the chest, belly and rump separately so the stationary
        # coat covers the joints without leaving parts of the old legs behind.
        upper = QPixmap(source.size())
        upper.fill(Qt.GlobalColor.transparent)
        painter = QPainter(upper)
        painter.drawPixmap(0, 0, source)
        painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        painter.scale(ratio_x, ratio_y)
        for left, right, start, end in (
            (0, 410, 878, 910),
            (410, 850, 912, 940),
            (850, 1374, 873, 900),
        ):
            gradient = QLinearGradient(0, start, 0, end)
            gradient.setColorAt(0, QColor(0, 0, 0, 255))
            gradient.setColorAt(1, QColor(0, 0, 0, 0))
            painter.fillRect(QRectF(left, 0, right - left, 1145), gradient)
        painter.end()

        frames = []
        for index in range(self.FRAME_COUNT):
            image = QImage(self.size, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.scale(self.size.width() / 1374, self.size.height() / 1145)
            for leg in LEGS:
                _, _, angle, x, y = self.motion(leg, index / self.FRAME_COUNT)
                paw = QTransform().translate(x, y).rotate(angle).translate(-leg.paw[0], -leg.paw[1])
                left, top, right, ankle = leg.shin
                root = leg.hip[0]
                joint = paw.map(QPointF(root, ankle))

                # Keep the upper joint fixed. The shin's horizontal axis matches
                # the rigid paw, so their whole shared ankle edge stays together.
                shin = QTransform(
                    paw.m11(),
                    paw.m12(),
                    (joint.x() - root) / (ankle - top),
                    (joint.y() - top) / (ankle - top),
                    root,
                    top,
                ).translate(-root, -top)
                # Slight overlap prevents a transparent antialiasing seam.
                for transform, y1, y2 in ((shin, top, ankle + 3), (paw, ankle - 3, 1145)):
                    rect = QRectF(left, y1, right - left, y2 - y1)
                    crop = QRectF(
                        left * ratio_x,
                        y1 * ratio_y,
                        rect.width() * ratio_x,
                        rect.height() * ratio_y,
                    )
                    painter.save()
                    painter.setTransform(transform, True)
                    painter.drawPixmap(rect, source, crop)
                    painter.restore()
            painter.drawPixmap(QRectF(0, 0, 1374, 1145), upper, QRectF(upper.rect()))
            painter.end()
            frames.append(QPixmap.fromImage(image))
        return tuple(frames)


class RunningGait(WalkingGait):
    motion = staticmethod(running_foot_motion)
