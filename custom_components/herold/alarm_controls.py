"""Reaching a ringing alarm without a dashboard.

Nobody opens an app at 06:30 to look for a button. So the buttons come to
them: a notification with *snooze* and *I'm awake* on the lock screen, and
any physical switch next to the bed.

The notification is deliberately silent. The alarm makes its own noise; the
phone is the remote control, not a second alarm.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    ALARM_STATUS_RINGING,
    ALARM_STATUS_VERIFYING,
    CONF_ALARM_DISMISS_ENTITIES,
    CONF_ALARM_PUSH,
    CONF_ALARM_SNOOZE_ENTITIES,
    CONF_MOBILE_APP_DEVICES,
    DEFAULT_ALARM_PUSH,
    EVENT_NOTIFICATION_ACTION,
    PUSH_ACTION_DISMISS,
    PUSH_ACTION_SNOOZE,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import Event, EventStateChangedData

    from .coordinator import HeroldCoordinator
    from .models import Alarm

_LOGGER = logging.getLogger(__name__)

_MISSED_TEXT = {
    "no_reaction": "Du hast nicht reagiert — der Wecker hat aufgegeben.",
    "offline": "Home Assistant war zur Weckzeit nicht erreichbar.",
}


def is_press(event: Event[EventStateChangedData]) -> bool:
    """Whether a state change means that somebody pressed something.

    Event and button entities carry the time of the last press as their
    state. Coming back from `unavailable` restores that old timestamp — a
    reconnecting switch at 06:31 must not turn the alarm off.
    """
    old_state, new_state = event.data["old_state"], event.data["new_state"]
    if old_state is None or new_state is None:
        return False
    if old_state.state == STATE_UNAVAILABLE or new_state.state in (
        STATE_UNAVAILABLE,
        STATE_UNKNOWN,
    ):
        return False
    if new_state.domain in ("binary_sensor", "input_boolean"):
        return old_state.state != STATE_ON and new_state.state == STATE_ON
    return old_state.state != new_state.state


class AlarmControls:
    """Lock-screen buttons and physical switches for the alarm."""

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        self.coordinator = coordinator
        self._unsubs: list[Callable[[], None]] = []
        self._notified: set[str] = set()

    @callback
    def async_setup(self) -> None:
        """Listen for notification actions and configured switches."""
        hass, config = self.coordinator.hass, self.coordinator.config
        self._unsubs.append(
            hass.bus.async_listen(
                EVENT_NOTIFICATION_ACTION, self._async_notification_action
            )
        )
        for key, handler in (
            (CONF_ALARM_SNOOZE_ENTITIES, self._async_snooze),
            (CONF_ALARM_DISMISS_ENTITIES, self._async_dismiss),
        ):
            if not (entities := config.get(key)):
                continue

            async def _pressed(
                event: Event[EventStateChangedData], handler: Any = handler
            ) -> None:
                if is_press(event):
                    await handler(None)

            self._unsubs.append(
                async_track_state_change_event(hass, list(entities), _pressed)
            )

    @callback
    def async_shutdown(self) -> None:
        """Stop listening."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    # -- Acting ------------------------------------------------------------

    async def _async_notification_action(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        if action.startswith(PUSH_ACTION_SNOOZE):
            await self._async_snooze(action.removeprefix(PUSH_ACTION_SNOOZE))
        elif action.startswith(PUSH_ACTION_DISMISS):
            await self._async_dismiss(action.removeprefix(PUSH_ACTION_DISMISS))

    async def _async_snooze(self, alarm_id: str | None) -> None:
        try:
            await self.coordinator.alarms.async_snooze(alarm_id)
        except HomeAssistantError as err:
            _LOGGER.debug("Snooze control ignored: %s", err)

    async def _async_dismiss(self, alarm_id: str | None) -> None:
        try:
            await self.coordinator.alarms.async_dismiss(alarm_id)
        except HomeAssistantError as err:
            # A switch by the bed is pressed on ordinary evenings, too.
            _LOGGER.debug("Dismiss control ignored: %s", err)

    # -- Notifying ---------------------------------------------------------

    @property
    def _services(self) -> list[str]:
        """Notify services of the configured phones."""
        config = self.coordinator.config
        if not config.get(CONF_ALARM_PUSH, DEFAULT_ALARM_PUSH):
            return []
        # Config stores notify entity ids; the service of the same name
        # accepts the rich payload.
        return [
            device.split(".", 1)[-1]
            for device in config.get(CONF_MOBILE_APP_DEVICES) or []
        ]

    @staticmethod
    def _tag(alarm: Alarm) -> str:
        return f"herold_alarm_{alarm.id}"

    async def async_notify_ringing(self, alarm: Alarm) -> None:
        """Put the controls on the lock screen, once per stretch of ringing."""
        if alarm.id in self._notified or not self._services:
            return
        self._notified.add(alarm.id)
        actions = [
            {"action": f"{PUSH_ACTION_DISMISS}{alarm.id}", "title": "Ich bin wach"}
        ]
        if self.coordinator.alarms.can_snooze(alarm):
            actions.insert(
                0,
                {"action": f"{PUSH_ACTION_SNOOZE}{alarm.id}", "title": "Schlummern"},
            )
        await self._async_push(
            {
                "title": f"⏰ {alarm.time} {alarm.label or 'Wecker'}",
                "message": alarm.message,
                "data": {
                    "tag": self._tag(alarm),
                    "actions": actions,
                    # iOS: visible through a focus, but without a sound.
                    "push": {
                        "interruption-level": "time-sensitive",
                        "sound": "none",
                    },
                    # Android: deliver now, and stay until it is over.
                    "ttl": 0,
                    "priority": "high",
                    "importance": "low",
                    "channel": "Herold Wecker",
                    "persistent": True,
                    "sticky": True,
                },
            }
        )
        if alarm.status not in (ALARM_STATUS_RINGING, ALARM_STATUS_VERIFYING):
            # Over before the notification had even left the house.
            await self.async_clear(alarm)

    async def async_clear(self, alarm: Alarm) -> None:
        """Take the controls away again."""
        if alarm.id not in self._notified:
            return
        self._notified.discard(alarm.id)
        await self._async_push(
            {"message": "clear_notification", "data": {"tag": self._tag(alarm)}}
        )

    async def async_notify_missed(self, alarm: Alarm, reason: str) -> None:
        """Replace the controls with the plain fact that nobody reacted."""
        self._notified.discard(alarm.id)
        await self._async_push(
            {
                "title": f"⏰ {alarm.time} {alarm.label or 'Wecker'} verpasst",
                "message": _MISSED_TEXT.get(reason, reason),
                "data": {"tag": self._tag(alarm)},
            }
        )

    async def _async_push(self, payload: dict[str, Any]) -> None:
        for service in self._services:
            try:
                await self.coordinator.hass.services.async_call(
                    "notify", service, payload, blocking=True
                )
            except HomeAssistantError as err:
                _LOGGER.warning("Alarm push via notify.%s failed: %s", service, err)
