"""A coordinator just real enough to run a whole wake-up."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.herold.alarm import AlarmManager
from custom_components.herold.alarm_controls import AlarmControls
from custom_components.herold.alarm_output import AlarmOutput
from custom_components.herold.models import Alarm, Room
from custom_components.herold.volume import VolumeController
from custom_components.herold.wake_sensors import WakeSensors

PLAYER = "media_player.bedroom"
SATELLITE = "assist_satellite.bedroom"
BED = "binary_sensor.bed"
HALLWAY = "binary_sensor.hallway"


class AlarmCoordinator:
    """The parts of HeroldCoordinator the alarm clock talks to."""

    def __init__(
        self,
        hass,
        config: dict[str, Any] | None = None,
        room: Room | None = None,
        store: SimpleNamespace | None = None,
    ) -> None:
        self.hass = hass
        self.entry = SimpleNamespace(entry_id="test")
        self.config = config or {}
        self.room = room
        self.store = store or SimpleNamespace(
            alarms={}, bed={}, async_schedule_save=lambda: None
        )
        self.volume = VolumeController(hass)
        self.history: list[dict[str, Any]] = []
        self.pushed: list[str] = []
        self.wake_sensors = WakeSensors(self)
        self.alarm_controls = AlarmControls(self)
        self.alarm_output = AlarmOutput(self)
        self.alarms = AlarmManager(self)

    @property
    def in_bed(self) -> bool:
        return self.wake_sensors.in_bed is True

    async def async_get_alarm_room(self, alarm: Alarm | None = None) -> Room | None:
        return self.room

    def describe_alarm_target(self, alarm: Alarm | None = None) -> str:
        return "Bedroom"

    def add_history(self, kind: str, summary: str, **extra: Any) -> None:
        self.history.append({"kind": kind, "summary": summary, **extra})

    async def async_alarm_push(self, message: str) -> None:
        self.pushed.append(message)

    async def async_setup(self) -> None:
        self.wake_sensors.async_setup()
        self.alarm_controls.async_setup()
        await self.alarms.async_setup()

    async def async_shutdown(self) -> None:
        self.wake_sensors.async_shutdown()
        self.alarm_controls.async_shutdown()
        await self.alarms.async_shutdown()

    @property
    def kinds(self) -> list[str]:
        """The history kinds in the order they were written."""
        return [entry["kind"] for entry in self.history]


def record_services(hass, *services: tuple[str, str]) -> list[tuple[str, str, dict]]:
    """Register fake services and return the list their calls end up in."""
    recorded: list[tuple[str, str, dict]] = []

    def _register(domain: str, service: str) -> None:
        async def _handler(call):
            recorded.append((domain, service, dict(call.data)))

        hass.services.async_register(domain, service, _handler)

    for domain, service in services:
        _register(domain, service)
    return recorded


async def advance(hass, freezer, seconds: float) -> None:
    """Let time pass and everything due in it happen."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
