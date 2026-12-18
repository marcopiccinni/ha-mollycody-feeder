"""Privacy switch: software privacy (stream flag + motion/LED off)."""

from __future__ import annotations

import asyncio

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

from custom_components.mollycody_feeder.const import DOMAIN

from .conftest import DEVICE_ID

P = "m_c_smart_feeder_6l_camera"


async def _wait_for(predicate, timeout: float = 5.0) -> None:
    for _ in range(int(timeout / 0.05)):
        if predicate():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("condition not met")


async def test_privacy_switch(hass: HomeAssistant, fake_tuya, fake_tinytuya) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"device_id": DEVICE_ID, "host": ""})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    switch = f"switch.{P}_privacy"
    connection = f"binary_sensor.{P}_local_connection"
    explorer = entry.runtime_data.explorer

    # The switch exists and starts off.
    assert hass.states.get(switch).state == "off"
    assert explorer.privacy_on is False
    # Wait for the local connection so DP writes go over LAN (not cloud).
    await _wait_for(lambda: hass.states.get(connection).state == "on")
    device = fake_tinytuya.instances[-1]

    # Privacy ON: stream flag set, motion (134) + LED (101) turned off.
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch}, blocking=True
    )
    await _wait_for(lambda: (134, False) in device.sent and (101, False) in device.sent)
    assert hass.states.get(switch).state == "on"
    assert explorer.privacy_on is True

    # Privacy OFF: motion + LED back on, flag cleared.
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch}, blocking=True
    )
    await _wait_for(lambda: (134, True) in device.sent and (101, True) in device.sent)
    assert hass.states.get(switch).state == "off"
    assert explorer.privacy_on is False

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
