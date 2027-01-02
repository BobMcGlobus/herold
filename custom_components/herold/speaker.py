"""Who is talking, asked of Murdock where it is installed.

Murdock recognises voices. Herold uses that to remember who ordered a
reminder, and to read it back to nobody else. Both integrations only meet
through Murdock's actions, so Herold works the same as ever without it.

How sure a voice has to be is a setting in Murdock.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import llm

_LOGGER = logging.getLogger(__name__)

_MURDOCK = "murdock"
_WHO_IS_SPEAKING = "who_is_speaking"
_ACT_FOR = "act_for"

# Somebody is waiting for the answer.
_TIMEOUT_SECONDS = 2

# Where a payload's context names the person who ordered it.
ATTR_PERSON = "person"


@dataclass(frozen=True)
class Speaker:
    """Whoever is talking; without a name the voice is not known for sure."""

    name: str | None = None


async def async_who_is_speaking(
    hass: HomeAssistant, llm_context: llm.LLMContext
) -> Speaker | None:
    """Return the speaker, or None when there is no Murdock to tell."""
    if not hass.services.has_service(_MURDOCK, _WHO_IS_SPEAKING):
        return None
    device_id = llm_context.device_id
    try:
        async with asyncio.timeout(_TIMEOUT_SECONDS):
            found = await hass.services.async_call(
                _MURDOCK,
                _WHO_IS_SPEAKING,
                {"device_id": device_id} if device_id else {},
                blocking=True,
                return_response=True,
                context=llm_context.context,
            )
    except (HomeAssistantError, TimeoutError) as err:
        # Not knowing is the safe side: nobody hears what is not theirs.
        _LOGGER.warning("Murdock did not say who is talking: %s", err or "timeout")
        return Speaker()
    return Speaker(name=(found or {}).get("speaker") or None)


def person_of(payload: dict[str, Any]) -> str | None:
    """Return who ordered a schedule or watch, if that is known."""
    return (payload.get("context") or {}).get(ATTR_PERSON)


def may_hear(payload: dict[str, Any], speaker: Speaker | None) -> bool:
    """Return True if an entry may be read to whoever is talking.

    What nobody in particular ordered is for everybody, and without Murdock
    there is no telling people apart.
    """
    person = person_of(payload)
    return person is None or speaker is None or speaker.name == person


async def async_context_for(hass: HomeAssistant, person: str | None) -> Context | None:
    """Return a context in which a conversation is on this person's behalf.

    An agent that talks in it can use what it knows about them, although
    nobody is there. None when that is not possible, and not needed either.
    """
    if not person or not hass.services.has_service(_MURDOCK, _ACT_FOR):
        return None
    context = Context()
    try:
        await hass.services.async_call(
            _MURDOCK, _ACT_FOR, {"speaker": person}, blocking=True, context=context
        )
    except HomeAssistantError as err:
        _LOGGER.warning("Murdock did not take the name: %s", err)
        return None
    return context
