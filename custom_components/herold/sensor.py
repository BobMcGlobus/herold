"""Sensors: last delivery (debug), pending query count, last query."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    DOMAIN,
    signal_alarm,
    signal_delivery,
    signal_history,
    signal_internal,
    signal_query,
    signal_schedule,
    signal_watch,
)
from .entity import HeroldEntity

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import HeroldCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator: HeroldCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            HeroldLastDeliverySensor(coordinator),
            HeroldPendingCountSensor(coordinator),
            HeroldLastQuerySensor(coordinator),
            HeroldScheduledCountSensor(coordinator),
            HeroldNextScheduleSensor(coordinator),
            HeroldHistorySensor(coordinator),
            HeroldLastInternalSensor(coordinator),
            HeroldWatchCountSensor(coordinator),
            HeroldNextAlarmSensor(coordinator),
        ]
    )


class HeroldSignalSensor(HeroldEntity, SensorEntity):
    """Base for sensors that refresh on a dispatcher signal."""

    _signal: staticmethod

    async def async_added_to_hass(self) -> None:
        """Subscribe to the relevant signal."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                type(self)._signal(self.coordinator.entry.entry_id),
                self._handle_update,
            )
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class HeroldLastDeliverySensor(HeroldSignalSensor):
    """Shows the channel(s) of the most recent delivery."""

    _attr_translation_key = "last_delivery"
    _attr_icon = "mdi:bell-outline"
    _signal = staticmethod(signal_delivery)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_last_delivery"

    @property
    def native_value(self) -> str:
        """Return the last channel(s) used, or 'none'."""
        result = self.coordinator.last_result
        if result is None or not result.channels_used:
            return "none"
        return ", ".join(result.channels_used)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose delivery details for debugging."""
        result = self.coordinator.last_result
        if result is None:
            return {}
        return {
            "notification_id": result.notification_id,
            "room": result.room_used,
            "timestamp": result.timestamp.isoformat(),
            "priority": self.coordinator.last_priority,
            "errors": result.errors,
            "reason": result.reason,
        }


class HeroldPendingCountSensor(HeroldSignalSensor):
    """Number of queries waiting for an answer."""

    _attr_translation_key = "pending_count"
    _attr_icon = "mdi:comment-question-outline"
    _attr_native_unit_of_measurement = "queries"
    _signal = staticmethod(signal_query)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_pending_count"

    @property
    def native_value(self) -> int:
        """Return the number of pending queries."""
        return len(self.coordinator.query_manager.pending)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """List the pending queries."""
        return {
            "queries": [
                {
                    "id": query.id,
                    "question": query.question,
                    "mode": query.mode,
                    "choices": query.choices,
                    "priority": query.priority,
                    "created_at": query.created_at.isoformat(),
                }
                for query in self.coordinator.query_manager.pending
            ]
        }


class HeroldLastQuerySensor(HeroldSignalSensor):
    """The most recent query with its full lifecycle state."""

    _attr_translation_key = "last_query"
    _attr_icon = "mdi:comment-question"
    _signal = staticmethod(signal_query)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_last_query"

    @property
    def native_value(self) -> str:
        """Return the question text (state max length safe)."""
        query = self.coordinator.query_manager.last_query
        if query is None:
            return "none"
        return query.question[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the query lifecycle details."""
        query = self.coordinator.query_manager.last_query
        if query is None:
            return {}
        return {
            "id": query.id,
            "mode": query.mode,
            "choices": query.choices,
            "priority": query.priority,
            "status": query.status,
            "answer": query.answer,
            "answered_via": query.answered_via,
            "created_at": query.created_at.isoformat(),
            "timeout_at": query.timeout_at.isoformat(),
            "channels_delivered": query.channels_delivered,
        }


class HeroldScheduledCountSensor(HeroldSignalSensor):
    """Number of deferred notifications (incl. P0 self-reminders)."""

    _attr_translation_key = "scheduled_count"
    _attr_icon = "mdi:calendar-clock"
    _attr_native_unit_of_measurement = "schedules"
    _signal = staticmethod(signal_schedule)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_scheduled_count"

    @property
    def native_value(self) -> int:
        """Return the number of pending schedules."""
        return len(self.coordinator.scheduler.pending)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """List the pending schedules."""
        return {
            "schedules": [
                {
                    "id": schedule.id,
                    "scheduled_for": schedule.scheduled_for.isoformat(),
                    "message": schedule.payload.get("message"),
                    "priority": schedule.payload.get("priority"),
                }
                for schedule in self.coordinator.scheduler.pending
            ]
        }


class HeroldNextScheduleSensor(HeroldSignalSensor):
    """Timestamp of the next deferred delivery (TC13 feedback)."""

    _attr_translation_key = "next_schedule"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _signal = staticmethod(signal_schedule)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_next_schedule"

    @property
    def native_value(self) -> datetime | None:
        """Return when the next schedule fires."""
        pending = self.coordinator.scheduler.pending
        return pending[0].scheduled_for if pending else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose what fires next."""
        pending = self.coordinator.scheduler.pending
        if not pending:
            return {}
        next_schedule = pending[0]
        return {
            "id": next_schedule.id,
            "message": next_schedule.payload.get("message"),
            "priority": next_schedule.payload.get("priority"),
        }


class HeroldHistorySensor(HeroldSignalSensor):
    """Ring buffer of the last dispatcher events (feeds the dashboard card)."""

    _attr_translation_key = "history"
    _attr_icon = "mdi:history"
    _signal = staticmethod(signal_history)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_history"

    @property
    def native_value(self) -> str:
        """Return the kind of the most recent event."""
        history = self.coordinator.store.history
        return history[0]["kind"] if history else "none"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the full ring buffer."""
        return {"entries": self.coordinator.store.history}


class HeroldLastInternalSensor(HeroldSignalSensor):
    """Outcome of the last P0 instruction (ok / corrected / failed)."""

    _attr_translation_key = "last_internal"
    _attr_icon = "mdi:robot-outline"
    _signal = staticmethod(signal_internal)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_last_internal"

    @property
    def native_value(self) -> str:
        """Return the status of the most recent internal execution."""
        result = self.coordinator.last_internal
        return result.status if result else "none"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose instruction, agent answer and failure detail."""
        result = self.coordinator.last_internal
        return result.to_dict() if result else {}


class HeroldWatchCountSensor(HeroldSignalSensor):
    """Number of armed state-triggered reminders."""

    _attr_translation_key = "watch_count"
    _attr_icon = "mdi:motion-sensor"
    _attr_native_unit_of_measurement = "watches"
    _signal = staticmethod(signal_watch)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_watch_count"

    @property
    def native_value(self) -> int:
        """Return the number of armed watches."""
        return len(self.coordinator.watcher.active)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """List the armed watches with their trigger condition."""
        return {
            "watches": [
                {
                    "id": watch.id,
                    "entity_id": watch.entity_id,
                    "condition": watch.describe(),
                    "message": watch.payload.get("message"),
                    "priority": watch.payload.get("priority"),
                    "expires_at": (
                        watch.expires_at.isoformat() if watch.expires_at else None
                    ),
                }
                for watch in self.coordinator.watcher.active
            ]
        }


class HeroldNextAlarmSensor(HeroldSignalSensor):
    """Timestamp of the next alarm — the trigger surface for automations."""

    _attr_translation_key = "next_alarm"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _signal = staticmethod(signal_alarm)

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_next_alarm"

    @property
    def native_value(self) -> datetime | None:
        """Return when the next alarm rings."""
        alarm = self.coordinator.alarms.next_alarm
        return alarm.next_trigger if alarm else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose all alarms plus details of the next one."""
        manager = self.coordinator.alarms
        upcoming = manager.next_alarm
        return {
            "id": upcoming.id if upcoming else None,
            "label": upcoming.label if upcoming else None,
            "schedule": upcoming.describe() if upcoming else None,
            # Where it would ring right now — the single most useful thing
            # when an alarm stays silent.
            "target": self.coordinator.describe_alarm_target(),
            "in_bed": self.coordinator.in_bed,
            # The card needs disabled alarms too, so it can render the
            # toggle in its off position.
            "alarms": [
                {
                    "id": alarm.id,
                    "time": alarm.time,
                    "days": alarm.days,
                    "label": alarm.label,
                    "message": alarm.message,
                    "status": alarm.status,
                    "rings": alarm.rings,
                    "enabled": alarm.enabled,
                    "schedule": alarm.describe(),
                    "urgency": alarm.urgency,
                    "sound_mode": alarm.sound_mode,
                    "sound": alarm.sound,
                    "sound_media_type": alarm.sound_media_type,
                    "announce": alarm.announce,
                    "voice_snooze": alarm.voice_snooze,
                    "workday_only": alarm.workday_only,
                    "routine": alarm.routine,
                    "follow_me": alarm.follow_me,
                    "require_bed": alarm.require_bed,
                    # Where this one would ring — the top-level "target" is
                    # only the default, and per-alarm targets differ.
                    "target": alarm.target,
                    "target_name": self.coordinator.describe_alarm_target(alarm),
                    # Lets the card see tonight that the speaker is offline.
                    "target_entity": self.coordinator.alarm_target_entity(alarm),
                    "valid_until": (
                        alarm.valid_until.isoformat()
                        if alarm.valid_until
                        else None
                    ),
                    "snoozes": alarm.snoozes,
                    "snooze_seconds": alarm.snooze_seconds,
                    "can_snooze": manager.can_snooze(alarm),
                    # Silent, but not over: lying in bed after a dismiss, or
                    # the bed has only just emptied.
                    "verify_reason": manager.verify_reason(alarm.id),
                    # When the light and the blinds will start.
                    "phases": manager.pre_phases(alarm),
                    "skip_next": alarm.skip_next,
                    # Which ring is being skipped — without it a stuck skip
                    # is invisible until you notice you overslept.
                    "skip_until": (
                        alarm.skip_until.isoformat() if alarm.skip_until else None
                    ),
                    "blocked": manager.is_blocked(alarm),
                    "key": alarm.key,
                    "next_trigger": (
                        alarm.next_trigger.isoformat()
                        if alarm.next_trigger
                        else None
                    ),
                }
                for alarm in manager.all_alarms
            ],
        }
