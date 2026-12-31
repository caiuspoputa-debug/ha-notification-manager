"""Set up a stable name and bind it to a Companion notification action."""

from __future__ import annotations

import asyncio
import logging

import probatio as vol
from aiohttp import ClientError
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import slugify

from . import automation_edit
from .associations import AssociationError, Group
from .categories import GENERAL, allocated, normalize
from .channels import ChannelChange, changes, channel_id
from .const import DEFAULT_LIMIT, DOMAIN, MAX_LIMIT, MOBILE_PREFIX

_LOGGER = logging.getLogger(__name__)


def _registration(hass, phone):
    """Resolve the actual notify target, never guess an OS from the phone's name."""
    app = hass.data.get("mobile_app", {})
    targets = getattr(app.get("notify"), "registered_targets", None) or {}
    if phone in targets:
        return app.get("config_entries", {}).get(targets[phone])
    # Fallback for older versions and unavailable notify services.
    matches = [
        entry
        for entry in hass.config_entries.async_entries("mobile_app")
        if entry.data.get("device_name")
        and slugify(MOBILE_PREFIX + entry.data["device_name"]) == phone
    ]
    return matches[0] if len(matches) == 1 else None


def _android_id(hass, phone):
    entry = _registration(hass, phone)
    if entry and str(entry.data.get("os_name", "")).lower() == "android":
        return entry.entry_id
    return None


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


class ManagerOptionsFlow(config_entries.OptionsFlow):
    """Commit each explicit save. The menu stays open until Finish."""

    _selected: str = ""
    _routes: list[Group]
    _route: Group
    _snapshot: dict
    _pending: list[ChannelChange]
    _phone_id: str | None = None

    def __init__(self):
        super().__init__()
        self._pending = []

    @property
    def settings(self):
        return normalize(self.config_entry.options)

    async def async_step_init(self, user_input=None):
        return self._menu()

    def _menu(self, repeat="", status=""):
        opts = self.settings
        menu = ["automations", "destination", "add"]
        if opts["categories"]:
            menu.extend(["select", "delete"])
        if repeat in menu:
            menu.remove(repeat)
            menu.insert(0, repeat)
        if self._pending:
            menu.insert(0, "retry")
            status = "⚠ Android · " + ", ".join(c.channel for c in self._pending)
        menu.append("finish")
        return self.async_show_menu(
            step_id="init",
            menu_options=menu,
            description_placeholders={
                "name": self.config_entry.data["name"],
                "used": str(allocated(opts)),
                "total": str(opts["total_limit"]),
                "general": str(opts["limit"]),
                "status": status,
            },
        )

    async def async_step_finish(self, user_input=None):
        # HA receives the live settings, not a stale copy from the first screen.
        return self.async_create_entry(title="", data=dict(self.config_entry.options))

    async def _send_pending(self):
        phone = self.settings["phone"]
        while self._pending:
            if not self._pending[0].applicable(self.settings):
                self._pending.pop(0)
                continue
            if (
                not self._phone_id
                or not phone.startswith(MOBILE_PREFIX)
                or _android_id(self.hass, phone) != self._phone_id
                or not self.hass.services.has_service("notify", phone)
            ):
                return
            try:
                async with asyncio.timeout(10):
                    await self.hass.services.async_call(
                        "notify",
                        phone,
                        self._pending[0].payload(self.hass.config.language),
                        blocking=True,
                    )
            except (HomeAssistantError, ClientError, OSError, ValueError) as err:
                _LOGGER.warning(
                    "Android channel sync failed for notify.%s (%s)",
                    phone,
                    type(err).__name__,
                )
                return
            self._pending.pop(0)

    async def async_step_retry(self, user_input=None):
        async with self._edit_lock():
            if self.settings != self._snapshot:
                return self.async_abort(reason="changed")
            await self._send_pending()
        return self._menu(status="✓ Android")

    def _edit_lock(self):
        return self.hass.data.setdefault(DOMAIN + ".options_lock", asyncio.Lock())

    async def _save(self, options, repeat):
        entry = self.config_entry
        async with self._edit_lock():
            before = self.settings
            if self._snapshot != before:
                return self.async_abort(reason="changed")
            if options == before:
                return self._menu(repeat, "✓")
            old_options = dict(entry.options)
            loaded = entry.state == config_entries.ConfigEntryState.LOADED
            self.hass.config_entries.async_update_entry(entry, options=options)
            try:
                applied = not loaded or await self.hass.config_entries.async_reload(
                    entry.entry_id
                )
            except Exception:
                _LOGGER.exception("Cannot reload notification manager settings")
                applied = False
            if not applied:
                self.hass.config_entries.async_update_entry(entry, options=old_options)
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_abort(reason="not_loaded")
            self._snapshot = self.settings
            phone = options["phone"]
            phone_id = _android_id(self.hass, phone)
            if phone_id != self._phone_id or phone != before["phone"]:
                self._pending.clear()
            self._phone_id = phone_id
            if phone_id:
                # Pending work is local to this session. Undoing a change
                # supersedes its pending command before another attempt.
                delta = changes(before, options)
                changed_ids = {channel_id(c.channel) for c in delta}
                self._pending = [
                    c for c in self._pending if channel_id(c.channel) not in changed_ids
                ]
                self._pending.extend(delta)
                self._pending.sort(key=lambda c: c.remove)
                await self._send_pending()
        return self._menu(repeat, "✓")

    def _category_label(self, code):
        if code == GENERAL:
            return "Generale"
        if "{{" in code or "{%" in code:
            return "ƒ YAML"
        item = self.settings["categories"].get(code)
        if not item:
            return f"⚠ {code}"
        return ("" if item["enabled"] else "OFF · ") + item["name"]

    def _route_label(self, route):
        label = self._category_label(route.category)
        marker = "⚪ " if route.category == GENERAL else ""
        if route.channel and "{" not in route.channel:
            label += " · " + route.channel
        if len(route.paths) > 1:
            label += f" ×{len(route.paths)}"
        return f"{marker}{label} — {route.name}"

    async def async_step_automations(self, user_input=None):
        if user_input is not None:
            key = user_input["automation"]
            if key not in {str(n) for n in range(len(self._routes))}:
                return self.async_abort(reason="changed")
            self._route = self._routes[int(key)]
            return await self.async_step_assign()
        self._snapshot = self.settings
        try:
            self._routes = await automation_edit.async_groups(
                self.hass, self.config_entry
            )
        except AssociationError as err:
            return self.async_abort(reason=str(err))
        if not self._routes:
            return self.async_abort(reason="no_automations")
        labels = [self._route_label(route) for route in self._routes]
        choices = [
            {
                "value": str(n),
                "label": label
                if labels.count(label) == 1
                else f"{label} · {self._routes[n].uid} / {n + 1}",
            }
            for n, label in enumerate(labels)
        ]
        return self.async_show_form(
            step_id="automations",
            data_schema=vol.Schema(
                {
                    vol.Required("automation"): SelectSelector(
                        SelectSelectorConfig(
                            options=choices,
                            mode=SelectSelectorMode.DROPDOWN,
                            sort=False,
                        )
                    )
                }
            ),
            description_placeholders={
                "name": self.config_entry.data["name"],
                "count": str(len({r.uid for r in self._routes})),
                "general": str(
                    len({r.uid for r in self._routes if r.category == GENERAL})
                ),
            },
        )

    async def async_step_assign(self, user_input=None):
        route = self._route
        choices = [{"value": GENERAL, "label": self._category_label(GENERAL)}]
        choices.extend(
            {"value": key, "label": f"{item['name']} · {key}"}
            for key, item in self.settings["categories"].items()
            if item["enabled"]
        )
        if route.overridden:
            choices.append({"value": "@yaml", "label": "↩ YAML"})
        valid = {x["value"] for x in choices}
        errors = {}
        if user_input is not None:
            value = user_input["category"]
            if value not in valid:
                return self.async_abort(reason="category_missing")
            if not user_input["confirm"]:
                errors["confirm"] = "need_confirmation"
            elif value == route.category and "{{" not in value:
                return self._menu("automations")
            else:
                try:
                    async with self._edit_lock():
                        if self.settings != self._snapshot:
                            return self.async_abort(reason="changed")
                        await automation_edit.async_apply(
                            self.hass,
                            self.config_entry,
                            route,
                            None if value == "@yaml" else value,
                        )
                except AssociationError as err:
                    return self.async_abort(reason=str(err))
                return self._menu("automations", "✓")
        opt = user_input["category"] if user_input else route.category
        field = (
            vol.Required("category", default=opt)
            if opt in valid
            else vol.Required("category")
        )
        return self.async_show_form(
            step_id="assign",
            data_schema=vol.Schema(
                {
                    field: SelectSelector(
                        SelectSelectorConfig(
                            options=choices,
                            mode=SelectSelectorMode.DROPDOWN,
                            sort=False,
                        )
                    ),
                    vol.Required("confirm", default=False): bool,
                }
            ),
            errors=errors,
            description_placeholders={
                "name": self.config_entry.data["name"],
                "automation": route.name,
                "current": self._category_label(route.category),
                "count": str(len(route.paths)),
                "channel": ("ƒ YAML" if "{" in route.channel else route.channel) or "—",
            },
        )

    async def async_step_destination(self, user_input=None):
        phones = _phones(self.hass)
        if not phones:
            return self.async_abort(reason="no_phones")
        opts = self.settings
        if user_input is None:
            self._snapshot = opts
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
                    return await self._save(opts, "destination")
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
        self._snapshot = self.settings
        categories = self._snapshot["categories"]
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
        if user_input is None:
            self._snapshot = self.settings
        return await self._category_form("add", user_input)

    async def async_step_edit(self, user_input=None):
        return await self._category_form("edit", user_input)

    async def _category_form(self, step, user_input):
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
                channel = user_input.get("channel", "").strip()
                if adding and not channel and _android_id(self.hass, opts["phone"]):
                    channel = name
                cats[key] = {
                    "name": name,
                    "limit": int(size),
                    "enabled": user_input["enabled"],
                    "channel": channel,
                }
                return await self._save(opts, "add" if adding else "select")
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
                return await self._save(opts, "delete")
            return self._menu("delete")
        return self.async_show_form(
            step_id="confirm_delete",
            data_schema=vol.Schema({vol.Required("confirm", default=False): bool}),
            description_placeholders={
                "key": self._selected,
                "name": item["name"],
                "channel": item.get("channel") or "General",
            },
        )
