"""Pet sprite sizing, pose transitions and frame rendering."""

from __future__ import annotations

import math
import random
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
)

from .constants import EVENT_EFFECTS, POSES, SPELLS, TIMED_TRANSITIONS
from .effects import EmotionMark, ParticleSystem
from .magic import paint_spell
from .motion import (
    BodyMotion,
    PoseLayer,
    PoseSource,
    PoseTransition,
    TransitionSpec,
    deformation,
    gesture_motion,
    loop_blend,
    loop_blend_seconds,
    skip_headroom,
    smoothstep,
    squash_scale,
    stride_motion,
    transition_spec,
)
from .sleep import SLEEP_POSES, turn_frames
from .solo_ball import paint_solo_ball, solo_ball_motion
from .sprites import ScaledSprites, load_sprites

# Local coordinates on the visible face, relative to its sprite's opaque bounds.
FACE_MARKS = {
    "shy": ("blush", (0.26, 0.74), 0.34, 34),
    "proud": ("crown", (0.5,), 0.055, 49),
    "worried": ("sweat", (0.89,), 0.24, 28),
    "doze": ("snot", (0.54,), 0.40, 27),
}
GESTURE_HEADROOM = {
    "listen": 9,
    "proud": 20,
    "surprised": 34,
    "fetch": 16,
    "zoomies": 16,
    "chew_cable": 5,
    "chew_slipper": 5,
    "rummage": 5,
    "sneak_snack": 5,
}


class PetAnimationMixin:
    """Internal behavior of PetWindow; state and Qt lifetime belong to the window."""

    def _init_animation(self) -> None:
        self._sources = load_sprites()
        self.original = self._sources["pet"]
        self.run_original = self._sources["run"]
        self._sprite_scale: int | None = None
        self._pose_transition: PoseTransition | None = None
        self._loop_delay = 0.0
        self.particles = ParticleSystem()
        self.emotion: EmotionMark | None = None
        self._squash: tuple[float, float, float, str] | None = None
        self._effect_events: list[tuple[float, str]] = []

    def _resize_pet(self) -> None:
        self._clear_pose_transition()
        ratio = self.settings.scale / 100
        if self.settings.scale != self._sprite_scale:
            self._scale_sprites(ratio)
            self._sprite_scale = self.settings.scale

        self.particles.clear()
        self.floor_padding = max(6, round(10 * ratio))
        if self.perch is None:
            bubble_height = max(42, round(52 * ratio))
            self.normal_height = (
                self.pet_pixmap.height() + bubble_height + 20 + max(32, round(48 * ratio))
            )
            width = max(180, round(360 * ratio), self.pet_pixmap.width() + 40)
        else:
            bounds = self.pose_bounds[self.peek_pixmap.cacheKey()]
            self.perch_overlap = max(3, round(bounds.height() * 0.1))
            self.normal_height = bounds.height() + self.floor_padding + 12
            width = self._peek_width()
        self.resize(width, self.normal_height)
        self.pet_x = (self.width() - self.pet_pixmap.width()) // 2
        self.pet_y = self.normal_height - self.pet_pixmap.height() - self.floor_padding
        self._update_mask()

    def _scale_sprites(self, ratio: float) -> None:
        self.sprites = ScaledSprites(self._sources, ratio)
        self.pose_bounds = self.sprites.bounds
        self.pose_families = self.sprites.families
        self.walk_gait = self.sprites.walk
        self.run_gait = self.sprites.run
        self._gait_heights = {
            name: max(self.pose_bounds[f.cacheKey()].height() for f in gait.frames)
            for name, gait in (("run", self.run_gait), ("walk", self.walk_gait))
        }
        self.walk_a_pixmap = self.walk_gait.frame_at(0)
        self.walk_b_pixmap = self.walk_gait.frame_at(0.5)
        # Keep named sprite handles for existing pose, geometry and preview clients.
        for name, frame in self.sprites.frames.items():
            setattr(self, f"{name}_pixmap", frame)

    def _active_pixmap(self, now: float | None = None) -> QPixmap:
        if self.perch is not None:
            return self.peek_pixmap
        if self.state == "idle" and self.roam_until:
            return self._walk_pixmap()
        if self.state in {"fetch", "zoomies"}:
            return self._run_pixmap()
        if self.state == "sleep":
            frame = self.sprites.frames[SLEEP_POSES[self.sleep_pose].sprite]
            if not frame.isNull():
                return frame
        now = time.monotonic() if now is None else now
        return self.sprites.pose(self.state, max(0.0, now - self.state_since - self._loop_delay))

    def _walk_phase(self) -> float:
        # Advance feet with actual travel, so a stopped pet cannot step in place.
        return self.walk_distance / max(8, 28 * self.settings.scale / 100)

    def _walk_pixmap(self) -> QPixmap:
        return self.walk_gait.frame_at(self._walk_phase() / 2)

    def _run_phase(self) -> float:
        return self.walk_distance / max(14, 56 * self.settings.scale / 100)

    def _run_pixmap(self) -> QPixmap:
        return self.run_gait.frame_at(self._run_phase())

    def _travel_facing_scale(self) -> int:
        # Both motion sources face image-left; mirror them only for rightward travel.
        return -self.direction

    def _update_mask(self) -> None:
        if sys.platform == "darwin":
            # macOS can leave the previous shaped-window region behind during
            # rapid pose changes. A clear alpha buffer gives the same appearance.
            self.clearMask()
            return
        # The native mask lets clicks in transparent corners reach the desktop.
        # Allow transformed feet, symbols and particles to remain visible on
        # Windows. Leave the large gap above a dragged pet's ground transparent.
        mask = QRegion(0, 0, self.width(), self.normal_height)
        mask = mask.united(QRegion(self._shadow_geometry()[0].toRect(), QRegion.RegionType.Ellipse))
        if self.state == "sleep" or (self.bubble and time.monotonic() < self.bubble_until):
            mask = mask.united(QRegion(self._bubble_rect().toRect()))
        # The first resize precedes monitor placement, so the projected shadow
        # can still be far outside the actual window at startup.
        self.setMask(mask.intersected(QRegion(self.rect())))

    def _transition_source(self, now: float) -> PoseSource:
        motion = self._body_motion(now)
        transition = self._pose_transition
        interrupted = transition is not None and transition.progress(now) < 1
        current = self._active_pixmap(now)
        speech_height = self._caption_height(now)
        if interrupted or len(self._loop_layers(current, now)) > 1:
            snapshot = self._pose_snapshot(now)
            if not interrupted and self.state == "drag":
                self.pose_families[snapshot.cacheKey()] = "air"
            return PoseSource(snapshot, motion, True, speech_height)
        return PoseSource(current, motion, False, speech_height)

    def _clear_pose_transition(self) -> None:
        transition = self._pose_transition
        if transition is not None and transition.snapshot:
            self.pose_bounds.pop(transition.previous.cacheKey(), None)
            self.pose_families.pop(transition.previous.cacheKey(), None)
        self._pose_transition = None

    def _turn_in_sleep(self, pose: str, now: float) -> None:
        source = self._transition_source(now)
        names = turn_frames(self.sleep_pose, pose)
        self.sleep_pose = pose
        if source.snapshot or self._active_pixmap(now) is source.sprite:
            self._begin_pose_transition(source, now)
            return
        self._clear_pose_transition()
        frames = tuple(frame for name in names if not (frame := self.sprites.frames[name]).isNull())
        self._pose_transition = PoseTransition(
            source.sprite,
            now,
            0.40 + 0.23 * len(frames),
            "turn",
            source.motion,
            turn_frames=frames,
            speech_height=source.speech_height,
        )
        self._update_mask()

    def _begin_pose_transition(self, source: PoseSource, started: float) -> None:
        previous, previous_motion, snapshot, speech_height = source
        self._clear_pose_transition()
        self._loop_delay = 0.0
        current = self._active_pixmap(started)
        previous_family = self.pose_families.get(previous.cacheKey())
        current_family = self.pose_families.get(current.cacheKey())
        spec = transition_spec(
            previous_family,
            current_family,
            state=self.state,
            snapshot=snapshot,
            same_sprite=previous.cacheKey() == current.cacheKey(),
            previous_motion=previous_motion,
            target_motion=self._target_body_motion(started),
        )
        if spec is None:
            return
        via = None
        if spec.via is not None:
            via = self.sit_pixmap if spec.via == "sit" else self.side_sit_pixmap
            if via.isNull():
                via, spec = None, TransitionSpec()
            elif spec.via == "sit":
                # Both strides can be the same cached frame. Preserve a distinct
                # handle for the outgoing direction until the pivot ends.
                previous = QPixmap(previous)
        frames = ()
        if not snapshot and not self.wake_pixmap.isNull():
            # Keep the open-eyed pose out of sleep rolls and immediate pickups.
            if current_family in {"sit", "stand", "side_sit"} and any(
                previous is self.sprites.frames[p.sprite] for p in SLEEP_POSES.values()
            ):
                frames = (self.wake_pixmap,)
                if previous is self.sleep_belly_pixmap and not self.sleep_turn_pixmap.isNull():
                    frames = (self.sleep_turn_pixmap, *frames)
                if via is not None:
                    frames += (via,)
            elif self.state == "sleep" and previous_family in {"sit", "stand", "side_sit"}:
                # A direct sleep command skips the usual yawn and lie sequence.
                frames = (via, self.wake_pixmap) if via is not None else (self.wake_pixmap,)
        if frames:
            # Leave time for the scheduled belly roll at 400 ms.
            step = 0.13 if self.state == "sleep" else 0.14
            spec = TransitionSpec("turn", step * (len(frames) + 1))
        loop = POSES[self.state].loop
        if loop and spec.style != "motion":
            # Don't switch to a second pose underneath an incoming blend.
            first_blend = loop.period - loop_blend_seconds(loop.period)
            self._loop_delay = max(0.0, spec.duration - first_blend)
        self._pose_transition = PoseTransition(
            previous,
            started,
            spec.duration,
            spec.style,
            previous_motion,
            snapshot,
            via,
            turn_frames=frames,
            speech_height=speech_height,
        )
        if snapshot:
            self.pose_bounds[previous.cacheKey()] = QRegion(previous.mask()).boundingRect()

    def _pose_layers(self, current: QPixmap, now: float) -> tuple[PoseLayer, ...]:
        """Choose aligned sprite layers for a pose transition."""
        transition = self._pose_transition
        if transition is not None:
            progress = transition.progress(now)
            if progress >= 1.0:
                self._clear_pose_transition()
            elif transition.style != "motion":
                sleeping = None
                for sprite in (transition.previous, current):
                    if self.pose_families.get(sprite.cacheKey()) == "lie":
                        sleeping = sprite
                        break
                return transition.layers(current, sleeping, progress)
        return self._loop_layers(current, now)

    def _loop_layers(self, current: QPixmap, now: float) -> tuple[PoseLayer, ...]:
        pose = POSES[self.state]
        if pose.loop is None:
            return (PoseLayer(current),)
        pair = self.sprites.frames[pose.sprite], self.sprites.frames[pose.loop.alternate]
        blend = loop_blend(now - self.state_since - self._loop_delay, pose.loop.period)
        if blend <= 0 or pair[0].isNull() or pair[1].isNull():
            return (PoseLayer(current),)
        next_pose = pair[1] if current.cacheKey() == pair[0].cacheKey() else pair[0]
        return (PoseLayer(current, opacity=1.0 - blend), PoseLayer(next_pose, opacity=blend))

    def _show_mark(self, state: str, now: float) -> None:
        mark = POSES[state].mark
        if self.settings.effects and mark is not None:
            kind, lifetime = mark
            self.emotion = EmotionMark(kind, now, lifetime)

    def _advance_effects(self, now: float, dt: float) -> None:
        if self.dragging and dt > 0:
            velocity = (self.x() - self.drag_sample_x) / dt
            self.drag_sample_x = self.x()
            target = max(-8.0, min(8.0, velocity * 0.015))
            self.drag_tilt += (target - self.drag_tilt) * (1 - math.exp(-dt / 0.09))
        if self.settings.effects:
            self.particles.update(dt)
        else:
            self.particles.clear()
            self.emotion = None
        if self.emotion is not None and not self.emotion.alive(now):
            self.emotion = None
        if self._squash is not None and now >= self._squash[0] + self._squash[2]:
            self._squash = None
        elapsed = now - self.state_since
        while self._effect_events and elapsed >= self._effect_events[0][0]:
            _, name = self._effect_events.pop(0)
            self._effect_event(name)
        if self.bubble and now >= self.bubble_until:
            self.bubble = ""
            self._update_mask()

    def set_effects_enabled(self, enabled: bool) -> None:
        self.settings.effects = enabled
        if not enabled:
            self.particles.clear()
            self.emotion = None
        elif self.state in {"sleep", "dizzy"}:
            self._show_mark(self.state, time.monotonic())
        self.update()

    def _emit_specs(self, specs) -> None:
        if not self.settings.effects:
            return
        ratio = self.settings.scale / 100
        for kind, count, anchor in specs:
            x = self.pet_x + self.pet_pixmap.width() * (0.3 if anchor == "mouth" else 0.5)
            y = self.pet_y + self.pet_pixmap.height() * (0.5 if anchor == "mouth" else 0.18)
            if anchor == "feet":
                y = self.normal_height - self.floor_padding - 2
            for i in range(count):
                if kind == "dust":
                    side = -1 if i % 2 == 0 else 1
                    params = dict(
                        vx=side * random.uniform(24, 65) * ratio,
                        vy=-random.uniform(8, 22) * ratio,
                        gravity=40 * ratio,
                        damp=1.5,
                        size=random.uniform(10, 17) * ratio,
                        lifetime=random.uniform(0.45, 0.7),
                    )
                elif kind == "crumb":
                    params = dict(
                        vx=random.uniform(-35, 35) * ratio,
                        vy=-random.uniform(12, 30) * ratio,
                        gravity=100 * ratio,
                        damp=0.3,
                        size=random.uniform(5, 9) * ratio,
                        angular_velocity=random.uniform(-180, 180),
                        lifetime=0.65,
                    )
                else:
                    params = dict(
                        vx=random.uniform(-25, 25) * ratio,
                        vy=-random.uniform(22, 45) * ratio,
                        damp=0.4,
                        size=random.uniform(16, 23) * ratio,
                        lifetime=1.15,
                        angular_velocity=random.uniform(-35, 35),
                        fade="linear",
                    )
                self.particles.spawn(kind, x + random.uniform(-14, 14) * ratio, y, **params)

    def _effect_event(self, name: str) -> None:
        spec = EVENT_EFFECTS[name]
        if "squash" in spec:
            strength, duration, axis = spec["squash"]
            self._squash = (time.monotonic(), strength, duration, axis)
        self._emit_specs(spec.get("particles", ()))

    def _landing_impact(self, strength: float = 1) -> None:
        self._effect_event("tumble_land" if strength > 1 else "drop_land")

    def _squash_scale(self, now: float) -> tuple[float, float]:
        if self._squash is None:
            return 1, 1
        started, strength, duration, axis = self._squash
        progress = max(0, (now - started) / duration)
        if progress >= 1:
            self._squash = None
            return 1, 1
        return squash_scale(progress, strength, axis)

    def _state_deformation(self, elapsed: float) -> tuple[float, float]:
        return deformation(self.state, elapsed)

    def _shadow_geometry(self, y_offset: float = 0) -> tuple[QRectF, float]:
        height = max(0, self._floor_y() - self.y()) + max(0, -y_offset)
        p = min(1, height / max(1, self.pet_pixmap.height()))
        scale, opacity = 1 - 0.55 * p, 0.23 * (1 - 0.75 * p)
        width = self.pet_pixmap.width() * 0.63 * scale
        thickness = max(4, 11 * self.settings.scale / 100) * scale
        if self.state in {"lie", "sleep", "perch"}:
            width *= 1.14
            thickness *= 0.7
        if self.state == "sleep":
            bounds = self.pose_bounds[self._active_pixmap().cacheKey()]
            width = bounds.width() * 0.76 * scale
        center = self.pet_x + self.pet_pixmap.width() / 2
        ground = self.normal_height - self.floor_padding + max(0, self._floor_y() - self.y())
        return QRectF(center - width / 2, ground - thickness / 2, width, thickness), opacity

    def _draw_shadow(self, painter: QPainter, y_offset: float) -> None:
        if self.perch is not None:
            # Contact shadows under the two paws instead of a full-body floor shadow.
            width = self.pose_bounds[self.peek_pixmap.cacheKey()].width()
            edge = self.normal_height - self.floor_padding - self.perch_overlap
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(68, 49, 35, 35))
            for offset in (-0.31, 0.31):
                painter.drawEllipse(
                    QRectF(
                        self.width() / 2 + width * offset - width * 0.09, edge - 1, width * 0.18, 3
                    )
                )
            painter.restore()
            return
        rect, opacity = self._shadow_geometry(y_offset)
        painter.save()
        painter.translate(rect.center())
        painter.scale(rect.width() / 2, rect.height() / 2)
        gradient = QRadialGradient(0, 0, 1)
        gradient.setColorAt(0, QColor(68, 49, 35, round(255 * opacity)))
        gradient.setColorAt(1, QColor(68, 49, 35, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(QRectF(-1, -1, 2, 2))
        painter.restore()

    def _draw_emotion(self, painter: QPainter, now: float, bubble: QRectF | None = None) -> None:
        if not self.settings.effects or self.emotion is None or self._has_face_mark():
            return
        mark = self.emotion
        ratio = self.settings.scale / 100
        size = max(18, round(28 * ratio))
        x = self.pet_x + self.pet_pixmap.width() * 0.38
        lower_bound = 0
        if self.bubble and not self.perch:
            lower_bound = (bubble or self._bubble_rect(now)).bottom() + 12
        if self.perch:
            size, y = 12, 9
        else:
            y = self.pet_y - size * 0.65
        if mark.kind == "tear" and self.state == "sigh":
            bounds = self.pose_bounds[self._active_pixmap(now).cacheKey()]
            x = self.width() / 2 + bounds.width() * 0.17
            slide = smoothstep((now - mark.started) / 1.4)
            y = self.normal_height - self.floor_padding - bounds.height() * (0.58 - 0.13 * slide)
            size = max(10, round(18 * ratio))
        elif mark.kind == "star":
            phase = (now - mark.started) * 6
            x += math.cos(phase) * 18 * ratio
            y += math.sin(phase) * 4 * ratio
        if y - size * 0.6 < lower_bound:
            # Place the mark beside the ears when a speech bubble occupies the space above.
            family = self.pose_families.get(self._active_pixmap(now).cacheKey())
            offset = 0.13 if family in {"stand", "side_sit"} else 0.36
            x = self.width() / 2 + self.pet_pixmap.width() * offset
            y = max(self.pet_y + size, lower_bound + size)
            if y + size > self.normal_height:
                return
        mark.paint(painter, now, x, y, size)

    def _pose_center(self, pixmap: QPixmap, x_scale: float, y_scale: float) -> tuple[float, float]:
        # Different generated canvases have different transparent margins.
        # Anchor the visible feet, rather than the PNG rectangle, to the floor.
        bounds = self.pose_bounds[pixmap.cacheKey()]
        x = self.pet_x + self.pet_pixmap.width() / 2
        x -= (bounds.center().x() + 0.5 - pixmap.width() / 2) * x_scale
        y = self.normal_height - self.floor_padding
        y -= (bounds.bottom() + 1 - pixmap.height() / 2) * y_scale
        return x, y

    def _head_hit(self, point: QPointF) -> bool:
        """Distinguish a head pat from a poke on a seated or side-facing dog."""
        now = time.monotonic()
        frame = self._active_pixmap(now)
        bounds = self.pose_bounds[frame.cacheKey()]
        family = self.pose_families[frame.cacheKey()]
        motion = self._body_motion(now)
        cx, cy = self._pose_center(frame, motion.x_scale, motion.y_scale)
        x = ((point.x() - cx) / motion.x_scale + frame.width() / 2 - bounds.left()) / bounds.width()
        y = (
            (point.y() - cy - motion.y_offset) / motion.y_scale + frame.height() / 2 - bounds.top()
        ) / bounds.height()
        if family in {"sit", "peek", "air"}:
            return 0.05 <= x <= 0.95 and 0 <= y <= 0.57
        return family != "back" and 0 <= x <= 0.52 and 0 <= y <= (0.86 if family == "lie" else 0.52)

    def _speech_height(self, frame: QPixmap) -> int:
        key = frame.cacheKey()
        family = self.pose_families.get(key)
        if family in self._gait_heights:
            return self._gait_heights[family]
        return self.pose_bounds[key].height()

    def _caption_height(self, now: float) -> float:
        ratio = self.settings.scale / 100
        # Generated poses have different transparent margins and visible
        # heights. Keep the bubble near the visible ears, not the PNG canvas.
        pixmap = self._active_pixmap(now)
        visible_height = self._speech_height(pixmap)
        pose = POSES[self.state]
        if pose.loop is not None:
            # Reserve the taller pose so each tug doesn't move the whole caption.
            for name in (pose.sprite, pose.loop.alternate):
                frame = self.sprites.frames[name]
                if not frame.isNull():
                    visible_height = max(visible_height, self._speech_height(frame))
        if self.state in {"lie", "sleep"}:
            visible_height *= 1.01  # Leave room for the breathing animation.
        if self.state == "skip":
            visible_height += skip_headroom(now - self.state_since) * ratio
        else:
            visible_height += GESTURE_HEADROOM.get(self.state, 0) * ratio
        transition = self._pose_transition
        if transition is not None and transition.speech_height is not None:
            between = transition.turn_frames or ((transition.via,) if transition.via else ())
            peak = max((self._speech_height(frame) for frame in between), default=0)
            return transition.height_at(now, transition.speech_height, visible_height, peak)
        return visible_height

    def _bubble_rect(self, now: float | None = None) -> QRectF:
        now = time.monotonic() if now is None else now
        ratio = self.settings.scale / 100
        width = max(150, round(270 * ratio))
        height = max(42, round(52 * ratio))
        visible_height = self._caption_height(now)
        pet_top = self.normal_height - self.floor_padding - visible_height
        gap = 10 + max(6, round(8 * ratio))  # Tail plus a small gap above the ears.
        top = max(2, pet_top - gap - height)
        return QRectF((self.width() - width) / 2, top, width, height)

    def _target_body_motion(self, now: float) -> BodyMotion:
        elapsed = now - self.state_since
        if self.state == "zoomies":
            pose = self._zoomies_motion(now)
        elif self.state == "solo_ball":
            pose = solo_ball_motion(elapsed, self.settings.scale)
        elif self.state == "fetch" or (self.state == "idle" and self.roam_until):
            running = self.state == "fetch"
            phase = self._run_phase() if running else self._walk_phase()
            pose = stride_motion(phase, self.settings.scale, self.direction, now, running=running)
        elif self.state == "look":
            dx = QCursor.pos().x() - (self.x() + self.width() / 2)
            pose = BodyMotion(max(-2.5, min(2.5, dx / max(self.width(), 1) * 5)), -2)
        elif self.state == "drag":
            pose = BodyMotion(self.drag_tilt, 0.15 * abs(self.drag_tilt), y_scale=0.96)
        elif self.state == "tumble":
            progress = min(1, elapsed / self.drop_duration)
            pose = BodyMotion(360 * progress, -4 * math.sin(progress * math.pi))
        else:
            pose = gesture_motion(self.state, now, elapsed, self.settings.scale)
        squash_x, squash_y = self._squash_scale(now)
        deform_x, deform_y = self._state_deformation(elapsed)
        return pose.scaled(squash_x * deform_x, squash_y * deform_y)

    def _body_motion(self, now: float) -> BodyMotion:
        target = self._target_body_motion(now)
        transition = self._pose_transition
        return transition.motion_at(now, target) if transition else target

    def _pose_snapshot(self, now: float) -> QPixmap:
        snapshot = QPixmap(self.width(), self.normal_height)
        snapshot.fill(Qt.GlobalColor.transparent)
        painter = QPainter(snapshot)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_pose(painter, now, self._body_motion(now))
        painter.end()
        return snapshot

    def paint_portrait(self, painter: QPainter, area: QRectF, now: float) -> None:
        """Fit the current pose inside a bottom-aligned preview, preserving its foot anchor."""
        width = self.width() if self.perch else self.pet_pixmap.width()
        height = self.normal_height if self.perch else self.pet_pixmap.height()
        scale = min(area.width() / width, area.height() / height)
        if self.settings.effects and self.state in SPELLS:
            # Ease the camera out for the sky, and back to the usual paw anchor.
            t = (now - self.state_since) / TIMED_TRANSITIONS[self.state][0]
            zoom = smoothstep(t / 0.14) * smoothstep((1 - t) / 0.14)
            fit = min(area.width() / 360, (area.height() + 25) / 380) * 100 / self.settings.scale
            scale += (fit - scale) * zoom
            area = area.adjusted(0, 0, 0, 12 * zoom)
        painter.save()
        painter.translate(area.center().x(), area.bottom())
        painter.scale(scale, scale)
        painter.translate(-self.width() / 2, self.floor_padding - self.normal_height)
        self._paint_character(painter, now, self._body_motion(now))
        painter.restore()
        if self.settings.effects and self.emotion is not None and not self._has_face_mark():
            self.emotion.paint(painter, now, area.right() - 18, area.top() + 5, 22)

    def _has_face_mark(self) -> bool:
        if self.emotion is None:
            return False
        if self.state == "sleep":
            return self.emotion.kind == "snot"
        return self.state in FACE_MARKS and self.emotion.kind == FACE_MARKS[self.state][0]

    def _paint_spell_layer(
        self, painter: QPainter, now: float, motion: BodyMotion, *, front: bool
    ) -> None:
        ratio = self.settings.scale / 100
        phase = (now - self.state_since) / TIMED_TRANSITIONS[self.state][0]
        painter.save()
        painter.translate(self.width() / 2, self.normal_height - self.floor_padding)
        painter.scale(ratio, ratio)
        paint_spell(painter, self.state, phase, -motion.y_offset / ratio, front=front)
        painter.restore()

    def _paint_character(self, painter: QPainter, now: float, motion: BodyMotion) -> None:
        """Keep decorative layers out of the snapshots used when interrupting a pose."""
        casting = self.settings.effects and self.state in SPELLS
        if casting:
            self._paint_spell_layer(painter, now, motion, front=False)
        self._paint_pose(painter, now, motion)
        if self.state == "solo_ball":
            paint_solo_ball(
                painter,
                now - self.state_since,
                self.settings.scale,
                self.width() / 2,
                self.normal_height - self.floor_padding,
            )
        if casting:
            self._paint_spell_layer(painter, now, motion, front=True)
        if self.settings.effects and self._has_face_mark():
            ratio = self.settings.scale / 100
            sprite = self._active_pixmap(now)
            if self._pose_transition and self._pose_transition.style != "motion":
                # Face marks belong to the final nose, cheeks or ears.
                ratio *= smoothstep((self._pose_transition.progress(now) - 0.74) / 0.26)
                if ratio < 0.1:
                    return
            if self.state == "sleep":
                pose = "prone" if sprite is self.sleep_pixmap else self.sleep_pose
                x, y = SLEEP_POSES[pose].nose
                xs, size = (x,), 28
            else:
                _, xs, y, size = FACE_MARKS[self.state]
            bounds = self.pose_bounds[sprite.cacheKey()]
            cx, cy = self._pose_center(sprite, motion.x_scale, motion.y_scale)
            painter.save()
            painter.translate(cx, cy + motion.y_offset)
            painter.rotate(motion.tilt)
            painter.scale(motion.x_scale, motion.y_scale)
            painter.translate(
                bounds.left() - sprite.width() / 2, bounds.top() - sprite.height() / 2
            )
            for x in xs:
                self.emotion.paint(
                    painter, now, bounds.width() * x, bounds.height() * y, round(size * ratio)
                )
            painter.restore()

    def _paint_pose(self, painter: QPainter, now: float, motion: BodyMotion) -> None:
        pixmap = self._active_pixmap(now)
        layers = self._pose_layers(pixmap, now)
        transition = self._pose_transition
        if len(layers) == 1:
            self._draw_layer(painter, layers[0], motion, transition)
            return

        # Align the head during weight transfer. The rear paws move further
        # than the shoulders as the dog gets up from a front-facing sit.
        shifts = (0.0, 0.0)
        if transition and transition.style in {"bridge", "turn"}:
            first, second = layers
            distance = self._head_offset(second.sprite, transition) - self._head_offset(
                first.sprite, transition
            )
            shifts = (distance * second.opacity, -distance * first.opacity)

        # Add the weighted premultiplied layers at full opacity. Applying
        # painter opacity to Plus directly clamps highlights before blending.
        frame = QPixmap(self.width(), self.normal_height)
        frame.fill(Qt.GlobalColor.transparent)
        with QPainter(frame) as blend:
            blend.setRenderHints(painter.renderHints())
            self._draw_layer(blend, layers[0], motion, transition, shifts[0])
            top = QPixmap(frame.size())
            top.fill(Qt.GlobalColor.transparent)
            with QPainter(top) as overlay:
                overlay.setRenderHints(painter.renderHints())
                self._draw_layer(overlay, layers[1], motion, transition, shifts[1])
            blend.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            blend.drawPixmap(0, 0, top)
        painter.drawPixmap(0, 0, frame)

    def _layer_facing(self, layer: QPixmap, transition: PoseTransition | None) -> float:
        if self.pose_families.get(layer.cacheKey()) in {"walk", "run"}:
            if transition and layer is transition.previous and transition.motion:
                return math.copysign(1, transition.motion.x_scale)
            return self._travel_facing_scale()
        if transition and layer is transition.via and layer is self.side_sit_pixmap:
            if self.state in {"fetch", "zoomies"} or self.roam_until:
                return self._travel_facing_scale()
            if transition.motion:
                return math.copysign(1, transition.motion.x_scale)
        return 1

    def _head_offset(self, layer: QPixmap, transition: PoseTransition) -> float:
        family = self.pose_families.get(layer.cacheKey())
        if family == "lie":
            for pose in SLEEP_POSES.values():
                if layer is self.sprites.frames[pose.sprite]:
                    return self.pose_bounds[layer.cacheKey()].width() * (pose.nose[0] - 0.5)
        fraction = {
            "side_sit": -0.25,
            "stand": -0.29,
            "walk": -0.29,
            "run": -0.31,
            "air": -0.26,
            "lie": -0.27,
        }.get(family, 0.0)
        return (
            self.pose_bounds[layer.cacheKey()].width()
            * fraction
            * self._layer_facing(layer, transition)
        )

    def _draw_layer(
        self,
        painter: QPainter,
        pose: PoseLayer,
        motion: BodyMotion,
        transition: PoseTransition | None,
        shift: float = 0,
    ) -> None:
        layer, width_scale, height_scale, opacity = pose
        if transition and transition.snapshot and layer is transition.previous:
            painter.save()
            painter.setOpacity(opacity)
            painter.translate(shift, 0)
            painter.drawPixmap(0, 0, layer)
            painter.restore()
            return
        facing = self._layer_facing(layer, transition)
        scaled_x = facing * abs(motion.x_scale) * width_scale
        scaled_y = motion.y_scale * height_scale
        center_x, center_y = self._pose_center(layer, scaled_x, scaled_y)
        if shift:
            # Keep the rotated fur and props inside the transparent window.
            bounds = self.pose_bounds[layer.cacheKey()]
            width = bounds.width() * abs(scaled_x)
            height = bounds.height() * abs(scaled_y)
            allowance = (
                self.width() - width - height * abs(math.sin(math.radians(motion.tilt)))
            ) / 2
            limit = max(0.0, allowance - 7)
            shift = max(-limit, min(limit, shift))
        painter.save()
        painter.setOpacity(opacity)
        if self.perch is not None:
            # The software frame hides the neck below the ledge, while
            # the two paw tips hang over its front edge.
            edge = self.normal_height - self.floor_padding - self.perch_overlap
            visible_width = self.pose_bounds[self.peek_pixmap.cacheKey()].width()
            clip = QRegion(0, 0, self.width(), edge)
            for side in (-1, 1):
                paw_left = round(
                    self.width() / 2 + side * visible_width * 0.34 - visible_width * 0.15
                )
                clip = clip.united(
                    QRegion(paw_left, edge, round(visible_width * 0.3), self.height() - edge)
                )
            painter.setClipRegion(clip)
        painter.translate(center_x + shift, center_y + motion.y_offset)
        painter.rotate(motion.tilt)
        painter.scale(scaled_x, scaled_y)
        painter.drawPixmap(round(-layer.width() / 2), round(-layer.height() / 2), layer)
        if self.game_mode in {"catching", "returning"}:
            ratio = self.settings.scale / 100
            running = self.pose_families.get(layer.cacheKey()) == "run"
            mouth_x = layer.width() * ((0.16 if running else 0.35) - 0.5)
            mouth_y = layer.height() * (0.39 - 0.5)
            painter.setPen(
                QPen(QColor("#207c91" if self.toy_kind == "frisbee" else "#9b452b"), 1.5)
            )
            painter.setBrush(QColor("#55cbd3" if self.toy_kind == "frisbee" else "#f3934d"))
            width = max(16, 36 * ratio) if self.toy_kind == "frisbee" else max(10, 20 * ratio)
            height = width * 0.35 if self.toy_kind == "frisbee" else width
            painter.drawEllipse(QRectF(mouth_x - width / 2, mouth_y - height / 2, width, height))
        painter.restore()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        motion = self._body_motion(now)
        self._draw_shadow(painter, motion.y_offset)
        self._paint_character(painter, now, motion)
        speech = self.bubble if now < self.bubble_until else ""
        if self.state == "sleep" and not speech:
            speech = "Zzz…"
        show_particles = self.settings.effects and bool(self.particles.particles)
        bubble = (
            self._bubble_rect(now) if self.perch is None and (speech or show_particles) else None
        )
        if show_particles:
            painter.save()
            top = 0 if bubble is None else bubble.bottom() + 11
            painter.setClipRect(QRectF(0, top, self.width(), self.height() - top))
            self.particles.paint(painter)
            painter.restore()
        self._draw_emotion(painter, now, bubble)
        if speech and bubble is not None:
            self._draw_bubble(painter, speech, bubble)

    def _draw_bubble(self, painter: QPainter, text: str, rect: QRectF | None = None) -> None:
        if rect is None:
            rect = self._bubble_rect()
        painter.setPen(QColor("#d9ab83"))
        painter.setBrush(QColor("#fffaf0"))
        painter.drawRoundedRect(rect, 14, 14)
        tail = QPainterPath()
        anchor = rect.left() + rect.width() * 0.28
        tail.moveTo(anchor, rect.bottom())
        tail.lineTo(anchor + 10, rect.bottom() + 10)
        tail.lineTo(anchor + 19, rect.bottom())
        painter.drawPath(tail)
        font = QFont()
        font.setPixelSize(max(13, round(16 * self.settings.scale / 100)))
        painter.setFont(font)
        painter.setPen(QColor("#6c4632"))
        painter.drawText(
            rect.adjusted(10, 2, -10, -2),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            text,
        )
