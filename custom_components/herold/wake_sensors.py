"""What the house knows about whether somebody is still in bed.

Three kinds of evidence, in descending order of trust:

* **The bed sensor.** Only its two real readings count. ``unavailable`` and
  ``unknown`` say something about the radio link, not about the bed — taking
  them for "empty" is how a dropout of half a second ends an alarm.
* **Presence away from the bed** — bathroom, hallway, kitchen. Proof that
  needs no waiting period, as long as the bed itself does not object.
* **Movement in bed**, which marks light sleep for the smart wake window.

This module only observes. What follows from an observation is decided by
the alarm manager.
"""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import TYPE_CHECKING

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    BED_DROPOUT_SECONDS,
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_MOVEMENT_SENSOR,
    CONF_ALARM_UP_ENTITIES,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from homeassistant.core import Event, EventStateChangedData

    from .coordinator import HeroldCoordinator

_LOGGER = logging.getLogger(__name__)

_READINGS = {STATE_ON: True, STATE_OFF: False}


class WakeSensors:
    """Turns raw sensor states into "in bed", "left" and "moving"."""

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        self.coordinator = coordinator
        self._unsubs: list[Callable[[], None]] = []
        self._dropped_at: datetime | None = None

    @callback
    def async_setup(self) -> None:
        """Watch every configured sensor."""
        config = self.coordinator.config
        if bed := config.get(CONF_ALARM_BED_SENSOR):
            self._track([bed], self._async_bed_changed)
            state = self.coordinator.hass.states.get(bed)
            # No state yet is a dropout, too: it is what a restart looks like
            # until the sensor has reconnected.
            self._note_reading(_READINGS.get(state.state) if state else None)
        if up := config.get(CONF_ALARM_UP_ENTITIES):
            self._track(list(up), self._async_up_changed)
        if movement := config.get(CONF_ALARM_MOVEMENT_SENSOR):
            self._track([movement], self._async_movement_changed)

    @callback
    def async_shutdown(self) -> None:
        """Stop watching."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    def _track(
        self,
        entities: list[str],
        handler: Callable[[Event[EventStateChangedData]], None],
    ) -> None:
        self._unsubs.append(
            async_track_state_change_event(self.coordinator.hass, entities, handler)
        )

    # -- The bed -----------------------------------------------------------

    @property
    def in_bed(self) -> bool | None:
        """True, False, or None when the bed cannot tell."""
        sensor = self.coordinator.config.get(CONF_ALARM_BED_SENSOR)
        if not sensor:
            return None
        state = self.coordinator.hass.states.get(sensor)
        if state is not None and state.state in _READINGS:
            return _READINGS[state.state]
        # Dropped out. The last real reading holds for a moment — long
        # enough for a reconnect, short enough not to become a belief.
        if self._dropped_at is None or (
            dt_util.utcnow() - self._dropped_at
            > timedelta(seconds=BED_DROPOUT_SECONDS)
        ):
            return None
        return self.coordinator.store.bed.get("occupied")

    @property
    def left_at(self) -> datetime | None:
        """When the bed was last seen to go from occupied to empty."""
        raw = self.coordinator.store.bed.get("left_at")
        return dt_util.parse_datetime(raw) if raw else None

    @property
    def gone_for(self) -> timedelta | None:
        """How long ago the bed was left, or None if it is not known empty.

        Needs a witnessed departure: a sensor that has been reporting an
        empty bed all night may simply be broken, or somebody is asleep
        elsewhere.
        """
        left_at = self.left_at
        if left_at is None or self.in_bed is not False:
            return None
        return dt_util.utcnow() - left_at

    @callback
    def _note_reading(self, occupied: bool | None) -> bool:
        """Remember a real reading; True if it differs from the last one."""
        if occupied is None:
            if self._dropped_at is None:
                self._dropped_at = dt_util.utcnow()
            return False
        self._dropped_at = None
        store = self.coordinator.store
        before = store.bed.get("occupied")
        if before == occupied:
            return False
        bed = {**store.bed, "occupied": occupied}
        if before is True:
            bed["left_at"] = dt_util.utcnow().isoformat()
        store.bed = bed
        store.async_schedule_save()
        # The very first reading ever is a fact, not a change.
        return before is not None

    @callback
    def _async_bed_changed(self, event: Event[EventStateChangedData]) -> None:
        new_state = event.data["new_state"]
        reading = _READINGS.get(new_state.state) if new_state is not None else None
        if not self._note_reading(reading):
            return
        if reading:
            _LOGGER.debug("Bed occupied")
            self.coordinator.alarms.async_bed_entered()
        else:
            _LOGGER.debug("Bed left")
            self.coordinator.alarms.async_bed_left()

    # -- Presence elsewhere, movement in bed -------------------------------

    @staticmethod
    def _turned_on(event: Event[EventStateChangedData]) -> bool:
        """A genuine off → on, not a sensor coming back online."""
        old_state, new_state = event.data["old_state"], event.data["new_state"]
        return (
            old_state is not None
            and new_state is not None
            and old_state.state == STATE_OFF
            and new_state.state == STATE_ON
        )

    @callback
    def _async_up_changed(self, event: Event[EventStateChangedData]) -> None:
        if self._turned_on(event):
            self.coordinator.alarms.async_seen_up(event.data["entity_id"])

    @callback
    def _async_movement_changed(self, event: Event[EventStateChangedData]) -> None:
        if self._turned_on(event):
            self.coordinator.alarms.async_movement_in_bed()
