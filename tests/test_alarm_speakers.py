"""An alarm must be heard, whatever the first speaker thinks about it."""

import asyncio

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.herold import alarm_output
from custom_components.herold.const import (
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_SAT_ENTITY,
    CONF_PRIMARY_TTS,
)
from custom_components.herold.models import Alarm, Room

from .alarm_common import PLAYER, SATELLITE, AlarmCoordinator, record_services

TV = "media_player.television"


@pytest.fixture
def calls(hass):
    return record_services(
        hass,
        ("media_player", "play_media"),
        ("media_player", "volume_set"),
        ("media_player", "media_stop"),
        ("media_player", "media_pause"),
        ("assist_satellite", "announce"),
        ("tts", "speak"),
    )


@pytest.fixture
def herold(hass, monkeypatch, calls):
    for name in (
        "TONE_START_SECONDS",
        "TONE_FINISH_SECONDS",
        "PLAYBACK_CONFIRM_SECONDS",
    ):
        monkeypatch.setattr(alarm_output, name, 0.02)
    monkeypatch.setattr(alarm_output, "PLAYBACK_POLL_SECONDS", 0.005)
    hass.config.internal_url = "http://homeassistant.local:8123"
    hass.states.async_set(PLAYER, "idle", {"volume_level": 0.2})
    hass.states.async_set(SATELLITE, "idle")
    return AlarmCoordinator(
        hass, {CONF_ALARM_MEDIA_PLAYER: PLAYER, CONF_ALARM_SAT_ENTITY: SATELLITE}
    )


def alarm(**fields) -> Alarm:
    return Alarm(time="07:00", **fields)


def named(calls, service: str) -> list[dict]:
    return [call[2] for call in calls if call[1] == service]


def playable(hass, calls, seconds: float = 0.01) -> None:
    """A player that reports playing, and idle again when the tone is over."""

    async def _play(call):
        calls.append(("media_player", "play_media", dict(call.data)))
        entity_id = call.data["entity_id"]
        hass.states.async_set(entity_id, "playing", {"volume_level": 0.4})
        hass.async_create_task(_finish(entity_id))

    async def _finish(entity_id: str) -> None:
        await asyncio.sleep(seconds)
        hass.states.async_set(entity_id, "idle", {"volume_level": 0.4})

    hass.services.async_register("media_player", "play_media", _play)


async def test_the_tone_comes_first_the_message_second(
    hass, herold, calls
) -> None:
    playable(hass, calls)
    assert await herold.alarm_output.async_ring(alarm(message="Auf!"), 1)
    order = [call[1] for call in calls if call[1] in ("play_media", "announce")]
    assert order == ["play_media", "announce"]
    assert named(calls, "announce")[0]["message"] == "Auf!"


async def test_a_mute_player_hands_over_to_the_satellite(
    hass, herold, calls
) -> None:
    """State `unknown`, accepts the file, never plays: a very quiet morning."""
    hass.states.async_set(PLAYER, "unknown")
    ring = alarm()
    assert await herold.alarm_output.async_ring(ring, 1)
    announced = named(calls, "announce")[0]
    assert announced["preannounce_media_id"].endswith("chime.wav")

    # From now on the satellite goes first; nobody waits for the mute one.
    await herold.alarm_output.async_ring(ring, 2)
    assert len(named(calls, "play_media")) == 1


async def test_an_unknown_player_that_does_play_is_fine(
    hass, herold, calls
) -> None:
    hass.states.async_set(PLAYER, "unknown")
    playable(hass, calls)
    assert await herold.alarm_output.async_ring(alarm(announce=False), 1)
    assert named(calls, "announce") == []


async def test_an_offline_player_is_not_even_asked(hass, herold, calls) -> None:
    hass.states.async_set(PLAYER, "unavailable")
    assert await herold.alarm_output.async_ring(alarm(), 1)
    assert named(calls, "play_media") == []
    assert named(calls, "announce")


async def test_a_hanging_player_does_not_hang_the_alarm(
    hass, herold, calls, monkeypatch
) -> None:
    monkeypatch.setattr(alarm_output, "OUTPUT_TIMEOUT_SECONDS", 0.05)

    async def _hang(call):
        await asyncio.sleep(30)

    hass.services.async_register("media_player", "play_media", _hang)
    assert await herold.alarm_output.async_ring(alarm(), 1)
    assert named(calls, "announce")


async def test_a_broken_file_becomes_the_built_in_tone(
    hass, herold, calls
) -> None:
    async def _picky(call):
        if "song" in call.data["media_content_id"]:
            raise HomeAssistantError("no such file")
        calls.append(("media_player", "play_media", dict(call.data)))

    hass.services.async_register("media_player", "play_media", _picky)
    ring = alarm(sound_mode="media", sound="https://x/song.mp3")
    assert await herold.alarm_output.async_ring(ring, 1)
    assert named(calls, "play_media")[0]["media_content_id"].endswith("chime.wav")


async def test_nothing_at_all_is_admitted(hass, herold, calls) -> None:
    hass.states.async_set(PLAYER, "unavailable")
    hass.states.async_set(SATELLITE, "unavailable")
    assert await herold.alarm_output.async_ring(alarm(), 1) is False


async def test_a_television_is_the_last_choice(hass, herold, calls) -> None:
    hass.states.async_set(TV, "off", {"device_class": "tv"})
    herold.config = {}
    herold.room = Room(
        name="Living room",
        occupancy_entities=[],
        media_player_entity=TV,
        sat_entity=SATELLITE,
    )
    assert await herold.alarm_output.async_outputs(alarm()) == [SATELLITE, TV]
    pinned = alarm(target=TV)
    assert (await herold.alarm_output.async_outputs(pinned))[0] == TV


async def test_a_speechless_alarm_still_makes_a_noise(
    hass, herold, calls
) -> None:
    herold.config = {CONF_ALARM_MEDIA_PLAYER: PLAYER}
    assert await herold.alarm_output.async_ring(alarm(sound_mode="announce"), 1)
    assert named(calls, "play_media")


async def test_later_rings_repeat_the_tone(hass, herold, calls) -> None:
    """Six seconds of tone, forty of silence: easily slept through."""
    playable(hass, calls)
    ring = alarm(announce=False)
    await herold.alarm_output.async_ring(ring, 1)
    assert len(named(calls, "play_media")) == 1
    await herold.alarm_output.async_ring(ring, 3)
    assert len(named(calls, "play_media")) == 4


async def test_speech_on_the_same_speaker_waits_for_the_tone(
    hass, herold, calls
) -> None:
    """Speaking replaces the tone on a shared speaker — after a millisecond."""
    herold.config = {
        CONF_ALARM_MEDIA_PLAYER: PLAYER,
        CONF_PRIMARY_TTS: "tts.home",
    }
    playable(hass, calls)
    states = []

    async def _speak(call):
        states.append(hass.states.get(PLAYER).state)

    hass.services.async_register("tts", "speak", _speak)
    await herold.alarm_output.async_ring(alarm(), 1)
    assert states == ["idle"]


async def test_the_satellite_climbs_in_volume_too(hass, herold, calls) -> None:
    """Its volume belongs to a media player on the same device."""
    entry = MockConfigEntry(domain="esphome")
    other = MockConfigEntry(domain="music_assistant")
    entry.add_to_hass(hass)
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("esphome", "sat")}
    )
    registry = er.async_get(hass)
    for domain, config_entry, name in (
        ("media_player", other, "copy"),
        ("assist_satellite", entry, "wall"),
        ("media_player", entry, "sat"),
    ):
        registry.async_get_or_create(
            domain,
            config_entry.domain,
            name,
            suggested_object_id=name,
            config_entry=config_entry,
            device_id=device.id,
        )
    hass.states.async_set("media_player.sat", "idle", {"volume_level": 1.0})
    hass.states.async_set("assist_satellite.wall", "idle")
    ring = alarm(target="assist_satellite.wall")
    await herold.alarm_output.async_ring(ring, 1)
    await herold.alarm_output.async_stop(ring)
    volumes = [
        (data["entity_id"], data["volume_level"])
        for data in named(calls, "volume_set")
    ]
    assert [entity_id for entity_id, _ in volumes] == ["media_player.sat"] * 2
    assert volumes[0][1] < 1.0
    assert volumes[1][1] == 1.0


async def test_the_stop_goes_where_the_sound_is(hass, herold, calls) -> None:
    """Getting up changes the target; the noise stays where it was."""
    ring = alarm()
    await herold.alarm_output.async_ring(ring, 1)
    herold.config[CONF_ALARM_MEDIA_PLAYER] = "media_player.kitchen"
    hass.states.async_set("media_player.kitchen", "playing")
    hass.states.async_set(PLAYER, "playing")
    await herold.alarm_output.async_stop(ring)
    await hass.async_block_till_done()
    assert [data["entity_id"] for data in named(calls, "media_stop")] == [PLAYER]


async def test_a_player_without_stop_is_paused(hass, herold, calls) -> None:
    ring = alarm()
    await herold.alarm_output.async_ring(ring, 1)
    hass.states.async_set(PLAYER, "playing", {"supported_features": 1})
    await herold.alarm_output.async_stop(ring)
    await hass.async_block_till_done()
    assert named(calls, "media_pause")
    assert not named(calls, "media_stop")


async def test_a_voice_snooze_says_the_message_once(hass, herold, calls) -> None:
    """The question opens with it; announcing it first made it twice."""
    asked = []

    async def _ask(call):
        asked.append(call.data["question"])
        return {"id": "snooze"}

    hass.services.async_register(
        "assist_satellite", "ask_question", _ask, supports_response="only"
    )
    ring = alarm(voice_snooze=True, message="Guten Morgen.")
    await herold.alarm_output.async_ring(ring, 1)
    await herold.alarm_output.async_ask_snooze(ring)
    assert "message" not in named(calls, "announce")[0]
    assert named(calls, "announce")[0]["media_id"].endswith(".wav")
    assert asked[0].startswith("Guten Morgen.")


async def test_the_test_run_reports_a_mute_speaker(hass, herold, calls) -> None:
    hass.states.async_set(PLAYER, "unknown")
    result = await herold.alarm_output.async_test(alarm())
    assert result["sound"] is False
    assert PLAYER in result["error"]
