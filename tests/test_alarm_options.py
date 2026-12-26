"""The alarm options form: folded into sections, stored flat, translated."""

import json
from pathlib import Path
from types import SimpleNamespace

from homeassistant.helpers.selector import SelectSelector
import pytest

from custom_components.herold import config_flow
from custom_components.herold.const import (
    CONF_ALARM_BED_SENSOR,
    CONF_ALARM_ROOM,
    CONF_ALARM_VOLUME_MAX,
    CONF_ALARM_VOLUME_MIN,
    DEFAULT_ALARM_VOLUME_MIN,
)

COMPONENT = Path(config_flow.__file__).parent
ROOMS = [{"name": "Bedroom"}]


def _sections(rooms: list[dict] | None = None) -> dict:
    schema = config_flow.build_alarm_schema(ROOMS if rooms is None else rooms)
    return {
        str(name): {str(key): field for key, field in part.schema.schema.items()}
        for name, part in schema.schema.items()
    }


def _submit(stored: dict) -> dict:
    """What the frontend sends back when nothing is changed."""
    values = config_flow._alarm_form_values(stored)
    return config_flow.build_alarm_schema(ROOMS)(values)


def test_every_option_has_a_place_and_a_field() -> None:
    sections = _sections()
    fields = [key for part in sections.values() for key in part]
    assert sorted(fields) == sorted(config_flow.ALARM_KEYS)
    assert isinstance(sections["output"][CONF_ALARM_ROOM], SelectSelector)


def test_without_rooms_there_is_no_empty_dropdown() -> None:
    assert CONF_ALARM_ROOM not in _sections(rooms=[])["output"]


def test_saving_without_changes_changes_nothing() -> None:
    stored = {
        CONF_ALARM_ROOM: "Bedroom",
        CONF_ALARM_BED_SENSOR: "binary_sensor.bed",
        CONF_ALARM_VOLUME_MIN: 0.35,
        CONF_ALARM_VOLUME_MAX: 0.8,
    }
    saved = config_flow._alarm_from_form(_submit(stored))
    assert {key: saved[key] for key in stored} == stored
    assert set(saved) <= set(config_flow.ALARM_KEYS)


async def test_the_options_flow_stores_flat_and_forgets_cleared_fields(
    hass,
) -> None:
    flow = config_flow.HeroldOptionsFlow()
    flow.hass = hass
    flow._config = {
        "rooms": ROOMS,
        CONF_ALARM_BED_SENSOR: "binary_sensor.bed",
        "recipient": "somebody",
    }
    form = await flow.async_step_alarm()
    submitted = form["data_schema"]({name: {} for name in form["data_schema"].schema})
    result = await flow.async_step_alarm(submitted)
    assert CONF_ALARM_BED_SENSOR not in result["data"]
    assert result["data"][CONF_ALARM_VOLUME_MIN] == DEFAULT_ALARM_VOLUME_MIN
    assert result["data"]["recipient"] == "somebody"
    assert "output" not in result["data"]


@pytest.mark.parametrize(
    "path", ["strings.json", "translations/en.json", "translations/de.json"]
)
@pytest.mark.parametrize("flow", ["config", "options"])
def test_every_field_is_labelled_and_nothing_else(path: str, flow: str) -> None:
    """A label without a field is how a dead option stayed in the dialog."""
    step = json.loads((COMPONENT / path).read_text())[flow]["step"]["alarm"]
    labels = {name: set(part["data"]) for name, part in step["sections"].items()}
    assert labels == {name: set(part) for name, part in _sections().items()}
    for name, part in step["sections"].items():
        assert set(part.get("data_description", {})) <= labels[name]


def test_english_strings_and_translation_agree() -> None:
    strings, english = (
        json.loads((COMPONENT / name).read_text())
        for name in ("strings.json", "translations/en.json")
    )
    assert strings == english


def test_german_translates_everything() -> None:
    def _keys(node, prefix: str = "") -> set[str]:
        if not isinstance(node, dict):
            return {prefix}
        return {
            leaf
            for key, value in node.items()
            for leaf in _keys(value, f"{prefix}.{key}")
        }

    english, german = (
        json.loads((COMPONENT / f"translations/{lang}.json").read_text())
        for lang in ("en", "de")
    )
    assert _keys(english) == _keys(german)


def test_services_are_described(hass) -> None:
    services = (COMPONENT / "services.yaml").read_text()
    strings = json.loads((COMPONENT / "strings.json").read_text())["services"]
    for name in strings:
        assert f"\n{name}:" in f"\n{services}", name
    assert SimpleNamespace(**strings["alarm_dismiss"]["fields"]).force
