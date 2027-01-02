"""Reminders belong to whoever ordered them, as far as Murdock can tell."""

import asyncio
from types import SimpleNamespace

from homeassistant.core import Context, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
import pytest

from custom_components.herold import speaker as speaker_module
from custom_components.herold.channels.internal import InternalChannel
from custom_components.herold.const import HEROLD_INTERNAL_PREFIX
from custom_components.herold.llm_tools import (
    CancelTool,
    ListPendingTool,
    RemindSelfTool,
    RemindWhenTool,
)
from custom_components.herold.models import Notification, Schedule


class _Entries:
    """Stands in for the scheduler and the watcher."""

    def __init__(self) -> None:
        self.schedules = self.watches = {}

    @property
    def pending(self) -> list:
        return list(self.schedules.values())

    active = pending

    async def async_add(self, entry) -> None:
        self.schedules[entry.id] = entry

    async def async_cancel(self, entry_id: str) -> bool:
        return self.schedules.pop(entry_id, None) is not None


@pytest.fixture
def coordinator(hass) -> SimpleNamespace:
    """Herold with nothing in it yet."""
    return SimpleNamespace(
        hass=hass,
        config={},
        scheduler=_Entries(),
        watcher=_Entries(),
        query_manager=SimpleNamespace(pending=[], queries={}),
        store=SimpleNamespace(todo_items=[]),
    )


@pytest.fixture
def murdock(hass) -> SimpleNamespace:
    """Murdock's two actions, and who it takes the voice for."""
    state = SimpleNamespace(speaker="Anna", error=None, delay=0, asked=[], acts_for=[])

    async def who(call) -> dict:
        state.asked.append((dict(call.data), call.context.id))
        await asyncio.sleep(state.delay)
        if state.error:
            raise state.error
        return {"speaker": state.speaker, "resident": True}

    async def act_for(call) -> None:
        state.acts_for.append((call.data["speaker"], call.context.id))

    hass.services.async_register(
        "murdock", "who_is_speaking", who, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register("murdock", "act_for", act_for)
    return state


async def _call(tool_class, coordinator, context=None, **args) -> dict:
    llm_context = SimpleNamespace(device_id="kitchen", context=context or Context())
    result = await tool_class(coordinator).async_call(
        coordinator.hass, SimpleNamespace(tool_args=args), llm_context
    )
    return getattr(result, "data", result)


async def _remind(coordinator, text: str) -> str:
    done = await _call(RemindSelfTool, coordinator, when="+1h", instruction=text)
    return done["id"]


def _messages(listed: dict) -> list[str]:
    return [entry["message"] for entry in listed["scheduled"]]


async def test_a_reminder_keeps_who_ordered_it(coordinator, murdock) -> None:
    context = Context()
    done = await _call(
        RemindSelfTool, coordinator, context, when="+1h", instruction="Tee"
    )
    assert murdock.asked == [({"device_id": "kitchen"}, context.id)]
    payload = coordinator.scheduler.schedules[done["id"]].payload
    assert payload["context"] == {"person": "Anna"}


async def test_a_watch_keeps_who_ordered_it(hass, coordinator, murdock) -> None:
    await async_setup_component(hass, "homeassistant", {})
    hass.states.async_set("binary_sensor.door", "off", {"device_class": "door"})
    done = await _call(
        RemindWhenTool, coordinator, entity="binary_sensor.door", message="Müll"
    )
    assert done["success"] is True
    assert coordinator.watcher.active[0].payload["context"] == {"person": "Anna"}


async def test_nobody_else_hears_of_it(coordinator, murdock) -> None:
    await _remind(coordinator, "Geschenk für Ben")
    everybody = Schedule(scheduled_for=None, payload={"message": "Müll"})
    everybody.scheduled_for = coordinator.scheduler.pending[0].scheduled_for
    await coordinator.scheduler.async_add(everybody)
    assert _messages(await _call(ListPendingTool, coordinator)) == [
        "Geschenk für Ben",
        "Müll",
    ]
    murdock.speaker = "Ben"
    listed = await _call(ListPendingTool, coordinator)
    assert _messages(listed) == ["Müll"]
    assert "locked" not in listed


async def test_an_unsure_voice_is_told_that_something_is_locked(
    coordinator, murdock
) -> None:
    await _remind(coordinator, "Geschenk")
    for murdock.speaker, murdock.error in (
        (None, None),
        ("Anna", HomeAssistantError("offline")),
    ):
        listed = await _call(ListPendingTool, coordinator)
        assert _messages(listed) == [] and listed["locked"] == 1


async def test_only_the_owner_cancels_it(coordinator, murdock) -> None:
    number = await _remind(coordinator, "Geschenk")
    murdock.speaker = "Ben"
    assert (await _call(CancelTool, coordinator, id=number))["success"] is False
    assert coordinator.scheduler.schedules
    murdock.speaker = "Anna"
    assert (await _call(CancelTool, coordinator, id=number))["success"] is True
    assert not coordinator.scheduler.schedules


async def test_a_slow_answer_does_not_hold_up_the_conversation(
    hass, coordinator, murdock, monkeypatch
) -> None:
    monkeypatch.setattr(speaker_module, "_TIMEOUT_SECONDS", 0.01)
    murdock.delay = 5
    await _remind(coordinator, "Tee")
    assert "context" not in coordinator.scheduler.pending[0].payload


async def test_without_murdock_everything_is_as_before(coordinator) -> None:
    number = await _remind(coordinator, "Tee")
    assert "context" not in coordinator.scheduler.pending[0].payload
    # Also for what was ordered while Murdock was still there.
    coordinator.scheduler.pending[0].payload["context"] = {"person": "Anna"}
    listed = await _call(ListPendingTool, coordinator)
    assert _messages(listed) == ["Tee"] and "locked" not in listed
    assert (await _call(CancelTool, coordinator, id=number))["success"] is True


@pytest.fixture
def agent(hass) -> list:
    """Collect what a conversation agent is asked, and in which context."""
    asked: list = []

    async def process(call) -> dict:
        asked.append((call.data["text"], call.context.id))
        return {"response": {"speech": {"plain": {"speech": "OK"}}}}

    hass.services.async_register(
        "conversation", "process", process, supports_response=SupportsResponse.ONLY
    )
    return asked


async def _deliver(hass, context: dict) -> None:
    coordinator = SimpleNamespace(
        hass=hass,
        config={"p0_agent_id": "conversation.one", "enable_p0_verification": True},
        p0_allowed=lambda: True,
        note_internal=lambda result: None,
    )
    await InternalChannel().deliver(
        Notification(message="Sag Bescheid", priority=0, context=context), coordinator
    )


async def test_a_due_reminder_is_on_their_behalf(hass, murdock, agent) -> None:
    await _deliver(hass, {"person": "Anna", "task_context": "Tee zieht"})
    (name, context_id), = murdock.acts_for
    assert name == "Anna"
    # The self-check afterwards is part of the same errand.
    assert [asked_in for _, asked_in in agent] == [context_id, context_id]
    assert agent[0][0] == (
        f"{HEROLD_INTERNAL_PREFIX} Ordered by Anna, who is not talking to you now. "
        "Background from the earlier conversation: Tee zieht. "
        "Instruction: Sag Bescheid"
    )


async def test_a_reminder_of_nobody_stays_plain(hass, murdock, agent) -> None:
    await _deliver(hass, {})
    assert murdock.acts_for == []
    assert agent[0][0] == f"{HEROLD_INTERNAL_PREFIX} Sag Bescheid"


async def test_due_reminders_work_without_murdock(hass, agent) -> None:
    await _deliver(hass, {"person": "Anna"})
    assert "Ordered by Anna" in agent[0][0]
