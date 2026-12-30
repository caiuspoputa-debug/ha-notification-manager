"""One stable notify entity per Companion destination."""

from __future__ import annotations

from typing import Any

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN, MOBILE_PREFIX


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities
) -> None:
    async_add_entities([ManagedNotification(entry)])


class ManagedNotification(NotifyEntity):
    """Offer both the standard text action and a rich Companion action."""

    _attr_supported_features = NotifyEntityFeature.TITLE
    _attr_icon = "mdi:bell-badge-outline"
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = entry.entry_id
        self._attr_name = entry.data["name"]
        self._phone = entry.options["phone"]
        self._rotation = entry.runtime_data

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "destination": "notify." + self._phone,
            "limit": self._rotation.limit,
            "next_slot": self._rotation.cursor + 1,
        }

    async def _deliver(self, payload: dict[str, Any]) -> None:
        if not self._phone.startswith(
            MOBILE_PREFIX
        ) or not self.hass.services.has_service("notify", self._phone):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="phone_unavailable",
                translation_placeholders={"phone": "notify." + self._phone},
            )
        await self.hass.services.async_call(
            "notify", self._phone, payload, blocking=True, context=self._context
        )

    async def async_send_message(
        self, message: str, title: str | None = None, **kwargs: Any
    ) -> None:
        """Home Assistant records the timestamp for notify.send_message."""
        await self._rotation.send(self._deliver, message, title, kwargs.get("data"))

    async def async_send_managed(
        self,
        message: str,
        title: str | None = None,
        data: dict | None = None,
        bypass: bool = False,
    ) -> None:
        """Preserve platform-specific options and optional explicit bypass."""
        await self._rotation.send(self._deliver, message, title, data, bypass)
        if hasattr(self, "_async_record_notification"):
            self._async_record_notification()
        else:
            self.async_write_ha_state()
