"""The sunrise: slow, warm, and never against the person in the room."""

from datetime import timedelta

from homeassistant.util import dt as dt_util
import pytest

from custom_components.herold.sunrise import Sunrise, level_at

from .alarm_common import advance, record_services

LAMP = "light.bedside"
TUNABLE = {
    "supported_color_modes": ["color_temp", "xy"],
    "min_color_temp_kelvin": 2200,
    "max_color_temp_kelvin": 6500,
}


@pytest.fixture
def calls(hass):
    return record_services(hass, ("light", "turn_on"), ("scene", "turn_on"))


@pytest.fixture
async def sunrise(hass, freezer, calls):
    """Twenty minutes, one tunable lamp, up to 60 %."""
    freezer.move_to("2026-03-02 05:40:00+00:00")
    hass.states.async_set(LAMP, "off", TUNABLE)
    start = dt_util.utcnow()
    instance = Sunrise(hass, [LAMP], start, start + timedelta(minutes=20), 60)
    yield instance
    instance.stop()


def lit(hass, percent: float) -> None:
    hass.states.async_set(LAMP, "on", TUNABLE | {"brightness": round(percent * 2.55)})


def test_the_curve_starts_as_a_glow_and_ends_at_the_peak() -> None:
    levels = [level_at(step / 10, 60) for step in range(11)]
    assert levels[0] == (1, 2000)
    assert levels[-1] == (60, 4000)
    assert levels == sorted(levels)
    # Half way through it is still dim — that is what makes it a sunrise.
    assert levels[5][0] < 20
    assert level_at(3, 60) == levels[-1]


async def test_it_climbs_over_the_whole_lead_time(
    hass, freezer, sunrise, calls
) -> None:
    await sunrise.async_start()
    for _ in range(20):
        lit(hass, calls[-1][2]["brightness_pct"])
        await advance(hass, freezer, 60)
    levels = [call[2]["brightness_pct"] for call in calls]
    assert levels[0] <= 2
    assert levels == sorted(levels)
    assert levels[-1] == 60
    assert 15 <= len(levels) <= 21
    # Clamped to what the lamp can do.
    assert calls[0][2]["color_temp_kelvin"] == 2200
    assert calls[-1][2]["color_temp_kelvin"] == 4000


async def test_switched_off_by_hand_stays_off(
    hass, freezer, sunrise, calls
) -> None:
    await sunrise.async_start()
    lit(hass, 2)
    hass.states.async_set(LAMP, "off", TUNABLE)
    for _ in range(5):
        await advance(hass, freezer, 60)
    await sunrise.async_finish()
    assert len(calls) == 1


async def test_it_never_dims(hass, freezer, sunrise, calls) -> None:
    """Somebody reading at 80 % does not want to be sunrisen down to 1."""
    lit(hass, 80)
    await sunrise.async_start()
    await sunrise.async_finish()
    assert calls == []


async def test_the_ring_brings_full_brightness(
    hass, freezer, sunrise, calls
) -> None:
    await sunrise.async_start()
    lit(hass, 2)
    await sunrise.async_finish()
    assert calls[-1][2]["brightness_pct"] == 60
    await advance(hass, freezer, 120)
    assert len(calls) == 2


async def test_starting_late_starts_where_the_sun_would_be(
    hass, freezer, sunrise, calls
) -> None:
    """A restart ten minutes in must not start over in the dark."""
    freezer.tick(timedelta(minutes=10))
    await sunrise.async_start()
    assert calls[0][2]["brightness_pct"] >= 15


async def test_a_plain_lamp_gets_no_colour(hass, freezer, calls) -> None:
    hass.states.async_set(LAMP, "off", {"supported_color_modes": ["brightness"]})
    start = dt_util.utcnow()
    plain = Sunrise(
        hass, [LAMP, "scene.dawn"], start, start + timedelta(minutes=5), 60
    )
    await plain.async_start()
    plain.stop()
    assert [call[0] for call in calls] == ["scene", "light"]
    assert "color_temp_kelvin" not in calls[1][2]
