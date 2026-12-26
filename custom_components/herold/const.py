"""Constants for the Herold integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "herold"

STORAGE_VERSION: Final = 1

# Priority model (see HEROLD_PLAN.md section 3)
PRIORITY_INTERNAL: Final = 0
PRIORITY_TODO: Final = 1
PRIORITY_NORMAL: Final = 2
PRIORITY_IMPORTANT: Final = 3
PRIORITY_ALARM: Final = 4

# Query modes
QUERY_MODE_YESNO: Final = "yesno"
QUERY_MODE_OPEN: Final = "open"
QUERY_MODE_CHOICE: Final = "choice"
QUERY_MODES: Final = (QUERY_MODE_YESNO, QUERY_MODE_OPEN, QUERY_MODE_CHOICE)

# Query status values
QUERY_STATUS_PENDING: Final = "pending"
QUERY_STATUS_ANSWERED: Final = "answered"
QUERY_STATUS_EXPIRED: Final = "expired"
QUERY_STATUS_CANCELLED: Final = "cancelled"

# Canonical yes/no answers (German — user facing, also used by LLM tools)
ANSWER_YES: Final = "Ja"
ANSWER_NO: Final = "Nein"

# Todo item status values (mirror homeassistant.components.todo)
TODO_STATUS_OPEN: Final = "needs_action"
TODO_STATUS_DONE: Final = "completed"

# Configuration keys
CONF_INTEGRATION_NAME: Final = "integration_name"
CONF_RECIPIENT: Final = "recipient"
CONF_ROOMS: Final = "rooms"
CONF_ROOM_NAME: Final = "name"
CONF_OCCUPANCY_ENTITIES: Final = "occupancy_entities"
CONF_SAT_ENTITY: Final = "sat_entity"
CONF_MEDIA_PLAYER_ENTITY: Final = "media_player_entity"
CONF_FLASH_ENTITIES: Final = "flash_entities"
CONF_PRIORITY_WEIGHT: Final = "priority_weight"
CONF_VOLUME_QUIET: Final = "volume_quiet"
CONF_VOLUME_NORMAL: Final = "volume_normal"
CONF_VOLUME_LOUD: Final = "volume_loud"
CONF_QUIET_HOURS_START: Final = "quiet_hours_start"
CONF_QUIET_HOURS_END: Final = "quiet_hours_end"
CONF_PRIMARY_TTS: Final = "primary_tts_entity"
CONF_FALLBACK_TTS: Final = "fallback_tts_entity"
CONF_INTERNET_SENSOR: Final = "internet_sensor"
CONF_MOBILE_APP_DEVICES: Final = "mobile_app_devices"
CONF_TELEGRAM_CHAT_ID: Final = "telegram_chat_id"
CONF_PENDING_QUESTION_ENTITY: Final = "pending_question_entity"
CONF_EXTERNAL_DND_ENTITY: Final = "external_dnd_entity"
CONF_CREATE_INTERNAL_SWITCH: Final = "create_internal_switch"
CONF_ENABLE_OFFLINE_FALLBACK: Final = "enable_offline_fallback"
CONF_ENABLE_OFFLINE_QUEUE: Final = "enable_offline_queue"
CONF_P0_AGENT_ID: Final = "p0_agent_id"
CONF_P0_FALLBACK_AGENT_ID: Final = "p0_fallback_agent_id"
CONF_ENABLE_P0_VERIFICATION: Final = "enable_p0_verification"
CONF_ENABLE_TOOL_CONFIRMATIONS: Final = "enable_tool_confirmations"
CONF_TEMPLATES: Final = "templates"

# Legacy config key (config entry version 1, migrated to flash_entities)
LEGACY_CONF_LIGHT_ENTITY: Final = "light_entity"

# Defaults
DEFAULT_INTEGRATION_NAME: Final = "Herold"
DEFAULT_PRIORITY: Final = PRIORITY_NORMAL
DEFAULT_PRIORITY_WEIGHT: Final = 0
DEFAULT_CREATE_INTERNAL_SWITCH: Final = True
DEFAULT_ENABLE_OFFLINE_FALLBACK: Final = False
DEFAULT_ENABLE_OFFLINE_QUEUE: Final = True
DEFAULT_ENABLE_P0_VERIFICATION: Final = True
DEFAULT_ENABLE_TOOL_CONFIRMATIONS: Final = True
DEFAULT_QUERY_TIMEOUT_MINUTES: Final = 60
DEFAULT_VOICE_TIMEOUT_SECONDS: Final = 90

# Rate limiting (per HEROLD_PLAN.md section 13)
RATE_LIMIT_P3_COOLDOWN_SECONDS: Final = 60
RATE_LIMIT_P2_MAX_PER_WINDOW: Final = 3
RATE_LIMIT_P2_WINDOW_SECONDS: Final = 300

# Room router: how long a last-known room stays a valid voice target
LAST_KNOWN_ROOM_TTL_MINUTES: Final = 15

# Scheduler: missed deliveries within this window still fire after a reboot
SCHEDULE_GRACE_MINUTES: Final = 5

# Watches (state-triggered reminders) expire after this many hours by
# default so forgotten one-shots do not fire months later.
DEFAULT_WATCH_TTL_HOURS: Final = 72
MAX_WATCH_TTL_HOURS: Final = 8760

# P0 anti-runaway: max internal triggers per rolling hour
P0_RATE_LIMIT_PER_HOUR: Final = 20

# History ring buffer (feeds sensor.herold_history and the dashboard card)
HISTORY_MAX_ENTRIES: Final = 50

# Dashboard card (served from custom_components/herold/frontend/)
CARD_STATIC_URL: Final = "/herold_static"
CARD_FILENAMES: Final = ("herold-card.js", "herold-alarm-card.js")

# Prefix marking conversation.process calls as internal self-callbacks.
# The LLM prompt template should explain: execute silently, do not reply
# to the user.
HEROLD_INTERNAL_PREFIX: Final = "[HEROLD_INTERNAL]"

# Outcome of a P0 internal execution (state of the last-internal sensor)
INTERNAL_RESULT_OK: Final = "ok"
INTERNAL_RESULT_CORRECTED: Final = "corrected"
INTERNAL_RESULT_FAILED: Final = "failed"
INTERNAL_RESULT_UNVERIFIED: Final = "unverified"

# Self-check tokens the agent is asked to answer with. Verification runs
# exactly once per instruction — a correction never triggers another check.
# English like every other prompt Herold sends to the LLM; nothing here is
# ever spoken to the user.
VERIFY_TOKEN_OK: Final = "OK"
VERIFY_TOKEN_CORRECTED: Final = "CORRECTED"
VERIFY_TOKEN_FAILED: Final = "FAILED"

# Channel names
CHANNEL_VOICE: Final = "voice"
CHANNEL_PUSH: Final = "push"
CHANNEL_TELEGRAM: Final = "telegram"
CHANNEL_INTERNAL: Final = "internal"
CHANNEL_TODO: Final = "todo"

# Fired events
EVENT_DELIVERED: Final = "herold_delivered"
EVENT_ANSWERED: Final = "herold_answered"
EVENT_ESCALATED: Final = "herold_escalated"
EVENT_EXPIRED: Final = "herold_expired"
EVENT_SCHEDULED: Final = "herold_scheduled"
EVENT_WATCH_ARMED: Final = "herold_watch_armed"
EVENT_WATCH_TRIGGERED: Final = "herold_watch_triggered"
EVENT_INTERNAL_TRIGGERED: Final = "herold_internal_triggered"
EVENT_INTERNAL_VERIFIED: Final = "herold_internal_verified"

# Legacy compatibility with the original omnichannel script
LEGACY_DEFAULT_CALLBACK: Final = "AI_CONFIRM"

# Telegram callback data prefix for choice-mode buttons (Herold-internal;
# yesno buttons keep the legacy /AI_YES style for backward compat)
TELEGRAM_CHOICE_PREFIX: Final = "/HRLD"

# Services
SERVICE_SEND: Final = "send"
SERVICE_QUERY: Final = "query"
SERVICE_ACKNOWLEDGE: Final = "acknowledge"
SERVICE_CANCEL: Final = "cancel"
SERVICE_SCHEDULE: Final = "schedule"
SERVICE_REMIND_SELF: Final = "remind_self"
SERVICE_DND_ON: Final = "dnd_on"
SERVICE_DND_OFF: Final = "dnd_off"
SERVICE_WATCH: Final = "watch"

ATTR_MESSAGE: Final = "message"
ATTR_PRIORITY: Final = "priority"
ATTR_RECIPIENT: Final = "recipient"
ATTR_TARGET_PLAYER: Final = "target_player"
ATTR_TITLE: Final = "title"
ATTR_TAG: Final = "tag"
ATTR_TTL_MINUTES: Final = "ttl_minutes"
ATTR_CALLBACK_EVENT: Final = "callback_event"
ATTR_QUESTION: Final = "question"
ATTR_MODE: Final = "mode"
ATTR_CHOICES: Final = "choices"
ATTR_TIMEOUT_MINUTES: Final = "timeout_minutes"
ATTR_DEFAULT_ANSWER: Final = "default_answer"
ATTR_ID: Final = "id"
ATTR_ANSWER: Final = "answer"
ATTR_SOURCE: Final = "source"
ATTR_REASON: Final = "reason"
ATTR_SCHEDULED_FOR: Final = "scheduled_for"
ATTR_WHEN: Final = "when"
ATTR_INSTRUCTION: Final = "instruction"
ATTR_ENTITY_ID: Final = "entity_id"
ATTR_TO_STATE: Final = "to_state"
ATTR_FROM_STATE: Final = "from_state"
ATTR_ABOVE: Final = "above"
ATTR_BELOW: Final = "below"
ATTR_TTL_HOURS: Final = "ttl_hours"
ATTR_TASK_CONTEXT: Final = "task_context"
ATTR_TEMPLATE: Final = "template"
ATTR_TEMPLATE_VARS: Final = "template_vars"
ATTR_IGNORE_RATE_LIMIT: Final = "ignore_rate_limit"
ATTR_VOICE_TIMEOUT_SECONDS: Final = "voice_timeout_seconds"
ATTR_ESCALATION: Final = "escalation"
ATTR_UNTIL: Final = "until"
ATTR_UNTIL_HOME: Final = "until_home"

# Voice channel behavior (ported from the original script)
ALARM_VOICE_PREFIX: Final = "ACHTUNG! KRITISCHE MELDUNG!"
ALARM_ANNOUNCE_DELAY_SECONDS: Final = 3

# Volume levels (per room, all optional — unset means "leave as is")
VOLUME_QUIET: Final = "quiet"
VOLUME_NORMAL: Final = "normal"
VOLUME_LOUD: Final = "loud"
VOLUME_LEVELS: Final = (VOLUME_QUIET, VOLUME_NORMAL, VOLUME_LOUD)

ATTR_VOLUME: Final = "volume"

# How long to wait for a media player to finish speaking before the
# previous volume is restored (polled, not a fixed sleep).
VOLUME_RESTORE_TIMEOUT_SECONDS: Final = 60
VOLUME_RESTORE_POLL_SECONDS: Final = 0.5

# --- Alarm clock ---------------------------------------------------------
CONF_ALARM_SNOOZE_MINUTES: Final = "alarm_snooze_minutes"
CONF_ALARM_BED_SENSOR: Final = "alarm_bed_sensor"
CONF_ALARM_ROOM: Final = "alarm_room"
CONF_ALARM_SAT_ENTITY: Final = "alarm_sat_entity"
CONF_ALARM_MEDIA_PLAYER: Final = "alarm_media_player_entity"
CONF_ALARM_LIGHT_ENTITIES: Final = "alarm_light_entities"

DEFAULT_ALARM_SNOOZE_MINUTES: Final = 9
ALARM_RING_INTERVAL_SECONDS: Final = 45

# --- Alarm volume ---------------------------------------------------------
# Absolute bounds, independent of the room's "loud" level: a speaker left at
# 5 % the night before must not make the alarm inaudible. Ring 1 starts at
# the floor and climbs towards the ceiling as the alarm is ignored.
CONF_ALARM_VOLUME_MIN: Final = "alarm_volume_min"
CONF_ALARM_VOLUME_MAX: Final = "alarm_volume_max"
DEFAULT_ALARM_VOLUME_MIN: Final = 0.35
DEFAULT_ALARM_VOLUME_MAX: Final = 1.0

# --- Urgency profiles -----------------------------------------------------
# Drive how stubborn an alarm is: ring spacing, how often it retries, how
# many snoozes it grants and how fast the volume climbs.
URGENCY_GENTLE: Final = "gentle"
URGENCY_NORMAL: Final = "normal"
URGENCY_INSISTENT: Final = "insistent"
URGENCY_LEVELS: Final = (URGENCY_GENTLE, URGENCY_NORMAL, URGENCY_INSISTENT)

URGENCY_PROFILES: Final = {
    URGENCY_GENTLE: {
        "interval": 90,
        "max_rings": 3,
        "snoozes": 99,
        "ramp": (0.15, 0.3, 0.45),
        "tones": (1,),
        "snooze_shrink": False,
    },
    URGENCY_NORMAL: {
        "interval": 45,
        "max_rings": 6,
        "snoozes": 3,
        "ramp": (0.25, 0.45, 0.65, 0.8, 0.9, 1.0),
        "tones": (1, 2, 3),
        "snooze_shrink": False,
    },
    URGENCY_INSISTENT: {
        "interval": 25,
        "max_rings": 15,
        "snoozes": 1,
        "ramp": (0.5, 0.7, 0.85, 1.0),
        "tones": (2, 3),
        "snooze_shrink": True,
    },
}
# Shrinking snooze for insistent alarms: 1st full, then shorter and shorter.
SNOOZE_SHRINK_FACTORS: Final = (1.0, 0.55, 0.33)

# --- Wake-up sound --------------------------------------------------------
SOUND_MODE_BUILTIN: Final = "builtin"
SOUND_MODE_MEDIA: Final = "media"
SOUND_MODE_MUSIC_ASSISTANT: Final = "music_assistant"
SOUND_MODE_ANNOUNCE_ONLY: Final = "announce"
SOUND_MODES: Final = (
    SOUND_MODE_BUILTIN,
    SOUND_MODE_MEDIA,
    SOUND_MODE_MUSIC_ASSISTANT,
    SOUND_MODE_ANNOUNCE_ONLY,
)

# Generated by scripts/generate_sounds.py, served from the static path.
BUILTIN_SOUNDS: Final = ("chime", "beep", "siren", "sunrise")
DEFAULT_BUILTIN_SOUND: Final = "chime"
SOUND_URL_PATH: Final = "sounds"

# What a Music Assistant search may look for. Naming the type is what turns
# "Morning Playlist" from a guess into a lookup.
MEDIA_TYPES: Final = ("track", "album", "artist", "playlist", "radio")
DEFAULT_SEARCH_LIMIT: Final = 8
MAX_SEARCH_LIMIT: Final = 25

# --- Testing the alarm without waiting for it -----------------------------
TEST_SCOPE_SOUND: Final = "sound"
TEST_SCOPE_LIGHT: Final = "light"
TEST_SCOPE_COVER: Final = "cover"
TEST_SCOPE_ALL: Final = "all"
TEST_SCOPES: Final = (
    TEST_SCOPE_SOUND,
    TEST_SCOPE_LIGHT,
    TEST_SCOPE_COVER,
    TEST_SCOPE_ALL,
)
# How long a light or cover test stays in the tested state before the
# snapshot is put back. Long enough to see it, short enough not to matter.
DEFAULT_TEST_SECONDS: Final = 12
TEST_SNAPSHOT_SCENE: Final = "scene.herold_alarm_test_snapshot"

# --- Pre-alarm phase ------------------------------------------------------
# Lights may come up long before the sound; blinds much later, because an
# open blind at 06:10 is far more intrusive than a dim lamp.
CONF_ALARM_LIGHT_LEAD_MINUTES: Final = "alarm_light_lead_minutes"
CONF_ALARM_COVER_LEAD_MINUTES: Final = "alarm_cover_lead_minutes"
CONF_ALARM_COVER_ENTITIES: Final = "alarm_cover_entities"
CONF_ALARM_COVER_POSITION: Final = "alarm_cover_position"
CONF_ALARM_LIGHT_BRIGHTNESS: Final = "alarm_light_brightness"
DEFAULT_ALARM_LIGHT_LEAD_MINUTES: Final = 20
DEFAULT_ALARM_COVER_LEAD_MINUTES: Final = 5
DEFAULT_ALARM_COVER_POSITION: Final = 60
DEFAULT_ALARM_LIGHT_BRIGHTNESS: Final = 60
# Candle light to neutral white: warm enough at the start not to startle.
SUNRISE_KELVIN: Final = (2000, 4000)
SUNRISE_STEPS: Final = 20

# --- Smart wake window ----------------------------------------------------
# Movement in bed shortly before the alarm means light sleep — the best
# moment to be woken. 0 minutes = off.
CONF_ALARM_MOVEMENT_SENSOR: Final = "alarm_movement_sensor"
CONF_ALARM_SMART_MINUTES: Final = "alarm_smart_minutes"
DEFAULT_ALARM_SMART_MINUTES: Final = 0
# One twitch is not light sleep; this many movements within the span are.
SMART_MOVEMENTS: Final = 2
SMART_MOVEMENT_SPAN_SECONDS: Final = 180

# --- Controls while ringing -----------------------------------------------
CONF_ALARM_PUSH: Final = "alarm_push"
DEFAULT_ALARM_PUSH: Final = True
CONF_ALARM_SNOOZE_ENTITIES: Final = "alarm_snooze_entities"
CONF_ALARM_DISMISS_ENTITIES: Final = "alarm_dismiss_entities"
PUSH_ACTION_SNOOZE: Final = "HEROLD_ALARM_SNOOZE_"
PUSH_ACTION_DISMISS: Final = "HEROLD_ALARM_DISMISS_"
EVENT_NOTIFICATION_ACTION: Final = "mobile_app_notification_action"

# --- Getting up verification ---------------------------------------------
CONF_ALARM_VERIFY_DISMISS: Final = "alarm_verify_dismiss"
CONF_ALARM_VERIFY_SECONDS: Final = "alarm_verify_seconds"
DEFAULT_ALARM_VERIFY_DISMISS: Final = True
DEFAULT_ALARM_VERIFY_SECONDS: Final = 60
# How long the bed must stay empty before "they got up" is believed. The
# noise stops the moment the bed empties, so this costs no comfort — it only
# decides how long a roll to the bed's edge is given to turn out as one.
# Load cells report an empty bed for up to half a minute then.
CONF_ALARM_UP_SECONDS: Final = "alarm_up_seconds"
DEFAULT_ALARM_UP_SECONDS: Final = 45
# Motion or presence away from the bed: proof of having got up that needs no
# waiting period.
CONF_ALARM_UP_ENTITIES: Final = "alarm_up_entities"
# Lying down again this soon after getting up starts the alarm over. 0 = off.
CONF_ALARM_RELAPSE_MINUTES: Final = "alarm_relapse_minutes"
DEFAULT_ALARM_RELAPSE_MINUTES: Final = 0
# Sitting down to put on socks is not going back to sleep.
RELAPSE_SETTLE_SECONDS: Final = 90
# A bed sensor that drops off the network says nothing about the bed; its
# last real reading stands for this long.
BED_DROPOUT_SECONDS: Final = 120
# Left the bed this recently before the alarm = up already. Any longer and
# they may just as well be asleep on the couch, where the alarm must ring on.
UP_ALREADY_MINUTES: Final = 90
# The backup alarm of somebody who is up does not repeat the good-morning
# routine if it has run within this span.
ROUTINE_ONCE_HOURS: Final = 3
# A trip to the bathroom during a snooze is not getting up.
SNOOZE_UP_SECONDS: Final = 180

# Why an alarm is being held silent while it is verified.
VERIFY_IN_BED: Final = "in_bed"
VERIFY_LEFT_BED: Final = "left_bed"

# How an alarm ended; part of the dismissed event and the history.
DISMISS_MANUAL: Final = "manual"
DISMISS_GOT_UP: Final = "got_up"
DISMISS_ALREADY_UP: Final = "already_up"

# A ring missed by a restart is made up for within this window. Beyond it,
# ringing would only be confusing — it is reported as missed instead.
ALARM_CATCH_UP_MINUTES: Final = 15

# Sound modes that play something long. A tone is re-triggered on every
# ring; a song must not be, or it restarts every 45 seconds.
CONTINUOUS_SOUND_MODES: Final = ("media", "music_assistant")
# Player states that mean "still playing what we started".
PLAYING_STATES: Final = ("playing", "buffering")
# How long a player without a known state gets to prove that it plays.
PLAYBACK_CONFIRM_SECONDS: Final = 5.0
# Upper bound for letting a tone finish before the message is spoken.
TONE_FINISH_SECONDS: Final = 15.0
TONE_START_SECONDS: Final = 2.0
# A service call that has not returned by now is not going to.
OUTPUT_TIMEOUT_SECONDS: Final = 60
PLAYBACK_POLL_SECONDS: Final = 0.25

# Voice snooze answers, matched by assist_satellite.ask_question.
VOICE_ANSWER_SNOOZE: Final = "snooze"
VOICE_ANSWER_DISMISS: Final = "dismiss"
VOICE_SNOOZE_SENTENCES: Final = (
    "schlummern",
    "snooze",
    "noch fünf Minuten",
    "noch etwas schlafen",
    "später",
    "ja",
)
VOICE_DISMISS_SENTENCES: Final = (
    "aus",
    "stopp",
    "ich bin wach",
    "ich stehe auf",
    "aufstehen",
    "nein",
)
VOICE_SNOOZE_QUESTION: Final = "Soll ich schlummern?"

# --- Workday / sick day ---------------------------------------------------
CONF_ALARM_WORKDAY_SENSOR: Final = "alarm_workday_sensor"
CONF_ALARM_SICK_ENTITY: Final = "alarm_sick_entity"

# --- Good morning routine -------------------------------------------------
CONF_ALARM_ROUTINE: Final = "alarm_routine"

ALARM_STATUS_ARMED: Final = "armed"
ALARM_STATUS_VERIFYING: Final = "verifying"
ALARM_STATUS_RINGING: Final = "ringing"
ALARM_STATUS_SNOOZED: Final = "snoozed"
ALARM_STATUS_DONE: Final = "done"

WEEKDAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

SERVICE_ALARM_SET: Final = "alarm_set"
SERVICE_ALARM_CANCEL: Final = "alarm_cancel"
SERVICE_ALARM_SNOOZE: Final = "alarm_snooze"
SERVICE_ALARM_DISMISS: Final = "alarm_dismiss"
SERVICE_ALARM_UPDATE: Final = "alarm_update"
SERVICE_ALARM_SKIP_NEXT: Final = "alarm_skip_next"
SERVICE_ALARM_TEST: Final = "alarm_test"
SERVICE_ALARM_SEARCH_MEDIA: Final = "alarm_search_media"

EVENT_ALARM_SET: Final = "herold_alarm_set"
EVENT_ALARM_TRIGGERED: Final = "herold_alarm_triggered"
EVENT_ALARM_SNOOZED: Final = "herold_alarm_snoozed"
EVENT_ALARM_DISMISSED: Final = "herold_alarm_dismissed"
EVENT_ALARM_SKIPPED: Final = "herold_alarm_skipped"
EVENT_ALARM_MISSED: Final = "herold_alarm_missed"
EVENT_ALARM_PRE: Final = "herold_alarm_pre"

ATTR_TIME: Final = "time"
ATTR_DAYS: Final = "days"
ATTR_LABEL: Final = "label"
ATTR_MINUTES: Final = "minutes"
ATTR_KEY: Final = "key"
ATTR_URGENCY: Final = "urgency"
ATTR_SOUND: Final = "sound"
ATTR_SOUND_MODE: Final = "sound_mode"
ATTR_SOUND_MEDIA_TYPE: Final = "sound_media_type"
ATTR_ANNOUNCE: Final = "announce"
ATTR_VOICE_SNOOZE: Final = "voice_snooze"
ATTR_ROUTINE: Final = "routine"
ATTR_TARGET: Final = "target"
ATTR_FOLLOW_ME: Final = "follow_me"
ATTR_REQUIRE_BED: Final = "require_bed"
ATTR_SKIP_NEXT: Final = "skip_next"
ATTR_WORKDAY_ONLY: Final = "workday_only"
ATTR_VALID_UNTIL: Final = "valid_until"
ATTR_ENABLED: Final = "enabled"
ATTR_FORCE: Final = "force"
ATTR_SCOPE: Final = "scope"
ATTR_QUERY: Final = "query"
ATTR_MEDIA_TYPE: Final = "media_type"
ATTR_LIMIT: Final = "limit"
ATTR_SECONDS: Final = "seconds"

DEFAULT_ALARM_MESSAGE: Final = "Guten Morgen! Zeit aufzustehen."

TEST_NOTIFICATION_MESSAGE: Final = "Herold Test-Nachricht — funktioniert"


def signal_delivery(entry_id: str) -> str:
    """Dispatcher signal fired after a delivery attempt finished."""
    return f"{DOMAIN}_{entry_id}_delivery"


def signal_dnd(entry_id: str) -> str:
    """Dispatcher signal fired when the DND state changed."""
    return f"{DOMAIN}_{entry_id}_dnd"


def signal_query(entry_id: str) -> str:
    """Dispatcher signal fired when any query state changed."""
    return f"{DOMAIN}_{entry_id}_query"


def signal_schedule(entry_id: str) -> str:
    """Dispatcher signal fired when the schedule list changed."""
    return f"{DOMAIN}_{entry_id}_schedule"


def signal_todo(entry_id: str) -> str:
    """Dispatcher signal fired when the todo inbox changed."""
    return f"{DOMAIN}_{entry_id}_todo"


def signal_history(entry_id: str) -> str:
    """Dispatcher signal fired when a history entry was added."""
    return f"{DOMAIN}_{entry_id}_history"


def signal_internal(entry_id: str) -> str:
    """Dispatcher signal fired when a P0 instruction finished."""
    return f"{DOMAIN}_{entry_id}_internal"


def signal_watch(entry_id: str) -> str:
    """Dispatcher signal fired when the watch list changed."""
    return f"{DOMAIN}_{entry_id}_watch"


def signal_alarm(entry_id: str) -> str:
    """Dispatcher signal fired when an alarm changed state."""
    return f"{DOMAIN}_{entry_id}_alarm"
