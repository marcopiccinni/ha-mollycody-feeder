"""Switch: privacy mode for the feeder camera.

This model has no hardware privacy mode: DP 105 (basic_private) is ignored by
the firmware. So "privacy" is a software mode that:
  A) keeps the camera stream off (a flag honoured by the camera source), and
  B) turns off motion detection (DP 134) and the status LED (DP 101) on the
     device, so nothing records or blinks while privacy is on.
"""

from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import FeederConfigEntry, FeederRuntime
from .entity import FeederEntity
from .tuya_bridge import find_tuya_device

_LOGGER = logging.getLogger(__name__)

# Camera datapoints (see MAPPA DP CAMERA): motion_switch and basic_indicator.
DP_MOTION = 134
DP_LED = 101
CODE_MOTION = "motion_switch"
CODE_LED = "basic_indicator"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FeederConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    runtime = entry.runtime_data
    async_add_entities([PrivacySwitch(hass, runtime)])


class PrivacySwitch(FeederEntity, SwitchEntity, RestoreEntity):
    """Software privacy: stops the stream and silences motion + LED."""

    _attr_icon = "mdi:eye-off"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hass: HomeAssistant, runtime: FeederRuntime) -> None:
        super().__init__(runtime.explorer, "privacy")
        self.hass = hass
        self._runtime = runtime
        self._is_on = False

    @property
    def is_on(self) -> bool:
        return self._is_on

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:
            self._is_on = last.state == "on"
        self._runtime.explorer.privacy_on = self._is_on

    async def async_turn_on(self, **kwargs) -> None:
        await self._apply(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._apply(False)

    async def _apply(self, privacy: bool) -> None:
        # Part A: the camera source checks this flag and serves no video while on.
        self._runtime.explorer.privacy_on = privacy
        # Part B: device-side. privacy ON -> motion/LED off; OFF -> back on.
        target = not privacy
        errors: list[str] = []
        for dp, code in ((DP_MOTION, CODE_MOTION), (DP_LED, CODE_LED)):
            try:
                await self._write_dp(dp, code, target)
            except HomeAssistantError as err:
                errors.append(f"{code}: {err}")
        self._is_on = privacy
        self.async_write_ha_state()
        self._runtime.explorer.notify()
        if errors:
            raise HomeAssistantError("; ".join(errors))

    async def _write_dp(self, dp: int, code: str, value: bool) -> None:
        """Write a camera DP, preferring the local connection, else Tuya cloud."""
        local = self._runtime.local
        if local is not None and self._runtime.explorer.local_connected:
            local.set_dp(dp, value)
            return
        manager, _device = find_tuya_device(self.hass, self._runtime.explorer.device_id)
        api = getattr(manager, "customer_api", None) if manager is not None else None
        if api is None:
            raise HomeAssistantError("né connessione locale né API cloud Tuya disponibili")
        await self.hass.async_add_executor_job(
            api.post,
            f"/v1.1/m/thing/{self._runtime.explorer.device_id}/commands",
            None,
            {"commands": [{"code": code, "value": value}]},
        )
