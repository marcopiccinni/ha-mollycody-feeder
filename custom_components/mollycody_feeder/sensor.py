"""Sensors: raw datapoints (local and cloud) and last change."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FeederConfigEntry
from .entity import FeederEntity
from .explorer import short, short_dict

LAST_CHANGES_IN_ATTRIBUTES = 20


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FeederConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    explorer = entry.runtime_data.explorer
    async_add_entities(
        [
            RawDps(explorer, "local_dps", local=True),
            RawDps(explorer, "cloud_dps", local=False),
            LastChange(explorer, "last_change"),
        ]
    )


class RawDps(FeederEntity, SensorEntity):
    """Number of known datapoints; values in the attributes."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, explorer, key: str, *, local: bool) -> None:
        super().__init__(explorer, key)
        self._local = local

    @property
    def _dps(self) -> dict[str, Any]:
        return self._explorer.local_dps if self._local else self._explorer.cloud_dps

    @property
    def native_value(self) -> int:
        return len(self._dps)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"dps": short_dict(dict(self._dps))}


class LastChange(FeederEntity, SensorEntity):
    """Last datapoint change, e.g. 'cloud dp 15: 0 -> 1'."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        change = self._explorer.last_change
        if change is None:
            return None
        text = f"{change['source']} dp {change['dp']}: {change['old']} -> {change['new']}"
        return str(short(text))[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        changes = list(self._explorer.changes)[-LAST_CHANGES_IN_ATTRIBUTES:]
        return {"recent_changes": changes, "last_command": self._explorer.last_command}
