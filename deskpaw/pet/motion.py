"""Deterministic motion curves and pose blending, independent of the Qt event loop."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, NamedTuple

from .constants import (
    BOUNCE_LANDING,
    BOUNCE_TAKEOFF,
    MOOD_GESTURES,
    POSES,
    SKIP_AIR_TIME,
    SKIP_ARCS,
    SPELLS,
    TIMED_TRANSITIONS,
)

if TYPE_CHECKING:
    from PySide6.QtGui import QPixmap


class PoseLayer(NamedTuple):
    sprite: QPixmap
    width_scale: float = 1.0
    height_scale: float = 1.0
    opacity: float = 1.0


class PoseSource(NamedTuple):
    sprite: QPixmap
    motion: BodyMotion
    snapshot: bool
    speech_height: float


class TransitionSpec(NamedTuple):
    style: Literal["bridge", "fade", "motion", "turn"] = "bridge"
    duration: float = 0.20
    via: Literal["sit", "side_sit"] | None = None


def transition_spec(
    source: str | None,
    target: str | None,
    *,
    state: str,
    snapshot: bool,
    same_sprite: bool,
    previous_motion: BodyMotion | None,
    target_motion: BodyMotion,
) -> TransitionSpec | None:
    """Select a blend from pose families. A mirrored stride still needs a pivot."""
    if same_sprite and not snapshot:
        if previous_motion is None or previous_motion.is_close(target_motion):
            return None
        if (
            state not in {"fetch", "zoomies"}
            or previous_motion.x_scale * target_motion.x_scale >= 0
        ):
            return TransitionSpec("motion", 0.16)
    if snapshot and source is None:
        return TransitionSpec("fade", 0.12)
    if source == target and source in {"sit", "stand", "air"}:
        return TransitionSpec("fade", 0.09)
    if state == "drag":
        return TransitionSpec("bridge", 0.10)
    if source == target == "run":
        return TransitionSpec("bridge", 0.16, "sit")
    families = {source, target}
    if not snapshot and (
        (
            previous_motion is not None
            and previous_motion.x_scale * target_motion.x_scale < 0
            and families & {"walk", "run"}
            and families & {"stand", "side_sit", "lie", "air"}
        )
        or ("back" in families and families & {"stand", "lie"})
    ):
        # Cross the front view instead of dissolving between opposite faces.
        return TransitionSpec("bridge", 0.28, "sit")
    if "sit" in families and families & {"stand", "walk", "run", "lie", "air"}:
        return TransitionSpec("bridge", 0.32 if "lie" in families else 0.28, "side_sit")
    return TransitionSpec()


def loop_blend_seconds(period: float) -> float:
    # Long prop cycles move the head much farther than a paw or a dangling foot.
    return min(0.45 * period, 0.06 if period >= 0.3 else 0.11)


def loop_blend(elapsed: float, period: float) -> float:
    """Cap longer blends to keep two different muzzle positions from lingering."""
    fraction = (max(0.0, elapsed) / period) % 1.0
    blend = loop_blend_seconds(period) / period
    return smoothstep(1 - (1 - fraction) / blend)


@dataclass(frozen=True)
class PoseTransition:
    previous: QPixmap
    started: float
    duration: float
    style: str
    motion: BodyMotion | None = None
    snapshot: bool = False
    via: QPixmap | None = None
    turn_frames: tuple[QPixmap, ...] = ()
    speech_height: float | None = None

    def progress(self, now: float) -> float:
        return max(0.0, min(1.0, (now - self.started) / self.duration))

    def motion_at(self, now: float, target: BodyMotion) -> BodyMotion:
        progress = self.progress(now)
        if self.motion is None or progress >= 1:
            return target
        return self.motion.toward(target, smoothstep(progress))

    def height_at(self, now: float, previous: float, current: float, peak: float = 0) -> float:
        """Raise speech early when standing, lower it late when lying down."""
        progress = self.progress(now)
        # The ears of a front-facing pivot may be higher than either endpoint.
        peak = max(peak, previous, current)
        rise, fall = (0.22, 0.25) if self.via is not None else (0.35, 0.45)
        return (
            previous
            + (peak - previous) * smoothstep(progress / rise)
            - (peak - current) * smoothstep((progress - 1 + fall) / fall)
        )

    def layers(
        self, current: QPixmap, sleeping: QPixmap | None, progress: float
    ) -> tuple[PoseLayer, ...]:
        """Return sprite, width, height and opacity for each visible pose."""
        previous = self.previous
        if self.style == "turn":
            # The shoulders sink, then rise as the dog rolls over. Keep the
            # bottom planted and use actual lifted-paw frames for the turn.
            frames = (previous, *self.turn_frames, current)
            step = progress * (len(frames) - 1)
            index = min(int(step), len(frames) - 2)
            # Leave the real in-between poses on screen and limit double outlines.
            span = min(0.42, 0.065 * (len(frames) - 1) / self.duration)
            blend = smoothstep(0.5 + (step - index - 0.5) / span)
            dip = math.sin(math.pi * progress) ** 2 * math.cos(2 * math.pi * progress)
            width, height = 1 + 0.025 * dip, 1 - 0.05 * dip
            return tuple(
                PoseLayer(frame, width, height, weight)
                for frame, weight in ((frames[index], 1 - blend), (frames[index + 1], blend))
                if weight > 0
            )
        if self.style == "fade":
            blend = smoothstep(progress)
            return (PoseLayer(previous, opacity=1.0 - blend), PoseLayer(current, opacity=blend))

        # Change weight over planted paws. The three-quarter sit carries the
        # head and hips between the narrow front view and the side view.
        dip = math.sin(math.pi * progress) ** 2
        width, height = 1 - 0.04 * dip, 1 - 0.065 * dip
        phase = progress
        if self.via is not None:
            if progress < 0.5:
                current = self.via
                phase = 2 * progress
            else:
                previous = self.via
                phase = 2 * progress - 1
            blend = smoothstep((phase - 0.24) / 0.52)
        else:
            blend = smoothstep((phase - 0.31) / 0.38)
        old_height = new_height = height
        if previous is sleeping or current is sleeping:
            # Reverse the same shoulder and leg movement when waking up.
            if previous is sleeping:
                phase = 1 - phase
            fold = smoothstep((phase - 0.33) / 0.34)
            upright_height = height * (1 - 0.22 * smoothstep(phase / 0.55))
            prone_height = height * (1 + 0.20 * (1 - smoothstep((phase - 0.45) / 0.55)))
            if current is sleeping:
                old_height, new_height, blend = upright_height, prone_height, fold
            else:
                old_height, new_height, blend = prone_height, upright_height, 1 - fold
        if blend <= 0:
            return (PoseLayer(previous, width, old_height),)
        if blend >= 1:
            return (PoseLayer(current, width, new_height),)
        return (
            PoseLayer(previous, width, old_height, 1 - blend),
            PoseLayer(current, width, new_height, blend),
        )


@dataclass(frozen=True)
class BodyMotion:
    tilt: float = 0.0
    y_offset: float = 0.0
    x_scale: float = 1.0
    y_scale: float = 1.0

    def is_close(self, other: BodyMotion) -> bool:
        return (
            abs(self.tilt - other.tilt) < 0.001
            and abs(self.y_offset - other.y_offset) < 0.001
            and abs(self.x_scale - other.x_scale) < 0.001
            and abs(self.y_scale - other.y_scale) < 0.001
        )

    def scaled(self, width: float, height: float) -> BodyMotion:
        if width == height == 1:
            return self
        return BodyMotion(self.tilt, self.y_offset, self.x_scale * width, self.y_scale * height)

    def toward(self, other: BodyMotion, amount: float) -> BodyMotion:
        # Mirroring is a property of each sprite, never interpolate through zero.
        width = abs(self.x_scale) + (abs(other.x_scale) - abs(self.x_scale)) * amount
        return BodyMotion(
            self.tilt + (other.tilt - self.tilt) * amount,
            self.y_offset + (other.y_offset - self.y_offset) * amount,
            math.copysign(width, self.x_scale if amount < 0.5 else other.x_scale),
            self.y_scale + (other.y_scale - self.y_scale) * amount,
        )


def smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


def _bounce_lift(elapsed: float) -> float:
    if not BOUNCE_TAKEOFF <= elapsed < BOUNCE_LANDING:
        return 0
    return math.sin(math.pi * (elapsed - BOUNCE_TAKEOFF) / (BOUNCE_LANDING - BOUNCE_TAKEOFF))


def _breathing_scale(now: float) -> float:
    return 1 + 0.006 * math.sin(now * 2.7)


def stride_motion(
    phase: float, scale: int, direction: int, now: float, *, running: bool
) -> BodyMotion:
    """Keep lift and lean tied to the feet, even while slowing down or reversing."""
    if running:
        wave = math.sin(2 * math.pi * phase)
        bound = max(0, wave)
        return BodyMotion(
            2.5 * wave * direction, -14 * scale / 100 * bound, -direction, 1 + 0.018 * bound
        )
    lift = -1.2 * scale / 100 * abs(math.sin(phase * math.pi))
    return BodyMotion(0, lift, -direction, _breathing_scale(now))


def gesture_motion(state: str, now: float, elapsed: float, scale: int) -> BodyMotion:
    """Sample ongoing motion by clock time and one-shot gestures by time since entry."""
    if state in SPELLS:
        return spell_motion(state, elapsed / TIMED_TRANSITIONS[state][0], scale / 100)
    if state in MOOD_GESTURES:
        return mood_motion(state, elapsed, scale / 100)
    if state == "idle":
        return BodyMotion(y_scale=_breathing_scale(now))
    if state == "idle_glance":
        return BodyMotion(1.5 * math.sin(elapsed * 2.8))
    if state == "idle_scratch":
        return BodyMotion(1.5 * math.sin(now * 11))
    if state in {"chew_slipper", "chew_cable", "rummage", "sneak_snack"}:
        period = POSES[state].loop.period
        # Press down before gripping, pull against the planted toes, then release.
        bite = math.cos(math.pi * (elapsed / period - 0.28))
        return BodyMotion(-1.4 * bite, y_scale=1 - 0.03 * bite)
    if state == "drop":
        return BodyMotion(y_scale=1.06)
    if state == "dizzy":
        return BodyMotion(6 * math.sin(now * 13) * max(0, 1 - elapsed / 1.5))
    if state == "play":
        return BodyMotion(7 * math.sin(now * 11), -9 * abs(math.sin(now * 9)))
    if state == "paw":
        wave = math.sin(now * 9)
        return BodyMotion(2.5 * wave, -2 * abs(wave))
    if state == "handshake_offer":
        return BodyMotion(2 * math.sin(now * 5))
    if state == "handshake":
        wave = math.sin(now * 13)
        return BodyMotion(3 * wave, -2 * abs(wave))
    if state == "happy":
        return BodyMotion(2 * math.sin(now * 7), -4 * abs(math.sin(now * 8)))
    if state == "bounce":
        return BodyMotion(y_offset=-42 * scale / 100 * _bounce_lift(elapsed))
    if state == "eat":
        return BodyMotion(-4, 4 * abs(math.sin(now * 10)))
    if state == "annoyed":
        return BodyMotion(2 * math.sin(now * 2))
    if state == "yawn":
        return BodyMotion(-2, y_scale=1.01)
    if state == "lie":
        return BodyMotion(y_scale=1.03 - 0.03 * min(1, elapsed / TIMED_TRANSITIONS["lie"][0]))
    if state in {"sleep", "perch"}:
        return BodyMotion(y_scale=1 + 0.007 * math.sin(now * 2))
    return BodyMotion()


def spell_motion(state: str, phase: float, ratio: float) -> BodyMotion:
    """Charge, release, then settle on the ground before the spell ends."""
    t = min(1.0, max(0.0, phase))
    weight = math.sin(math.pi * t) ** 2
    if state == "levitate":
        rise = smoothstep((t - 0.14) / 0.20) * smoothstep((0.88 - t) / 0.20)
        # A short compression just before rising and a smaller one on landing.
        squash = 0.085 * _pulse(t, 0.01, 0.12, 0.23) + 0.055 * _pulse(t, 0.80, 0.89, 0.98)
        height = (53 + 6 * math.sin(5 * math.pi * t)) * rise
        return BodyMotion(
            3.5 * math.sin(4 * math.pi * t) * rise, -height * ratio, 1 + squash / 2, 1 - squash
        )
    if state == "meteor":
        # Look up at the first star, follow it across, then nod on the last twinkle.
        track = smoothstep(t / 0.22) * smoothstep((0.9 - t) / 0.3)
        nod = _pulse(t, 0.71, 0.84, 0.97)
        return BodyMotion(
            (-7 + 12 * smoothstep((t - 0.34) / 0.36)) * track,
            -4 * weight * ratio,
            1,
            1 + 0.035 * track - 0.065 * nod,
        )
    # The raised paw circles back, then sweeps down as the first buds open.
    draw = _pulse(t, 0.05, 0.23, 0.35)
    tap = _pulse(t, 0.24, 0.36, 0.48)
    return BodyMotion(
        5 * draw - 4 * tap + 1.8 * weight * math.sin(6 * math.pi * t),
        -3 * ratio * draw,
        1 + 0.03 * tap,
        1 + 0.025 * draw - 0.06 * tap,
    )


def deformation(name: str | None, elapsed: float) -> tuple[float, float]:
    """State-specific stretch, independent of any overlapping landing impulse."""
    if name == "bounce":
        if elapsed < BOUNCE_TAKEOFF:
            return 1.03, 0.94
        stretch = 0.08 * _bounce_lift(elapsed)
        return 1 - stretch * 0.5, 1 + stretch
    elif name == "eat":
        compress = 0.03 * max(0, math.sin(elapsed * 10))
        return 1 - compress, 1 + compress * 0.5
    return 1, 1


def squash_scale(progress: float, strength: float, axis: str) -> tuple[float, float]:
    progress = max(0.0, min(1.0, progress))
    wave = strength * (1 - progress) ** 2 * math.cos(2 * math.pi * progress)
    return (1 + wave, 1 - wave * 0.5) if axis == "x" else (1 + wave * 0.5, 1 - wave)


def _pulse(phase: float, start: float, peak: float, end: float) -> float:
    """Rise and fall with zero velocity at each of the three key poses."""
    if phase <= peak:
        return smoothstep((phase - start) / (peak - start))
    return smoothstep((end - phase) / (end - peak))


def mood_motion(state: str, elapsed: float, ratio: float) -> BodyMotion:
    """Ease into each gesture and settle back over the paws before returning to idle."""
    phase = min(1, max(0, elapsed / TIMED_TRANSITIONS[state][0]))
    weight = math.sin(math.pi * phase) ** 2
    cycle = phase * 2 * math.pi
    if state == "sigh":
        return BodyMotion(-5 * weight, x_scale=1 + 0.035 * weight, y_scale=1 - 0.09 * weight)
    if state == "nuzzle":
        return BodyMotion(7 * weight * math.sin(cycle * 2), y_scale=1 - 0.05 * weight)
    if state == "listen":
        return BodyMotion(8 * math.sin(cycle), y_scale=1 + 0.025 * weight)
    if state == "wiggle":
        sway = weight * math.sin(cycle * 4)
        return BodyMotion(4.5 * sway, -5 * abs(sway) * ratio)
    if state == "skip":
        for start, height in SKIP_ARCS:
            jump = (elapsed - start) / SKIP_AIR_TIME
            if 0 < jump < 1:
                return BodyMotion(
                    3 * math.sin(jump * 2 * math.pi), -height * 4 * jump * (1 - jump) * ratio
                )
            if 1 <= jump < 1.3:
                return BodyMotion(y_scale=1 - 0.07 * math.sin((jump - 1) * math.pi / 0.3))
    if state == "sniff":
        dip = weight * (0.65 + 0.35 * math.cos(cycle * 4))
        return BodyMotion(-7 * dip, y_scale=1 - 0.1 * dip)
    if state == "satisfied":
        return BodyMotion(
            3 * math.sin(cycle), x_scale=1 + 0.055 * weight, y_scale=1 - 0.035 * weight
        )
    if state == "shy":
        tuck = _pulse(phase, 0, 0.36, 1)
        return BodyMotion(
            (6 + 1.3 * math.sin(cycle * 3)) * tuck,
            x_scale=1 - 0.035 * tuck,
            y_scale=1 - 0.09 * tuck,
        )
    if state == "proud":
        # Hold the chest high while the crown and sparkles appear.
        puff = smoothstep(phase / 0.26) * smoothstep((1 - phase) / 0.28)
        return BodyMotion(-2 * puff, x_scale=1 + 0.04 * puff, y_scale=1 + 0.045 * puff)
    if state == "surprised":
        crouch = _pulse(phase, 0, 0.1, 0.18)
        hop = _pulse(phase, 0.15, 0.3, 0.45)
        land = _pulse(phase, 0.4, 0.49, 0.64)
        stretch = 0.035 * hop - 0.09 * crouch - 0.065 * land
        return BodyMotion(
            4 * _pulse(phase, 0.5, 0.73, 1), -22 * ratio * hop, 1 - stretch / 2, 1 + stretch
        )
    if state == "worried":
        shiver = math.sin(cycle * 8) * _pulse(phase, 0.18, 0.46, 0.72)
        return BodyMotion(-5 * weight + 1.6 * shiver, y_scale=1 - 0.05 * weight)
    if state == "cuddle":
        # Two gentle reaches with the raised paw, the second a little smaller.
        reach = _pulse(phase, 0.08, 0.31, 0.55) + 0.8 * _pulse(phase, 0.55, 0.76, 1)
        return BodyMotion(-6 * reach, x_scale=1 + 0.03 * reach, y_scale=1 - 0.035 * reach)
    if state == "doze":
        # Slow nods with a quick recovery before the eyelids open again.
        nod = 0.65 * _pulse(phase, 0, 0.34, 0.44) + _pulse(phase, 0.44, 0.85, 1)
        return BodyMotion(5 * nod, x_scale=1 + 0.03 * nod, y_scale=1 - 0.12 * nod)
    return BodyMotion()


def skip_headroom(elapsed: float) -> float:
    """Keep the bubble steady above both jumps, then lower it after landing."""
    start, height = SKIP_ARCS[0]
    end = SKIP_ARCS[-1][0] + SKIP_AIR_TIME
    settle = TIMED_TRANSITIONS["skip"][0] - end
    return height * smoothstep(elapsed / start) * (1 - smoothstep((elapsed - end) / settle))
