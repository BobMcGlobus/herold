"""German time phrasing, and the tools a conversation agent can call."""

from datetime import timedelta
from types import SimpleNamespace

from freezegun import freeze_time
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from custom_components.herold import llm_tools
from custom_components.herold.llm_tools import describe_when


@freeze_time("2026-07-04 10:00:00+00:00")
def test_today_and_tomorrow(hass) -> None:
    now = dt_util.utcnow()
    assert "heute um" in describe_when(now + timedelta(hours=2), hass)
    assert "morgen um" in describe_when(now + timedelta(days=1), hass)


@freeze_time("2026-07-04 10:00:00+00:00")
def test_weekday_within_the_week(hass) -> None:
    phrase = describe_when(dt_util.utcnow() + timedelta(days=3), hass)
    assert any(
        day in phrase
        for day in ("Montag", "Dienstag", "Mittwoch", "Donnerstag",
                    "Freitag", "Samstag", "Sonntag")
    )


@freeze_time("2026-07-04 10:00:00+00:00")
def test_far_future_uses_date(hass) -> None:
    phrase = describe_when(dt_util.utcnow() + timedelta(days=30), hass)
    assert phrase.startswith("am ")
    assert "." in phrase


# -- The ringing alarm, by voice --------------------------------------------


class _Alarms:
    """An alarm manager that has decided on its answers."""

    def __init__(self, status: str = "done", error: str | None = None) -> None:
        self.status, self.error = status, error
        self.minutes: int | None = None

    def _answer(self) -> SimpleNamespace:
        if self.error:
            raise HomeAssistantError(self.error)
        return SimpleNamespace(id="a1", status=self.status, snooze_seconds=300)

    async def async_snooze(self, alarm_id=None, minutes=None):
        self.minutes = minutes
        return self._answer()

    async def async_dismiss(self, alarm_id=None):
        return self._answer()


async def _call(tool_class, alarms: _Alarms, **args):
    tool = tool_class(SimpleNamespace(alarms=alarms, config={}))
    result = await tool.async_call(None, SimpleNamespace(tool_args=args), None)
    # Before 2027.11 Home Assistant also accepted a plain dict.
    return getattr(result, "data", result)


def test_every_tool_names_its_integration() -> None:
    """Mandatory from 2027.10 on; a warning in the log until then."""
    tools = llm_tools.HeroldTool.__subclasses__()
    assert len(tools) == 11
    assert {tool.integration for tool in tools} == {"herold"}


async def test_results_use_home_assistants_wrapper() -> None:
    tool = llm_tools.DismissAlarmTool(
        SimpleNamespace(alarms=_Alarms(error="nichts"), config={})
    )
    result = await tool.async_call(None, SimpleNamespace(tool_args={}), None)
    if hasattr(llm, "ToolResult"):
        assert isinstance(result, llm.ToolResult)
        assert result.error is True


async def test_five_more_minutes() -> None:
    alarms = _Alarms()
    result = await _call(llm_tools.SnoozeAlarmTool, alarms, minutes=5)
    assert alarms.minutes == 5
    assert result["success"] is True
    assert "5 Minuten" in result["confirmation"]


async def test_the_assistant_knows_an_alarm_is_only_pausing() -> None:
    """Saying "off" to somebody still in bed would be a lie."""
    result = await _call(llm_tools.DismissAlarmTool, _Alarms("verifying"))
    assert result["status"] == "verifying"
    assert "Steh auf" in result["confirmation"]
    result = await _call(llm_tools.DismissAlarmTool, _Alarms("done"))
    assert result["status"] == "off"


async def test_nothing_ringing_is_not_a_success() -> None:
    result = await _call(
        llm_tools.DismissAlarmTool, _Alarms(error="Gerade klingelt kein Wecker")
    )
    assert result["success"] is False
