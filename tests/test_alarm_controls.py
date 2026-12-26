"""Lock-screen buttons and switches by the bed."""

import pytest

from custom_components.herold import alarm_output
from custom_components.herold.const import (
    ALARM_STATUS_RINGING,
    ALARM_STATUS_SNOOZED,
    ALARM_STATUS_VERIFYING,
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_DISMISS_ENTITIES,
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_PUSH,
    CONF_ALARM_SNOOZE_ENTITIES,
    CONF_MOBILE_APP_DEVICES,
    EVENT_NOTIFICATION_ACTION,
)
from custom_components.herold.models import Alarm

from .alarm_common import BED, PLAYER, AlarmCoordinator, advance, record_services

BUTTON = "event.bedside_button"
SWITCH = "binary_sensor.wall_switch"


@pytest.fixture
def pushes(hass):
    return record_services(hass, ("notify", "mobile_app_phone"))


@pytest.fixture
async def herold(hass, freezer, monkeypatch, pushes):
    monkeypatch.setattr(alarm_output, "TONE_START_SECONDS", 0)
    record_services(hass, ("media_player", "play_media"))
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-02 05:55:00+00:00")
    hass.config.internal_url = "http://homeassistant.local:8123"
    hass.states.async_set(PLAYER, "idle")
    hass.states.async_set(BED, "on")
    hass.states.async_set(BUTTON, "2026-03-01T22:00:00+00:00")
    hass.states.async_set(SWITCH, "off")
    coordinator = AlarmCoordinator(
        hass,
        {
            CONF_ALARM_MEDIA_PLAYER: PLAYER,
            CONF_ALARM_BED_SENSOR: BED,
            CONF_MOBILE_APP_DEVICES: ["notify.mobile_app_phone"],
            CONF_ALARM_SNOOZE_ENTITIES: [BUTTON],
            CONF_ALARM_DISMISS_ENTITIES: [SWITCH],
        },
    )
    await coordinator.async_setup()
    yield coordinator
    await coordinator.async_shutdown()


async def ring(hass, freezer, herold, **fields) -> Alarm:
    alarm = await herold.alarms.async_add(Alarm(time="07:00", **fields))
    await advance(hass, freezer, 300)
    assert alarm.status == ALARM_STATUS_RINGING
    return alarm


def actions(push) -> list[str]:
    return [action["title"] for action in push[2]["data"]["actions"]]


async def test_ringing_puts_the_controls_on_the_phone_once(
    hass, freezer, herold, pushes
) -> None:
    await ring(hass, freezer, herold, label="Arbeit")
    await advance(hass, freezer, 46)
    assert len(pushes) == 1
    assert "Arbeit" in pushes[0][2]["title"]
    assert actions(pushes[0]) == ["Schlummern", "Ich bin wach"]


async def test_the_phone_can_snooze_and_dismiss(
    hass, freezer, herold, pushes
) -> None:
    alarm = await ring(hass, freezer, herold)
    snooze, _dismiss = pushes[0][2]["data"]["actions"]
    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": snooze["action"]})
    await hass.async_block_till_done()
    assert alarm.status == ALARM_STATUS_SNOOZED
    # Nothing to press while it is quiet.
    assert pushes[-1][2]["message"] == "clear_notification"

    await advance(hass, freezer, 541)
    assert alarm.status == ALARM_STATUS_RINGING
    dismiss = pushes[-1][2]["data"]["actions"][-1]
    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": dismiss["action"]})
    await hass.async_block_till_done()
    # The phone is reachable from under the blanket; the bed check applies.
    assert alarm.status == ALARM_STATUS_VERIFYING


async def test_no_snooze_button_without_a_snooze(
    hass, freezer, herold, pushes
) -> None:
    alarm = await ring(hass, freezer, herold, urgency="insistent")
    await herold.alarms.async_snooze(alarm.id)
    await advance(hass, freezer, 541)
    assert actions(pushes[-1]) == ["Ich bin wach"]


async def test_the_controls_disappear_with_the_alarm(
    hass, freezer, herold, pushes
) -> None:
    await ring(hass, freezer, herold)
    await herold.alarms.async_dismiss(force=True)
    await hass.async_block_till_done()
    assert pushes[-1][2]["message"] == "clear_notification"
    assert pushes[-1][2]["data"]["tag"] == pushes[0][2]["data"]["tag"]


async def test_the_push_can_be_switched_off(
    hass, freezer, herold, pushes
) -> None:
    herold.config[CONF_ALARM_PUSH] = False
    await ring(hass, freezer, herold)
    assert pushes == []


async def test_a_missed_alarm_says_so(hass, freezer, herold, pushes) -> None:
    await ring(hass, freezer, herold, urgency="gentle")
    for _ in range(3):
        await advance(hass, freezer, 91)
    assert "verpasst" in pushes[-1][2]["title"]


async def test_somebody_elses_notification_is_ignored(
    hass, freezer, herold
) -> None:
    alarm = await ring(hass, freezer, herold)
    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {"action": "OPEN_GARAGE"})
    hass.bus.async_fire(EVENT_NOTIFICATION_ACTION, {})
    await hass.async_block_till_done()
    assert alarm.status == ALARM_STATUS_RINGING


async def test_a_button_by_the_bed_snoozes(hass, freezer, herold) -> None:
    alarm = await ring(hass, freezer, herold)
    hass.states.async_set(BUTTON, "2026-03-02T06:00:05+00:00")
    await hass.async_block_till_done()
    assert alarm.status == ALARM_STATUS_SNOOZED


async def test_a_reconnecting_button_presses_nothing(
    hass, freezer, herold
) -> None:
    """It comes back with the time of its last press as its state."""
    alarm = await ring(hass, freezer, herold)
    hass.states.async_set(BUTTON, "unavailable")
    hass.states.async_set(BUTTON, "2026-03-01T22:00:00+00:00")
    hass.states.async_set(SWITCH, "unavailable")
    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    assert alarm.status == ALARM_STATUS_RINGING


async def test_a_switch_counts_when_pressed_not_when_released(
    hass, freezer, herold
) -> None:
    alarm = await ring(hass, freezer, herold)
    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    due = alarm.next_trigger
    assert alarm.status == ALARM_STATUS_VERIFYING
    await advance(hass, freezer, 1)
    hass.states.async_set(SWITCH, "off")
    await hass.async_block_till_done()
    assert alarm.next_trigger == due


async def test_the_button_does_nothing_on_an_ordinary_evening(
    hass, freezer, herold
) -> None:
    alarm = await herold.alarms.async_add(Alarm(time="07:00"))
    hass.states.async_set(BUTTON, "2026-03-02T05:56:00+00:00")
    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    assert alarm.id in herold.alarms.alarms
