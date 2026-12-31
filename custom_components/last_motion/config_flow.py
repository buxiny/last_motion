"""Last Motion Sensor 配置流与选项流。"""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback

from .const import (
    CONF_DISPLAY_COUNT,
    CONF_INCLUDE_OCCUPANCY,
    CONF_SEPARATOR,
    CONF_SHORT_NAMES,
    DEFAULT_DISPLAY_COUNT,
    DEFAULT_INCLUDE_OCCUPANCY,
    DEFAULT_NAME,
    DEFAULT_SEPARATOR,
    DOMAIN,
    MAX_DISPLAY_COUNT,
    get_motion_entities,
)


def _normalize_display_count(value: Any) -> int:
    """规范化显示数量，确保在 1 到 MAX_DISPLAY_COUNT 范围内。"""
    try:
        count = int(value)
    except (TypeError, ValueError):
        return DEFAULT_DISPLAY_COUNT
    return max(1, min(MAX_DISPLAY_COUNT, count))


def _normalize_separator(value: Any) -> str:
    """规范化名称分隔符，允许自定义但保证是字符串。"""
    if value is None:
        return DEFAULT_SEPARATOR
    return str(value)


class LastMotionConfigFlow(ConfigFlow, domain=DOMAIN):
    """处理 Last Motion Sensor 的首次添加与 YAML 自动导入。"""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """用户在界面中添加集成时的配置步骤。"""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            options = {
                CONF_DISPLAY_COUNT: _normalize_display_count(
                    user_input.get(CONF_DISPLAY_COUNT, DEFAULT_DISPLAY_COUNT)
                ),
                CONF_SEPARATOR: _normalize_separator(
                    user_input.get(CONF_SEPARATOR, DEFAULT_SEPARATOR)
                ),
                CONF_INCLUDE_OCCUPANCY: bool(
                    user_input.get(CONF_INCLUDE_OCCUPANCY, DEFAULT_INCLUDE_OCCUPANCY)
                ),
                CONF_SHORT_NAMES: {},
            }
            return self.async_create_entry(
                title=DEFAULT_NAME,
                data={},
                options=options,
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_DISPLAY_COUNT,
                    default=DEFAULT_DISPLAY_COUNT,
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_DISPLAY_COUNT)),
                vol.Optional(
                    CONF_SEPARATOR,
                    default=DEFAULT_SEPARATOR,
                ): str,
                vol.Required(
                    CONF_INCLUDE_OCCUPANCY,
                    default=DEFAULT_INCLUDE_OCCUPANCY,
                ): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_import(self, import_config: dict[str, Any] | None = None):
        """兼容旧版 configuration.yaml 自动导入为 UI 集成。"""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=DEFAULT_NAME,
            data={},
            options={
                CONF_DISPLAY_COUNT: DEFAULT_DISPLAY_COUNT,
                CONF_SEPARATOR: DEFAULT_SEPARATOR,
                CONF_INCLUDE_OCCUPANCY: DEFAULT_INCLUDE_OCCUPANCY,
                CONF_SHORT_NAMES: {},
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """返回用于配置人体感应器简称与显示选项的 OptionsFlow。"""
        return LastMotionOptionsFlow(config_entry)


class LastMotionOptionsFlow(OptionsFlow):
    """在“集成 - 已配置”界面中配置显示参数及各人体感应器简称。"""

    def __init__(self, config_entry: ConfigEntry | None = None) -> None:
        # 兼容 HA 2024/2025+：避免覆盖新版 OptionsFlow 中只读的 config_entry 属性
        self._config_entry = config_entry

    @property
    def _entry(self) -> ConfigEntry:
        entry = self._config_entry
        if entry is None:
            entry = getattr(self, "config_entry", None)
        if entry is None:
            raise RuntimeError("未找到关联的 ConfigEntry")
        return entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """展示并保存显示数量、分隔符、传感器类型开关与各人体感应器简称。"""
        options = dict(self._entry.options)
        current_display_count = _normalize_display_count(
            options.get(CONF_DISPLAY_COUNT, DEFAULT_DISPLAY_COUNT)
        )
        current_separator = _normalize_separator(
            options.get(CONF_SEPARATOR, DEFAULT_SEPARATOR)
        )
        current_include_occupancy = bool(
            options.get(CONF_INCLUDE_OCCUPANCY, DEFAULT_INCLUDE_OCCUPANCY)
        )
        raw_short_names = options.get(CONF_SHORT_NAMES, {})
        short_names: dict[str, str] = (
            {
                str(k): str(v).strip()
                for k, v in raw_short_names.items()
                if isinstance(k, str) and isinstance(v, str) and v.strip()
            }
            if isinstance(raw_short_names, dict)
            else {}
        )

        # 扫描全部人体感应器（包含 motion/occupancy/presence 及已配置但可能离线的实体）
        motion_entities = get_motion_entities(
            self.hass,
            include_occupancy=True,
            extra_entity_ids=short_names.keys(),
        )

        label_to_entity: dict[str, str] = {}
        for entity_id, raw_name in motion_entities:
            label = f"{raw_name} ({entity_id})"
            label_to_entity[label] = entity_id

        if user_input is not None:
            new_display_count = _normalize_display_count(
                user_input.get(CONF_DISPLAY_COUNT, current_display_count)
            )
            new_separator = _normalize_separator(
                user_input.get(CONF_SEPARATOR, current_separator)
            )
            new_include_occupancy = bool(
                user_input.get(CONF_INCLUDE_OCCUPANCY, current_include_occupancy)
            )

            new_short_names: dict[str, str] = {}
            for label, entity_id in label_to_entity.items():
                raw_val = user_input.get(label)
                if isinstance(raw_val, str) and raw_val.strip():
                    new_short_names[entity_id] = raw_val.strip()

            return self.async_create_entry(
                title="",
                data={
                    CONF_DISPLAY_COUNT: new_display_count,
                    CONF_SEPARATOR: new_separator,
                    CONF_INCLUDE_OCCUPANCY: new_include_occupancy,
                    CONF_SHORT_NAMES: new_short_names,
                },
            )

        schema_dict: dict[Any, Any] = {
            vol.Required(
                CONF_DISPLAY_COUNT,
                default=current_display_count,
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_DISPLAY_COUNT)),
            vol.Optional(
                CONF_SEPARATOR,
                default=current_separator,
            ): str,
            vol.Required(
                CONF_INCLUDE_OCCUPANCY,
                default=current_include_occupancy,
            ): bool,
        }

        # 对简称字段仅使用 suggested_value 而不设 default，确保用户清空输入框时可以成功删除简称
        for label, entity_id in label_to_entity.items():
            schema_dict[
                vol.Optional(
                    label,
                    description={"suggested_value": short_names.get(entity_id, "")},
                )
            ] = str

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            description_placeholders={"sensor_count": str(len(motion_entities))},
        )
