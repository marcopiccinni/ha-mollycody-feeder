"""Feeder features: feed button/action, portions, meal sensors, feed event."""

from __future__ import annotations

import asyncio

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.mollycody_feeder.const import DOMAIN
from custom_components.mollycody_feeder.feeder import decode_feed_report

from .conftest import DEVICE_ID

P = "m_c_smart_feeder_6l_camera"


async def _wait_for(predicate, timeout: float = 5.0) -> None:
    for _ in range(int(timeout / 0.05)):
        if predicate():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("condition not met")


def test_decode_feed_report() -> None:
    scheduled = decode_feed_report(512)
    assert (scheduled.source, scheduled.portions, scheduled.result) == ("schedule", 2, 0)
    button = decode_feed_report(196864)
    assert (button.source, button.portions, button.result) == ("button", 1, 0)
    assert decode_feed_report("x") is None


async def test_feeder(hass: HomeAssistant, fake_tuya, fake_tinytuya) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"device_id": DEVICE_ID, "host": ""})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    button = f"button.{P}_feed"
    portions = f"number.{P}_portions"
    event = f"event.{P}_meal_dispensed"
    meal_portions = f"sensor.{P}_last_meal_portions"
    meal_source = f"sensor.{P}_last_meal_source"
    last_feed = f"sensor.{P}_last_feed"

    await _wait_for(lambda: hass.states.get(button).state != "unavailable")
    # Startup status: last meal was the 2-portion schedule; no fake event.
    assert hass.states.get(meal_portions).state == "2"
    assert hass.states.get(meal_source).state == "schedule"
    assert hass.states.get(event).state == "unknown"
    assert hass.states.get(last_feed).state == "unknown"
    assert hass.states.get(portions).attributes["max"] == 10

    # Physical button pushed: local push + duplicate cloud report -> one event.
    fake_tinytuya.pushes.append({"201": 1, "206": 196864})
    await _wait_for(lambda: hass.states.get(event).state != "unknown")
    first_event = hass.states.get(event).state
    assert hass.states.get(event).attributes["portions"] == 1
    assert hass.states.get(event).attributes["source"] == "button"
    assert hass.states.get(meal_source).state == "button"
    assert hass.states.get(last_feed).state != "unknown"
    fake_tuya.mq.emit(
        {"protocol": 4, "data": {"devId": DEVICE_ID, "status": [{"206": 196864}]}}
    )
    await asyncio.sleep(0.3)
    assert hass.states.get(event).state == first_event

    device = fake_tinytuya.instances[-1]

    # Feed button uses the Portions value.
    await hass.services.async_call(
        "number", "set_value", {"entity_id": portions, "value": 3}, blocking=True
    )
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    await _wait_for(lambda: device.sent == [(201, 3)])

    # Action for automations, clamped to the feeder maximum.
    await hass.services.async_call(DOMAIN, "feed", {"portions": 2}, blocking=True)
    await hass.services.async_call(DOMAIN, "feed", {"portions": 40}, blocking=True)
    await hass.services.async_call(DOMAIN, "feed", {}, blocking=True)
    await _wait_for(lambda: device.sent == [(201, 3), (201, 2), (201, 10), (201, 3)])

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_automation_feed_and_ha_source(
    hass: HomeAssistant, fake_tuya, fake_tinytuya
) -> None:
    """A real HA automation feeds; the resulting meal is labelled Home Assistant."""
    from homeassistant.setup import async_setup_component

    entry = MockConfigEntry(domain=DOMAIN, data={"device_id": DEVICE_ID, "host": ""})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _wait_for(lambda: hass.states.get(f"button.{P}_feed").state != "unavailable")

    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "alias": "Colazione",
                    "triggers": [{"trigger": "event", "event_type": "test_breakfast"}],
                    "actions": [
                        {"action": "mollycody_feeder.feed", "data": {"portions": 2}}
                    ],
                },
                {
                    "alias": "Dopo il pasto",
                    "triggers": [
                        {"trigger": "state", "entity_id": f"event.{P}_meal_dispensed"}
                    ],
                    "actions": [{"event": "meal_seen", "event_data": {}}],
                },
            ]
        },
    )
    seen: list = []
    hass.bus.async_listen("meal_seen", lambda event: seen.append(event))

    hass.bus.async_fire("test_breakfast")
    device = fake_tinytuya.instances[-1]
    await _wait_for(lambda: device.sent == [(201, 2)])

    # Feeder confirms a remote feed (source code 1, 2 portions).
    fake_tinytuya.pushes.append({"201": 2, "206": (1 << 16) | (2 << 8)})
    await _wait_for(lambda: hass.states.get(f"sensor.{P}_last_meal_source").state == "home_assistant")
    assert hass.states.get(f"event.{P}_meal_dispensed").attributes["source"] == "home_assistant"
    await _wait_for(lambda: len(seen) == 1)

    # Camera picture payload: kept for diagnostics, not shown as last change.
    picture = "eyJ2IjoiNC4wIiwiYnVja2V0Ijoi" + "A" * 400
    fake_tuya.mq.emit({"protocol": 4, "data": {"devId": DEVICE_ID, "status": [{"212": picture}]}})
    await asyncio.sleep(0.2)
    assert "212" not in hass.states.get(f"sensor.{P}_last_datapoint_change").state
    assert entry.runtime_data.explorer.media_latest["212"]["value"] == picture

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def test_stale_commands_are_dropped() -> None:
    import time
    from types import SimpleNamespace

    from custom_components.mollycody_feeder.local import COMMAND_TTL, LocalWorker

    explorer = SimpleNamespace(device_id="x", last_command=None)
    worker = LocalWorker(explorer, "key", None)
    worker._commands.put((201, 1, time.monotonic() - COMMAND_TTL - 1))
    worker._commands.put((201, 3, time.monotonic()))
    sent: list = []
    worker._drain_commands(SimpleNamespace(set_value=lambda dp, v, nowait=True: sent.append((dp, v))))
    assert sent == [(201, 3)]
