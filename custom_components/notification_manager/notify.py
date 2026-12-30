"""One stable notify entity per Companion destination."""

from __future__ import annotations

from typing import Any

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import slugify

from .categories import GENERAL, allocated, normalize
from .const import DOMAIN, MOBILE_PREFIX
from .rotation import CategoryError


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
        self._settings = normalize(entry.options)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "destination": "notify." + self._phone,
            "limit": self._rotation.limit,
            "next_slot": self._rotation.cursor + 1,
            "total_limit": self._settings["total_limit"],
            "allocated_slots": allocated(self._settings),
            "categories": {
                key: {
                    **item,
                    "next_slot": self._rotation.cursors[key] + 1
                    if item["enabled"] and item["limit"]
                    else None,
                }
                for key, item in self._rotation.categories.items()
            },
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
        category: str = "",
        category_by_target: dict[str, str] | None = None,
    ) -> None:
        """Preserve platform-specific options and optional explicit bypass."""
        category = (category_by_target or {}).get(self.entity_id) or category
        key = slugify(category.strip() or GENERAL)
        try:
            if not key:
                raise CategoryError("category_unknown")
            await self._rotation.send(
                self._deliver,
                message,
                title,
                data,
                bypass,
                category="" if key == GENERAL else key,
            )
        except CategoryError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key=str(err),
                translation_placeholders={
                    "category": category,
                    "destination": self.entity_id,
                },
            ) from err
        if hasattr(self, "_async_record_notification"):
            self._async_record_notification()
        else:
            self.async_write_ha_state()
