"""Config flow for the Herold integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TimeSelector,
)
import voluptuous as vol

from .const import (
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_COVER_ENTITIES,
    CONF_ALARM_COVER_LEAD_MINUTES,
    CONF_ALARM_COVER_POSITION,
    CONF_ALARM_DISMISS_ENTITIES,
    CONF_ALARM_LIGHT_BRIGHTNESS,
    CONF_ALARM_LIGHT_LEAD_MINUTES,
    CONF_ALARM_MEDIA_PLAYER,
    CONF_ALARM_MOVEMENT_SENSOR,
    CONF_ALARM_PUSH,
    CONF_ALARM_RELAPSE_MINUTES,
    CONF_ALARM_ROOM,
    CONF_ALARM_ROUTINE,
    CONF_ALARM_SAT_ENTITY,
    CONF_ALARM_SICK_ENTITY,
    CONF_ALARM_SMART_MINUTES,
    CONF_ALARM_SNOOZE_ENTITIES,
    CONF_ALARM_SNOOZE_MINUTES,
    CONF_ALARM_UP_ENTITIES,
    CONF_ALARM_UP_SECONDS,
    CONF_ALARM_VERIFY_DISMISS,
    CONF_ALARM_VERIFY_SECONDS,
    CONF_ALARM_VOLUME_MAX,
    CONF_ALARM_VOLUME_MIN,
    CONF_ALARM_WORKDAY_SENSOR,
    CONF_CREATE_INTERNAL_SWITCH,
    CONF_ENABLE_OFFLINE_FALLBACK,
    CONF_ENABLE_OFFLINE_QUEUE,
    CONF_ENABLE_P0_VERIFICATION,
    CONF_ENABLE_TOOL_CONFIRMATIONS,
    CONF_EXTERNAL_DND_ENTITY,
    CONF_FALLBACK_TTS,
    CONF_FLASH_ENTITIES,
    CONF_INTEGRATION_NAME,
    CONF_INTERNET_SENSOR,
    CONF_MEDIA_PLAYER_ENTITY,
    CONF_MOBILE_APP_DEVICES,
    CONF_OCCUPANCY_ENTITIES,
    CONF_P0_AGENT_ID,
    CONF_P0_FALLBACK_AGENT_ID,
    CONF_PENDING_QUESTION_ENTITY,
    CONF_PRIMARY_TTS,
    CONF_PRIORITY_WEIGHT,
    CONF_QUIET_HOURS_END,
    CONF_QUIET_HOURS_START,
    CONF_RECIPIENT,
    CONF_ROOM_NAME,
    CONF_ROOMS,
    CONF_SAT_ENTITY,
    CONF_TELEGRAM_CHAT_ID,
    CONF_TEMPLATES,
    CONF_VOLUME_LOUD,
    CONF_VOLUME_NORMAL,
    CONF_VOLUME_QUIET,
    DEFAULT_ALARM_COVER_LEAD_MINUTES,
    DEFAULT_ALARM_COVER_POSITION,
    DEFAULT_ALARM_LIGHT_BRIGHTNESS,
    DEFAULT_ALARM_LIGHT_LEAD_MINUTES,
    DEFAULT_ALARM_PUSH,
    DEFAULT_ALARM_RELAPSE_MINUTES,
    DEFAULT_ALARM_SMART_MINUTES,
    DEFAULT_ALARM_SNOOZE_MINUTES,
    DEFAULT_ALARM_UP_SECONDS,
    DEFAULT_ALARM_VERIFY_DISMISS,
    DEFAULT_ALARM_VERIFY_SECONDS,
    DEFAULT_ALARM_VOLUME_MAX,
    DEFAULT_ALARM_VOLUME_MIN,
    DEFAULT_CREATE_INTERNAL_SWITCH,
    DEFAULT_ENABLE_OFFLINE_FALLBACK,
    DEFAULT_ENABLE_OFFLINE_QUEUE,
    DEFAULT_ENABLE_P0_VERIFICATION,
    DEFAULT_ENABLE_TOOL_CONFIRMATIONS,
    DEFAULT_INTEGRATION_NAME,
    DEFAULT_PRIORITY_WEIGHT,
    DOMAIN,
)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_RECIPIENT): EntitySelector(
            EntitySelectorConfig(domain="person")
        ),
        vol.Optional(
            CONF_INTEGRATION_NAME, default=DEFAULT_INTEGRATION_NAME
        ): TextSelector(),
    }
)

_VOLUME_SELECTOR = NumberSelector(
    NumberSelectorConfig(min=0, max=100, step=1, mode=NumberSelectorMode.SLIDER)
)

ROOM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ROOM_NAME): TextSelector(),
        vol.Required(CONF_OCCUPANCY_ENTITIES): EntitySelector(
            EntitySelectorConfig(domain="binary_sensor", multiple=True)
        ),
        vol.Optional(CONF_SAT_ENTITY): EntitySelector(
            EntitySelectorConfig(domain="assist_satellite")
        ),
        vol.Optional(CONF_MEDIA_PLAYER_ENTITY): EntitySelector(
            EntitySelectorConfig(domain="media_player")
        ),
        vol.Optional(CONF_FLASH_ENTITIES, default=[]): EntitySelector(
            EntitySelectorConfig(domain=["light", "scene"], multiple=True)
        ),
        vol.Optional(
            CONF_PRIORITY_WEIGHT, default=DEFAULT_PRIORITY_WEIGHT
        ): NumberSelector(
            NumberSelectorConfig(min=0, max=100, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Optional(CONF_VOLUME_QUIET): _VOLUME_SELECTOR,
        vol.Optional(CONF_VOLUME_NORMAL): _VOLUME_SELECTOR,
        vol.Optional(CONF_VOLUME_LOUD): _VOLUME_SELECTOR,
    }
)

VOICE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PRIMARY_TTS): EntitySelector(
            EntitySelectorConfig(domain="tts")
        ),
        vol.Optional(CONF_FALLBACK_TTS): EntitySelector(
            EntitySelectorConfig(domain="tts")
        ),
        vol.Required(CONF_INTERNET_SENSOR): EntitySelector(
            EntitySelectorConfig(domain="binary_sensor")
        ),
    }
)

PUSH_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_MOBILE_APP_DEVICES, default=[]): EntitySelector(
            EntitySelectorConfig(domain="notify", multiple=True)
        ),
    }
)

CHAT_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_TELEGRAM_CHAT_ID): TextSelector(),
        vol.Optional(CONF_PENDING_QUESTION_ENTITY): EntitySelector(
            EntitySelectorConfig(domain="input_text")
        ),
    }
)

LLM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_P0_AGENT_ID): EntitySelector(
            EntitySelectorConfig(domain="conversation")
        ),
        vol.Optional(CONF_P0_FALLBACK_AGENT_ID): EntitySelector(
            EntitySelectorConfig(domain="conversation")
        ),
        vol.Required(
            CONF_ENABLE_TOOL_CONFIRMATIONS,
            default=DEFAULT_ENABLE_TOOL_CONFIRMATIONS,
        ): BooleanSelector(),
        vol.Required(
            CONF_ENABLE_P0_VERIFICATION, default=DEFAULT_ENABLE_P0_VERIFICATION
        ): BooleanSelector(),
    }
)

DND_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_EXTERNAL_DND_ENTITY): EntitySelector(
            EntitySelectorConfig(domain=["input_boolean", "binary_sensor"])
        ),
        vol.Required(
            CONF_CREATE_INTERNAL_SWITCH, default=DEFAULT_CREATE_INTERNAL_SWITCH
        ): BooleanSelector(),
        vol.Optional(CONF_QUIET_HOURS_START): TimeSelector(),
        vol.Optional(CONF_QUIET_HOURS_END): TimeSelector(),
    }
)

OFFLINE_SCHEMA = vol.Schema(
    {
        vol.Required(
            CONF_ENABLE_OFFLINE_FALLBACK, default=DEFAULT_ENABLE_OFFLINE_FALLBACK
        ): BooleanSelector(),
        vol.Required(
            CONF_ENABLE_OFFLINE_QUEUE, default=DEFAULT_ENABLE_OFFLINE_QUEUE
        ): BooleanSelector(),
    }
)

TEMPLATE_SCHEMA = vol.Schema(
    {
        vol.Required("template_name"): TextSelector(),
        vol.Required("message"): TextSelector(
            TextSelectorConfig(multiline=True)
        ),
        vol.Optional("priority", default=2): NumberSelector(
            NumberSelectorConfig(min=0, max=4, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Optional("title"): TextSelector(),
        vol.Optional("tag"): TextSelector(),
    }
)

def _minutes(low: int, high: int, step: int = 1) -> NumberSelector:
    """A number box for a duration."""
    return NumberSelector(
        NumberSelectorConfig(
            min=low, max=high, step=step, mode=NumberSelectorMode.BOX
        )
    )


def _entities(*domains: str, multiple: bool = False) -> EntitySelector:
    return EntitySelector(
        EntitySelectorConfig(domain=list(domains), multiple=multiple)
    )


# Anything that can be pressed: Zigbee remotes and ESPHome buttons are event
# entities, a rocker behind the bed is a binary sensor.
_BUTTON_DOMAINS = ("event", "binary_sensor", "input_button", "button")


# The alarm form in the order a night goes by. The sections exist only in the
# form; what is stored stays flat.
ALARM_SECTIONS: dict[str, tuple[str, ...]] = {
    "output": (
        CONF_ALARM_ROOM,
        CONF_ALARM_MEDIA_PLAYER,
        CONF_ALARM_SAT_ENTITY,
        CONF_ALARM_VOLUME_MIN,
        CONF_ALARM_VOLUME_MAX,
    ),
    "getting_up": (
        CONF_ALARM_BED_SENSOR,
        CONF_ALARM_UP_SECONDS,
        CONF_ALARM_UP_ENTITIES,
        CONF_ALARM_VERIFY_DISMISS,
        CONF_ALARM_VERIFY_SECONDS,
        CONF_ALARM_RELAPSE_MINUTES,
        CONF_ALARM_ROUTINE,
    ),
    "before": (
        CONF_ALARM_LIGHT_LEAD_MINUTES,
        CONF_ALARM_LIGHT_BRIGHTNESS,
        CONF_ALARM_COVER_ENTITIES,
        CONF_ALARM_COVER_LEAD_MINUTES,
        CONF_ALARM_COVER_POSITION,
        CONF_ALARM_MOVEMENT_SENSOR,
        CONF_ALARM_SMART_MINUTES,
    ),
    "controls": (
        CONF_ALARM_SNOOZE_MINUTES,
        CONF_ALARM_PUSH,
        CONF_ALARM_SNOOZE_ENTITIES,
        CONF_ALARM_DISMISS_ENTITIES,
    ),
    "days_off": (
        CONF_ALARM_WORKDAY_SENSOR,
        CONF_ALARM_SICK_ENTITY,
    ),
}
ALARM_KEYS = tuple(key for keys in ALARM_SECTIONS.values() for key in keys)
# An alarm needs to know where to ring and when you are up. The rest has
# sensible defaults and stays folded away.
_ALARM_OPEN_SECTIONS = ("output", "getting_up")

_ALARM_FIELDS: dict[Any, Any] = {
    vol.Optional(CONF_ALARM_MEDIA_PLAYER): _entities("media_player"),
    vol.Optional(CONF_ALARM_SAT_ENTITY): _entities("assist_satellite"),
    # Absolute bounds — a speaker left quiet overnight must not swallow the
    # alarm, and it may climb if it is ignored.
    vol.Required(
        CONF_ALARM_VOLUME_MIN, default=int(DEFAULT_ALARM_VOLUME_MIN * 100)
    ): _VOLUME_SELECTOR,
    vol.Required(
        CONF_ALARM_VOLUME_MAX, default=int(DEFAULT_ALARM_VOLUME_MAX * 100)
    ): _VOLUME_SELECTOR,
    vol.Optional(CONF_ALARM_BED_SENSOR): _entities(
        "binary_sensor", "input_boolean"
    ),
    vol.Required(
        CONF_ALARM_UP_SECONDS, default=DEFAULT_ALARM_UP_SECONDS
    ): _minutes(0, 300, 5),
    vol.Optional(CONF_ALARM_UP_ENTITIES, default=[]): _entities(
        "binary_sensor", multiple=True
    ),
    vol.Required(
        CONF_ALARM_VERIFY_DISMISS, default=DEFAULT_ALARM_VERIFY_DISMISS
    ): BooleanSelector(),
    vol.Required(
        CONF_ALARM_VERIFY_SECONDS, default=DEFAULT_ALARM_VERIFY_SECONDS
    ): _minutes(15, 600, 5),
    vol.Required(
        CONF_ALARM_RELAPSE_MINUTES, default=DEFAULT_ALARM_RELAPSE_MINUTES
    ): _minutes(0, 120),
    vol.Optional(CONF_ALARM_ROUTINE): _entities("script", "scene", "automation"),
    vol.Required(
        CONF_ALARM_LIGHT_LEAD_MINUTES, default=DEFAULT_ALARM_LIGHT_LEAD_MINUTES
    ): _minutes(0, 120),
    vol.Required(
        CONF_ALARM_LIGHT_BRIGHTNESS, default=DEFAULT_ALARM_LIGHT_BRIGHTNESS
    ): _VOLUME_SELECTOR,
    vol.Optional(CONF_ALARM_COVER_ENTITIES, default=[]): _entities(
        "cover", multiple=True
    ),
    vol.Required(
        CONF_ALARM_COVER_LEAD_MINUTES, default=DEFAULT_ALARM_COVER_LEAD_MINUTES
    ): _minutes(0, 60),
    vol.Required(
        CONF_ALARM_COVER_POSITION, default=DEFAULT_ALARM_COVER_POSITION
    ): _VOLUME_SELECTOR,
    vol.Optional(CONF_ALARM_MOVEMENT_SENSOR): _entities("binary_sensor"),
    vol.Required(
        CONF_ALARM_SMART_MINUTES, default=DEFAULT_ALARM_SMART_MINUTES
    ): _minutes(0, 60),
    vol.Required(
        CONF_ALARM_SNOOZE_MINUTES, default=DEFAULT_ALARM_SNOOZE_MINUTES
    ): _minutes(1, 60),
    vol.Required(CONF_ALARM_PUSH, default=DEFAULT_ALARM_PUSH): BooleanSelector(),
    vol.Optional(CONF_ALARM_SNOOZE_ENTITIES, default=[]): _entities(
        *_BUTTON_DOMAINS, multiple=True
    ),
    vol.Optional(CONF_ALARM_DISMISS_ENTITIES, default=[]): _entities(
        *_BUTTON_DOMAINS, multiple=True
    ),
    vol.Optional(CONF_ALARM_WORKDAY_SENSOR): _entities("binary_sensor"),
    vol.Optional(CONF_ALARM_SICK_ENTITY): _entities(
        "input_boolean", "binary_sensor"
    ),
}


def build_alarm_schema(rooms: list[dict[str, Any]]) -> vol.Schema:
    """Alarm options; the room dropdown lists the configured rooms."""
    fields = {str(marker): (marker, field) for marker, field in _ALARM_FIELDS.items()}
    if rooms:
        fields[CONF_ALARM_ROOM] = (
            vol.Optional(CONF_ALARM_ROOM),
            SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(
                            value=room[CONF_ROOM_NAME], label=room[CONF_ROOM_NAME]
                        )
                        for room in rooms
                    ],
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
        )
    return vol.Schema(
        {
            vol.Required(name): section(
                vol.Schema(dict(fields[key] for key in keys if key in fields)),
                {"collapsed": name not in _ALARM_OPEN_SECTIONS},
            )
            for name, keys in ALARM_SECTIONS.items()
        }
    )


# Volumes are stored as 0..1 fractions but shown as percent.
ALARM_PERCENT_KEYS = (CONF_ALARM_VOLUME_MIN, CONF_ALARM_VOLUME_MAX)

BASIC_KEYS = (CONF_RECIPIENT, CONF_INTEGRATION_NAME)
VOICE_KEYS = (CONF_PRIMARY_TTS, CONF_FALLBACK_TTS, CONF_INTERNET_SENSOR)
PUSH_KEYS = (CONF_MOBILE_APP_DEVICES,)
CHAT_KEYS = (CONF_TELEGRAM_CHAT_ID, CONF_PENDING_QUESTION_ENTITY)
LLM_KEYS = (
    CONF_P0_AGENT_ID,
    CONF_P0_FALLBACK_AGENT_ID,
    CONF_ENABLE_TOOL_CONFIRMATIONS,
    CONF_ENABLE_P0_VERIFICATION,
)
DND_KEYS = (
    CONF_EXTERNAL_DND_ENTITY,
    CONF_CREATE_INTERNAL_SWITCH,
    CONF_QUIET_HOURS_START,
    CONF_QUIET_HOURS_END,
)
OFFLINE_KEYS = (CONF_ENABLE_OFFLINE_FALLBACK, CONF_ENABLE_OFFLINE_QUEUE)


def _validate_room(user_input: dict[str, Any]) -> dict[str, str]:
    """Validate a room form; at least one voice output is mandatory."""
    errors: dict[str, str] = {}
    if not user_input.get(CONF_OCCUPANCY_ENTITIES):
        errors[CONF_OCCUPANCY_ENTITIES] = "room_no_occupancy"
    if not user_input.get(CONF_SAT_ENTITY) and not user_input.get(
        CONF_MEDIA_PLAYER_ENTITY
    ):
        errors["base"] = "room_no_output"
    return errors


def _normalize_template(
    user_input: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Split a template form result into (name, stored fields)."""
    name = user_input["template_name"].strip()
    template = {
        "message": user_input["message"],
        "priority": int(user_input.get("priority", 2)),
        "title": user_input.get("title"),
        "tag": user_input.get("tag"),
    }
    return name, template


def _percent_to_level(value: Any) -> float | None:
    """Convert the percent slider to the 0..1 volume level HA expects."""
    if value in (None, ""):
        return None
    return round(float(value) / 100, 3)


def _level_to_percent(value: Any) -> float | None:
    """Convert a stored 0..1 volume level back to the percent slider."""
    if value in (None, ""):
        return None
    return round(float(value) * 100)


def _alarm_from_form(user_input: dict[str, Any]) -> dict[str, Any]:
    """Flatten the form's sections and store volumes as 0..1 fractions."""
    data = {
        key: value for part in user_input.values() for key, value in part.items()
    }
    for key in ALARM_PERCENT_KEYS:
        if key in data:
            data[key] = _percent_to_level(data[key])
    return data


def _alarm_form_values(config: dict[str, Any]) -> dict[str, Any]:
    """Prefill the alarm form: percent volumes, sorted into its sections."""
    values = {key: config[key] for key in ALARM_KEYS if key in config}
    for key in ALARM_PERCENT_KEYS:
        percent = _level_to_percent(values.get(key))
        if percent is None:
            values.pop(key, None)
        else:
            values[key] = percent
    return {
        name: {key: values[key] for key in keys if key in values}
        for name, keys in ALARM_SECTIONS.items()
    }


def _room_form_values(room: dict[str, Any]) -> dict[str, Any]:
    """Prefill values for the room form (volumes shown as percent)."""
    prefilled = dict(room)
    for key in (CONF_VOLUME_QUIET, CONF_VOLUME_NORMAL, CONF_VOLUME_LOUD):
        percent = _level_to_percent(room.get(key))
        if percent is None:
            prefilled.pop(key, None)
        else:
            prefilled[key] = percent
    return prefilled


def _normalize_room(user_input: dict[str, Any]) -> dict[str, Any]:
    """Normalize a room form result for config entry storage."""
    return {
        CONF_ROOM_NAME: user_input[CONF_ROOM_NAME].strip(),
        CONF_OCCUPANCY_ENTITIES: list(user_input[CONF_OCCUPANCY_ENTITIES]),
        CONF_SAT_ENTITY: user_input.get(CONF_SAT_ENTITY),
        CONF_MEDIA_PLAYER_ENTITY: user_input.get(CONF_MEDIA_PLAYER_ENTITY),
        CONF_FLASH_ENTITIES: list(user_input.get(CONF_FLASH_ENTITIES) or []),
        CONF_PRIORITY_WEIGHT: int(
            user_input.get(CONF_PRIORITY_WEIGHT, DEFAULT_PRIORITY_WEIGHT)
        ),
        # Stored as 0..1 fractions; the UI shows percent.
        CONF_VOLUME_QUIET: _percent_to_level(user_input.get(CONF_VOLUME_QUIET)),
        CONF_VOLUME_NORMAL: _percent_to_level(
            user_input.get(CONF_VOLUME_NORMAL)
        ),
        CONF_VOLUME_LOUD: _percent_to_level(user_input.get(CONF_VOLUME_LOUD)),
    }


class HeroldConfigFlow(ConfigFlow, domain=DOMAIN):
    """Initial setup: basics → rooms → voice → push → chat → dnd → offline."""

    VERSION = 2

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._rooms: list[dict[str, Any]] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the basics step."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_rooms()
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA)

    async def async_step_rooms(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle adding a room (repeatable via the room menu)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_room(user_input)
            if not errors:
                self._rooms.append(_normalize_room(user_input))
                return await self.async_step_room_menu()
        return self.async_show_form(
            step_id="rooms",
            data_schema=self.add_suggested_values_to_schema(
                ROOM_SCHEMA, user_input
            ),
            errors=errors or None,
        )

    async def async_step_room_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask whether to add another room or continue."""
        return self.async_show_menu(
            step_id="room_menu", menu_options=["rooms", "voice"]
        )

    async def async_step_voice(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the voice step."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_push()
        return self.async_show_form(step_id="voice", data_schema=VOICE_SCHEMA)

    async def async_step_push(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the push step."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_chat()
        return self.async_show_form(step_id="push", data_schema=PUSH_SCHEMA)

    async def async_step_chat(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the chat (Telegram) step."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_llm()
        return self.async_show_form(step_id="chat", data_schema=CHAT_SCHEMA)

    async def async_step_llm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the LLM (P0 agents) step."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_dnd()
        return self.async_show_form(step_id="llm", data_schema=LLM_SCHEMA)

    async def async_step_dnd(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the DND step."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_alarm()
        return self.async_show_form(step_id="dnd", data_schema=DND_SCHEMA)

    async def async_step_alarm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the alarm clock step."""
        if user_input is not None:
            self._data.update(_alarm_from_form(user_input))
            return await self.async_step_offline()
        return self.async_show_form(
            step_id="alarm", data_schema=build_alarm_schema(self._rooms)
        )

    async def async_step_offline(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the offline step and create the entry."""
        if user_input is not None:
            self._data.update(user_input)
            self._data[CONF_ROOMS] = self._rooms
            return self.async_create_entry(
                title=self._data.get(
                    CONF_INTEGRATION_NAME, DEFAULT_INTEGRATION_NAME
                ),
                data=self._data,
            )
        return self.async_show_form(step_id="offline", data_schema=OFFLINE_SCHEMA)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> HeroldOptionsFlow:
        """Return the options flow handler."""
        return HeroldOptionsFlow()


class HeroldOptionsFlow(OptionsFlow):
    """Section-wise editing; rooms can be added/edited/removed without rebuild."""

    def __init__(self) -> None:
        self._config: dict[str, Any] | None = None
        self._edit_index: int = 0
        self._edit_template: str = ""

    @property
    def _current(self) -> dict[str, Any]:
        """Merged, mutable copy of the current configuration."""
        if self._config is None:
            self._config = {
                **self.config_entry.data,
                **self.config_entry.options,
            }
            self._config[CONF_ROOMS] = [
                dict(room) for room in self._config.get(CONF_ROOMS, [])
            ]
        return self._config

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the section menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "basic",
                "rooms_menu",
                "voice",
                "push",
                "chat",
                "llm",
                "dnd",
                "alarm",
                "offline",
                "templates_menu",
            ],
        )

    def _async_step_section(
        self,
        step_id: str,
        schema: vol.Schema,
        keys: tuple[str, ...],
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """Generic section edit: prefill, merge and save."""
        if user_input is not None:
            for key in keys:
                if key in user_input:
                    self._current[key] = user_input[key]
                else:
                    self._current.pop(key, None)
            return self.async_create_entry(title="", data=self._current)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, self._current),
        )

    async def async_step_basic(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the basic section."""
        return self._async_step_section("basic", USER_SCHEMA, BASIC_KEYS, user_input)

    async def async_step_voice(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the voice section."""
        return self._async_step_section("voice", VOICE_SCHEMA, VOICE_KEYS, user_input)

    async def async_step_push(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the push section."""
        return self._async_step_section("push", PUSH_SCHEMA, PUSH_KEYS, user_input)

    async def async_step_chat(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the chat (Telegram) section."""
        return self._async_step_section("chat", CHAT_SCHEMA, CHAT_KEYS, user_input)

    async def async_step_llm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the LLM (P0 agents) section."""
        return self._async_step_section("llm", LLM_SCHEMA, LLM_KEYS, user_input)

    async def async_step_dnd(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the DND section."""
        return self._async_step_section("dnd", DND_SCHEMA, DND_KEYS, user_input)

    async def async_step_alarm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the alarm clock section."""
        schema = build_alarm_schema(self._current.get(CONF_ROOMS, []))
        if user_input is not None:
            values = _alarm_from_form(user_input)
            for key in ALARM_KEYS:
                if key in values:
                    self._current[key] = values[key]
                else:
                    self._current.pop(key, None)
            return self.async_create_entry(title="", data=self._current)
        return self.async_show_form(
            step_id="alarm",
            data_schema=self.add_suggested_values_to_schema(
                schema, _alarm_form_values(self._current)
            ),
        )

    async def async_step_offline(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the offline section."""
        return self._async_step_section(
            "offline", OFFLINE_SCHEMA, OFFLINE_KEYS, user_input
        )

    async def async_step_rooms_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the rooms submenu."""
        return self.async_show_menu(
            step_id="rooms_menu",
            menu_options=["room_add", "room_edit", "room_remove", "save"],
        )

    async def async_step_room_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a room."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_room(user_input)
            if not errors:
                self._current[CONF_ROOMS].append(_normalize_room(user_input))
                return await self.async_step_rooms_menu()
        return self.async_show_form(
            step_id="room_add",
            data_schema=self.add_suggested_values_to_schema(ROOM_SCHEMA, user_input),
            errors=errors or None,
        )

    async def async_step_room_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a room to edit."""
        rooms: list[dict[str, Any]] = self._current[CONF_ROOMS]
        if not rooms:
            return await self.async_step_rooms_menu()
        if user_input is not None:
            self._edit_index = int(user_input["room_index"])
            return await self.async_step_room_edit_form()
        options = [
            SelectOptionDict(value=str(index), label=room[CONF_ROOM_NAME])
            for index, room in enumerate(rooms)
        ]
        schema = vol.Schema(
            {
                vol.Required("room_index"): SelectSelector(
                    SelectSelectorConfig(
                        options=options, mode=SelectSelectorMode.DROPDOWN
                    )
                )
            }
        )
        return self.async_show_form(step_id="room_edit", data_schema=schema)

    async def async_step_room_edit_form(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the selected room."""
        errors: dict[str, str] = {}
        room = self._current[CONF_ROOMS][self._edit_index]
        if user_input is not None:
            errors = _validate_room(user_input)
            if not errors:
                self._current[CONF_ROOMS][self._edit_index] = _normalize_room(
                    user_input
                )
                return await self.async_step_rooms_menu()
        return self.async_show_form(
            step_id="room_edit_form",
            data_schema=self.add_suggested_values_to_schema(
                ROOM_SCHEMA, user_input or _room_form_values(room)
            ),
            errors=errors or None,
        )

    async def async_step_room_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove rooms (at least one room must remain)."""
        errors: dict[str, str] = {}
        rooms: list[dict[str, Any]] = self._current[CONF_ROOMS]
        if user_input is not None:
            indexes = {int(index) for index in user_input.get("room_indexes", [])}
            remaining = [
                room for index, room in enumerate(rooms) if index not in indexes
            ]
            if not remaining:
                errors["base"] = "no_rooms_left"
            else:
                self._current[CONF_ROOMS] = remaining
                return await self.async_step_rooms_menu()
        options = [
            SelectOptionDict(value=str(index), label=room[CONF_ROOM_NAME])
            for index, room in enumerate(rooms)
        ]
        schema = vol.Schema(
            {
                vol.Required("room_indexes", default=[]): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        mode=SelectSelectorMode.LIST,
                        multiple=True,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="room_remove", data_schema=schema, errors=errors or None
        )

    async def async_step_save(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Persist room/template changes and finish the options flow."""
        return self.async_create_entry(title="", data=self._current)

    # -- Templates editor ----------------------------------------------------

    @property
    def _templates(self) -> dict[str, Any]:
        return self._current.setdefault(CONF_TEMPLATES, {})

    async def async_step_templates_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the templates submenu."""
        return self.async_show_menu(
            step_id="templates_menu",
            menu_options=[
                "template_add",
                "template_edit",
                "template_remove",
                "save",
            ],
        )

    async def async_step_template_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a notification template."""
        if user_input is not None:
            name, template = _normalize_template(user_input)
            self._templates[name] = template
            return await self.async_step_templates_menu()
        return self.async_show_form(
            step_id="template_add", data_schema=TEMPLATE_SCHEMA
        )

    async def async_step_template_edit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a template to edit."""
        if not self._templates:
            return await self.async_step_templates_menu()
        if user_input is not None:
            self._edit_template = user_input["template_name"]
            return await self.async_step_template_edit_form()
        options = [
            SelectOptionDict(value=name, label=name)
            for name in sorted(self._templates)
        ]
        schema = vol.Schema(
            {
                vol.Required("template_name"): SelectSelector(
                    SelectSelectorConfig(
                        options=options, mode=SelectSelectorMode.DROPDOWN
                    )
                )
            }
        )
        return self.async_show_form(step_id="template_edit", data_schema=schema)

    async def async_step_template_edit_form(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the selected template (renaming allowed)."""
        if user_input is not None:
            name, template = _normalize_template(user_input)
            self._templates.pop(self._edit_template, None)
            self._templates[name] = template
            return await self.async_step_templates_menu()
        current = self._templates.get(self._edit_template, {})
        suggested = {"template_name": self._edit_template, **current}
        return self.async_show_form(
            step_id="template_edit_form",
            data_schema=self.add_suggested_values_to_schema(
                TEMPLATE_SCHEMA, suggested
            ),
        )

    async def async_step_template_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove templates."""
        if user_input is not None:
            for name in user_input.get("template_names", []):
                self._templates.pop(name, None)
            return await self.async_step_templates_menu()
        options = [
            SelectOptionDict(value=name, label=name)
            for name in sorted(self._templates)
        ]
        schema = vol.Schema(
            {
                vol.Required("template_names", default=[]): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        mode=SelectSelectorMode.LIST,
                        multiple=True,
                    )
                )
            }
        )
        return self.async_show_form(step_id="template_remove", data_schema=schema)
