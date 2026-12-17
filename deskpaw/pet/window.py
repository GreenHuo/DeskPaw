"""Transparent desktop pet with small animated reactions."""

from __future__ import annotations

import random
import sys
import time

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from deskpaw.config import Settings
from deskpaw.core.bond import Bond
from deskpaw.core.desktop import DesktopState
from deskpaw.knowledge import KnowledgeService
from deskpaw.pet.effects import EmotionMark
from deskpaw.platform.surfaces import WindowProvider
from deskpaw.services.ai import ChatResponse
from deskpaw.ui import actions
from deskpaw.ui.chat import ChatDialog
from deskpaw.ui.settings import SettingsDialog
from deskpaw.ui.theme import STYLE

from . import behavior
from .animation import PetAnimationMixin
from .constants import IDLE_PLAY, POSES, SPELLS, TIMED_TRANSITIONS
from .games import PetGamesMixin
from .placement import PetPlacementMixin
from .sleep import SLEEP_CHOICES, SLEEP_POSES
from .zoomies import ZoomiesMixin

REST_LINES = (
    "休息啦，走两步吧！",
    "歇会儿，看看窗外。",
    "喝口水，歇一歇？",
    "陪我伸个懒腰吧！",
)


class PetWindow(PetAnimationMixin, PetPlacementMixin, PetGamesMixin, ZoomiesMixin, QWidget):
    """Own Qt objects, runtime state, event handling and behavior coordination."""

    controls_changed = Signal()

    def __init__(
        self,
        settings: Settings,
        bond: Bond | None = None,
        desktop: DesktopState | None = None,
        window_provider=None,
        *,
        knowledge: KnowledgeService | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.knowledge = knowledge
        self.bond = bond if bond is not None else Bond()
        self.desktop = desktop if desktop is not None else DesktopState()
        self.window_provider = (
            window_provider
            if window_provider is not None
            else WindowProvider(enabled=QApplication.platformName() != "offscreen")
        )
        self.desktop_controls = None
        self.chat: ChatDialog | None = None
        self._init_placement()
        self._init_animation()
        self._init_games()
        self._init_behavior()
        self._init_input()
        self._configure_window()
        self._resize_pet()
        self._place_initially()
        self._start_timers()

    def _init_behavior(self) -> None:
        self.state = "idle"
        self.sleep_choice = "auto"
        self.sleep_pose = "prone"
        self.next_sleep_turn = float("inf")
        self.state_since = time.monotonic()
        self.last_tick_at = self.state_since
        self.last_interaction = self.state_since
        self.next_hunger_hint = 0.0
        self.next_rest = self.state_since + self.settings.rest_minutes * 60
        self.rest_index = 0
        self.last_ambient_text = ""
        self.next_ambient = self.state_since + self.bond.ambient_delay(random)
        self.next_roam = self.state_since + 8
        self.next_idle_action = self.state_since + self.bond.idle_delay(random)
        self.last_idle_action = ""
        self.roam_until = 0.0
        self.roam_started = 0.0
        self.walk_distance = 0.0
        self.direction = 1
        self.reaction_index = 0
        self.head_pat_index = 0
        self.missed_you = False
        self.last_scene_line = ""
        self.bubble = ""
        self.bubble_until = 0.0
        self.ambient_reply = ""
        self.ambient_reply_until = 0.0

    def _init_input(self) -> None:
        self.drag_offset = QPoint()
        self.press_global: QPoint | None = None
        self.dragging = False
        self.click_count = 0
        self.pressed_head = False
        self.dragged_mischief = ""
        self.last_click = 0.0
        self.click_timer = QTimer(self)
        self.click_timer.setSingleShot(True)
        self.click_timer.timeout.connect(lambda: self._resolve_click(self.last_click))
        self.drag_tilt = 0.0
        self.drag_sample_x = 0
        self.hovered = False

    def _configure_window(self) -> None:
        self.setWindowTitle("DeskPaw 柯基")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Qt's macOS tool panels otherwise disappear as soon as another
        # program becomes active, including when its title bar is dragged.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self._update_cursor()

    def _start_timers(self) -> None:
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self._tick)
        self.tick_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.tick_timer.start(16)
        self.care_timer = QTimer(self)
        self.care_timer.timeout.connect(self._refresh_care)
        self.care_timer.start(60_000)
        self.position_timer = QTimer(self)
        self.position_timer.setSingleShot(True)
        self.position_timer.timeout.connect(self._save_position)
        self.perch_timer = QTimer(self)
        self.perch_timer.timeout.connect(self._follow_perch)
        self.perch_timer.start(500)
        self._position_ready = True
        app = QApplication.instance()
        app.screenRemoved.connect(self._screens_changed)
        app.screenAdded.connect(self._screen_added)
        for screen in app.screens():
            screen.availableGeometryChanged.connect(self._screens_changed)

    def _refresh_care(self) -> None:
        if self.bond.advance() or self.bond.save_failed:
            self.bond.save()
            self.controls_changed.emit()

    @property
    def state_label(self) -> str:
        if self.state == "sleep":
            return SLEEP_CHOICES[self.sleep_pose]
        return POSES[self.state].label

    def show_mood(self) -> None:
        self._refresh_care()
        self._care_reaction(*behavior.MOOD_REACTIONS[self.bond.level])

    def _care_reaction(self, state: str, words: str) -> None:
        """Use a small expression when a game or a ledge needs the current pose."""
        self._cancel_clicks()
        self.ambient_reply = ""
        if self._hidden:
            self.show_pet()
        if self.game_mode == "off" and not self.dragging and self.perch is None:
            self._interact(state)
        else:
            self._show_mark(state, time.monotonic())
            self.controls_changed.emit()
        self.say(words)

    def _set_state(self, state: str) -> None:
        if self.state == state == "sleep":
            # Chat can keep the sleeping pose. Don't restart the nap or its roll.
            return
        spec = POSES[state]
        now = time.monotonic()
        previous_pose, previous_motion, interrupted = self._transition_source(now)
        if self.state == "sleep":
            self.sleep_choice = "auto"
            self.sleep_pose = "prone"
            self.next_sleep_turn = float("inf")
        elif state == "sleep":
            if self.sleep_choice == "auto":
                self.next_sleep_turn = now + 8
            elif self.sleep_choice == "belly":
                # Lie on one side first, then roll once the shoulders are down.
                self.sleep_pose = "flat"
                self.next_sleep_turn = now + 0.4
            else:
                self.sleep_pose = self.sleep_choice
        if self._has_face_mark():
            # A cheek or crown must not jump to the generic icon slot on interruption.
            self.emotion = None
        elif self.emotion is not None:
            self.emotion.stop(now)
        self.roam_until = 0
        self.state = state
        self.state_since = now
        if state == "zoomies":
            self._start_zoomies()
        self._begin_pose_transition(
            previous_pose, previous_motion, snapshot=interrupted, started=now
        )
        self._effect_events = list(spec.events)
        self._show_mark(state, now)
        self._emit_specs(spec.particles)
        if state == "idle":
            self.next_idle_action = self.state_since + self.bond.idle_delay(random)
        self._update_mask()
        self.controls_changed.emit()
        self.update()

    def _interact(self, state: str | None = None) -> None:
        self.last_interaction = time.monotonic()
        self.missed_you = False
        self.next_roam = self.last_interaction + 8
        self.next_idle_action = self.last_interaction + self.bond.idle_delay(random)
        self.next_ambient = self.last_interaction + self.bond.ambient_delay(random)
        if self.perch is not None and state != "perch":
            state = "perch"
        if state:
            self._set_state(state)
        elif self.state in {"sleep", "yawn", "lie"}:
            self._set_state("idle")
        self.roam_until = 0

    def say(self, text: str, seconds: float = 2.8) -> None:
        self.bubble = text
        self.bubble_until = time.monotonic() + seconds
        self._update_mask()
        self.update()

    def _tick(self) -> None:
        if self._hidden:
            return
        now = time.monotonic()
        dt = min(0.08, max(0.0, now - self.last_tick_at))
        self.last_tick_at = now
        self._advance_effects(now, dt)
        self._advance_drop(now)
        if self.game_mode != "off":
            self._update_game(now, dt)
        if self.state == "zoomies":
            self._advance_zoomies(now)
        transition = TIMED_TRANSITIONS.get(self.state)
        if transition is not None:
            duration, next_state = transition
            # A press just before the last frame still counts as being caught.
            pending = self.state in behavior.CAUGHT_LINES and (
                self.press_global is not None or self.click_timer.isActive()
            )
            if not pending and now - self.state_since > duration:
                self._set_state(next_state)
        if self.perch is not None and self.state == "idle":
            self._set_state("perch")
        if self.state == "sleep" and now >= self.next_sleep_turn:
            if self.sleep_choice != "auto" or not self.desktop.paused:
                pose = SLEEP_POSES[self.sleep_pose].next_pose
                self._change_sleep_pose(
                    pose if self.sleep_choice == "auto" else self.sleep_choice, now
                )
        if self.settings.rest_reminders and now >= self.next_rest:
            self._remind_to_rest(now)
        if not self.desktop.paused and self.perch is None:
            self._advance_idle(now, dt)
        self.update()

    def _remind_to_rest(self, now: float) -> None:
        """Wait for a quiet moment, combining all missed intervals into one reminder."""
        if (
            self.desktop.paused
            or self.dragging
            or self.press_global is not None
            or self.game_mode != "off"
            or self.state not in {"idle", "sleep", "perch"}
            or self.bubble
            or self.click_timer.isActive()
        ):
            return
        message = REST_LINES[self.rest_index]
        if self.perch is not None:
            # The compact ledge window has no room above the ears for a bubble.
            controls = self.desktop_controls
            if (
                controls is None
                or not controls.tray.isVisible()
                or not controls.tray.supportsMessages()
            ):
                self.next_rest = now + 5
                return
            controls.tray.setProperty("notificationKind", "rest")
            controls.tray.showMessage(f"{self.settings.pet_name} · 休息提醒", message)
        else:
            self.ambient_reply = ""
            if self.state == "idle":
                self._interact("listen")
            self.say(message, 10)
        self.rest_index = (self.rest_index + 1) % len(REST_LINES)
        self.next_rest = now + self.settings.rest_minutes * 60

    def _advance_idle(self, now: float, dt: float) -> None:
        if self.state != "idle" or self.game_mode != "off" or self.hovered or self.dragging:
            return
        idle_for = now - self.last_interaction
        if idle_for > self.settings.idle_seconds:
            self.ambient_reply = ""
            self._set_state("yawn")
            if self.settings.ambient_chatter:
                self._scene_line("yawn", 2.3)
            return
        if self.bubble:
            if self.roam_until:
                self._advance_roaming(now, dt)
            return
        hunger_due = self.bond.hungry and now >= self.next_hunger_hint and idle_for >= 5
        waiting = not self.missed_you and idle_for >= max(20, self.settings.idle_seconds * 0.7)
        if (
            self.settings.ambient_chatter
            and (now >= self.next_ambient or hunger_due or waiting)
            and idle_for < self.settings.idle_seconds - (4 if waiting else 8)
        ):
            self._ambient_event(now, waiting=waiting)
            return
        self._advance_roaming(now, dt)
        if (
            now >= self.roam_until
            and now >= self.next_idle_action
            and idle_for < self.settings.idle_seconds - 3
        ):
            remaining = self.settings.idle_seconds - idle_for
            play = tuple(
                key
                for key, pose in IDLE_PLAY.items()
                if pose.duration < remaining
                and (key != "zoomies" or (self.settings.roam and not self.desktop.locked))
                and (key != "sneak_snack" or not self.bond.full)
            )
            self.last_idle_action = behavior.idle_gesture(
                self.bond, self.last_idle_action, play=play
            )
            if self.last_idle_action in IDLE_PLAY:
                self._start_idle_play(self.last_idle_action, automatic=True)
            else:
                self._set_state(self.last_idle_action)

    def _scene_line(self, scene: str, seconds: float = 2.8) -> None:
        lines = behavior.SCENE_LINES[scene]
        self.last_scene_line = random.choice(
            [line for line in lines if line != self.last_scene_line]
        )
        self.say(self.last_scene_line, seconds)

    def play_alone(self, name: str) -> None:
        """Preview the same short actions the pet can start while idle."""
        if name not in IDLE_PLAY or self.dragging or self.drop_from_y is not None:
            return
        reason = self.action_block_reason()
        if reason or (name == "zoomies" and self.desktop.locked):
            self.say(reason or "请先解锁位置")
            return
        if self._hidden:
            self.show_pet()
        self._prepare_action()
        self._start_idle_play(name, automatic=False)

    def _start_idle_play(self, name: str, *, automatic: bool) -> None:
        self.ambient_reply = ""
        if automatic:
            self._set_state(name)
        else:
            self._interact(name)
        self.next_roam = max(self.next_roam, self.state_since + IDLE_PLAY[name].duration + 3)
        if not automatic or self.settings.ambient_chatter:
            self._scene_line(name)

    def _stop_roaming(self, now: float) -> None:
        previous, motion, snapshot = self._transition_source(now)
        self.roam_until = 0
        self._begin_pose_transition(previous, motion, snapshot=snapshot, started=now)

    def _advance_roaming(self, now: float, dt: float) -> None:
        if not self.settings.roam or self.desktop.locked:
            return
        if self.roam_until and now >= self.roam_until:
            self._stop_roaming(now)
        if not self.roam_until and now >= self.next_roam:
            previous, motion, snapshot = self._transition_source(now)
            self.roam_started = now
            self.walk_distance = 0
            self.roam_x = float(self.x())
            self.roam_until = now + random.uniform(1.6, 3.0)
            self.next_idle_action = self.roam_until + self.bond.idle_delay(random)
            self.direction = random.choice((-1, 1))
            self.next_roam = now + random.uniform(11, 20)
            self._begin_pose_transition(previous, motion, snapshot=snapshot, started=now)
            if self.settings.ambient_chatter and random.random() < 0.35:
                self._scene_line("roam", 1.8)
        if now >= self.roam_until:
            return
        if sys.platform != "darwin":
            self._update_mask()
        bounds = self._screen().availableGeometry()
        ramp = min(1.0, (now - self.roam_started) / 0.25, (self.roam_until - now) / 0.25)
        self.roam_x += self.direction * 50 * dt * max(0.0, ramp)
        candidate = round(self.roam_x)
        if bounds.left() <= candidate <= bounds.right() - self.width() + 1:
            self.walk_distance += abs(candidate - self.x())
            self.move(candidate, self.y())
        else:
            self._stop_roaming(now)
            self.next_idle_action = now + self.bond.idle_delay(random)

    def _ambient_event(self, now: float, *, waiting: bool = False) -> None:
        self.next_ambient = now + self.bond.ambient_delay(random)
        hunger_due = self.bond.hungry and now >= self.next_hunger_hint
        if hunger_due:
            self.next_hunger_hint = now + behavior.HUNGER_COOLDOWN
        elif waiting:
            self.missed_you = True
        response = behavior.ambient_response(
            self.bond, hunger_due=hunger_due, previous=self.last_ambient_text, waiting=waiting
        )
        self.last_ambient_text = response.text
        self.ambient_reply = response.reply
        self.ambient_reply_until = now + behavior.REPLY_WINDOW
        self._set_state(response.state)
        self.say(response.text, 3)

    def _prepare_action(self) -> None:
        """Yield the current game and leave an unlocked ledge for a full-body action."""
        self._cancel_game()
        if self.perch is not None and not self.desktop.locked:
            self._leave_perch()

    def offer_handshake(self) -> None:
        self._prepare_action()
        self._interact("handshake_offer")
        self.say("来，点我握个爪！", 3)

    def _update_cursor(self) -> None:
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if self.desktop.locked
            else Qt.CursorShape.OpenHandCursor
        )

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.hovered = True
        if self.state == "idle" or (
            self.state == "sleep" and time.monotonic() - self.state_since > 0.5
        ):
            self._interact("look")
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.hovered = False
        super().leaveEvent(event)

    def _cancel_clicks(self) -> None:
        self.click_timer.stop()
        self.click_count = 0

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.click_timer.stop()
            self._squash = (time.monotonic(), 0.045, 0.17, "y")
            self.update()
            self.press_global = event.globalPosition().toPoint()
            self.pressed_head = self._head_hit(event.position())
            self.drag_offset = self.press_global - self.pos()
            self.dragging = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self.press_global is not None and event.buttons() & Qt.MouseButton.LeftButton:
            point = event.globalPosition().toPoint()
            distance = (point - self.press_global).manhattanLength()
            if not self.dragging and distance >= QApplication.startDragDistance():
                if self.desktop.locked:
                    self._cancel_clicks()
                    self.press_global = None
                    event.accept()
                    return
                self.dragging = True
                self.dragged_mischief = behavior.CAUGHT_LINES.get(self.state, "")
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._cancel_game()
                if self.perch is not None:
                    old_width = self.width()
                    old_height = self.normal_height
                    self._leave_perch(to_desktop=False)
                    self.drag_offset += QPoint(
                        (self.width() - old_width) // 2, self.normal_height - old_height
                    )
                self.drag_sample_x = self.x()
                self.drag_tilt = 0.0
                self._rest_y = None
                self.drop_from_y = None
                self._interact("drag")
                self.say("哇，被拎起来啦！", 1.4)
            if self.dragging:
                destination = point - self.drag_offset
                destination.setY(min(destination.y(), self._floor_y()))
                self.move(destination)
                self._sync_ground_span()
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        if self.press_global is None and not self.dragging:
            return
        self.press_global = None
        if self.dragging:
            self._finish_drag(event.globalPosition().toPoint())
            if self.dragged_mischief and self.perch is None:
                self._caught(self.dragged_mischief)
            self.dragged_mischief = ""
            return
        now = time.monotonic()
        self.click_count += 1
        self.last_click = now
        if self.click_count >= 3:
            self.click_count = 0
            self.bond.reward("poke")
            self._interact("annoyed")
            self._scene_line("annoyed", 2.4)
        else:
            self.click_timer.start(QApplication.doubleClickInterval())

    def _resolve_click(self, stamp: float) -> None:
        if stamp != self.last_click:
            return
        count = self.click_count
        self.click_count = 0
        if count == 1:
            self.pet_once(head=self.pressed_head)
        elif count == 2:
            self.open_chat()

    def _caught(self, words: str) -> None:
        self.ambient_reply = ""
        self._interact("annoyed")
        self.say(words, 2.8)

    def pet_once(self, *, head: bool = False) -> None:
        self._cancel_clicks()
        if self._hidden:
            self.show_pet()
        if self.state in behavior.CAUGHT_LINES:
            self._caught(behavior.CAUGHT_LINES[self.state])
            return
        if self.state in {"paw", "handshake_offer"}:
            self.bond.reward("handshake")
            self._interact("handshake")
            self.say("握手成功！好朋友！", 2)
            return
        self.bond.reward("pet")
        if self.perch is not None:
            self._interact("perch")
            if self.settings.effects:
                self.emotion = EmotionMark("heart", time.monotonic(), 1.4)
            return
        if self.ambient_reply and time.monotonic() < self.ambient_reply_until:
            reply = self.ambient_reply
            self.ambient_reply = ""
            self._interact("happy")
            self.say(reply, 2.5)
            return
        state, words = behavior.click_reaction(
            self.bond.level,
            self.head_pat_index if head else self.reaction_index,
            intimacy=self.bond.intimacy,
            head=head,
        )
        if head:
            self.head_pat_index += 1
        else:
            self.reaction_index += 1
        self._interact(state)
        self.say(words, 2.8)

    def populate_menu(self, menu: QMenu) -> None:
        self._refresh_care()
        actions.populate_menu(menu, self)

    def add_control_actions(self, menu: QMenu) -> None:
        actions.add_control_actions(menu, self)

    def add_placement_actions(self, menu: QMenu) -> None:
        actions.add_placement_actions(menu, self)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._cancel_clicks()
        menu = QMenu(self)
        menu.setStyleSheet(STYLE)
        self.populate_menu(menu)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def feed(self) -> None:
        self.action("eat", "嗷呜，谢谢你！")

    def action_block_reason(self) -> str:
        if self.desktop.paused:
            return "请先恢复活动"
        if self.game_mode != "off":
            return "请先结束游戏"
        if self.perch is not None and self.desktop.locked:
            return "请先解锁位置"
        return ""

    def cast_spell(self, spell: str) -> None:
        if spell not in SPELLS or self.dragging or self.drop_from_y is not None:
            return
        reason = self.action_block_reason()
        if reason:
            self.say(reason)
            return
        if self._hidden:
            self.show_pet()
        self._prepare_action()
        self.bubble = self.ambient_reply = ""
        self.particles.clear()
        self.emotion = None
        self._interact(spell)

    def action(self, state: str, words: str) -> None:
        if state == "eat":
            self.ambient_reply = ""
            if not self.bond.reward("feed"):
                self._care_reaction(*behavior.FULL_REACTION)
                return
            if self.bond.full:
                words = "吃得好饱，真满足！"
            if self._hidden:
                self.show_pet()
        elif state == "play":
            self.bond.reward("ball")
        self._prepare_action()
        if state == "eat" and self.perch is not None:
            self._care_reaction("satisfied", words)
            return
        self._interact(state)
        self.say(words)

    def sleep(self) -> None:
        self.sleep_in("auto")

    def sleep_in(self, pose: str) -> None:
        """Select a pose for this nap only. Automatic sleep keeps the yawn sequence."""
        if pose not in SLEEP_CHOICES:
            raise ValueError(f"未知睡姿：{pose}")
        self._prepare_action()
        if self._hidden:
            self.show_pet()
        if self.perch is not None:
            self.say("先解锁位置，我才能躺下哦。")
            self.controls_changed.emit()
            return
        self.ambient_reply = ""
        self.sleep_choice = pose
        if self.state == "sleep":
            self._change_sleep_pose(self.sleep_pose if pose == "auto" else pose, time.monotonic())
        else:
            self._interact("yawn" if pose == "auto" else "sleep")
            self.say("晚安，做个好梦。", 1.5)

    def _change_sleep_pose(self, pose: str, now: float) -> None:
        if pose != self.sleep_pose:
            self._turn_in_sleep(pose, now)
        self.next_sleep_turn = (
            now + SLEEP_POSES[pose].seconds if self.sleep_choice == "auto" else float("inf")
        )
        self.controls_changed.emit()
        self.update()

    def open_chat(self) -> None:
        self._cancel_game()
        self._interact(behavior.chat_pose(self.state))
        if self.chat is None:
            self.chat = ChatDialog(self.settings, bond=self.bond, knowledge=self.knowledge)
            self.chat.settings_changed.connect(self._apply_settings)
            self.controls_changed.connect(self.chat._refresh_bond)
            self.chat.answer_ready.connect(self._chat_answered)
        self.chat.show()
        self.chat.raise_()
        self.chat.activateWindow()
        self.chat.input.setFocus()

    def _chat_answered(self, response: ChatResponse) -> None:
        action = response.action
        if action in SPELLS:
            self.cast_spell(action)
            return
        if action == "eat":
            self.feed()
            return
        if action in {"sleep", "handshake"}:
            self._prepare_action()
            if action == "handshake":
                self.bond.reward("handshake")
            self._interact(action)
        elif action == "play":
            self.start_fetch_game()
        else:
            self._cancel_game()
            self._interact(behavior.chat_pose(self.state, action, response.emotion))
        if self.settings.effects and action != "sleep" and not POSES[self.state].mark:
            mark = behavior.CHAT_MARKS.get(response.emotion)
            if mark is not None:
                self.emotion = EmotionMark(mark, time.monotonic(), 1.6)
        self.say(response.reply[:36] + ("…" if len(response.reply) > 36 else ""), 3)

    def open_settings(self) -> None:
        self._cancel_clicks()
        dialog = SettingsDialog(self.settings)
        if dialog.exec() == dialog.DialogCode.Accepted:
            self._apply_settings(dialog.settings)

    def _apply_settings(self, settings: Settings) -> None:
        self._cancel_game()
        if self.state == "zoomies":
            self._set_state("idle")
        old_bottom = self.y() + self.normal_height
        if (settings.rest_reminders, settings.rest_minutes) != (
            self.settings.rest_reminders,
            self.settings.rest_minutes,
        ):
            self.next_rest = time.monotonic() + settings.rest_minutes * 60
        self.settings = settings
        self.set_effects_enabled(settings.effects)
        self._resize_pet()
        if self.roam_until and not settings.roam:
            self._set_state("idle")
        self.move(self.x(), old_bottom - self.normal_height)
        if self.perch is not None:
            self.move(self._perch_position(self.perch))
        elif self._rest_y is not None:
            self._rest_y = self.y()
        if self.chat is not None:
            self.chat.settings = self.settings
            self.chat._refresh_identity()
        self.controls_changed.emit()
        self.say("新设置记住啦！")
        self._save_position()

    def shutdown(self) -> None:
        self._cancel_clicks()
        self.care_timer.stop()
        self.bond.advance()
        self.bond.save()
        self._save_position()
        self.position_timer.stop()
        self.perch_timer.stop()
        self.tick_timer.stop()
        self._cancel_game()
        if self.chat is not None and self.chat.worker is not None:
            self.chat.worker.resolve_approval(False)
            self.chat.worker.wait(46_000)
        if self.desktop_controls is not None:
            self.desktop_controls.tray.hide()
            self.desktop_controls.panel.hide()
