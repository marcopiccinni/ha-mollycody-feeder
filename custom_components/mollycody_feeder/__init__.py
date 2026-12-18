"""Molly&Cody Smart Feeder (Tuya) - local feeder control for Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .cloud import CloudTap
from .const import (
    ATTR_CODE,
    ATTR_CONFIG_ENTRY_ID,
    ATTR_DP,
    ATTR_PORTIONS,
    ATTR_VALUE,
    CONF_DEVICE_ID,
    CONF_HOST,
    DOMAIN,
    SERVICE_FEED,
    SERVICE_SEND_CLOUD_COMMAND,
    SERVICE_SET_LOCAL_DP,
)
from .explorer import FeederExplorer
from .feeder import Feeder
from .local import LocalWorker
from .tuya_bridge import find_tuya_device

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class FeederRuntime:
    """Runtime objects of a config entry."""

    explorer: FeederExplorer
    feeder: Feeder
    cloud: CloudTap
    local: LocalWorker | None


type FeederConfigEntry = ConfigEntry[FeederRuntime]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services (usable from automations and scripts)."""

    def _entry(call: ServiceCall) -> FeederConfigEntry:
        entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
        entries = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
            and (entry_id is None or entry.entry_id == entry_id)
        ]
        if not entries:
            raise ServiceValidationError("Nessun feeder Molly&Cody configurato/caricato")
        return entries[0]

    async def feed(call: ServiceCall) -> dict[str, Any]:
        runtime = _entry(call).runtime_data
        portions = call.data.get(ATTR_PORTIONS) or runtime.feeder.portions_setting
        try:
            sent = await runtime.feeder.async_feed(portions)
        except RuntimeError as err:
            raise ServiceValidationError(str(err)) from err
        return {"portions": sent}

    hass.services.async_register(
        DOMAIN,
        SERVICE_FEED,
        feed,
        schema=vol.Schema(
            {
                vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
                vol.Optional(ATTR_PORTIONS): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def set_local_dp(call: ServiceCall) -> None:
        runtime = _entry(call).runtime_data
        if runtime.local is None or not runtime.explorer.local_connected:
            raise ServiceValidationError(
                f"Connessione locale non attiva: {runtime.explorer.local_error}"
            )
        runtime.local.set_dp(call.data[ATTR_DP], call.data[ATTR_VALUE])

    async def send_cloud_command(call: ServiceCall) -> dict[str, Any]:
        runtime = _entry(call).runtime_data
        manager, _device = find_tuya_device(hass, runtime.explorer.device_id)
        if manager is None:
            raise ServiceValidationError("Integrazione Tuya non disponibile")
        commands = [{"code": str(call.data[ATTR_CODE]), "value": call.data[ATTR_VALUE]}]
        api = getattr(manager, "customer_api", None)
        if api is None:
            raise ServiceValidationError("API cloud Tuya non disponibile")
        result = await hass.async_add_executor_job(
            api.post,
            f"/v1.1/m/thing/{runtime.explorer.device_id}/commands",
            None,
            {"commands": commands},
        )
        runtime.explorer.last_command = {
            "type": "cloud",
            "commands": commands,
            "result": result,
        }
        runtime.explorer.notify()
        return {"result": result}

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_LOCAL_DP,
        set_local_dp,
        schema=vol.Schema(
            {
                vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
                vol.Required(ATTR_DP): vol.All(vol.Coerce(int), vol.Range(min=1, max=255)),
                vol.Required(ATTR_VALUE): object,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_CLOUD_COMMAND,
        send_cloud_command,
        schema=vol.Schema(
            {
                vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
                vol.Required(ATTR_CODE): cv.string,
                vol.Required(ATTR_VALUE): object,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FeederConfigEntry) -> bool:
    """Set up the feeder from a config entry."""
    device_id: str = entry.data[CONF_DEVICE_ID]
    _manager, device = find_tuya_device(hass, device_id)
    if device is None:
        raise ConfigEntryNotReady(
            "Il feeder non è (ancora) disponibile nell'integrazione Tuya ufficiale"
        )

    explorer = FeederExplorer(hass, device_id, getattr(device, "name", device_id))
    explorer.device_info = {
        "product_id": getattr(device, "product_id", None),
        "product_name": getattr(device, "product_name", None),
        "category": getattr(device, "category", None),
        "support_local": getattr(device, "support_local", None),
        "local_strategy_dp_ids": sorted(
            str(dp) for dp in (getattr(device, "local_strategy", None) or {})
        ),
        "cloud_status_codes": sorted((getattr(device, "status", None) or {}).keys()),
        "local_key_available": bool(getattr(device, "local_key", None)),
        "manual_host": entry.data.get(CONF_HOST) or None,
    }

    feeder = Feeder(hass, explorer)
    cloud = CloudTap(hass, explorer)
    cloud.start()

    local: LocalWorker | None = None
    local_key = getattr(device, "local_key", None)
    if local_key:
        local = LocalWorker(explorer, local_key, entry.data.get(CONF_HOST))
        feeder.attach_local(local)
        local.start()
    else:
        explorer.local_error = "la local key non è fornita dall'integrazione Tuya"

    entry.runtime_data = FeederRuntime(
        explorer=explorer, feeder=feeder, cloud=cloud, local=local
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FeederConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        runtime = entry.runtime_data
        runtime.cloud.stop()
        if runtime.local is not None:
            runtime.local.stop()
            await hass.async_add_executor_job(runtime.local.join, 10)
    return unloaded
