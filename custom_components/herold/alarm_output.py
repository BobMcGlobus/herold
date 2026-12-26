"""Everything an alarm does to the room: sound, light, blinds, routine.

A spoken sentence is not a wake-up signal — it has no attack and no
frequency peaks, which is why alarms used to be sleepable-through. Alarms
therefore play an actual tone first and speak the message once it is over.

A speaker is preferred, but never trusted: a player may accept the tone and
stay silent, and no alarm may hinge on one device. Every ring walks down a
list of outputs until one of them demonstrably plays — and a satellite at
the end of that list is a full alarm clock too, because it can play the
tone as the chime in front of its announcement.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    MediaPlayerEntityFeature,
    async_process_play_media_url,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.util import dt as dt_util

from .const import (
    CARD_STATIC_URL,
    CONF_ALARM_COVER_ENTITIES,
    CONF_ALARM_COVER_POSITION,
    CONF_ALARM_LIGHT_BRIGHTNESS,
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_ROUTINE,
    CONF_ALARM_SAT_ENTITY,
    CONF_ALARM_VOLUME_MAX,
    CONF_ALARM_VOLUME_MIN,
    CONF_PRIMARY_TTS,
    CONTINUOUS_SOUND_MODES,
    DEFAULT_ALARM_COVER_POSITION,
    DEFAULT_ALARM_LIGHT_BRIGHTNESS,
    DEFAULT_ALARM_VOLUME_MAX,
    DEFAULT_ALARM_VOLUME_MIN,
    DEFAULT_BUILTIN_SOUND,
    DEFAULT_SEARCH_LIMIT,
    DEFAULT_TEST_SECONDS,
    MAX_SEARCH_LIMIT,
    OUTPUT_TIMEOUT_SECONDS,
    PLAYBACK_CONFIRM_SECONDS,
    PLAYBACK_POLL_SECONDS,
    PLAYING_STATES,
    SOUND_MODE_ANNOUNCE_ONLY,
    SOUND_MODE_BUILTIN,
    SOUND_MODE_MEDIA,
    SOUND_MODE_MUSIC_ASSISTANT,
    SOUND_URL_PATH,
    TEST_SCOPE_ALL,
    TEST_SCOPE_COVER,
    TEST_SCOPE_LIGHT,
    TEST_SCOPE_SOUND,
    TEST_SNAPSHOT_SCENE,
    TONE_FINISH_SECONDS,
    TONE_START_SECONDS,
    VOICE_ANSWER_DISMISS,
    VOICE_ANSWER_SNOOZE,
    VOICE_DISMISS_SENTENCES,
    VOICE_SNOOZE_QUESTION,
    VOICE_SNOOZE_SENTENCES,
)
from .models import Alarm
from .sunrise import Sunrise

if TYPE_CHECKING:
    from datetime import datetime, timedelta

    from homeassistant.core import HomeAssistant

    from .coordinator import HeroldCoordinator
    from .models import Room

_LOGGER = logging.getLogger(__name__)


def is_display(hass: HomeAssistant, entity_id: str | None) -> bool:
    """True for a television, which makes a poor alarm speaker.

    A TV sleeps at night, wakes slowly, and its streaming stack refuses
    plenty of perfectly ordinary audio files. The room router does not know
    that; it just sees a media player in the active room.
    """
    if not entity_id:
        return False
    state = hass.states.get(entity_id)
    return state is not None and state.attributes.get("device_class") == "tv"


def split_output(entity_id: str) -> tuple[str | None, str | None]:
    """Sort a pinned target into the (media_player, satellite) pair."""
    if entity_id.startswith("assist_satellite."):
        return (None, entity_id)
    return (entity_id, None)


def _always() -> bool:
    return True


@dataclass
class _Outputs:
    """What an alarm has touched, so that exactly this can be undone.

    Working the target out again when the alarm ends is not good enough:
    the target follows the bed and the active room, and getting up changes
    both. Stopping "the" speaker would then address the wrong one.
    """

    players: set[str] = field(default_factory=set)
    # Players whose current song is ours, not last night's white noise.
    started: set[str] = field(default_factory=set)
    # Media players belonging to a satellite, and only turned up for it.
    companions: set[str] = field(default_factory=set)
    # Outputs that stayed silent this morning. Asking them again first on
    # every ring would put a pause in front of each one.
    failed: set[str] = field(default_factory=set)


class AlarmOutput:
    """Drives speakers, lights and blinds for the alarm clock."""

    def __init__(self, coordinator: HeroldCoordinator) -> None:
        self.coordinator = coordinator
        self._used: dict[str, _Outputs] = {}
        self._routines: dict[str, datetime] = {}
        self._sunrises: dict[str, Sunrise] = {}

    # -- Targets -----------------------------------------------------------

    async def async_targets(self, alarm: Alarm) -> tuple[str | None, str | None]:
        """Return (media_player, satellite) to use for this alarm.

        The speaker is preferred: it can play music, the satellite cannot.
        A satellite only wins when the alarm wants to be snoozed by voice,
        because that needs a conversation.

        An alarm may pin its own target. That is not a nicety: the room
        router will happily hand an alarm to whatever media player the
        active room owns, and an Apple TV is a poor thing to be woken by.
        """
        if alarm.target:
            return split_output(alarm.target)

        room = await self.coordinator.async_get_alarm_room(alarm)
        config = self.coordinator.config
        # Configured overrides are the sleeping setup; an alarm that is
        # explicitly not about sleeping must not inherit them.
        player = (None if alarm.follow_me else config.get(CONF_ALARM_MEDIA_PLAYER)) or (
            room.media_player_entity if room else None
        )
        satellite = (
            None if alarm.follow_me else config.get(CONF_ALARM_SAT_ENTITY)
        ) or (room.sat_entity if room else None)

        if alarm.voice_snooze and satellite:
            return (None, satellite)
        return (player, satellite)

    def volume_for_ring(self, alarm: Alarm, ring: int) -> float:
        """Volume for this ring, between the configured floor and ceiling.

        Absolute rather than a fraction of the room's "loud" level: a
        speaker left at 5 % overnight must not swallow the alarm.
        """
        config = self.coordinator.config
        floor = float(config.get(CONF_ALARM_VOLUME_MIN, DEFAULT_ALARM_VOLUME_MIN))
        ceiling = float(config.get(CONF_ALARM_VOLUME_MAX, DEFAULT_ALARM_VOLUME_MAX))
        floor, ceiling = min(floor, ceiling), max(floor, ceiling)
        ramp: tuple[float, ...] = alarm.profile["ramp"]
        factor = ramp[min(max(ring - 1, 0), len(ramp) - 1)]
        return round(floor + (ceiling - floor) * factor, 3)

    # -- Ringing -----------------------------------------------------------

    async def async_outputs(self, alarm: Alarm) -> list[str]:
        """Every output this alarm may ring on, best one first.

        The first entry is what the user asked for. The rest exists for the
        morning on which that one is asleep, offline or refuses the file.
        A television that merely happens to be the room's player comes last:
        it takes seconds to turn on and often refuses the file.
        """
        player, satellite = await self.async_targets(alarm)
        room = await self.coordinator.async_get_alarm_room(alarm)
        config = {} if alarm.follow_me else self.coordinator.config
        hass = self.coordinator.hass
        television = (
            player
            if player not in (alarm.target, config.get(CONF_ALARM_MEDIA_PLAYER))
            and is_display(hass, player)
            else None
        )

        spare_players = [
            candidate
            for candidate in (
                config.get(CONF_ALARM_MEDIA_PLAYER),
                room.media_player_entity if room else None,
            )
            if not is_display(hass, candidate)
        ]
        spare_satellites = [
            config.get(CONF_ALARM_SAT_ENTITY),
            room.sat_entity if room else None,
        ]
        if television is not None:
            ordered = [satellite, *spare_satellites, television]
        elif player is not None:
            ordered = [player, *spare_players, satellite, *spare_satellites]
        else:
            ordered = [satellite, *spare_satellites, *spare_players]
        return list(dict.fromkeys(item for item in ordered if item))

    async def async_ring(
        self, alarm: Alarm, ring: int, wanted: Callable[[], bool] = _always
    ) -> bool:
        """Play one ring. Returns False if nothing could be made to sound.

        ``wanted`` is asked after every pause: a ring takes seconds, and
        whoever got up in the meantime must not be talked at.
        """
        used = self._used.setdefault(alarm.id, _Outputs())
        volume = self.volume_for_ring(alarm, ring)
        outputs = await self.async_outputs(alarm)
        outputs.sort(key=lambda entity_id: entity_id in used.failed)
        _player, satellite = await self.async_targets(alarm)
        if satellite and not self.is_reachable(satellite):
            satellite = None

        rang = False
        for entity_id in outputs:
            if rang or not wanted():
                break
            if not self.is_reachable(entity_id):
                _LOGGER.warning(
                    "Alarm %s: %s is not reachable, trying the next output",
                    alarm.id,
                    entity_id,
                )
                continue
            try:
                # A service call may hang for good. One speaker that does
                # must not take the whole alarm down with it.
                async with asyncio.timeout(OUTPUT_TIMEOUT_SECONDS):
                    rang = await self._async_ring_on(
                        alarm, entity_id, satellite, volume, used, wanted
                    )
            except TimeoutError:
                _LOGGER.error(
                    "Alarm %s: %s did not answer — falling back to the next output",
                    alarm.id,
                    entity_id,
                )
            except HomeAssistantError as err:
                # A player that refuses the tone would otherwise refuse it
                # on every one of the fifteen rings, and the alarm would
                # fail silently all the way through.
                _LOGGER.error(
                    "Alarm %s: %s — falling back to the next output", alarm.id, err
                )
            if rang:
                used.failed.discard(entity_id)
                await self._async_repeat(alarm, entity_id, ring, wanted)
            else:
                used.failed.add(entity_id)
                used.players.discard(entity_id)
                await self.coordinator.volume.async_release_hold(entity_id)

        if not wanted():
            # Ended while a player was still loading or a volume was still
            # being set: the first stop came too early for those.
            await self._async_stop_outputs(used)
            return True
        return rang or await self._async_speak_anywhere(alarm, outputs)

    async def _async_ring_on(
        self,
        alarm: Alarm,
        entity_id: str,
        satellite: str | None,
        volume: float,
        used: _Outputs,
        wanted: Callable[[], bool],
    ) -> bool:
        """Ring on one output, whichever kind it is."""
        if entity_id.startswith("assist_satellite."):
            await self._async_ring_satellite(alarm, entity_id, volume, used, wanted)
            return True
        return await self._async_ring_player(
            alarm, entity_id, satellite, volume, used, wanted
        )

    async def _async_repeat(
        self, alarm: Alarm, entity_id: str, ring: int, wanted: Callable[[], bool]
    ) -> None:
        """Sound the tone again within the same ring, more often as it drags on.

        Six seconds of tone and then forty of silence is a pattern one can
        sleep to. Only outputs that say when the tone is over can do this —
        on any other the repetition would cut the tone short.
        """
        if (
            alarm.sound_mode != SOUND_MODE_BUILTIN
            or alarm.voice_snooze
            or (tone := self._tone_url(alarm)) is None
        ):
            return
        counts: tuple[int, ...] = alarm.profile["tones"]
        repeats = counts[min(max(ring - 1, 0), len(counts) - 1)] - 1
        try:
            for _ in range(repeats):
                if entity_id.startswith("assist_satellite."):
                    if not wanted():
                        return
                    await self._async_announce(
                        entity_id, {"media_id": tone, "preannounce": False}
                    )
                    continue
                if not await self._async_let_finish(entity_id, wanted):
                    return
                await self._async_play_sound(alarm, entity_id)
        except HomeAssistantError as err:
            _LOGGER.debug("Alarm %s: tone not repeated: %s", alarm.id, err)

    async def _async_speak_anywhere(self, alarm: Alarm, outputs: list[str]) -> bool:
        """Last resort: a player that refuses the tone may still take speech."""
        if not self.coordinator.config.get(CONF_PRIMARY_TTS):
            return False
        for player in outputs:
            if not player.startswith("media_player.") or not self.is_reachable(player):
                continue
            state = self.coordinator.hass.states.get(player)
            if state is None or state.state == STATE_UNKNOWN:
                continue
            try:
                await self._async_speak(player, None, alarm.message)
            except HomeAssistantError as err:
                _LOGGER.error("Alarm %s: %s cannot speak: %s", alarm.id, player, err)
                continue
            return True
        return False

    async def _async_ring_player(
        self,
        alarm: Alarm,
        player: str,
        satellite: str | None,
        volume: float,
        used: _Outputs,
        wanted: Callable[[], bool],
    ) -> bool:
        """Ring on a media player. False if it never started playing."""
        # Held for the whole alarm, not per ring: restoring in between makes
        # a song fade back mid-track and a tone start at the wrong level.
        used.players.add(player)
        await self.coordinator.volume.async_hold(player, volume)
        speaks = self._speaks(alarm, satellite)
        if speaks:
            await self._async_turn_up(satellite, volume, used)
        if not wanted():
            return True

        # An alarm that only speaks, with nothing to speak with, still has
        # to wake somebody: it falls through to the tone.
        if alarm.sound_mode == SOUND_MODE_ANNOUNCE_ONLY and await self._async_speak(
            player, satellite, alarm.message
        ):
            return True

        song = alarm.sound_mode in CONTINUOUS_SOUND_MODES
        if song and player in used.started and self.is_playing(player):
            # A song is started once and then left alone: play_media every
            # 45 seconds would restart it or skip to the next one.
            _LOGGER.debug("Alarm %s: song still running, only louder", alarm.id)
            return True
        if song and speaks and satellite is None:
            # Speech and song share the speaker, and whatever comes second
            # replaces the first — so the short one goes first.
            await self._async_speak(player, None, alarm.message)
            await self._async_let_finish(player, wanted)
            speaks = False
            if not wanted():
                return True

        before = self.coordinator.hass.states.get(player)
        await self._async_play_best(alarm, player)
        if not wanted():
            return True
        if not await self._async_confirm(
            player, before.state if before else None, wanted
        ):
            _LOGGER.error(
                "Alarm %s: %s accepted the sound but never played it — "
                "trying the next output",
                alarm.id,
                player,
            )
            return False
        used.started.add(player)

        if speaks:
            if not song:
                await self._async_let_finish(player, wanted)
            if wanted():
                try:
                    await self._async_speak(player, satellite, alarm.message)
                except HomeAssistantError as err:
                    # The tone was heard; a missing sentence is no reason to
                    # ring again on another speaker.
                    _LOGGER.warning("Alarm %s could not speak: %s", alarm.id, err)
        return True

    async def _async_ring_satellite(
        self,
        alarm: Alarm,
        satellite: str,
        volume: float,
        used: _Outputs,
        wanted: Callable[[], bool] = _always,
    ) -> None:
        """Ring on an Assist satellite: the tone, then the message.

        A satellite cannot be handed a song — an announcement cannot be
        stopped once it runs — so every sound mode ends up as a tone here.
        """
        await self._async_turn_up(satellite, volume, used)
        if not wanted():
            return
        tone = (
            None
            if alarm.sound_mode == SOUND_MODE_ANNOUNCE_ONLY
            else self._tone_url(alarm)
        )
        data: dict[str, Any]
        if tone and not self._speaks(alarm, satellite):
            data = {"media_id": tone, "preannounce": False}
        elif tone:
            data = {"message": alarm.message, "preannounce_media_id": tone}
        else:
            data = {"message": alarm.message}
        await self._async_announce(satellite, data)

    def _tone_url(self, alarm: Alarm) -> str | None:
        """The built-in tone of this alarm, or the default for other modes."""
        chosen = alarm.sound if alarm.sound_mode == SOUND_MODE_BUILTIN else None
        return self.builtin_sound_url(chosen or DEFAULT_BUILTIN_SOUND)

    def _speaks(self, alarm: Alarm, satellite: str | None) -> bool:
        """Whether this ring says the message itself.

        With a voice snooze the question that follows opens with it, and
        hearing the same sentence twice in a row helps nobody.
        """
        if not satellite and not self.coordinator.config.get(CONF_PRIMARY_TTS):
            return False
        if alarm.sound_mode == SOUND_MODE_ANNOUNCE_ONLY:
            return True
        return alarm.announce and not (alarm.voice_snooze and satellite)

    async def _async_turn_up(
        self, satellite: str | None, volume: float, used: _Outputs
    ) -> None:
        """Bring a satellite to the ring's volume, through its media player."""
        companion = self.companion_player(satellite) if satellite else None
        if companion:
            used.companions.add(companion)
            await self.coordinator.volume.async_hold(companion, volume)

    def companion_player(self, satellite: str) -> str | None:
        """The media player of the same device, which sets its volume."""
        registry = er.async_get(self.coordinator.hass)
        entry = registry.async_get(satellite)
        if entry is None or entry.device_id is None:
            return None
        for other in er.async_entries_for_device(registry, entry.device_id):
            # Music Assistant attaches a second player to the same device;
            # the satellite's own one shares its config entry.
            if (
                other.domain == "media_player"
                and other.config_entry_id == entry.config_entry_id
            ):
                return other.entity_id
        return None

    def is_reachable(self, entity_id: str) -> bool:
        """False for an output that cannot possibly make a sound."""
        state = self.coordinator.hass.states.get(entity_id)
        return state is not None and state.state != STATE_UNAVAILABLE

    def is_playing(self, player: str | None) -> bool:
        """True while the player is still busy with what we started."""
        if not player:
            return False
        state = self.coordinator.hass.states.get(player)
        return state is not None and state.state in PLAYING_STATES

    async def _async_confirm(
        self, player: str, before: str | None, wanted: Callable[[], bool] = _always
    ) -> bool:
        """Did the player really start?

        Only asked of a player whose state was unknown beforehand. Everyone
        else gets the benefit of the doubt: plenty of players are polled and
        report a short tone late or never. But one that does not even know
        its own state, and still does not after being told to play, is not
        connected to anything.
        """
        if before != STATE_UNKNOWN:
            return True
        return await self._async_poll(
            lambda: self.is_playing(player) or not wanted(),
            PLAYBACK_CONFIRM_SECONDS,
        )

    async def _async_let_finish(
        self, player: str, wanted: Callable[[], bool]
    ) -> bool:
        """Wait for a tone to end. True if it was seen to, and is not over."""
        return (
            await self._async_poll(
                lambda: self.is_playing(player) or not wanted(),
                TONE_START_SECONDS,
            )
            and await self._async_poll(
                lambda: not self.is_playing(player) or not wanted(),
                TONE_FINISH_SECONDS,
            )
            and wanted()
        )

    @staticmethod
    async def _async_poll(check: Callable[[], bool], timeout: float) -> bool:
        """Wait for a condition; False if it did not come true in time."""
        waited = 0.0
        while not check():
            if waited >= timeout:
                return False
            await asyncio.sleep(PLAYBACK_POLL_SECONDS)
            waited += PLAYBACK_POLL_SECONDS
        return True

    async def async_stop(self, alarm: Alarm) -> None:
        """Silence everything the alarm has started, and undo the volume."""
        used = self._used.get(alarm.id)
        if used is None:
            # Nothing on record: a restart in between. Best guess then.
            player, _satellite = await self.async_targets(alarm)
            used = _Outputs(players={player} if player else set())
        await self._async_stop_outputs(used)

    async def _async_stop_outputs(self, used: _Outputs) -> None:
        for player in list(used.players):
            state = self.coordinator.hass.states.get(player)
            # A player with an unknown state may well be playing.
            if state is not None and (
                self.is_playing(player) or state.state == STATE_UNKNOWN
            ):
                features = int(state.attributes.get("supported_features") or 0)
                # Some players can only pause, and that is quiet, too.
                only_pause = (
                    features & MediaPlayerEntityFeature.PAUSE
                    and not features & MediaPlayerEntityFeature.STOP
                )
                await self._async_try(
                    "media_player",
                    "media_pause" if only_pause else "media_stop",
                    {"entity_id": player},
                )
            await self.coordinator.volume.async_release_hold(player)
        for companion in list(used.companions):
            await self.coordinator.volume.async_release_hold(companion)
        used.started.clear()

    def forget(self, alarm: Alarm) -> None:
        """The alarm is over; what it used is no longer its business."""
        self._used.pop(alarm.id, None)

    async def _async_play_best(self, alarm: Alarm, player: str) -> None:
        """Play the chosen sound, or the built-in tone if that fails.

        A deleted MP3 or a Music Assistant that is still starting is no
        reason to give up on a speaker that works.
        """
        try:
            await self._async_play_sound(alarm, player)
        except HomeAssistantError as err:
            if alarm.sound_mode == SOUND_MODE_BUILTIN:
                raise
            _LOGGER.error("Alarm %s: %s — using the built-in tone", alarm.id, err)
            await self._async_play_sound(
                replace(
                    alarm, sound_mode=SOUND_MODE_BUILTIN, sound=DEFAULT_BUILTIN_SOUND
                ),
                player,
            )

    async def _async_play_sound(self, alarm: Alarm, player: str) -> None:
        """Play the configured wake-up sound on the speaker."""
        if alarm.sound_mode == SOUND_MODE_MUSIC_ASSISTANT:
            await self._async_play_music_assistant(alarm, player)
            return

        if alarm.sound_mode == SOUND_MODE_MEDIA and alarm.sound:
            media_id: str | None = await self._async_resolve_media(
                alarm.sound, player
            )
        else:
            media_id = self.builtin_sound_url(alarm.sound or DEFAULT_BUILTIN_SOUND)
        if media_id is None:
            raise HomeAssistantError(f"No playable alarm sound for {player}")

        try:
            await self.coordinator.hass.services.async_call(
                "media_player",
                "play_media",
                {
                    "entity_id": player,
                    "media_content_id": media_id,
                    "media_content_type": "music",
                },
                blocking=True,
            )
        except HomeAssistantError as err:
            # The bare player error ("failed to init decoder") says nothing
            # about which speaker refused it, which is the whole question.
            raise HomeAssistantError(
                f"{player} could not play the alarm sound ({media_id}): {err}"
            ) from err

    async def _async_resolve_media(
        self, media_id: str, player: str
    ) -> str | None:
        """Turn an uploaded file's media-source id into a playable URL.

        Files dropped onto the card land in the local media source, whose
        ids only some players understand. Resolving here means every player
        gets a plain URL.
        """
        if not media_source.is_media_source_id(media_id):
            return media_id
        hass = self.coordinator.hass
        try:
            resolved = await media_source.async_resolve_media(
                hass, media_id, player
            )
        except (media_source.Unresolvable, HomeAssistantError) as err:
            _LOGGER.error("Alarm sound %s cannot be resolved: %s", media_id, err)
            return None
        return async_process_play_media_url(hass, resolved.url)

    # -- Music Assistant ---------------------------------------------------

    def _music_assistant_entry(self) -> str | None:
        """The Music Assistant config entry, which its services require."""
        entries = self.coordinator.hass.config_entries.async_entries(
            "music_assistant"
        )
        loaded = [
            entry for entry in entries if entry.state is ConfigEntryState.LOADED
        ]
        return (loaded or entries)[0].entry_id if entries else None

    async def _async_play_music_assistant(self, alarm: Alarm, player: str) -> None:
        """Hand the wake-up media over to Music Assistant."""
        if not alarm.sound:
            raise HomeAssistantError("Music Assistant alarm without a media id")
        if "music_assistant" not in self.coordinator.hass.config.components:
            raise HomeAssistantError(
                "Music Assistant is not set up, cannot play the alarm media"
            )
        data: dict[str, Any] = {
            "entity_id": player,
            "media_id": alarm.sound,
            # Never append to whatever was queued last night.
            "enqueue": "replace",
        }
        if alarm.sound_media_type:
            data["media_type"] = alarm.sound_media_type
        await self.coordinator.hass.services.async_call(
            "music_assistant", "play_media", data, blocking=True
        )

    async def async_search_media(
        self, query: str, media_type: str | None = None, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Search Music Assistant so the card can offer real choices.

        Typing a name into a text field and hoping is the worst part of
        configuring music as an alarm; this is what replaces it.
        """
        hass = self.coordinator.hass
        if "music_assistant" not in hass.config.components:
            raise HomeAssistantError("Music Assistant is not set up")
        entry_id = self._music_assistant_entry()
        if entry_id is None:
            raise HomeAssistantError("No Music Assistant configuration found")

        count = min(max(int(limit or DEFAULT_SEARCH_LIMIT), 1), MAX_SEARCH_LIMIT)
        data: dict[str, Any] = {
            "config_entry_id": entry_id,
            "name": query,
            "limit": count,
        }
        if media_type:
            data["media_type"] = [media_type]

        response = await hass.services.async_call(
            "music_assistant",
            "search",
            data,
            blocking=True,
            return_response=True,
        )
        return self._flatten_search(response or {}, count)

    @staticmethod
    def _flatten_search(response: dict, limit: int) -> list[dict[str, Any]]:
        """Reduce the per-type result buckets to one flat, pickable list."""
        buckets = (
            ("playlists", "playlist"),
            ("radio", "radio"),
            ("albums", "album"),
            ("tracks", "track"),
            ("artists", "artist"),
        )
        results: list[dict[str, Any]] = []
        for key, media_type in buckets:
            for item in response.get(key) or []:
                if not isinstance(item, dict) or not item.get("uri"):
                    continue
                artists = item.get("artists") or []
                by = ", ".join(
                    artist.get("name", "")
                    for artist in artists
                    if isinstance(artist, dict)
                )
                results.append(
                    {
                        "uri": item["uri"],
                        "name": item.get("name") or item["uri"],
                        "media_type": item.get("media_type") or media_type,
                        "artist": by or None,
                    }
                )
        return results[:limit]

    # -- Voice snooze ------------------------------------------------------

    async def async_ask_snooze(self, alarm: Alarm) -> str | None:
        """Ask the satellite whether to snooze, and return the answer.

        `voice_snooze` used to only route the alarm to a satellite, which
        announced the message and then listened for nothing at all. The
        answer has to be asked for.
        """
        _player, satellite = await self.async_targets(alarm)
        if not satellite:
            _LOGGER.warning(
                "Alarm %s wants a voice snooze but has no satellite", alarm.id
            )
            return None
        hass = self.coordinator.hass
        if not hass.services.has_service("assist_satellite", "ask_question"):
            _LOGGER.warning(
                "Voice snooze needs assist_satellite.ask_question, which this "
                "Home Assistant does not have"
            )
            return None

        question = VOICE_SNOOZE_QUESTION
        if alarm.sound_mode != SOUND_MODE_ANNOUNCE_ONLY:
            question = alarm.message.rstrip(". ") + ". " + question
        try:
            answer = await hass.services.async_call(
                "assist_satellite",
                "ask_question",
                {
                    "entity_id": satellite,
                    "question": question,
                    "answers": [
                        {
                            "id": VOICE_ANSWER_SNOOZE,
                            "sentences": list(VOICE_SNOOZE_SENTENCES),
                        },
                        {
                            "id": VOICE_ANSWER_DISMISS,
                            "sentences": list(VOICE_DISMISS_SENTENCES),
                        },
                    ],
                },
                blocking=True,
                return_response=True,
            )
        except HomeAssistantError as err:
            _LOGGER.warning("Alarm %s could not ask %s: %s", alarm.id, satellite, err)
            return None
        decision = (answer or {}).get("id")
        _LOGGER.debug("Alarm %s voice answer: %s", alarm.id, decision)
        if decision in (VOICE_ANSWER_SNOOZE, VOICE_ANSWER_DISMISS):
            return decision
        return None

    def builtin_sound_url(self, name: str) -> str | None:
        """Absolute URL of a built-in tone, as media players need one."""
        path = f"{CARD_STATIC_URL}/{SOUND_URL_PATH}/{name}.wav"
        try:
            return f"{get_url(self.coordinator.hass)}{path}"
        except NoURLAvailableError:
            _LOGGER.debug("No reachable Home Assistant URL for %s", path)
            return None

    async def _async_speak(
        self, player: str | None, satellite: str | None, message: str
    ) -> bool:
        """Speak the wake message. False if there is no voice to speak with."""
        if satellite and self.is_reachable(satellite):
            await self._async_announce(satellite, {"message": message})
            return True
        tts_entity = self.coordinator.config.get(CONF_PRIMARY_TTS)
        if not player or not tts_entity:
            return False
        await self.coordinator.hass.services.async_call(
            "tts",
            "speak",
            {
                "entity_id": tts_entity,
                "media_player_entity_id": player,
                "message": message,
            },
            blocking=True,
        )
        return True

    async def _async_announce(self, satellite: str, data: dict[str, Any]) -> None:
        await self.coordinator.hass.services.async_call(
            "assist_satellite",
            "announce",
            {"entity_id": satellite, **data},
            blocking=True,
        )

    # -- Testing -----------------------------------------------------------

    async def async_test(
        self,
        alarm: Alarm | None,
        scope: str = TEST_SCOPE_SOUND,
        volume: float | None = None,
        seconds: int | None = None,
        target: str | None = None,
    ) -> dict[str, Any]:
        """Run the alarm's effects once, right now, and undo them again.

        Waiting until 06:30 to find out that the speaker is muted or that
        the wrong blind opens is a bad way to learn it. Lights and blinds
        are snapshotted first and put back afterwards.
        """
        probe = alarm or Alarm(time="00:00")
        if target:
            probe = replace(probe, target=target)
        result: dict[str, Any] = {"scope": scope, "sound": False, "target": None}
        duration = max(1, int(seconds or DEFAULT_TEST_SECONDS))

        if scope in (TEST_SCOPE_SOUND, TEST_SCOPE_ALL):
            player, satellite = await self.async_targets(probe)
            result["target"] = self.coordinator.describe_alarm_target(probe)
            # The entity ids, not just the label: "it played on the Apple TV"
            # is the answer you actually need when a test sounds wrong.
            result["media_player"] = player
            result["satellite"] = satellite
            try:
                result["sound"] = await self._async_test_sound(probe, volume)
            except HomeAssistantError as err:
                # A test that raises is a red toast the user has to squint
                # at. A test that reports can say what to do instead.
                result["sound"] = False
                result["error"] = str(err)
                result["hint"] = (
                    "Dieser Fernseher kann die Datei nicht abspielen — "
                    "Fernseher sind als Weckerziel selten geeignet. Wähle "
                    "unter „Wo klingelt er“ einen Lautsprecher."
                    if is_display(self.coordinator.hass, player)
                    else "Wähle unter „Wo klingelt er“ ein anderes Ziel, "
                    "oder einen anderen Weckton."
                )

        wants_light = scope in (TEST_SCOPE_LIGHT, TEST_SCOPE_ALL)
        wants_cover = scope in (TEST_SCOPE_COVER, TEST_SCOPE_ALL)
        if wants_light or wants_cover:
            room = await self.coordinator.async_get_alarm_room(probe)
            entities = list(room.flash_entities) if wants_light and room else []
            if wants_cover:
                entities += self.coordinator.config.get(
                    CONF_ALARM_COVER_ENTITIES
                ) or []
            result["entities"] = entities
            if not entities:
                _LOGGER.warning("Nothing configured to test for scope %s", scope)
            else:
                await self._async_snapshot(entities)
                if wants_light:
                    await self.async_lights(room)
                if wants_cover:
                    await self.async_covers()
                self._schedule_restore(duration)
                result["restore_in"] = duration
        return result

    async def _async_test_sound(
        self, alarm: Alarm, volume: float | None
    ) -> bool:
        """Play one ring at the starting volume, or an explicit one.

        Deliberately without the fallbacks of a real ring: a test that
        quietly moves on to the next speaker hides what it should reveal.
        """
        player, satellite = await self.async_targets(alarm)
        level = (
            round(min(max(float(volume), 0.0), 1.0), 3)
            if volume is not None
            else self.volume_for_ring(alarm, 1)
        )
        if player is None:
            if satellite is None:
                return False
            used = _Outputs()
            await self._async_ring_satellite(alarm, satellite, level, used)
            for companion in used.companions:
                await self.coordinator.volume.async_release_hold(companion)
            return True
        async with self.coordinator.volume.announce_at(player, level):
            if alarm.sound_mode == SOUND_MODE_ANNOUNCE_ONLY:
                return await self._async_speak(player, satellite, alarm.message)
            before = self.coordinator.hass.states.get(player)
            await self._async_play_sound(alarm, player)
            if not await self._async_confirm(
                player, before.state if before else None
            ):
                raise HomeAssistantError(
                    f"{player} hat den Ton angenommen, aber nie abgespielt — "
                    "der Lautsprecher meldet keinen Zustand"
                )
        return True

    async def _async_snapshot(self, entities: list[str]) -> None:
        """Remember the current state so the test can be undone."""
        await self._async_try(
            "scene",
            "create",
            {
                "scene_id": TEST_SNAPSHOT_SCENE.split(".", 1)[1],
                "snapshot_entities": entities,
            },
        )

    def _schedule_restore(self, seconds: int) -> None:
        """Put the snapshot back once the user has seen the effect."""

        async def _restore(_now: datetime) -> None:
            await self._async_try(
                "scene", "turn_on", {"entity_id": TEST_SNAPSHOT_SCENE}
            )

        async_call_later(self.coordinator.hass, seconds, _restore)

    # -- Pre-alarm phase ---------------------------------------------------

    @property
    def light_peak(self) -> int:
        """Brightness the sunrise ends at, in percent."""
        return int(
            self.coordinator.config.get(
                CONF_ALARM_LIGHT_BRIGHTNESS, DEFAULT_ALARM_LIGHT_BRIGHTNESS
            )
        )

    async def async_lights(self, room: Room | None) -> None:
        """Show the light the sunrise ends with — used by the test run."""
        if room is None:
            return
        for entity_id in room.flash_entities:
            domain = "scene" if entity_id.startswith("scene.") else "light"
            data: dict[str, Any] = {"entity_id": entity_id, "transition": 3}
            if domain == "light":
                data["brightness_pct"] = self.light_peak
            await self._async_try(domain, "turn_on", data)

    async def async_start_sunrise(
        self, alarm: Alarm, start: datetime, end: datetime
    ) -> bool:
        """Let the light climb until the alarm rings."""
        self.stop_sunrise(alarm.id)
        room = await self.coordinator.async_get_alarm_room(alarm)
        if room is None or not room.flash_entities:
            return False
        sunrise = Sunrise(
            self.coordinator.hass, room.flash_entities, start, end, self.light_peak
        )
        self._sunrises[alarm.id] = sunrise
        await sunrise.async_start()
        return True

    def has_sunrise(self, alarm_id: str) -> bool:
        """True while a sunrise for this alarm is on record."""
        return alarm_id in self._sunrises

    async def async_finish_sunrise(self, alarm_id: str) -> None:
        """The alarm rings: full brightness, whatever is left of the climb."""
        if sunrise := self._sunrises.pop(alarm_id, None):
            await sunrise.async_finish()

    def stop_sunrise(self, alarm_id: str) -> None:
        """The alarm was cancelled or changed: stop climbing."""
        if sunrise := self._sunrises.pop(alarm_id, None):
            sunrise.stop()

    async def async_covers(self) -> None:
        """Open the configured blinds to the configured position."""
        config = self.coordinator.config
        covers: list[str] = config.get(CONF_ALARM_COVER_ENTITIES) or []
        if not covers:
            return
        position = int(
            config.get(CONF_ALARM_COVER_POSITION, DEFAULT_ALARM_COVER_POSITION)
        )
        for entity_id in covers:
            await self._async_try(
                "cover",
                "set_cover_position",
                {"entity_id": entity_id, "position": position},
            )

    def _routine_for(self, alarm: Alarm) -> str | None:
        return alarm.routine or self.coordinator.config.get(CONF_ALARM_ROUTINE)

    def routine_ran_within(self, alarm: Alarm, span: timedelta) -> bool:
        """Whether this alarm's routine has only just been run."""
        ran = self._routines.get(self._routine_for(alarm) or "")
        return ran is not None and dt_util.utcnow() - ran <= span

    async def async_routine(self, alarm: Alarm) -> None:
        """Run the good-morning routine once the user is really up."""
        entity_id = self._routine_for(alarm)
        if not entity_id:
            return
        self._routines[entity_id] = dt_util.utcnow()
        _LOGGER.debug("Running good morning routine %s", entity_id)
        await self._async_try(
            "homeassistant", "turn_on", {"entity_id": entity_id}
        )

    async def _async_try(
        self, domain: str, service: str, data: dict[str, Any]
    ) -> None:
        """Call a service without letting one broken entity stop the alarm."""
        try:
            await self.coordinator.hass.services.async_call(
                domain, service, data, blocking=False
            )
        except HomeAssistantError as err:
            _LOGGER.warning("%s.%s failed for %s: %s", domain, service, data, err)
