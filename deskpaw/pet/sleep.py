"""Postures for a single nap, independent of the pet's sleep duration."""

from typing import NamedTuple

SLEEP_CHOICES = {
    "auto": "自动换姿",
    "prone": "趴着睡",
    "curl": "蜷成一团",
    "flat": "伸展平躺",
    "belly": "四脚朝天",
}


class SleepPose(NamedTuple):
    sprite: str
    nose: tuple[float, float]
    next_pose: str
    seconds: float


# Nose anchors use the visible fur bounds, independent of transparent margins.
SLEEP_POSES = {
    "prone": SleepPose("sleep", (0.14, 0.70), "flat", 20),
    "flat": SleepPose("sleep_flat", (0.20, 0.80), "belly", 22),
    "belly": SleepPose("sleep_belly", (0.24, 0.63), "curl", 26),
    "curl": SleepPose("sleep_curl", (0.49, 0.71), "prone", 32),
}


def turn_frames(source: str, target: str) -> tuple[str, ...]:
    """Roll across the shoulder and lift the paws before exposing the belly."""
    if target == "belly":
        return ("sleep_turn",) if source == "flat" else ("sleep_flat", "sleep_turn")
    if source == "belly":
        return ("sleep_turn",) if target == "flat" else ("sleep_turn", "sleep_flat")
    return ()
