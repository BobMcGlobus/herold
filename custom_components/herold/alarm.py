"""Alarm clock: scheduling, the ring loop and getting-up detection.

What makes this more than a repeating notification:

* **Urgency profiles** decide how stubborn an alarm is — ring spacing, how
  often it retries, how fast the volume climbs and how many snoozes it
  grants before it refuses to be quiet.
* **Getting up ends it.** The noise stops the moment the bed empties, and
  the alarm is over once it stays empty. Whoever rolls back in is rung for
  again.
* **A dismiss while still lying down is a reflex**, not a decision: the
  alarm holds its breath and carries on.
* **A pre-alarm phase** brings lights up long before the sound and the
  blinds shortly before it, because waking out of light sleep beats being
  startled out of deep sleep.

The life of one wake-up::

    armed ──► ringing ◄──────────────┐
                │  ├─ snooze ─► snoozed
                │  ├─ dismissed in bed ─► verifying ─ still in bed ─► ringing
                │  └─ bed empties ──────► verifying ─ back in bed ──► ringing
                │                             └─ stayed empty ─► over
                ├─ dismissed, not in bed ─► over (routine runs)
                └─ ignored to the end ────► missed (no routine)

A ring is not an instant: a tone, an announcement and a spoken question can
take half a minute, and the world changes meanwhile. Every wake-up is
therefore a `WakeSession` whose turn passes with each decision. Code that
comes back from an ``await`` has to ask whether it is still its turn —
the alarm that rang on after getting up was a ring that did not ask.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_point_in_time
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import (
    ALARM_CATCH_UP_MINUTES,
    ALARM_STATUS_ARMED,
    ALARM_STATUS_DONE,
    ALARM_STATUS_RINGING,
    ALARM_STATUS_SNOOZED,
    ALARM_STATUS_VERIFYING,
    ATTR_ID,
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_COVER_ENTITIES,
    CONF_ALARM_COVER_LEAD_MINUTES,
    CONF_ALARM_LIGHT_LEAD_MINUTES,
    CONF_ALARM_RELAPSE_MINUTES,
    CONF_ALARM_SICK_ENTITY,
    CONF_ALARM_SMART_MINUTES,
    CONF_ALARM_SNOOZE_MINUTES,
    CONF_ALARM_UP_SECONDS,
    CONF_ALARM_VERIFY_DISMISS,
    CONF_ALARM_VERIFY_SECONDS,
    CONF_ALARM_WORKDAY_SENSOR,
    DEFAULT_ALARM_COVER_LEAD_MINUTES,
    DEFAULT_ALARM_LIGHT_LEAD_MINUTES,
    DEFAULT_ALARM_MESSAGE,
    DEFAULT_ALARM_RELAPSE_MINUTES,
    DEFAULT_ALARM_SMART_MINUTES,
    DEFAULT_ALARM_SNOOZE_MINUTES,
    DEFAULT_ALARM_UP_SECONDS,
    DEFAULT_ALARM_VERIFY_DISMISS,
    DEFAULT_ALARM_VERIFY_SECONDS,
    DISMISS_ALREADY_UP,
    DISMISS_GOT_UP,
    DISMISS_MANUAL,
    EVENT_ALARM_DISMISSED,
    EVENT_ALARM_MISSED,
    EVENT_ALARM_PRE,
    EVENT_ALARM_SET,
    EVENT_ALARM_SKIPPED,
    EVENT_ALARM_SNOOZED,
    EVENT_ALARM_TRIGGERED,
    OUTPUT_TIMEOUT_SECONDS,
    RELAPSE_SETTLE_SECONDS,
    ROUTINE_ONCE_HOURS,
    SMART_MOVEMENT_SPAN_SECONDS,
    SMART_MOVEMENTS,
    SNOOZE_UP_SECONDS,
    UP_ALREADY_MINUTES,
    VERIFY_IN_BED,
    VERIFY_LEFT_BED,
    VOICE_ANSWER_DISMISS,
    VOICE_ANSWER_SNOOZE,
    signal_alarm,
)
from .models import Alarm

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from .coordinator import HeroldCoordinator

_LOGGER = logging.getLogger(__name__)


# Optional alarm fields the editor may empty out again.
_CLEARABLE_ALARM_FIELDS: Final = frozenset(
    {
        "label",
        "key",
        "routine",
        "sound",
        "sound_media_type",
        "target",
        "valid_until",
    }
)

_CATCH_UP: Final = timedelta(minutes=ALARM_CATCH_UP_MINUTES)
_UP_ALREADY: Final = timedelta(minutes=UP_ALREADY_MINUTES)
_ROUTINE_ONCE: Final = timedelta(hours=ROUTINE_ONCE_HOURS)
# How long the good-morning routine waits for a sentence in progress.
_LAST_WORDS_SECONDS: Final = 20


@dataclass
class WakeSession:
    """One wake-up in progress, from the first ring until it is really over."""

    alarm: Alarm
    turn: int = 0
    # Why the alarm is being held silent, see VERIFY_*.
    verify_reason: str | None = None
    triggered: bool = False
    routine_done: bool = False

    def next_turn(self) -> int:
        """Take over; whatever is still running has lost its say."""
        self.turn += 1
        return self.turn


class AlarmManager:
    """Owns alarm entries, their timers and the ringing loop."""

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        self.coordinator = coordinator
        self.alarms: dict[str, Alarm] = {}
        self._sessions: dict[str, WakeSession] = {}
        self._timers: dict[str, list[Callable[[], None]]] = {}
        # One ring at a time: two alarms, or a ring overtaken by the next,
        # must not talk over each other on the same speaker.
        self._ring_lock = asyncio.Lock()
        self._movements: list[datetime] = []
        self._relapse: tuple[Alarm, datetime] | None = None
        self._relapse_timer: Callable[[], None] | None = None

    async def async_setup(self) -> None:
        """Restore alarms and pick up whatever a restart interrupted."""
        for raw in list(self.coordinator.store.alarms.values()):
            alarm = Alarm.from_dict(raw)
            if alarm.is_expired:
                self.coordinator.store.alarms.pop(alarm.id, None)
                continue
            self.alarms[alarm.id] = alarm
            self._restore(alarm)
        self.coordinator.store.async_schedule_save()
        self._notify_change()

    async def async_shutdown(self) -> None:
        """Cancel all timers and leave no speaker at alarm volume."""
        for alarm_id in list(self._timers):
            self._cancel_timers(alarm_id)
        self._cancel_relapse()
        sessions, self._sessions = self._sessions, {}
        for session in sessions.values():
            session.next_turn()
            await self._async_silence(session.alarm)

    # -- Queries -----------------------------------------------------------

    @property
    def all_alarms(self) -> list[Alarm]:
        """Every alarm, enabled or not, next one first."""
        far_future = dt_util.utcnow() + timedelta(days=3650)
        return sorted(
            self.alarms.values(),
            key=lambda alarm: alarm.next_trigger or far_future,
        )

    @property
    def active(self) -> list[Alarm]:
        """Enabled alarms, next one first."""
        return [alarm for alarm in self.all_alarms if alarm.enabled]

    @property
    def next_alarm(self) -> Alarm | None:
        """The alarm that fires next, if any."""
        upcoming = [
            alarm for alarm in self.active if alarm.next_trigger is not None
        ]
        return upcoming[0] if upcoming else None

    @property
    def ringing(self) -> Alarm | None:
        """The currently ringing alarm, if any."""
        ringing = self._with_status(ALARM_STATUS_RINGING, ALARM_STATUS_VERIFYING)
        return ringing[0] if ringing else None

    @property
    def snoozed(self) -> Alarm | None:
        """The alarm currently snoozing, if any."""
        snoozed = self._with_status(ALARM_STATUS_SNOOZED)
        return snoozed[0] if snoozed else None

    def verify_reason(self, alarm_id: str) -> str | None:
        """Why a verifying alarm is being held silent."""
        session = self._sessions.get(alarm_id)
        return session.verify_reason if session else None

    def can_snooze(self, alarm: Alarm) -> bool:
        """Whether the urgency still grants a snooze."""
        return alarm.snooze_minutes(1) is not None

    def pre_phases(self, alarm: Alarm) -> list[dict[str, str]]:
        """When lights and blinds will move, for the card's timeline."""
        if alarm.next_trigger is None or alarm.follow_me:
            return []
        phases = []
        for kind, lead in self._pre_leads():
            if lead > 0 and (kind != "covers" or self._config(
                CONF_ALARM_COVER_ENTITIES, None
            )):
                moment = alarm.next_trigger - timedelta(minutes=lead)
                phases.append({"kind": kind, "at": moment.isoformat()})
        return phases

    def _with_status(self, *statuses: str) -> list[Alarm]:
        return [alarm for alarm in self.alarms.values() if alarm.status in statuses]

    def _config(self, key: str, default: Any) -> Any:
        value = self.coordinator.config.get(key)
        return default if value is None else value

    @property
    def _in_bed(self) -> bool | None:
        return self.coordinator.wake_sensors.in_bed

    @property
    def _up_seconds(self) -> int:
        return int(self._config(CONF_ALARM_UP_SECONDS, DEFAULT_ALARM_UP_SECONDS))

    # -- Mutations ---------------------------------------------------------

    async def async_add(self, alarm: Alarm) -> Alarm:
        """Store and arm an alarm, replacing one with the same key.

        The key lets an automation own an alarm: running it twice updates
        the entry instead of piling up duplicates.
        """
        if alarm.next_occurrence() is None:
            raise HomeAssistantError(
                f"Alarm time {alarm.time!r} is not a valid time of day"
            )
        if alarm.key:
            for existing in list(self.alarms.values()):
                if existing.key == alarm.key and existing.id != alarm.id:
                    await self.async_cancel(existing.id)

        self.alarms[alarm.id] = alarm
        self._reschedule(alarm)
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_SET,
            {
                ATTR_ID: alarm.id,
                "time": alarm.time,
                "days": alarm.days,
                "label": alarm.label,
                "key": alarm.key,
                "next_trigger": (
                    alarm.next_trigger.isoformat() if alarm.next_trigger else None
                ),
            },
        )
        self._history(alarm, "alarm_set", schedule=alarm.describe())
        _LOGGER.debug("Alarm %s set: %s", alarm.id, alarm.describe())
        self._notify_change()
        return alarm

    async def async_update(self, alarm_id: str, changes: dict[str, Any]) -> Alarm:
        """Apply field changes and re-arm; used by the card's editor."""
        alarm = self._get(alarm_id)
        time_before = alarm.time
        for name, value in changes.items():
            if value is None or not hasattr(alarm, name):
                continue
            # The card sends "" for an optional field the user emptied —
            # without this, a routine or an expiry could never be removed
            # again, only replaced.
            if value == "":
                if name in _CLEARABLE_ALARM_FIELDS:
                    value = None
                elif name == "message":
                    # An emptied wake message means "use the default again",
                    # not "wake me in silence".
                    value = DEFAULT_ALARM_MESSAGE
            setattr(alarm, name, value)
        if alarm.next_occurrence() is None:
            raise HomeAssistantError(
                f"Alarm time {alarm.time!r} is not a valid time of day"
            )
        if alarm.time != time_before:
            alarm.occurrence = None
        # Editing an alarm always starts a fresh cycle.
        was_active = self._end_session(alarm)
        self._reschedule(alarm)
        if was_active:
            await self._async_wind_down(alarm)
        _LOGGER.debug("Alarm %s updated: %s", alarm.id, alarm.describe())
        self._notify_change()
        return alarm

    async def async_cancel(self, alarm_id: str) -> bool:
        """Remove an alarm entirely; returns False if unknown."""
        alarm = self.alarms.get(alarm_id)
        if alarm is None:
            return False
        was_active = self._end_session(alarm)
        self._drop(alarm)
        if was_active:
            await self._async_wind_down(alarm)
        _LOGGER.debug("Alarm %s cancelled", alarm_id)
        self._notify_change()
        return True

    async def async_skip_next(self, alarm_id: str) -> Alarm:
        """Skip one occurrence of a repeating alarm without deleting it."""
        alarm = self._get(alarm_id)
        if not alarm.is_repeating:
            raise HomeAssistantError(
                "Only repeating alarms can skip an occurrence — cancel the "
                "one-shot instead"
            )
        if alarm.id in self._sessions:
            # It is ringing right now, and "the next one" is the one after.
            # Finishing this one arms the timers.
            alarm.skip_until = alarm.next_occurrence(after=alarm.occurrence)
            self._persist(alarm)
        else:
            # The occurrence currently armed is what "skip the next" means.
            alarm.skip_until = alarm.next_trigger or alarm.next_occurrence()
            self._reschedule(alarm)
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_SKIPPED, {ATTR_ID: alarm.id, "reason": "requested"}
        )
        _LOGGER.debug("Alarm %s will skip its next occurrence", alarm.id)
        self._notify_change()
        return alarm

    async def async_snooze(
        self, alarm_id: str | None = None, minutes: int | None = None
    ) -> Alarm:
        """Snooze what is ringing, honouring the urgency budget."""
        alarms = self._resolve(
            alarm_id, ALARM_STATUS_RINGING, ALARM_STATUS_VERIFYING
        )
        base = minutes or int(
            self._config(CONF_ALARM_SNOOZE_MINUTES, DEFAULT_ALARM_SNOOZE_MINUTES)
        )
        if any(not self.can_snooze(alarm) for alarm in alarms):
            _LOGGER.debug("Snooze refused (budget spent)")
            raise HomeAssistantError(
                "Kein Schlummern mehr übrig — dieser Wecker besteht darauf, "
                "dass du aufstehst"
            )
        for alarm in alarms:
            await self._async_snooze_one(alarm, alarm.snooze_minutes(base) or base)
        return alarms[0]

    async def _async_snooze_one(self, alarm: Alarm, delay: int) -> None:
        session = self._session(alarm)
        session.next_turn()
        session.verify_reason = None
        alarm.snoozes += 1
        self._hold(alarm, ALARM_STATUS_SNOOZED, delay * 60)
        self._arm_ring_timer(alarm)
        self._persist(alarm)
        self._notify_change()
        # Snoozing has to actually stop the noise.
        await self._async_silence(alarm)
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_SNOOZED,
            {ATTR_ID: alarm.id, "minutes": delay, "snoozes_used": alarm.snoozes},
        )
        self._history(alarm, "alarm_snoozed", minutes=delay)
        _LOGGER.debug("Alarm %s snoozed for %s min", alarm.id, delay)
        await self.coordinator.alarm_controls.async_clear(alarm)

    async def async_dismiss(
        self,
        alarm_id: str | None = None,
        verified: bool = False,
        force: bool = False,
    ) -> Alarm:
        """Stop the alarm — but only if the user actually got up.

        A dismiss while the bed sensor still reports occupancy is a reflex,
        not a decision, so the alarm goes into a short grace period and
        resumes if nothing changed. ``force`` skips that check: the way out
        when the sensor is wrong or the day is cancelled.
        """
        alarms = self._resolve(
            alarm_id,
            ALARM_STATUS_RINGING,
            ALARM_STATUS_VERIFYING,
            fallback=ALARM_STATUS_SNOOZED,
        )
        for alarm in alarms:
            self._session(alarm)
            if (
                force
                or verified
                or alarm.follow_me
                or self._in_bed is not True
                or not self._config(
                    CONF_ALARM_VERIFY_DISMISS, DEFAULT_ALARM_VERIFY_DISMISS
                )
            ):
                await self._async_finish(alarm, DISMISS_MANUAL)
            else:
                await self._async_verify(alarm)
        return alarms[0]

    async def _async_verify(self, alarm: Alarm) -> None:
        """Dismissed lying down: go quiet, and see whether they get up."""
        session = self._session(alarm)
        if (
            alarm.status == ALARM_STATUS_VERIFYING
            and session.verify_reason == VERIFY_IN_BED
        ):
            # Pressing again is not getting up, and must not buy more time.
            return
        turn = session.next_turn()
        session.verify_reason = VERIFY_IN_BED
        delay = int(
            self._config(CONF_ALARM_VERIFY_SECONDS, DEFAULT_ALARM_VERIFY_SECONDS)
        )
        self._hold(alarm, ALARM_STATUS_VERIFYING, delay)

        async def _check(_now: Any) -> None:
            if not self._is_turn(session, turn):
                return
            if self._in_bed is True:
                _LOGGER.debug("Alarm %s: still in bed, resuming", alarm.id)
                await self._async_ring(alarm)
            else:
                await self._async_finish(alarm, DISMISS_MANUAL)

        self._add_timer(
            alarm.id, async_call_later(self.coordinator.hass, delay, _check)
        )
        self._persist(alarm)
        self._notify_change()
        _LOGGER.debug("Alarm %s dismissed while still in bed — verifying", alarm.id)
        await self._async_silence(alarm)

    # -- Getting up --------------------------------------------------------

    def _bed_sessions(self, *statuses: str) -> list[WakeSession]:
        """Wake-ups the bed has a say in — a couch nap is not one."""
        return [
            self._session(alarm)
            for alarm in self._with_status(*statuses)
            if not alarm.follow_me
        ]

    @callback
    def async_bed_left(self) -> None:
        """The bed emptied: silence first, then make sure."""
        if self._relapse_timer is not None:
            self._relapse_timer()
            self._relapse_timer = None
        # Whether anyone is in bed also decides where an alarm would ring.
        self._notify_change()
        if self._up_seconds <= 0:
            return
        for session in self._bed_sessions(
            ALARM_STATUS_RINGING, ALARM_STATUS_VERIFYING
        ):
            self._start_up_check(session, self._up_seconds)
        for session in self._bed_sessions(ALARM_STATUS_SNOOZED):
            self._watch_snooze(session)

    @callback
    def _start_up_check(self, session: WakeSession, delay: float) -> None:
        """Hold the alarm silent until the bed has stayed empty for a while.

        The noise stops now: whoever is standing next to the bed has been
        woken, and thirty more seconds of alarm are thirty seconds of
        looking for a phone. What needs the wait is only the conclusion —
        rolling over can empty a bed sensor for half a minute.
        """
        alarm = session.alarm
        turn = session.next_turn()
        session.verify_reason = VERIFY_LEFT_BED
        self._hold(alarm, ALARM_STATUS_VERIFYING, delay)

        async def _confirm(_now: Any) -> None:
            if not self._is_turn(session, turn):
                return
            if self._in_bed is True:
                await self._async_ring(alarm, again=True)
            else:
                _LOGGER.debug("Alarm %s: out of bed for %ss", alarm.id, delay)
                await self._async_finish(alarm, DISMISS_GOT_UP)

        self._add_timer(
            alarm.id, async_call_later(self.coordinator.hass, delay, _confirm)
        )
        self._persist(alarm)
        self._notify_change()
        self.coordinator.hass.async_create_task(self._async_silence(alarm))

    @callback
    def _watch_snooze(self, session: WakeSession) -> None:
        """Out of bed during a snooze: only a longer absence is getting up.

        It is quiet anyway, and a trip to the bathroom must not cost the
        ring that was asked for. If they are still up when the snooze runs
        out, `_async_ring` ends it without a sound.
        """
        alarm, turn = session.alarm, session.turn

        async def _confirm(_now: Any) -> None:
            gone = self.coordinator.wake_sensors.gone_for
            if (
                self._is_turn(session, turn)
                and gone is not None
                and gone >= timedelta(seconds=SNOOZE_UP_SECONDS)
            ):
                await self._async_finish(alarm, DISMISS_GOT_UP)

        self._add_timer(
            alarm.id,
            async_call_later(self.coordinator.hass, SNOOZE_UP_SECONDS, _confirm),
        )

    @callback
    def async_bed_entered(self) -> None:
        """Back in bed: carry on ringing, or start watching for a relapse."""
        self._notify_change()
        for session in self._bed_sessions(ALARM_STATUS_VERIFYING):
            if session.verify_reason == VERIFY_LEFT_BED:
                _LOGGER.debug("Alarm %s: back in bed, resuming", session.alarm.id)
                self.coordinator.hass.async_create_task(
                    self._async_ring(session.alarm, again=True)
                )
        self._watch_relapse()

    @callback
    def async_seen_up(self, entity_id: str) -> None:
        """Presence away from the bed. Proof, unless the bed objects."""
        if self._in_bed is True:
            # Somebody else is up.
            return
        for session in self._bed_sessions(
            ALARM_STATUS_RINGING, ALARM_STATUS_VERIFYING
        ):
            _LOGGER.debug("Alarm %s: seen up by %s", session.alarm.id, entity_id)
            self.coordinator.hass.async_create_task(
                self._async_finish(session.alarm, DISMISS_GOT_UP)
            )

    def _is_up_already(self, alarm: Alarm) -> bool:
        """They left this bed a while ago and have not come back.

        Requires having seen them leave, and not long ago: an empty bed
        alone may mean the couch, a hotel or a broken sensor, and then the
        alarm has to ring on.
        """
        if alarm.follow_me or self._up_seconds <= 0:
            return False
        gone = self.coordinator.wake_sensors.gone_for
        return gone is not None and (
            timedelta(seconds=self._up_seconds) <= gone <= _UP_ALREADY
        )

    # -- Relapse: up, and back to bed --------------------------------------

    @callback
    def _watch_relapse(self) -> None:
        """Ring again if somebody settles back in shortly after getting up."""
        if self._relapse is None:
            return
        alarm, until = self._relapse
        if dt_util.utcnow() > until:
            self._cancel_relapse()
            return

        async def _settled(_now: Any) -> None:
            self._relapse_timer = None
            if self._in_bed is not True or alarm.id in self._sessions:
                return
            self._cancel_relapse()
            if alarm.is_repeating:
                if self.alarms.get(alarm.id) is not alarm or not alarm.enabled:
                    return
            else:
                self.alarms[alarm.id] = alarm
            _LOGGER.debug("Alarm %s: went back to bed, ringing again", alarm.id)
            self._history(alarm, "alarm_relapsed")
            session = self._session(alarm)
            # Still the same morning: this continues the wake-up that was
            # served, so it must neither claim the next occurrence nor run
            # the routine again.
            session.triggered = True
            session.routine_done = True
            self._announce_start(alarm)
            await self._async_ring(alarm)

        if self._relapse_timer is not None:
            self._relapse_timer()
        self._relapse_timer = async_call_later(
            self.coordinator.hass, RELAPSE_SETTLE_SECONDS, _settled
        )

    @callback
    def _cancel_relapse(self) -> None:
        self._relapse = None
        if self._relapse_timer is not None:
            self._relapse_timer()
            self._relapse_timer = None

    # -- Smart wake window -------------------------------------------------

    @callback
    def async_movement_in_bed(self) -> None:
        """Restless shortly before the alarm: a good moment to wake up."""
        minutes = int(
            self._config(CONF_ALARM_SMART_MINUTES, DEFAULT_ALARM_SMART_MINUTES)
        )
        if minutes <= 0:
            return
        now = dt_util.utcnow()
        span = timedelta(seconds=SMART_MOVEMENT_SPAN_SECONDS)
        self._movements = [
            moment for moment in self._movements if now - moment <= span
        ] + [now]
        if len(self._movements) < SMART_MOVEMENTS or self._in_bed is False:
            return
        for alarm in self.active:
            if (
                alarm.status != ALARM_STATUS_ARMED
                or alarm.follow_me
                or alarm.next_trigger is None
                or not now < alarm.next_trigger <= now + timedelta(minutes=minutes)
                or self.is_blocked(alarm)
            ):
                continue
            _LOGGER.debug("Alarm %s rings early: light sleep", alarm.id)
            self._movements.clear()
            hass = self.coordinator.hass
            for kind, lead in self._pre_leads():
                if lead > 0 and alarm.next_trigger - timedelta(minutes=lead) > now:
                    # Waking up early is no reason to do it in the dark.
                    hass.async_create_task(self._async_pre_alarm(alarm, kind, now))
            hass.async_create_task(self._async_ring(alarm))
            return

    # -- Ending ------------------------------------------------------------

    async def _async_finish(self, alarm: Alarm, reason: str) -> None:
        """Really end the alarm: silence, clean up, good-morning routine."""
        session = self._sessions.get(alarm.id)
        if session is None:
            # Two sensors saw them get up; the first one was enough.
            return
        routine_done = session.routine_done
        self._end_session(alarm)
        self._retire(alarm)
        # Before anything that takes time: the card should show the alarm as
        # over the moment it is.
        self._notify_change()
        await self._async_silence(alarm)
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_DISMISSED,
            {ATTR_ID: alarm.id, "label": alarm.label, "reason": reason},
        )
        self._history(alarm, "alarm_dismissed", reason=reason)
        _LOGGER.debug("Alarm %s over: %s", alarm.id, reason)
        await self.coordinator.alarm_controls.async_clear(alarm)

        minutes = int(
            self._config(CONF_ALARM_RELAPSE_MINUTES, DEFAULT_ALARM_RELAPSE_MINUTES)
        )
        if minutes > 0 and not alarm.follow_me and self._in_bed is False:
            self._relapse = (alarm, dt_util.utcnow() + timedelta(minutes=minutes))
        output = self.coordinator.alarm_output
        if routine_done or (
            # The backup alarm of somebody who got up with the first one: the
            # good-morning briefing does not need a second performance.
            reason == DISMISS_ALREADY_UP
            and output.routine_ran_within(alarm, _ROUTINE_ONCE)
        ):
            output.forget(alarm)
            return
        output.forget(alarm)
        # In the background: whoever pressed the button is not kept waiting.
        self.coordinator.hass.async_create_task(self._async_good_morning(alarm))

    async def _async_good_morning(self, alarm: Alarm) -> None:
        """Run the routine once the last ring has finished its sentence.

        A satellite cannot be interrupted while it speaks, and the routine is
        often a briefing on that very satellite.
        """
        try:
            async with asyncio.timeout(_LAST_WORDS_SECONDS), self._ring_lock:
                pass
        except TimeoutError:
            _LOGGER.debug("Alarm %s: last ring still busy, not waiting", alarm.id)
        await self.coordinator.alarm_output.async_routine(alarm)

    async def _async_give_up(self, alarm: Alarm) -> None:
        """Nobody reacted. Say so — and do not pretend they got up."""
        _LOGGER.warning(
            "Alarm %s gave up after %s rings without a reaction",
            alarm.id,
            alarm.rings,
        )
        self._end_session(alarm)
        self._retire(alarm)
        self._notify_change()
        await self._async_silence(alarm)
        self.coordinator.alarm_output.forget(alarm)
        await self._async_report_missed(alarm, "no_reaction")

    async def _async_report_missed(self, alarm: Alarm, reason: str) -> None:
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_MISSED,
            {ATTR_ID: alarm.id, "label": alarm.label, "reason": reason},
        )
        self._history(alarm, "alarm_missed", reason=reason)
        await self.coordinator.alarm_controls.async_notify_missed(alarm, reason)

    def _end_session(self, alarm: Alarm) -> bool:
        """Close the wake-up and reset its counters. True if there was one."""
        session = self._sessions.pop(alarm.id, None)
        if session is not None:
            session.next_turn()
        was_active = session is not None or alarm.status in (
            ALARM_STATUS_RINGING,
            ALARM_STATUS_VERIFYING,
            ALARM_STATUS_SNOOZED,
        )
        self._cancel_timers(alarm.id)
        alarm.rings = 0
        alarm.snoozes = 0
        alarm.snooze_seconds = 0
        alarm.status = ALARM_STATUS_ARMED
        return was_active

    def _retire(self, alarm: Alarm) -> None:
        """Arm the next occurrence, or remove an alarm that has none.

        One-shots and expired temporary alarms remove themselves instead of
        lingering as dead rows in the list.
        """
        if alarm.is_repeating and not alarm.is_expired:
            self._reschedule(alarm)
        else:
            alarm.status = ALARM_STATUS_DONE
            self._drop(alarm)

    def _drop(self, alarm: Alarm) -> None:
        self._cancel_timers(alarm.id)
        self.coordinator.alarm_output.stop_sunrise(alarm.id)
        self.alarms.pop(alarm.id, None)
        self.coordinator.store.alarms.pop(alarm.id, None)
        self.coordinator.store.async_schedule_save()

    async def _async_silence(self, alarm: Alarm) -> None:
        """Stop whatever the alarm is playing, without letting it throw."""
        try:
            await self.coordinator.alarm_output.async_stop(alarm)
        except Exception:
            _LOGGER.exception("Alarm %s could not be silenced", alarm.id)

    async def _async_wind_down(self, alarm: Alarm) -> None:
        """Silence for good: the wake-up is over, whatever the reason."""
        await self._async_silence(alarm)
        self.coordinator.alarm_output.forget(alarm)
        await self.coordinator.alarm_controls.async_clear(alarm)

    # -- Sessions ----------------------------------------------------------

    def _session(self, alarm: Alarm) -> WakeSession:
        """The wake-up in progress for this alarm, started if need be."""
        if (session := self._sessions.get(alarm.id)) is None:
            session = self._sessions[alarm.id] = WakeSession(alarm)
        return session

    def _is_turn(self, session: WakeSession, turn: int) -> bool:
        """Whether nothing has been decided since this turn began."""
        return self._sessions.get(session.alarm.id) is session and session.turn == turn

    def _hold(self, alarm: Alarm, status: str, seconds: float) -> None:
        """Go silent for a while; the card counts this down."""
        self._cancel_timers(alarm.id)
        alarm.status = status
        alarm.snooze_seconds = round(seconds)
        alarm.next_trigger = dt_util.utcnow() + timedelta(seconds=seconds)

    def _get(self, alarm_id: str) -> Alarm:
        alarm = self.alarms.get(alarm_id)
        if alarm is None:
            raise HomeAssistantError(f"Unknown alarm id: {alarm_id}")
        return alarm

    def _resolve(
        self, alarm_id: str | None, *statuses: str, fallback: str | None = None
    ) -> list[Alarm]:
        """The alarms a control acts on: the named one, or all that ring.

        All of them, because two alarms can ring at once — and a button that
        silences only one of them does not look like it worked.
        """
        if alarm_id:
            alarm = self._get(alarm_id)
            allowed = (*statuses, fallback) if fallback else statuses
            if alarm.status not in allowed:
                raise HomeAssistantError(
                    f"Der Wecker um {alarm.time} Uhr klingelt gerade nicht"
                )
            return [alarm]
        found = self._with_status(*statuses)
        if not found and fallback:
            found = self._with_status(fallback)
        if not found:
            raise HomeAssistantError("Gerade klingelt kein Wecker")
        return found

    # -- Blocking ----------------------------------------------------------

    def _bed_gate(self, alarm: Alarm) -> str | None:
        """Return a reason if an in-bed-only alarm must stay quiet.

        Checked when the alarm fires, not when it is scheduled: where the
        user is at 22:00 says nothing about where they are at 06:30. A
        `follow_me` alarm is explicitly not about sleeping, so the bed has
        no say over it.
        """
        if not alarm.require_bed or alarm.follow_me:
            return None
        sensor = self.coordinator.config.get(CONF_ALARM_BED_SENSOR)
        if not sensor:
            _LOGGER.warning(
                "Alarm %s wants to ring only in bed, but no bed sensor is "
                "configured — ringing anyway",
                alarm.id,
            )
            return None
        state = self.coordinator.hass.states.get(sensor)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            # Only a sensor that positively says "empty" may swallow an
            # alarm. Bed sensors drop out — a missed wake-up is far more
            # expensive than one that rings while you are already up.
            _LOGGER.warning(
                "Alarm %s: bed sensor %s is %s — ringing anyway",
                alarm.id,
                sensor,
                state.state if state else "missing",
            )
            return None
        if state.state == STATE_ON:
            return None
        return "not in bed"

    def is_blocked(self, alarm: Alarm) -> str | None:
        """Return a reason if a work alarm must not ring today.

        Only alarms flagged ``workday_only`` are affected — a temporary or
        explicitly set alarm still rings on a holiday, which is usually the
        whole point of setting one.
        """
        if not alarm.workday_only:
            return None
        config = self.coordinator.config
        states = self.coordinator.hass.states

        sick = config.get(CONF_ALARM_SICK_ENTITY)
        if sick and states.is_state(sick, STATE_ON):
            return "sick day"

        workday = config.get(CONF_ALARM_WORKDAY_SENSOR)
        if workday:
            state = states.get(workday)
            if state is not None and state.state != STATE_ON:
                return "not a workday"
        return None

    # -- Scheduling --------------------------------------------------------

    def _restore(self, alarm: Alarm) -> None:
        """Bring an alarm back after a restart, mid-ring included.

        A restart used to end the wake-up it interrupted: the loop was gone
        and the alarm re-armed for the next day — a one-shot too, which then
        rang a day late.
        """
        now = dt_util.utcnow()
        due = alarm.next_trigger
        interrupted = alarm.status in (
            ALARM_STATUS_RINGING,
            ALARM_STATUS_VERIFYING,
            ALARM_STATUS_SNOOZED,
        )
        if not alarm.enabled or due is None:
            self._end_session(alarm)
            self._reschedule(alarm)
            return
        if alarm.status == ALARM_STATUS_SNOOZED and due > now:
            self._session(alarm).triggered = True
            self._arm_ring_timer(alarm)
            return
        if due > now and not interrupted:
            self._reschedule(alarm, resume=True)
            return
        if now - due <= _CATCH_UP:
            if interrupted:
                self._session(alarm).triggered = True
                # It has already been skipped, blocked or gated by now.
                alarm.status = ALARM_STATUS_RINGING
            _LOGGER.debug("Alarm %s was interrupted, picking it up", alarm.id)

            async def _resume(_hass: Any) -> None:
                await self._async_ring(alarm)

            # Speakers and sensors first have to exist again.
            self._add_timer(
                alarm.id, async_at_started(self.coordinator.hass, _resume)
            )
            return

        _LOGGER.warning("Alarm %s was missed while offline", alarm.id)
        self._end_session(alarm)
        self._retire(alarm)

        async def _report(_hass: Any) -> None:
            # A holiday would have kept it quiet anyway.
            if not self.is_blocked(alarm):
                await self._async_report_missed(alarm, "offline")

        self._add_timer(
            alarm.id, async_at_started(self.coordinator.hass, _report)
        )

    def _reschedule(self, alarm: Alarm, resume: bool = False) -> None:
        """Compute the next occurrence and arm every timer around it."""
        self._cancel_timers(alarm.id)
        output = self.coordinator.alarm_output
        resume = resume or output.has_sunrise(alarm.id)
        output.stop_sunrise(alarm.id)
        if not alarm.enabled or alarm.status == ALARM_STATUS_DONE:
            alarm.next_trigger = None
            self._persist(alarm)
            return

        # An alarm that rang ahead of its time has served that time.
        after = None
        if alarm.occurrence is not None and alarm.occurrence > dt_util.utcnow():
            after = alarm.occurrence
        moment = alarm.next_occurrence(after=after)
        if alarm.skip_until is not None:
            if moment is not None and moment <= alarm.skip_until:
                # Step over exactly the occurrence that was skipped. Pinning
                # it to a moment is what makes this idempotent: rescheduling
                # again — on every restart, on every edit — lands on the same
                # ring instead of walking the alarm one more day forward.
                moment = alarm.next_occurrence(after=alarm.skip_until)
            else:
                # That occurrence is behind us; the skip is spent.
                alarm.skip_until = None
        alarm.next_trigger = moment
        self._persist(alarm)
        if moment is None:
            return
        self._arm_ring_timer(alarm)
        self._arm_pre_timers(alarm, resume)

    def _add_timer(self, alarm_id: str, cancel: Callable[[], None]) -> None:
        self._timers.setdefault(alarm_id, []).append(cancel)

    def _cancel_timers(self, alarm_id: str) -> None:
        for cancel in self._timers.pop(alarm_id, []):
            cancel()

    def _arm_ring_timer(self, alarm: Alarm) -> None:
        if alarm.next_trigger is None:
            return

        async def _fire(_now: datetime) -> None:
            await self._async_ring(alarm)

        self._add_timer(
            alarm.id,
            async_track_point_in_time(
                self.coordinator.hass, _fire, alarm.next_trigger
            ),
        )

    def _pre_leads(self) -> tuple[tuple[str, int], ...]:
        """Lead time in minutes per stage of the sunrise phase."""
        return (
            (
                "lights",
                int(
                    self._config(
                        CONF_ALARM_LIGHT_LEAD_MINUTES,
                        DEFAULT_ALARM_LIGHT_LEAD_MINUTES,
                    )
                ),
            ),
            (
                "covers",
                int(
                    self._config(
                        CONF_ALARM_COVER_LEAD_MINUTES,
                        DEFAULT_ALARM_COVER_LEAD_MINUTES,
                    )
                ),
            ),
        )

    def _arm_pre_timers(self, alarm: Alarm, resume: bool = False) -> None:
        """Arm the sunrise phase: lights early, blinds shortly before.

        ``resume`` also starts a stage whose moment has passed — right after
        a restart in the middle of it, but not for an alarm set five minutes
        ahead, where the room would light up while you are still typing.
        """
        if alarm.next_trigger is None or alarm.follow_me:
            return
        now = dt_util.utcnow()
        for kind, lead in self._pre_leads():
            if lead <= 0:
                continue
            moment = alarm.next_trigger - timedelta(minutes=lead)

            async def _fire(
                _arg: Any, kind: str = kind, moment: datetime = moment
            ) -> None:
                await self._async_pre_alarm(alarm, kind, moment)

            if moment > now:
                cancel = async_track_point_in_time(
                    self.coordinator.hass, _fire, moment
                )
            elif resume:
                cancel = async_at_started(self.coordinator.hass, _fire)
            else:
                continue
            self._add_timer(alarm.id, cancel)

    # -- Firing ------------------------------------------------------------

    async def _async_pre_alarm(
        self, alarm: Alarm, kind: str, started: datetime
    ) -> None:
        """Run one stage of the sunrise phase."""
        if (
            not alarm.enabled
            or alarm.next_trigger is None
            or self.is_blocked(alarm)
            or self._bed_gate(alarm)
        ):
            return
        _LOGGER.debug("Alarm %s pre-phase: %s", alarm.id, kind)
        output = self.coordinator.alarm_output
        try:
            if kind == "lights":
                await output.async_start_sunrise(alarm, started, alarm.next_trigger)
            else:
                await output.async_covers()
        except Exception:
            _LOGGER.exception("Alarm %s pre-phase %s failed", alarm.id, kind)
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_PRE, {ATTR_ID: alarm.id, "stage": kind}
        )

    async def _async_ring(self, alarm: Alarm, again: bool = False) -> None:
        """Ring once and schedule the next ring until dismissed.

        ``again`` resumes a ring that was cut short by leaving the bed; it
        does not count, or a restless sleeper would use the alarm up.
        """
        if not alarm.enabled or self.alarms.get(alarm.id) is not alarm:
            return
        session = self._sessions.get(alarm.id)
        if session is None:
            if await self._async_skipped(alarm):
                return
            session = self._session(alarm)
        self._cancel_timers(alarm.id)

        if session.triggered and not again:
            if self._is_up_already(alarm):
                await self._async_finish(alarm, DISMISS_ALREADY_UP)
                return
            if alarm.rings >= int(alarm.profile["max_rings"]):
                await self._async_give_up(alarm)
                return

        turn = session.next_turn()
        session.verify_reason = None
        first = not session.triggered
        session.triggered = True
        alarm.status = ALARM_STATUS_RINGING
        alarm.snooze_seconds = 0
        if first:
            alarm.occurrence = alarm.next_trigger
        if not again:
            alarm.rings += 1
        self._persist(alarm)
        # Before playing, not after: play_media blocks until the player has
        # actually started, and the card should show "ringing" the moment
        # the alarm goes off, not seconds later.
        self._notify_change()
        if first:
            self._announce_start(alarm)

        if (
            not alarm.follow_me
            and self._up_seconds > 0
            and (gone := self.coordinator.wake_sensors.gone_for) is not None
            and (left := self._up_seconds - gone.total_seconds()) > 0
        ):
            # They left the bed seconds ago. Ringing after them would be the
            # very thing this alarm must not do; if they return, it rings.
            self._start_up_check(session, left)
            return

        def _wanted() -> bool:
            return (
                self._is_turn(session, turn)
                and alarm.status == ALARM_STATUS_RINGING
            )

        await self._async_play(alarm, _wanted)
        if not _wanted():
            self._notify_change()
            return
        if self._is_up_already(alarm):
            # Up before the alarm: one chime as a nod, and that is it.
            await self._async_finish(alarm, DISMISS_ALREADY_UP)
            return
        if alarm.voice_snooze and await self._async_voice_decision(alarm, _wanted):
            return
        if not _wanted():
            return
        alarm.next_trigger = dt_util.utcnow() + timedelta(
            seconds=int(alarm.profile["interval"])
        )
        self._cancel_timers(alarm.id)
        self._arm_ring_timer(alarm)
        self._persist(alarm)
        self._notify_change()

    async def _async_skipped(self, alarm: Alarm) -> bool:
        """Whether this wake-up does not happen at all."""
        if alarm.is_expired:
            await self.async_cancel(alarm.id)
            return True
        reason = self.is_blocked(alarm) or self._bed_gate(alarm)
        if reason is None:
            return False
        _LOGGER.debug("Alarm %s skipped: %s", alarm.id, reason)
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_SKIPPED, {ATTR_ID: alarm.id, "reason": reason}
        )
        self._history(alarm, "alarm_skipped", reason=reason)
        # "Once, tomorrow at seven" does not turn into the day after.
        self._retire(alarm)
        self._notify_change()
        return True

    @callback
    def _announce_start(self, alarm: Alarm) -> None:
        self.coordinator.hass.bus.async_fire(
            EVENT_ALARM_TRIGGERED,
            {
                ATTR_ID: alarm.id,
                "label": alarm.label,
                "time": alarm.time,
                "urgency": alarm.urgency,
            },
        )
        self._history(alarm, "alarm_triggered")

    async def _async_play(self, alarm: Alarm, wanted: Callable[[], bool]) -> None:
        """One audible ring, with everything that goes along with it."""
        # Neither a slow lamp nor a push server may delay the sound.
        hass = self.coordinator.hass
        hass.async_create_task(
            self.coordinator.alarm_output.async_finish_sunrise(alarm.id)
        )
        hass.async_create_task(
            self.coordinator.alarm_controls.async_notify_ringing(alarm)
        )
        try:
            async with self._ring_lock:
                if not wanted():
                    return
                played = await self.coordinator.alarm_output.async_ring(
                    alarm, alarm.rings, wanted
                )
            if not played and wanted():
                _LOGGER.warning(
                    "Alarm %s could not be played anywhere — configure an "
                    "alarm room or speaker in the options",
                    alarm.id,
                )
                await self.coordinator.async_alarm_push(alarm.message)
        except Exception:
            # One failed ring must not end the alarm — the next is armed
            # afterwards and may well succeed.
            _LOGGER.exception("Alarm %s could not ring", alarm.id)

    async def _async_voice_decision(
        self, alarm: Alarm, wanted: Callable[[], bool] = lambda: True
    ) -> bool:
        """Ask by voice and act on the answer. True if the alarm is settled."""
        try:
            # Under the lock, so that nothing else talks into the question.
            async with asyncio.timeout(OUTPUT_TIMEOUT_SECONDS), self._ring_lock:
                if not wanted():
                    return True
                answer = await self.coordinator.alarm_output.async_ask_snooze(alarm)
        except Exception:
            _LOGGER.exception("Alarm %s voice snooze failed", alarm.id)
            return False
        if not wanted():
            # Decided some other way while the satellite was listening.
            return True
        if answer == VOICE_ANSWER_SNOOZE:
            try:
                await self.async_snooze(alarm.id)
            except HomeAssistantError as err:
                # Budget spent — say so rather than silently ringing on.
                _LOGGER.debug("Alarm %s refused the spoken snooze: %s", alarm.id, err)
                return False
            return True
        if answer == VOICE_ANSWER_DISMISS:
            await self.async_dismiss(alarm.id)
            return True
        return False

    # -- Bookkeeping -------------------------------------------------------

    def _history(self, alarm: Alarm, kind: str, **extra: Any) -> None:
        self.coordinator.add_history(kind, alarm.label or alarm.describe(), **extra)

    def _persist(self, alarm: Alarm) -> None:
        self.coordinator.store.alarms[alarm.id] = alarm.to_dict()
        self.coordinator.store.async_schedule_save()

    @callback
    def _notify_change(self) -> None:
        async_dispatcher_send(
            self.coordinator.hass, signal_alarm(self.coordinator.entry.entry_id)
        )
