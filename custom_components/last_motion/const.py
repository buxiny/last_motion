"""Last Motion Sensor 集成常量与公共辅助函数。"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

DOMAIN = "last_motion"
PLATFORMS: list[str] = ["sensor"]

# 配置选项键名
CONF_SHORT_NAMES = "short_names"
CONF_DISPLAY_COUNT = "display_count"
CONF_SEPARATOR = "separator"
CONF_INCLUDE_OCCUPANCY = "include_occupancy"

# 默认配置值
DEFAULT_NAME = "最后触感"
DEFAULT_DISPLAY_COUNT = 3
DEFAULT_SEPARATOR = " · "
DEFAULT_INCLUDE_OCCUPANCY = True

# 边界与限制常量
MAX_DISPLAY_COUNT = 10
MAX_HISTORY_LENGTH = 20
MAX_STATE_LENGTH = 255

MOTION_DEVICE_CLASSES = {"motion"}
EXTENDED_DEVICE_CLASSES = {"motion", "occupancy", "presence"}


def get_allowed_device_classes(include_occupancy: bool) -> set[str]:
    """根据配置开关返回允许监听的二进制传感器 device_class 集合。"""
    if include_occupancy:
        return set(EXTENDED_DEVICE_CLASSES)
    return set(MOTION_DEVICE_CLASSES)


def _get_entity_device_class(
    state: Any | None,
    entity_entry: Any | None,
) -> str | None:
    """获取实体 device_class，优先从当前状态属性读取，其次回退注册表。"""
    if state is not None:
        device_class = state.attributes.get("device_class")
        if isinstance(device_class, str) and device_class:
            return device_class
    if entity_entry is not None:
        device_class = getattr(entity_entry, "device_class", None) or getattr(
            entity_entry, "original_device_class", None
        )
        if isinstance(device_class, str) and device_class:
            return device_class
    return None


def get_entity_raw_name(hass: HomeAssistant, entity_id: str) -> str:
    """按优先级获取传感器原始可读名称。

    优先级：
    1. 实体注册表中用户自定义名称（entity_entry.name）
    2. 设备注册表中用户自定义名称或设备默认名称（device_entry.name_by_user / name）
    3. 当前状态属性中的 friendly_name
    4. 最终回退到 entity_id
    """
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)

    entity_entry = entity_reg.async_get(entity_id) if entity_reg else None
    if entity_entry is not None:
        if entity_entry.name:
            return str(entity_entry.name)
        if entity_entry.device_id and device_reg:
            device_entry = device_reg.async_get(entity_entry.device_id)
            if device_entry is not None:
                device_name = device_entry.name_by_user or device_entry.name
                if device_name:
                    return str(device_name)

    state = hass.states.get(entity_id)
    if state is not None:
        friendly_name = state.attributes.get("friendly_name")
        if isinstance(friendly_name, str) and friendly_name.strip():
            return friendly_name.strip()

    return entity_id


def get_motion_entities(
    hass: HomeAssistant,
    include_occupancy: bool = True,
    extra_entity_ids: Iterable[str] | None = None,
) -> list[tuple[str, str]]:
    """扫描现有人体/运动感应器并返回 (entity_id, raw_name) 列表。

    同时检查当前状态表与实体注册表，并合并 extra_entity_ids，
    确保已配置简称但暂时离线的实体也不会从配置列表中丢失。
    """
    allowed_classes = get_allowed_device_classes(include_occupancy)
    entity_reg = er.async_get(hass)
    found_ids: set[str] = set()

    # 1. 从当前状态表扫描所有 binary_sensor 实体
    for state in hass.states.async_all("binary_sensor"):
        entity_id = state.entity_id
        entity_entry = entity_reg.async_get(entity_id) if entity_reg else None
        device_class = _get_entity_device_class(state, entity_entry)
        if device_class in allowed_classes:
            found_ids.add(entity_id)

    # 2. 从实体注册表补充扫描（覆盖暂未出现在状态表中的实体）
    if entity_reg is not None and hasattr(entity_reg, "entities"):
        for entity_entry in entity_reg.entities.values():
            entity_id = getattr(entity_entry, "entity_id", "")
            if not entity_id.startswith("binary_sensor."):
                continue
            state = hass.states.get(entity_id)
            device_class = _get_entity_device_class(state, entity_entry)
            if device_class in allowed_classes:
                found_ids.add(entity_id)

    # 3. 合并已配置简称但可能离线/已移除的实体 ID
    if extra_entity_ids:
        for entity_id in extra_entity_ids:
            if isinstance(entity_id, str) and entity_id.strip():
                found_ids.add(entity_id.strip())

    result = [(entity_id, get_entity_raw_name(hass, entity_id)) for entity_id in found_ids]
    result.sort(key=lambda item: (item[1], item[0]))
    return result
