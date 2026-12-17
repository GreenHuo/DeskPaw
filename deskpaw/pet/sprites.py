"""Load source images once and build all scale-dependent frames together."""

from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QBitmap, QPixmap, QRegion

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
    "sleep_curl": Sprite("corgi-sleep-curl.png", "lie"),
    "sleep_flat": Sprite("corgi-sleep-flat.png", "lie"),
    "sleep_turn": Sprite("corgi-sleep-turn.png", "lie"),
    "sleep_belly": Sprite("corgi-sleep-belly.png", "lie"),
    "wake": Sprite("corgi-wake.png", "lie"),
    "slipper": Sprite("corgi-chew-slipper.png", "lie"),
    "slipper_tug": Sprite("corgi-chew-slipper-tug.png", "lie"),
    "cable": Sprite("corgi-chew-cable.png", "lie"),
    "cable_tug": Sprite("corgi-chew-cable-tug.png", "lie"),
    "bin": Sprite("corgi-bin.png", "stand"),
    "bin_prize": Sprite("corgi-bin-prize.png", "stand"),
    "snack": Sprite("corgi-snack.png", "stand"),
    "snack_prize": Sprite("corgi-snack-prize.png", "stand"),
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
        # Only the gait rig needs original pixel coordinates. Keep two samples
        # per displayed pixel at the maximum scale for the other static frames.
        if not spec.required and image.width() > 768:
            image = image.scaledToWidth(768, Qt.TransformationMode.SmoothTransformation)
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
                box = peek_size if name == "peek" else size
                if name == "sleep_curl":
                    # The tucked dog occupies less floor space at the same head size.
                    box = QSize(round(size.width() * 0.77), size.height())
                self.frames[name] = self._scale(source, box)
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
        if family in {"lie", "stand", "walk"}:
            # Ignore stray translucent pixels below the fur when planting paws.
            mask = QBitmap.fromImage(
                frame.toImage().createAlphaMask(Qt.ImageConversionFlag.ThresholdAlphaDither)
            )
        else:
            mask = frame.mask()
        self.bounds[key] = QRegion(mask).boundingRect()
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
