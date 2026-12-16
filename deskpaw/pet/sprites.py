"""Load source images once and build all scale-dependent frames together."""

from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QPixmap, QRegion

from deskpaw.core.resources import asset_path

from .constants import POSES
from .gait import RunningGait, WalkingGait


class Sprite(NamedTuple):
    filename: str
    family: str
    required: bool = False


SPRITES = {
    "pet": Sprite("corgi.png", "stand", True),
    "run": Sprite("corgi-run-facing.png", "run", True),
    "peek": Sprite("corgi-peek.png", "peek", True),
    "sleep": Sprite("corgi-sleep.png", "lie"),
    "back": Sprite("corgi-back.png", "back"),
    "lift": Sprite("corgi-lift.png", "air"),
    "lift_b": Sprite("corgi-lift-b.png", "air"),
    "paw": Sprite("corgi-paw.png", "stand"),
    "happy": Sprite("corgi-happy.png", "stand"),
    "yawn": Sprite("corgi-yawn.png", "stand"),
    "side_sit": Sprite("corgi-sit.png", "side_sit"),
    "sit": Sprite("corgi-sit-front.png", "sit"),
    "sit_blink": Sprite("corgi-sit-front-blink.png", "sit"),
    "sit_look": Sprite("corgi-sit-front-look.png", "sit"),
    "sit_scratch": Sprite("corgi-sit-front-scratch.png", "sit"),
}


def load_sprites() -> dict[str, QPixmap]:
    sources = {}
    for name, spec in SPRITES.items():
        path = asset_path(spec.filename)
        image = QPixmap(str(path))
        if image.isNull() and spec.required:
            raise FileNotFoundError(f"找不到宠物素材：{path}")
        sources[name] = image
    return sources


class ScaledSprites:
    """The two gait cycles, static poses and visible bounds for one display scale."""

    def __init__(self, sources: dict[str, QPixmap], ratio: float) -> None:
        self.bounds: dict[int, QRect] = {}
        self.families: dict[int, str] = {}
        # Fit all alternate poses to the actual size of the standing dog.
        primary = self._scale(sources["pet"], QSize(round(320 * ratio), round(267 * ratio)))
        size = primary.size()
        self.frames = {"pet": primary}
        peek_size = QSize(round(210 * ratio), round(210 * ratio))
        for name, source in sources.items():
            if name not in {"pet", "run"}:
                self.frames[name] = self._scale(source, peek_size if name == "peek" else size)
        for name, frame in self.frames.items():
            if not frame.isNull():
                self._register(frame, SPRITES[name].family)
        self.walk = WalkingGait(sources["pet"], size)
        self.run = RunningGait(sources["run"], size)
        for family, gait in (("walk", self.walk), ("run", self.run)):
            for frame in gait.frames:
                self._register(frame, family)

    @staticmethod
    def _scale(source: QPixmap, size: QSize) -> QPixmap:
        if source.isNull():
            return QPixmap()
        return source.scaled(
            size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )

    def _register(self, frame: QPixmap, family: str) -> None:
        key = frame.cacheKey()
        self.bounds[key] = QRegion(frame.mask()).boundingRect()
        self.families[key] = family

    def pose(self, state: str, elapsed: float) -> QPixmap:
        spec = POSES.get(state)
        fallback = self.frames["pet"]
        if spec is None:
            return fallback
        primary = self.frames[spec.sprite]
        if primary.isNull():
            return fallback
        if spec.loop is not None:
            alternate = self.frames[spec.loop.alternate]
            if alternate.isNull():
                return fallback
            if int(elapsed / spec.loop.period) % 2:
                return alternate
        return primary
