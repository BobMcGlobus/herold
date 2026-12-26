"""What Herold sends to telegram_bot must be what telegram_bot accepts."""

from types import SimpleNamespace

from homeassistant.exceptions import HomeAssistantError
import pytest
import voluptuous as vol

from custom_components.herold.channels.telegram import TelegramChannel
from custom_components.herold.const import (
    CONF_TELEGRAM_CHAT_ID,
    QUERY_MODE_CHOICE,
    QUERY_MODE_OPEN,
    QUERY_MODE_YESNO,
)
from custom_components.herold.models import Notification, Query


@pytest.fixture
def coordinator(hass) -> SimpleNamespace:
    return SimpleNamespace(hass=hass, config={CONF_TELEGRAM_CHAT_ID: "42"})


async def test_every_message_goes_to_the_chat_id(hass, coordinator) -> None:
    """``target`` is deprecated and on its way out of Home Assistant."""
    sent: list[dict] = []

    async def _send(call):
        sent.append(dict(call.data))

    hass.services.async_register(
        "telegram_bot",
        "send_message",
        _send,
        vol.Schema(
            {
                vol.Required("message"): str,
                vol.Required("chat_id"): int,
                vol.Optional("inline_keyboard"): [str],
            }
        ),
    )
    channel = TelegramChannel()
    await channel.deliver(Notification(message="Hallo", priority=2), coordinator)
    for mode, choices in (
        (QUERY_MODE_YESNO, None),
        (QUERY_MODE_CHOICE, ["A", "B"]),
        (QUERY_MODE_OPEN, None),
    ):
        await channel.deliver_query(
            Query(question="Kaffee?", mode=mode, choices=choices), coordinator
        )
    assert [message["chat_id"] for message in sent] == [42] * 4


async def test_a_rejected_message_reaches_the_fallbacks(
    hass, coordinator
) -> None:
    """A schema error is no HomeAssistantError and used to escape them all."""

    async def _send(call):
        raise AssertionError("never gets here")

    hass.services.async_register(
        "telegram_bot", "send_message", _send, vol.Schema({"text": str})
    )
    with pytest.raises(HomeAssistantError):
        await TelegramChannel().deliver(
            Notification(message="Hallo", priority=2), coordinator
        )
