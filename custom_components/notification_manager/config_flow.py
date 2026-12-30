"""Set up a stable name and bind it to a Companion notification action."""

from __future__ import annotations

import probatio as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import slugify

from .const import DEFAULT_LIMIT, DOMAIN, MAX_LIMIT, MOBILE_PREFIX


def _phones(hass) -> list[str]:
    return sorted(
        name
        for name in hass.services.async_services_for_domain("notify")
        if name.startswith(MOBILE_PREFIX)
    )


def _schema(phones, current=None, name=None):
    fields = {}
    if current is None:
        fields[vol.Required("name", default=name or "")] = str
    phone = current.get("phone") if current else None
    key = (
        vol.Required("phone", default=phone)
        if phone in phones
        else vol.Required("phone")
    )
    fields[key] = SelectSelector(
        SelectSelectorConfig(
            options=[{"label": "notify." + p, "value": p} for p in phones],
            mode=SelectSelectorMode.DROPDOWN,
        )
    )
    fields[
        vol.Required("limit", default=(current or {}).get("limit", DEFAULT_LIMIT))
    ] = NumberSelector(
        NumberSelectorConfig(min=1, max=MAX_LIMIT, step=1, mode=NumberSelectorMode.BOX)
    )
    return vol.Schema(fields)


def _errors(hass, values, own=None):
    errors = {}
    if values["phone"] not in _phones(hass):
        errors["phone"] = "unavailable"
    elif any(
        entry is not own and entry.options.get("phone") == values["phone"]
        for entry in hass.config_entries.async_entries(DOMAIN)
    ):
        errors["phone"] = "duplicate_phone"
    if not 1 <= values["limit"] <= MAX_LIMIT or int(values["limit"]) != values["limit"]:
        errors["limit"] = "bad_limit"
    return errors


def _options(values):
    return {"phone": values["phone"], "limit": int(values["limit"])}


class ManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Each entry is one logical destination."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ManagerOptionsFlow()

    async def async_step_user(self, user_input=None):
        phones = _phones(self.hass)
        if not phones:
            return self.async_abort(reason="no_phones")
        errors = {}
        name = ""
        if user_input is not None:
            errors = _errors(self.hass, user_input)
            name = user_input["name"].strip()
            key = slugify(name)
            if not key or len(name) > 60 or key.startswith(MOBILE_PREFIX):
                errors["name"] = "bad_name"
            if not errors:
                await self.async_set_unique_id(key)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name, data={"name": name}, options=_options(user_input)
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(phones, name=name),
            errors=errors,
        )


class ManagerOptionsFlow(config_entries.OptionsFlowWithReload):
    """Change the target phone or limit without replacing the entity."""

    async def async_step_init(self, user_input=None):
        phones = _phones(self.hass)
        if not phones:
            return self.async_abort(reason="no_phones")
        errors = {}
        if user_input is not None:
            errors = _errors(self.hass, user_input, self.config_entry)
            if not errors:
                return self.async_create_entry(title="", data=_options(user_input))
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(phones, self.config_entry.options),
            description_placeholders={"name": self.config_entry.data["name"]},
            errors=errors,
        )
