"""Fetch physics in desktop pixels and seconds, with positive Y pointing down."""

from __future__ import annotations

import math
import random
from typing import NamedTuple


class Flight(NamedTuple):
    x: float
    y: float
    vx: float
    vy: float

    def land(self, floor: int) -> tuple[Flight, bool]:
        """Resolve floor impact after the dog has had a chance to catch the toy."""
        if self.y < floor:
            return self, False
        if self.vy > 110:
            return Flight(self.x, floor, self.vx * 0.72, self.vy * -0.32), False
        return Flight(self.x, floor, 0, 0), True


class FetchArea(NamedTuple):
    """Inclusive screen edges and the current toy's footprint."""

    left: int
    top: int
    right: int
    bottom: int
    toy_width: int
    toy_height: int

    @property
    def max_x(self) -> int:
        return self.right - self.toy_width + 1

    @property
    def floor(self) -> int:
        return self.bottom - self.toy_height + 1

    def launch(
        self, x: float, y: float, vx: float | None = None, vy: float | None = None
    ) -> Flight:
        """Keep pointer velocity, including zero. Generate only missing components."""
        x = float(max(self.left, min(self.max_x, x)))
        y = float(max(self.top, min(self.floor, y)))
        left_room = x - self.left
        right_room = self.right - x - self.toy_width
        if min(left_room, right_room) < 180:
            direction = 1 if right_room > left_room else -1
        else:
            direction = random.choice((-1, 1))
        if vx is None:
            vx = direction * random.uniform(320, 480)
        if vy is None:
            vy = -random.uniform(700, 950)
        return Flight(x, y, vx, vy)

    def advance(self, flight: Flight, dt: float, *, frisbee: bool) -> Flight:
        """Advance a frame and rebound from the side walls and ceiling."""
        x, y, vx, vy = flight
        vy += (360 if frisbee else 700) * dt
        x += vx * dt
        y += vy * dt
        if x < self.left or x > self.max_x:
            x = max(self.left, min(self.max_x, x))
            vx *= -0.65
        if y < self.top:
            y = float(self.top)
            vy = abs(vy) * 0.5
        return Flight(x, y, vx, vy)


def can_catch(elapsed: float, dx: float, dy: float, pet_height: int) -> bool:
    """Compare the toy center to the dog's head after a short launch delay."""
    return elapsed > 0.2 and abs(dx) < 24 and abs(dy) < max(36, pet_height * 0.45)


def running_step(
    start: tuple[int, int], target: tuple[float, float], scale: int, dt: float
) -> tuple[int, int] | None:
    """Return the next pixel position, or None when already within reach."""
    x, y = start
    dx, dy = target[0] - x, target[1] - y
    distance = math.hypot(dx, dy)
    if distance <= 5:
        return None
    step = min(distance, max(220, 280 * scale / 100) * dt)
    return round(x + dx / distance * step), round(y + dy / distance * step)
