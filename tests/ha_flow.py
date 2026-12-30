"""Exercise the actual HA flow, service routing and storage against fake phone actions."""

import asyncio
import pathlib
import shutil
import tempfile

from homeassistant import config_entries, core, loader
from homeassistant.components.notify.const import NOTIFY_SERVICE_SCHEMA
from homeassistant.helpers import (
    area_registry,
    device_registry,
    entity,
    entity_registry,
    floor_registry,
    frame,
    issue_registry,
    label_registry,
    restore_state,
    storage,
    template,
    translation,
)


async def main():
    with tempfile.TemporaryDirectory() as temp:
        shutil.copytree(
            pathlib.Path(__file__).resolve().parents[1] / "custom_components",
            pathlib.Path(temp) / "custom_components",
        )
        hass = core.HomeAssistant(temp)
        hass.config.skip_pip = True
        # Skip unrelated repairs HTTP server in this isolated test.
        hass.config.components.add("repairs")
        from homeassistant.auth import auth_manager_from_config

        loader.async_setup(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        await loader.async_get_custom_components(hass)
        for mod in (entity, frame, translation, template, device_registry):
            mod.async_setup(hass)
        await storage.get_internal_store_manager(hass).async_initialize()
        await asyncio.gather(
            hass.config_entries.async_initialize(),
            *(
                mod.async_load(hass, load_empty=True)
                for mod in (
                    area_registry,
                    device_registry,
                    entity_registry,
                    floor_registry,
                    label_registry,
                    issue_registry,
                    restore_state,
                )
            ),
        )
        print("registries ready")
        hass.auth = await auth_manager_from_config(hass, [], [])
        log = []
        apps = []

        async def capture(call):
            apps.append(call.data)
            log.append(
                (
                    call.service,
                    call.data.get("data", {}).get("tag"),
                    call.data["message"],
                )
            )

        for n in ("alpha", "beta"):
            hass.services.async_register(
                "notify", "mobile_app_" + n, capture, schema=NOTIFY_SERVICE_SCHEMA
            )

        async def add(n):
            result = await hass.config_entries.flow.async_init(
                "notification_manager", context={"source": "user"}
            )
            print("init", result["type"], result.get("errors"))
            assert result["type"] == "form"
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {"name": n.title(), "phone": "mobile_app_" + n, "limit": 3},
            )
            print("create", result["type"], result.get("errors"))
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            print("Setup:", result["result"].state)
            assert result["result"].state.value == "loaded"
            return result["result"]

        first = await add("alpha")
        await add("beta")
        import copy

        import yaml
        from homeassistant import config as ha_config
        from homeassistant.setup import async_setup_component

        path = pathlib.Path(temp) / "automations.yaml"
        sent = {
            "action": "notification_manager.send",
            "target": {"entity_id": ["notify.alpha", "notify.beta"]},
            "data": {"message": "sample", "category": "generale"},
        }
        group = {
            "id": "example1",
            "alias": "Room",
            "triggers": [],
            "conditions": [],
            "actions": [sent],
        }
        single = copy.deepcopy(group)
        single.update(id="example2", alias="Room2")
        single["actions"][0]["target"]["entity_id"] = "notify.alpha"
        path.write_text(
            yaml.safe_dump([group, single], sort_keys=False), encoding="utf-8"
        )
        (pathlib.Path(temp) / "configuration.yaml").write_text(
            "automation: !include automations.yaml\n", encoding="utf8"
        )
        config = await ha_config.async_hass_config_yaml(hass)
        assert await async_setup_component(hass, "automation", config)
        await hass.async_block_till_done()
        print("automations", hass.states.async_entity_ids("automation"))

        async def step(f, values):
            result = await hass.config_entries.options.async_configure(
                f["flow_id"], values
            )
            print(
                result["type"],
                result.get("step_id"),
                result.get("errors"),
                result.get("reason"),
            )
            if result["type"] == "create_entry":
                await hass.async_block_till_done()
                assert first.state.value == "loaded"
            return result

        labels = await translation.async_get_translations(
            hass, "ro", "options", ["notification_manager"]
        )
        prefix = "component.notification_manager.options.step."
        original_options = copy.deepcopy(dict(first.options))
        for choice in ("add", "destination"):
            flow = await hass.config_entries.options.async_init(first.entry_id)
            flow = await step(flow, {"next_step_id": choice})
            assert flow["step_id"] == choice
            assert labels[f"{prefix}{choice}.submit"] == "Salvează"
            hass.config_entries.options.async_abort(flow["flow_id"])
            assert first.options == original_options and not apps
        for choice, label, next_step, next_label in [
            ("select", "Modifică", "edit", "Salvează"),
            ("delete", "Șterge", "confirm_delete", "Confirmă ștergerea"),
        ]:
            flow = await hass.config_entries.options.async_init(first.entry_id)
            flow = await step(flow, {"next_step_id": choice})
            assert flow["step_id"] == choice
            assert labels[f"{prefix}{choice}.submit"] == label
            flow = await step(flow, {"category": "poarta"})
            assert flow["step_id"] == next_step
            assert labels[f"{prefix}{next_step}.submit"] == next_label
            if choice == "delete":
                result = await step(flow, {"confirm": False})
                assert result["reason"] == "cancelled"
            else:
                hass.config_entries.options.async_abort(flow["flow_id"])
            assert first.options == original_options and not apps
        print("PASS category action labels and cancellation without changes")

        async def assign(alias, category):
            f = await hass.config_entries.options.async_init(first.entry_id)
            assert f["type"] == "menu", f
            f = await step(f, {"next_step_id": "automations"})
            assert f["step_id"] == "automations"
            choices = next(iter(f["data_schema"].schema.values())).config["options"]
            k = next(
                c["value"]
                for c in choices
                if c["label"].endswith(" — " + alias)
            )
            f = await step(f, {"automation": k})
            before = path.read_bytes()
            f = await step(f, {"category": category, "confirm": False})
            assert f["errors"] and before == path.read_bytes()
            f = await step(f, {"category": category, "confirm": True})
            assert f["type"] == "create_entry"

        await assign("Room", "poarta")
        after = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert after[1] == single and after[0]["actions"][0]["data"][
            "category_by_target"
        ] == {"notify.alpha": "poarta"}
        await hass.services.async_call(
            "automation", "trigger", {"entity_id": "automation.room"}, blocking=True
        )
        assert (
            len(apps) == 2
            and sum(i.get("data", {}).get("channel") == "Poartă" for i in apps) == 1
        ), apps
        assert [k for k in log if k[0] == "mobile_app_alpha" and "_poarta_" in k[1]]
        await assign("Room", "@yaml")
        await hass.services.async_call(
            "automation", "turn_off", {"entity_id": "automation.room2"}, blocking=True
        )
        await assign("Room2", "sistem")
        assert hass.states.get("automation.room2").state == "off"
        assert (
            yaml.safe_load(path.read_text(encoding="utf-8"))[1]["actions"][0]["data"][
                "category"
            ]
            == "sistem"
        )
        print(
            "PASS independent phones, editor, confirmation, reload and disabled state"
        )
        await hass.async_stop(force=True)


asyncio.run(asyncio.wait_for(main(), timeout=30))
