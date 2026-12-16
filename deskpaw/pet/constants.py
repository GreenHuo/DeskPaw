"""The sprite, duration, successor, panel label and effects for each pet action."""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

# Seconds from the start of the action and peak height at 100% scale.
SKIP_ARCS = ((0.32, 32), (0.88, 22))
SKIP_AIR_TIME = 0.42
BOUNCE_TAKEOFF = 0.12
BOUNCE_LANDING = 0.55


class FrameLoop(NamedTuple):
    alternate: str
    period: float


@dataclass(frozen=True)
class Pose:
    sprite: str = "pet"
    duration: float | None = None
    after: str = "idle"
    label: str = "陪伴中"
    mark: tuple[str, float | None] | None = None
    particles: tuple[tuple[str, int, str], ...] = ()
    events: tuple[tuple[float, str], ...] = ()
    loop: FrameLoop | None = None


MOOD_GESTURES = {
    "sigh": Pose("sit_blink", 2.1, label="叹气中", mark=("tear", 1.6)),
    "nuzzle": Pose("sit_scratch", 1.8, label="想贴贴", mark=("heart", 1.4)),
    "listen": Pose("sit_look", 1.8, label="在听呢", mark=("question", 1.4)),
    "wiggle": Pose(
        "happy", 1.9, label="摇摆中", mark=("note", 1.5), particles=(("note", 2, "head"),)
    ),
    "skip": Pose(
        "happy",
        1.7,
        label="蹦跳中",
        mark=("sparkle", 1.4),
        events=tuple((start, "joy") for start, _ in SKIP_ARCS),
    ),
    "sniff": Pose("side_sit", 2.0, label="闻一闻", mark=("bowl", 1.7)),
    "satisfied": Pose("sit_blink", 1.6, label="好满足", mark=("heart", 1.1)),
}

POSES = {
    **MOOD_GESTURES,
    "idle": Pose("sit"),
    "idle_blink": Pose("sit_blink", 0.24),
    "idle_glance": Pose("sit_look", 1.35),
    "idle_scratch": Pose("sit_scratch", 1.75),
    "look": Pose("sit_look", 1.5),
    "paw": Pose("paw", 1.5),
    "handshake_offer": Pose("paw", 4, label="等你握爪"),
    "handshake": Pose(
        "paw",
        1.5,
        label="握爪中",
        mark=("heart", 1.4),
        particles=(("heart", 3, "head"),),
        loop=FrameLoop("pet", 0.16),
    ),
    "happy": Pose("happy", 1.5, mark=("heart", 1.4), particles=(("heart", 3, "head"),)),
    "play": Pose("happy", 1.5, mark=("note", 1.6), particles=(("note", 2, "head"),)),
    "annoyed": Pose("back", 3, mark=("anger", 1.6)),
    "dizzy": Pose(duration=1.5, mark=("star", None)),
    "drag": Pose("lift", mark=("exclaim", 0.8), loop=FrameLoop("lift_b", 0.18)),
    "drop": Pose("lift"),
    "tumble": Pose("lift"),
    "bounce": Pose(
        duration=1.5, events=((BOUNCE_TAKEOFF, "takeoff"), (BOUNCE_LANDING, "bounce_land"))
    ),
    "eat": Pose(
        duration=1.5, after="satisfied", label="吃饭中", events=((0, "crumbs"), (0.65, "crumbs"))
    ),
    "yawn": Pose("yawn", 1.25, after="lie"),
    "lie": Pose("sleep", 1.1, after="sleep", label="休息中"),
    "sleep": Pose("sleep", label="睡梦中", mark=("snot", None)),
    "fetch": Pose(),
    "perch": Pose("peek", label="停靠中"),
}

# The motion sampler only needs these immutable values, never an image or a window.
TIMED_TRANSITIONS = {
    name: (pose.duration, pose.after) for name, pose in POSES.items() if pose.duration is not None
}

EVENT_EFFECTS = {
    "joy": {"particles": (("sparkle", 3, "head"),)},
    "drop_land": {"squash": (0.14, 0.25, "y"), "particles": (("dust", 4, "feet"),)},
    "tumble_land": {
        "squash": (0.22, 0.4, "y"),
        "particles": (("dust", 8, "feet"), ("star", 3, "head")),
    },
    "takeoff": {"particles": (("dust", 3, "feet"),)},
    "bounce_land": {"squash": (0.14, 0.25, "y"), "particles": (("dust", 5, "feet"),)},
    "fetch_stop": {"squash": (0.1, 0.25, "x")},
    "crumbs": {"particles": (("crumb", 5, "mouth"),)},
}
