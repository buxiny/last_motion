from datetime import datetime
import logging
from homeassistant.helpers.entity import Entity
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er, device_registry as dr

_LOGGER = logging.getLogger(__name__)
DOMAIN = "last_motion"

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Set up the sensor platform."""
    if hass.data.get(DOMAIN):
        return
    hass.data[DOMAIN] = True
    
    sensor = LastMotionSensor(hass)
    async_add_entities([sensor], True)

class LastMotionSensor(Entity):
    def __init__(self, hass):
        self._hass = hass
        self._last_triggered = None
        self._entity_id = None
        self._device_name = None
        self._unsubscribe = None

    async def async_added_to_hass(self):
        @callback
        async def state_changed_listener(event):
            new_state = event.data.get('new_state')
            if not new_state:
                return

            if (new_state.domain == 'binary_sensor' and 
                new_state.attributes.get('device_class') == 'motion' and 
                new_state.state == 'on'):
                
                await self._update_device_info(new_state.entity_id)
                self._last_triggered = datetime.now().astimezone()
                self.async_write_ha_state()

        self._unsubscribe = self.hass.bus.async_listen(
            'state_changed', state_changed_listener)

    async def _update_device_info(self, entity_id):
        """Update device information from entity ID"""
        self._entity_id = entity_id
        entity_reg = er.async_get(self.hass)
        device_reg = dr.async_get(self.hass)
        
        # 获取设备信息
        entity_entry = entity_reg.async_get(entity_id)
        if not entity_entry or not entity_entry.device_id:
            self._device_name = entity_id  # 无设备关联时回退显示实体ID
            return

        device_entry = device_reg.async_get(entity_entry.device_id)
        if device_entry:
            self._device_name = (
                device_entry.name_by_user  # 用户自定义名称
                or device_entry.name       # 设备默认名称 
                or f"设备_{entity_entry.device_id[:6]}"  # 最后兜底
            )
        else:
            self._device_name = entity_id

    @property
    def unique_id(self):
        return "last_motion_sensor_unique"

    @property
    def name(self):
        return "最后触发人感设备"

    @property
    def state(self):
        return self._device_name or "尚未触发"

    @property
    def icon(self):
        return "mdi:motion-sensor"

    @property
    def extra_state_attributes(self):
        return {
            "last_triggered": self._last_triggered.isoformat() if self._last_triggered else None,
            "source_entity": self._entity_id,
            "device_info": self._device_name
        }

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, "motion_monitor")},
            "manufacturer": "Home Assistant",
            "model": "运动监测器",
            "name": "设备运动追踪"
        }

    @property
    def should_poll(self):
        return False

    async def async_will_remove_from_hass(self):
        if self._unsubscribe:
            self._unsubscribe()
