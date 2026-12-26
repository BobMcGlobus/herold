"""A sunrise made of ordinary lamps.

One call with ``brightness_pct: 60, transition: 60`` is not a sunrise but a
light being switched on slowly, nineteen minutes too early. This climbs over
the whole lead time instead: from a barely visible warm glow to the
configured brightness, along a curve that looks even to a sleeping eye.

Three rules keep it polite:

* it never dims — a lamp already brighter than the sunrise is left alone,
* a lamp switched off by hand stays off,
* the position is computed from the clock, so a restart in the middle picks
  up where the sun would be by now.
"""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import SUNRISE_KELVIN, SUNRISE_STEPS

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


def level_at(position: float, peak: int) -> tuple[int, int]:
    """Return (brightness %, Kelvin) at a position between 0 and 1.

    Quadratic, because the eye is roughly logarithmic: a linear ramp looks
    like a jump at the start and like nothing at all at the end.
    """
    position = min(max(position, 0.0), 1.0)
    warm, neutral = SUNRISE_KELVIN
    brightness = max(1, round(1 + (peak - 1) * position**2))
    return brightness, round(warm + (neutral - warm) * position)


class Sunrise:
    """Raises a set of lights until the alarm rings."""

    def __init__(
        self,
        hass: HomeAssistant,
        entities: list[str],
        start: datetime,
        end: datetime,
        peak: int,
    ) -> None:
        self.hass = hass
        self.lights = [item for item in entities if item.startswith("light.")]
        self.scenes = [item for item in entities if item.startswith("scene.")]
        self.start = start
        self.end = end
        self.peak = peak
        seconds = max((end - start).total_seconds(), 1.0)
        self._step = min(60.0, max(10.0, seconds / SUNRISE_STEPS))
        self._lit: set[str] = set()
        self._unsub: Callable[[], None] | None = None

    async def async_start(self) -> None:
        """Take the first step now and the rest on a timer."""
        for scene in self.scenes:
            # A scene has no "a bit of it"; it can only fade in.
            await self._async_call(
                "scene", {"entity_id": scene, "transition": 60}
            )
        if not self.lights:
            return

        @callback
        def _tick(now: datetime) -> None:
            self.hass.async_create_task(self._async_step(now))

        self._unsub = async_track_time_interval(
            self.hass, _tick, timedelta(seconds=self._step)
        )
        await self._async_step(dt_util.utcnow())

    @callback
    def stop(self) -> None:
        """Stop climbing and leave the lights where they are."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    async def async_finish(self) -> None:
        """Go straight to full brightness — the alarm rings now."""
        self.stop()
        for entity_id in self.lights:
            await self._async_set(entity_id, 1.0, 3)

    async def _async_step(self, now: datetime) -> None:
        if self._unsub is None:
            return
        if now >= self.end:
            self.stop()
        total = (self.end - self.start).total_seconds() or 1.0
        # Aim for where the sun is when this step's transition has finished.
        ahead = (now - self.start).total_seconds() + self._step
        for entity_id in list(self.lights):
            await self._async_set(entity_id, ahead / total, round(self._step))

    async def _async_set(
        self, entity_id: str, position: float, transition: int
    ) -> None:
        state = self.hass.states.get(entity_id)
        if entity_id in self._lit and state is not None and state.state == STATE_OFF:
            _LOGGER.debug("%s was switched off by hand, leaving it", entity_id)
            self.lights.remove(entity_id)
            return
        brightness, kelvin = level_at(position, self.peak)
        attributes = state.attributes if state is not None else {}
        if state is not None and state.state == STATE_ON:
            current = attributes.get("brightness")
            if current is not None and current / 2.55 > brightness + 1:
                return
        data: dict[str, Any] = {
            "entity_id": entity_id,
            "brightness_pct": brightness,
            "transition": transition,
        }
        if "color_temp" in (attributes.get("supported_color_modes") or []):
            low = attributes.get("min_color_temp_kelvin") or kelvin
            high = attributes.get("max_color_temp_kelvin") or kelvin
            data["color_temp_kelvin"] = min(max(kelvin, low), high)
        if await self._async_call("light", data):
            self._lit.add(entity_id)

    async def _async_call(self, domain: str, data: dict[str, Any]) -> bool:
        try:
            await self.hass.services.async_call(
                domain, "turn_on", data, blocking=True
            )
        except HomeAssistantError as err:
            _LOGGER.warning("Sunrise: %s failed: %s", data["entity_id"], err)
            return False
        return True
