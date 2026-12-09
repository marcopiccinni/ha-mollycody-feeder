"""Config flow: pick the feeder among the devices of the Tuya integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CONF_DEVICE_ID, CONF_HOST, DOMAIN
from .tuya_bridge import iter_tuya_devices

FEEDER_HINTS = ("feed", "pet", "m&c", "molly")


class MollyCodyFeederConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        devices: dict[str, str] = {}
        for device in iter_tuya_devices(self.hass):
            name = getattr(device, "name", device.id)
            product = getattr(device, "product_name", "") or ""
            devices[device.id] = f"{name} ({product})" if product else name

        if not devices:
            return self.async_abort(reason="no_tuya_devices")

        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID]
            await self.async_set_unique_id(device_id)
            self._abort_if_unique_id_configured()
            host = (user_input.get(CONF_HOST) or "").strip()
            return self.async_create_entry(
                title=devices.get(device_id, device_id),
                data={CONF_DEVICE_ID: device_id, CONF_HOST: host},
            )

        # Feeders first.
        def _is_feeder(item: tuple[str, str]) -> bool:
            return any(hint in item[1].lower() for hint in FEEDER_HINTS)

        ordered = dict(sorted(devices.items(), key=lambda item: not _is_feeder(item)))
        default = next(iter(ordered))

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID, default=default): vol.In(ordered),
                    vol.Optional(CONF_HOST, default=""): str,
                }
            ),
        )
