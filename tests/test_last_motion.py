"""Last Motion Sensor 单元测试（基于 Python 标准库，内置轻量 HA/voluptuous stub）。"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import inspect
import sys
import types
import unittest


def _install_stubs() -> None:
    """安装测试所需的最小化 homeassistant 与 voluptuous stub 模块。"""
    # voluptuous stub
    vol = types.ModuleType("voluptuous")

    class _Marker:
        def __init__(self, schema, default=None, description=None):
            self.schema = schema
            self.default = default
            self.description = description

        def __hash__(self):
            return hash(self.schema)

        def __eq__(self, other):
            return isinstance(other, _Marker) and self.schema == other.schema

    class Required(_Marker):
        pass

    class Optional(_Marker):
        pass

    class Schema:
        def __init__(self, schema):
            self.schema = schema

    class All:
        def __init__(self, *validators):
            self.validators = validators

    class Range:
        def __init__(self, min=None, max=None):
            self.min = min
            self.max = max

    def Coerce(t):
        return t

    vol.Required = Required
    vol.Optional = Optional
    vol.Schema = Schema
    vol.All = All
    vol.Range = Range
    vol.Coerce = Coerce
    sys.modules["voluptuous"] = vol

    # homeassistant 基础包
    ha = types.ModuleType("homeassistant")
    ha_const = types.ModuleType("homeassistant.const")
    ha_const.EVENT_STATE_CHANGED = "state_changed"
    ha_const.STATE_ON = "on"

    ha_core = types.ModuleType("homeassistant.core")
    ha_core.HomeAssistant = object
    ha_core.Event = object
    ha_core.callback = lambda fn: fn

    ha_config_entries = types.ModuleType("homeassistant.config_entries")
    ha_config_entries.SOURCE_IMPORT = "import"

    class ConfigEntry:
        def __init__(self, entry_id="test_entry", data=None, options=None):
            self.entry_id = entry_id
            self.data = data or {}
            self.options = options or {}
            self._unload_callbacks = []

        def async_on_unload(self, cb):
            self._unload_callbacks.append(cb)

        def add_update_listener(self, listener):
            return listener

    class _BaseFlow:
        def __init__(self):
            self.hass = None
            self._unique_id = None

        async def async_set_unique_id(self, unique_id):
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self):
            return None

        def async_create_entry(self, title="", data=None, options=None):
            return {
                "type": "create_entry",
                "title": title,
                "data": data if data is not None else {},
                "options": options if options is not None else {},
            }

        def async_show_form(self, step_id, data_schema=None, description_placeholders=None):
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "description_placeholders": description_placeholders or {},
            }

    class ConfigFlow(_BaseFlow):
        def __init_subclass__(cls, domain=None, **kwargs):
            super().__init_subclass__(**kwargs)
            cls.domain = domain

    class OptionsFlow(_BaseFlow):
        pass

    ha_config_entries.ConfigEntry = ConfigEntry
    ha_config_entries.ConfigFlow = ConfigFlow
    ha_config_entries.OptionsFlow = OptionsFlow

    ha_helpers = types.ModuleType("homeassistant.helpers")
    ha_er = types.ModuleType("homeassistant.helpers.entity_registry")
    ha_dr = types.ModuleType("homeassistant.helpers.device_registry")
    ha_er.async_get = lambda hass: hass._entity_reg
    ha_dr.async_get = lambda hass: hass._device_reg

    ha_ep = types.ModuleType("homeassistant.helpers.entity_platform")
    ha_ep.AddEntitiesCallback = object

    ha_restore = types.ModuleType("homeassistant.helpers.restore_state")

    class RestoreEntity:
        def __init__(self):
            self._last_state_to_restore = None
            self._on_remove = []

        async def async_added_to_hass(self):
            return None

        async def async_get_last_state(self):
            return self._last_state_to_restore

        def async_on_remove(self, cb):
            if not hasattr(self, "_on_remove"):
                self._on_remove = []
            self._on_remove.append(cb)

        def async_write_ha_state(self):
            if hasattr(self, "_write_count"):
                self._write_count += 1
            else:
                self._write_count = 1

    ha_restore.RestoreEntity = RestoreEntity

    ha_components = types.ModuleType("homeassistant.components")
    ha_sensor = types.ModuleType("homeassistant.components.sensor")

    class SensorEntity:
        pass

    ha_sensor.SensorEntity = SensorEntity

    ha_util = types.ModuleType("homeassistant.util")
    ha_dt = types.ModuleType("homeassistant.util.dt")
    ha_dt.now = lambda: datetime(2026, 12, 31, 15, 0, 0, tzinfo=timezone.utc)

    sys.modules.update(
        {
            "homeassistant": ha,
            "homeassistant.const": ha_const,
            "homeassistant.core": ha_core,
            "homeassistant.config_entries": ha_config_entries,
            "homeassistant.helpers": ha_helpers,
            "homeassistant.helpers.entity_registry": ha_er,
            "homeassistant.helpers.device_registry": ha_dr,
            "homeassistant.helpers.entity_platform": ha_ep,
            "homeassistant.helpers.restore_state": ha_restore,
            "homeassistant.components": ha_components,
            "homeassistant.components.sensor": ha_sensor,
            "homeassistant.util": ha_util,
            "homeassistant.util.dt": ha_dt,
        }
    )


_install_stubs()

from custom_components.last_motion.config_flow import LastMotionOptionsFlow
from custom_components.last_motion.const import (
    CONF_INCLUDE_OCCUPANCY,
    CONF_SHORT_NAMES,
    MAX_STATE_LENGTH,
)
from custom_components.last_motion.sensor import (
    LastMotionFullNameSensor,
    LastMotionSensor,
    async_setup_entry,
)
from homeassistant.config_entries import ConfigEntry


class FakeState:
    def __init__(self, entity_id: str, state: str, attributes: dict | None = None):
        self.entity_id = entity_id
        self.domain = entity_id.split(".", 1)[0]
        self.state = state
        self.attributes = attributes or {}


class FakeEvent:
    def __init__(self, old_state: FakeState | None, new_state: FakeState | None):
        self.data = {"old_state": old_state, "new_state": new_state}


class FakeEntityEntry:
    def __init__(
        self,
        entity_id: str,
        name: str | None = None,
        device_id: str | None = None,
        device_class: str | None = None,
        original_device_class: str | None = None,
    ):
        self.entity_id = entity_id
        self.name = name
        self.device_id = device_id
        self.device_class = device_class
        self.original_device_class = original_device_class


class FakeDeviceEntry:
    def __init__(self, name: str | None = None, name_by_user: str | None = None):
        self.name = name
        self.name_by_user = name_by_user


class FakeRegistry:
    def __init__(self, items: dict):
        self.entities = items

    def async_get(self, key: str):
        return self.entities.get(key)


class FakeStates:
    def __init__(self, states: dict[str, FakeState]):
        self._states = states

    def get(self, entity_id: str):
        return self._states.get(entity_id)

    def async_all(self, domain: str | None = None):
        if domain is None:
            return list(self._states.values())
        return [s for s in self._states.values() if s.domain == domain]


class FakeBus:
    def __init__(self):
        self.listeners = []

    def async_listen(self, event_type, listener):
        self.listeners.append((event_type, listener))

        def _unsub():
            self.listeners.remove((event_type, listener))

        return _unsub


class FakeHass:
    def __init__(self, states=None, entities=None, devices=None):
        self.states = FakeStates(states or {})
        self._entity_reg = FakeRegistry(entities or {})
        self._device_reg = FakeRegistry(devices or {})
        self.bus = FakeBus()


class TestLastMotionSensor(unittest.TestCase):
    def _make_hass(self):
        states = {
            "binary_sensor.living_room_motion": FakeState(
                "binary_sensor.living_room_motion",
                "off",
                {"device_class": "motion", "friendly_name": "客厅小米人体感应器"},
            ),
            "binary_sensor.kitchen_occupancy": FakeState(
                "binary_sensor.kitchen_occupancy",
                "off",
                {"device_class": "occupancy", "friendly_name": "厨房毫米波存在传感器"},
            ),
            "binary_sensor.bath_presence": FakeState(
                "binary_sensor.bath_presence",
                "off",
                {"device_class": "presence", "friendly_name": "卫生间人在传感器"},
            ),
            "binary_sensor.front_door": FakeState(
                "binary_sensor.front_door",
                "off",
                {"device_class": "door", "friendly_name": "入户门窗传感器"},
            ),
        }
        entities = {
            "binary_sensor.living_room_motion": FakeEntityEntry(
                "binary_sensor.living_room_motion",
                name="客厅小米人体感应器",
                device_class="motion",
            ),
            "binary_sensor.kitchen_occupancy": FakeEntityEntry(
                "binary_sensor.kitchen_occupancy",
                name="厨房毫米波存在传感器",
                device_class="occupancy",
            ),
            "binary_sensor.bath_presence": FakeEntityEntry(
                "binary_sensor.bath_presence",
                name="卫生间人在传感器",
                device_class="presence",
            ),
            "binary_sensor.front_door": FakeEntityEntry(
                "binary_sensor.front_door",
                name="入户门窗传感器",
                device_class="door",
            ),
        }
        return FakeHass(states=states, entities=entities)

    def test_sync_callback_and_transition_filtering(self):
        """验证监听器为同步函数，且仅在 off -> on 跃迁时触发。"""
        hass = self._make_hass()
        entry = ConfigEntry(options={})
        sensor = LastMotionSensor(hass, entry)

        self.assertFalse(inspect.iscoroutinefunction(sensor._handle_state_changed))
        self.assertEqual(sensor.native_value, "尚未触发")

        motion_off = FakeState(
            "binary_sensor.living_room_motion", "off", {"device_class": "motion"}
        )
        motion_on = FakeState(
            "binary_sensor.living_room_motion", "on", {"device_class": "motion"}
        )

        # old_state 为 None（启动初始化）应忽略
        sensor._handle_state_changed(FakeEvent(None, motion_on))
        self.assertEqual(sensor.native_value, "尚未触发")

        # on -> on（属性更新）应忽略
        sensor._handle_state_changed(FakeEvent(motion_on, motion_on))
        self.assertEqual(sensor.native_value, "尚未触发")

        # 非 binary_sensor 应忽略
        sensor._handle_state_changed(
            FakeEvent(
                FakeState("switch.test", "off", {"device_class": "motion"}),
                FakeState("switch.test", "on", {"device_class": "motion"}),
            )
        )
        self.assertEqual(sensor.native_value, "尚未触发")

        # off -> on 应正常触发
        sensor._handle_state_changed(FakeEvent(motion_off, motion_on))
        self.assertEqual(sensor.native_value, "客厅小米人体感应器")
        self.assertEqual(sensor.extra_state_attributes["source_entity"], "binary_sensor.living_room_motion")

    def test_include_occupancy_toggle(self):
        """验证 include_occupancy 开关控制 occupancy/presence 传感器监听。"""
        hass = self._make_hass()
        occ_off = FakeState(
            "binary_sensor.kitchen_occupancy", "off", {"device_class": "occupancy"}
        )
        occ_on = FakeState(
            "binary_sensor.kitchen_occupancy", "on", {"device_class": "occupancy"}
        )
        pres_off = FakeState(
            "binary_sensor.bath_presence", "off", {"device_class": "presence"}
        )
        pres_on = FakeState(
            "binary_sensor.bath_presence", "on", {"device_class": "presence"}
        )

        # 关闭时应忽略 occupancy 与 presence
        sensor_off = LastMotionSensor(hass, ConfigEntry(options={CONF_INCLUDE_OCCUPANCY: False}))
        sensor_off._handle_state_changed(FakeEvent(occ_off, occ_on))
        sensor_off._handle_state_changed(FakeEvent(pres_off, pres_on))
        self.assertEqual(sensor_off.native_value, "尚未触发")

        # 开启时应响应 occupancy 与 presence，主状态仅显示最新单个名称
        sensor_on = LastMotionSensor(hass, ConfigEntry(options={CONF_INCLUDE_OCCUPANCY: True}))
        sensor_on._handle_state_changed(FakeEvent(occ_off, occ_on))
        sensor_on._handle_state_changed(FakeEvent(pres_off, pres_on))
        self.assertEqual(sensor_on.native_value, "卫生间人在传感器")
        self.assertEqual(
            sensor_on.extra_state_attributes["recent_motions"],
            ["卫生间人在传感器", "厨房毫米波存在传感器"],
        )

    def test_short_names_dedup_and_length_protection(self):
        """验证简称映射、主状态单值显示、历史去重置顶与 255 字符长度保护。"""
        hass = self._make_hass()
        entry = ConfigEntry(
            options={
                CONF_INCLUDE_OCCUPANCY: True,
                CONF_SHORT_NAMES: {
                    "binary_sensor.living_room_motion": "客",
                    "binary_sensor.kitchen_occupancy": "厨",
                    "binary_sensor.bath_presence": "卫",
                },
            }
        )
        sensor = LastMotionSensor(hass, entry)

        m_off = FakeState("binary_sensor.living_room_motion", "off", {"device_class": "motion"})
        m_on = FakeState("binary_sensor.living_room_motion", "on", {"device_class": "motion"})
        k_off = FakeState("binary_sensor.kitchen_occupancy", "off", {"device_class": "occupancy"})
        k_on = FakeState("binary_sensor.kitchen_occupancy", "on", {"device_class": "occupancy"})
        b_off = FakeState("binary_sensor.bath_presence", "off", {"device_class": "presence"})
        b_on = FakeState("binary_sensor.bath_presence", "on", {"device_class": "presence"})

        sensor._handle_state_changed(FakeEvent(m_off, m_on))
        sensor._handle_state_changed(FakeEvent(k_off, k_on))
        sensor._handle_state_changed(FakeEvent(b_off, b_on))
        self.assertEqual(sensor.native_value, "卫")
        self.assertEqual(sensor.extra_state_attributes["recent_motions"], ["卫", "厨", "客"])
        self.assertEqual(sensor.extra_state_attributes["short_names_count"], 3)

        # 重复触发客厅传感器时应置顶去重，不重复出现
        sensor._handle_state_changed(FakeEvent(m_off, m_on))
        self.assertEqual(sensor.native_value, "客")
        self.assertEqual(sensor.extra_state_attributes["recent_motions"], ["客", "卫", "厨"])

        # 超长名称安全截断保护
        long_entry = ConfigEntry(
            options={
                CONF_SHORT_NAMES: {
                    "binary_sensor.living_room_motion": "A" * 300,
                },
            }
        )
        long_sensor = LastMotionSensor(hass, long_entry)
        long_sensor._handle_state_changed(FakeEvent(m_off, m_on))
        self.assertEqual(len(long_sensor.native_value), MAX_STATE_LENGTH)
        self.assertTrue(long_sensor.native_value.endswith("…"))

    def test_restore_entity_history_and_legacy_fallback(self):
        """验证 RestoreEntity 恢复 v2 历史与兼容 v1 单条 source_entity。"""
        hass = self._make_hass()
        entry = ConfigEntry(
            options={
                CONF_SHORT_NAMES: {
                    "binary_sensor.living_room_motion": "客厅",
                    "binary_sensor.kitchen_occupancy": "厨房",
                },
            }
        )

        # v2 历史恢复
        sensor_v2 = LastMotionSensor(hass, entry)
        sensor_v2._last_state_to_restore = FakeState(
            "sensor.last_motion",
            "客厅",
            {
                "last_triggered": "2026-12-31T14:00:00+08:00",
                "recent_history": [
                    {
                        "entity_id": "binary_sensor.living_room_motion",
                        "raw_name": "客厅小米人体感应器",
                        "triggered_at": "2026-12-31T14:00:00+08:00",
                    },
                    {
                        "entity_id": "binary_sensor.kitchen_occupancy",
                        "raw_name": "厨房毫米波存在传感器",
                        "triggered_at": "2026-12-31T13:55:00+08:00",
                    },
                ],
            },
        )
        asyncio.run(sensor_v2.async_added_to_hass())
        self.assertEqual(sensor_v2.native_value, "客厅")
        self.assertEqual(sensor_v2.extra_state_attributes["recent_motions"], ["客厅", "厨房"])
        self.assertEqual(len(hass.bus.listeners), 1)

        # v1 旧版单条属性恢复
        sensor_v1 = LastMotionSensor(hass, entry)
        sensor_v1._last_state_to_restore = FakeState(
            "sensor.last_motion",
            "客厅小米人体感应器",
            {
                "last_triggered": "2026-12-31T12:00:00+08:00",
                "source_entity": "binary_sensor.living_room_motion",
                "device_info": "客厅小米人体感应器",
            },
        )
        asyncio.run(sensor_v1.async_added_to_hass())
        self.assertEqual(sensor_v1.native_value, "客厅")

    def test_options_flow_short_name_save_and_clear(self):
        """验证 OptionsFlow 扫描人体感应器、保存简称及清空删除简称。"""
        hass = self._make_hass()
        entry = ConfigEntry(
            options={
                CONF_INCLUDE_OCCUPANCY: True,
                CONF_SHORT_NAMES: {
                    "binary_sensor.living_room_motion": "客厅",
                    "binary_sensor.offline_motion": "阳台",
                },
            }
        )
        flow = LastMotionOptionsFlow(entry)
        flow.hass = hass

        # 首次展示表单应包含在线人体感应器及已配置但离线的实体，且不含门窗传感器及已移除的旧字段
        form = asyncio.run(flow.async_step_init())
        self.assertEqual(form["type"], "form")
        self.assertEqual(form["description_placeholders"]["sensor_count"], "4")

        schema_keys = [k.schema for k in form["data_schema"].schema.keys()]
        self.assertNotIn("display_count", schema_keys)
        self.assertNotIn("separator", schema_keys)
        self.assertTrue(any("binary_sensor.living_room_motion" in k for k in schema_keys))
        self.assertTrue(any("binary_sensor.offline_motion" in k for k in schema_keys))
        self.assertFalse(any("binary_sensor.front_door" in k for k in schema_keys))

        # 确认简称字段仅使用 suggested_value 而未设置 default，以便清空
        for marker in form["data_schema"].schema.keys():
            if "binary_sensor.living_room_motion" in marker.schema:
                self.assertIsNone(marker.default)
                self.assertEqual(marker.description, {"suggested_value": "客厅"})

        # 提交修改：更新厨房简称，清空客厅与阳台简称
        result = asyncio.run(
            flow.async_step_init(
                {
                    CONF_INCLUDE_OCCUPANCY: True,
                    "客厅小米人体感应器 (binary_sensor.living_room_motion)": "   ",
                    "厨房毫米波存在传感器 (binary_sensor.kitchen_occupancy)": "厨",
                    "卫生间人在传感器 (binary_sensor.bath_presence)": "卫",
                    "binary_sensor.offline_motion (binary_sensor.offline_motion)": "",
                }
            )
        )
        self.assertEqual(result["type"], "create_entry")
        self.assertNotIn("display_count", result["data"])
        self.assertNotIn("separator", result["data"])
        self.assertEqual(
            result["data"][CONF_SHORT_NAMES],
            {
                "binary_sensor.kitchen_occupancy": "厨",
                "binary_sensor.bath_presence": "卫",
            },
        )

    def test_full_name_sensor_and_setup_entry(self):
        """验证 LastMotionFullNameSensor 返回完整名称且 async_setup_entry 注册两个实体。"""
        hass = self._make_hass()
        entry = ConfigEntry(
            options={
                CONF_INCLUDE_OCCUPANCY: True,
                CONF_SHORT_NAMES: {
                    "binary_sensor.living_room_motion": "客",
                },
            }
        )

        added = []
        asyncio.run(async_setup_entry(hass, entry, lambda entities: added.extend(entities)))
        self.assertEqual(len(added), 2)
        self.assertIsInstance(added[0], LastMotionSensor)
        self.assertIsInstance(added[1], LastMotionFullNameSensor)

        short_sensor, full_sensor = added
        m_off = FakeState("binary_sensor.living_room_motion", "off", {"device_class": "motion"})
        m_on = FakeState("binary_sensor.living_room_motion", "on", {"device_class": "motion"})

        short_sensor._handle_state_changed(FakeEvent(m_off, m_on))
        full_sensor._handle_state_changed(FakeEvent(m_off, m_on))

        self.assertEqual(short_sensor.native_value, "客")
        self.assertEqual(full_sensor.native_value, "客厅小米人体感应器")
        self.assertNotEqual(short_sensor._attr_unique_id, full_sensor._attr_unique_id)
        self.assertEqual(short_sensor.device_info, full_sensor.device_info)

        # 验证完整名称实体也支持 RestoreEntity 恢复与 255 字符截断
        full_restore = LastMotionFullNameSensor(hass, entry)
        full_restore._last_state_to_restore = FakeState(
            "sensor.last_motion_full_name",
            "客厅小米人体感应器",
            {
                "last_triggered": "2026-12-31T15:00:00+08:00",
                "source_entity": "binary_sensor.living_room_motion",
                "device_info": "客厅小米人体感应器",
            },
        )
        asyncio.run(full_restore.async_added_to_hass())
        self.assertEqual(full_restore.native_value, "客厅小米人体感应器")

        # 超长原始名称安全截断
        long_raw = "长" * 300
        long_full = LastMotionFullNameSensor(hass, entry)
        long_full._history = [
            {
                "entity_id": "binary_sensor.missing_long",
                "raw_name": long_raw,
                "triggered_at": "2026-12-31T15:00:00+08:00",
            }
        ]
        self.assertEqual(len(long_full.native_value), MAX_STATE_LENGTH)
        self.assertTrue(long_full.native_value.endswith("…"))


if __name__ == "__main__":
    unittest.main()
