"""Persistent mood, familiarity and appetite for the desktop companion."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from deskpaw.config.paths import settings_path

from .storage import read_json_object, write_json_object

CARE_INTERVAL = 10 * 60
MAX_CATCH_UP = 8 * 60 * 60 // CARE_INTERVAL
HUNGRY_AT = 25
FULL_AT = 90
INITIAL_SATIETY = 65


class Reward(NamedTuple):
    mood: int
    intimacy: int
    satiety: int = 0


ACTIVITIES = {
    "feed": Reward(14, 3, 30),
    "pet": Reward(6, 2),
    "ball": Reward(12, 4, -3),
    "handshake": Reward(8, 3),
    "frisbee": Reward(12, 4, -3),
    "light": Reward(3, 1, -1),
    "snack": Reward(10, 3, 10),
    "poke": Reward(-4, 0),
}


class Mood(NamedTuple):
    minimum: int
    level: str
    name: str
    ambient_seconds: tuple[int, int]
    idle_seconds: tuple[int, int]


# Highest qualifying threshold wins, including when a single interaction skips a tier.
MOODS = (
    Mood(90, "cheerful", "雀跃", (14, 25), (3, 6)),
    Mood(70, "happy", "开心", (18, 32), (4, 8)),
    Mood(35, "normal", "平静", (24, 42), (5, 10)),
    Mood(20, "quiet", "低落", (42, 65), (9, 15)),
    Mood(0, "sad", "沮丧", (50, 75), (11, 18)),
)


def bond_path() -> Path:
    return settings_path().with_name("bond.json")


@dataclass
class Bond:
    mood: int = 50
    intimacy: int = 0
    path: Path | None = field(default=None, repr=False, compare=False)
    satiety: int = INITIAL_SATIETY
    updated_at: float = field(default_factory=lambda: time.time(), compare=False)
    save_failed: bool = field(default=False, init=False, repr=False, compare=False)

    @classmethod
    def load(cls, path: Path | None = None) -> Bond:
        path = path or bond_path()
        data = read_json_object(path)
        now = time.time()
        stamp = data.get("updated_at")
        if type(stamp) not in (int, float) or not 0 < stamp <= now:
            stamp = now
        bond = cls(
            mood=_score(data.get("mood"), 50),
            intimacy=_score(data.get("intimacy"), 0),
            path=path,
            satiety=_score(data.get("satiety"), INITIAL_SATIETY),
            updated_at=stamp,
        )
        bond.advance(now)
        return bond

    def advance(self, now: float | None = None) -> bool:
        """Account for whole intervals, retaining partial time across meals and restarts."""
        now = time.time() if now is None else now
        if now < self.updated_at:
            self.updated_at = now
            return True
        steps = int((now - self.updated_at) // CARE_INTERVAL)
        if not steps:
            return False
        self.updated_at += steps * CARE_INTERVAL
        for _ in range(min(steps, MAX_CATCH_UP)):
            self.satiety = max(0, self.satiety - 1)
            target = 15 if self.hungry else 50
            self.mood += max(-1, min(1, target - self.mood))
        return True

    def reward(self, activity: str) -> bool:
        """Apply an interaction. A full pet declines another serving."""
        mood, intimacy, food = ACTIVITIES[activity]
        elapsed = self.advance()
        if food > 0 and self.full:
            if elapsed:
                self.save()
            return False
        self.mood = _score(self.mood + mood, 50)
        self.intimacy = _score(self.intimacy + intimacy, 0)
        self.satiety = _score(self.satiety + food, INITIAL_SATIETY)
        self.save()
        return True

    def save(self) -> None:
        if self.path is None:
            return
        try:
            write_json_object(
                self.path,
                {
                    "mood": self.mood,
                    "intimacy": self.intimacy,
                    "satiety": self.satiety,
                    "updated_at": self.updated_at,
                },
            )
        except OSError:
            # Keep the in-memory interaction and retry on the next care tick.
            self.save_failed = True
        else:
            self.save_failed = False

    @property
    def hungry(self) -> bool:
        return self.satiety <= HUNGRY_AT

    @property
    def full(self) -> bool:
        return self.satiety >= FULL_AT

    @property
    def appetite(self) -> str:
        if self.hungry:
            return "饿了"
        if self.full:
            return "吃饱了"
        return "刚刚好" if self.satiety >= 50 else "有点饿"

    @property
    def current_mood(self) -> Mood:
        return next((tier for tier in MOODS if self.mood >= tier.minimum), MOODS[-1])

    @property
    def level(self) -> str:
        return self.current_mood.level

    @property
    def mood_name(self) -> str:
        return self.current_mood.name

    def ambient_delay(self, rng) -> float:
        return rng.uniform(*self.current_mood.ambient_seconds)

    def idle_delay(self, rng) -> float:
        return rng.uniform(*self.current_mood.idle_seconds)


def _score(value: object, default: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError, OverflowError):
        return default
