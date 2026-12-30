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

from .categories import GENERAL, allocated, normalize
from .const import DEFAULT_LIMIT, DOMAIN, MAX_LIMIT, MOBILE_PREFIX


def _phones(hass) -> list[str]:
    return sorted(
        name
        for name in hass.services.async_services_for_domain("notify")
        if name.startswith(MOBILE_PREFIX)
    )


def _valid_limit(value, minimum):
    return minimum <= value <= MAX_LIMIT and int(value) == value


def _number(minimum):
    return NumberSelector(
        NumberSelectorConfig(
            min=minimum, max=MAX_LIMIT, step=1, mode=NumberSelectorMode.BOX
        )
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
    if not _valid_limit(values["limit"], 1):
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
                    title=name,
                    data={"name": name},
                    options=normalize(_options(user_input)),
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(phones, name=name),
            errors=errors,
        )


class ManagerOptionsFlow(config_entries.OptionsFlowWithReload):
    """One edit at a time. The key stays stable when a category is renamed."""

    _selected: str = ""

    @property
    def settings(self):
        return normalize(self.config_entry.options)

    def _save(self, options):
        return self.async_create_entry(title="", data=options)

    async def async_step_init(self, user_input=None):
        opts = self.settings
        menu = ["destination", "add"]
        if opts["categories"]:
            menu.extend(["select", "delete"])
        return self.async_show_menu(
            step_id="init",
            menu_options=menu,
            description_placeholders={
                "name": self.config_entry.data["name"],
                "used": str(allocated(opts)),
                "total": str(opts["total_limit"]),
                "general": str(opts["limit"]),
            },
        )

    async def async_step_destination(self, user_input=None):
        phones = _phones(self.hass)
        if not phones:
            return self.async_abort(reason="no_phones")
        opts = self.settings
        errors = {}
        if user_input is not None:
            errors = _errors(self.hass, user_input, self.config_entry)
            total = user_input["total_limit"]
            if not _valid_limit(total, 1):
                errors["total_limit"] = "bad_limit"
            if not errors:
                opts.update(
                    _options(user_input),
                    total_limit=int(total),
                    channel=user_input.get("channel", "").strip(),
                )
                if allocated(opts) <= opts["total_limit"]:
                    return self._save(opts)
                errors["total_limit"] = "over_budget"
        values = user_input if user_input is not None else opts
        fields = dict(_schema(phones, values).schema)
        fields[vol.Required("total_limit", default=values["total_limit"])] = _number(1)
        fields[vol.Optional("channel", default=values.get("channel", ""))] = str
        return self.async_show_form(
            step_id="destination",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={"reserved": str(allocated(opts) - opts["limit"])},
        )

    def _pick(self, step):
        categories = self.settings["categories"]
        choices = [
            {
                "value": key,
                "label": f"{item['name']}  ·  {key}  ·  "
                + ("OFF" if not item["enabled"] else str(item["limit"] or "∞")),
            }
            for key, item in categories.items()
        ]
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(
                {
                    vol.Required("category"): SelectSelector(
                        SelectSelectorConfig(
                            options=choices, mode=SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def async_step_select(self, user_input=None):
        if user_input is None:
            return self._pick("select")
        self._selected = user_input["category"]
        return await self.async_step_edit()

    async def async_step_add(self, user_input=None):
        return self._category_form("add", user_input)

    async def async_step_edit(self, user_input=None):
        return self._category_form("edit", user_input)

    def _category_form(self, step, user_input):
        opts = self.settings
        cats = opts["categories"]
        adding = step == "add"
        current = None if adding else cats.get(self._selected)
        if not adding and current is None:
            return self.async_abort(reason="category_missing")
        free = opts["total_limit"] - allocated(opts)
        if current and current["enabled"]:
            free += current["limit"]
        errors = {}
        if user_input is not None:
            name = user_input["name"].strip()
            key = slugify(name) if adding else self._selected
            size = user_input["limit"]
            if not slugify(name) or len(name) > 60 or not key or len(key) > 60:
                errors["name"] = "bad_category"
            elif (
                (adding and (key in cats or key == GENERAL))
                or slugify(name) == GENERAL
                or any(
                    other != key and slugify(name) in (other, slugify(item["name"]))
                    for other, item in cats.items()
                )
            ):
                errors["name"] = "duplicate_category"
            if not _valid_limit(size, 0):
                errors["limit"] = "bad_category_limit"
            elif user_input["enabled"] and size > free:
                errors["limit"] = "over_budget"
            if not errors:
                cats[key] = {
                    "name": name,
                    "limit": int(size),
                    "enabled": user_input["enabled"],
                    "channel": user_input.get("channel", "").strip(),
                }
                return self._save(opts)
        values = user_input if user_input is not None else current or {}
        schema = {
            vol.Required("name", default=values.get("name", "")): str,
            vol.Required(
                "limit", default=values.get("limit", min(DEFAULT_LIMIT, max(1, free)))
            ): _number(0),
            vol.Required("enabled", default=values.get("enabled", True)): bool,
            vol.Optional("channel", default=values.get("channel", "")): str,
        }
        hints = {"free": str(free)}
        if not adding:
            hints["key"] = self._selected
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders=hints,
        )

    async def async_step_delete(self, user_input=None):
        if user_input is None:
            return self._pick("delete")
        self._selected = user_input["category"]
        return await self.async_step_confirm_delete()

    async def async_step_confirm_delete(self, user_input=None):
        opts = self.settings
        item = opts["categories"].get(self._selected)
        if item is None:
            return self.async_abort(reason="category_missing")
        if user_input is not None:
            if user_input["confirm"]:
                del opts["categories"][self._selected]
                return self._save(opts)
            return self.async_abort(reason="cancelled")
        return self.async_show_form(
            step_id="confirm_delete",
            data_schema=vol.Schema({vol.Required("confirm", default=False): bool}),
            description_placeholders={"key": self._selected, "name": item["name"]},
        )
