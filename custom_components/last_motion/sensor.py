"""Last Motion Sensor 核心传感器平台。"""
from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry, SOURCE_IMPORT
from homeassistant.const import EVENT_STATE_CHANGED, STATE_ON
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_INCLUDE_OCCUPANCY,
    CONF_SHORT_NAMES,
    DEFAULT_FULL_NAME,
    DEFAULT_INCLUDE_OCCUPANCY,
    DEFAULT_NAME,
    DOMAIN,
    MAX_HISTORY_LENGTH,
    MAX_STATE_LENGTH,
    get_allowed_device_classes,
    get_entity_raw_name,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict[str, Any],
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict[str, Any] | None = None,
) -> None:
    """兼容旧版 configuration.yaml 配置，自动引导导入为 UI 集成。"""
    _LOGGER.info(
        "Last Motion Sensor 已升级为 UI 集成配置，正在尝试自动导入 configuration.yaml 配置；"
        "之后可在“设置 -> 设备与服务 -> 集成 - 已配置”中设置人体感应器简称。"
    )
    hass.async_create_task(
        hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IMPORT},
            data={},
        )
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """通过 ConfigEntry 初始化简称与完整名称两个传感器实体。"""
    async_add_entities([LastMotionSensor(hass, entry), LastMotionFullNameSensor(hass, entry)])


class LastMotionSensor(RestoreEntity, SensorEntity):
    """追踪最后触发的人体感应器，支持简称映射、重启状态恢复。"""

    _attr_unique_id = "last_motion_sensor_unique"
    _attr_name = DEFAULT_NAME
    _attr_icon = "mdi:motion-sensor"
    _attr_should_poll = False
    _use_short_name: bool = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._entry = entry
        self._history: list[dict[str, str]] = []
        self._last_triggered: datetime | None = None

    @property
    def _short_names(self) -> dict[str, str]:
        """读取当前配置的传感器简称映射字典。"""
        raw = self._entry.options.get(CONF_SHORT_NAMES, {})
        if not isinstance(raw, dict):
            return {}
        return {
            str(k): str(v).strip()
            for k, v in raw.items()
            if isinstance(k, str) and isinstance(v, str) and v.strip()
        }

    @property
    def _include_occupancy(self) -> bool:
        """是否同时监听 occupancy / presence 类型的人体存在传感器。"""
        return bool(
            self._entry.options.get(CONF_INCLUDE_OCCUPANCY, DEFAULT_INCLUDE_OCCUPANCY)
        )

    async def async_added_to_hass(self) -> None:
        """添加到 HA 后恢复历史触发状态并注册同步事件监听器。"""
        await super().async_added_to_hass()
        await self._async_restore_history()

        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._handle_state_changed)
        )

    async def _async_restore_history(self) -> None:
        """从 RestoreEntity 恢复重启前的触发历史与时间戳。"""
        last_state = await self.async_get_last_state()
        if last_state is None:
            return

        attrs = last_state.attributes or {}

        # 恢复最新触发时间
        raw_triggered = attrs.get("last_triggered")
        if isinstance(raw_triggered, str) and raw_triggered.strip():
            try:
                parsed = datetime.fromisoformat(raw_triggered)
                self._last_triggered = parsed
            except ValueError:
                _LOGGER.debug("忽略无法解析的历史触发时间: %s", raw_triggered)

        # 优先恢复 v2.0.0 历史列表
        restored: list[dict[str, str]] = []
        recent_history = attrs.get("recent_history")
        if isinstance(recent_history, list):
            for item in recent_history:
                if not isinstance(item, dict):
                    continue
                entity_id = item.get("entity_id")
                if not isinstance(entity_id, str) or not entity_id.strip():
                    continue
                raw_name = item.get("raw_name") or item.get("name") or entity_id
                triggered_at = item.get("triggered_at") or ""
                restored.append(
                    {
                        "entity_id": entity_id.strip(),
                        "raw_name": str(raw_name),
                        "triggered_at": str(triggered_at),
                    }
                )
                if len(restored) >= MAX_HISTORY_LENGTH:
                    break

        # 兼容从 v1.0.0 升级：仅存在单条 source_entity 属性时构造历史记录
        if not restored:
            source_entity = attrs.get("source_entity")
            if isinstance(source_entity, str) and source_entity.strip():
                fallback_name = attrs.get("device_info") or source_entity
                restored.append(
                    {
                        "entity_id": source_entity.strip(),
                        "raw_name": str(fallback_name),
                        "triggered_at": (
                            self._last_triggered.isoformat()
                            if self._last_triggered
                            else ""
                        ),
                    }
                )

        if restored:
            self._history = restored

    @callback
    def _handle_state_changed(self, event: Event) -> None:
        """同步处理状态变更事件，仅在人体感应器由非 on 跃迁为 on 时记录。"""
        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")

        if new_state is None or new_state.domain != "binary_sensor":
            return

        if new_state.state != STATE_ON:
            return

        # 防止 HA 启动初始化（old_state 为 None）或属性刷新（on -> on）引起误触发
        if old_state is None or old_state.state == STATE_ON:
            return

        allowed_classes = get_allowed_device_classes(self._include_occupancy)
        device_class = new_state.attributes.get("device_class")
        if device_class not in allowed_classes:
            # 状态属性缺失 device_class 时尝试从实体注册表补查
            entity_reg = er.async_get(self.hass)
            entity_entry = entity_reg.async_get(new_state.entity_id) if entity_reg else None
            if entity_entry is not None:
                device_class = getattr(entity_entry, "device_class", None) or getattr(
                    entity_entry, "original_device_class", None
                )
        if device_class not in allowed_classes:
            return

        entity_id = new_state.entity_id
        raw_name = get_entity_raw_name(self.hass, entity_id)
        now = dt_util.now()

        # 去重置顶：移除旧记录后将本次触发放到列表最前，并截断到最大历史长度
        self._history = [item for item in self._history if item["entity_id"] != entity_id]
        self._history.insert(
            0,
            {
                "entity_id": entity_id,
                "raw_name": raw_name,
                "triggered_at": now.isoformat(),
            },
        )
        if len(self._history) > MAX_HISTORY_LENGTH:
            self._history = self._history[:MAX_HISTORY_LENGTH]

        self._last_triggered = now
        self.async_write_ha_state()

    def _get_full_name(
        self,
        entity_id: str,
        fallback_raw_name: str | None = None,
    ) -> str:
        """获取传感器原始完整名称（忽略简称配置）。"""
        raw_name = get_entity_raw_name(self.hass, entity_id)
        if raw_name == entity_id and fallback_raw_name:
            return fallback_raw_name
        return raw_name

    def _get_display_name(
        self,
        entity_id: str,
        fallback_raw_name: str | None = None,
    ) -> str:
        """获取传感器显示名称，优先使用用户配置的简称。"""
        short_name = self._short_names.get(entity_id)
        if short_name:
            return short_name

        return self._get_full_name(entity_id, fallback_raw_name)

    @property
    def native_value(self) -> str:
        """返回最后一个触发传感器的简称或完整名称（受 255 字符长度安全保护）。"""
        if not self._history:
            return "尚未触发"

        latest = self._history[0]
        if self._use_short_name:
            name = self._get_display_name(latest["entity_id"], latest.get("raw_name"))
        else:
            name = self._get_full_name(latest["entity_id"], latest.get("raw_name"))
        if len(name) > MAX_STATE_LENGTH:
            return name[: MAX_STATE_LENGTH - 1] + "…"
        return name

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """返回扩展状态属性，兼容旧版字段并提供完整最近触发历史。"""
        latest = self._history[0] if self._history else None
        recent_motions = [
            self._get_display_name(item["entity_id"], item.get("raw_name"))
            for item in self._history
        ]
        recent_history = [
            {
                "entity_id": item["entity_id"],
                "name": self._get_display_name(item["entity_id"], item.get("raw_name")),
                "raw_name": item.get("raw_name") or item["entity_id"],
                "triggered_at": item.get("triggered_at") or None,
            }
            for item in self._history
        ]

        return {
            "last_triggered": (
                self._last_triggered.isoformat() if self._last_triggered else None
            ),
            "source_entity": latest["entity_id"] if latest else None,
            "device_info": latest.get("raw_name") if latest else None,
            "display_name": (
                self._get_display_name(latest["entity_id"], latest.get("raw_name"))
                if latest
                else None
            ),
            "recent_motions": recent_motions,
            "recent_history": recent_history,
            "short_names_count": len(self._short_names),
        }

    @property
    def device_info(self) -> dict[str, Any]:
        """保留原有设备标识，确保升级后不重复创建设备条目。"""
        return {
            "identifiers": {(DOMAIN, "motion_monitor")},
            "manufacturer": "Home Assistant",
            "model": "运动监测器",
            "name": "设备运动追踪",
        }


class LastMotionFullNameSensor(LastMotionSensor):
    """始终显示最后触发人体感应器原始完整名称的独立传感器实体。"""

    _attr_unique_id = "last_motion_full_name_unique"
    _attr_name = DEFAULT_FULL_NAME
    _use_short_name: bool = False
