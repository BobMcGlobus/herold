"""One whole morning through the real integration: entities, services, bed."""

import json
from pathlib import Path
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

import custom_components.herold as herold
from custom_components.herold import alarm_output
from custom_components.herold.const import (
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_ROOM,
    CONF_ALARM_ROUTINE,
    CONF_ALARM_UP_SECONDS,
    CONF_ROOMS,
    DOMAIN,
)

from .alarm_common import BED, PLAYER, advance, record_services

MANIFEST = json.loads((Path(herold.__file__).parent / "manifest.json").read_text())
RINGING = "binary_sensor.herold_alarm_ringing"
NEXT = "sensor.herold_next_alarm"


@pytest.fixture
def calls(hass):
    return record_services(
        hass,
        ("media_player", "play_media"),
        ("media_player", "volume_set"),
        ("media_player", "media_stop"),
        ("homeassistant", "turn_on"),
        ("script", "turn_on"),
        ("light", "turn_on"),
    )


@pytest.fixture
async def entry(hass, freezer, monkeypatch, enable_custom_integrations, calls):
    # The clock is frozen, so anything that sleeps would sleep forever.
    monkeypatch.setattr(alarm_output, "TONE_START_SECONDS", 0)
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-03-02 05:30:00+00:00")
    hass.config.internal_url = "http://homeassistant.local:8123"
    # Only the web frontend and friends are left out; Herold itself is real.
    hass.config.components.update({*MANIFEST["dependencies"]} - {"todo"})
    hass.config.components.update(MANIFEST["after_dependencies"])
    hass.data["websocket_api"] = {}
    assert await async_setup_component(hass, "todo", {})
    hass.states.async_set(PLAYER, "idle", {"volume_level": 0.2})
    hass.states.async_set(BED, "on")
    hass.states.async_set("light.bedside", "off")
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Herold",
        data={
            CONF_ROOMS: [
                {
                    "name": "Bedroom",
                    "occupancy_entities": ["binary_sensor.bedroom"],
                    "media_player_entity": PLAYER,
                    "flash_entities": ["light.bedside"],
                }
            ],
            CONF_ALARM_ROOM: "Bedroom",
            CONF_ALARM_MEDIA_PLAYER: PLAYER,
            CONF_ALARM_BED_SENSOR: BED,
            CONF_ALARM_UP_SECONDS: 45,
            CONF_ALARM_ROUTINE: "script.good_morning",
        },
    )
    config_entry.add_to_hass(hass)
    with patch.object(herold, "_async_register_card"):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        yield config_entry
        if config_entry.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(config_entry.entry_id)
            await hass.async_block_till_done()


def the_alarm(hass) -> dict:
    return hass.states.get(NEXT).attributes["alarms"][0]


async def test_a_whole_morning(hass, freezer, entry, calls) -> None:
    await hass.services.async_call(
        DOMAIN, "alarm_set", {"time": "07:00", "label": "Work"}, blocking=True
    )
    await hass.async_block_till_done()
    alarm = the_alarm(hass)
    assert alarm["status"] == "armed"
    assert alarm["target_entity"] == PLAYER
    assert [phase["kind"] for phase in alarm["phases"]] == ["lights"]
    assert hass.states.get(NEXT).attributes["in_bed"] is True

    # 06:40, the sunrise begins and climbs.
    await advance(hass, freezer, 601)
    lights = [call[2]["brightness_pct"] for call in calls if call[0] == "light"]
    assert lights == [1]
    hass.states.async_set("light.bedside", "on", {"brightness": 3})
    for _ in range(10):
        await advance(hass, freezer, 60)
    lights = [call[2]["brightness_pct"] for call in calls if call[0] == "light"]
    assert lights == sorted(lights)
    assert 10 < lights[-1] < 30

    # 07:00, it rings.
    for _ in range(10):
        await advance(hass, freezer, 60)
    assert hass.states.get(RINGING).state == "on"
    assert hass.states.get(RINGING).attributes["status"] == "ringing"
    assert [call for call in calls if call[1] == "play_media"]
    assert [call[2] for call in calls if call[0] == "light"][-1][
        "brightness_pct"
    ] == 60

    # Pressing the button in bed only pauses it.
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.herold_dismiss_alarm"}, blocking=True
    )
    assert hass.states.get(RINGING).attributes["verify_reason"] == "in_bed"
    assert the_alarm(hass)["snooze_seconds"] == 60

    # Getting up settles it, and the day begins.
    hass.states.async_set(BED, "off")
    await hass.async_block_till_done()
    assert hass.states.get(RINGING).attributes["verify_reason"] == "left_bed"
    await advance(hass, freezer, 46)
    assert hass.states.get(RINGING).state == "off"
    assert hass.states.get(NEXT).attributes["alarms"] == []
    assert "script.good_morning" in str(calls)
    kinds = [
        item["kind"]
        for item in hass.states.get("sensor.herold_history").attributes["entries"]
    ]
    assert kinds == ["alarm_dismissed", "alarm_triggered", "alarm_set"]


async def test_the_history_keeps_its_timestamps(hass, freezer, entry) -> None:
    """ "when" used to be overwritten by "einmalig um 07:00 Uhr"."""
    await hass.services.async_call(
        DOMAIN, "alarm_set", {"time": "07:00"}, blocking=True
    )
    await hass.async_block_till_done()
    newest = hass.states.get("sensor.herold_history").attributes["entries"][0]
    assert newest["when"].startswith("2026-03-02T05:30")
    assert newest["schedule"] == "einmalig um 07:00 Uhr"


async def test_the_way_out_when_the_sensor_is_wrong(
    hass, freezer, entry
) -> None:
    await hass.services.async_call(
        DOMAIN, "alarm_set", {"time": "07:00"}, blocking=True
    )
    await advance(hass, freezer, 1801)
    assert hass.states.get(RINGING).state == "on"
    await hass.services.async_call(
        DOMAIN, "alarm_dismiss", {"force": True}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(RINGING).state == "off"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "alarm_dismiss", {}, blocking=True)


async def test_changing_an_option_while_it_rings_does_not_end_it(
    hass, freezer, entry, calls
) -> None:
    """Every saved option reloads the integration."""
    await hass.services.async_call(
        DOMAIN, "alarm_set", {"time": "07:00"}, blocking=True
    )
    await advance(hass, freezer, 1801)
    hass.config_entries.async_update_entry(entry, options={"alarm_volume_max": 0.7})
    await hass.async_block_till_done()
    assert hass.states.get(RINGING).state == "on"
    assert len([call for call in calls if call[1] == "play_media"]) == 2
