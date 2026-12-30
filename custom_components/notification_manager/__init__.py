"""Stable Home Assistant destinations for Companion notifications."""

from __future__ import annotations

import probatio as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service
from homeassistant.helpers.storage import Store

from .categories import normalize
from .const import DOMAIN
from .rotation import Rotation

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.NOTIFY]


def _store(hass: HomeAssistant, entry: ConfigEntry) -> Store:
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", atomic_writes=True)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Expose the rich notification action in the automation editor."""
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        "send",
        entity_domain=Platform.NOTIFY,
        schema={
            vol.Required("message"): cv.string,
            vol.Optional("category"): cv.string,
            vol.Optional("category_by_target"): {cv.entity_id: cv.string},
            vol.Optional("title"): cv.string,
            vol.Optional("data"): dict,
            vol.Optional("bypass", default=False): cv.boolean,
        },
        func="async_send_managed",
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = _store(hass, entry)
    options = normalize(entry.options)
    entry.runtime_data = Rotation(
        entry.entry_id,
        options["limit"],
        await store.async_load(),
        store.async_save,
        categories=options["categories"],
        general_channel=options.get("channel", ""),
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await _store(hass, entry).async_remove()
