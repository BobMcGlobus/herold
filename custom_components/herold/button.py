"""Buttons for the Herold integration.

Waiting until 06:30 to discover that the speaker is muted or that the wrong
blind opens is a bad way to learn it, so the alarm is testable on demand —
here as buttons, in the card as chips, and via `herold.alarm_test`.

Snooze and dismiss are buttons, too: that is what makes them reachable from
any dashboard, wall switch automation or voice assistant.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity

from .const import (
    DOMAIN,
    PRIORITY_NORMAL,
    TEST_NOTIFICATION_MESSAGE,
    TEST_SCOPE_LIGHT,
    TEST_SCOPE_SOUND,
)
from .entity import HeroldEntity
from .models import Notification

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import HeroldCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the button platform."""
    coordinator: HeroldCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            HeroldTestButton(coordinator),
            HeroldAlarmTestButton(coordinator, TEST_SCOPE_SOUND),
            HeroldAlarmTestButton(coordinator, TEST_SCOPE_LIGHT),
            HeroldAlarmSnoozeButton(coordinator),
            HeroldAlarmDismissButton(coordinator),
        ]
    )


class HeroldTestButton(HeroldEntity, ButtonEntity):
    """Sends a P2 test notification through the full dispatch pipeline."""

    _attr_translation_key = "test"
    _attr_icon = "mdi:bell-ring"

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_test"

    async def async_press(self) -> None:
        """Send the test notification."""
        notification = Notification(
            message=TEST_NOTIFICATION_MESSAGE, priority=PRIORITY_NORMAL
        )
        await self.coordinator.async_send(notification)


class HeroldAlarmTestButton(HeroldEntity, ButtonEntity):
    """Runs the alarm's sound or its sunrise light once, right now."""

    _ICONS = {
        TEST_SCOPE_SOUND: "mdi:volume-high",
        TEST_SCOPE_LIGHT: "mdi:lightbulb-on",
    }

    def __init__(self, coordinator: HeroldCoordinator, scope: str) -> None:
        super().__init__(coordinator)
        self._scope = scope
        self._attr_translation_key = f"alarm_test_{scope}"
        self._attr_icon = self._ICONS[scope]
        self._attr_unique_id = f"{coordinator.entry.entry_id}_alarm_test_{scope}"

    async def async_press(self) -> None:
        """Test the alarm with the standard settings."""
        await self.coordinator.alarm_output.async_test(None, scope=self._scope)


class HeroldAlarmSnoozeButton(HeroldEntity, ButtonEntity):
    """Snoozes whatever is ringing."""

    _attr_translation_key = "alarm_snooze"
    _attr_icon = "mdi:alarm-snooze"

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_alarm_snooze"

    async def async_press(self) -> None:
        """Snooze with the configured length."""
        await self.coordinator.alarms.async_snooze()


class HeroldAlarmDismissButton(HeroldEntity, ButtonEntity):
    """Says "I'm awake" — with the same bed check as everywhere else."""

    _attr_translation_key = "alarm_dismiss"
    _attr_icon = "mdi:alarm-off"

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_alarm_dismiss"

    async def async_press(self) -> None:
        """Dismiss the ringing alarm."""
        await self.coordinator.alarms.async_dismiss()
