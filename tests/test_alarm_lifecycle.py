"""Restarts, days off, early rings — an alarm's life around the ringing."""

from types import SimpleNamespace

from homeassistant.core import CoreState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest

from custom_components.herold import alarm_output
from custom_components.herold.const import (
    ALARM_STATUS_ARMED,
    ALARM_STATUS_RINGING,
    ALARM_STATUS_SNOOZED,
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_COVER_ENTITIES,
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_MOVEMENT_SENSOR,
    CONF_ALARM_SICK_ENTITY,
    CONF_ALARM_SMART_MINUTES,
)
from custom_components.herold.models import Alarm

from .alarm_common import BED, PLAYER, AlarmCoordinator, advance, record_services

MOVEMENT = "binary_sensor.bed_movement"
SICK = "input_boolean.sick"


@pytest.fixture
def calls(hass):
    return record_services(
        hass,
        ("media_player", "play_media"),
        ("media_player", "volume_set"),
        ("media_player", "media_stop"),
        ("cover", "set_cover_position"),
    )


@pytest.fixture
async def boot(hass, freezer, monkeypatch, calls):
    """Start Herold — again and again, on the same storage."""
    monkeypatch.setattr(alarm_output, "TONE_START_SECONDS", 0)
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-02 05:55:00+00:00")
    hass.config.internal_url = "http://homeassistant.local:8123"
    hass.states.async_set(PLAYER, "idle", {"volume_level": 0.2})
    hass.states.async_set(BED, "on")
    store = SimpleNamespace(alarms={}, bed={}, async_schedule_save=lambda: None)
    running: list[AlarmCoordinator] = []

    async def _boot(**config) -> AlarmCoordinator:
        while running:
            await running.pop().async_shutdown()
        coordinator = AlarmCoordinator(
            hass,
            {CONF_ALARM_MEDIA_PLAYER: PLAYER, CONF_ALARM_BED_SENSOR: BED, **config},
            store=store,
        )
        running.append(coordinator)
        await coordinator.async_setup()
        await hass.async_block_till_done()
        return coordinator

    yield _boot
    while running:
        await running.pop().async_shutdown()


def plays(calls) -> int:
    return len([call for call in calls if call[1] == "play_media"])


# -- Restarts ---------------------------------------------------------------


async def test_a_restart_mid_ring_picks_the_alarm_up_again(
    hass, freezer, boot, calls
) -> None:
    """It used to be re-armed for the next day, one-shots included."""
    herold = await boot()
    alarm = await herold.alarms.async_add(Alarm(time="07:00"))
    await advance(hass, freezer, 300)
    freezer.tick(60)

    herold = await boot()
    resumed = herold.alarms.alarms[alarm.id]
    assert resumed.status == ALARM_STATUS_RINGING
    assert resumed.rings == 2
    # The same wake-up, not a new one.
    assert "alarm_triggered" not in herold.kinds
    assert plays(calls) == 2


async def test_it_waits_until_home_assistant_has_started(
    hass, freezer, boot, calls
) -> None:
    """Ringing on speakers that do not exist yet rings on nothing."""
    herold = await boot()
    await herold.alarms.async_add(Alarm(time="07:00"))
    await advance(hass, freezer, 300)
    hass.set_state(CoreState.starting)
    herold = await boot()
    assert plays(calls) == 1
    hass.set_state(CoreState.running)
    hass.bus.async_fire("homeassistant_started")
    await hass.async_block_till_done()
    assert plays(calls) == 2


async def test_a_restart_across_the_alarm_time_rings_late(
    hass, freezer, boot, calls
) -> None:
    herold = await boot()
    await herold.alarms.async_add(Alarm(time="07:00"))
    await herold.async_shutdown()
    freezer.move_to("2026-03-02 06:08:00+00:00")
    herold = await boot()
    assert herold.alarms.ringing is not None
    assert "alarm_triggered" in herold.kinds


async def test_far_too_late_is_reported_not_rung(
    hass, freezer, boot, calls
) -> None:
    herold = await boot()
    one_shot = await herold.alarms.async_add(Alarm(time="07:00"))
    daily = await herold.alarms.async_add(
        Alarm(time="07:05", days=["mon", "tue"])
    )
    await herold.async_shutdown()
    freezer.move_to("2026-03-02 09:00:00+00:00")
    herold = await boot()
    assert plays(calls) == 0
    assert herold.kinds == ["alarm_missed", "alarm_missed"]
    # "Today at seven" does not become tomorrow at seven.
    assert one_shot.id not in herold.alarms.alarms
    assert herold.alarms.alarms[daily.id].status == ALARM_STATUS_ARMED
    assert dt_util.as_local(herold.alarms.alarms[daily.id].next_trigger).day == 3


async def test_a_snooze_survives_a_restart(hass, freezer, boot, calls) -> None:
    herold = await boot()
    alarm = await herold.alarms.async_add(Alarm(time="07:00"))
    await advance(hass, freezer, 300)
    await herold.alarms.async_snooze(minutes=9)
    due = alarm.next_trigger
    herold = await boot()
    resumed = herold.alarms.alarms[alarm.id]
    assert (resumed.status, resumed.next_trigger) == (ALARM_STATUS_SNOOZED, due)
    await advance(hass, freezer, 541)
    assert resumed.status == ALARM_STATUS_RINGING


async def test_shutting_down_leaves_no_speaker_at_alarm_volume(
    hass, freezer, boot, calls
) -> None:
    herold = await boot()
    await herold.alarms.async_add(Alarm(time="07:00"))
    await advance(hass, freezer, 300)
    await herold.async_shutdown()
    volumes = [call[2]["volume_level"] for call in calls if call[1] == "volume_set"]
    assert volumes[-1] == 0.2


async def test_having_left_the_bed_survives_a_restart(
    hass, freezer, boot, calls
) -> None:
    herold = await boot()
    await herold.alarms.async_add(Alarm(time="07:00"))
    hass.states.async_set(BED, "off")
    await hass.async_block_till_done()
    freezer.tick(60)
    herold = await boot()
    await advance(hass, freezer, 240)
    assert plays(calls) == 1
    assert herold.alarms.alarms == {}


# -- Days off ---------------------------------------------------------------


async def test_a_blocked_one_shot_is_gone_not_postponed(
    hass, freezer, boot, calls
) -> None:
    hass.states.async_set(SICK, "on")
    herold = await boot(**{CONF_ALARM_SICK_ENTITY: SICK})
    await herold.alarms.async_add(Alarm(time="07:00", workday_only=True))
    await advance(hass, freezer, 300)
    assert plays(calls) == 0
    assert herold.alarms.alarms == {}
    assert herold.history[-1]["reason"] == "sick day"


async def test_a_blocked_daily_alarm_waits_for_tomorrow(
    hass, freezer, boot, calls
) -> None:
    hass.states.async_set(SICK, "on")
    herold = await boot(**{CONF_ALARM_SICK_ENTITY: SICK})
    alarm = await herold.alarms.async_add(
        Alarm(time="07:00", days=["mon", "tue"], workday_only=True)
    )
    await advance(hass, freezer, 300)
    assert dt_util.as_local(alarm.next_trigger).day == 3


# -- Controls that do not apply ---------------------------------------------


async def test_only_a_ringing_alarm_can_be_dismissed(
    hass, freezer, boot
) -> None:
    """Pressing a button in the evening must not delete tomorrow's alarm."""
    herold = await boot()
    alarm = await herold.alarms.async_add(Alarm(time="07:00"))
    for action in (herold.alarms.async_dismiss, herold.alarms.async_snooze):
        with pytest.raises(HomeAssistantError):
            await action()
        with pytest.raises(HomeAssistantError):
            await action(alarm.id)
    assert alarm.id in herold.alarms.alarms


async def test_skipping_tomorrow_does_not_disturb_the_ringing(
    hass, freezer, boot
) -> None:
    herold = await boot()
    alarm = await herold.alarms.async_add(
        Alarm(time="07:00", days=["mon", "tue", "wed"])
    )
    await advance(hass, freezer, 300)
    await herold.alarms.async_skip_next(alarm.id)
    assert alarm.status == ALARM_STATUS_RINGING
    await advance(hass, freezer, 46)
    assert alarm.rings == 2
    await herold.alarms.async_dismiss(force=True)
    # Monday rang, Tuesday is skipped.
    assert dt_util.as_local(alarm.next_trigger).day == 4


# -- Light sleep ------------------------------------------------------------


async def _move(hass) -> None:
    hass.states.async_set(MOVEMENT, "on")
    await hass.async_block_till_done()
    hass.states.async_set(MOVEMENT, "off")
    await hass.async_block_till_done()


async def test_restlessness_before_the_alarm_rings_it_early(
    hass, freezer, boot, calls
) -> None:
    hass.states.async_set(MOVEMENT, "off")
    herold = await boot(
        **{
            CONF_ALARM_MOVEMENT_SENSOR: MOVEMENT,
            CONF_ALARM_SMART_MINUTES: 10,
            CONF_ALARM_COVER_ENTITIES: ["cover.bedroom"],
        }
    )
    alarm = await herold.alarms.async_add(
        Alarm(time="07:04", days=["mon", "tue"])
    )
    await _move(hass)
    assert alarm.status == ALARM_STATUS_ARMED
    await _move(hass)
    assert alarm.status == ALARM_STATUS_RINGING
    # Awake at 06:55 instead of 07:04 — but not in the dark.
    assert "set_cover_position" in [call[1] for call in calls]
    await herold.alarms.async_dismiss(force=True)
    # 07:04 today has been served; it must not ring a second time.
    assert dt_util.as_local(alarm.next_trigger).day == 3


async def test_movement_hours_before_the_alarm_means_nothing(
    hass, freezer, boot
) -> None:
    hass.states.async_set(MOVEMENT, "off")
    herold = await boot(
        **{CONF_ALARM_MOVEMENT_SENSOR: MOVEMENT, CONF_ALARM_SMART_MINUTES: 10}
    )
    alarm = await herold.alarms.async_add(Alarm(time="08:00"))
    for _ in range(4):
        await _move(hass)
    assert alarm.status == ALARM_STATUS_ARMED


# -- The card's timeline ----------------------------------------------------


async def test_the_phases_say_when_light_and_blinds_start(
    hass, freezer, boot
) -> None:
    herold = await boot(**{CONF_ALARM_COVER_ENTITIES: ["cover.bedroom"]})
    alarm = await herold.alarms.async_add(Alarm(time="07:30"))
    phases = {
        phase["kind"]: dt_util.as_local(dt_util.parse_datetime(phase["at"]))
        for phase in herold.alarms.pre_phases(alarm)
    }
    assert phases["lights"].strftime("%H:%M") == "07:10"
    assert phases["covers"].strftime("%H:%M") == "07:25"
