"""Getting up ends the alarm — at once, for good, and only then."""

import asyncio

from homeassistant.util import dt as dt_util
import pytest

from custom_components.herold import alarm_output
from custom_components.herold.const import (
    ALARM_STATUS_ARMED,
    ALARM_STATUS_RINGING,
    ALARM_STATUS_SNOOZED,
    ALARM_STATUS_VERIFYING,
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_RELAPSE_MINUTES,
    CONF_ALARM_ROUTINE,
    CONF_ALARM_UP_ENTITIES,
    CONF_ALARM_UP_SECONDS,
    CONF_ALARM_VERIFY_SECONDS,
    EVENT_ALARM_DISMISSED,
    EVENT_ALARM_MISSED,
    VERIFY_IN_BED,
    VERIFY_LEFT_BED,
)
from custom_components.herold.models import Alarm

from .alarm_common import (
    BED,
    HALLWAY,
    PLAYER,
    AlarmCoordinator,
    advance,
    record_services,
)

ROUTINE = "script.good_morning"


@pytest.fixture
def calls(hass):
    return record_services(
        hass,
        ("media_player", "play_media"),
        ("media_player", "volume_set"),
        ("media_player", "media_stop"),
        ("homeassistant", "turn_on"),
        ("script", "turn_on"),
    )


@pytest.fixture
async def herold(hass, freezer, monkeypatch, calls):
    """06:55, somebody is asleep, and an alarm clock is running."""
    monkeypatch.setattr(alarm_output, "TONE_START_SECONDS", 0)
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-02 05:55:00+00:00")
    hass.config.internal_url = "http://homeassistant.local:8123"
    hass.states.async_set(PLAYER, "idle", {"volume_level": 0.2})
    hass.states.async_set(BED, "on")
    hass.states.async_set(HALLWAY, "off")
    coordinator = AlarmCoordinator(
        hass,
        {
            CONF_ALARM_MEDIA_PLAYER: PLAYER,
            CONF_ALARM_BED_SENSOR: BED,
            CONF_ALARM_UP_ENTITIES: [HALLWAY],
            CONF_ALARM_UP_SECONDS: 45,
            CONF_ALARM_VERIFY_SECONDS: 60,
            CONF_ALARM_ROUTINE: ROUTINE,
        },
    )
    await coordinator.async_setup()
    yield coordinator
    await coordinator.async_shutdown()


def plays(calls) -> int:
    return len([call for call in calls if call[1] == "play_media"])


def routines(calls) -> int:
    return len([call for call in calls if ROUTINE in str(call[2])])


async def set_state(hass, entity_id: str, state: str) -> None:
    hass.states.async_set(entity_id, state)
    await hass.async_block_till_done()


async def ring(hass, freezer, herold, **fields) -> Alarm:
    """Add an alarm for 07:00 and let it go off."""
    alarm = await herold.alarms.async_add(Alarm(time="07:00", **fields))
    await advance(hass, freezer, 300)
    assert alarm.status == ALARM_STATUS_RINGING
    return alarm


# -- The morning that started this ----------------------------------------


async def test_an_alarm_that_ended_mid_ring_stays_ended(
    hass, freezer, herold, calls
) -> None:
    """A ring in progress used to re-arm the alarm that had just ended.

    The one-shot was already gone from the list, so nothing could reach it
    any more: no card, no service, no bed sensor. It rang to the end.
    """
    alarm = await ring(hass, freezer, herold)
    playing, release = asyncio.Event(), asyncio.Event()

    async def _slow(call):
        calls.append(("media_player", "play_media", dict(call.data)))
        playing.set()
        await release.wait()

    hass.services.async_register("media_player", "play_media", _slow)
    second = hass.async_create_task(herold.alarms._async_ring(alarm))
    await playing.wait()

    hass.states.async_set(BED, "off")
    hass.states.async_set(HALLWAY, "on")
    while alarm.id in herold.alarms.alarms:
        await asyncio.sleep(0)
    release.set()
    await second
    await hass.async_block_till_done()

    heard = plays(calls)
    assert herold.store.alarms == {}
    assert herold.alarms._timers == {}
    for _ in range(10):
        await advance(hass, freezer, 45)
    assert plays(calls) == heard
    assert herold.kinds.count("alarm_dismissed") == 1


async def test_a_player_that_starts_late_is_stopped_again(
    hass, freezer, herold, calls
) -> None:
    """The stop came while the tone was loading, and so before the tone."""
    alarm = await ring(hass, freezer, herold)
    playing, release = asyncio.Event(), asyncio.Event()

    async def _slow(call):
        playing.set()
        await release.wait()
        hass.states.async_set(PLAYER, "playing", {"volume_level": 0.4})

    hass.services.async_register("media_player", "play_media", _slow)
    second = hass.async_create_task(herold.alarms._async_ring(alarm))
    await playing.wait()
    hass.states.async_set(BED, "off")
    while alarm.status == ALARM_STATUS_RINGING:
        await asyncio.sleep(0)
    calls.clear()
    release.set()
    await second
    await hass.async_block_till_done()
    assert "media_stop" in [call[1] for call in calls]


# -- Out of bed -------------------------------------------------------------


async def test_leaving_the_bed_silences_at_once(
    hass, freezer, herold, calls
) -> None:
    alarm = await ring(hass, freezer, herold)
    hass.states.async_set(PLAYER, "playing", {"volume_level": 0.4})
    await set_state(hass, BED, "off")

    assert "media_stop" in [call[1] for call in calls]
    assert alarm.status == ALARM_STATUS_VERIFYING
    assert herold.alarms.verify_reason(alarm.id) == VERIFY_LEFT_BED
    # Silent, but not over: the routine waits for certainty.
    assert routines(calls) == 0
    assert alarm.id in herold.alarms.alarms


async def test_staying_up_ends_the_alarm_and_runs_the_routine_once(
    hass, freezer, herold, calls
) -> None:
    ended = []
    hass.bus.async_listen(EVENT_ALARM_DISMISSED, lambda event: ended.append(event))
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)

    assert alarm.id not in herold.alarms.alarms
    assert routines(calls) == 1
    assert [event.data["reason"] for event in ended] == ["got_up"]
    assert herold.kinds.count("alarm_dismissed") == 1
    assert plays(calls) == 1


async def test_rolling_over_does_not_end_the_alarm(
    hass, freezer, herold, calls
) -> None:
    """A load cell reads empty for up to half a minute at the bed's edge."""
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 25)
    await set_state(hass, BED, "on")

    assert alarm.status == ALARM_STATUS_RINGING
    assert plays(calls) == 2
    # The interruption does not use up a ring.
    assert alarm.rings == 1
    await advance(hass, freezer, 46)
    assert alarm.rings == 2
    assert routines(calls) == 0


async def test_presence_elsewhere_confirms_immediately(
    hass, freezer, herold, calls
) -> None:
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 5)
    await set_state(hass, HALLWAY, "on")
    assert alarm.id not in herold.alarms.alarms
    assert routines(calls) == 1


async def test_somebody_else_in_the_hallway_changes_nothing(
    hass, freezer, herold
) -> None:
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, HALLWAY, "on")
    assert alarm.status == ALARM_STATUS_RINGING


@pytest.mark.parametrize("dropout", ["unavailable", "unknown"])
async def test_a_dropout_is_not_getting_up(
    hass, freezer, herold, calls, dropout: str
) -> None:
    """Half a second without radio contact used to end the alarm."""
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, dropout)
    assert alarm.status == ALARM_STATUS_RINGING
    await set_state(hass, BED, "on")
    await advance(hass, freezer, 46)
    assert alarm.status == ALARM_STATUS_RINGING
    assert plays(calls) == 2


async def test_leaving_during_a_dropout_still_counts(
    hass, freezer, herold
) -> None:
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, "unavailable")
    await set_state(hass, BED, "off")
    assert alarm.status == ALARM_STATUS_VERIFYING


async def test_zero_seconds_switches_the_detection_off(
    hass, freezer, herold
) -> None:
    """Documented as "off", but it used to mean "dismiss instantly"."""
    herold.config[CONF_ALARM_UP_SECONDS] = 0
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    assert alarm.status == ALARM_STATUS_RINGING


async def test_a_couch_nap_ignores_the_bed(hass, freezer, herold) -> None:
    alarm = await ring(hass, freezer, herold, follow_me=True)
    await set_state(hass, BED, "off")
    await set_state(hass, HALLWAY, "on")
    assert alarm.status == ALARM_STATUS_RINGING


async def test_getting_up_at_night_leaves_tomorrow_alone(
    hass, freezer, herold
) -> None:
    alarm = await herold.alarms.async_add(Alarm(time="07:00", days=["mon"]))
    due = alarm.next_trigger
    await set_state(hass, BED, "off")
    await set_state(hass, HALLWAY, "on")
    await set_state(hass, BED, "on")
    assert (alarm.status, alarm.next_trigger) == (ALARM_STATUS_ARMED, due)


# -- Up before the alarm ----------------------------------------------------


async def test_up_already_rings_once_and_leaves_it_at_that(
    hass, freezer, herold, calls
) -> None:
    """The bed was empty before the first ring, so nothing ever "changed"."""
    alarm = await herold.alarms.async_add(Alarm(time="07:00"))
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 300)
    assert alarm.id not in herold.alarms.alarms
    assert plays(calls) == 1
    assert routines(calls) == 1
    assert herold.history[-1]["reason"] == "already_up"


async def test_getting_up_seconds_before_the_alarm_makes_no_sound(
    hass, freezer, herold, calls
) -> None:
    alarm = await herold.alarms.async_add(Alarm(time="07:00"))
    await advance(hass, freezer, 290)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 10)
    assert alarm.status == ALARM_STATUS_VERIFYING
    await advance(hass, freezer, 46)
    assert alarm.id not in herold.alarms.alarms
    assert plays(calls) == 0
    assert routines(calls) == 1


async def test_a_bed_nobody_was_seen_leaving_rings_on(
    hass, freezer, herold, calls
) -> None:
    """Asleep on the couch, or a broken sensor: an empty bed proves nothing."""
    herold.store.bed = {"occupied": False}
    hass.states.async_set(BED, "off")
    await hass.async_block_till_done()
    herold.store.bed = {"occupied": False}
    alarm = await ring(hass, freezer, herold)
    for _ in range(3):
        await advance(hass, freezer, 46)
    assert alarm.status == ALARM_STATUS_RINGING
    assert plays(calls) == 4


async def test_a_backup_alarm_does_not_repeat_the_routine(
    hass, freezer, herold, calls
) -> None:
    await ring(hass, freezer, herold)
    backup = await herold.alarms.async_add(Alarm(time="07:10"))
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    assert routines(calls) == 1
    await advance(hass, freezer, 600)
    assert backup.id not in herold.alarms.alarms
    assert routines(calls) == 1


# -- Dismissing in bed ------------------------------------------------------


async def test_a_dismiss_in_bed_only_buys_time(
    hass, freezer, herold, calls
) -> None:
    alarm = await ring(hass, freezer, herold)
    await herold.alarms.async_dismiss()
    assert alarm.status == ALARM_STATUS_VERIFYING
    assert herold.alarms.verify_reason(alarm.id) == VERIFY_IN_BED
    due = alarm.next_trigger
    assert (due - dt_util.utcnow()).total_seconds() == 60

    # Hammering the button is not getting up and must not extend the peace.
    await advance(hass, freezer, 30)
    await herold.alarms.async_dismiss()
    assert alarm.next_trigger == due
    await advance(hass, freezer, 31)
    assert alarm.status == ALARM_STATUS_RINGING
    assert routines(calls) == 0


async def test_getting_up_after_the_dismiss_settles_it(
    hass, freezer, herold, calls
) -> None:
    alarm = await ring(hass, freezer, herold)
    await herold.alarms.async_dismiss()
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    assert alarm.id not in herold.alarms.alarms
    assert (plays(calls), routines(calls)) == (1, 1)


async def test_force_overrules_the_bed(hass, freezer, herold) -> None:
    alarm = await ring(hass, freezer, herold)
    await herold.alarms.async_dismiss(force=True)
    assert alarm.id not in herold.alarms.alarms


async def test_one_button_ends_every_alarm_that_rings(
    hass, freezer, herold
) -> None:
    await herold.alarms.async_add(Alarm(time="07:00"))
    await ring(hass, freezer, herold)
    await herold.alarms.async_dismiss(force=True)
    assert herold.alarms.alarms == {}


# -- Snoozing ---------------------------------------------------------------


async def test_a_bathroom_trip_does_not_cancel_the_snooze(
    hass, freezer, herold, calls
) -> None:
    alarm = await ring(hass, freezer, herold)
    await herold.alarms.async_snooze(minutes=9)
    await set_state(hass, BED, "off")
    await set_state(hass, HALLWAY, "on")
    await advance(hass, freezer, 120)
    await set_state(hass, BED, "on")
    assert alarm.status == ALARM_STATUS_SNOOZED
    await advance(hass, freezer, 421)
    assert alarm.status == ALARM_STATUS_RINGING
    assert plays(calls) == 2


async def test_staying_up_during_a_snooze_ends_it_quietly(
    hass, freezer, herold, calls
) -> None:
    alarm = await ring(hass, freezer, herold)
    await herold.alarms.async_snooze(minutes=9)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 181)
    assert alarm.id not in herold.alarms.alarms
    assert (plays(calls), routines(calls)) == (1, 1)


# -- Nobody reacts ----------------------------------------------------------


async def test_giving_up_is_not_a_good_morning(
    hass, freezer, herold, calls
) -> None:
    """The routine used to raise the blinds for somebody fast asleep."""
    missed = []
    hass.bus.async_listen(EVENT_ALARM_MISSED, lambda event: missed.append(event))
    alarm = await ring(hass, freezer, herold, urgency="gentle")
    for _ in range(3):
        await advance(hass, freezer, 91)
    assert alarm.id not in herold.alarms.alarms
    assert plays(calls) == 3
    assert routines(calls) == 0
    assert missed[0].data["reason"] == "no_reaction"
    assert herold.kinds[-1] == "alarm_missed"


# -- Going back to bed ------------------------------------------------------


async def test_lying_down_again_wakes_again_if_asked_to(
    hass, freezer, herold, calls
) -> None:
    herold.config[CONF_ALARM_RELAPSE_MINUTES] = 15
    alarm = await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    assert alarm.id not in herold.alarms.alarms

    await set_state(hass, BED, "on")
    await advance(hass, freezer, 91)
    assert alarm.status == ALARM_STATUS_RINGING
    assert "alarm_relapsed" in herold.kinds
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    assert herold.alarms.alarms == {}
    # One morning, one briefing.
    assert routines(calls) == 1


async def test_sitting_down_for_the_socks_is_no_relapse(
    hass, freezer, herold, calls
) -> None:
    herold.config[CONF_ALARM_RELAPSE_MINUTES] = 15
    await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    await set_state(hass, BED, "on")
    await advance(hass, freezer, 60)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 60)
    assert plays(calls) == 1


async def test_without_the_option_going_back_to_bed_is_fine(
    hass, freezer, herold, calls
) -> None:
    await ring(hass, freezer, herold)
    await set_state(hass, BED, "off")
    await advance(hass, freezer, 46)
    await set_state(hass, BED, "on")
    await advance(hass, freezer, 300)
    assert plays(calls) == 1
